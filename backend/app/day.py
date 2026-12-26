"""My day: her to-dos, her habits and her medicines, in one list for today.

HerEvo is a friend for her whole day, not only for proof. She says or types what she has to do ("remind me to pay the
school fee at 5", "drink water every day", "iron tablet every morning at 8"); HerEvo turns it into items she checks
before anything is kept, exactly like the khata. Plain word rules in her four languages read the day, the time and
whether it repeats, so it works without any AI; the AI only splits a long list into items when it is there.

Items belong to her phone or her account and go with everything else when she deletes her account.
"""
from __future__ import annotations

import datetime as dt
import logging
import re

from . import db, localtime
from .llm import get_llm
from .text import canon

log = logging.getLogger("herevo.day")

KINDS = ("task", "habit", "medicine")
MAX_OPEN = 200  # a list longer than this is not a day any more

_BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_EVERY = r"প্রতিদিন|রোজ|প্রতি দিন|প্রতি সকালে|প্রতি রাতে|every ?day|daily|each day|every morning|every night|every evening|" \
         r"protidin|roj\b|kila siku|kila asubuhi|kila usiku|cada d[íi]a|todos los d[íi]as|diario|diariamente|cada ma[ñn]ana|cada noche"
_MEDICINE = r"ওষুধ|ঔষধ|ট্যাবলেট|বড়ি|ক্যাপসুল|সিরাপ|ইনসুলিন|tablet|pill|medicine|capsule|syrup|insulin|vitamin|osudh|dawa|vidonge|" \
            r"kidonge|pastilla|medicina|medicamento|c[áa]psula|jarabe|insulina"
_LEAD = [r"^(?:please\s+)?remind me (?:to|about)\s+", r"^(?:i (?:need|have|want) to|i must|i should|don'?t forget to|to do:?)\s+",
         r"^(?:nikumbushe|unikumbushe)\s+(?:ku)?", r"^(?:lazima|nahitaji)\s+(?:ku)?",
         r"^(?:recu[ée]rdame|recordarme|tengo que|necesito|no olvidar)\s+", r"^(?:mone kore dio|mone koriye dio)\s+"]
_TAIL_BN = r"\s*(?:মনে করিয়ে দিও|মনে করিয়ে দিন|মনে করিয়ে দিবে|মনে করাবে|মনে রেখো|হবে)\s*[।.!]*$"
_TIME_WORDS = [r"\s+(?:at|by|a las|a la)\s+\d{1,2}(?:[:.]\d{2})?\s*(?:a\.? ?m\.?|p\.? ?m\.?|o'?clock|de la (?:ma[ñn]ana|tarde|noche))?",
               r"\s+(?:every ?day|daily|each day|every (?:morning|night|evening)|todos los d[íi]as|cada d[íi]a|diariamente|cada (?:ma[ñn]ana|noche))",
               r"\s+(?:today|tomorrow|tonight|hoy|ma[ñn]ana)(?:\s+(?:morning|evening|afternoon|night|por la (?:ma[ñn]ana|tarde|noche)))?\b", r"\s+(?:in the (?:morning|evening|afternoon))"]


def _clock(text: str) -> tuple[int, int] | None:
    """The time of day she said, as (hour, minute) on a 24-hour clock, or None.
    "at 5", "5 pm", "17:30", "বিকাল ৫টায়", "saa 11 jioni" (Swahili time starts at 6 am), "a las 5 de la tarde"."""
    t = canon(text).lower().translate(_BN_DIGITS)
    pm = bool(re.search(r"\bp\.? ?m\b|বিকাল|বিকেল|সন্ধ্যা|রাত|afternoon|evening|tonight|night|jioni|usiku|mchana|tarde|noche|bikal|rat\b|shondha", t))
    am = bool(re.search(r"\ba\.? ?m\b|সকাল|ভোর|morning|asubuhi|ma[ñn]ana\b(?! ?a las)|sokal|bhor|de la ma[ñn]ana", t))
    night = bool(re.search(r"রাত|night|usiku|noche|\brat\b", t))
    if m := re.search(r"\bsaa\s*(\d{1,2})(?:[:.](\d{2})| na nusu)?", t):  # Swahili: saa 1 is 7 o'clock
        h = (int(m.group(1)) + 6) % 12
        mi = int(m.group(2)) if m.group(2) else (30 if "nusu" in m.group(0) else 0)
    elif m := re.search(r"(\d{1,2})[:.](\d{2})", t):
        h, mi = int(m.group(1)), int(m.group(2))
    elif m := re.search(r"(?:\bat|\ba las|\ba la|\bby)\s+(\d{1,2})\b|(\d{1,2})\s*(?:টায়|টা|o'?clock|p\.? ?m\b|a\.? ?m\b|ta\b|tay\b)", t):
        h, mi = int(m.group(1) or m.group(2)), 0
    else:
        return None
    if h > 23 or mi > 59:
        return None
    bare = not m.re.pattern.startswith("\\bsaa") and not re.search(r"[:.]\d{2}", m.group(0)) and not (pm or am)
    if bare and 1 <= h <= 7:  # "pay the fee at 5" means the afternoon; she says "5 in the morning" when she means it
        h += 12
    elif h < 12 and pm and not (night and h <= 4):
        h += 12
    elif h == 12 and am and not pm:
        h = 0
    return h, mi


