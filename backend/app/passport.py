"""The credit passport: a woman's record, turned into something a lender can rely on without a visit.

Other credit scores for women without a bank history read phone data, or ask a loan officer to believe what she
says. This one is built only from what is on her own record, and it weighs most what other people confirmed from
their own phones:

- how long she has kept records of saving and repaying, and how regularly;
- how she repays (her own loans, or her loans in the group);
- how much of her money record was confirmed by someone else, from that person's own phone;
- whether the sealed record is unchanged; whether her group meets and its members confirm the books.

Every point is explained, in her language in the app and in English for the lender, with what would raise it.
She chooses who may check it (a code she can cancel), sees every check, and each paid check sends a proof dividend
to her savings group. The lender gets the passport signed (Ed25519): it can be stored, and anyone can verify it
later against HerEvo's public key. It never shows her words, her witnesses' names or numbers, or her group's
member names.

Two kinds of holder: a woman with HerEvo on her own phone ("self": her khata and the groups she runs), and a
samity member who has only a basic phone ("member": her line in the group's book and her own confirmations of it).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import secrets

from . import db, groups, khata, localtime, partners, pricing, proofs
from .money import CURRENCY as ISO

MAX_CHECKS_PER_SHARE = 5
FACTORS = ("history", "regular", "repay", "confirmed", "intact", "group")
MAX = {"history": 25, "regular": 20, "repay": 20, "confirmed": 20, "intact": 5, "group": 10}
EXPLAIN = {  # for the lender, in English; the app says the same in her language
    "history": "Months with savings or repayments on record (full marks at 12).",
    "regular": "Of the last 6 months, how many have a saving on record.",
    "repay": "Instalments paid against instalments due. With no loan yet, half marks.",
    "confirmed": "Share of her money records confirmed by another person from that person's own phone, each weighted by "
                 "how independent the witness is (friends confirming each other, a closed circle, or a witness who "
                 "confirms for many women count for less).",
    "intact": "The sealed record is unchanged and nothing is disputed.",
    "group": "She is in a savings group that meets (full marks at 26 meetings) and whose members confirm its books.",
}
BANDS = ((75, "strong"), (50, "good"), (30, "building"), (0, "starting"))


def _q(sql: str, args: tuple = (), one: bool = False):
    with db.pool().connection() as conn:
        cur = conn.execute(sql, args)
        if cur.description is None:
            return None
        return cur.fetchone() if one else cur.fetchall()


def _months_back(n: int, country: str | None) -> list[str]:
    """This month and the ones before it, where she lives: a new month starts in Dhaka six hours before the server's."""
    d = localtime.today(country).replace(day=1)
    out = []
    for _ in range(n):
        out.append(d.strftime("%Y-%m"))
        d = (d - dt.timedelta(days=1)).replace(day=1)
    return out


def _band(score: int) -> str:
    return next(b for floor, b in BANDS if score >= floor)


def _repay_pct(lns: list[dict], evs: list[dict], order: dict, member_id: int | None) -> tuple[int | None, int]:
    """Paid against due for approved loans, counting due instalments by closed meetings since the loan."""
    due_total = paid_total = n = 0
    for ln in lns:
        if ln["status"] != "approved" or ln["meeting_id"] not in order or (member_id and ln["member_id"] != member_id):
            continue
        n += 1
        weeks = len(order) - 1 - order[ln["meeting_id"]]
        due = min(ln["instalments"], max(0, weeks)) * ln["instalment"]
        paid = sum(e["amount"] for e in evs if e["kind"] == "repayment" and e["member_id"] == ln["member_id"]
                   and (e["meeting_id"] or 0) > ln["meeting_id"])
        due_total += due
        paid_total += min(paid, due)
    if n == 0:
        return None, 0
    return (100 if due_total == 0 else round(100 * paid_total / due_total)), n


def _assemble(f: dict, facts: dict, flags: list[str]) -> dict:
    factors = [{"k": k, "points": max(0, min(MAX[k], round(f[k]))), "max": MAX[k], "why": EXPLAIN[k]} for k in FACTORS]
    score = sum(x["points"] for x in factors)
    gap = max(factors, key=lambda x: (x["max"] - x["points"]) if x["k"] != "intact" else -1)
    return {"score": score, "band": _band(score), "factors": factors, "facts": facts, "flags": flags,
            "raise": gap["k"] if gap["max"] - gap["points"] > 2 else None,
            "thin_file": facts.get("months_on_record", 0) < 3}


