"""Partners: lenders, NGOs and legal aid who sign up, get an API key, and are billed by use.

The key is shown once and stored only as a hash. Every passport check is metered here, with the fee and the
proof dividend it sends back to the woman's group (see pricing.py).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import secrets

from . import db, pricing


def _q(sql: str, args: tuple = (), one: bool = False):
    with db.pool().connection() as conn:
        cur = conn.execute(sql, args)
        if cur.description is None:
            return None
        return cur.fetchone() if one else cur.fetchall()


def _hash(key: str) -> str:
    return hashlib.sha256(key.strip().encode()).hexdigest()


def sign_up(name: str, kind: str, country: str = "BD", email: str | None = None, plan: str | None = None) -> dict:
    name = " ".join(name.split())[:80]
    if len(name) < 2:
        raise ValueError("name is too short")
    if kind not in pricing.KINDS:
        raise ValueError("kind must be lender, ngo or legal")
    country = country if country in pricing.PRICES else "BD"
    plan = plan if plan in pricing.PLANS else "pilot"
    pid = "pt_" + secrets.token_hex(5)
    key = "hk_" + secrets.token_urlsafe(24)
    _q("""INSERT INTO partners (id, name, kind, country, email, plan, key_hash, key_hint)
          VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
       (pid, name, kind, country, (email or "").strip()[:120] or None, plan, _hash(key), key[:7] + "…" + key[-4:]))
    return {**get(pid), "api_key": key}


def get(pid: str) -> dict | None:
    r = _q("SELECT * FROM partners WHERE id = %s", (pid,), one=True)
    return out(r) if r else None


def out(r: dict) -> dict:
    return {"id": r["id"], "name": r["name"], "kind": r["kind"], "country": r["country"], "plan": r["plan"],
            "key_hint": r["key_hint"], "active": r["active"], "created_at": r["created_at"].isoformat()}


def by_key(key: str | None) -> dict | None:
    if not key:
        return None
    key = key.strip()
    if key.lower().startswith("bearer "):
        key = key[7:].strip()
    if not key.startswith("hk_"):
        return None
    r = _q("SELECT * FROM partners WHERE key_hash = %s AND active", (_hash(key),), one=True)
    return r


def rotate_key(pid: str) -> str:
    key = "hk_" + secrets.token_urlsafe(24)
    _q("UPDATE partners SET key_hash = %s, key_hint = %s WHERE id = %s", (_hash(key), key[:7] + "…" + key[-4:], pid))
    return key


def pilot_left(p: dict) -> int:
    if not _in_pilot(p):
        return 0
    used = _q("SELECT count(*) AS n FROM passport_checks WHERE partner_id = %s", (p["id"],), one=True)["n"]
    return max(0, pricing.PLANS["pilot"]["checks"] - used)


def _in_pilot(p: dict) -> bool:
    return p["plan"] == "pilot" and p["created_at"] >= dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=30 * pricing.PLANS["pilot"]["months"])


def programme(p: dict, month: str) -> dict:
    """An NGO's groups (those that joined with its code) this month: active women, savings, confirmations. No names."""
    gs = _q("SELECT id, name, country FROM groups WHERE partner_id = %s", (p["id"],)) or []
    ids = [g["id"] for g in gs]
    if not ids:
        return {"groups": 0, "members": 0, "active_women": 0, "saved": 0, "confirmed_pct": None, "dividends": 0}
    members = _q("SELECT count(*) AS n FROM group_members WHERE group_id = ANY(%s) AND active", (ids,), one=True)["n"]
    active = _q("""SELECT count(DISTINCT member_id) AS n FROM group_events WHERE group_id = ANY(%s) AND member_id IS NOT NULL
                   AND NOT undone AND kind IN ('saving', 'repayment') AND to_char(created_at, 'YYYY-MM') = %s""", (ids, month), one=True)["n"]
    saved = _q("""SELECT coalesce(sum(amount), 0) AS n FROM group_events WHERE group_id = ANY(%s) AND kind = 'saving' AND NOT undone
                  AND to_char(created_at, 'YYYY-MM') = %s""", (ids, month), one=True)["n"]
    conf = _q("""SELECT count(*) FILTER (WHERE status = 'yes') AS yes, count(*) FILTER (WHERE status IN ('yes', 'no')) AS answered
                 FROM witness_requests WHERE subject_kind = 'meeting' AND split_part(subject_ref, ':', 1) = ANY(%s)""", (ids,), one=True)
    div = _q("""SELECT coalesce(sum(amount), 0) AS n FROM group_events WHERE group_id = ANY(%s) AND kind = 'dividend' AND NOT undone""",
             (ids,), one=True)["n"]
    return {"groups": len(ids), "members": members, "active_women": active, "saved": int(saved),
            "confirmed_pct": round(100 * conf["yes"] / conf["answered"]) if conf["answered"] else None, "dividends": int(div)}


