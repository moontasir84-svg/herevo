"""The Journey Engine (from the HerEvo blueprint): her goal, in her own words, becomes steps from Discover to Grow.

The AI Navigator only plans. Every step points at a HerEvo tool that does the real work (the business calculator
does the arithmetic, the law packs hold the laws), and the AI is told never to invent prices, grants, legal rules
or market demand. Without the AI, a saved plan by kind of goal is used.

Also here: the expert & partner portal (cases raised in group meetings, with notes, an owner and the next
appointment) and the command center (system health, AI operations, knowledge packs, impact; numbers only).
"""
from __future__ import annotations

import datetime as dt
import logging
import time

from psycopg.types.json import Jsonb

from . import db
from .llm import get_llm
from .safety import screen

log = logging.getLogger("herevo.journey")

STAGES = ("discover", "plan", "learn", "act", "earn", "grow")
TOOLS = ("business", "money", "learn", "group", "share", "lens", "rehearse", "counter", "witness", "opportunities",
         "chat", "call")
KINDS = ("business", "job", "savings", "rights", "farm", "learn", "other")
LESSONS = ("record", "price", "save", "loans", "rights", "scams")

GOAL_SCHEMA = {
    "type": "object",
    "properties": {
        "heard": {"type": "string", "description": "if a recording is attached: exactly what she said; else empty"},
        "title": {"type": "string", "description": "her goal in a few words, in her language, e.g. 'Start a small egg business'"},
        "kind": {"type": "string", "enum": list(KINDS)},
        "steps": {"type": "array", "description": "4 to 6 steps in order, each one concrete action",
                  "items": {"type": "object", "properties": {
                      "stage": {"type": "string", "enum": list(STAGES)},
                      "title": {"type": "string", "description": "the action, short, her language"},
                      "why": {"type": "string", "description": "one short reason, her language"},
                      "tool": {"type": "string", "enum": list(TOOLS)},
                      "lesson": {"type": "string", "enum": list(LESSONS), "description": "only when tool is learn"}},
                      "required": ["stage", "title", "tool"]}},
        "ask": {"type": "string", "description": "the ONE most useful question to ask her next (skills, time, place, money), her language; empty if none"},
        "danger": {"type": "boolean", "description": "true only if she may be in danger now"},
    },
    "required": ["title", "kind", "steps"],
}

GOAL_SYSTEM = """You are HerEvo's Navigator for women who may not read well. She has told you a goal in her own \
words. Make it a realistic path she can follow, in {lang}, through these stages in order: discover (understand her \
skills, time, money and barriers), plan, learn, act, earn, grow. Each step uses ONE HerEvo tool:
- business: the business calculator. She types HER OWN costs and prices and software does the arithmetic \
(start-up cost, margin, weekly profit, weeks to earn the money back). Never state a price, margin or demand yourself.
- money: her income record (she says each sale; it is written down).
- learn: a short spoken lesson; set lesson to one of: record (keeping a record of money), price (pricing what you \
sell), save (saving safely), loans (borrowing safely), rights (her rights to land and property), scams (spotting \
loan and job scams).
- group: her savings group (samity, chama, tanda): save weekly, borrow from the group.
- share, lens, rehearse, counter, witness: her rights (legal share, reading a paper, practising a hard talk, help at \
an office, a private diary of abuse).
- opportunities: checked services and programmes near her.
- chat: ask HerEvo anything else (farming, health). call: a helpline (numbers only from the facts below).
Rules: 4 to 6 steps; the first is usually discover. Never invent prices, grants, loans on offer, job openings, legal \
rules or market demand; when a number is needed, the step is to work it out with the business calculator using her \
own prices, or to ask. If one fact matters most (her skills, time, place or how much money), put it in `ask`. If she \
may be in danger now, set danger=true. Laws and numbers only from these checked facts:
{facts}"""

