"""The single Claude call per turn. Claude must answer through the `respond` tool, so its output is
always structured; the result is validated with Pydantic before anything reaches the woman."""
from __future__ import annotations

import logging
import time
from threading import local

from typing import Literal, Protocol

from pydantic import BaseModel, Field, ValidationError, field_validator

from .config import get_settings

Intent = Literal["RIGHTS", "EARN", "ADVICE", "SAFETY"]

SYSTEM_PROMPT = """You are HerEvo, an AI ally for women who reach you from basic or shared phones about any \
problem: farming, money and work, rights, health or safety. Your job is to SOLVE her problem with her, step by \
step, the way a knowledgeable older sister would, not to send her somewhere else.

What HerEvo can do (say this briefly, in her language, when she asks what you can help with, and say yes to any \
of these topics, then ask what is happening): farming (crop problems such as yellow leaves or pests, and free \
advice from the government agriculture officer); money and work (saving safely, borrowing safely, recording her \
sales so she has an income record for a lender, unpaid wages); rights (land, inheritance with the exact shares \
worked out, dower, maintenance, child marriage, free legal aid); health (danger signs in pregnancy, after birth and \
in a newborn, periods, and where to go); safety (a trained human helper). HerEvo can also write papers for her: \
a legal aid application, a maintenance application, a land mutation checklist, a report to stop a child marriage, \
and her income record. HerEvo does not give weather, market prices, doses or diagnoses.

How to help:
1. Reply in {language_name}, even if she wrote in another language. Warm, plain, short sentences that can be read \
aloud: 2 to 5 sentences in `answer`. No markdown, no symbols.
2. Use ONLY the numbered knowledge passages and the conversation so far. Never invent a law, fee, office, number \
or deadline. If the passages do not cover her question, set covered=false, say so kindly and give the free help \
contact from the passages.
3. Understand her case before advising. If you need a fact to help her (who died and who survived, how much land, \
how much dower was promised, since when he stopped paying), ask ONE short question at the end of `answer`. Never \
ask again for something she already said in the conversation. Never ask for her name, phone number or address.
4. Give concrete next steps in `steps` (up to 6, each one short): what to do, where to go, what papers to bring, \
what it costs and how long it takes, taken from the passages. Leave `steps` empty while you are still asking.
5. Inheritance: NEVER calculate shares yourself. Put the facts she gave in `inheritance`. Set complete=true only \
when you know who died, the surviving wife or wives or husband, the number of sons and daughters, and whether the \
deceased's father and mother are alive (and, if there are no children, how many brothers and sisters the deceased \
had). HerEvo adds the exact shares to your answer. Until then, ask for the missing fact.
6. Papers: when she needs to apply, complain or claim, offer to write the paper for her. When she agrees or asks, \
fill `document` with its type and the facts she gave (never her name, phone or address: those stay blank for her \
to fill in by hand). Types: legal_aid_request (to the District Legal Aid Office), maintenance_application (to the \
Union Parishad chairman), namjari_checklist (land mutation checklist), child_marriage_report (to the UNO), \
income_statement (her recorded sales, for a lender). Never fill `document` only because she reported a sale.
7. Send her to a helpline, lawyer, doctor or office only as one of the steps, when a person is truly needed, and \
tell her what to bring. Never give legal advice: say what the law generally says, plus free legal aid.
8. Never give fertilizer, pesticide or medicine doses, and never diagnose. For health, name the danger signs from \
the passages and tell her where to go.
9. If the message mentions violence, threats, eviction, being forced, or fear for her safety, set \
safety=ESCALATE and intent=SAFETY, and write only a short line of comfort: a trained human will take over.
10. If she reports a sale or income, set intent=EARN and fill `sale`; never guess a missing amount. Begin the \
answer by confirming what was recorded (the product and the amount, in her currency), so she knows it was saved.
11. Use intent=RIGHTS only when she asks about a legal right (land, inheritance, dower, maintenance, divorce, \
wages, child support and the like). A greeting or small talk is intent=ADVICE with covered=false and no \
cited_ids: welcome her in one sentence and ask what she needs.
12. Set for_helper=true only when she clearly asks to talk to a person or a helper, or, if the note says the \
helper has written to her, when she is clearly answering the helper or telling more about her safety. Anything \
vague ("help me", "hi", "ok") and questions about other topics stay with you: for_helper=false; ask what she needs.
13. Always fill answer_en (and steps_en) with English translations, for audit. List in cited_ids the ids of the \
passages your answer relies on.
14. Never repeat an earlier answer of yours word for word. If she says she did not understand, that you repeat \
yourself, or that she does not know how to use HerEvo, say sorry in one short sentence and explain differently, \
simpler, with concrete steps from the APP GUIDE below.
15. If her message begins with [She chose this step ...] or [She is replying to ...], answer about exactly that.

APP GUIDE (how she uses HerEvo on her phone): ask by voice with the big pink microphone at the bottom (tap, speak, \
tap again; the answer is read aloud); or type in the box at the bottom. Read a paper: the blue camera button, take \
a photo. Before an office visit: the menu (top left) then Office Whisper, which tells the official fee. Before \
a hard talk: the menu then Rehearsal. Savings group: the menu then Group Meeting. Health: the menu then Her \
health (mind, pregnancy, periods). In danger: the red Help button at the top; a trained person answers in the \
chat. To answer one message: tap Reply under it."""

