"""The helper desk: what makes the human safety net fast, multilingual and accountable.

A trained helper answers women from a Telegram group. Three things decide whether that works at 2 am:

1. Language. A helper in Dhaka may not read Swahili; a volunteer may write English to a woman who reads only
   Bangla. Her messages reach the helper with an English translation, and the helper's reply reaches her in her
   own language (both the original and the translation go through the same safety checks).
2. The first words. A new case comes with a one-line summary and three replies written for this woman, in her
   language, following safe-messaging rules; the helper can send one with a single tap, or write their own.
3. Nobody waits unnoticed. A case with no reply after 5 minutes pings the helpers again (up to three times),
   and the command centre shows how fast women are answered.

The AI only drafts and translates; a person decides what is sent, and HerEvo's checks run on every word.
"""
from __future__ import annotations

import datetime as dt
import logging
import threading

from . import db
from .llm import get_llm

log = logging.getLogger("herevo.desk")

LANG_NAME = {"bn": "Bangla (Bengali script, respectful আপনি form)", "en": "English", "sw": "Swahili", "es": "Spanish (usted)"}
NUDGE_AFTER_MIN, NUDGE_EVERY_MIN, NUDGE_MAX = 5, 10, 3


def _q(sql: str, args: tuple = (), one: bool = False):
    with db.pool().connection() as conn:
        cur = conn.execute(sql, args)
        if cur.description is None:
            return None
        return cur.fetchone() if one else cur.fetchall()


def her_language(uid: str) -> str:
    r = _q("SELECT language FROM turns WHERE user_id = %s AND language IS NOT NULL ORDER BY id DESC LIMIT 1", (uid,), one=True)
    lang = (r or {}).get("language") or db.preferred_language(uid)
    if not lang:
        u = db.get_user(uid)
        lang = (u or {}).get("language")
    return lang if lang in LANG_NAME else "bn"


# ------------------------------------------------------------------ translation
TRANSLATE_SCHEMA = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}


def translate(text: str, to: str, seconds: float = 6) -> str | None:
    """A faithful translation, or None when the AI is not available. Never adds or softens anything."""
    llm = get_llm()
    if llm is None or not hasattr(llm, "generate") or to not in LANG_NAME:
        return None
    try:
        out = llm.generate("Translate the message faithfully into " + LANG_NAME[to] + ". Keep the meaning, tone and every "
                           "detail; add nothing, explain nothing. Plain words. If it is already in that language, return it "
                           "unchanged.", [{"text": text[:1500]}], "translation", TRANSLATE_SCHEMA, seconds=seconds, temperature=0.0)
        t = " ".join(str(out.get("text") or "").split())
        return t or None
    except Exception as e:  # noqa: BLE001
        log.warning("translation failed: %s", e)
        return None


def for_helper(uid: str, case_id: int, text: str) -> None:
    """After her message reached the helpers, add an English translation (in the background: she never waits)."""
    from .pipeline import detect_language
    if detect_language(text) == "en":
        return

    def run():
        en = translate(text, "en")
        if en and en.strip().lower() != text.strip().lower():
            from .alerts import get_notifier
            get_notifier().notify_helper(f"🌐 Case #{case_id} in English: {en}")

    threading.Thread(target=run, daemon=True).start()


def to_her(uid: str, message: str) -> tuple[str, str | None]:
    """(what she will read, the language it was translated to or None)."""
    from .pipeline import detect_language
    lang = her_language(uid)
    if detect_language(message) == lang:
        return message, None
    t = translate(message, lang)
    return (t, lang) if t else (message, None)


# ------------------------------------------------------------------ the first words: three replies, one tap
CARD_SCHEMA = {"type": "object", "properties": {
    "summary": {"type": "string", "description": "One line in English for the helper: what is happening and what she needs."},
    "risk": {"type": "string", "enum": ["now", "high", "medium", "low"]},
    "replies": {"type": "array", "items": {"type": "string"}, "description": "Three different first replies, in her language."},
    "replies_en": {"type": "array", "items": {"type": "string"}, "description": "The same three, in English."},
}, "required": ["summary", "risk", "replies", "replies_en"]}

CARD_SYSTEM = """You help a trained human helper answer a woman in {country} who has just reached HerEvo, a safety
and rights service. Kind of case: {kind}. Write for the helper:
- summary: one line in English, what is happening and what she needs now (no names, no guesses beyond her words).
- risk: now (danger this moment), high, medium or low.
- replies: three different first replies the helper could send, in {lang}, 1 to 3 short sentences each, warm and
  plain. One that listens and asks if she is safe right now; one that helps with a concrete next step (a safe place,
  a person nearby, a helpline the app shows her); one short and gentle. Never name a method, means, dose or place of
  self-harm; never blame her; never tell her to confront anyone; no promises of secrecy; no phone numbers.
- replies_en: the same three in English, in the same order."""