SAVED = {  # kind -> steps (stage, tool, lesson); titles come from the app, in her language
    "business": [("discover", "chat", None), ("learn", "learn", "price"), ("plan", "business", None),
                 ("act", "group", None), ("earn", "money", None), ("grow", "learn", "record")],
    "job": [("discover", "chat", None), ("learn", "learn", "scams"), ("act", "opportunities", None),
            ("earn", "money", None), ("grow", "group", None)],
    "savings": [("discover", "chat", None), ("learn", "learn", "save"), ("act", "group", None),
                ("earn", "money", None), ("grow", "learn", "loans")],
    "rights": [("discover", "chat", None), ("learn", "learn", "rights"), ("plan", "share", None),
               ("act", "lens", None), ("act", "rehearse", None), ("grow", "group", None)],
    "farm": [("discover", "chat", None), ("plan", "business", None), ("act", "opportunities", None),
             ("earn", "money", None), ("grow", "group", None)],
    "learn": [("discover", "chat", None), ("learn", "learn", "record"), ("learn", "learn", "save"),
              ("act", "group", None)],
    "other": [("discover", "chat", None), ("plan", "business", None), ("act", "group", None), ("earn", "money", None)],
}
KIND_WORDS = {
    "business": ("business", "shop", "sell", "ব্যবসা", "দোকান", "বিক্রি", "biashara", "duka", "kuuza", "negocio", "vender", "tienda"),
    "job": ("job", "work", "salary", "চাকরি", "কাজ", "বেতন", "kazi", "ajira", "mshahara", "trabajo", "empleo"),
    "savings": ("save", "saving", "সঞ্চয়", "জমাতে", "akiba", "ahorrar", "ahorro"),
    "rights": ("land", "inherit", "share", "জমি", "ভাগ", "উত্তরাধিকার", "ardhi", "urithi", "shamba", "tierra", "herencia", "parcela"),
    "farm": ("farm", "crop", "cow", "goat", "chicken", "ফসল", "চাষ", "গাভী", "ছাগল", "মুরগি", "kilimo", "ng'ombe", "mbuzi", "cosecha", "vaca", "milpa"),
    "learn": ("learn", "read", "school", "শিখ", "পড়", "kujifunza", "soma", "aprender", "leer"),
}


def _q(sql: str, args: tuple = (), one: bool = False):
    with db.pool().connection() as conn:
        cur = conn.execute(sql, args)
        if cur.description is None:
            return None
        return cur.fetchone() if one else cur.fetchall()


def _guess_kind(text: str) -> str:
    t = (text or "").casefold()
    for kind, words in KIND_WORDS.items():
        if any(w.casefold() in t for w in words):
            return kind
    return "other"


def _clean_steps(raw, country: str) -> list[dict]:
    out = []
    for s in raw if isinstance(raw, list) else []:
        if not isinstance(s, dict):
            continue
        tool = s.get("tool") if s.get("tool") in TOOLS else "chat"
        if tool == "share" and country != "BD":
            continue  # the share calculator is Bangladesh law only
        stage = s.get("stage") if s.get("stage") in STAGES else "act"
        step = {"stage": stage, "tool": tool, "title": str(s.get("title") or "")[:140],
                "why": str(s.get("why") or "")[:200], "done": False}
        if tool == "learn":
            step["lesson"] = s.get("lesson") if s.get("lesson") in LESSONS else "record"
        out.append(step)
    order = {k: i for i, k in enumerate(STAGES)}
    out.sort(key=lambda x: order[x["stage"]])  # stable: keeps her order within a stage
    return out[:6]


def make_goal(owner: str, text: str | None, lang: str, country: str, audio: str | None = None,
              mime: str = "audio/wav") -> dict:
    from .tools import _transcribe, facts_for, lang_name
    llm = get_llm()
    if audio and not (llm is not None and getattr(llm, "hears_audio", False) and hasattr(llm, "generate")):
        text, audio = _transcribe(audio, mime, lang), None
        if not text:
            return {"not_heard": True}
    raw, source = None, "saved"
    if llm is not None and hasattr(llm, "generate"):
        parts = ([{"image": audio, "mime": mime}, {"text": "Her goal is in the attached recording. Write exactly what "
                                                           "she said in `heard`, then make her path."}]
                 if audio else [{"text": "Her goal, in her words:\n" + (text or "")}])
        try:
            raw = llm.generate(GOAL_SYSTEM.format(lang=lang_name(lang), facts=facts_for(country)), parts,
                               "make_goal", GOAL_SCHEMA, seconds=25, temperature=0.3)
            if audio:
                text = (raw.get("heard") or "").strip()
            source = "ai"
        except Exception as exc:  # noqa: BLE001
            log.warning("goal AI failed: %s", exc)
            raw = None
            if audio:
                text = _transcribe(audio, mime, lang)
    if not text:
        return {"not_heard": True}
    steps = _clean_steps(raw.get("steps"), country) if raw else []
    kind = raw.get("kind") if raw and raw.get("kind") in KINDS else _guess_kind(text)
    if len(steps) < 3:  # the saved path: tools only, the app names each step in her language
        steps = [{"stage": st, "tool": tool, "title": "", "why": "", "done": False, **({"lesson": ls} if ls else {})}
                 for st, tool, ls in SAVED[kind] if not (tool == "share" and country != "BD")]
        steps.sort(key=lambda x: STAGES.index(x["stage"]))
        source = "saved"
    danger = bool(raw and raw.get("danger")) or (screen(text).escalate and screen(text).kind == "danger")
    if danger:
        steps.insert(0, {"stage": "discover", "tool": "call", "title": "", "why": "", "done": False})
    title = str((raw or {}).get("title") or text)[:80]
    r = _q("INSERT INTO goals (owner, title, kind, said, steps, ask, lang, country, source) "
           "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
           (owner, title, kind, text[:1000], Jsonb(steps), str((raw or {}).get("ask") or "")[:200] or None,
            lang, country, source), one=True)
    return goal_out(r)