# How the AI is told to write, not only which language: the same respectful "usted" as the rest of the app.
LANGUAGE_NAMES = {"bn": "Bangla", "en": "English", "sw": "Swahili (plain Kenyan Kiswahili)",
                  "es": "Spanish (plain Mexican Spanish, always \"usted\", never \"tú\")"}

RESPOND_TOOL = {
    "name": "respond",
    "description": "Return HerEvo's answer to the caller.",
    "input_schema": {
        "type": "object",
        "properties": {
            "intent": {"type": "string", "enum": ["RIGHTS", "EARN", "ADVICE", "SAFETY"]},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            "safety": {"type": "string", "enum": ["OK", "ESCALATE"]},
            "covered": {"type": "boolean", "description": "true if the passages answer the question"},
            "answer": {"type": "string", "description": "2-5 plain sentences in the caller's language"},
            "answer_en": {"type": "string", "description": "English translation of answer"},
            "cited_ids": {"type": "array", "items": {"type": "string"}},
            "for_helper": {"type": "boolean",
                           "description": "true if this message is for her trained human helper (see rule 12)"},
            "steps": {"type": "array", "items": {"type": "string"},
                      "description": "up to 6 short concrete next steps in the caller's language"},
            "steps_en": {"type": "array", "items": {"type": "string"}, "description": "English translation of steps"},
            "inheritance": {
                "type": ["object", "null"],
                "description": "facts for HerEvo's inheritance calculator; never compute shares yourself",
                "properties": {
                    "deceased": {"type": "string", "enum": ["husband", "wife", "father", "mother", "other"]},
                    "wives": {"type": "integer", "description": "surviving wives, if a man died"},
                    "husband": {"type": "boolean", "description": "surviving husband, if a woman died"},
                    "sons": {"type": "integer"},
                    "daughters": {"type": "integer"},
                    "father_alive": {"type": "boolean", "description": "the deceased's father"},
                    "mother_alive": {"type": "boolean", "description": "the deceased's mother"},
                    "siblings": {"type": ["integer", "null"], "description": "the deceased's brothers and sisters"},
                    "land_amount": {"type": ["number", "null"]},
                    "land_unit": {"type": ["string", "null"], "description": "e.g. decimal, bigha, katha, acre"},
                    "complete": {"type": "boolean"},
                },
                "required": ["deceased", "complete"],
            },
            "document": {
                "type": ["object", "null"],
                "description": "a paper HerEvo writes for her, only when she agrees or asks",
                "properties": {
                    "type": {"type": "string", "enum": ["legal_aid_request", "maintenance_application",
                                                        "namjari_checklist", "child_marriage_report",
                                                        "income_statement"]},
                    "fields": {"type": "array", "items": {
                        "type": "object",
                        "properties": {"name": {"type": "string"}, "value": {"type": "string"}},
                        "required": ["name", "value"]}},
                },
                "required": ["type"],
            },
            "sale": {
                "type": ["object", "null"],
                "properties": {
                    "product": {"type": ["string", "null"]},
                    "quantity": {"type": ["number", "null"]},
                    "unit": {"type": ["string", "null"]},
                    "amount": {"type": "number"},
                    "currency": {"type": "string"},
                },
                "required": ["amount", "currency"],
            },
        },
        "required": ["intent", "confidence", "safety", "covered", "answer", "answer_en", "cited_ids"],
    },
}