# ------------------------------------------------------------------ a woman with HerEvo on her phone
def for_self(owner: str) -> dict:
    rows = [e for e in khata.entries(owner, None) if not e["voided"] and e["kind"] != "void"]
    money = [e for e in rows if e["kind"] in ("saving", "repayment", "income", "loan")]
    months = sorted({e["happened_on"][:7] for e in money if e["kind"] in ("saving", "repayment")})
    at = _q("SELECT country FROM khata WHERE owner = %s ORDER BY seq DESC LIMIT 1", (owner,), one=True)
    country = at["country"] if at else None
    last6 = set(_months_back(6, country))
    saving_months = {e["happened_on"][:7] for e in money if e["kind"] == "saving"} & last6
    flags: list[str] = []

    # repaying: months with a repayment since her first loan, out of the months since (not counting this month)
    loans = sorted(e["happened_on"][:7] for e in money if e["kind"] == "loan")
    repay_pct, loans_n = None, len(loans)
    if loans:
        since = [m for m in _months_back(36, country)[1:] if loans[0] <= m]
        paid_months = {e["happened_on"][:7] for e in money if e["kind"] == "repayment"}
        repay_pct = 100 if not since else round(100 * len(paid_months & set(since)) / len(since))

    # confirmed by someone else from their own phone, through HerEvo (not a name she typed)
    # each record counts as much as its most independent confirmation (integrity.py)
    from . import integrity
    seqs = [str(e["seq"]) for e in money if e["kind"] != "loan"]
    best: dict[str, float] = {}
    if seqs:
        res = integrity.refresh()
        for r in _q("""SELECT id, subject_ref FROM witness_requests WHERE owner = %s AND subject_kind = 'khata'
                       AND status = 'yes' AND subject_ref = ANY(%s)""", (owner, seqs)) or []:
            w = res.weights.get(r["id"], (1.0, []))[0]
            best[r["subject_ref"]] = max(best.get(r["subject_ref"], 0.0), w)
    conf = set(best)
    confirmed_pct = round(100 * sum(best.values()) / len(seqs)) if seqs else 0
    raw_pct = round(100 * len(conf) / len(seqs)) if seqs else 0
    ig = integrity.for_owner(owner)
    for f, name in (("busy", "busy_witness"), ("closed", "closed_circle"), ("reciprocal", "mutual_witnesses"),
                    ("self", "self_witness"), ("batch", "batch_witness")):
        if f in ig["flags"]:
            flags.append(name)

    seal = khata.verify(owner)
    if not seal["ok"]:
        flags.append("record_changed")

    # her groups: the best one she runs
    best = None
    for g in groups.owner_groups(owner):
        b = groups.board(g)
        c = b["credit"]
        if best is None or c["weeks"] > best["weeks"]:
            best = {"weeks": c["weeks"], "on_time": c["on_time"], "confirmed_pct": c.get("confirmed_pct"), "gid": g["id"],
                    "sample": bool(g.get("sample"))}
    if repay_pct is None and best and best["weeks"]:
        repay_pct_group = best["on_time"]
    else:
        repay_pct_group = None
    last = max((e["happened_on"] for e in money), default=None)
    if last and (localtime.today(country) - dt.date.fromisoformat(last)).days > 60:
        flags.append("stale")
    if any(e["sample"] for e in money) or (best and best["sample"]):
        flags.append("sample_data")

    f = {
        "history": MAX["history"] * min(1, len(months) / 12),
        "regular": MAX["regular"] * len(saving_months) / 6,
        "repay": MAX["repay"] * (repay_pct / 100 if repay_pct is not None else
                                 (repay_pct_group / 100 if repay_pct_group is not None else 0.5)),
        "confirmed": MAX["confirmed"] * confirmed_pct / 100,
        "intact": MAX["intact"] if seal["ok"] else 0,
        "group": 0 if not best else MAX["group"] * (0.6 * min(1, best["weeks"] / 26) +
                                                    0.4 * ((best["confirmed_pct"] or 0) / 100)),
    }
    # Money in two currencies is never added up: the totals are in the currency she records most, and any other
    # currency is listed beside them for the lender to see.
    year = set(_months_back(12, country))
    amounts: dict[str, dict[str, float]] = {}
    count: dict[str, int] = {}
    for e in money:
        if e.get("currency"):
            count[e["currency"]] = count.get(e["currency"], 0) + 1
            if e["kind"] in ("saving", "income") and e["happened_on"][:7] in year:
                by = amounts.setdefault(e["currency"], {"saving": 0.0, "income": 0.0})
                by[e["kind"]] += e["amount"] or 0
    cur = max(count, key=lambda c: count[c], default=None)
    main = amounts.pop(cur, {"saving": 0.0, "income": 0.0})
    saved_12, income_12 = main["saving"], main["income"]
    other = {c: {"saved_12m": round(v["saving"]), "income_12m": round(v["income"])} for c, v in amounts.items()}
    facts = {"months_on_record": len(months), "saving_months_of_last_6": len(saving_months), "loans_on_record": loans_n,
             "repaid_pct": repay_pct if repay_pct is not None else repay_pct_group, "records": len(money),
             "confirmed_records": len(conf), "confirmed_pct": confirmed_pct, "confirmed_raw_pct": raw_pct,
             "independence": ig["independence"], "seal_ok": seal["ok"],
             "in_group": best is not None, "group_meetings": best["weeks"] if best else 0, "group_confirmed_pct": best["confirmed_pct"] if best else None,
             "saved_12m": round(saved_12), "income_12m": round(income_12), "currency": cur, **({"other_currencies": other} if other else {}),
             "first": min((e["happened_on"] for e in money), default=None), "last": last}
    return {"holder": "self", **_assemble(f, facts, flags)}