def goal_out(r: dict) -> dict:
    steps = r["steps"] or []
    done = sum(1 for s in steps if s.get("done"))
    nxt = next((i for i, s in enumerate(steps) if not s.get("done")), None)
    return {"id": r["id"], "title": r["title"], "kind": r["kind"], "said": r["said"], "steps": steps, "ask": r["ask"],
            "status": r["status"], "source": r["source"], "progress": round(100 * done / len(steps)) if steps else 0,
            "next": nxt, "stage": steps[nxt]["stage"] if nxt is not None else "grow",
            "created": r["created_at"].date().isoformat()}


def goals(owner: str) -> list[dict]:
    rows = _q("SELECT * FROM goals WHERE owner = %s AND status <> 'dropped' ORDER BY (status = 'done'), updated_at DESC LIMIT 20",
              (owner,)) or []
    return [goal_out(r) for r in rows]


def set_step(owner: str, gid: int, index: int, done: bool) -> dict | None:
    r = _q("SELECT * FROM goals WHERE id = %s AND owner = %s", (gid, owner), one=True)
    if not r or not (0 <= index < len(r["steps"] or [])):
        return None
    steps = r["steps"]
    steps[index]["done"] = bool(done)
    status = "done" if all(s.get("done") for s in steps) else "active"
    r = _q("UPDATE goals SET steps = %s, status = %s, updated_at = now() WHERE id = %s RETURNING *",
           (Jsonb(steps), status, gid), one=True)
    return goal_out(r)


def drop_goal(owner: str, gid: int) -> None:
    _q("UPDATE goals SET status = 'dropped', updated_at = now() WHERE id = %s AND owner = %s", (gid, owner))


