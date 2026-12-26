"""HerEvo API.

  GET  /health                       liveness + which features are configured
  POST /v1/ask                       one turn from the web app (or any client)
  GET  /v1/ledger/{session_id}       her income record (web)
  GET  /v1/evidence                  anonymized counts for the evidence map
  GET  /v1/contacts/{country}        free help contacts
  POST /telegram/webhook/{secret}    Telegram bot updates
  GET  /v1/scenarios                 rehearsal room scenarios
  POST /v1/lens                      Paper Lens: read a photographed paper aloud and flag what not to sign
  POST /v1/rehearse                  one turn of a rehearsal (the other side's line + coaching)
  POST /v1/counter                   whisper at the real desk: what is true, what to say
  POST /v1/statement                 Witness diary notes -> dated statement
  POST /v1/share                     exact inheritance shares (for the land picture)
  POST /v1/stt                       her recorded voice -> text (any browser; audio never stored)
  POST /v1/account, GET /v1/chats     name, phone or email + PIN login; her chat history (create, read, add, delete)
  POST /v1/plan                      "just tell me": her words -> a path through the tools
  POST /v1/minutes                   listen mode: the record of a meeting (who promised what)
  POST /v1/radar, GET /v1/radar/{cc} anonymous warnings (bribes, pressure to sign) and their counts
  GET  / and /app                    HerEvo app: the five tools (web/app.html)
  GET  /chat                         the conversation view in the same app shell (web/app.html)
"""
from __future__ import annotations

import datetime as dt
import hmac
import logging
import os
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, Request
from pathlib import Path
from typing import Annotated

from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, BeforeValidator, Field

from . import __version__, db, safety
from .alerts import helper_chat_ids
from .channels import telegram
from .config import get_settings
from .money import find_money
from .packs import available_countries
from .pipeline import handle

log = logging.getLogger("herevo.api")

WEB_DIR = Path(__file__).resolve().parents[2] / "web"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


PURGE_EVERY_SECONDS = 6 * 3600


def purge_once() -> int:
    """Privacy promise: the text of her messages is deleted after 30 days. (Anonymized counts stay.)"""
    try:
        n = db.purge_old_messages(30)
        if n:
            log.info("privacy purge: deleted the text of %s messages older than 30 days", n)
        return n
    except Exception as exc:  # never let the purge take the service down; it runs again later
        log.error("privacy purge failed: %s", exc)
        return -1


async def _purge_forever():
    import asyncio
    while True:
        await asyncio.to_thread(purge_once)
        await asyncio.sleep(PURGE_EVERY_SECONDS)


def _point_telegram_here():
    """When this server takes over (TELEGRAM_SET_WEBHOOK=1, e.g. after moving it to another region), tell Telegram to
    send helper messages here. Nobody has to paste the bot token into a browser. Best effort: never stops start-up."""
    import os
    s = get_settings()
    base = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
    if os.environ.get("TELEGRAM_SET_WEBHOOK") != "1" or not base or not s.telegram_bot_token:
        return
    try:
        import httpx
        r = httpx.post(f"https://api.telegram.org/bot{s.telegram_bot_token}/setWebhook",
                       data={"url": f"{base}/telegram/webhook/{s.telegram_webhook_secret}"}, timeout=10)
        log.info("Telegram now sends to this server: %s", r.json().get("ok"))
    except Exception as exc:  # noqa: BLE001 - the class name only: the URL holds the token
        log.warning("Telegram webhook not set: %s", type(exc).__name__)


KEEP_AWAKE_SECONDS = 10 * 60  # the free server sleeps after 15 quiet minutes


async def _stay_awake():
    """Visit our own public address every 10 minutes, so a judge or a woman never waits ~30 s for a sleeping server.
    GitHub's scheduled pings proved unreliable (8 runs in two days). Render's free 750 hours cover one service all
    month. Off with KEEP_AWAKE=0, and off when not on Render."""
    import asyncio
    import os

    import httpx
    base = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
    if not base or os.environ.get("KEEP_AWAKE", "1") == "0":
        return
    while True:
        await asyncio.sleep(KEEP_AWAKE_SECONDS)
        try:
            await asyncio.to_thread(httpx.get, f"{base}/health", timeout=30)
        except Exception as exc:  # noqa: BLE001 - a missed visit only means one slower first load
            log.warning("keep-awake visit failed: %s", type(exc).__name__)


async def _watch_waiting_cases():
    """Every minute: a safety case with no helper reply after 5 minutes pings the helpers again (desk.py)."""
    import asyncio

    from fastapi.concurrency import run_in_threadpool

    from . import desk
    while True:
        await asyncio.sleep(60)
        try:
            await run_in_threadpool(desk.nudge_waiting)
        except Exception as e:  # noqa: BLE001 - the watch must keep running
            log.warning("waiting-case watch failed: %s", e)


@asynccontextmanager
async def lifespan(app: FastAPI):
    import asyncio
    db.init_schema()
    _point_telegram_here()
    purger = asyncio.create_task(_purge_forever())  # at start-up, then every 6 hours
    awake = asyncio.create_task(_stay_awake())
    watch = asyncio.create_task(_watch_waiting_cases())
    from . import live
    live.bind(asyncio.get_running_loop())
    yield
    purger.cancel()
    awake.cancel()
    watch.cancel()
    db.close()


app = FastAPI(title="HerEvo API", version=__version__, lifespan=lifespan)


@app.middleware("http")
async def moved(request, call_next):
    """After HerEvo moves to another server (MOVED_TO=https://new-address), the old address sends every visitor there,
    so old links, bookmarks and home-screen icons keep working."""
    import os
    to = os.environ.get("MOVED_TO", "").rstrip("/")
    if to and request.method in ("GET", "HEAD") and not request.url.path.startswith("/health"):
        from fastapi.responses import RedirectResponse
        q = ("?" + request.url.query) if request.url.query else ""
        return RedirectResponse(to + request.url.path + q, status_code=301)
    return await call_next(request)


@app.middleware("http")
async def fresh_app_files(request, call_next):
    """The page and its offline helper must never be kept stale by the browser, or a phone keeps running
    an old version after an update. (The offline helper still keeps its own copy for use without signal.)"""
    response = await call_next(request)
    path = request.url.path
    if (path in ("/", "/index.html", "/sw.js", "/app", "/app.html", "/chat") or path.startswith("/v1/") or path.startswith("/health")) \
            and "cache-control" not in response.headers:
        response.headers["Cache-Control"] = "no-cache"
    return response


app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST"], allow_headers=["*"])
# The app page is about 600 KB of text: compressed it is about a quarter of that, which matters on 2G.
from fastapi.middleware.gzip import GZipMiddleware  # noqa: E402
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)

from .routes_proof import router as _proof_router  # noqa: E402 - witnessed proof: circle, witnesses, proofs, SMS
app.include_router(_proof_router)
from .routes_samity import router as _samity_router  # noqa: E402 - the samity confirmed by its members
app.include_router(_samity_router)
from .routes_passport import router as _passport_router  # noqa: E402 - credit passport, partners, lender API
app.include_router(_passport_router)
from .routes_cases import router as _cases_router  # noqa: E402 - the evidence file and the claim file
app.include_router(_cases_router)

# Simple per-user rate limit: 20 messages per 10 minutes (protects cost and stops abuse).
_WINDOW, _LIMIT = 600, 20
_hits: dict[str, deque] = defaultdict(deque)


# In an open safety case, or with danger in the message, she is never told to come back in ten minutes.
_CASE_LIMIT = 120


def ask_limit(uid: str, text: str) -> int:
    return _CASE_LIMIT if safety.screen(text).escalate or db.active_case(uid) else _LIMIT


def client_ip(request: Request) -> str:
    """The phone's address, not the proxy's. On Render every request arrives from the same proxy, so without this one
    busy visitor used up everybody's limit. The headers are read only on Render, where its edge writes them."""
    if os.environ.get("RENDER"):
        sent = (request.headers.get("cf-connecting-ip") or request.headers.get("true-client-ip")
                or request.headers.get("x-forwarded-for", "").split(",")[0]).strip()
        if sent:
            return sent[:64]
    return request.client.host if request.client else "?"


def rate_limited(key: str, limit: int = _LIMIT) -> bool:
    now = time.monotonic()
    if len(_hits) > 5000:  # forget everyone who has been quiet for the whole window: memory must not grow for ever
        for k in [k for k, q in list(_hits.items()) if not q or now - q[-1] > _WINDOW]:
            _hits.pop(k, None)
    q = _hits[key]
    while q and now - q[0] > _WINDOW:
        q.popleft()
    if len(q) >= limit:
        return True
    q.append(now)
    return False


