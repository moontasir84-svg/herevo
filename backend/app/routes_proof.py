"""Web routes for witnessed proof: her circle, asking witnesses, the witness's page, issuing and checking proofs."""
from __future__ import annotations

import html
import os

from fastapi import APIRouter, Form, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from . import proofs, sms
from .config import get_settings

router = APIRouter()


def _base(request: Request) -> str:
    return os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/") or str(request.base_url).rstrip("/")


def _owner(session_id: str, authorization: str | None) -> str:
    from .main import _owner as owner
    return owner(session_id, authorization)


def _limited(key: str, limit: int) -> bool:
    from .main import rate_limited
    return rate_limited(key, limit)


class PersonIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    name: str = Field(min_length=1, max_length=40)
    phone: str = Field(min_length=6, max_length=24)
    relation: str | None = Field(default=None, max_length=40)
    country: str = Field(default="BD", max_length=2)


class AskIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    kind: str = Field(pattern=r"^(khata|case|meeting)$")
    ref: str = Field(min_length=1, max_length=40)
    people: list[int] = Field(min_length=1, max_length=3)
    asker: str | None = Field(default=None, max_length=30)
    lang: str = Field(default="bn", max_length=5)


class IssueIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    kind: str = Field(pattern=r"^(khata|case|meeting)$")
    ref: str = Field(min_length=1, max_length=40)
    holder: str | None = Field(default=None, max_length=40)


@router.post("/v1/circle")
def circle_add(body: PersonIn, authorization: str | None = Header(default=None)):
    owner = _owner(body.session_id, authorization)
    if _limited("circle:" + body.session_id, 30):
        raise HTTPException(429, "Too many changes. Please wait.")
    try:
        return proofs.add_person(owner, body.name, body.phone, body.relation, body.country.upper())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/v1/circle")
def circle_list(session_id: str, authorization: str | None = Header(default=None)):
    return {"people": proofs.circle(_owner(session_id, authorization))}


@router.delete("/v1/circle/{cid}")
def circle_remove(cid: int, session_id: str, authorization: str | None = Header(default=None)):
    proofs.remove_person(_owner(session_id, authorization), cid)
    return {"ok": True}


@router.post("/v1/witness/ask")
def witness_ask(body: AskIn, request: Request, authorization: str | None = Header(default=None)):
    owner = _owner(body.session_id, authorization)
    try:
        sent = proofs.ask(owner, body.kind, body.ref, body.people, body.asker or "", body.lang, _base(request))
    except PermissionError as exc:
        raise HTTPException(429, "You have asked many people today. Please try again tomorrow.") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"sent": sent, "requests": proofs.requests_for(owner, body.kind, body.ref)}


@router.get("/v1/witness/status")
def witness_status(session_id: str, kind: str, ref: str, authorization: str | None = Header(default=None)):
    return {"requests": proofs.requests_for(_owner(session_id, authorization), kind, ref)}


@router.post("/v1/proofs")
def proof_issue(body: IssueIn, request: Request, authorization: str | None = Header(default=None)):
    owner = _owner(body.session_id, authorization)
    try:
        return proofs.issue(owner, body.kind, body.ref, body.holder, _base(request))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/v1/proofs")
def proof_list(session_id: str, authorization: str | None = Header(default=None)):
    return {"proofs": proofs.proofs_of(_owner(session_id, authorization))}


@router.post("/v1/proofs/{pid}/revoke")
def proof_revoke(pid: str, session_id: str, authorization: str | None = Header(default=None)):
    if not proofs.revoke(_owner(session_id, authorization), pid):
        raise HTTPException(404, "No such proof")
    return {"ok": True}


@router.get("/v1/proofs/{pid}.json")
def proof_json(pid: str):
    p = proofs.public(pid, count_view=False)
    if not p:
        raise HTTPException(404, "No such proof")
    return p


@router.get("/.well-known/herevo-proof-key")
def proof_key():
    return {"alg": "Ed25519", "key": proofs.public_key(), "how": "Ed25519 over the claim as JSON with sorted keys, "
            "no spaces, UTF-8; signature and key are base64url without padding."}


def _callback_ok(request: Request) -> bool:
    """The SMS and USSD provider calls us with a secret in the URL (?key=…), set as AT_CALLBACK_KEY. Without it,
    anyone could pretend to be a witness's phone. In test mode (all data made up) the simulator needs no key."""
    if get_settings().is_test:
        return True
    want = os.environ.get("AT_CALLBACK_KEY", "")
    import hmac
    return bool(want) and hmac.compare_digest(request.query_params.get("key", ""), want)


@router.post("/v1/sms/inbound")
async def sms_inbound(request: Request):
    """Africa's Talking calls this with each text (form fields: from, to, text): a YES/NO reply, or a keyword."""
    if not _callback_ok(request):
        raise HTTPException(403, "Unknown caller")
    form = await request.form()
    phone, text = str(form.get("from") or ""), str(form.get("text") or "")
    if not phone or not text:
        return {"ok": False}
    res = proofs.answer_text(phone, text, _country_of(phone))
    if not res:
        from . import ussd
        return {"ok": ussd.keyword(phone, text), "keyword": True}
    return {"ok": True}