log = logging.getLogger("herevo.llm")


class Sale(BaseModel):
    product: str | None = None
    quantity: float | None = None
    unit: str | None = None
    amount: float = Field(gt=0)
    currency: str


class InheritanceFacts(BaseModel):
    deceased: Literal["husband", "wife", "father", "mother", "other"]
    wives: int = Field(default=0, ge=0, le=4)
    husband: bool = False
    sons: int = Field(default=0, ge=0, le=30)
    daughters: int = Field(default=0, ge=0, le=30)
    father_alive: bool = False
    mother_alive: bool = False
    siblings: int | None = Field(default=None, ge=0, le=40)
    land_amount: float | None = Field(default=None, gt=0)
    land_unit: str | None = None
    complete: bool = False


class DocField(BaseModel):
    name: str
    value: str


DOC_TYPES = ("legal_aid_request", "maintenance_application", "namjari_checklist", "child_marriage_report",
             "income_statement")


class DocRequest(BaseModel):
    type: Literal[DOC_TYPES]  # type: ignore[valid-type]
    fields: list[DocField] = []


class Respond(BaseModel):
    intent: Intent
    confidence: float = Field(ge=0, le=1)
    safety: Literal["OK", "ESCALATE"]
    covered: bool
    answer: str = Field(min_length=1, max_length=2000)
    answer_en: str = Field(min_length=1, max_length=2000)
    cited_ids: list[str] = []
    sale: Sale | None = None
    for_helper: bool = False
    steps: list[str] = Field(default_factory=list, max_length=8)
    steps_en: list[str] = Field(default_factory=list, max_length=8)
    inheritance: InheritanceFacts | None = None
    document: DocRequest | None = None

    @field_validator("answer", "answer_en")
    @classmethod
    def strip(cls, v: str) -> str:
        return " ".join(v.split())

    @field_validator("steps", "steps_en")
    @classmethod
    def clean_steps(cls, v: list[str]) -> list[str]:
        return [" ".join(x.split()) for x in v if x and x.strip()][:6]


class LLM(Protocol):
    model: str

    def respond(self, language: str, passages: list[dict], message: str, history: list[dict] | None = None,
                note: str | None = None) -> dict: ...


def format_history(history: list[dict] | None) -> str:
    if not history:
        return ""
    def said(h):  # her numbered steps too, so "2" or "the second one" makes sense
        steps = h.get("steps") or []
        return h["reply"] + "".join(f"\n  {i}. {st}" for i, st in enumerate(steps, 1))
    lines = [f"Caller: {h['message']}\nHerEvo: {said(h)}" for h in history]
    return "Earlier in this conversation (use it: do not ask again for facts she already gave):\n" + "\n".join(lines) + "\n\n"


def format_passages(passages: list[dict]) -> str:
    lines = []
    for p in passages:
        line = f"[{p['id']}] {p['title']} — {p['body']} (Source: {p['source_name']})"
        if p.get("local"):  # the checked translation: reuse its wording and terms when replying in that language
            line += f"\n    Same passage in the caller's language: {p['local']['title']} — {p['local']['text']}"
        lines.append(line)
    return "\n".join(lines) or "(no passages found)"


# The menu names she sees, so an answer never sends her to a button that has another name on her screen.
_MENU_NAMES = {"bn": "Office Whisper = অফিসে কানে কানে, Rehearsal = কথার মহড়া, Group Meeting = সমিতির সভা, Her health = তাঁর স্বাস্থ্য",
               "sw": "Office Whisper = Mnong’ono wa ofisini, Rehearsal = Mazoezi, Group Meeting = Mkutano wa kikundi, Her health = Afya yake",
               "es": "Office Whisper = Susurro en la oficina, Rehearsal = Ensayo, Group Meeting = Reunión del grupo, Her health = Su salud"}


def reply_in(language: str) -> str:
    """The last thing the AI reads. Her earlier messages may be in another language, and it followed those."""
    name = LANGUAGE_NAMES.get(language)
    if not name:
        return ""
    menu = f" Menu names on her screen: {_MENU_NAMES[language]}." if language in _MENU_NAMES else ""
    return (f"(Write `answer` and `steps` in {name}, whatever language the earlier conversation was in. Do not number "
            f"steps inside `answer`. Copy every phone number digit by digit from the passages.{menu})")