# ------------------------------------------------------------------------------------------------- expert portal
def portal(owner: str) -> dict:
    """Cases raised in this owner's group meetings, for lawyers, legal aid and helpers to work on."""
    # Her own groups' cases, and the cases of groups whose leaders gave her a partner code. For a followed group the
    # member's name is not shown: a partner reaches her through the group's leader.
    rows = _q("""SELECT c.*, g.name AS group_name, g.place AS group_place, g.country, g.sample,
                        CASE WHEN g.owner = %s THEN m.name END AS member
                 FROM group_cases c JOIN groups g ON g.id = c.group_id LEFT JOIN group_members m ON m.id = c.member_id
                 WHERE g.owner = %s OR g.id IN (SELECT group_id FROM group_links WHERE partner = %s)
                 ORDER BY (c.status = 'resolved'), c.next_date NULLS LAST, c.created_at DESC""", (owner, owner, owner)) or []
    today = dt.date.today()
    cases, waits = [], []
    for r in rows:
        notes = r["notes"] or []
        if notes:
            first = dt.datetime.fromisoformat(notes[0]["at"])
            waits.append((first - r["created_at"]).total_seconds() / 3600)
        cases.append({"id": r["id"], "group_id": r["group_id"], "group": r["group_name"], "place": r["group_place"],
                      "country": r["country"], "member": r["member"], "kind": r["kind"], "office": r["place"],
                      "detail": r["detail"], "status": r["status"], "assigned": r["assigned"],
                      "next_date": r["next_date"].isoformat() if r["next_date"] else None, "notes": notes[-5:],
                      "plan": r["plan"], "opened": r["created_at"].date().isoformat(), "sample": r["sample"]})
    open_ = [c for c in cases if c["status"] != "resolved"]
    week = today + dt.timedelta(days=7)
    month_ago = (today - dt.timedelta(days=30)).isoformat()
    return {"cases": cases[:80],
            "kpis": {"open": len(open_), "unassigned": sum(1 for c in open_ if not c["assigned"] and c["kind"] != "bribe"),
                     "due_week": sum(1 for c in open_ if c["next_date"] and c["next_date"] <= week.isoformat()),
                     "resolved_month": sum(1 for r in rows if r["status"] == "resolved" and r["updated_at"].date().isoformat() >= month_ago),
                     "response_hours": round(sorted(waits)[len(waits) // 2]) if waits else None}}


def case_note(owner: str, cid: int, text: str | None, next_date: dt.date | None, assigned: str | None,
              status: str | None) -> bool:
    r = _q("SELECT c.id, c.notes FROM group_cases c JOIN groups g ON g.id = c.group_id WHERE c.id = %s AND "
           "(g.owner = %s OR g.id IN (SELECT group_id FROM group_links WHERE partner = %s))", (cid, owner, owner), one=True)
    if not r:
        return False
    notes = r["notes"] or []
    if text:
        notes.append({"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "text": text[:600]})
    _q("UPDATE group_cases SET notes = %s, next_date = coalesce(%s, next_date), assigned = coalesce(%s, assigned), "
       "status = coalesce(%s, status), updated_at = now() WHERE id = %s",
       (Jsonb(notes), next_date, assigned, status, cid))
    return True


# ------------------------------------------------------------------------------------------------- command center
def command() -> dict:
    """The platform at a glance: health, AI operations, knowledge packs, impact. Counts only, no personal data."""
    from . import reviews
    from .config import get_settings
    from .packs import available_countries, load_pack
    s = get_settings()
    llm = get_llm()
    now = time.monotonic()
    sick = getattr(llm, "_sick", {}) if llm is not None else {}
    models = list(getattr(llm, "models", [getattr(llm, "model", None)])) if llm is not None else []
    packs = []
    for cc in available_countries():
        p = load_pack(cc)
        packs.append({"country": cc, "name": p.get("name"), "version": p.get("version"), "languages": p.get("languages"),
                      "entries": len(p.get("entries") or []), "contacts": len(p.get("contacts") or []),
                      "reviewed_by": p.get("reviewed_by"), "translations_reviewed_by": p.get("translations_reviewed_by"),
                      "signed": reviews.counts(cc)["facts"]})
    imp = db.impact(30)
    with db.pool().connection() as conn:
        def one(sql, *a):
            r = conn.execute(sql, a).fetchone()
            return int(list(r.values())[0] or 0)
        circle = {
            "groups": one("SELECT count(*) FROM groups WHERE NOT sample"),
            "sample_groups": one("SELECT count(*) FROM groups WHERE sample"),
            "members": one("SELECT count(*) FROM group_members m JOIN groups g ON g.id = m.group_id WHERE NOT g.sample"),
            "meetings_30d": one("SELECT count(*) FROM meetings m JOIN groups g ON g.id = m.group_id WHERE NOT g.sample AND m.held_on > current_date - 30"),
            "open_cases": one("SELECT count(*) FROM group_cases c JOIN groups g ON g.id = c.group_id WHERE NOT g.sample AND c.status <> 'resolved'"),
            "goals": one("SELECT count(*) FROM goals"),
            "goals_done": one("SELECT count(*) FROM goals WHERE status = 'done'"),
            "accounts": one("SELECT count(*) FROM accounts"),
        }
        khata = {
            "women": one("SELECT count(DISTINCT owner) FROM khata WHERE NOT sample"),
            "entries": one("SELECT count(*) FROM khata WHERE NOT sample AND kind <> 'void'"),
            "witnessed": one("SELECT count(*) FROM khata WHERE NOT sample AND jsonb_array_length(witnesses) > 0"),
            "sample_entries": one("SELECT count(*) FROM khata WHERE sample"),
            "consents_active": one("SELECT count(*) FROM khata_consents WHERE NOT revoked AND expires_at > now()"),
            "proof_checks": one("SELECT coalesce(sum(views), 0) FROM khata_consents"),
            "coming": one("SELECT count(*) FROM reminders WHERE status = 'planned' AND due_at > now()"),
            "calls": one("SELECT count(*) FROM reminders WHERE status IN ('called', 'done')"),
        }
        fallback = one("SELECT count(*) FROM turns WHERE answered_by = 'fallback' AND created_at > now() - interval '30 days'")
        p90 = one("SELECT coalesce(percentile_cont(0.9) WITHIN GROUP (ORDER BY latency_ms), 0) FROM turns WHERE latency_ms IS NOT NULL AND created_at > now() - interval '30 days'")
    return {
        "health": {"ok": True, "data_mode": s.data_mode, "db": True, "telegram": bool(s.telegram_bot_token),
                   "speech": bool(s.google_api_key or s.gemini_api_key)},
        "ai": {"provider": s.llm_provider if llm is not None else None, "models": [
            {"name": m, "status": "resting" if sick.get(m, 0) > now else "ready"} for m in models if m],
               "last_model": getattr(llm, "last_model", None), "answers_30d": imp["answers"],
               "fallback_30d": fallback, "median_ms": imp["median_ms"], "p90_ms": p90},
        "packs": packs, "impact": imp, "circle": circle, "khata": khata, "sense": _sense_status(),
        "privacy": {"stores_phone_numbers": "encrypted, for witnesses she adds only", "pin_hashing": "pbkdf2-sha256", "warning_map_min_count": 3,
                    "free_ai_for_made_up_data_only": s.data_mode == "test"},
    }


def _sense_status() -> dict:
    try:
        from . import sense
        return sense.status()
    except Exception:  # noqa: BLE001
        return {"loaded": False}