@app.get("/health")
def health():
    s = get_settings()
    language_key = s.gemini_api_key if s.llm_provider == "gemini" else s.anthropic_api_key
    speech_key = s.gemini_api_key if s.speech_provider == "gemini" else s.google_api_key
    return {"ok": True, "version": __version__, "countries": available_countries(), "data_mode": s.data_mode,
            "llm": s.llm_provider if language_key else None,
            "model": (s.gemini_model if s.llm_provider == "gemini" else s.claude_model),
            "claude": bool(s.anthropic_api_key), "embeddings": s.embeddings_provider,
            "speech": s.speech_provider if speech_key else None,
            "telegram": bool(s.telegram_bot_token), "helper_alerts": bool(s.helper_chat_id)}


_ai_check: dict = {"at": 0.0, "result": None}


@app.get("/health/ai")
def health_ai():
    """Tests the AI with one short, made-up question and shows exactly what the provider said.
    Never shows the key. A good answer is kept for 10 minutes and a failure for 1, so opening it again and again does
    not use up the AI quota her questions need."""
    keep = 600 if (_ai_check["result"] or {}).get("ok") else 60
    if _ai_check["result"] and time.monotonic() - _ai_check["at"] < keep:
        return {**_ai_check["result"], "cached": True}
    from .llm import get_llm, parse
    s = get_settings()
    key = (s.gemini_api_key if s.llm_provider == "gemini" else s.anthropic_api_key) or ""
    out: dict = {"provider": s.llm_provider, "data_mode": s.data_mode,
                 "key": {"set": bool(key.strip()), "length": len(key.strip()),
                         "has_spaces_or_quotes": key != key.strip() or any(c in key for c in " \"'\n"),
                         "looks_like_google_key": key.strip().startswith("AIza")} if s.llm_provider == "gemini"
                 else {"set": bool(key.strip()), "length": len(key.strip())}}
    llm = get_llm()
    if llm is None:
        out.update(ok=False, verdict="No AI key is set on the server. Add it in Render → Environment.")
    else:
        t0 = time.monotonic()
        try:
            raw = llm.respond("en", [{"id": "test#0", "title": "Test", "context": "", "body": "Rice needs water.",
                                      "source_name": "test", "review_status": "draft"}], "How do I grow rice?")
            parsed = parse(raw, {"test#0"})
            routing_ok = parsed.intent == "ADVICE" and parsed.safety == "OK"
            grounded = parsed.covered and parsed.cited_ids == ["test#0"]
            out.update(ok=True, model_used=getattr(llm, "last_model", llm.model), fields=sorted(raw),
                       routing_ok=routing_ok, grounding_ok=grounded, intent=parsed.intent,
                       verdict="Provider and fixture checks passed." if routing_ok and grounded else
                       "Provider responded. The fixture did not pass routing or citation checks.")
        except Exception as exc:  # report, never crash
            msg = str(exc)
            if s.llm_provider == "gemini":
                msg = msg.replace(s.gemini_api_key.strip(), "[key]") if s.gemini_api_key.strip() else msg
            out.update(ok=False, error=f"{type(exc).__name__}: {msg[:600]}", verdict=_ai_verdict(msg))
        out["seconds"] = round(time.monotonic() - t0, 1)
    _ai_check.update(at=time.monotonic(), result=out)
    return out


def _ai_verdict(msg: str) -> str:
    if any(x in msg for x in ("API key not valid", "API_KEY_INVALID", "401", "UNAUTHENTICATED")):
        return "Google rejected the key. Copy the key again from AI Studio into Render (no spaces), or make a new one."
    if "PERMISSION_DENIED" in msg or "403" in msg:
        return "The key is not allowed to use Gemini. In AI Studio, create a new key in a new project."
    if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
        return "The free quota for this key is used up or zero. In AI Studio, create a new key in a new project."
    if "404" in msg or "NOT_FOUND" in msg:
        return "The model names were not found for this key."
    if "503" in msg or "UNAVAILABLE" in msg or "500" in msg:
        return "Google's servers are busy. Try again in a few minutes."
    if "network" in msg:
        return "The server could not reach Google."
    return "Unexpected error; send this page to the developer."


class AskIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    text: str = Field(min_length=1, max_length=2000)
    country: str = "BD"
    district: str | None = None
    reply_to: int | None = None  # a helper message (inbox id) she is answering
    lang: str | None = Field(default=None, max_length=5)  # the language she picked on the website
    quote: str | None = Field(default=None, max_length=1200)  # one earlier HerEvo message she is replying to
    picked: str | None = Field(default=None, max_length=600)  # the step she tapped in HerEvo's last answer
    law_country: str | None = Field(default=None, pattern="^(BD|KE|MX)$")  # whose law: her land may be elsewhere



def _logged(tool: str, lang: str | None, country: str | None, fn):
    """Runs one AI tool and notes, for the console, which model answered and how long it took (no content)."""
    from .llm import get_llm
    t0 = time.monotonic()
    ok, out = True, None
    try:
        out = fn()
        return out
    except Exception:
        ok = False
        raise
    finally:
        try:
            llm = get_llm()
            src = out.get("source") if isinstance(out, dict) else None
            if isinstance(out, dict) and out.get("answered_by"):
                src = out.get("answered_by")
            model = out.get("model") if isinstance(out, dict) and "model" in out else getattr(llm, "last_model", None)
            db.add_activity(tool, lang, (country or "").upper() or None, model,
                            src, int((time.monotonic() - t0) * 1000), ok)
        except Exception:  # noqa: BLE001  the log must never break her answer
            log.debug("activity log failed", exc_info=True)

@app.post("/v1/ask")
def ask(body: AskIn, authorization: str | None = Header(default=None)):
    _owner(body.session_id, authorization)  # an account's conversation memory needs its login
    country = body.country.upper()
    if country not in available_countries():
        raise HTTPException(404, f"No country pack for {country}")
    uid = db.user_id_for("web", body.session_id)
    if rate_limited(uid, ask_limit(uid, body.text)):
        raise HTTPException(429, "Too many messages. Please wait a few minutes.")
    db.upsert_user(uid, "web", country, "bn")
    return _logged("ask", None, country, lambda: handle(uid=uid, channel="web", text=body.text, country=country,
                                                        district=body.district, reply_to=body.reply_to,
                                                        ui_lang=body.lang, quote=body.quote,
                                                        picked=body.picked, law_country=body.law_country).to_dict())


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=1500)
    lang: str = Field(default="bn", max_length=5)
    session_id: str = Field(default="anon-000", min_length=8, max_length=100)
    voice: str = Field(default="her", pattern=r"^(her|man|woman)$")  # who is speaking (a practice talk's other person)


_tts_cache: dict[tuple[str, str], bytes] = {}


@app.post("/v1/tts")
def tts(body: SpeakIn):
    """Read aloud (WAV) in HerEvo's natural voice, or a man's or woman's voice for the other person in a practice
    talk. Every clip is kept in the database, so the same sentence never spends the daily voice limit twice."""
    import hashlib

    from fastapi.responses import Response

    from .speech import get_speech
    text = " ".join(body.text.split())
    who = "" if body.voice == "her" else f"{body.voice}|"  # HerEvo's own clips keep their old keys
    key = hashlib.sha1(f"{who}{body.lang}|{text}".encode()).hexdigest()
    wav = _tts_cache.get(key)
    if wav is None:
        try:
            wav = db.tts_get(key)
        except Exception:  # noqa: BLE001 - the cache is a help, never a reason to fail
            wav = None
    if wav is None:
        if rate_limited("tts:" + body.session_id, 80):
            raise HTTPException(429, "Too many voice requests. Please wait a few minutes.")
        sp = get_speech()
        speak = getattr(sp, "speak_wav", None)
        wav = speak(text, body.lang, body.voice) if speak else None
        if not wav:
            resting = bool(sp and getattr(sp, "resting", lambda: False)())
            raise HTTPException(503, "resting" if resting else "Voice is not available right now.")
        try:
            db.tts_put(key, body.lang, wav)
        except Exception:  # noqa: BLE001
            pass
    from .speech import clean_wav
    wav = clean_wav(wav)  # clips stored before 14 Dec carried a label that played as static
    if len(_tts_cache) > 200:
        _tts_cache.clear()
    _tts_cache[key] = wav
    return Response(wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})


class HearIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    audio: str = Field(min_length=100, max_length=8_000_000)  # base64
    mime: str = Field(default="audio/wav", pattern=r"^audio/(wav|ogg|webm|mp4|aac|mpeg)$")
    lang: str = "bn"