# ------------------------------------------------------------------ a samity member with a basic phone
def for_member(gid: str, member_id: int) -> dict:
    g = _q("SELECT * FROM groups WHERE id = %s", (gid,), one=True)
    m = _q("SELECT * FROM group_members WHERE id = %s AND group_id = %s", (member_id, gid), one=True)
    if not g or not m:
        raise ValueError("no such member")
    evs = groups.events(gid)
    meets = _q("SELECT id, held_on, status FROM meetings WHERE group_id = %s ORDER BY held_on, id", (gid,)) or []
    held = {x["id"]: x["held_on"] for x in meets}
    closed = [x for x in meets if x["status"] == "closed"]
    order = {x["id"]: i for i, x in enumerate(closed)}
    mine = [e for e in evs if e["member_id"] == member_id]
    when = lambda e: held.get(e["meeting_id"]) or e["created_at"].date()  # noqa: E731
    months = sorted({when(e).strftime("%Y-%m") for e in mine if e["kind"] in ("saving", "repayment")})
    last6 = set(_months_back(6, g["country"]))
    saving_months = {when(e).strftime("%Y-%m") for e in mine if e["kind"] == "saving"} & last6
    repay_pct, loans_n = _repay_pct(groups.loans(gid), evs, order, member_id)
    r = _q("""SELECT count(*) FILTER (WHERE status = 'yes') AS yes, count(*) FILTER (WHERE status = 'no') AS no,
                     count(*) AS asked FROM witness_requests WHERE subject_kind = 'meeting' AND subject_ref LIKE %s""",
           (f"{gid}:%:{member_id}",), one=True)
    attended = sum(1 for x in closed if any(e["meeting_id"] == x["id"] and e["kind"] == "saving" for e in mine))
    flags = []
    if r["no"]:
        flags.append("disputed_line")
    if g["sample"]:
        flags.append("sample_data")
    gconf = groups._confirmed_pct(gid)
    f = {
        "history": MAX["history"] * min(1, len(months) / 12),
        "regular": MAX["regular"] * len(saving_months) / 6,
        "repay": MAX["repay"] * (repay_pct / 100 if repay_pct is not None else 0.5),
        "confirmed": MAX["confirmed"] * (r["yes"] / r["asked"] if r["asked"] else 0),
        "intact": 0 if r["no"] else MAX["intact"],
        "group": MAX["group"] * (0.6 * min(1, len(closed) / 26) + 0.4 * ((gconf or 0) / 100)),
    }
    facts = {"months_on_record": len(months), "saving_months_of_last_6": len(saving_months), "loans_on_record": loans_n,
             "repaid_pct": repay_pct, "meetings": len(closed), "meetings_saved_at": attended,
             "lines_sent": r["asked"], "lines_confirmed": r["yes"], "lines_disputed": r["no"],
             "group_confirmed_pct": gconf, "saved_total": sum(e["amount"] for e in mine if e["kind"] == "saving"),
             "currency": ISO.get(g["country"], "BDT"),
             "first": min((when(e).isoformat() for e in mine), default=None),
             "last": max((when(e).isoformat() for e in mine), default=None)}
    return {"holder": "member", **_assemble(f, facts, flags)}