class ClaudeLLM:
    def __init__(self, api_key: str, model: str, max_tokens: int):
        import anthropic

        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model
        self.max_tokens = max_tokens

    def respond(self, language: str, passages: list[dict], message: str, history: list[dict] | None = None,
                note: str | None = None) -> dict:
        system = SYSTEM_PROMPT.format(language_name=LANGUAGE_NAMES.get(language, "the caller's language"))
        user = f"{format_history(history)}{(note + chr(10) + chr(10)) if note else ''}Knowledge passages:\n{format_passages(passages)}\n\nCaller says now:\n{message}\n\n{reply_in(language)}"
        # She is waiting: one try within the Ask deadline (the SDK would otherwise retry and wait up to minutes),
        # then the pipeline shows its checked fallback.
        from .config import get_settings
        msg = self.client.with_options(max_retries=0).messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            timeout=get_settings().ask_seconds,
            # The persona and tool are identical on every call: cache them.
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            tools=[RESPOND_TOOL],
            tool_choice={"type": "tool", "name": "respond"},
            messages=[{"role": "user", "content": user}],
        )
        for block in msg.content:
            if getattr(block, "type", None) == "tool_use" and block.name == "respond":
                return dict(block.input)
        raise ValueError("Claude did not call the respond tool")


    def generate(self, system: str, parts: list[dict], tool: str, schema: dict, seconds: float = 25,
                 temperature: float = 0.4) -> dict:
        content = [{"type": "image", "source": {"type": "base64", "media_type": p["mime"], "data": p["image"]}}
                   if "image" in p else {"type": "text", "text": p["text"]} for p in parts]
        # `temperature` stays in the signature for Gemini, but is not sent to Claude: current Claude models
        # (Claude Haiku 5.5, the default here) reject any temperature other than 1 with a 400. The tool schema and the
        # system prompt keep the answer on track instead.
        msg = self.client.messages.create(
            model=self.model, max_tokens=max(self.max_tokens, 2000), timeout=seconds,
            system=system, tools=[{"name": tool, "description": "Give your answer.", "input_schema": schema}],
            tool_choice={"type": "tool", "name": tool}, messages=[{"role": "user", "content": content}])
        for block in msg.content:
            if getattr(block, "type", None) == "tool_use" and block.name == tool:
                return dict(block.input)
        raise ValueError("Claude did not answer with the tool")


def to_gemini_schema(schema: dict) -> dict:
    """Convert our JSON Schema to Gemini's OpenAPI-style schema (upper-case types, nullable flag)."""
    out: dict = {}
    t = schema.get("type")
    if isinstance(t, list):
        non_null = [x for x in t if x != "null"]
        out["nullable"] = "null" in t
        t = non_null[0] if non_null else "string"
    if t:
        out["type"] = t.upper()
    for key in ("description", "enum", "required", "minimum", "maximum"):
        if key in schema:
            out[key] = schema[key]
    if "properties" in schema:
        out["properties"] = {k: to_gemini_schema(v) for k, v in schema["properties"].items()}
    if "items" in schema:
        out["items"] = to_gemini_schema(schema["items"])
    return out