@app.post("/v1/stt")
def speech_to_text(body: HearIn):
    """Her voice, recorded in the page, turned into text. The audio is used once and never stored."""
    import base64

    from .speech import get_speech
    if rate_limited("stt:" + body.session_id, 80):
        raise HTTPException(429, "Too many voice messages. Please wait a few minutes.")
    sp = get_speech()
    if sp is None:
        raise HTTPException(503, "Voice input is not available right now.")
    try:
        audio = base64.b64decode(body.audio.split(",", 1)[-1])
    except ValueError:
        raise HTTPException(422, "Bad audio")
    try:
        text = sp.transcribe(audio, body.lang, body.mime)
    except TypeError:  # a speech service without the mime parameter
        text = sp.transcribe(audio, body.lang)
    return {"text": (text or "").strip()}


@app.get("/v1/inbox/{session_id}")
async def inbox(session_id: str, wait: float = 0, ack: int | None = None, authorization: str | None = Header(default=None)):
    """Messages from a trained helper for a woman on the website. With ?wait=25 her page keeps the request open and
    gets a helper's reply the moment it is saved (live.py), instead of at the next poll. With ?ack=<last id shown>
    a message stays until her page confirms it showed it, so a request cut off on a weak signal never loses one;
    the helper then gets "on her screen" under their message. Without ack (older pages) messages are taken at once."""
    import asyncio

    from fastapi.concurrency import run_in_threadpool

    from . import live
    await run_in_threadpool(_owner, session_id, authorization)
    uid = db.user_id_for("web", session_id)
    deadline = asyncio.get_running_loop().time() + max(0.0, min(wait, 25.0))
    if ack is not None and ack > 0:
        shown = await run_in_threadpool(db.ack_inbox, uid, ack)
        if shown:
            import threading
            threading.Thread(target=_seen_receipts, args=(shown,), daemon=True).start()
    take = db.take_inbox if ack is None else db.pending_inbox
    while True:
        rows = await run_in_threadpool(take, uid)
        left = deadline - asyncio.get_running_loop().time()
        if rows or left <= 0:
            break
        await live.wait(uid, min(2.0, left))  # woken at once by a new message; else re-check every 2 s
    return {"messages": [{"id": r["id"], "case": r["escalation_id"], "text": r["text"], "quote": r["quote"],
                          "at": r["created_at"].isoformat()} for r in rows]}


def _seen_receipts(rows: list[dict]) -> None:
    """Tell the helper, under their own message, that it is now on her screen."""
    from .alerts import get_notifier
    for r in rows:
        try:
            get_notifier().notify_helper(f"✓ On her screen now (case #{r['escalation_id']}).", reply_to=r.get("tg_message_id"))
        except Exception as e:  # noqa: BLE001 - a receipt must never break her page
            log.warning("seen receipt failed: %s", e)


# --- Accounts (name + PIN) and chat history ----------------------------------------------------------------------


class AccountIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)  # to log in: her name, phone number or email
    pin: Annotated[str, BeforeValidator(lambda v: db.ascii_digits(v.strip()) if isinstance(v, str) else v)] = Field(pattern=r"^[0-9]{4,6}$")
    create: bool = False
    contact: str | None = Field(default=None, max_length=80)  # a new account: her phone number or email
    country: str = Field(default="BD", pattern="^(BD|KE|MX)$")


def _account(authorization: str | None) -> dict:
    token = (authorization or "").removeprefix("Bearer ").strip()
    acc = db.account_for_token(token) if token else None
    if not acc:
        raise HTTPException(401, "Please log in")
    return acc


def _sid(acc: dict) -> str:
    """Her account's own session id: her path, income record and memory follow her to any phone."""
    return "acct-" + acc["id"]


@app.post("/v1/account")
def account_login(body: AccountIn):
    """Log in (with her name, phone number or email, and her PIN), or create an account with create=true (a name, her
    phone number or email, and a 4-6 digit PIN). Only a keyed fingerprint of the phone or email is stored."""
    if body.create:
        if rate_limited("signup:" + db.name_key(body.name), 8):
            raise HTTPException(429, "Too many tries. Please wait 10 minutes.")
        if body.contact and not db.is_contact(body.contact):
            raise HTTPException(422, "Please write a phone number or an email address.")
        if db.is_contact(body.name):
            raise HTTPException(422, "Please write a name here, and the phone number or email below.")
        acc = db.create_account(body.name, body.pin, body.contact, body.country)
        if acc == "contact":
            raise HTTPException(409, "This phone number or email already has an account. Log in instead.")
        if not acc:
            raise HTTPException(409, "This name is taken. Add a number or a village name.")
    else:
        acc = db.check_login(body.name, body.pin, body.country)
        if acc == "locked":
            raise HTTPException(429, "Too many tries. Please wait 10 minutes.")
        if not acc:
            raise HTTPException(401, "Name, phone or email, or PIN is wrong.")
    return {"token": db.new_token(acc["id"]), "name": acc["name"], "sid": _sid(acc), "contact": db.account_hint(acc["id"])}


@app.get("/v1/account")
def account_me(authorization: str | None = Header(default=None)):
    acc = _account(authorization)
    return {"name": acc["name"], "sid": _sid(acc), "contact": db.account_hint(acc["id"])}


@app.post("/v1/account/logout")
def account_logout(authorization: str | None = Header(default=None)):
    token = (authorization or "").removeprefix("Bearer ").strip()
    if token:
        db.drop_token(token)
    return {"ok": True}


@app.delete("/v1/account")
def account_delete(authorization: str | None = Header(default=None)):
    """Deletes her account for good: her chats, her khata and every proof code she gave a partner, her reminders,
    goals and groups, and the message log and sales kept under her account (see db.erase_owner)."""
    acc = _account(authorization)
    db.erase_owner(_sid(acc))
    db.delete_account(acc["id"])
    return {"ok": True}


@app.delete("/v1/me")
def erase_me(session_id: str, authorization: str | None = Header(default=None)):
    """Without an account: erase everything HerEvo's server keeps for this phone's session (her khata and proof
    codes, reminders, goals, groups, sales, message log and helper inbox). With an account, use DELETE /v1/account."""
    if not (8 <= len(session_id) <= 100):
        raise HTTPException(422, "Bad session id")
    if session_id.startswith("acct-"):
        raise HTTPException(409, "Use DELETE /v1/account to delete an account")
    if rate_limited("erase:" + session_id, 5):
        raise HTTPException(429, "Please wait a few minutes.")
    return {"ok": True, "erased": db.erase_owner(_owner(session_id, authorization))}


class ChatMsg(BaseModel):
    role: str = Field(pattern=r"^(her|herevo|helper)$")
    text: str = Field(min_length=1, max_length=8000)
    extra: dict | None = None


class ChatAppend(BaseModel):
    title: str = Field(default="", max_length=120)
    messages: list[ChatMsg] = Field(min_length=1, max_length=40)


@app.get("/v1/chats")
def chats(authorization: str | None = Header(default=None)):
    return {"chats": db.list_chats(_account(authorization)["id"])}


@app.get("/v1/chats/{chat_id}")
def chat_get(chat_id: str, authorization: str | None = Header(default=None)):
    c = db.get_chat(_account(authorization)["id"], chat_id)
    if not c:
        raise HTTPException(404, "Chat not found")
    return c


@app.post("/v1/chats/{chat_id}")
def chat_add(chat_id: str, body: ChatAppend, authorization: str | None = Header(default=None)):
    acc = _account(authorization)
    if not (8 <= len(chat_id) <= 64) or not chat_id.replace("-", "").isalnum():
        raise HTTPException(422, "Bad chat id")
    title = (body.title or body.messages[0].text)[:80]
    if not db.add_chat_messages(acc["id"], chat_id, title, [m.model_dump() for m in body.messages]):
        raise HTTPException(404, "Chat not found")
    return {"ok": True}


@app.delete("/v1/chats/{chat_id}")
def chat_delete(chat_id: str, authorization: str | None = Header(default=None)):
    db.delete_chat(_account(authorization)["id"], chat_id)
    return {"ok": True}


_QTY = re.compile(r"(\d+(?:\.\d+)?)\s*(কেজি|kg|kilos?|কিলো|লিটার|litres?|liters?|litros?|lita|l\b|টা|টি|জোড়া|dozens?|dazeni|docenas?|ডজন|"
                  r"দিন|days?|siku|d[ií]as?|pcs|pieces)?(?![a-zà-ÿ])", re.I)
_SALE_STOP = re.compile(r"\b(i|sold|today|for|of|earned|got|made|from|and|my|the|a|ya|kwa|vend[íi]|gan[ée]|por|de|en|hoy|leo|nimeuza|nimepata|na|y|"
                        r"bikri|korechi|bechlam|aj|ajke)\b|আজকে|আজ|বেচলাম|বেচেছি|বিক্রি|করেছি|করলাম|পেলাম|পেয়েছি|করে|কাজ|টাকায়|টাকার|দিয়ে", re.I)