# ------------------------------------------------------------------ sharing: her code, her choice
def _token() -> str:
    s = "".join(secrets.choice(proofs.ALPHABET) for _ in range(8))
    return f"CP-{s[:4]}-{s[4:]}"


def share(owner: str, partner: str | None = None, days: int = 14, holder: str = "self", gid: str | None = None,
          member_id: int | None = None, dividend_gid: str | None = None) -> dict:
    if holder == "member":
        if not gid or not member_id or not _q("SELECT 1 FROM group_members WHERE id = %s AND group_id = %s", (member_id, gid), one=True):
            raise ValueError("no such member")
        dividend_gid = gid
    elif dividend_gid and not groups.group_row(owner, dividend_gid):
        raise ValueError("no such group")
    elif not dividend_gid:
        mine = groups.owner_groups(owner)
        dividend_gid = mine[0]["id"] if mine else None
    token = _token()
    sent_to = None
    if holder == "member":  # the code goes only to her own phone: she decides which lender gets it
        m = _q("""SELECT c.phone_enc, c.country, g.lang FROM group_members m JOIN circle c ON c.id = m.circle_id
                  JOIN groups g ON g.id = m.group_id WHERE m.id = %s""", (member_id,), one=True)
        if not m:
            raise ValueError("add her phone number first: the code is sent to her own phone")
        sent_to = m
    _q("""INSERT INTO passport_shares (token, owner, holder, group_id, member_id, partner, dividend_gid, expires_at)
          VALUES (%s,%s,%s,%s,%s,%s,%s, now() + make_interval(days => %s))""",
       (token, owner, holder, gid, member_id, (" ".join((partner or "").split())[:80]) or None, dividend_gid,
        max(1, min(int(days), 90))))
    out = share_out(_q("SELECT * FROM passport_shares WHERE token = %s", (token,), one=True))
    if sent_to:
        from . import sms
        t = MEMBER_CODE.get(sent_to["lang"], MEMBER_CODE["en"]).format(code=token, days=max(1, min(int(days), 90)))
        sms.send(sms.open_phone(sent_to["phone_enc"]), t, sent_to["country"])
        out = {**out, "token": None, "sent_to_her_phone": True}
    return out


MEMBER_CODE = {
    "bn": "HerEvo: আপনার সঞ্চয়-পাসপোর্ট কোড {code}। শুধু আপনার পছন্দের ঋণদাতাকে দিন। {days} দিন কাজ করবে।",
    "en": "HerEvo: your savings passport code is {code}. Give it only to a lender you choose. It works for {days} days.",
    "sw": "HerEvo: nambari ya pasipoti yako ya akiba ni {code}. Mpe mkopeshaji unayemchagua tu. Inafanya kazi siku {days}.",
    "es": "HerEvo: su código de pasaporte de ahorro es {code}. Déselo solo a la financiera que usted elija. Sirve {days} días.",
}


def share_out(r: dict) -> dict:
    checks = _q("""SELECT c.at, c.dividend, coalesce(c.dividend_currency, c.currency) AS currency, p.name AS partner FROM passport_checks c JOIN partners p ON p.id = c.partner_id
                   WHERE c.token = %s ORDER BY c.at DESC""", (r["token"],)) or []
    return {"token": r["token"], "holder": r["holder"], "partner": r["partner"], "revoked": r["revoked"],
            "expires_at": r["expires_at"].isoformat(), "dividend_gid": r["dividend_gid"],
            "active": not r["revoked"] and r["expires_at"] > dt.datetime.now(dt.timezone.utc) and len(checks) < MAX_CHECKS_PER_SHARE,
            "checks": [{"by": c["partner"], "at": c["at"].isoformat(timespec="seconds"), "dividend": c["dividend"],
                        "currency": c["currency"]} for c in checks]}


def _ref(token: str) -> str:
    return "ref-" + hashlib.sha256(token.encode()).hexdigest()[:16]