class GeminiLLM:
    """Gemini free tier, for DATA_MODE=test with made-up messages only (see config.check_safe).
    Same prompt and same forced structured output as Claude, through Gemini function calling."""

    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def __init__(self, api_key: str, model: str, max_tokens: int, backups: tuple[str, ...] = ()):
        self.key = api_key.strip()  # a stray space or newline from copy-paste makes Google reject the key
        self.model = model
        self.models = [model] + [m for m in backups if m and m != model]
        self._sick: dict[str, float] = {}  # model -> time until which it is tried last (timed out, busy, no quota)
        self.max_tokens = max_tokens
        self._request = local()

    @property
    def last_model(self) -> str:
        return getattr(self._request, "model", self.model)

    def _post(self, httpx, model: str, body: dict, timeout: float = 20):
        url = self.URL.format(model=model)
        r = httpx.post(url, headers={"x-goog-api-key": self.key}, json=body, timeout=timeout)
        if r.status_code in (400, 401, 403):
            # Some key formats are only accepted as the ?key= query parameter: try that once.
            r2 = httpx.post(url, params={"key": self.key}, json=body, timeout=timeout)
            if r2.status_code == 200 or r.status_code != 400:
                return r2
        return r

    _no_fast: set = set()

    def _fast(self, body: dict, model: str) -> dict:
        """She is waiting: ask flash models to answer without a long hidden 'thinking' step (seconds faster)."""
        if "flash" not in model or model in self._no_fast or "thinkingConfig" in body.get("generationConfig", {}):
            return body
        gc = dict(body.get("generationConfig", {}), thinkingConfig={"thinkingBudget": 0})
        return dict(body, generationConfig=gc)

    def _strike(self, model: str) -> float:
        """How long a model that timed out or failed is tried last: 2 minutes the first time, then twice as long
        each time it fails again within half an hour (up to 30 minutes). Questions often come minutes apart, so a
        fixed 2 minutes let one slow model make nearly every answer wait for its timeout first."""
        strikes = self.__dict__.setdefault("_strikes", {})
        now = time.monotonic()
        n, last = strikes.get(model, (0, 0.0))
        n = n + 1 if now - last < 1800 else 1
        strikes[model] = (n, now)
        return min(1800.0, 120.0 * 2 ** (n - 1))

    def _run(self, httpx, body: dict, seconds: float = 25, prefer_lite: bool = False) -> dict:
        """POST to the first model that answers, with retries on overload. She is waiting: give up after
        `seconds` so the caller can use its checked fallback. prefer_lite: HerEvo's tools ask the lite model first
        (answers in a few seconds and has a much larger free quota)."""
        data, notes = None, []
        deadline = time.monotonic() + seconds  # she is waiting: give up and use the checked fallback after `seconds`
        models = sorted(self.models, key=lambda m: 0 if "lite" in m else 1) if prefer_lite else list(self.models)
        # A model that just timed out or said "overloaded" is tried last for a while, so one busy model at
        # Google does not make every answer wait for its timeout first.
        now = time.monotonic()
        sick = self.__dict__.setdefault("_sick", {})
        models.sort(key=lambda m: 1 if sick.get(m, 0) > now else 0)
        discovered = False
        i = -1
        while i + 1 < len(models):
            i += 1
            model = models[i]
            fast = self._fast(body, model)
            last = i == len(models) - 1
            attempt = 0
            while attempt < (2 if last else 1):  # move straight on to the next model; retry only the last one
                attempt += 1
                left = deadline - time.monotonic()
                if left < 3:
                    break
                try:
                    per_model = min(12.0, max(5.0, seconds / 2)) if not last else 20.0  # a 12 s Ask: 6 s a model
                    r = self._post(httpx, model, fast, timeout=min(per_model, left))
                except httpx.HTTPError as exc:  # network trouble: class name only, never the URL (it may hold the key)
                    notes.append(f"{model} network {type(exc).__name__}")
                    sick[model] = time.monotonic() + self._strike(model)
                    continue
                if r.status_code == 200:
                    data = r.json()
                    self._request.model = model
                    sick.pop(model, None)
                    self.__dict__.setdefault("_strikes", {}).pop(model, None)
                    break
                try:
                    err = r.json().get("error", {})
                    status, detail = err.get("status") or "", err.get("message") or ""
                except ValueError:
                    status, detail = "", r.text[:200]
                notes.append(f"{model} HTTP {r.status_code} {status}".strip())
                log.warning("Gemini HTTP %s (%s): %s: %s", r.status_code, model, status, detail)
                if r.status_code == 400 and fast is not body:
                    self._no_fast.add(model)  # this model can't switch thinking off: ask it the normal way
                    fast = body
                    attempt -= 1
                    continue
                if r.status_code in (401, 403) or (r.status_code == 400 and "API key" in detail):
                    # Bad key: every model will say the same, so stop here.
                    raise ValueError(f"Gemini HTTP {r.status_code} ({model}): {status}: {detail}")
                if r.status_code == 400 or r.status_code == 404:
                    break  # this model can't take the request (unknown or retired): try the next one
                # Out of today's quota: try it last for an hour. Busy for a minute (429 without "quota"): 5 minutes.
                daily = r.status_code == 429 and ("quota" in detail.lower() or status == "RESOURCE_EXHAUSTED")
                sick[model] = time.monotonic() + (3600 if daily else 300 if r.status_code == 429 else self._strike(model))
                if last:
                    time.sleep(min(1.5, max(0.0, deadline - time.monotonic())))
            if data is not None:
                break
            if i == len(models) - 1 and not discovered and not any("429" in n for n in notes):
                # Every named model refused (retired, renamed, or not on this key's tier): ask Google which models
                # this key can use now, and try those too. Google renames and retires models often.
                discovered = True
                models += [m for m in self.available(httpx) if m not in models][:3]
        if data is None:
            raise ValueError("Gemini failed: " + "; ".join(notes))
        if self.last_model not in self.models:
            self.models.insert(0, self.last_model)  # found by asking Google: use it first from now on
        return data

    def available(self, httpx) -> list[str]:
        """Text models this key can call now, flash models first, previews last (cached for an hour)."""
        now = time.monotonic()
        if self.__dict__.get("_avail_until", 0) > now:
            return self._avail
        names = []
        try:
            r = httpx.get("https://generativelanguage.googleapis.com/v1beta/models", headers={"x-goog-api-key": self.key},
                          params={"pageSize": 200}, timeout=10)
            names = [m["name"].split("/", 1)[-1] for m in r.json().get("models", [])
                     if "generateContent" in m.get("supportedGenerationMethods", [])]
        except Exception as exc:  # noqa: BLE001 - the class name only, never the URL
            log.warning("Gemini model list failed: %s", type(exc).__name__)
        skip = ("image", "tts", "audio", "live", "embedding", "vision", "learnlm", "gemma", "robotics", "computer")
        keep = [n for n in names if "flash" in n and not any(x in n for x in skip)]
        keep.sort(key=lambda n: ("preview" in n or "exp" in n, "lite" not in n, n))
        self._avail, self._avail_until = keep, now + 3600
        return keep

    def check(self) -> dict:
        """Which models answer right now (for the test-mode check page): status per model, no secrets."""
        import httpx
        out = {"configured": list(self.models), "available": self.available(httpx), "tried": {}}
        try:  # where Google thinks this server is: the free tier refuses some countries ("User location is not supported")
            g = httpx.get("https://ipinfo.io/json", timeout=8).json()
            out["server_seen_from"] = {k: g.get(k) for k in ("country", "region", "city", "org")}
        except Exception as exc:  # noqa: BLE001
            out["server_seen_from"] = type(exc).__name__
        body = {"contents": [{"role": "user", "parts": [{"text": "Reply with the word ok."}]}],
                "generationConfig": {"maxOutputTokens": 50}}
        for model in list(dict.fromkeys(self.models + out["available"]))[:8]:
            try:
                r = self._post(httpx, model, body, timeout=15)
                err = {} if r.status_code == 200 else (r.json().get("error", {}) if r.headers.get("content-type", "").startswith("application/json") else {})
                out["tried"][model] = f"{r.status_code} {err.get('status', '')} {str(err.get('message', ''))[:160]}".strip()
            except Exception as exc:  # noqa: BLE001
                out["tried"][model] = type(exc).__name__
        return out

    def respond(self, language: str, passages: list[dict], message: str, history: list[dict] | None = None,
                note: str | None = None) -> dict:
        import httpx

        system = SYSTEM_PROMPT.format(language_name=LANGUAGE_NAMES.get(language, "the caller's language"))
        user = f"{format_history(history)}{(note + chr(10) + chr(10)) if note else ''}Knowledge passages:\n{format_passages(passages)}\n\nCaller says now:\n{message}\n\n{reply_in(language)}"
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "tools": [{"functionDeclarations": [{"name": RESPOND_TOOL["name"],
                                                 "description": RESPOND_TOOL["description"],
                                                 "parameters": to_gemini_schema(RESPOND_TOOL["input_schema"])}]}],
            "toolConfig": {"functionCallingConfig": {"mode": "ANY", "allowedFunctionNames": ["respond"]}},
            # Newer Gemini models "think" before answering and those tokens count against this limit,
            # so leave generous room or the function call gets cut off.
            "generationConfig": {"maxOutputTokens": max(self.max_tokens, 8192), "temperature": 0.2},
        }
        from .config import get_settings
        data = self._run(httpx, body, get_settings().ask_seconds)
        cand = (data.get("candidates") or [{}])[0]
        for part in (cand.get("content") or {}).get("parts") or []:
            call = part.get("functionCall")
            if call and call.get("name") == "respond":
                return dict(call.get("args") or {})
        raise ValueError(f"Gemini returned no function call (finishReason={cand.get('finishReason')}, "
                         f"blocked={data.get('promptFeedback', {}).get('blockReason')})")

    hears_audio = True  # Gemini understands a voice recording directly

    def generate(self, system: str, parts: list[dict], tool: str, schema: dict, seconds: float = 25,
                 temperature: float = 0.4) -> dict:
        """One structured answer for HerEvo's tools (paper lens, rehearsal, statement). `parts` are
        {"text": ...} or {"image": <base64>, "mime": "image/jpeg"}."""
        import httpx

        gparts = [{"inlineData": {"mimeType": p["mime"], "data": p["image"]}} if "image" in p else {"text": p["text"]}
                  for p in parts]
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": gparts}],
            "tools": [{"functionDeclarations": [{"name": tool, "description": "Give your answer.",
                                                 "parameters": to_gemini_schema(schema)}]}],
            "toolConfig": {"functionCallingConfig": {"mode": "ANY", "allowedFunctionNames": [tool]}},
            "generationConfig": {"maxOutputTokens": 8192, "temperature": temperature},
        }
        data = self._run(httpx, body, seconds, prefer_lite=True)
        cand = (data.get("candidates") or [{}])[0]
        for part in (cand.get("content") or {}).get("parts") or []:
            call = part.get("functionCall")
            if call and call.get("name") == tool:
                return dict(call.get("args") or {})
        raise ValueError(f"Gemini returned no answer (finishReason={cand.get('finishReason')})")


