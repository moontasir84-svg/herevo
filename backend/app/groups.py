"""HerEvo Circle: the books of a women's savings group, kept by listening to its weekly meeting.

Nobody types and nobody talks to the AI. A phone sits in the middle of the circle; each stretch of the meeting
(a voice recording, or text) is turned into events: savings, repayments, absences, loan requests and votes,
problems a member raises, bribes asked by an office. The AI only reads what was said; every number is then
checked by plain code here (names must be members, amounts must be sensible, a loan must fit the fund) before
it touches the books. Each problem becomes a case with HerEvo's first steps; a bribe also goes on the anonymous
warning map. At the end the summary is built from the numbers (not by the AI) and read aloud.
"""
from __future__ import annotations

import datetime as dt
import logging
import math
import random
import re
import secrets
from typing import Any

from psycopg.types.json import Jsonb

from . import db, localtime
from .llm import get_llm
from .money import spoken_numbers
from .safety import screen
from .text import canon, fold

log = logging.getLogger("herevo.groups")
_last_error: dict = {}

CURRENCY = {"BD": ("Tk", "টাকা"), "KE": ("KSh", "KSh"), "MX": ("$", "$")}
KINDS = ("land", "violence", "money", "health", "bribe", "other")
CASE_STAGES = ("open", "rights", "papers", "office", "resolved")
PLACE_NAMES = {
    "land_office": {"bn": "ভূমি অফিস", "en": "the land office", "sw": "ofisi ya ardhi", "es": "la oficina de tierras"},
    "union_parishad": {"bn": "ইউনিয়ন পরিষদ", "en": "the union office", "sw": "ofisi ya chifu", "es": "la presidencia municipal"},
    "police": {"bn": "থানা", "en": "the police station", "sw": "kituo cha polisi", "es": "la policía"},
    "clinic": {"bn": "হাসপাতাল", "en": "the hospital", "sw": "hospitali", "es": "el centro de salud"},
    "bank": {"bn": "ব্যাংক বা এনজিও", "en": "the bank", "sw": "benki", "es": "el banco"},
}
KIND_NAMES = {
    "land": {"bn": "জমির", "en": "land", "sw": "ardhi", "es": "tierra"},
    "violence": {"bn": "নির্যাতনের", "en": "safety", "sw": "usalama", "es": "seguridad"},
    "money": {"bn": "টাকার", "en": "money", "sw": "pesa", "es": "dinero"},
    "health": {"bn": "স্বাস্থ্যের", "en": "health", "sw": "afya", "es": "salud"},
    "bribe": {"bn": "ঘুষের", "en": "bribe", "sw": "hongo", "es": "mordida"},
    "other": {"bn": "একটি", "en": "a", "sw": "jingine", "es": "otro"},
}
WEEKDAYS = {
    "bn": ["সোমবার", "মঙ্গলবার", "বুধবার", "বৃহস্পতিবার", "শুক্রবার", "শনিবার", "রবিবার"],
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "sw": ["Jumatatu", "Jumanne", "Jumatano", "Alhamisi", "Ijumaa", "Jumamosi", "Jumapili"],
    "es": ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"],
}
BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


# ------------------------------------------------------------------------------------------------- formatting
def _group_digits(n: int, indian: bool) -> str:
    s = str(abs(int(n)))
    if indian and len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    elif not indian:
        s = f"{abs(int(n)):,}"
    return ("-" if n < 0 else "") + s


def money(n: int, country: str, lang: str) -> str:
    sym, bn_word = CURRENCY.get(country, ("", ""))
    if lang == "bn":
        return _group_digits(n, True).translate(BN_DIGITS) + " " + bn_word
    if country == "BD":
        return "Tk " + _group_digits(n, True)
    return f"{sym} {_group_digits(n, False)}" if sym != "$" else f"${_group_digits(n, False)}"


def num(n: int, lang: str) -> str:
    return str(n).translate(BN_DIGITS) if lang == "bn" else str(n)


# ------------------------------------------------------------------------------------------------- storage
def _q(sql: str, args: tuple = (), one: bool = False):
    with db.pool().connection() as conn:
        cur = conn.execute(sql, args)
        if cur.description is None:
            return None
        return cur.fetchone() if one else cur.fetchall()