def shares(owner: str) -> list[dict]:
    """The codes she made. A code made for a member went to that member's own phone: her group leader sees that it
    exists, for whom, and can stop it, but never the code itself."""
    rows = _q("""SELECT s.*, m.name AS member FROM passport_shares s LEFT JOIN group_members m ON m.id = s.member_id
                 WHERE s.owner = %s ORDER BY s.created_at DESC LIMIT 30""", (owner,)) or []
    return [{**share_out(r), "ref": _ref(r["token"]), **({"token": None, "member": r["member"]} if r["holder"] == "member" else {})}
            for r in rows]


def cancel(owner: str, token: str) -> bool:
    """By the code itself, or by its `ref` when the code is not hers to see."""
    if token.startswith("ref-"):
        rows = _q("SELECT token FROM passport_shares WHERE owner = %s", (owner,)) or []
        token = next((r["token"] for r in rows if _ref(r["token"]) == token), "")
    return bool(_q("UPDATE passport_shares SET revoked = true WHERE owner = %s AND token = %s RETURNING token",
                   (owner, token.upper()), one=True))


def dividends(owner: str) -> dict:
    """What lender checks on her (and her members') passports sent back to her groups."""
    r = _q("""SELECT coalesce(c.dividend_currency, c.currency) AS currency, sum(c.dividend) AS total, count(*) AS n
              FROM passport_checks c JOIN passport_shares s ON s.token = c.token WHERE s.owner = %s GROUP BY 1""", (owner,)) or []
    return {"by_currency": {x["currency"]: int(x["total"]) for x in r}, "checks": sum(x["n"] for x in r)}


# ------------------------------------------------------------------ the lender's check
def signed(p: dict, token: str, partner: dict) -> dict:
    claim = {"v": 1, "issuer": "HerEvo", "type": "credit_passport", "share": token, "holder": p["holder"],
             "score": p["score"], "band": p["band"], "thin_file": p["thin_file"],
             "factors": [{"k": x["k"], "points": x["points"], "max": x["max"]} for x in p["factors"]],
             "facts": p["facts"], "flags": p["flags"], "checked_by": partner["name"],
             "issued_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    sig = proofs.sign(claim)
    return {"passport": claim, "signature": sig, "public_key": proofs.public_key(), "explain": EXPLAIN,
            "offline": proofs.offline(claim, sig)}


def check(partner: dict, token: str) -> dict:
    """A lender looks up a passport with the code she gave. Metered; the dividend goes to her group."""
    token = token.strip().upper()
    s = _q("SELECT * FROM passport_shares WHERE token = %s", (token,), one=True)
    if not s:
        raise LookupError("no such code")
    so = share_out(s)
    if not so["active"]:
        raise PermissionError("this code was cancelled, has expired, or was used too many times")
    p = for_member(s["group_id"], s["member_id"]) if s["holder"] == "member" else for_self(s["owner"])
    out = signed(p, token, partner)
    if _q("""SELECT 1 FROM passport_checks WHERE token = %s AND partner_id = %s AND at > now() - interval '1 day' LIMIT 1""",
          (token, partner["id"]), one=True):
        # a page reloaded or a lost answer: the same lender opening the same code again the same day pays once
        cur = pricing.price(partner["country"])["currency"]
        return {**out, "billing": {"fee": 0, "currency": cur, "dividend_to_her_group": 0, "repeat": True}}
    fee, dividend, cur = pricing.check_fee(partner["country"], partner["plan"], partners.pilot_left(partner))
    g = s["dividend_gid"] and _q("SELECT country FROM groups WHERE id = %s", (s["dividend_gid"],), one=True)
    div_cur = cur
    if g and g["country"] != partner["country"]:  # a lender abroad: her group is paid its own country's share, in its own money
        dividend, div_cur = pricing.dividend_for(g["country"]), pricing.price(g["country"])["currency"]
    c = _q("""INSERT INTO passport_checks (token, partner_id, owner, fee, dividend, currency, dividend_currency, dividend_gid, score)
              VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
           (token, partner["id"], s["owner"], fee, dividend, cur, div_cur, s["dividend_gid"], p["score"]), one=True)
    if s["dividend_gid"] and dividend:
        groups.add_event(s["dividend_gid"], None, "dividend", None, dividend,
                         f"Proof dividend: a lender checked a passport (check {c['id']})", "hand")
    out["billing"] = {"fee": fee, "currency": cur, "dividend_to_her_group": dividend}
    if div_cur != cur:
        out["billing"]["dividend_currency"] = div_cur
    return out