@router.post("/v1/ussd", response_class=PlainTextResponse)
async def ussd_menu(request: Request):
    """Africa's Talking USSD callback (sessionId, serviceCode, phoneNumber, text). Answers CON … or END …"""
    if not _callback_ok(request):
        raise HTTPException(403, "Unknown caller")
    form = await request.form()
    from . import ussd
    phone = str(form.get("phoneNumber") or "")
    if not phone or _limited_ussd(phone):
        return "END HerEvo is busy. Please try again later."
    return ussd.handle(phone, str(form.get("text") or ""))


def _limited_ussd(phone: str) -> bool:
    from .main import rate_limited
    return rate_limited("ussd:" + phone, 60)


def _country_of(phone: str) -> str:
    p = phone.replace(" ", "")
    return "KE" if p.startswith("+254") else "MX" if p.startswith("+52") else "BD"


@router.get("/v1/sim/sms")
def sim_sms(phone: str):
    """The basic-phone simulator: texts sent to a number. Only in test mode, where every message is made up."""
    if not get_settings().is_test:
        raise HTTPException(404, "Not available")
    return {"messages": sms.outbox_for(phone, _country_of(phone))}


@router.post("/v1/sim/sms/reply")
def sim_reply(phone: str = Form(...), text: str = Form(...)):
    if not get_settings().is_test:
        raise HTTPException(404, "Not available")
    if proofs.answer_text(phone, text, _country_of(phone)):
        return {"ok": True}
    from . import ussd
    return {"ok": ussd.keyword(phone, text)}


# ------------------------------------------------------------------ pages anyone can open on a phone
CSS = """<meta name=viewport content="width=device-width,initial-scale=1"><style>
body{margin:0;background:#101511;color:#f3efe2;font:17px/1.5 system-ui,"Noto Sans Bengali",sans-serif}
main{max-width:560px;margin:0 auto;padding:28px 20px}h1{font-size:24px;margin:0 0 6px}.muted{color:#b9c8bd}
.card{background:#1a241d;border:1px solid #2e4236;border-radius:16px;padding:18px;margin:16px 0}
.ok{color:#8fe3a6}.bad{color:#ff9b8f}button{font:inherit;font-weight:700;border:0;border-radius:12px;padding:14px 22px;margin:6px 8px 0 0}
.yes{background:#9be15d;color:#14210f}.no{background:#3a2a28;color:#ffd9d3}code{word-break:break-all;font-size:13px;color:#b9c8bd}
dt{color:#b9c8bd;font-size:14px;margin-top:10px}dd{margin:0;font-weight:600}</style>"""
W_T = {
    "bn": ("{who} আপনাকে একটি কথা নিশ্চিত করতে বলছেন", "এটা কি সত্যি?", "হ্যাঁ, সত্যি", "না", "ধন্যবাদ। আপনার উত্তর রাখা হলো।",
           "এই অনুরোধের উত্তর আগেই দেওয়া হয়েছে বা মেয়াদ শেষ।"),
    "en": ("{who} asks you to confirm something", "Is this true?", "Yes, it is true", "No", "Thank you. Your answer is recorded.",
           "This request was already answered or has expired."),
    "sw": ("{who} anakuomba uthibitishe jambo", "Je, ni kweli?", "Ndiyo, ni kweli", "Hapana", "Asante. Jibu lako limehifadhiwa.",
           "Ombi hili limeshajibiwa au muda wake umeisha."),
    "es": ("{who} le pide confirmar algo", "¿Es verdad?", "Sí, es verdad", "No", "Gracias. Su respuesta quedó registrada.",
           "Esta solicitud ya fue respondida o venció."),
}


@router.get("/w/{token}", response_class=HTMLResponse)
def witness_page(token: str):
    req = proofs.by_token(token)
    if not req:
        raise HTTPException(404, "Not found")
    t = W_T.get(req["lang"], W_T["en"])
    if req["status"] != "sent":
        return HTMLResponse(f"<!doctype html><html lang={req['lang']}>{CSS}<main><h1>HerEvo</h1><p>{t[5]}</p></main>")
    return HTMLResponse(f"""<!doctype html><html lang={req['lang']}><title>HerEvo</title>{CSS}<main>
<h1>{html.escape(t[0].format(who=req['asker'] or ''))}</h1><div class=card><p style="font-size:20px">“{html.escape(req['statement'])}”</p>
<p class=muted>{t[1]}</p><form method=post><button class=yes name=answer value=yes>{t[2]}</button>
<button class=no name=answer value=no>{t[3]}</button></form></div><p class=muted>HerEvo · herevo.onrender.com</p></main>""")