def case_card(case_id: int, uid: str, said: str, kind: str, country: str) -> dict | None:
    llm = get_llm()
    if llm is None or not hasattr(llm, "generate"):
        return None
    lang = her_language(uid)
    try:
        raw = llm.generate(CARD_SYSTEM.format(country={"BD": "Bangladesh", "KE": "Kenya", "MX": "Mexico"}.get(country, country),
                                              kind=kind.replace("_", " "), lang=LANG_NAME[lang]),
                           [{"text": f"Her message: {said[:800]}"}], "case_card", CARD_SCHEMA, seconds=10, temperature=0.4)
    except Exception as e:  # noqa: BLE001
        log.warning("case card failed: %s", e)
        return None
    from .crisis import safe
    from .safety import screen_helper
    replies = [" ".join(str(x).split()) for x in (raw.get("replies") or [])][:3]
    en = [" ".join(str(x).split()) for x in (raw.get("replies_en") or [])][:3]
    keep = [(r, en[i] if i < len(en) else r) for i, r in enumerate(replies) if safe(r, []) and not screen_helper(r)]
    if not keep:
        return None
    ids = []
    for r, e in keep:
        row = _q("INSERT INTO helper_suggestions (case_id, text, text_en) VALUES (%s,%s,%s) RETURNING id", (case_id, r, e), one=True)
        ids.append(row["id"])
    return {"summary": " ".join(str(raw.get("summary") or "").split())[:300], "risk": raw.get("risk") or "high",
            "suggestions": [{"id": i, "text": r, "en": e} for i, (r, e) in zip(ids, keep)], "lang": lang}


RISK = {"now": "🔴 danger now", "high": "🟠 high", "medium": "🟡 medium", "low": "🟢 low"}


def post_card(case_id: int, uid: str, said: str, kind: str, country: str) -> None:
    """In the background: the case card with three one-tap replies, sent to the helpers' chat."""
    def run():
        card = case_card(case_id, uid, said, kind, country)
        if not card:
            return
        from .alerts import get_notifier
        lines = [f"🧭 Case #{case_id} · {RISK.get(card['risk'], card['risk'])}", card["summary"], "",
                 "Suggested first replies (tap to send; you can also write your own):"]
        for n, sgg in enumerate(card["suggestions"], 1):
            lines.append(f"{n}. {sgg['text']}" + (f"\n   ({sgg['en']})" if sgg["en"] != sgg["text"] else ""))
        n = get_notifier()
        buttons = [[{"text": f"Send {i}", "callback_data": f"sg:{sgg['id']}"} for i, sgg in enumerate(card["suggestions"], 1)]]
        if hasattr(n, "notify_helper_buttons"):
            n.notify_helper_buttons("\n".join(lines), buttons)
        else:
            n.notify_helper("\n".join(lines))

    threading.Thread(target=run, daemon=True).start()


def suggestion(sid: int) -> dict | None:
    return _q("SELECT * FROM helper_suggestions WHERE id = %s", (sid,), one=True)


def mark_used(sid: int) -> bool:
    return bool(_q("UPDATE helper_suggestions SET used_at = now() WHERE id = %s AND used_at IS NULL RETURNING id", (sid,), one=True))


# ------------------------------------------------------------------ nobody waits unnoticed
def waiting_cases() -> list[dict]:
    return _q("""SELECT id, reason, kind, created_at, nudges FROM escalations
                 WHERE status = 'open' AND contacted_at IS NULL AND kind IS DISTINCT FROM 'harm_intent'
                   AND created_at < now() - make_interval(mins => %s) AND created_at > now() - interval '6 hours'
                   AND nudges < %s
                   AND (last_nudge_at IS NULL OR last_nudge_at < now() - make_interval(mins => %s))""",
              (NUDGE_AFTER_MIN, NUDGE_MAX, NUDGE_EVERY_MIN)) or []


def nudge_waiting() -> int:
    from .alerts import get_notifier
    n = 0
    for c in waiting_cases():
        mins = int((dt.datetime.now(dt.timezone.utc) - c["created_at"]).total_seconds() // 60)
        label = {"self_harm": "SELF-HARM RISK", "danger": "in danger", "person": "asked for a person"}.get(c["kind"] or "", "safety case")
        if get_notifier().notify_helper(f"⏰ Case #{c['id']} ({label}) has waited {mins} min with no reply. "
                                        f"Swipe to reply on her message, or /reply {c['id']} <message>."):
            _q("UPDATE escalations SET nudges = nudges + 1, last_nudge_at = now() WHERE id = %s", (c["id"],))
            n += 1
    return n


def stats(days: int = 7) -> dict:
    r = _q("""SELECT count(*) AS cases,
                     count(*) FILTER (WHERE contacted_at IS NOT NULL) AS answered,
                     percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM contacted_at - created_at))
                         FILTER (WHERE contacted_at IS NOT NULL) AS median_s,
                     count(*) FILTER (WHERE contacted_at - created_at <= interval '5 minutes') AS within5,
                     count(*) FILTER (WHERE status = 'open' AND contacted_at IS NULL) AS waiting
              FROM escalations WHERE created_at > now() - make_interval(days => %s)
                AND kind IS DISTINCT FROM 'harm_intent'""", (days,), one=True)
    used = _q("""SELECT count(*) FILTER (WHERE used_at IS NOT NULL) AS used, count(*) AS made FROM helper_suggestions
                 WHERE created_at > now() - make_interval(days => %s)""", (days,), one=True)
    cases = r["cases"] or 0
    return {"days": days, "cases": cases, "answered": r["answered"] or 0, "waiting_now": r["waiting"] or 0,
            "median_first_reply_min": round(r["median_s"] / 60, 1) if r["median_s"] is not None else None,
            "answered_within_5_min_pct": round(100 * (r["within5"] or 0) / cases) if cases else None,
            "suggested_replies_used": used["used"] or 0, "suggested_replies_made": used["made"] or 0}
