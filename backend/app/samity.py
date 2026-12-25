"""The samity, confirmed by its own members.

A paper savings book is kept by one literate member, and disputes surface only at share-out, months later. Here,
after each meeting every member gets a text with her own line ("14 Dec: you saved 50 and repaid 200. Your savings:
1,250. Loan left: 1,800. Reply YES 4821 if right"), on any phone. A YES confirms her line; a NO is a dispute the
group sees at once. Confirmed lines are witnessed records (proofs.py), so the group's share of confirmed lines
becomes part of its credit passport, and a member can turn her own confirmed history into a proof.

Also: each member's balance, and the share-out at the end of a cycle.
"""
from __future__ import annotations

import hashlib
import json

from . import groups, proofs, sms
from .localtime import label
from .money import CURRENCY

LINE = {
    "bn": "{date}: {parts}। আপনার মোট সঞ্চয় {saved}।{loan}",
    "en": "{date}: {parts}. Your savings: {saved}.{loan}",
    "sw": "{date}: {parts}. Akiba yako: {saved}.{loan}",
    "es": "{date}: {parts}. Sus ahorros: {saved}.{loan}",
}
PARTS = {
    "bn": {"saving": "সঞ্চয় {a}", "repayment": "কিস্তি {a}", "fine": "জরিমানা {a}", "absent": "অনুপস্থিত", "excused": "ছুটি",
           "loan_out": "ঋণ নিয়েছেন {a}", "none": "কোনো লেনদেন নেই", "loan": " বাকি ঋণ {a}।"},
    "en": {"saving": "saved {a}", "repayment": "repaid {a}", "fine": "fine {a}", "absent": "absent", "excused": "excused",
           "loan_out": "loan taken {a}", "none": "nothing recorded", "loan": " Loan left: {a}."},
    "sw": {"saving": "akiba {a}", "repayment": "marejesho {a}", "fine": "faini {a}", "absent": "hakuhudhuria", "excused": "ruhusa",
           "loan_out": "mkopo {a}", "none": "hakuna kilichoandikwa", "loan": " Mkopo uliobaki: {a}."},
    "es": {"saving": "ahorró {a}", "repayment": "pagó {a}", "fine": "multa {a}", "absent": "ausente", "excused": "justificada",
           "loan_out": "préstamo {a}", "none": "nada registrado", "loan": " Préstamo pendiente: {a}."},
}


def _q(sql: str, args: tuple = (), one: bool = False):
    return groups._q(sql, args, one)


def _owned(owner: str, gid: str) -> dict:
    g = groups.group_row(owner, gid)
    if not g:
        raise ValueError("no such group")
    return g


# ------------------------------------------------------------------ phones: each member can be reached
def set_phone(owner: str, gid: str, member_id: int, phone: str) -> dict:
    g = _owned(owner, gid)
    m = _q("SELECT * FROM group_members WHERE id = %s AND group_id = %s", (member_id, gid), one=True)
    if not m:
        raise ValueError("no such member")
    from . import db
    keys = db.contact_keys(db.normal_contact(phone, g["country"]), g["country"])
    same = _q("SELECT id FROM circle WHERE owner = %s AND phone_key = ANY(%s) AND active", (owner, keys), one=True)
    cid = same["id"] if same else proofs.add_person(owner, m["name"], phone, f"{g['name']}", g["country"])["id"]
    _q("UPDATE group_members SET circle_id = %s WHERE id = %s", (cid, member_id))
    return {"member": m["name"], "circle_id": cid}