def parse_sale(text: str, country: str = "BD") -> dict | None:
    """A sale or earning said in plain words ('আজ ৩০টা ডিম ৩৯০ টাকায় বেচলাম', 'sold 25 kg potatoes for 600 taka').
    Deterministic, so writing it down never waits for the AI. The amount must be said next to a currency word."""
    found = find_money(text, country)
    if not found or not 0 < found[0] <= 10_000_000:
        return None
    amount, currency, plain, start, end = found
    rest = " ".join((plain[:start] + " " + re.sub("^(?:য়|র)(?=\\s|$)", "", plain[end:])).split())
    qty = _QTY.search(rest)
    product = _SALE_STOP.sub(" ", _QTY.sub(" ", rest))
    product = " ".join(re.sub(r"[।.,;!]", " ", product).split())[:60]
    return {"product": product or None, "quantity": float(qty.group(1)) if qty else None,
            "unit": (qty.group(2) if qty else None) or None, "amount": amount, "currency": currency}


class SaleIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    text: str = Field(min_length=2, max_length=500)
    country: str = "BD"


@app.post("/v1/sale")
def record_sale(body: SaleIn, authorization: str | None = Header(default=None)):
    """Her income record: a sale written down at once, no AI needed. Not understood -> ok=false (ask again)."""
    if rate_limited("sale:" + body.session_id, 60):
        raise HTTPException(429, "Too many entries. Please wait a few minutes.")
    _owner(body.session_id, authorization)
    cc = body.country.upper()
    sale = parse_sale(body.text, cc)
    if not sale:
        return {"ok": False}
    uid = db.user_id_for("web", body.session_id)
    db.upsert_user(uid, "web", cc if cc in available_countries() else "BD", "bn")
    db.add_sale(uid, sale)  # in the currency she said, whatever country the app is set to
    return {"ok": True, "sale": sale}


FEEDBACK_REASONS = ("wrong", "not_helpful", "repeats", "not_understood", "too_long", "app_problem", "other")
FEEDBACK_PLACES = ("chat", "ask", "talk", "mind", "tool", "app")


class FeedbackIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    helpful: bool | None = None  # empty: general feedback, neither a yes nor a no
    intent: str | None = Field(default=None, max_length=20)
    answered_by: str | None = Field(default=None, max_length=20)
    country: str | None = Field(default=None, max_length=2)
    lang: str | None = Field(default=None, max_length=5)
    place: str | None = Field(default=None, max_length=12)
    reason: str | None = Field(default=None, max_length=20)
    note: str | None = Field(default=None, max_length=600)
    answer: str | None = Field(default=None, max_length=2000)


@app.post("/v1/feedback")
def feedback(body: FeedbackIn):
    """A rating under an answer (or about the app), with an optional reason and note. Stored with no session and no
    person; phone numbers and e-mail addresses in a note are blanked before it is kept."""
    if rate_limited("fb:" + body.session_id, 60):
        raise HTTPException(429, "Too many ratings. Please wait a few minutes.")
    place = body.place if body.place in FEEDBACK_PLACES else None
    reason = body.reason if body.reason in FEEDBACK_REASONS else None
    note = " ".join((body.note or "").split())[:500] or None
    if note:
        note = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[email]", note)
        note = re.sub(r"\+?[0-9০-৯][0-9০-৯ ()-]{6,}[0-9০-৯]", "[number]", note)
    if body.helpful is None and not note:
        raise HTTPException(422, "General feedback needs a few words.")
    answer = " ".join((body.answer or "").split())[:300] or None  # HerEvo's words, never hers
    db.add_feedback(body.helpful, body.intent, body.answered_by, (body.country or "").upper() or None, body.lang,
                    place, reason, note, answer)
    return {"ok": True}


@app.get("/v1/impact")
def partner_impact(days: int = 30):
    """Partner dashboard: anonymous counts for NGOs and programs (no names, messages or numbers)."""
    return db.impact(max(1, min(days, 365)))


@app.get("/v1/ledger/{session_id}")
def ledger(session_id: str, authorization: str | None = Header(default=None)):
    rows = db.ledger(db.user_id_for("web", _owner(session_id, authorization)))
    totals: dict[str, float] = {}
    for r in rows:
        totals[r["currency"]] = round(totals.get(r["currency"], 0.0) + float(r["amount"]), 2)
    # `total` is only a number when all her sales are in one currency; `totals` always says how much in which
    return {"sales": rows, "totals": totals, "total": next(iter(totals.values())) if len(totals) == 1 else (None if totals else 0.0)}


@app.get("/v1/ledger/{session_id}/statement")
def income_statement(session_id: str, lang: str = "bn", authorization: str | None = Header(default=None)):
    """Her sales as a paper for a lender, in her language: built from her own record, without any AI."""
    from .documents import render
    from .packs import load_pack
    uid = db.user_id_for("web", _owner(session_id, authorization))
    if not db.ledger(uid):
        raise HTTPException(404, "No sales written down yet")
    return render(load_pack("BD"), "income_statement", {}, lang if lang in LANGS else "en", uid)


@app.get("/v1/evidence")
def evidence(min_count: int = 1):
    return {"cells": db.evidence(max(1, min_count))}


@app.get("/v1/contacts/{country}")
def contacts(country: str):
    """Free help contacts, with each name in the country's own languages where the pack has it."""
    from .packs import load_pack
    cc = country.upper()
    local = {c["id"]: {"names": c.get("names") or {}, "areas": c.get("areas") or {}} for c in load_pack(cc)["contacts"]} \
        if cc in available_countries() else {}
    return {"contacts": [{**c, **local.get(c["id"], {})} for c in db.contacts(cc)]}


@app.get("/v1/packs/{country}")
def offline_pack(country: str):
    """Public content, source and review metadata for display and offline use."""
    from fastapi.responses import JSONResponse

    from . import reviews, safety
    from .packs import load_pack

    cc = country.upper()
    if cc not in available_countries():
        raise HTTPException(404, f"No country pack for {cc}")
    pack = load_pack(cc)
    body = {
        "country": pack["country"], "name": pack["name"], "version": str(pack["version"]),
        "currency": pack.get("currency"),
        "languages": sorted({"en", *(lang for entry in pack["entries"] for lang in (entry.get("local") or {}))}),
        "review_status": "reviewed" if pack.get("reviewed_by") else "draft",
        "messages": pack["messages"], "contacts": pack["contacts"],
        "entries": [{"id": e["id"], "module": e["module"], "topic": e["topic"], "gap": e.get("gap"),
                     "title": e["title"], "text": " ".join(e["text"].split()), "keywords": e.get("keywords", ""),
                     "local": {k: {"title": v["title"], "text": " ".join(v["text"].split())}
                               for k, v in (e.get("local") or {}).items()},
                     "source": e["source"], "source_url": e.get("source_url"),
                     "review": {**reviews.of(cc, e["id"]), "language": {k: reviews.of(cc, e["id"], k)["language"] for k in (e.get("local") or {})}}}
                    for e in pack["entries"]],
        "safety_terms": sorted({t for lists in (safety.TERMS, safety.SELF_HARM, safety.HARM_INTENT)
                                 for terms in lists.values() for t in terms}),
        # the same patterns as the server, so her phone also knows danger without a signal (offlineDanger in app.html)
        "safety_patterns": safety.offline_patterns(), "safety_harmless": safety.offline_harmless(),
    }
    return JSONResponse(body, headers={"Cache-Control": "public, max-age=3600"})


# --- HerEvo tools: Paper Lens, Rehearsal, Counter, Witness, Share -------------------------------------------
TOOL_LIMIT = 40  # AI calls per person per 10 minutes across the tools (a rehearsal is many short turns)
LANGS = ("bn", "en", "sw", "es")


def _tool_guard(session_id: str, lang: str) -> str:
    if rate_limited("tool:" + session_id, TOOL_LIMIT):
        raise HTTPException(429, "Too many requests. Please wait a few minutes.")
    return lang if lang in LANGS else "en"


@app.get("/v1/scenarios")
def scenarios(lang: str = "bn", country: str = "BD"):
    from . import tools
    lang = lang if lang in LANGS else "en"
    return {"scenarios": tools.scenario_list(lang), "places": tools.places(lang, country.upper())}


class LensIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    image: str = Field(min_length=100, max_length=7_000_000)  # base64, no data: prefix
    mime: str = Field(default="image/jpeg", pattern=r"^image/(jpeg|png|webp)$")
    lang: str = "bn"
    country: str = Field(default="BD", pattern="^(BD|KE|MX)$")
    sample: str | None = Field(default=None, max_length=40)