@router.post("/w/{token}", response_class=HTMLResponse)
def witness_answer(token: str, answer: str = Form(...)):
    req = proofs.by_token(token)
    if not req:
        raise HTTPException(404, "Not found")
    t = W_T.get(req["lang"], W_T["en"])
    done = proofs.answer_token(token, answer == "yes")
    return HTMLResponse(f"<!doctype html><html lang={req['lang']}>{CSS}<main><h1>HerEvo</h1><p>{t[4] if done else t[5]}</p></main>")


FLAG_EN = {"self": "her own phone: not counted", "reciprocal": "she and this witness confirmed for each other: counts half",
           "closed": "part of a small circle that confirms only itself: counts a quarter",
           "busy": "confirms for many people: counts half", "batch": "answered many requests within minutes: counts half"}
KIND_EN = {"saving": "Saving", "repayment": "Loan repayment", "loan": "Loan", "income": "Income", "expense": "Expense",
           "promise": "Promise", "threat": "Threat", "land": "Land", "event": "Event", "office_fee": "Office fee",
           "bribe_ask": "Bribe asked", "paper": "Paper", "health": "Health"}


@router.get("/v", response_class=HTMLResponse)
def verifier():
    """The offline checker: one page with HerEvo's public key inside, cached by the app so it works with no signal."""
    from pathlib import Path
    page = (Path(__file__).resolve().parents[2] / "web" / "verify.html").read_text(encoding="utf-8")
    return HTMLResponse(page.replace("__HEREVO_KEY__", proofs.public_key()), headers={"Cache-Control": "no-cache"})


@router.get("/p/{pid}", response_class=HTMLResponse)
def proof_page(pid: str):
    p = proofs.public(pid)
    if not p:
        return HTMLResponse(f"<!doctype html>{CSS}<main><h1>No such proof</h1><p class=bad>HerEvo has no proof with this number.</p></main>", 404)
    c = p["claim"]
    good = p["valid"] and not p["revoked"] and p["record_unchanged"]
    head = ("<p class=ok style='font-size:20px;font-weight:700'>✓ Genuine · সঠিক</p>" if good else
            "<p class=bad style='font-size:20px;font-weight:700'>✗ " + ("Revoked by her · তিনি বাতিল করেছেন" if p["revoked"] else
            "The record has changed since · রেকর্ড বদলেছে" if not p["record_unchanged"] else "Signature does not match · স্বাক্ষর মেলে না") + "</p>")
    amount = f"{c['amount']:,.0f} {c.get('currency') or ''}" if c.get("amount") is not None else "—"
    wit = "".join(f"<li>Witness {w['w']}{' (' + html.escape(w['relation']) + ')' if w.get('relation') else ''}: confirmed from "
                  f"their own phone by {html.escape(w['via'] or 'phone')}, {w['at'][:10]}"
                  + "".join(f" · <span class=bad>{FLAG_EN[f]}</span>" for f in (w.get("flags") or (["busy"] if w.get("busy") else [])) if f in FLAG_EN)
                  + "</li>" for w in c["witnesses"])
    ind = c.get("independence")
    ind_html = (f"<dt>Independence {ind}%</dt><dd style='font-weight:400'>How much these confirmations are worth after "
                f"HerEvo's checks for collusion (friends confirming each other, closed circles, witnesses who confirm for "
                f"many people). 100% means fully independent.</dd>") if ind is not None else ""
    return HTMLResponse(f"""<!doctype html><html lang=en><title>HerEvo proof {html.escape(c['id'])}</title>{CSS}<main>
<h1>HerEvo proof {html.escape(c['id'])}</h1>{head}<div class=card><dl>
<dt>What is proven</dt><dd>{KIND_EN.get(c.get('kind'), c.get('kind') or c['subject']).title()}{': ' + amount if amount != '—' else ''}</dd>
<dt>Date</dt><dd>{html.escape(str(c.get('date') or '—'))}</dd><dt>Country</dt><dd>{html.escape(str(c.get('country') or '—'))}</dd>
{f"<dt>Holder</dt><dd>{html.escape(c['holder'])}</dd>" if c.get('holder') else ''}
<dt>Confirmed by {len(c['witnesses'])} {'person' if len(c['witnesses']) == 1 else 'people'}</dt><dd><ul style="padding-left:18px;font-weight:400">{wit}</ul></dd>
{ind_html}<dt>Issued</dt><dd>{c['issued_at'][:10]}</dd></dl></div>
<div class=card><p class=muted style="font-size:14px">Signed by HerEvo with Ed25519. Check it yourself: the claim is at
<code>/v1/proofs/{html.escape(c['id'])}.json</code>, the key at <code>/.well-known/herevo-proof-key</code>.
Her words and the witnesses' numbers are never part of a proof.</p><code>sig {html.escape(p['signature'][:44])}…</code></div>
<p class=muted>HerEvo · herevo.onrender.com</p></main>""")
