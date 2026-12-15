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
    if p["plan"] != "pilot":
        return 0
    if p["created_at"] < dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=30 * pricing.PLANS["pilot"]["months"]):
        return 0
    used = _q("SELECT count(*) AS n FROM passport_checks WHERE partner_id = %s", (p["id"],), one=True)["n"]
    return max(0, pricing.PLANS["pilot"]["checks"] - used)


def usage(pid: str, month: str | None = None) -> dict:
    """This month's checks, fees and dividends: what the invoice will say."""
    month = month or dt.date.today().strftime("%Y-%m")
    p = _q("SELECT * FROM partners WHERE id = %s", (pid,), one=True)
    rows = _q("""SELECT at, fee, dividend, currency FROM passport_checks
                 WHERE partner_id = %s AND to_char(at, 'YYYY-MM') = %s ORDER BY at""", (pid, month)) or []
    cur = pricing.price(p["country"])["currency"]
    return {"partner": out(p), "month": month, "currency": cur, "checks": len(rows),
            "fees": sum(r["fee"] for r in rows), "dividends_to_groups": sum(r["dividend"] for r in rows),
            "pilot_checks_left": pilot_left(p),
            "lines": [{"at": r["at"].isoformat(timespec="seconds"), "fee": r["fee"], "dividend": r["dividend"]} for r in rows[-50:]]}