@app.post("/v1/lens")
def lens(body: LensIn):
    """The photo is read and forgotten: it is never stored or logged."""
    from . import tools
    lang = _tool_guard(body.session_id, body.lang)
    image = body.image.split(",", 1)[1] if body.image.startswith("data:") else body.image
    return _logged("lens", lang, body.country, lambda: tools.read_paper(image, body.mime, lang, body.country.upper(), body.sample))


class Line(BaseModel):
    who: str = Field(pattern=r"^(her|them)$")
    text: str = Field(max_length=1000)


class RehearseIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    scenario: str = Field(max_length=40)
    history: list[Line] = Field(default_factory=list, max_length=40)
    said: str = Field(min_length=1, max_length=1000)
    lang: str = "bn"
    context: str | None = Field(default=None, max_length=400)
    finish: bool = False


@app.post("/v1/rehearse")
def rehearse_turn(body: RehearseIn):
    from . import tools
    lang = _tool_guard(body.session_id, body.lang)
    if body.scenario not in tools.SCENARIOS:
        raise HTTPException(404, "Unknown scenario")
    return _logged("rehearse", lang, None, lambda: tools.rehearse(body.scenario, [h.model_dump() for h in body.history], body.said, lang, body.context,
                          body.finish))


class MindIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    history: list[Line] = Field(default_factory=list, max_length=40)
    said: str = Field(min_length=1, max_length=1500)
    lang: str = "bn"
    country: str = "BD"


@app.post("/v1/mind")
def mind_turn(body: MindIn):
    """Talk about how she feels. Danger or self-harm goes to a trained helper, never to the AI."""
    from . import health
    lang = _tool_guard(body.session_id, body.lang)
    cc = body.country.upper()
    uid = db.user_id_for("web", body.session_id)
    db.upsert_user(uid, "web", cc if cc in available_countries() else "BD", lang)
    return _logged("mind", lang, cc, lambda: health.mind([h.model_dump() for h in body.history], body.said, lang, cc, uid))


@app.get("/v1/health/{country}")
def health_topics(country: str, lang: str = "en"):
    """Her health: checked cards for the mind, pregnancy and maternity, and periods, with the helplines."""
    from . import health
    cc = country.upper()
    if cc not in available_countries():
        raise HTTPException(404, f"No country pack for {cc}")
    return health.topic_cards(cc, lang if lang in LANGS else "en")


class CounterIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    place: str = Field(default="land_office", max_length=40)
    heard: str = Field(min_length=1, max_length=1000)
    lang: str = "bn"
    country: str = "BD"


@app.post("/v1/counter")
def counter_whisper(body: CounterIn):
    from . import tools
    lang = _tool_guard(body.session_id, body.lang)
    return _logged("counter", lang, body.country, lambda: tools.counter(body.place, body.heard, lang, body.country.upper()))


class Entry(BaseModel):
    at: str = Field(max_length=40)
    text: str = Field(min_length=1, max_length=2000)


class StatementIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    entries: list[Entry] = Field(min_length=1, max_length=60)
    lang: str = "bn"
    country: str = "BD"


@app.post("/v1/statement")
def witness_statement(body: StatementIn):
    """Her notes are used for this one answer and not kept on the server."""
    from . import tools
    lang = _tool_guard(body.session_id, body.lang)
    return _logged("statement", lang, body.country, lambda: tools.statement([e.model_dump() for e in body.entries], lang, body.country.upper()))


class ShareIn(BaseModel):
    deceased: str = Field(default="husband", pattern=r"^(husband|wife|father|mother)$")
    wives: int = Field(default=0, ge=0, le=4)
    husband: bool = False
    sons: int = Field(default=0, ge=0, le=20)
    daughters: int = Field(default=0, ge=0, le=20)
    father: bool = False
    mother: bool = False
    siblings: int | None = Field(default=None, ge=0, le=30)
    land: float | None = Field(default=None, gt=0, le=1_000_000)
    lang: str = "bn"


@app.post("/v1/share")
def share(body: ShareIn):
    """Exact shares (Hanafi, as applied in Bangladesh): the arithmetic is never left to the AI."""
    from .inheritance import DISCLAIMER, Family, compute
    f = Family(deceased=body.deceased, wives=body.wives, husband=body.husband, sons=body.sons,
               daughters=body.daughters, father=body.father, mother=body.mother, siblings=body.siblings,
               land=body.land)
    result, reason = compute(f)
    lang = body.lang if body.lang in DISCLAIMER else "en"
    if result is None:
        return {"ok": False, "reason": reason, "disclaimer": DISCLAIMER[lang]}
    return {"ok": True, "disclaimer": DISCLAIMER[lang],
            "shares": [{"heir": s.heir, "count": s.count, "num": s.each.numerator, "den": s.each.denominator,
                        "pct": round(float(s.each) * 100, 3), "land_each": s.land_each} for s in result.shares]}


class PlanIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    text: str | None = Field(default=None, max_length=2000)
    audio: str | None = Field(default=None, max_length=8_000_000)  # her voice (base64), heard and understood at once
    mime: str = Field(default="audio/wav", pattern=r"^audio/(wav|ogg|webm|mp4|aac|mpeg)$")
    lang: str = "bn"
    country: str = "BD"


@app.post("/v1/plan")
def make_plan(body: PlanIn):
    """She says what is happening in her own words (typed, or her voice itself); HerEvo builds her path."""
    from . import tools
    lang = _tool_guard(body.session_id, body.lang)
    if not (body.text and len(body.text.strip()) >= 2) and not body.audio:
        raise HTTPException(422, "Say or type what is happening")
    return _logged("plan", lang, body.country, lambda: tools.plan((body.text or "").strip(), lang, body.country.upper(),
                      audio=body.audio.split(",", 1)[-1] if body.audio else None, mime=body.mime))


class MinutesIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    place: str = Field(default="union_parishad", max_length=40)
    lines: list[str] = Field(min_length=1, max_length=120)
    lang: str = "bn"
    country: str = "BD"


@app.post("/v1/minutes")
def meeting_minutes(body: MinutesIn):
    """Listen mode: the record of a meeting (promises, warnings, next steps). Not kept on the server."""
    from . import tools
    lang = _tool_guard(body.session_id, body.lang)
    return tools.minutes(body.place, [x[:600] for x in body.lines if x.strip()], lang, body.country.upper())


RADAR_KINDS = ("bribe", "pressure", "false_rule", "dowry", "land_grab", "other")


class RadarIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    country: str = Field(default="BD", max_length=2)
    area: str | None = Field(default=None, max_length=40)
    place: str = Field(max_length=40)
    kind: str = Field(max_length=20)


@app.post("/v1/radar")
def radar_report(body: RadarIn):
    """An anonymous warning: no name, phone or text is taken, only the place type, an optional area and the kind."""
    from . import tools
    if rate_limited("radar:" + body.session_id, 5):
        raise HTTPException(429, "Thank you. You have already sent several warnings.")
    if body.place not in tools.PLACES or body.kind not in RADAR_KINDS:
        raise HTTPException(422, "Unknown place or kind")
    area = " ".join((body.area or "").split()).strip().lower()[:40] or None
    cc = body.country.upper()
    if cc not in available_countries():
        raise HTTPException(404, "Unknown country")
    db.add_radar(cc, area, body.place, body.kind)
    return {"ok": True, **db.radar_summary(cc)}


@app.get("/v1/radar/{country}")
def radar(country: str, days: int = 90):
    return db.radar_summary(country.upper(), max(1, min(days, 365)))


@app.get("/", include_in_schema=False)
@app.get("/app", include_in_schema=False)
@app.get("/chat", include_in_schema=False)
def app_page():
    """The Home and direct Chat entry points share the HerEvo app shell."""
    from fastapi.responses import FileResponse
    return FileResponse(WEB_DIR / "app.html", media_type="text/html")


@app.get("/v1/version", include_in_schema=False)
def web_version():
    """The website's version, so a page left open can see that a new one is out (a few bytes, not the whole page)."""
    import re as _re
    m = _re.search(r"HEREVO_VERSION = '([^']+)'", (WEB_DIR / "app.html").read_text(encoding="utf-8"))
    return {"web": m.group(1) if m else None}