# ------------------------------------------------------------------ balances
def balances(g: dict, meeting_id: int | None = None) -> list[dict]:
    """Every member's savings and loan, now or as they stood when one meeting closed. A line a member confirmed is
    about that evening: money that came in later must not make her signed line look changed."""
    mems = groups.members(g["id"])
    evs = groups.events(g["id"])
    lns = [ln for ln in groups.loans(g["id"]) if ln["status"] == "approved"]
    if meeting_id is not None:
        upto = {r["id"] for r in _q("""SELECT m.id FROM meetings m JOIN meetings x ON x.id = %s AND x.group_id = m.group_id
                                       WHERE (m.held_on, m.id) <= (x.held_on, x.id)""", (meeting_id,)) or []}
        evs = [e for e in evs if e["meeting_id"] is None or e["meeting_id"] in upto]
        lns = [ln for ln in lns if ln["meeting_id"] is None or ln["meeting_id"] in upto]
    out = []
    for m in mems:
        mine = [e for e in evs if e["member_id"] == m["id"]]
        saved = sum(e["amount"] for e in mine if e["kind"] == "saving")
        repaid = sum(e["amount"] for e in mine if e["kind"] == "repayment")
        owed = sum(ln["total"] for ln in lns if ln["member_id"] == m["id"])
        out.append({"id": m["id"], "name": m["name"], "saved": saved, "repaid": repaid,
                    "fines": sum(e["amount"] for e in mine if e["kind"] == "fine"),
                    "loan_left": max(0, owed - repaid), "absent": sum(1 for e in mine if e["kind"] == "absent"),
                    "reachable": bool(m.get("circle_id"))})
    return out


def _fmt(n: int, g: dict) -> str:
    return groups.money(int(n), g["country"], g["lang"])


def member_line(g: dict, meeting_id: int, member_id: int) -> tuple[str, dict]:
    """Her own line for one meeting, and the facts it rests on (hashed into the record)."""
    meet = _q("SELECT * FROM meetings WHERE id = %s AND group_id = %s", (meeting_id, g["id"]), one=True)
    if not meet:
        raise ValueError("no such meeting")
    lang = g["lang"] if g["lang"] in LINE else "en"
    mine = [e for e in groups.events(g["id"], meeting_id) if e["member_id"] == member_id]
    bal = next((b for b in balances(g, meeting_id) if b["id"] == member_id), None)
    if bal is None:
        raise ValueError("no such member")
    totals: dict[str, int] = {}
    for e in mine:
        totals[e["kind"]] = totals.get(e["kind"], 0) + e["amount"]
    p = PARTS[lang]
    parts = [p[k].format(a=_fmt(v, g)) for k, v in totals.items() if k in p] or [p["none"]]
    text = LINE[lang].format(date=label(meet["held_on"], lang), parts=", ".join(parts), saved=_fmt(bal["saved"], g),
                             loan=p["loan"].format(a=_fmt(bal["loan_left"], g)) if bal["loan_left"] else "")
    facts = {"group": g["id"], "meeting": meeting_id, "member": member_id, "date": meet["held_on"].isoformat(),
             "this_meeting": totals, "saved": bal["saved"], "loan_left": bal["loan_left"]}
    return text, facts


def _meeting_subject(owner: str, ref: str, lang: str) -> dict:
    gid, mid, member = ref.split(":")
    g = _owned(owner, gid)
    text, facts = member_line(g, int(mid), int(member))
    h = hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()
    return {"hash": h, "statement": text[:150],
            "claim": {"type": "samity_line", "kind": "samity", "date": facts["date"], "country": g["country"],
                      "currency": CURRENCY.get(g["country"]),
                      "amount": float(facts["this_meeting"].get("saving", 0)), "repaid": facts["this_meeting"].get("repayment", 0),
                      "saved_to_date": facts["saved"], "loan_left": facts["loan_left"]}}


proofs.SUBJECTS["meeting"] = _meeting_subject


# ------------------------------------------------------------------ every member confirms her own line
def ask_members(owner: str, gid: str, meeting_id: int, base_url: str = "") -> dict:
    g = _owned(owner, gid)
    mems = [m for m in groups.members(gid) if m.get("circle_id")]
    sent, skipped = [], 0
    for m in mems:
        try:
            r = proofs.ask(owner, "meeting", f"{gid}:{meeting_id}:{m['id']}", [m["circle_id"]], g["name"], g["lang"], base_url)
        except PermissionError:
            skipped += 1
            continue
        sent += r
    return {"sent": len(sent), "not_reachable": len(groups.members(gid)) - len(mems), "over_limit": skipped}