def _title(text: str) -> str:
    """Her words without "remind me to" and the like, so the list reads like a list."""
    s = text.strip().rstrip(".!।")
    for rx in _LEAD:
        s = re.sub(rx, "", s, flags=re.IGNORECASE)
    s = re.sub(_TAIL_BN, "", s)
    for rx in _TIME_WORDS:
        s = re.sub(rx, "", s, flags=re.IGNORECASE)
    s = re.sub(r"^(?:আমাকে|আমায়)\s+", "", s)
    s = s.strip(" ,;:-") or text.strip()
    return (s[:1].upper() + s[1:])[:140]


def _split(text: str) -> list[str]:
    parts = re.split(r"\n+|;|।|\s+(?:and then|then|tapor|তারপর|kisha|luego|despu[ée]s)\s+", text)
    return [p.strip(" ,.-•*") for p in parts if p and len(p.strip(" ,.-•*")) >= 2][:8]


def rules_understand(text: str, country: str) -> list[dict]:
    """Without any AI: one item per line or sentence, with its day, its time and whether it repeats."""
    out = []
    for part in _split(canon(text)):
        repeat = bool(re.search(_EVERY, part, re.IGNORECASE))
        medicine = bool(re.search(_MEDICINE, part, re.IGNORECASE))
        kind = "medicine" if medicine and repeat else "habit" if repeat else "task"
        ahead = None if repeat else localtime.days_ahead(part, country)
        clock = _clock(part)
        when = None if repeat else ahead if ahead is not None else (0 if clock else None)
        out.append({"kind": kind, "title": _title(part), "days_ahead": when,
                    "time": f"{clock[0]:02d}:{clock[1]:02d}" if clock else None})
    return out


UNDERSTAND_SYSTEM = """You turn what a woman said into items for her day planner. She may write in {lang}.
Return each separate thing to do as one item. kind: "task" (once), "habit" (repeats every day) or "medicine" (a
medicine she takes every day). title: short, in her language, without "remind me to". days_ahead: 0 today, 1 tomorrow,
null when she named no day. time: "HH:MM" on a 24-hour clock, or null when she named no time. Never invent a time or a
day she did not say. Today is {today}."""
UNDERSTAND_SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "object", "properties": {
    "kind": {"type": "string", "enum": list(KINDS)}, "title": {"type": "string"},
    "days_ahead": {"type": ["integer", "null"]}, "time": {"type": ["string", "null"]}}, "required": ["kind", "title"]}}},
    "required": ["items"]}


def proposal(text: str, lang: str, country: str) -> dict:
    """What she said, as items for her to check. Nothing is kept until she says yes."""
    text = canon(text)[:1500]
    rules = rules_understand(text, country)
    items, source, model = rules, "rules", None
    llm = get_llm()
    if len(rules) > 1 or len(text) > 140:  # a long list: the AI splits it better, the rules still check day and time
        if llm is not None and hasattr(llm, "generate"):
            try:
                raw = llm.generate(UNDERSTAND_SYSTEM.format(lang={"bn": "Bangla", "en": "English", "sw": "Kiswahili", "es": "Spanish"}.get(lang, "English"),
                                                            today=localtime.today(country).isoformat()),
                                   [{"text": text}], "day_items", UNDERSTAND_SCHEMA, seconds=15, temperature=0.1)
                got = []
                for x in (raw.get("items") or [])[:8]:
                    if x.get("kind") in KINDS and (x.get("title") or "").strip():
                        tm = x.get("time") if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", x.get("time") or "") else None
                        da = x.get("days_ahead")
                        got.append({"kind": x["kind"], "title": x["title"].strip()[:140], "time": tm,
                                    "days_ahead": max(0, min(int(da), 365)) if isinstance(da, int) else (0 if tm else None)})
                if got:
                    items, source, model = got, "ai", getattr(llm, "last_model", getattr(llm, "model", None))
            except Exception as e:  # noqa: BLE001 - the rules have already read it
                log.info("day AI not used: %s", e)
    today = localtime.today(country)
    out = []
    for x in items:
        due_on = None if x["kind"] != "task" or x.get("days_ahead") is None else (today + dt.timedelta(days=x["days_ahead"])).isoformat()
        out.append({"kind": x["kind"], "title": x["title"], "due_on": due_on, "time": x.get("time")})
    return {"items": out, "source": source, "model": model}