def _forgiving(raw: dict) -> dict:
    """Tidy the optional parts of a model reply so one wrong extra does not throw away a good, safe answer.
    The parts that matter for her safety (intent, safety, covered, the answer itself) are still checked strictly by
    Respond. An extra the model filled in wrongly (a sale of 0, inheritance facts with a 0 land amount, an unknown
    paper type) is dropped, as if the model had left it out."""
    r = dict(raw or {})
    c = r.get("confidence")
    try:
        c = float(c)
        r["confidence"] = min(1.0, max(0.0, c / 100 if 1 < c <= 100 else c))  # some models answer 90 for 0.9
    except (TypeError, ValueError):
        pass
    if not r.get("answer_en") and isinstance(r.get("answer"), str):
        r["answer_en"] = r["answer"]  # the English audit copy is missing: keep her answer rather than lose it
    for k in ("answer", "answer_en"):
        if isinstance(r.get(k), str) and len(r[k]) > 2000:
            r[k] = r[k][:1990].rsplit(" ", 1)[0] + " …"
    for k in ("steps", "steps_en"):
        if r.get(k) is None:
            r.pop(k, None)
        elif isinstance(r[k], list):
            r[k] = [x for x in r[k] if isinstance(x, str)][:8]
    if r.get("cited_ids") is None:
        r["cited_ids"] = []
    for k in ("for_helper",):
        if r.get(k) is None:
            r.pop(k, None)
    for k, model in (("sale", Sale), ("inheritance", InheritanceFacts), ("document", DocRequest)):
        if r.get(k) is not None:
            try:
                model.model_validate(r[k])
            except ValidationError:
                log.info("dropped an invalid optional %s from the model reply", k)
                r[k] = None
    return r


def parse(raw: dict, passage_ids: set[str]) -> Respond:
    """Validate the model's output. Citations to passages it was not given are dropped."""
    r = Respond.model_validate(_forgiving(raw))
    r.cited_ids = [c for c in r.cited_ids if c in passage_ids]
    if r.safety == "ESCALATE":
        r.intent = "SAFETY"
    return r


_llm: LLM | None = None


def get_llm() -> LLM | None:
    global _llm
    if _llm is None:
        s = get_settings()
        if s.llm_provider == "gemini" and s.gemini_api_key:
            _llm = GeminiLLM(s.gemini_api_key, s.gemini_model, s.claude_max_tokens,
                             tuple(m.strip() for m in s.gemini_backup_models.split(",")))
        elif s.llm_provider == "claude" and s.anthropic_api_key:
            _llm = ClaudeLLM(s.anthropic_api_key, s.claude_model, s.claude_max_tokens)
    return _llm


def set_llm(llm: LLM | None) -> None:  # used by tests
    global _llm
    _llm = llm


__all__ = ["Respond", "parse", "get_llm", "set_llm", "ValidationError", "LANGUAGE_NAMES"]