def confirmations(owner: str, gid: str, meeting_id: int) -> list[dict]:
    _owned(owner, gid)  # only her own group
    out = []
    for m in groups.members(gid):
        reqs = proofs.requests_for(owner, "meeting", f"{gid}:{meeting_id}:{m['id']}")
        last = reqs[-1] if reqs else None
        out.append({"member_id": m["id"], "name": m["name"], "reachable": bool(m.get("circle_id")),
                    "status": last["status"] if last else None, "channel": last["channel"] if last else None})
    return out


def confirmed_pct(gid: str) -> int | None:
    """Of the lines sent to members for confirmation, how many they confirmed (the credit passport uses this)."""
    r = _q("""SELECT count(*) FILTER (WHERE status = 'yes') AS yes, count(*) FILTER (WHERE status IN ('yes', 'no')) AS answered
              FROM witness_requests WHERE subject_kind = 'meeting' AND subject_ref LIKE %s""", (gid + ":%",), one=True)
    return round(100 * r["yes"] / r["answered"]) if r and r["answered"] else None


def disputes(owner: str, gid: str) -> list[dict]:
    rows = _q("""SELECT w.subject_ref, w.statement, w.answered_at FROM witness_requests w
                 WHERE w.owner = %s AND w.subject_kind = 'meeting' AND w.subject_ref LIKE %s AND w.status = 'no'
                 ORDER BY w.answered_at DESC LIMIT 20""", (owner, gid + ":%")) or []
    names = {m["id"]: m["name"] for m in groups.members(gid)}
    return [{"member": names.get(int(r["subject_ref"].split(":")[2])), "line": r["statement"],
             "at": r["answered_at"].isoformat() if r["answered_at"] else None} for r in rows]


# ------------------------------------------------------------------ share-out at the end of a cycle
def share_out(g: dict) -> dict:
    """Each member gets back the cash in the fund in proportion to what she saved. Loans still out are shown,
    because they should come back before the share-out."""
    bal = balances(g)
    b = groups.board(g)
    pot = int(b["totals"]["fund"])
    saved_total = sum(x["saved"] for x in bal)
    rows = []
    # whole units only, and the parts add up to the fund exactly: the units left by rounding down go, one each, to the
    # members whose share was cut the most
    paid = {x["id"]: pot * x["saved"] // saved_total if saved_total else 0 for x in bal}
    if saved_total and pot > 0:
        cut = sorted(bal, key=lambda x: (-(pot * x["saved"] % saved_total), x["id"]))
        for x in cut[:pot - sum(paid.values())]:
            paid[x["id"]] += 1
    for x in bal:
        share = paid[x["id"]]
        rows.append({"id": x["id"], "name": x["name"], "saved": x["saved"], "payout": share, "gain": share - x["saved"],
                     "loan_left": x["loan_left"]})
    return {"fund": pot, "saved_total": saved_total, "growth_pct": round(100 * (pot - saved_total) / saved_total, 1) if saved_total else 0,
            "loans_out": b["totals"]["lent_out"], "members": rows, "currency": b["group"]["currency"]}


def send_share_out(owner: str, gid: str) -> int:
    g = _owned(owner, gid)
    so = share_out(g)
    texts = {"bn": "HerEvo {g}: ভাগের দিন। আপনার সঞ্চয় {s}, আপনি পাবেন {p}।", "en": "HerEvo {g}: share-out. You saved {s}; you receive {p}.",
             "sw": "HerEvo {g}: mgao. Uliweka {s}; utapokea {p}.", "es": "HerEvo {g}: reparto. Usted ahorró {s}; recibe {p}."}
    t = texts.get(g["lang"], texts["en"])
    n = 0
    for m in groups.members(gid):
        row = next((r for r in so["members"] if r["id"] == m["id"]), None)
        if not row or not m.get("circle_id"):
            continue
        c = _q("SELECT phone_enc, country FROM circle WHERE id = %s", (m["circle_id"],), one=True)
        sms.send(sms.open_phone(c["phone_enc"]), t.format(g=g["name"], s=_fmt(row["saved"], g), p=_fmt(row["payout"], g)), c["country"])
        n += 1
    return n