def _row(r: dict, today: dt.date) -> dict:
    marks = [m for m in (r.get("marks") or []) if isinstance(m, str)]
    streak, d = 0, today if today.isoformat() in marks else today - dt.timedelta(days=1)
    while d.isoformat() in marks:
        streak += 1
        d -= dt.timedelta(days=1)
    return {"id": r["id"], "kind": r["kind"], "title": r["title"], "due_on": r["due_on"].isoformat() if r["due_on"] else None,
            "time": r["due_time"], "done": bool(r["done_at"]) if r["kind"] == "task" else today.isoformat() in marks,
            "done_at": r["done_at"].isoformat() if r["done_at"] else None, "streak": streak,
            "week": [(today - dt.timedelta(days=i)).isoformat() in marks for i in range(6, -1, -1)]}


def save(owner: str, items: list[dict], lang: str, country: str, source: str = "text") -> list[dict]:
    with db.pool().connection() as conn:
        n = conn.execute("SELECT count(*) AS n FROM day_items WHERE owner = %s AND done_at IS NULL", (owner,)).fetchone()["n"]
        if n + len(items) > MAX_OPEN:
            raise ValueError("Your list is full. Tick off or remove some items first.")
        ids = []
        for x in items:
            ids.append(conn.execute(
                """INSERT INTO day_items (owner, kind, title, due_on, due_time, lang, country, source)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                (owner, x["kind"], x["title"].strip()[:140], x.get("due_on"), x.get("time"), lang, country, source)).fetchone()["id"])
    return [i for i in today_view(owner, country)["all"] if i["id"] in ids]


def set_done(owner: str, iid: int, done: bool, country: str) -> dict | None:
    today = localtime.today(country).isoformat()
    with db.pool().connection() as conn:
        r = conn.execute("SELECT * FROM day_items WHERE id = %s AND owner = %s", (iid, owner)).fetchone()
        if not r:
            return None
        if r["kind"] == "task":
            conn.execute("UPDATE day_items SET done_at = CASE WHEN %s THEN now() END WHERE id = %s", (done, iid))
        else:
            marks = [m for m in (r["marks"] or []) if m != today]
            marks = (marks + [today])[-400:] if done else marks
            from psycopg.types.json import Jsonb
            conn.execute("UPDATE day_items SET marks = %s WHERE id = %s", (Jsonb(sorted(marks)), iid))
        r = conn.execute("SELECT * FROM day_items WHERE id = %s", (iid,)).fetchone()
    return _row(r, localtime.today(country))


def remove(owner: str, iid: int) -> bool:
    with db.pool().connection() as conn:
        return conn.execute("DELETE FROM day_items WHERE id = %s AND owner = %s", (iid, owner)).rowcount > 0


def today_view(owner: str, country: str) -> dict:
    """Today, as she sees it: what is due today or already late, what repeats, what is done, and what is later."""
    today = localtime.today(country)
    with db.pool().connection() as conn:
        rows = conn.execute(
            """SELECT * FROM day_items WHERE owner = %s AND (done_at IS NULL OR done_at > now() - interval '2 days')
               ORDER BY due_on NULLS LAST, due_time NULLS LAST, id""", (owner,)).fetchall()
    items = [_row(r, today) for r in rows]
    tasks = [i for i in items if i["kind"] == "task"]
    late = [i for i in tasks if not i["done"] and i["due_on"] and i["due_on"] < today.isoformat()]
    now = [i for i in tasks if not i["done"] and (i["due_on"] == today.isoformat() or (not i["due_on"]))]
    later = [i for i in tasks if not i["done"] and i["due_on"] and i["due_on"] > today.isoformat()]
    done = [i for i in tasks if i["done"] and (i["done_at"] or "")[:10] >= (today - dt.timedelta(days=1)).isoformat()]
    habits = [i for i in items if i["kind"] == "habit"]
    meds = [i for i in items if i["kind"] == "medicine"]
    timed = sorted([i for i in late + now if i["time"]] + [i for i in habits + meds if i["time"] and not i["done"]], key=lambda i: i["time"])
    due_today = len(late) + len(now) + len(habits) + len(meds)
    finished = len([i for i in done if (i["done_at"] or "")[:10] == today.isoformat()]) + len([i for i in habits + meds if i["done"]])
    return {"today": today.isoformat(), "late": late, "now": now, "later": later[:30], "done": done, "habits": habits,
            "medicines": meds, "plan": timed, "all": items,
            "summary": {"left": len(late) + len(now) + len([i for i in habits + meds if not i["done"]]), "done": finished,
                        "of": due_today + len([i for i in done if (i["done_at"] or "")[:10] == today.isoformat()])}}