@app.get("/manifest.webmanifest", include_in_schema=False)
def web_manifest():
    """Lets Chrome install HerEvo as an app: its own icon, full screen."""
    from fastapi.responses import FileResponse
    return FileResponse(WEB_DIR / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/.well-known/assetlinks.json", include_in_schema=False)
def asset_links():
    """Digital asset links for an Android app that opens this site (empty unless web/assetlinks.json exists)."""
    import json as _json
    p = WEB_DIR / "assetlinks.json"
    return _json.loads(p.read_text()) if p.exists() else []


@app.post("/telegram/webhook/{secret}")
def telegram_webhook(secret: str, update: dict):
    # Sync handler: FastAPI runs it in a worker thread, so DB and Claude calls don't block the server.
    if not hmac.compare_digest(secret.encode(), get_settings().telegram_webhook_secret.encode()):
        raise HTTPException(403, "bad secret")
    msg = update.get("message") or {}
    chat = (msg.get("chat") or {}).get("id")
    # The helpers' group is never limited: a dropped reply there is a woman waiting for an answer nobody sent.
    if chat is not None and str(chat) not in helper_chat_ids() and rate_limited(
            f"tg:{chat}", ask_limit(db.user_id_for("telegram", str(chat)), msg.get("text") or "")):
        return {"ok": True}
    telegram.handle_update(update)
    return {"ok": True}


# ------------------------------------------------------------------------------------------------------------
# HerEvo Circle: women's savings groups. The phone in the middle of the meeting keeps the books.

def _owner(session_id: str, authorization: str | None) -> str:
    """A group belongs to the device or account that runs it. An account's groups need its login."""
    if session_id.startswith("acct-"):
        acc = _account(authorization)
        if _sid(acc) != session_id:
            raise HTTPException(403, "Not your groups")
    return session_id


def _group(gid: str, session_id: str, authorization: str | None) -> dict:
    from . import groups
    g = groups.group_row(_owner(session_id, authorization), gid)
    if not g:
        raise HTTPException(404, "No such group")
    return g


# ---------------------------------------------------------------- the khata: her record, sealed
class KhataSay(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    text: str = Field(min_length=1, max_length=2000)
    lang: str = "bn"
    country: str = Field(default="BD", pattern="^(BD|KE|MX)$")


class KhataEntry(BaseModel):
    kind: str = Field(max_length=20)
    title: str = Field(min_length=1, max_length=200)
    amount: float | None = Field(default=None, ge=0, le=100_000_000)
    currency: str | None = Field(default=None, pattern="^(BDT|KES|MXN)$")
    person: str | None = Field(default=None, max_length=60)
    place: str | None = Field(default=None, max_length=80)
    happened_on: dt.date | None = None  # a date that is not a date is refused before anything is sealed
    said: str | None = Field(default=None, max_length=600)
    source: str = Field(default="text", pattern="^(voice|text|paper|office|meeting|diary|case)$")


class KhataComing(BaseModel):
    what: str = Field(min_length=1, max_length=200)
    due_at: dt.datetime  # without an offset it is her local time
    kind: str = Field(default="other", pattern="^(office|hearing|loan|health|meeting|other)$")


class KhataSave(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    entries: list[KhataEntry] = Field(default_factory=list, max_length=10)
    coming: list[KhataComing] = Field(default_factory=list, max_length=5)
    lang: str = "bn"
    country: str = Field(default="BD", pattern="^(BD|KE|MX)$")
    request_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9-]{8,64}$")  # one per confirmation; a retry reuses it


class WitnessIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    name: str = Field(min_length=1, max_length=40)
    said: str | None = Field(default=None, max_length=300)


class VoidIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    why: str | None = Field(default=None, max_length=300)


class ConsentIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    partner: str = Field(min_length=2, max_length=80)
    purpose: str = Field(pattern="^(credit|legal|programme)$")
    said: str | None = Field(default=None, max_length=300)
    days: int = Field(default=30, ge=1, le=365)


class SampleKhataIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    country: str = Field(default="BD", pattern="^(BD|KE|MX)$")
    lang: str = Field(default="bn", pattern="^(bn|en|sw|es)$")


class CallIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    lang: str = "bn"
    country: str = Field(default="BD", pattern="^(BD|KE|MX)$")


@app.get("/v1/khata")
def khata_get(session_id: str, authorization: str | None = Header(default=None)):
    """Her khata: the sealed entries, totals, whether the seal holds, what is coming up and who can see it."""
    from . import khata
    owner = _owner(session_id, authorization)
    return {"entries": khata.entries(owner), "totals": khata.totals(owner), "seal": khata.verify(owner),
            "coming": khata.reminders(owner), "consents": khata.consents(owner)}


@app.post("/v1/khata/understand")
def khata_understand(body: KhataSay, authorization: str | None = Header(default=None)):
    """What she said, as entries for her to check. Nothing is written until she confirms."""
    from . import khata
    _owner(body.session_id, authorization)
    lang = _tool_guard(body.session_id, body.lang)
    return _logged("khata", lang, body.country, lambda: khata.proposal(body.text, lang, body.country))


@app.post("/v1/khata")
def khata_save(body: KhataSave, authorization: str | None = Header(default=None)):
    from . import khata, localtime
    owner = _owner(body.session_id, authorization)
    if rate_limited("khata:" + body.session_id, 120):
        raise HTTPException(429, "Too many entries. Please wait a few minutes.")
    coming = [{**c.model_dump(), "due_at": localtime.aware(c.due_at, body.country)} for c in body.coming]
    return khata.save(owner, [e.model_dump() for e in body.entries], coming, body.lang, body.country, body.request_id)


@app.post("/v1/khata/{seq}/witness")
def khata_witness(seq: int, body: WitnessIn, authorization: str | None = Header(default=None)):
    from . import khata
    try:
        return khata.witness(_owner(body.session_id, authorization), seq, body.name, body.said)
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.post("/v1/khata/{seq}/void")
def khata_void(seq: int, body: VoidIn, authorization: str | None = Header(default=None)):
    from . import khata
    try:
        return khata.void(_owner(body.session_id, authorization), seq, body.why)
    except ValueError as e:
        raise HTTPException(404, str(e))


@app.post("/v1/khata/consent")
def khata_consent(body: ConsentIn, authorization: str | None = Header(default=None)):
    from . import khata
    return khata.give_consent(_owner(body.session_id, authorization), body.partner, body.purpose, body.said, body.days)


@app.delete("/v1/khata/consent/{token}")
def khata_revoke(token: str, session_id: str, authorization: str | None = Header(default=None)):
    from . import khata
    if not khata.revoke(_owner(session_id, authorization), token):
        raise HTTPException(404, "No such consent")
    return {"revoked": True}


@app.get("/v1/proof/{token}")
def khata_proof(token: str):
    """For a partner: a proof of her record while she allows it. No name, no words, no other people."""
    from . import khata
    if rate_limited("proof:" + token, 60):
        raise HTTPException(429, "Too many checks")
    p = khata.proof(token)
    if p is None:
        raise HTTPException(404, "No such code")
    return p


@app.post("/v1/khata/sample")
def khata_sample(body: SampleKhataIn, authorization: str | None = Header(default=None)):
    from . import khata
    return khata.make_sample(_owner(body.session_id, authorization), body.country, body.lang)


@app.post("/v1/reminders/{rid}/call")
def reminder_call(rid: int, body: CallIn, authorization: str | None = Header(default=None)):
    from . import khata
    r = khata.call_script(_owner(body.session_id, authorization), rid, body.lang, body.country)
    if r is None:
        raise HTTPException(404, "No such reminder")
    return r


class SenseIn(BaseModel):
    text: str = Field(min_length=1, max_length=600)


class SenseCompareIn(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=20)
    paper: bool = False


@app.post("/v1/sense")
def sense_read(body: SenseIn, request: Request):
    """HerEvo Sense, our own model, on one message: moment, urgency, what to record, amounts, people, dates."""
    from . import sense
    if rate_limited("sense:" + client_ip(request), 120):
        raise HTTPException(429, "Too many requests")
    r = sense.read(body.text)
    if r is None:
        raise HTTPException(503, "HerEvo Sense is not loaded")
    return r


@app.get("/v1/sense/status")
def sense_status():
    from . import sense
    return sense.status()


@app.post("/v1/sense/compare")
def sense_compare(body: SenseCompareIn, request: Request):
    """The same made-up test sentences, asked of the big AI, to compare it with HerEvo Sense. Test mode only."""
    from . import sense_compare
    if get_settings().data_mode != "test":
        raise HTTPException(403, "Only in test mode, with made-up sentences")
    if rate_limited("sensecmp:" + client_ip(request), 20):
        raise HTTPException(429, "Too many requests")
    return sense_compare.classify(body.texts, body.paper)


@app.get("/v1/llm/check")
def llm_check(request: Request):
    """Which AI models answer right now. Test mode only; shows model names and Google's status, never the key."""
    from .llm import get_llm
    if get_settings().data_mode != "test":
        raise HTTPException(403, "Only in test mode")
    if rate_limited("llmcheck:" + client_ip(request), 6):
        raise HTTPException(429, "Too many requests")
    llm = get_llm()
    if llm is None or not hasattr(llm, "check"):
        return {"provider": get_settings().llm_provider, "check": None}
    return {"provider": "gemini", "check": llm.check()}


class SenseWriteIn(BaseModel):
    scenario: str = Field(max_length=40)
    lang: str = Field(pattern="^(bn|bnr|en|sw|es)$")
    style: int = Field(default=0, ge=0, le=100)
    n: int = Field(default=20, ge=1, le=30)
    paper: str | None = Field(default=None, pattern="^(safe|check|danger)$")


@app.post("/v1/sense/write")
def sense_write(body: SenseWriteIn, request: Request):
    """Made-up training messages for HerEvo Sense, written by the big AI from a fixed list of situations. Test mode only."""
    from . import sense_data
    if get_settings().data_mode != "test":
        raise HTTPException(403, "Only in test mode, with made-up messages")
    if body.paper is None and body.scenario not in sense_data.SCENARIOS:
        raise HTTPException(400, "Unknown situation")
    if rate_limited("sensewrite:" + client_ip(request), 80):
        raise HTTPException(429, "Too many requests")
    try:
        if body.paper:
            return sense_data.write_paper(body.paper, body.lang, body.n)
        return sense_data.write(body.scenario, body.lang, body.style, body.n)
    except ValueError as e:
        raise HTTPException(503, str(e)[:200]) from e


class GroupIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    name: str = Field(min_length=2, max_length=60)
    place: str | None = Field(default=None, max_length=60)
    country: str = Field(default="BD", pattern="^(BD|KE|MX)$")
    lang: str = Field(default="bn", pattern="^(bn|en|sw|es)$")
    weekly_saving: int = Field(default=50, ge=1, le=100000)
    opening_fund: int = Field(default=0, ge=0, le=100000000)
    members: list[str] = Field(min_length=2, max_length=60)


class SessionIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)


class HeardIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    text: str | None = Field(default=None, max_length=4000)
    audio: str | None = Field(default=None, max_length=8_000_000)
    mime: str = Field(default="audio/wav", max_length=40)


class HandEventIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    kind: str = Field(pattern="^(saving|repayment|fine|absent|excused)$")
    member_id: int
    amount: int = Field(default=0, ge=0, le=10000000)


class CaseStatusIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    status: str = Field(pattern="^(open|rights|papers|office|resolved)$")


class GroupConsentIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    agreed: int = Field(ge=0, le=100)


class SampleIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    country: str = Field(default="BD", pattern="^(BD|KE|MX)$")


@app.post("/v1/groups")
def group_create(body: GroupIn, authorization: str | None = Header(default=None)):
    from . import groups
    owner = _owner(body.session_id, authorization)
    if rate_limited("groups:" + owner, 20):
        raise HTTPException(429, "Too many new groups. Please wait a few minutes.")
    gid = groups.create_group(owner, " ".join(body.name.split()), body.members, body.place, body.country, body.lang,
                              body.weekly_saving, body.opening_fund)
    return groups.board(groups.group_row(owner, gid))


@app.get("/v1/groups")
def group_list(session_id: str, authorization: str | None = Header(default=None)):
    from . import groups
    owner = _owner(session_id, authorization)
    return {"groups": [{"id": g["id"], "name": g["name"], "place": g["place"], "country": g["country"],
                        "lang": g["lang"], "sample": g["sample"]} for g in groups.owner_groups(owner)]}


@app.post("/v1/groups/sample")
def group_samples(body: SampleIn, authorization: str | None = Header(default=None)):
    """Made-up groups with months of made-up meetings, to show the programme view. Marked as samples."""
    from . import groups
    owner = _owner(body.session_id, authorization)
    if any(g["sample"] and g["country"] == body.country for g in groups.owner_groups(owner)):
        return {"created": []}
    return {"created": groups.make_samples(owner, body.country)}


@app.get("/v1/groups/{gid}")
def group_board(gid: str, session_id: str, authorization: str | None = Header(default=None)):
    from . import groups
    return groups.board(_group(gid, session_id, authorization))


@app.delete("/v1/groups/{gid}")
def group_delete(gid: str, session_id: str, authorization: str | None = Header(default=None)):
    from . import groups
    g = _group(gid, session_id, authorization)
    groups.delete_group(g["owner"], gid)
    return {"ok": True}


@app.post("/v1/groups/{gid}/meeting")
def group_meeting_start(gid: str, body: SessionIn, authorization: str | None = Header(default=None)):
    from . import groups
    g = _group(gid, body.session_id, authorization)
    m = groups.start_meeting(gid)
    return groups.board(g, m["id"])


@app.post("/v1/groups/{gid}/heard")
def group_heard(gid: str, body: HeardIn, authorization: str | None = Header(default=None)):
    """One stretch of the meeting (a recording or text): written into the group's books after plain-code checks."""
    from . import groups
    g = _group(gid, body.session_id, authorization)
    if not (body.text or body.audio):
        raise HTTPException(422, "Send text or audio")
    if rate_limited("meet:" + g["owner"], 240):
        raise HTTPException(429, "Too many requests. Please wait a few minutes.")
    return _logged("meeting", g["lang"], g["country"], lambda: groups.heard(g, body.text, body.audio, body.mime))


@app.post("/v1/groups/{gid}/events")
def group_hand_event(gid: str, body: HandEventIn, authorization: str | None = Header(default=None)):
    """The champion taps a member: paid, absent, excused (no AI)."""
    from . import groups
    g = _group(gid, body.session_id, authorization)
    if body.member_id not in {m["id"] for m in groups.members(gid)}:
        raise HTTPException(404, "No such member")
    m = groups.start_meeting(gid)
    amount = body.amount or (g["weekly_saving"] if body.kind == "saving" else 0)
    if body.kind in ("saving", "absent", "excused"):  # a member has one status per meeting: replace the old one
        for e in groups.events(gid, m["id"]):
            if e["member_id"] == body.member_id and e["kind"] in ("saving", "absent", "excused"):
                groups.undo_event(gid, e["id"])
    groups.add_event(gid, m["id"], body.kind, body.member_id, amount, None, "hand")
    return groups.board(g, m["id"])


@app.delete("/v1/groups/{gid}/events/{eid}")
def group_undo(gid: str, eid: int, session_id: str, authorization: str | None = Header(default=None)):
    from . import groups
    g = _group(gid, session_id, authorization)
    if not groups.undo_event(gid, eid):
        raise HTTPException(404, "No such entry")
    return groups.board(g)


@app.post("/v1/groups/{gid}/close")
def group_close(gid: str, body: SessionIn, authorization: str | None = Header(default=None)):
    from . import groups
    return groups.close_meeting(_group(gid, body.session_id, authorization))


@app.post("/v1/groups/{gid}/cases/{cid}")
def group_case_status(gid: str, cid: int, body: CaseStatusIn, authorization: str | None = Header(default=None)):
    from . import groups
    g = _group(gid, body.session_id, authorization)
    if not groups.set_case_status(gid, cid, body.status):
        raise HTTPException(404, "No such case")
    return groups.board(g)


@app.post("/v1/groups/{gid}/consent")
def group_consent(gid: str, body: GroupConsentIn, authorization: str | None = Header(default=None)):
    """How many members voted, in a meeting, to share the group's credit profile with a lender."""
    from . import groups
    g = _group(gid, body.session_id, authorization)
    groups.set_consent(gid, min(body.agreed, len(groups.members(gid))))
    return groups.board(groups.group_row(g["owner"], gid))


class PartnerInviteIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    partner: str = Field(min_length=2, max_length=80)


class PartnerJoinIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    code: str = Field(min_length=8, max_length=20)


@app.post("/v1/groups/{gid}/partners")
def group_partner_invite(gid: str, body: PartnerInviteIn, authorization: str | None = Header(default=None)):
    """The group's leader makes a one-time code for an NGO or programme officer (shown once, works for 7 days)."""
    from . import groups
    g = _group(gid, body.session_id, authorization)
    if rate_limited("invite:" + g["owner"], 20):
        raise HTTPException(429, "Please wait a few minutes.")
    return groups.invite_partner(gid, body.partner)


@app.get("/v1/groups/{gid}/partners")
def group_partner_list(gid: str, session_id: str, authorization: str | None = Header(default=None)):
    from . import groups
    _group(gid, session_id, authorization)
    return {"partners": groups.partner_links(gid)}


@app.delete("/v1/groups/{gid}/partners/{link_id}")
def group_partner_end(gid: str, link_id: int, session_id: str, authorization: str | None = Header(default=None)):
    """The leader ends a partner's access at once."""
    from . import groups
    _group(gid, session_id, authorization)
    if not groups.end_link(gid, link_id):
        raise HTTPException(404, "No such partner")
    return {"partners": groups.partner_links(gid)}


@app.post("/v1/programme/join")
def programme_join(body: PartnerJoinIn, authorization: str | None = Header(default=None)):
    """A partner enters a group leader's code. Partners need an account, so a lost phone does not lose the link."""
    from . import groups
    owner = _owner(body.session_id, authorization)
    if not owner.startswith("acct-"):
        raise HTTPException(403, "Log in with an account to follow a group.")
    if rate_limited("join:" + owner, 10):
        raise HTTPException(429, "Too many tries. Please wait a few minutes.")
    joined = groups.join_with_code(owner, body.code)
    if not joined:
        raise HTTPException(404, "This code is not valid. Ask the group's leader for a new one.")
    return joined


@app.get("/v1/programme")
def programme_view(session_id: str, authorization: str | None = Header(default=None)):
    """All of this owner's groups: numbers only, no member names."""
    from . import groups
    return groups.programme(_owner(session_id, authorization))


# ------------------------------------------------------------------------------------------------------------
# The Journey Engine (her goals), the expert & partner portal and the command center (from the HerEvo blueprint).

class GoalIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    text: str | None = Field(default=None, max_length=2000)
    audio: str | None = Field(default=None, max_length=8_000_000)
    mime: str = Field(default="audio/wav", max_length=40)
    lang: str = Field(default="bn", pattern="^(bn|en|sw|es)$")
    country: str = Field(default="BD", pattern="^(BD|KE|MX)$")


class StepIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    index: int = Field(ge=0, le=20)
    done: bool = True


class CaseNoteIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    text: str | None = Field(default=None, max_length=600)
    next_date: str | None = Field(default=None, pattern="^\\d{4}-\\d{2}-\\d{2}$")
    assigned: str | None = Field(default=None, max_length=60)
    status: str | None = Field(default=None, pattern="^(open|rights|papers|office|resolved)$")


@app.post("/v1/goals")
def goal_make(body: GoalIn, authorization: str | None = Header(default=None)):
    """She says a goal; the Navigator turns it into steps from Discover to Grow, each through a HerEvo tool."""
    from . import journey
    owner = _owner(body.session_id, authorization)
    if not (body.text or body.audio):
        raise HTTPException(422, "Send text or audio")
    if rate_limited("goals:" + owner, 20):
        raise HTTPException(429, "Too many new goals. Please wait a few minutes.")
    return _logged("goal", body.lang, body.country, lambda: journey.make_goal(owner, body.text, body.lang, body.country, body.audio, body.mime))


@app.get("/v1/goals")
def goal_list(session_id: str, authorization: str | None = Header(default=None)):
    from . import journey
    return {"goals": journey.goals(_owner(session_id, authorization))}


@app.post("/v1/goals/{gid}/step")
def goal_step(gid: int, body: StepIn, authorization: str | None = Header(default=None)):
    from . import journey
    g = journey.set_step(_owner(body.session_id, authorization), gid, body.index, body.done)
    if not g:
        raise HTTPException(404, "No such goal or step")
    return g


@app.delete("/v1/goals/{gid}")
def goal_drop(gid: int, session_id: str, authorization: str | None = Header(default=None)):
    from . import journey
    journey.drop_goal(_owner(session_id, authorization), gid)
    return {"ok": True}


# My day (to-dos, habits, medicines) and the health check-in: her everyday life, not only her paperwork.

class DaySay(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    text: str = Field(min_length=1, max_length=1500)
    lang: str = Field(default="bn", pattern="^(bn|en|sw|es)$")
    country: str = Field(default="BD", pattern="^(BD|KE|MX)$")


class DayItem(BaseModel):
    kind: str = Field(default="task", pattern="^(task|habit|medicine)$")
    title: str = Field(min_length=1, max_length=140)
    due_on: dt.date | None = None
    time: str | None = Field(default=None, pattern="^([01][0-9]|2[0-3]):[0-5][0-9]$")


class DaySave(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    items: list[DayItem] = Field(min_length=1, max_length=10)
    lang: str = Field(default="bn", pattern="^(bn|en|sw|es)$")
    country: str = Field(default="BD", pattern="^(BD|KE|MX)$")
    source: str = Field(default="text", pattern="^(voice|text)$")


class DayDone(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    done: bool = True
    country: str = Field(default="BD", pattern="^(BD|KE|MX)$")


class CheckinIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    country: str = Field(default="BD", pattern="^(BD|KE|MX)$")
    sleep_h: float | None = Field(default=None, ge=0, le=24)
    water: float | None = Field(default=None, ge=0, le=40)
    mood: str | None = Field(default=None, pattern="^(great|good|okay|low|very_low)$")
    bp_sys: int | None = Field(default=None, ge=50, le=260)
    bp_dia: int | None = Field(default=None, ge=30, le=180)
    symptoms: list[str] = Field(default_factory=list, max_length=19)
    pregnant: bool = False


@app.get("/v1/day")
def day_get(session_id: str, country: str = "BD", authorization: str | None = Header(default=None)):
    """Her day: what is due or late, her habits and medicines, what she did, and her timed plan."""
    from . import day
    return day.today_view(_owner(session_id, authorization), country if country in ("BD", "KE", "MX") else "BD")


@app.post("/v1/day/understand")
def day_understand(body: DaySay, authorization: str | None = Header(default=None)):
    """What she said, as items for her to check first. Nothing is kept until she says yes."""
    from . import day
    _owner(body.session_id, authorization)
    lang = _tool_guard(body.session_id, body.lang)
    return _logged("day", lang, body.country, lambda: day.proposal(body.text, lang, body.country))


@app.post("/v1/day/items")
def day_save(body: DaySave, authorization: str | None = Header(default=None)):
    from . import day
    owner = _owner(body.session_id, authorization)
    if rate_limited("day:" + owner, 120):
        raise HTTPException(429, "Too many items. Please wait a few minutes.")
    try:
        return {"saved": day.save(owner, [{**i.model_dump(), "due_on": i.due_on.isoformat() if i.due_on else None} for i in body.items],
                                  body.lang, body.country, body.source)}
    except ValueError as e:
        raise HTTPException(409, str(e)) from e


@app.post("/v1/day/items/{iid}/done")
def day_done(iid: int, body: DayDone, authorization: str | None = Header(default=None)):
    from . import day
    r = day.set_done(_owner(body.session_id, authorization), iid, body.done, body.country)
    if not r:
        raise HTTPException(404, "No such item")
    return r


@app.delete("/v1/day/items/{iid}")
def day_remove(iid: int, session_id: str, authorization: str | None = Header(default=None)):
    from . import day
    if not day.remove(_owner(session_id, authorization), iid):
        raise HTTPException(404, "No such item")
    return {"ok": True}


@app.get("/v1/checkin")
def checkin_get(session_id: str, country: str = "BD", authorization: str | None = Header(default=None)):
    """Her check-ins of the last two weeks and what HerEvo says about them (fixed rules, never a diagnosis)."""
    from . import checkin
    return checkin.view(_owner(session_id, authorization), country if country in ("BD", "KE", "MX") else "BD")


@app.post("/v1/checkin")
def checkin_save(body: CheckinIn, authorization: str | None = Header(default=None)):
    from . import checkin
    owner = _owner(body.session_id, authorization)
    if rate_limited("checkin:" + owner, 60):
        raise HTTPException(429, "Too many check-ins. Please wait a few minutes.")
    bad = [x for x in body.symptoms if x not in checkin.SYMPTOMS]
    if bad:
        raise HTTPException(422, "Unknown symptom: " + bad[0][:30])
    return checkin.save(owner, body.model_dump(), body.country)


@app.get("/v1/portal")
def portal_view(session_id: str, authorization: str | None = Header(default=None)):
    """The expert & partner portal: cases raised in this programme's group meetings."""
    from . import journey
    return journey.portal(_owner(session_id, authorization))


@app.post("/v1/portal/cases/{cid}")
def portal_note(cid: int, body: CaseNoteIn, authorization: str | None = Header(default=None)):
    import datetime as _dt

    from . import journey
    owner = _owner(body.session_id, authorization)
    nd = _dt.date.fromisoformat(body.next_date) if body.next_date else None
    if not journey.case_note(owner, cid, body.text, nd, body.assigned, body.status):
        raise HTTPException(404, "No such case")
    return journey.portal(owner)


@app.get("/v1/activity")
def activity_feed():
    """The console's table of recent AI sessions: tool, language, model and time. Never words, names or numbers."""
    return db.recent_activity(12)


@app.get("/v1/command")
def command_center():
    """The command center: health, AI operations, knowledge packs and impact. Counts only, no personal data."""
    from . import desk, journey, pilot
    out = journey.command()
    out["helpers"] = desk.stats()  # how fast women are answered by a person
    out["pilot"] = pilot.scorecard()  # do they come back in weeks 2, 6 and 12
    return out


# The web app is served last, so API routes always take priority.
if WEB_DIR.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