def create_group(owner: str, name: str, members: list[str], place: str | None = None, country: str = "BD",
                 lang: str = "bn", weekly_saving: int = 50, opening_fund: int = 0, sample: bool = False,
                 service_pct: float = 5, instalments: int = 10) -> str:
    gid = "g" + secrets.token_hex(6)
    names = []
    for m in members:
        m = " ".join(str(m).split())[:40]
        if m and m.casefold() not in {x.casefold() for x in names}:
            names.append(m)
    with db.pool().connection() as conn:
        conn.execute("INSERT INTO groups (id, owner, name, place, country, lang, weekly_saving, opening_fund, sample, "
                     "service_pct, instalments) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                     (gid, owner, name, place, country, lang, weekly_saving, opening_fund, sample, service_pct, instalments))
        for m in names:
            conn.execute("INSERT INTO group_members (group_id, name) VALUES (%s, %s)", (gid, m))
    return gid


def group_row(owner: str, gid: str) -> dict | None:
    return _q("SELECT * FROM groups WHERE id = %s AND owner = %s", (gid, owner), one=True)


def owner_groups(owner: str) -> list[dict]:
    return _q("SELECT * FROM groups WHERE owner = %s ORDER BY created_at", (owner,)) or []


# ---------------------------------------------------------------- partners who follow a group (with the leader's code)
INVITE_DAYS = 7
_CODE_ABC = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _code_hash(code: str) -> str:
    import hashlib
    return hashlib.sha256(re.sub(r"[^A-Z0-9]", "", code.upper()).encode()).hexdigest()


def invite_partner(gid: str, partner_name: str) -> dict:
    """A one-time code the group's leader gives to an NGO or programme officer. It works once, for 7 days."""
    code = "HG-" + "".join(secrets.choice(_CODE_ABC) for _ in range(4)) + "-" + "".join(secrets.choice(_CODE_ABC) for _ in range(4))
    name = " ".join(partner_name.split())[:80]
    _q("INSERT INTO group_invites (code_hash, group_id, partner_name) VALUES (%s, %s, %s)", (_code_hash(code), gid, name))
    return {"code": code, "partner": name, "days": INVITE_DAYS}


def join_with_code(partner: str, code: str) -> dict | None:
    """A partner's account follows the group the code was made for. The code is used up. None if unknown or old."""
    inv = _q("DELETE FROM group_invites WHERE code_hash = %s AND created_at > now() - make_interval(days => %s) "
             "RETURNING group_id, partner_name", (_code_hash(code), INVITE_DAYS), one=True)
    if not inv:
        return None
    g = _q("SELECT id, name, owner FROM groups WHERE id = %s", (inv["group_id"],), one=True)
    if not g or g["owner"] == partner:
        return None
    _q("INSERT INTO group_links (group_id, partner, partner_name) VALUES (%s, %s, %s) "
       "ON CONFLICT (group_id, partner) DO NOTHING", (g["id"], partner, inv["partner_name"]))
    return {"group": g["name"], "partner": inv["partner_name"]}


def partner_links(gid: str) -> list[dict]:
    """Who follows this group, for its leader."""
    rows = _q("SELECT id, partner_name, created_at FROM group_links WHERE group_id = %s ORDER BY created_at", (gid,)) or []
    return [{"id": r["id"], "partner": r["partner_name"], "since": r["created_at"].date().isoformat()} for r in rows]


def end_link(gid: str, link_id: int) -> bool:
    return bool(_q("DELETE FROM group_links WHERE group_id = %s AND id = %s RETURNING id", (gid, link_id), one=True))


def followed_groups(partner: str) -> list[dict]:
    """Groups whose leaders gave this partner a code (and have not ended it)."""
    return _q("SELECT g.* FROM groups g JOIN group_links l ON l.group_id = g.id WHERE l.partner = %s "
              "ORDER BY g.created_at", (partner,)) or []


def delete_group(owner: str, gid: str) -> None:
    _q("DELETE FROM groups WHERE id = %s AND owner = %s", (gid, owner))


def members(gid: str) -> list[dict]:
    return _q("SELECT id, name, circle_id FROM group_members WHERE group_id = %s AND active ORDER BY id", (gid,)) or []


def add_member(gid: str, name: str) -> int:
    r = _q("INSERT INTO group_members (group_id, name) VALUES (%s, %s) RETURNING id", (gid, " ".join(name.split())[:40]), one=True)
    return r["id"]


def open_meeting(gid: str) -> dict | None:
    return _q("SELECT * FROM meetings WHERE group_id = %s AND status = 'open' ORDER BY id DESC LIMIT 1", (gid,), one=True)


def start_meeting(gid: str, held_on: dt.date | None = None) -> dict:
    m = open_meeting(gid)
    if m:
        return m
    if held_on is None:
        held_on = localtime.today(_q("SELECT country FROM groups WHERE id = %s", (gid,), one=True)["country"])
    return _q("INSERT INTO meetings (group_id, held_on) VALUES (%s, %s) RETURNING *", (gid, held_on), one=True)


def add_event(gid: str, mid: int | None, kind: str, member_id: int | None = None, amount: int = 0,
              said: str | None = None, source: str = "ai", loan_id: int | None = None) -> int:
    r = _q("INSERT INTO group_events (group_id, meeting_id, member_id, kind, amount, said, source, loan_id) "
           "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
           (gid, mid, member_id, kind, int(amount), (said or "")[:500] or None, source, loan_id), one=True)
    return r["id"]


def undo_event(gid: str, eid: int) -> bool:
    r = _q("UPDATE group_events SET undone = true WHERE id = %s AND group_id = %s RETURNING kind, loan_id", (eid, gid), one=True)
    if r and r["kind"] == "loan_out" and r["loan_id"]:
        _q("UPDATE group_loans SET status = 'asked' WHERE id = %s", (r["loan_id"],))
    return bool(r)


def events(gid: str, mid: int | None = None) -> list[dict]:
    if mid is None:
        return _q("SELECT * FROM group_events WHERE group_id = %s AND NOT undone ORDER BY id", (gid,)) or []
    return _q("SELECT * FROM group_events WHERE group_id = %s AND meeting_id = %s AND NOT undone ORDER BY id", (gid, mid)) or []


def loans(gid: str) -> list[dict]:
    return _q("SELECT * FROM group_loans WHERE group_id = %s ORDER BY id", (gid,)) or []


def cases(gid: str) -> list[dict]:
    return _q("SELECT * FROM group_cases WHERE group_id = %s ORDER BY id", (gid,)) or []


def set_case_status(gid: str, cid: int, status: str) -> bool:
    if status not in CASE_STAGES:
        return False
    r = _q("UPDATE group_cases SET status = %s, updated_at = now() WHERE id = %s AND group_id = %s RETURNING id",
           (status, cid, gid), one=True)
    return bool(r)


def set_consent(gid: str, agreed: int) -> None:
    _q("UPDATE groups SET consent_agreed = %s WHERE id = %s", (max(0, int(agreed)), gid))


def _append_transcript(mid: int, line: dict) -> None:
    _q("UPDATE meetings SET transcript = transcript || %s WHERE id = %s", (Jsonb([line]), mid))


# ------------------------------------------------------------------------------------------------- the books
def fund(g: dict, evs: list[dict]) -> int:
    f = int(g["opening_fund"])
    for e in evs:
        if e["kind"] in ("saving", "repayment", "fine", "dividend"):
            f += e["amount"]
        elif e["kind"] == "loan_out":
            f -= e["amount"]
    return f


def lent_out(lns: list[dict], evs: list[dict]) -> int:
    due = sum(ln["total"] for ln in lns if ln["status"] == "approved")
    paid = sum(e["amount"] for e in evs if e["kind"] == "repayment")
    return max(0, due - paid)


def credit(g: dict, mems: list[dict], lns: list[dict], evs: list[dict], meets: list[dict]) -> dict:
    """What a lender may see, once the group agrees: weeks of records, repayments on time, the fund. No names."""
    closed = [m for m in meets if m["status"] == "closed"]
    order = {m["id"]: i for i, m in enumerate(sorted(closed, key=lambda m: (m["held_on"], m["id"])))}
    due_total = paid_total = 0
    for ln in lns:
        if ln["status"] != "approved" or ln["meeting_id"] not in order:
            continue
        weeks = len(order) - 1 - order[ln["meeting_id"]]  # closed meetings since the loan
        due = min(ln["instalments"], max(0, weeks)) * ln["instalment"]
        paid = sum(e["amount"] for e in evs if e["kind"] == "repayment" and e["member_id"] == ln["member_id"]
                   and (e["meeting_id"] or 0) > ln["meeting_id"])
        due_total += due
        paid_total += min(paid, due)
    on_time = 100 if due_total == 0 else round(100 * paid_total / due_total)
    weeks = len(closed)
    last = max((m["held_on"] for m in meets), default=None)
    stale = last is None or (localtime.today(g["country"]) - last).days > 14
    if weeks >= 26 and on_time >= 95 and not stale:
        state = "ready"
    elif stale or on_time < 85:
        state = "visit"
    else:
        state = "building"
    return {"weeks": weeks, "on_time": on_time, "fund": fund(g, evs), "consent": int(g["consent_agreed"]),
            "members": len(mems), "state": state, "last_meeting": last.isoformat() if last else None,
            "shareable": state == "ready" and g["consent_agreed"] * 2 > len(mems)}


def _confirmed_pct(gid: str) -> int | None:
    from .samity import confirmed_pct  # members confirming their own lines by phone
    return confirmed_pct(gid)


def board(g: dict, meeting_id: int | None = None) -> dict:
    gid = g["id"]
    mems = members(gid)
    evs = events(gid)
    lns = loans(gid)
    meets = _q("SELECT id, held_on, status, transcript, summary FROM meetings WHERE group_id = %s ORDER BY held_on, id", (gid,)) or []
    m = None
    if meeting_id:
        m = next((x for x in meets if x["id"] == meeting_id), None)
    if m is None:
        m = next((x for x in reversed(meets) if x["status"] == "open"), None) or (meets[-1] if meets else None)
    cur = [e for e in evs if m and e["meeting_id"] == m["id"]]
    names = {x["id"]: x["name"] for x in mems}
    status = {}
    for e in cur:
        if e["kind"] in ("absent", "excused"):
            status[e["member_id"]] = e["kind"]
        elif e["kind"] == "saving":
            status[e["member_id"]] = "paid"
    paid_amt: dict[int, int] = {}
    for e in cur:
        if e["kind"] == "saving":
            paid_amt[e["member_id"]] = paid_amt.get(e["member_id"], 0) + e["amount"]
    absent = sum(1 for v in status.values() if v == "absent")
    cs = cases(gid)
    return {
        "group": {"id": gid, "name": g["name"], "place": g["place"], "country": g["country"], "lang": g["lang"],
                  "currency": CURRENCY.get(g["country"], ("", ""))[0], "weekly_saving": g["weekly_saving"],
                  "service_pct": float(g["service_pct"]), "instalments": g["instalments"], "sample": g["sample"],
                  "consent_agreed": g["consent_agreed"]},
        "members": [{"id": x["id"], "name": x["name"], "status": status.get(x["id"], "wait"),
                     "paid": paid_amt.get(x["id"], 0), "reachable": bool(x.get("circle_id"))} for x in mems],
        "meeting": None if not m else {"id": m["id"], "held_on": m["held_on"].isoformat(), "status": m["status"],
                                       "lines": (m["transcript"] or [])[-60:], "summary": m["summary"]},
        "today": {"present": len(mems) - absent if cur else None, "total": len(mems),
                  "saved": sum(e["amount"] for e in cur if e["kind"] == "saving"),
                  "repaid": sum(e["amount"] for e in cur if e["kind"] == "repayment"),
                  "lent": sum(e["amount"] for e in cur if e["kind"] == "loan_out")},
        "totals": {"fund": fund(g, evs), "lent_out": lent_out(lns, evs),
                   "saved_all": sum(e["amount"] for e in evs if e["kind"] == "saving")},
        "events": [{"id": e["id"], "kind": e["kind"], "member": names.get(e["member_id"]), "member_id": e["member_id"],
                    "amount": e["amount"], "said": e["said"], "source": e["source"]} for e in cur],
        "loans": [{"id": ln["id"], "member": names.get(ln["member_id"]), "principal": ln["principal"], "total": ln["total"],
                   "instalment": ln["instalment"], "instalments": ln["instalments"], "purpose": ln["purpose"],
                   "status": ln["status"], "votes_for": ln["votes_for"], "votes_against": ln["votes_against"],
                   "this_meeting": bool(m and ln["meeting_id"] == m["id"])}
                  for ln in lns if ln["status"] == "asked" or (m and ln["meeting_id"] == m["id"])],
        "cases": [{"id": c["id"], "member": names.get(c["member_id"]), "kind": c["kind"], "place": c["place"],
                   "detail": c["detail"], "plan": c["plan"], "status": c["status"],
                   "this_meeting": bool(m and c["meeting_id"] == m["id"]), "opened": c["created_at"].date().isoformat()}
                  for c in cs if c["status"] != "resolved"],
        "credit": {**credit(g, mems, lns, evs, meets), "confirmed_pct": _confirmed_pct(gid)},
        "meetings": [{"id": x["id"], "held_on": x["held_on"].isoformat(), "status": x["status"]} for x in meets[-12:]],
    }


# ------------------------------------------------------------------------------------------------- understanding
MEET_SCHEMA = {
    "type": "object",
    "properties": {
        "heard": {"type": "string", "description": "if a recording is attached: exactly what was said, in the language spoken; else empty"},
        "events": {"type": "array", "description": "only what these lines actually say, in order; empty if nothing",
                   "items": {"type": "object", "properties": {
                       "type": {"type": "string", "enum": ["absent", "excused", "saving", "repayment", "fine",
                                                           "loan_request", "loan_decision", "problem", "bribe"]},
                       "members": {"type": "array", "items": {"type": "string"},
                                   "description": "member names copied exactly from the member list"},
                       "amount": {"type": "number", "description": "amount for EACH member, as said; 0 if not said"},
                       "approved": {"type": "boolean", "description": "loan_decision only"},
                       "votes_for": {"type": "integer"}, "votes_against": {"type": "integer"},
                       "instalments": {"type": "integer", "description": "loan: number of weekly instalments if said, else 0"},
                       "purpose": {"type": "string", "description": "loan: what the money is for, short, in the group's language"},
                       "kind": {"type": "string", "enum": list(KINDS), "description": "problem: what it is about"},
                       "place": {"type": "string", "enum": list(PLACE_NAMES), "description": "bribe only: which office"},
                       "detail": {"type": "string", "description": "problem or bribe: one short sentence in the group's language, her own facts only"},
                       "said": {"type": "string", "description": "the words this came from"}},
                       "required": ["type", "members"]}},
    },
    "required": ["events"],
}

MEET_SYSTEM = """You keep the books for a women's savings group during its weekly meeting. You only listen: never \
answer, advise or add anything. The group speaks {lang}. Members (copy names EXACTLY as written here): {names}.
Weekly saving: {weekly} per member. Already written down in this meeting: {state}.
From the NEW lines only, list each event actually said, in order:
- saving / repayment / fine: who paid and how much each. If no amount is said for a saving, use {weekly}.
  "The others" / "everyone else" / "the other N" paid: list exactly the members not yet paid and not absent or \
excused ({unpaid}); if a number is said and it does not match that list, list nobody.
- absent: who did not come. excused: a member who cannot pay this week.
- loan_request: who asks, the amount, the purpose. loan_decision: the group's vote on a pending request \
(approved true/false, votes if said).
- problem: a member describes trouble (land or inheritance, violence at home, money, health): kind + one short \
sentence of her facts in {lang}. bribe: someone at an office asked for extra money: place + detail.
Never invent a name, amount or event. Ordinary talk is not an event."""


def _match(name: str, mems: list[dict]) -> dict | None:
    n = " ".join(str(name).split()).casefold()
    if not n:
        return None
    for m in mems:
        if m["name"].casefold() == n:
            return m
    starts = [m for m in mems if m["name"].casefold().startswith(n) or n.startswith(m["name"].casefold().split()[0])]
    return starts[0] if len(starts) == 1 else None


_NUM = re.compile(r"\d[\d,]*")


def _numbers(text: str) -> list[int]:
    """Every whole amount said: ৫০, 1,200, "৫ হাজার", "elfu mbili", "dos mil"."""
    return [int(x.replace(",", "")) for x in _NUM.findall(spoken_numbers(text)) if x.replace(",", "").isdigit()]


def _named(text: str, mems: list[dict]) -> list[dict]:
    """The members this line is about. A first name counts only as a whole word and only when one member has it: a
    group with Mama Otieno and Mama Ouma never credits one of them for the other's money."""
    t = fold(text).casefold()
    names = {m["id"]: fold(m["name"]).casefold() for m in mems}
    full = [m for m in mems if names[m["id"]] in t]
    firsts = [n.split()[0] for n in names.values()]
    words = re.findall(r"[^\W\d_]+(?:[\u0980-\u09ff]+)?|[\u0980-\u09ff]+", t)

    def said(first: str) -> bool:  # Bangla case endings are written onto the name: রিনার, রিনাকে
        bangla = bool(re.search("[\u0980-\u09ff]", first))
        return any(w == first or bangla and w.startswith(first) and len(w) - len(first) <= 3 for w in words)
    return full + [m for m in mems if m not in full and firsts.count(names[m["id"]].split()[0]) == 1
                   and said(names[m["id"]].split()[0])]


def rules_events(text: str, mems: list[dict], weekly: int) -> list[dict]:
    """A simple reading for when the AI is not available: one member named, and a few clear words."""
    text = canon(text)
    speaker = None
    head, sep, rest = text.partition(":")
    if sep and len(head) <= 40:
        speaker = next((m for m in mems if m["name"].casefold() == head.strip().casefold()), None)
        if speaker:
            text = rest
    t = text.casefold()
    named = _named(text, mems)
    nums = _numbers(text)
    has = lambda *ks: any(k in t for k in ks)  # noqa: E731
    out: list[dict] = []
    if has("আসেনি", "আসেননি", "অনুপস্থিত", "absent", "didn't come", "hayupo", "hakuja", "no vino", "faltó"):
        return [{"type": "absent", "members": [m["name"] for m in named], "said": text}] if named else []
    if not named and speaker:
        named = [speaker]  # "Rina: here is my saving" is about Rina
    if len(named) != 1:
        return []
    who = [named[0]["name"]]
    wants = has("চাই", "দরকার", "লাগবে", "want", "ask", "need", "request", "anataka", "nataka", "naomba", "anaomba", "anahitaji",
                "quier", "pide", "pido", "necesit", "solicit")
    paying = has("কিস্তি", "শোধ", "ফেরত", "instalment", "installment", "repay", "repaid", "paid back", "pays back", "rejesh",
                 "abon", "pago", "pagó", "pagué", "paga ", "devolv", "devuelv", "cuota")
    # "Repaid 200 on her loan" has the word loan in it and is money coming in, not a new loan going out.
    if has("ঋণ", "লোন", "loan", "mkopo", "préstamo", "prestamo") and nums and (wants or not paying):
        out.append({"type": "loan_request", "members": who, "amount": max(nums), "said": text})
    elif paying:
        if nums:
            if len(nums) > 1 and nums[0] <= weekly * 4:
                out.append({"type": "saving", "members": who, "amount": nums[0], "said": text})
            out.append({"type": "repayment", "members": who, "amount": nums[-1], "said": text})
    elif has("সঞ্চয়", "জমা", "saving", "saved", "akiba", "ahorr") or (nums and nums[0] == weekly):
        out.append({"type": "saving", "members": who, "amount": nums[0] if nums else weekly, "said": text})
    return out


def _state_line(b: dict) -> tuple[str, str]:
    paid = [m["name"] for m in b["members"] if m["status"] == "paid"]
    gone = [m["name"] for m in b["members"] if m["status"] in ("absent", "excused")]
    unpaid = [m["name"] for m in b["members"] if m["status"] == "wait"]
    pend = [f"{ln['member']} asks {ln['principal']} ({ln['purpose'] or 'no purpose said'})" for ln in b["loans"] if ln["status"] == "asked"]
    state = (f"paid: {', '.join(paid) or 'nobody yet'}; absent/excused: {', '.join(gone) or 'none'}; "
             f"pending loan requests: {'; '.join(pend) or 'none'}")
    return state, ", ".join(unpaid) or "nobody"


def understand(g: dict, b: dict, text: str | None, audio: str | None, mime: str) -> tuple[str, list[dict], str]:
    """Returns (heard text, raw events, source)."""
    mems = members(g["id"])
    llm = get_llm()
    lang = {"bn": "Bangla", "en": "English", "sw": "Swahili", "es": "Spanish"}.get(g["lang"], "the local language")
    if audio and not (llm is not None and getattr(llm, "hears_audio", False) and hasattr(llm, "generate")):
        from .tools import _transcribe
        text, audio = _transcribe(audio, mime, g["lang"]), None
        if not text:
            return "", [], "not_heard"
    if llm is not None and hasattr(llm, "generate"):
        state, unpaid = _state_line(b)
        sysmsg = MEET_SYSTEM.format(lang=lang, names=", ".join(m["name"] for m in mems), weekly=g["weekly_saving"],
                                    state=state, unpaid=unpaid)
        parts = ([{"image": audio, "mime": mime}, {"text": "The new stretch of the meeting is attached as a recording. "
                                                           "Write exactly what was said in `heard`, then list the events."}]
                 if audio else [{"text": "New lines:\n" + (text or "")}])
        try:
            raw = llm.generate(sysmsg, parts, "write_down", MEET_SCHEMA, seconds=25, temperature=0.1)
            heard = (raw.get("heard") or "").strip() if audio else (text or "")
            evs = raw.get("events") if isinstance(raw.get("events"), list) else []
            if audio and not heard and not evs:
                return "", [], "not_heard"
            return heard[:2000], evs[:30], "ai"
        except Exception as exc:  # noqa: BLE001
            log.warning("meeting AI failed: %s", exc)
            _last_error["meeting"] = f"{type(exc).__name__}: {str(exc)[:300]}"
            if audio:
                from .tools import _transcribe
                text = _transcribe(audio, mime, g["lang"])
                if not text:
                    return "", [], "not_heard"
    return (text or "")[:2000], rules_events(text or "", mems, g["weekly_saving"]), "rules"


def _int(v: Any) -> int:
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return 0


def apply(g: dict, mid: int, raw_events: list[dict], heard: str, source: str) -> list[dict]:
    """Checks every event with plain code before it touches the books. Returns what was written (and what not)."""
    gid, weekly = g["id"], g["weekly_saving"]
    mems = members(gid)
    out: list[dict] = []
    cur = events(gid, mid)
    status = {}
    for e in cur:
        if e["kind"] in ("absent", "excused", "saving"):
            status[e["member_id"]] = "paid" if e["kind"] == "saving" else e["kind"]
    for ev in raw_events:
        if not isinstance(ev, dict):
            continue
        typ = ev.get("type")
        said = (ev.get("said") or heard or "")[:500]
        who = [m for m in (_match(n, mems) for n in (ev.get("members") or [])) if m]
        who = list({m["id"]: m for m in who}.values())
        amount = _int(ev.get("amount"))
        if typ in ("absent", "excused"):
            for m in who:
                if status.get(m["id"]) != "paid":
                    add_event(gid, mid, typ, m["id"], 0, said, source)
                    status[m["id"]] = typ
                    out.append({"kind": typ, "member": m["name"], "ok": True})
        elif typ in ("saving", "repayment", "fine"):
            amt = amount or (weekly if typ == "saving" else 0)
            if amt <= 0 or amt > max(weekly * 200, 1_000_000 // 10):
                out.append({"kind": typ, "member": ", ".join(m["name"] for m in who), "ok": False, "why": "amount"})
                continue
            for m in who:
                if typ == "saving" and status.get(m["id"]) == "paid":
                    continue  # already written down: never count twice
                add_event(gid, mid, typ, m["id"], amt, said, source)
                if typ == "saving":
                    status[m["id"]] = "paid"
                out.append({"kind": typ, "member": m["name"], "amount": amt, "ok": True})
        elif typ == "loan_request" and len(who) == 1 and amount > 0:
            n = _int(ev.get("instalments")) or g["instalments"]
            n = max(1, min(n, 52))
            r = _q("INSERT INTO group_loans (group_id, member_id, meeting_id, principal, instalments, purpose) "
                   "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id", (gid, who[0]["id"], mid, amount, n,
                                                              (ev.get("purpose") or "")[:80] or None), one=True)
            f = fund(g, events(gid))
            out.append({"kind": "loan_request", "member": who[0]["name"], "amount": amount, "ok": True,
                        "fund_ok": amount <= f, "fund": f, "loan_id": r["id"]})
        elif typ == "loan_decision":
            pending = [ln for ln in loans(gid) if ln["status"] == "asked"]
            if who:
                pending = [ln for ln in pending if ln["member_id"] == who[0]["id"]]
            if len(pending) != 1:
                out.append({"kind": "loan_decision", "ok": False, "why": "which_loan"})
                continue
            ln = pending[0]
            name = next((m["name"] for m in mems if m["id"] == ln["member_id"]), None)
            vf, va = ev.get("votes_for"), ev.get("votes_against")
            if not ev.get("approved"):
                _q("UPDATE group_loans SET status='declined', votes_for=%s, votes_against=%s WHERE id=%s", (vf, va, ln["id"]))
                out.append({"kind": "loan_declined", "member": name, "amount": ln["principal"], "ok": True})
                continue
            f = fund(g, events(gid))
            if ln["principal"] > f:
                out.append({"kind": "loan_decision", "member": name, "amount": ln["principal"], "ok": False,
                            "why": "fund", "fund": f})
                continue
            total = int(round(ln["principal"] * (1 + float(g["service_pct"]) / 100)))
            inst = math.ceil(total / ln["instalments"])
            _q("UPDATE group_loans SET status='approved', total=%s, instalment=%s, votes_for=%s, votes_against=%s WHERE id=%s",
               (total, inst, vf, va, ln["id"]))
            add_event(gid, mid, "loan_out", ln["member_id"], ln["principal"], said, source, loan_id=ln["id"])
            out.append({"kind": "loan_out", "member": name, "amount": ln["principal"], "instalment": inst,
                        "instalments": ln["instalments"], "ok": True, "votes_for": vf, "votes_against": va})
        elif typ == "problem" and who:
            kind = ev.get("kind") if ev.get("kind") in KINDS else "other"
            detail = (ev.get("detail") or said)[:300]
            out.append(open_case(g, mid, who[0], kind, detail, None))
        elif typ == "bribe":
            place = ev.get("place") if ev.get("place") in PLACE_NAMES else "union_parishad"
            detail = (ev.get("detail") or said)[:300]
            out.append(open_case(g, mid, who[0] if who else None, "bribe", detail, place))
    return out


def open_case(g: dict, mid: int | None, member: dict | None, kind: str, detail: str, place: str | None,
              radar: bool = True) -> dict:
    """A problem raised in the meeting becomes a case with HerEvo's first steps (checked, saved steps: no AI)."""
    from .tools import _saved_plan
    lang, country = g["lang"] if g["lang"] in WEEKDAYS else "en", g["country"]
    hint = {"land": "land inherit জমি", "violence": "beat violence মারধর", "bribe": "bribe office ঘুষ অফিস"}.get(kind, "")
    danger = screen(detail or "").escalate and kind == "violence"
    plan = _saved_plan(f"{detail} {hint}", lang, country, danger)
    plan = {"steps": plan.get("steps", [])[:4], "share": plan.get("share")}
    r = _q("INSERT INTO group_cases (group_id, member_id, meeting_id, kind, place, detail, plan, status) "
           "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
           (g["id"], member["id"] if member else None, mid, kind, place, detail, Jsonb(plan),
            "rights" if kind == "land" and country == "BD" else "open"), one=True)
    if kind == "bribe" and radar and not g["sample"]:  # the public warning map takes real reports only
        db.add_radar(country, (g["place"] or "").strip().lower()[:40] or None, place or "union_parishad", "bribe")
    return {"kind": "case" if kind != "bribe" else "bribe", "case_kind": kind, "member": member["name"] if member else None,
            "place": place, "ok": True, "case_id": r["id"], "danger": danger}


def heard(g: dict, text: str | None, audio: str | None, mime: str = "audio/wav") -> dict:
    m = start_meeting(g["id"])
    b = board(g, m["id"])
    words, raw, source = understand(g, b, text, audio, mime)
    if source == "not_heard":
        return {"heard": "", "results": [], "source": source, "board": b}
    results = apply(g, m["id"], raw, words, source) if words else []
    _append_transcript(m["id"], {"text": words, "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                                 "results": [{k: v for k, v in r.items() if k in ("kind", "member", "amount", "ok", "case_kind", "place")}
                                             for r in results]})
    out = {"heard": words, "results": results, "source": source, "board": board(g, m["id"])}
    if source == "rules" and _last_error.get("meeting"):
        out["note"] = _last_error["meeting"]  # why the AI was not used (no key or URL is ever in it)
    return out


# ------------------------------------------------------------------------------------------------- summary
def summary(g: dict, b: dict) -> str:
    """Built from the numbers, not by the AI, so what is read aloud is exactly what is in the books."""
    L, c = g["lang"] if g["lang"] in WEEKDAYS else "en", g["country"]
    t = b["today"]
    M = lambda n: money(n, c, L)  # noqa: E731
    N = lambda n: num(n, L)  # noqa: E731
    held = dt.date.fromisoformat(b["meeting"]["held_on"]) if b.get("meeting") else localtime.today(c)
    day = WEEKDAYS[L][held.weekday()]
    present = t["present"] if t["present"] is not None else t["total"]
    s: list[str] = []
    loans_ok = [ln for ln in b["loans"] if ln["this_meeting"] and ln["status"] == "approved"]
    # A member's violence case is never named aloud: the group may include people close to the one hurting her.
    new_cases = [x for x in b["cases"] if x["this_meeting"] and x["kind"] != "violence"]
    pname = lambda p: PLACE_NAMES.get(p or "union_parishad", PLACE_NAMES["union_parishad"]).get(L, p)  # noqa: E731
    kname = lambda k: KIND_NAMES.get(k, KIND_NAMES["other"]).get(L, k)  # noqa: E731
    if L == "bn":
        s.append(f"আজ {N(t['total'])} জনের মধ্যে {N(present)} জন এসেছেন।")
        s.append(f"{M(t['saved'])} সঞ্চয়" + (f" আর {M(t['repaid'])} কিস্তি" if t["repaid"] else "") + " জমা হয়েছে।")
        s.append(f"দলের তহবিল এখন {M(b['totals']['fund'])}।")
        for ln in loans_ok:
            s.append(f"{ln['member']}-এর {M(ln['principal'])} ঋণ পাস হয়েছে, সপ্তাহে {M(ln['instalment'])} করে {N(ln['instalments'])} সপ্তাহ।")
        for x in new_cases:
            if x["kind"] == "bribe":
                s.append(f"{pname(x['place'])}-এ ঘুষ চাওয়ার কথা কারও নাম ছাড়া সতর্ক-মানচিত্রে যোগ হয়েছে।")
            else:
                s.append(f"{x['member']}-এর {kname(x['kind'])} বিষয়টি খোলা হয়েছে, HerEvo প্রথম ধাপগুলো দিয়েছে।")
        s.append(f"পরের সভা আগামী {day}।")
    elif L == "sw":
        s.append(f"Leo wamekuja {N(present)} kati ya {N(t['total'])}.")
        s.append(f"Akiba {M(t['saved'])}" + (f", marejesho {M(t['repaid'])}" if t["repaid"] else "") + ".")
        s.append(f"Mfuko wa kikundi sasa ni {M(b['totals']['fund'])}.")
        for ln in loans_ok:
            s.append(f"Mkopo wa {ln['member']} wa {M(ln['principal'])} umekubaliwa: {M(ln['instalment'])} kila wiki kwa wiki {N(ln['instalments'])}.")
        for x in new_cases:
            if x["kind"] == "bribe":
                s.append(f"Hongo katika {pname(x['place'])} imeongezwa kwenye ramani ya tahadhari, bila majina.")
            else:
                s.append(f"Tatizo la {kname(x['kind'])} la {x['member']} limefunguliwa; HerEvo imetoa hatua za kwanza.")
        s.append(f"Mkutano ujao: {day}.")
    elif L == "es":
        s.append(f"Hoy vinieron {N(present)} de {N(t['total'])}.")
        s.append(f"Se ahorraron {M(t['saved'])}" + (f" y se pagaron {M(t['repaid'])} de préstamos" if t["repaid"] else "") + ".")
        s.append(f"El fondo del grupo ahora es de {M(b['totals']['fund'])}.")
        for ln in loans_ok:
            s.append(f"Se aprobó el préstamo de {ln['member']} por {M(ln['principal'])}: {M(ln['instalment'])} por semana durante {N(ln['instalments'])} semanas.")
        for x in new_cases:
            if x["kind"] == "bribe":
                s.append(f"Una mordida en {pname(x['place'])} se agregó al mapa de alertas, sin nombres.")
            else:
                s.append(f"El problema de {kname(x['kind'])} de {x['member']} ya es un caso; HerEvo dio los primeros pasos.")
        s.append(f"Próxima reunión: el {day}.")
    else:
        s.append(f"{N(present)} of {N(t['total'])} came today.")
        s.append(f"{M(t['saved'])} saved" + (f" and {M(t['repaid'])} repaid" if t["repaid"] else "") + ".")
        s.append(f"The group fund is now {M(b['totals']['fund'])}.")
        for ln in loans_ok:
            s.append(f"{ln['member']}'s loan of {M(ln['principal'])} was approved: {M(ln['instalment'])} a week for {N(ln['instalments'])} weeks.")
        for x in new_cases:
            if x["kind"] == "bribe":
                s.append(f"A bribe asked at {pname(x['place'])} was added to the warning map, without names.")
            else:
                s.append(f"{x['member']}'s {kname(x['kind'])} problem is now a case; HerEvo has given the first steps.")
        s.append(f"Next meeting: {day}.")
    return " ".join(s)


def close_meeting(g: dict) -> dict:
    m = open_meeting(g["id"])
    if not m:
        return {"summary": None, "board": board(g)}
    b = board(g, m["id"])
    text = summary(g, b)
    _q("UPDATE meetings SET status='closed', summary=%s, closed_at=now() WHERE id=%s", (text, m["id"]))
    return {"summary": text, "board": board(g, m["id"])}


# ------------------------------------------------------------------------------------------------- programme view
def programme(owner: str) -> dict:
    """Everything a programme (an NGO or a champion with many groups) sees: numbers only, no member names. Her own
    groups, and the groups whose leaders gave her a code (marked followed: she can read their numbers, not open them)."""
    own = owner_groups(owner)
    followed = [g for g in followed_groups(owner) if g["id"] not in {x["id"] for x in own}]
    gs = own + followed
    followed_ids = {g["id"] for g in followed}
    rows, pipeline, kinds, offices = [], {s: 0 for s in CASE_STAGES}, {}, {}
    month_ago = dt.date.today() - dt.timedelta(days=30)
    saved_by_country: dict[str, int] = {}
    tot = {"groups": 0, "members": 0, "ready": 0, "open_cases": 0, "due": 0, "on_time_w": 0}
    for g in gs:
        b = board(g)
        meets = _q("SELECT id, held_on FROM meetings WHERE group_id = %s", (g["id"],)) or []
        month_ids = {m["id"] for m in meets if m["held_on"] >= month_ago}
        saved_month = sum(e["amount"] for e in events(g["id"]) if e["kind"] == "saving" and e["meeting_id"] in month_ids)
        cr = b["credit"]
        allc = cases(g["id"])
        for c in allc:
            idx = CASE_STAGES.index(c["status"]) if c["status"] in CASE_STAGES else 0
            for s in CASE_STAGES[:idx + 1]:
                pipeline[s] += 1
            if c["status"] != "resolved":
                kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
            if c["kind"] == "bribe":
                offices[c["place"] or "union_parishad"] = offices.get(c["place"] or "union_parishad", 0) + 1
        last = b["meetings"][-1] if b["meetings"] else None
        last_events = [e for e in events(g["id"], last["id"])] if last else []
        absent = sum(1 for e in last_events if e["kind"] == "absent")
        rows.append({"id": g["id"], "name": g["name"], "place": g["place"], "country": g["country"], "sample": g["sample"],
                     "last": last["held_on"] if last else None,
                     "came": f"{len(b['members']) - absent} / {len(b['members'])}" if last else "—",
                     "saved_month": saved_month, "on_time": cr["on_time"], "weeks": cr["weeks"], "credit": cr["state"],
                     "open_cases": sum(1 for c in allc if c["status"] != "resolved"), "fund": cr["fund"],
                     "consent": cr["consent"], "members": cr["members"], "shareable": cr["shareable"],
                     "followed": g["id"] in followed_ids})
        tot["groups"] += 1
        tot["members"] += len(b["members"])
        saved_by_country[g["country"]] = saved_by_country.get(g["country"], 0) + saved_month
        tot["ready"] += cr["state"] == "ready"
        tot["open_cases"] += rows[-1]["open_cases"]
        tot["on_time_w"] += cr["on_time"] * max(1, cr["weeks"])
        tot["due"] += max(1, cr["weeks"])
    countries = sorted({g["country"] for g in gs})
    return {"groups": rows, "kpis": {"groups": tot["groups"], "members": tot["members"], "saved_by_country": saved_by_country,
                                     # one number only when it is one currency: taka and shillings are never added
                                     "saved_month": sum(saved_by_country.values()) if len(saved_by_country) < 2 else None,
                                     "on_time": round(tot["on_time_w"] / tot["due"]) if tot["due"] else None,
                                     "credit_ready": tot["ready"], "open_cases": tot["open_cases"]},
            "pipeline": [{"stage": s, "n": pipeline[s]} for s in CASE_STAGES],
            "case_kinds": kinds, "offices": sorted(({"place": k, "n": v} for k, v in offices.items()), key=lambda x: -x["n"]),
            "countries": countries}


# ------------------------------------------------------------------------------------------------- sample groups
SAMPLE = {
    "BD": {"lang": "bn", "weekly": 50, "groups": [
        ("চরপাড়া নারী সমিতি", "হলোখানা, কুড়িগ্রাম", ["সালমা", "রিনা", "নাসরিন", "জবা", "শেফালি", "মর্জিনা", "রহিমা", "কুলসুম", "আয়েশা", "হোসনে আরা", "পারুল", "তাসলিমা"], 30),
        ("যাত্রাপুর মহিলা সমিতি", "যাত্রাপুর, কুড়িগ্রাম", ["আমেনা", "খাদিজা", "ফাতেমা", "মরিয়ম", "সুফিয়া", "রোকেয়া", "জাহানারা", "নূরজাহান", "শাহানা", "লাইলী", "মমতাজ", "বিলকিস", "রাবেয়া", "সাহেরা"], 34),
        ("পাঁচগাছি নারী দল", "পাঁচগাছি, কুড়িগ্রাম", ["রুনা", "ঝর্ণা", "মিনা", "শিউলি", "বেলি", "চম্পা", "পপি", "লাকী", "সাথী", "মুক্তা", "রেহানা", "শিল্পী"], 14),
    ], "problems": [("land", "স্বামী মারা যাওয়ার পর দেবর জমি থেকে সরাতে চাইছে।"), ("violence", "স্বামী মারধর করে, ভয়ে আছেন।"),
                    ("money", "এনজিও ঋণের কিস্তি নিয়ে চাপ দিচ্ছে।")],
       "bribes": [("union_parishad", "জন্ম নিবন্ধনের জন্য বাড়তি ৫০০ টাকা চাইছে।"), ("land_office", "নামজারির জন্য বাড়তি টাকা চাইছে।")],
       "purposes": ["গাভী কেনা", "সেলাই মেশিন", "হাঁস-মুরগি", "দোকানের মাল"]},
    "KE": {"lang": "sw", "weekly": 250, "groups": [
        ("Upendo Women Chama", "Kisian, Kisumu", ["Akinyi", "Atieno", "Awino", "Achieng", "Adhiambo", "Anyango", "Auma", "Apiyo", "Akoth", "Amondi", "Aoko", "Awuor"], 28),
        ("Tumaini Self-Help Group", "Otonglo, Kisumu", ["Wanjiru", "Njeri", "Wambui", "Nyambura", "Mumbua", "Mwende", "Nduku", "Kerubo", "Moraa", "Nafula", "Naliaka", "Chebet", "Jepkosgei", "Wairimu", "Zawadi"], 36),
        ("Baraka Widows Group", "Ojola, Kisumu", ["Mama Otieno", "Mama Ouma", "Rose", "Grace", "Mary", "Jane", "Esther", "Ruth", "Lucy", "Mercy", "Faith", "Joyce", "Sarah", "Beatrice"], 12),
    ], "problems": [("land", "Shemeji zake wanasema shamba ni la ukoo na wanataka kuliuza."), ("violence", "Mume wake anampiga."),
                    ("money", "Mkopeshaji wa simu anamtishia.")],
       "bribes": [("union_parishad", "Ofisi ya chifu inataka pesa ya ziada kwa barua ya ardhi."), ("police", "Polisi walikataa kuandika ripoti bila pesa.")],
       "purposes": ["kununua mbuzi", "biashara ya samaki", "mbegu", "duka"]},
    "MX": {"lang": "es", "weekly": 50, "groups": [
        ("Grupo de Ahorro Las Flores", "Santa María del Valle, Oaxaca", ["Rosa", "Guadalupe", "Lucía", "Carmen", "Juana", "Teresa", "Elena", "Marta", "Silvia", "Irma", "Norma", "Alicia"], 29),
        ("Mujeres del Maíz", "San Mateo, Oaxaca", ["Verónica", "Leticia", "Patricia", "Gloria", "Yolanda", "Rocío", "Beatriz", "Esperanza", "Josefina", "Catalina", "Marisol", "Araceli", "Dolores"], 35),
        ("Caja Nueva Esperanza", "El Rosario, Oaxaca", ["Ana", "Berta", "Cecilia", "Delia", "Eva", "Fabiola", "Graciela", "Hilda", "Inés", "Julia"], 13),
    ], "problems": [("land", "Su cuñado dice que la parcela no le toca y la quiere vender."), ("violence", "Su esposo la golpea."),
                    ("money", "Una financiera la presiona con los pagos.")],
       "bribes": [("union_parishad", "En la presidencia municipal le piden dinero extra por un acta."), ("land_office", "Le piden dinero extra por el trámite de la parcela.")],
       "purposes": ["comprar gallinas", "máquina de coser", "puesto de comida", "semilla"]},
}


def make_samples(owner: str, country: str = "BD") -> list[str]:
    """Made-up groups with months of made-up meetings, so the programme view can be shown. Marked as samples."""
    spec = SAMPLE.get(country, SAMPLE["BD"])
    rnd = random.Random(f"{owner}-{country}")
    ids = []
    today = localtime.today(country)
    for gi, (name, place, names, weeks) in enumerate(spec["groups"]):
        gid = create_group(owner, name, names, place, country, spec["lang"], spec["weekly"], opening_fund=0, sample=True)
        g = _q("SELECT * FROM groups WHERE id = %s", (gid,), one=True)
        mems = members(gid)
        reliable = 0.97 if gi != 2 else 0.86
        last_offset = 0 if gi != 2 else 18  # the third group has missed its recent meetings
        active: list[dict] = []
        for w in range(weeks):
            held = today - dt.timedelta(days=7 * (weeks - 1 - w) + last_offset)
            m = _q("INSERT INTO meetings (group_id, held_on, status, summary, closed_at) VALUES (%s,%s,'closed','',now()) RETURNING id",
                   (gid, held), one=True)
            mid = m["id"]
            for mem in mems:
                r = rnd.random()
                if r > reliable + 0.02:
                    add_event(gid, mid, "absent", mem["id"], 0, None, "sample")
                else:
                    add_event(gid, mid, "saving", mem["id"], spec["weekly"], None, "sample")
            for ln in list(active):
                if ln["left"] > 0 and rnd.random() < reliable:
                    add_event(gid, mid, "repayment", ln["member_id"], ln["instalment"], None, "sample")
                    ln["left"] -= 1
                if ln["left"] <= 0:
                    active.remove(ln)
            if w >= 4 and w % 5 == 0:
                mem = rnd.choice(mems)
                f = fund(g, events(gid))
                principal = min(spec["weekly"] * rnd.choice([40, 60, 80, 100]), (f // spec["weekly"]) * spec["weekly"] // 2)
                if principal >= spec["weekly"] * 10:
                    total = int(round(principal * 1.05))
                    inst = math.ceil(total / 10)
                    r = _q("INSERT INTO group_loans (group_id, member_id, meeting_id, principal, total, instalment, instalments, "
                           "purpose, status, votes_for, votes_against) VALUES (%s,%s,%s,%s,%s,%s,10,%s,'approved',%s,0) RETURNING id",
                           (gid, mem["id"], mid, principal, total, inst, rnd.choice(spec["purposes"]), len(mems) - 1), one=True)
                    add_event(gid, mid, "loan_out", mem["id"], principal, None, "sample", loan_id=r["id"])
                    active.append({"member_id": mem["id"], "instalment": inst, "left": 10})
            if w in (weeks - 9, weeks - 3):
                kind, detail = spec["problems"][(gi + w) % len(spec["problems"])]
                c = open_case(g, mid, mems[(w * 7 + gi) % len(mems)], kind, detail, None, radar=False)
                _q("UPDATE group_cases SET created_at = %s WHERE id = %s", (localtime.at(held, 9, country), c["case_id"]))
                st = "resolved" if w == weeks - 9 and gi == 0 else ("office" if gi == 1 else "rights")
                set_case_status(gid, c["case_id"], st)
                who = {"land": "Legal aid (sample)", "violence": "Trained helper (sample)", "money": "Money mentor (sample)"}.get(kind)
                note = {"en": "Called her; papers requested.", "bn": "ফোন করা হয়েছে; কাগজ চাওয়া হয়েছে।",
                        "sw": "Tumempigia simu; tumeomba karatasi.", "es": "Se le llamó; se pidieron los papeles."}[spec["lang"]]
                at = localtime.at(held, 10, country) + dt.timedelta(hours=rnd.choice([6, 20, 30, 52]))
                _q("UPDATE group_cases SET assigned = %s, notes = %s, next_date = %s WHERE id = %s",
                   (who, Jsonb([{"at": at.isoformat(timespec="seconds"), "text": note}]),
                    None if st == "resolved" else today + dt.timedelta(days=rnd.choice([2, 5, 9])), c["case_id"]))
            if w in (weeks - 6, weeks - 2):
                place, detail = spec["bribes"][(gi + w) % len(spec["bribes"])]
                b = open_case(g, mid, None, "bribe", detail, place, radar=False)
                _q("UPDATE group_cases SET created_at = %s WHERE id = %s", (localtime.at(held, 9, country), b["case_id"]))
        set_consent(gid, len(mems) - 1 if gi < 2 else 0)
        ids.append(gid)
    return ids