def join(gid: str, owner: str, code: str | None) -> dict:
    """A group leader joins her group to an NGO's programme with the NGO's code, or leaves it (code None)."""
    if code is None:
        _q("UPDATE groups SET partner_id = NULL WHERE id = %s AND owner = %s", (gid, owner))
        return {"partner": None}
    p = _q("SELECT * FROM partners WHERE id = %s AND kind = 'ngo' AND active", (code.strip().lower(),), one=True)
    if not p:
        raise ValueError("no programme has this code")
    _q("UPDATE groups SET partner_id = %s WHERE id = %s AND owner = %s", (p["id"], gid, owner))
    return {"partner": p["name"]}


def invoice(pid: str, month: str | None = None) -> dict:
    """The month's invoice: lender checks, or active women for an NGO, at the country's price; pilot months free."""
    u = usage(pid, month)
    p = _q("SELECT * FROM partners WHERE id = %s", (pid,), one=True)
    pr = pricing.price(p["country"])
    lines = []
    if p["kind"] == "lender":
        lines.append({"what": "Passport checks", "qty": u["checks"], "unit": pr["check"], "amount": u["fees"],
                      "note": f"{u['checks'] - sum(1 for x in u['lines'] if x['fee'])} free in the pilot" if p["plan"] == "pilot" else None})
    elif p["kind"] == "ngo":
        w = u["programme"]["active_women"]
        free = _in_pilot(p) and w <= pricing.PLANS["pilot"]["women"]
        lines.append({"what": "Active women (saved or repaid this month)", "qty": w, "unit": pr["woman_month"],
                      "amount": 0 if free else w * pr["woman_month"], "note": "free in the pilot" if free else None})
    total = sum(x["amount"] for x in lines)
    return {"partner": u["partner"], "month": u["month"], "currency": u["currency"], "lines": lines, "total": total,
            "dividends_to_groups": u["dividends_to_groups"], "women_pay": 0,
            "number": f"HE-{u['month'].replace('-', '')}-{pid[3:9].upper()}"}


def usage(pid: str, month: str | None = None) -> dict:
    """This month's checks, fees and dividends: what the invoice will say."""
    month = month or dt.date.today().strftime("%Y-%m")
    p = _q("SELECT * FROM partners WHERE id = %s", (pid,), one=True)
    rows = _q("""SELECT at, fee, dividend, currency FROM passport_checks
                 WHERE partner_id = %s AND to_char(at, 'YYYY-MM') = %s ORDER BY at""", (pid, month)) or []
    cur = pricing.price(p["country"])["currency"]
    return {"partner": out(p), "month": month, "currency": cur, "checks": len(rows),
            "fees": sum(r["fee"] for r in rows), "dividends_to_groups": sum(r["dividend"] for r in rows),
            "pilot_checks_left": pilot_left(p), "in_pilot": _in_pilot(p),
            "programme": programme(p, month) if p["kind"] == "ngo" else None,
            "lines": [{"at": r["at"].isoformat(timespec="seconds"), "fee": r["fee"], "dividend": r["dividend"]} for r in rows[-50:]]}
