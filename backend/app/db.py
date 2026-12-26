"""Postgres access: a small connection pool and the queries HerEvo needs. Plain SQL, no ORM."""
from __future__ import annotations

import hashlib
import hmac
import re
import unicodedata
from pathlib import Path

from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import get_settings
from .text import canon

SCHEMA = Path(__file__).resolve().parent.parent / "db" / "schema.sql"
_pool: ConnectionPool | None = None


# Connections to a hosted database can be dropped silently while idle (by the pooler, a load balancer or
# the network). Without these settings a query on a dead connection waits for the operating system's TCP
# timeout, which is many minutes. With them a dead connection is noticed in seconds and replaced.
CONNECT_KWARGS = {
    "row_factory": dict_row,
    "connect_timeout": 10,
    "keepalives": 1, "keepalives_idle": 30, "keepalives_interval": 10, "keepalives_count": 3,
    "tcp_user_timeout": 20000,  # ms: give up on unacknowledged sends after 20 s
}


def _configure(conn):
    register_vector(conn)
    conn.execute("SET statement_timeout = '15s'")  # no single query may hold her up
    conn.commit()


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        s = get_settings()
        # The extension must exist before register_vector can find the type.
        import psycopg

        with psycopg.connect(s.database_url, autocommit=True, connect_timeout=10) as c:
            c.execute("CREATE EXTENSION IF NOT EXISTS vector")
        _pool = ConnectionPool(s.database_url, min_size=1, max_size=5, configure=_configure,
                               kwargs=CONNECT_KWARGS, open=True,
                               check=ConnectionPool.check_connection,  # test each connection before use
                               max_idle=120,  # close connections idle for 2 minutes instead of reusing stale ones
                               timeout=15)  # never wait more than 15 s for a free connection
    return _pool


def init_schema() -> None:
    with pool().connection() as conn:
        conn.execute(SCHEMA.read_text())


def close() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


# ---------- users ----------

def user_id_for(channel: str, channel_user_id: str) -> str:
    salt = get_settings().id_salt
    return hashlib.sha256(f"{salt}:{channel}:{channel_user_id}".encode()).hexdigest()[:32]


def upsert_user(uid: str, channel: str, country: str, language: str) -> dict:
    with pool().connection() as conn:
        conn.execute(
            """INSERT INTO users (id, channel, country, language) VALUES (%s, %s, %s, %s)
               ON CONFLICT (id) DO UPDATE SET language = EXCLUDED.language""",
            (uid, channel, country, language),
        )
        return conn.execute("SELECT * FROM users WHERE id = %s", (uid,)).fetchone()


def set_preferred_language(uid: str, channel: str, country: str, language: str) -> None:
    with pool().connection() as conn:
        conn.execute(
            """INSERT INTO users (id, channel, country, language, preferred_language) VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT (id) DO UPDATE SET preferred_language = EXCLUDED.preferred_language""",
            (uid, channel, country, language, language),
        )


def preferred_language(uid: str) -> str | None:
    with pool().connection() as conn:
        row = conn.execute("SELECT preferred_language FROM users WHERE id = %s", (uid,)).fetchone()
        return row["preferred_language"] if row else None


def set_address(uid: str, address: str) -> None:
    with pool().connection() as conn:
        conn.execute("UPDATE users SET address = %s WHERE id = %s", (address, uid))


def get_user(uid: str) -> dict | None:
    with pool().connection() as conn:
        return conn.execute("SELECT * FROM users WHERE id = %s", (uid,)).fetchone()


def set_consent(uid: str, consented: bool) -> None:
    with pool().connection() as conn:
        conn.execute("UPDATE users SET consented = %s WHERE id = %s", (consented, uid))


def delete_user(uid: str) -> None:
    """Right to be forgotten: removes the user, her sales, escalations and turns (cascade)."""
    with pool().connection() as conn:
        conn.execute("DELETE FROM users WHERE id = %s", (uid,))


# Tables whose rows belong to one web session or account session id (the `owner` column).
OWNER_TABLES = ("khata", "khata_consents", "reminders", "goals", "groups",
                "witness_requests", "proofs", "circle", "passport_shares", "case_files",  # files: items and codes cascade
                "khata_requests", "day_items", "health_checkins")


def erase_owner(sid: str) -> dict[str, int]:
    """Right to be forgotten for one web session or account session id ("app-..." or "acct-..."), in one transaction:
    her sealed khata, every proof code she gave a partner (so an old code stops working at once), her reminders and
    goals, the savings groups this phone or account ran (members, meetings, loans and cases go with them), and her web
    user row with its sales, escalations, message log and helper inbox (cascade). Anonymous counts (cases, radar,
    feedback, activity) hold no session id and stay. Returns how many rows were removed from each table."""
    out: dict[str, int] = {}
    with pool().connection() as conn:
        for table in OWNER_TABLES:  # fixed names from the tuple above, never from input
            out[table] = conn.execute(f"DELETE FROM {table} WHERE owner = %s", (sid,)).rowcount
        out["group_links"] = conn.execute("DELETE FROM group_links WHERE partner = %s", (sid,)).rowcount
        # a lender's bill keeps the check (and its fee) but no longer says whose passport it was
        out["passport_checks"] = conn.execute("UPDATE passport_checks SET owner = 'erased' WHERE owner = %s", (sid,)).rowcount
        out["users"] = conn.execute("DELETE FROM users WHERE id = %s", (user_id_for("web", sid),)).rowcount
    return out


# ---------- knowledge ----------

def upsert_chunk(row: dict) -> None:
    with pool().connection() as conn:
        conn.execute(
            """INSERT INTO pack_chunks (id, country, module, topic, title, context, body, keywords,
                                         source_name, source_url, review_status, pack_version, embedding)
               VALUES (%(id)s, %(country)s, %(module)s, %(topic)s, %(title)s, %(context)s, %(body)s, %(keywords)s,
                       %(source_name)s, %(source_url)s, %(review_status)s, %(pack_version)s, %(embedding)s)
               ON CONFLICT (id) DO UPDATE SET module = EXCLUDED.module, topic = EXCLUDED.topic,
                 title = EXCLUDED.title, context = EXCLUDED.context, body = EXCLUDED.body,
                 keywords = EXCLUDED.keywords, source_name = EXCLUDED.source_name,
                 source_url = EXCLUDED.source_url, review_status = EXCLUDED.review_status,
                 pack_version = EXCLUDED.pack_version, embedding = EXCLUDED.embedding""",
            row,
        )


def delete_stale_chunks(country: str, keep_ids: list[str]) -> int:
    with pool().connection() as conn:
        cur = conn.execute("DELETE FROM pack_chunks WHERE country = %s AND NOT (id = ANY(%s))", (country, keep_ids))
        return cur.rowcount


def upsert_contact(row: dict) -> None:
    with pool().connection() as conn:
        conn.execute(
            """INSERT INTO contacts (id, country, kind, name, phone, area, free, source)
               VALUES (%(id)s, %(country)s, %(kind)s, %(name)s, %(phone)s, %(area)s, %(free)s, %(source)s)
               ON CONFLICT (id) DO UPDATE SET kind = EXCLUDED.kind, name = EXCLUDED.name, phone = EXCLUDED.phone,
                 area = EXCLUDED.area, free = EXCLUDED.free, source = EXCLUDED.source""",
            row,
        )


def contacts(country: str, kinds: list[str] | None = None) -> list[dict]:
    with pool().connection() as conn:
        if kinds:
            return conn.execute("SELECT * FROM contacts WHERE country = %s AND kind = ANY(%s) ORDER BY id",
                                (country, kinds)).fetchall()
        return conn.execute("SELECT * FROM contacts WHERE country = %s ORDER BY id", (country,)).fetchall()


def vector_search(country: str, embedding, k: int) -> list[dict]:
    with pool().connection() as conn:
        return conn.execute(
            """SELECT id, module, topic, title, context, body, source_name, source_url, review_status,
                      1 - (embedding <=> %s) AS score
               FROM pack_chunks WHERE country = %s ORDER BY embedding <=> %s, id LIMIT %s""",
            (embedding, country, embedding, k),
        ).fetchall()


def keyword_search(country: str, terms: list[str], k: int) -> list[dict]:
    """terms: already tokenized and stemmed (see retrieval.query_terms). Prefix match on each term."""
    if not terms:
        return []
    tsq = " | ".join(f"{t}:*" for t in terms[:30])
    with pool().connection() as conn:
        return conn.execute(
            """SELECT id, module, topic, title, context, body, source_name, source_url, review_status,
                      ts_rank(tsv, to_tsquery('simple', %s)) AS score
               FROM pack_chunks WHERE country = %s AND tsv @@ to_tsquery('simple', %s)
               ORDER BY score DESC, id LIMIT %s""",
            (tsq, country, tsq, k),
        ).fetchall()


# ---------- records ----------

def add_sale(uid: str, sale: dict) -> None:
    with pool().connection() as conn:
        conn.execute(
            "INSERT INTO sales (user_id, product, quantity, unit, amount, currency) VALUES (%s, %s, %s, %s, %s, %s)",
            (uid, sale.get("product"), sale.get("quantity"), sale.get("unit"), sale["amount"], sale["currency"]),
        )


def ledger(uid: str) -> list[dict]:
    with pool().connection() as conn:
        return conn.execute(
            "SELECT product, quantity, unit, amount, currency, created_at FROM sales WHERE user_id = %s ORDER BY created_at",
            (uid,),
        ).fetchall()


def add_case(country: str, district: str | None, intent: str, gap: str | None) -> None:
    with pool().connection() as conn:
        conn.execute("INSERT INTO cases (country, district, intent, gap) VALUES (%s, %s, %s, %s)",
                     (country, district, intent, gap))


def evidence(min_count: int = 1) -> list[dict]:
    """Aggregated, anonymized counts for the evidence map. min_count hides small cells (k-anonymity)."""
    with pool().connection() as conn:
        return conn.execute(
            """SELECT country, gap, count(*)::int AS n FROM cases
               WHERE gap IS NOT NULL GROUP BY country, gap HAVING count(*) >= %s ORDER BY country, gap""",
            (min_count,),
        ).fetchall()


def add_escalation(uid: str, channel: str, reason: str, kind: str | None = None) -> int:
    with pool().connection() as conn:
        return conn.execute(
            "INSERT INTO escalations (user_id, channel, reason, kind) VALUES (%s, %s, %s, %s) RETURNING id",
            (uid, channel, reason, kind),
        ).fetchone()["id"]


def escalation(eid: int) -> dict | None:
    with pool().connection() as conn:
        return conn.execute("SELECT * FROM escalations WHERE id = %s", (eid,)).fetchone()


def active_case(uid: str, minutes: int = 60) -> dict | None:
    """Her open safety case, if it was opened or answered within the last hour."""
    with pool().connection() as conn:
        return conn.execute(
            """SELECT * FROM escalations WHERE user_id = %s AND status <> 'closed'
                 AND GREATEST(created_at, COALESCE(contacted_at, created_at)) > now() - make_interval(mins => %s)
               ORDER BY id DESC LIMIT 1""", (uid, minutes)).fetchone()


def close_case(eid: int) -> bool:
    with pool().connection() as conn:
        return conn.execute("UPDATE escalations SET status = 'closed' WHERE id = %s", (eid,)).rowcount > 0


def mark_contacted(eid: int) -> None:
    with pool().connection() as conn:
        conn.execute("UPDATE escalations SET status = 'contacted', contacted_at = now() WHERE id = %s", (eid,))


def log_turn(row: dict) -> None:
    from psycopg.types.json import Jsonb
    with pool().connection() as conn:
        conn.execute(
            """INSERT INTO turns (user_id, channel, language, intent, confidence, safety, cited_ids, answered_by,
                                  model, latency_ms, message, reply, steps, law_country)
               VALUES (%(user_id)s, %(channel)s, %(language)s, %(intent)s, %(confidence)s, %(safety)s, %(cited_ids)s,
                       %(answered_by)s, %(model)s, %(latency_ms)s, %(message)s, %(reply)s, %(steps)s, %(law_country)s)""",
            {"reply": None, "law_country": None, **row, "steps": Jsonb(row["steps"]) if row.get("steps") else None},
        )


def recent_turns(uid: str, limit: int = 6, hours: int = 12, law_country: str | None = None) -> list[dict]:
    """Her last few messages and HerEvo's answers (oldest first), so a follow-up makes sense."""
    with pool().connection() as conn:
        rows = conn.execute(
            """SELECT message, reply, intent, steps FROM turns
               WHERE user_id = %s AND message IS NOT NULL AND reply IS NOT NULL
                 AND created_at > now() - make_interval(hours => %s)
                 AND (%s::text IS NULL OR law_country = %s)
               ORDER BY id DESC LIMIT %s""", (uid, hours, law_country, law_country, limit)).fetchall()
    return list(reversed(rows))


def add_inbox(uid: str, escalation_id: int, text: str, quote: str | None = None, delivered: bool = False,
              tg_message_id: int | None = None) -> None:
    with pool().connection() as conn:
        conn.execute("INSERT INTO inbox (user_id, escalation_id, text, quote, delivered, tg_message_id) "
                     "VALUES (%s, %s, %s, %s, %s, %s)", (uid, escalation_id, text, quote, delivered, tg_message_id))
    if not delivered:  # her open page is waiting for it: wake it now
        from . import live
        live.notify(uid)


def inbox_item(uid: str, item_id: int) -> dict | None:
    """One helper message to her (only hers)."""
    with pool().connection() as conn:
        return conn.execute("SELECT * FROM inbox WHERE id = %s AND user_id = %s", (item_id, uid)).fetchone()


def inbox_item_by_text(uid: str, text: str) -> dict | None:
    with pool().connection() as conn:
        return conn.execute("SELECT * FROM inbox WHERE user_id = %s AND text = %s ORDER BY id DESC LIMIT 1",
                            (uid, text)).fetchone()


def last_helper_message(uid: str, minutes: int = 30) -> dict | None:
    """What her helper last said to her, if recent: so HerEvo can tell when she is answering the helper."""
    with pool().connection() as conn:
        return conn.execute(
            """SELECT text, created_at FROM inbox WHERE user_id = %s
                 AND created_at > now() - make_interval(mins => %s) ORDER BY id DESC LIMIT 1""",
            (uid, minutes)).fetchone()


def pending_inbox(uid: str) -> list[dict]:
    """Helper replies not yet confirmed as shown on her page (they stay until her page says it showed them)."""
    with pool().connection() as conn:
        return conn.execute("""SELECT id, escalation_id, text, quote, created_at FROM inbox
                               WHERE user_id = %s AND NOT delivered ORDER BY id""", (uid,)).fetchall()


def ack_inbox(uid: str, upto: int) -> list[dict]:
    """Her page showed every message up to `upto`: mark them delivered. Returns them, for the helper's receipt."""
    with pool().connection() as conn:
        return conn.execute("""UPDATE inbox SET delivered = TRUE WHERE user_id = %s AND id <= %s AND NOT delivered
                               RETURNING id, escalation_id, tg_message_id""", (uid, upto)).fetchall()


def take_inbox(uid: str) -> list[dict]:
    """Helper replies she has not seen yet; marked as delivered once handed to her page."""
    with pool().connection() as conn:
        return conn.execute(
            """UPDATE inbox SET delivered = TRUE WHERE id IN (
                   SELECT id FROM inbox WHERE user_id = %s AND NOT delivered ORDER BY id)
               RETURNING id, escalation_id, text, quote, created_at""", (uid,)).fetchall()  # id lets her reply to it


def purge_old_messages(days: int = 30) -> int:
    with pool().connection() as conn:
        cur = conn.execute("UPDATE turns SET message = NULL, reply = NULL WHERE (message IS NOT NULL OR reply IS NOT NULL) "
                           "AND created_at < now() - make_interval(days => %s)", (days,))
        conn.execute("DELETE FROM inbox WHERE created_at < now() - make_interval(days => %s)", (days,))
        conn.execute("DELETE FROM account_tokens WHERE created_at < now() - make_interval(days => %s)", (TOKEN_DAYS,))
        conn.execute("DELETE FROM sms_outbox WHERE created_at < now() - make_interval(days => %s)", (days,))
        conn.execute("DELETE FROM login_fails WHERE at < now() - interval '2 days'")
        conn.execute("DELETE FROM khata_requests WHERE created_at < now() - make_interval(days => %s)", (days,))
        return cur.rowcount


# --- Radar: anonymous warnings ------------------------------------------------------------------------------

def add_radar(country: str, area: str | None, place: str, kind: str) -> None:
    with pool().connection() as conn:
        conn.execute("INSERT INTO radar (country, area, place, kind) VALUES (%s, %s, %s, %s)",
                     (country, area, place, kind))


def radar_summary(country: str, days: int = 90, min_count: int = 3) -> dict:
    """Counts only. An area is named only once at least `min_count` warnings came from it (k-anonymity)."""
    with pool().connection() as conn:
        rows = conn.execute(
            "SELECT area, place, kind, count(*) AS n FROM radar WHERE country = %s "
            "AND created_at > now() - make_interval(days => %s) GROUP BY area, place, kind",
            (country, days)).fetchall()
    def val(r, k, i):
        return r[k] if isinstance(r, dict) else r[i]
    total, by_kind, by_place, areas = 0, {}, {}, {}
    for r in rows:
        area, place, kind, n = val(r, "area", 0), val(r, "place", 1), val(r, "kind", 2), int(val(r, "n", 3))
        total += n
        by_kind[kind] = by_kind.get(kind, 0) + n
        by_place[place] = by_place.get(place, 0) + n
        if area:
            key = (area, place)
            a = areas.setdefault(key, {"area": area, "place": place, "count": 0, "kinds": {}})
            a["count"] += n
            a["kinds"][kind] = a["kinds"].get(kind, 0) + n
    named = sorted((a for a in areas.values() if a["count"] >= min_count), key=lambda a: -a["count"])
    return {"total": total, "by_kind": by_kind, "by_place": by_place, "areas": named[:20], "days": days}


# --- Partner dashboard: counts only, never names, messages or numbers -----------------------------------------

def impact(days: int = 30) -> dict:
    with pool().connection() as conn:
        def one(sql, *args):
            r = conn.execute(sql, args).fetchone()
            return list(r.values())[0] if isinstance(r, dict) else r[0]
        out = {
            "women": int(one("SELECT count(*) FROM users WHERE created_at > now() - make_interval(days => %s)", days) or 0),
            "answers": int(one("SELECT count(*) FROM turns WHERE created_at > now() - make_interval(days => %s)", days) or 0),
            "helped_by_ai": int(one("SELECT count(*) FROM turns WHERE answered_by NOT IN ('fallback', 'safety_rule') AND created_at > now() - make_interval(days => %s)", days) or 0),
            "helpers": int(one("SELECT count(*) FROM escalations WHERE created_at > now() - make_interval(days => %s)", days) or 0),
            "median_ms": int(one("SELECT coalesce(percentile_cont(0.5) WITHIN GROUP (ORDER BY latency_ms), 0) FROM turns WHERE latency_ms IS NOT NULL AND created_at > now() - make_interval(days => %s)", days) or 0),
            "sales": int(one("SELECT count(*) FROM sales WHERE created_at > now() - make_interval(days => %s)", days) or 0),
            "radar": int(one("SELECT count(*) FROM radar WHERE created_at > now() - make_interval(days => %s)", days) or 0),
            "days": days,
        }
        rows = conn.execute("SELECT language, count(*) AS n FROM turns WHERE created_at > now() - make_interval(days => %s) GROUP BY language ORDER BY n DESC", (days,)).fetchall()
        out["languages"] = {(r["language"] if isinstance(r, dict) else r[0]): int(r["n"] if isinstance(r, dict) else r[1]) for r in rows}
        rows = conn.execute("SELECT intent, count(*) AS n FROM turns WHERE created_at > now() - make_interval(days => %s) GROUP BY intent ORDER BY n DESC LIMIT 8", (days,)).fetchall()
        out["topics"] = {(r["intent"] if isinstance(r, dict) else r[0]): int(r["n"] if isinstance(r, dict) else r[1]) for r in rows}
        rows = conn.execute("SELECT country, count(*) AS n FROM users WHERE created_at > now() - make_interval(days => %s) GROUP BY country", (days,)).fetchall()
        out["countries"] = {(r["country"] if isinstance(r, dict) else r[0]): int(r["n"] if isinstance(r, dict) else r[1]) for r in rows}
        # Outcome, not just activity: of the answers she rated, how many helped her.
        yes = int(one("SELECT count(*) FROM feedback WHERE helpful AND created_at > now() - make_interval(days => %s)", days) or 0)
        no = int(one("SELECT count(*) FROM feedback WHERE NOT helpful AND created_at > now() - make_interval(days => %s)", days) or 0)
        out["helped"] = {"yes": yes, "no": no, "rate": round(yes / (yes + no), 2) if yes + no else None}
    return out


def add_feedback(helpful: bool | None, intent: str | None, answered_by: str | None, country: str | None,
                 language: str | None, place: str | None = None, reason: str | None = None, note: str | None = None,
                 answer: str | None = None) -> None:
    with pool().connection() as conn:
        conn.execute("INSERT INTO feedback (helpful, intent, answered_by, country, language, place, reason, note, answer) "
                     "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                     (helpful, intent, answered_by, country, language, place, reason, note, answer))


def recent_feedback(limit: int = 10) -> list[dict]:
    """The newest ratings with a reason or a note, for the team (no session, no person)."""
    with pool().connection() as conn:
        rows = conn.execute("SELECT helpful, place, reason, note, answer, country, language, created_at FROM feedback "
                            "WHERE reason IS NOT NULL OR note IS NOT NULL OR NOT helpful ORDER BY id DESC LIMIT %s", (limit,)).fetchall()
        tot = conn.execute("SELECT count(*) FILTER (WHERE helpful) AS yes, count(*) FILTER (WHERE NOT helpful) AS no, "
                           "count(*) FILTER (WHERE helpful IS NULL) AS general FROM feedback "
                           "WHERE created_at > now() - interval '7 days'").fetchone()
    cols = ("helpful", "place", "reason", "note", "answer", "country", "language", "created_at")
    out = [r if isinstance(r, dict) else dict(zip(cols, r)) for r in rows]
    t = tot if isinstance(tot, dict) else {"yes": tot[0], "no": tot[1], "general": tot[2]}
    return [{"_week": {"yes": int(t["yes"] or 0), "no": int(t["no"] or 0), "general": int(t["general"] or 0)}}] + out


# --- Accounts and chat history ---------------------------------------------------------------------------------

def _pin_hash(pin: str, salt: bytes | None = None) -> str:
    import hashlib
    import os
    salt = salt or os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, 200_000)
    return salt.hex() + "$" + h.hex()


def _pin_ok(pin: str, stored: str) -> bool:
    import hmac
    salt, _ = stored.split("$", 1)
    return hmac.compare_digest(_pin_hash(pin, bytes.fromhex(salt)), stored)


def _token_hash(token: str) -> str:
    import hashlib
    return hashlib.sha256(("herevo-token:" + token).encode()).hexdigest()


def name_key(name: str) -> str:
    return " ".join(canon(name).split()).casefold()


def _name_keys(name: str) -> list[str]:
    """How this name may be stored: as we write it now, and as her keyboard sent it before names were normalised."""
    raw = " ".join(name.split()).casefold()
    one = name_key(name)
    for two, single in (("\u09a1\u09bc", "\u09dc"), ("\u09a2\u09bc", "\u09dd"), ("\u09af\u09bc", "\u09df")):
        one = one.replace(two, single)
    return list(dict.fromkeys((name_key(name), raw, one)))


def ascii_digits(text: str) -> str:
    """০১৭ and ٠١٧ are 017: the digits of any script, as the ones the server compares."""
    return "".join(str(unicodedata.digit(ch)) if ch.isdigit() and not ch.isascii() else ch for ch in text)


_CC = {"BD": "880", "KE": "254", "MX": "52"}


def is_contact(text: str) -> bool:
    """An email address or a phone number (7+ digits), rather than a name."""
    t = text.strip()
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", t)) or len(re.sub(r"\D", "", t)) >= 7 and not re.search(r"[^\d\s+()\-.]", t)


def normal_contact(text: str, country: str = "BD") -> str:
    """One spelling per email or number: 01712-345678, ০১৭১২৩৪৫৬৭৮, +880 1712 345678 and 008801712345678 are the same
    phone. A number written with + or 00 keeps its own country, whichever country the app is set to."""
    t = ascii_digits(canon(text).strip())
    if "@" in t:
        return t.casefold()
    d = re.sub(r"\D", "", t)
    abroad = t.startswith("+") or d.startswith("00")
    d = d.removeprefix("00")
    cc = next((c for c in _CC.values() if d.startswith(c) and len(d) > 10), None)
    if cc:
        d = cc + d[len(cc):].lstrip("0")                   # +880 (0)1712...
        if cc == "52" and len(d) == 13 and d[2] == "1":     # Mexico's old mobile prefix: +52 1 55... is +52 55...
            d = "52" + d[3:]
        return "+" + d
    if abroad or country not in _CC:
        return "+" + d
    return "+" + _CC[country] + d.lstrip("0")


def _old_normal_contact(text: str, country: str = "BD") -> str:
    """How numbers were spelled before 23 December 2026. Fingerprints made that way must keep working."""
    t = text.strip()
    if "@" in t:
        return t.casefold()
    d = re.sub(r"\D", "", t)
    d = d[2:] if d.startswith("00") else d
    cc = _CC.get(country, "")
    if any(d.startswith(c) and len(d) > 10 for c in _CC.values()):
        return "+" + d
    return "+" + cc + d.lstrip("0") if cc else "+" + d


def contact_hint(text: str) -> str:
    t = text.strip()
    if "@" in t:
        user, dom = t.split("@", 1)
        return user[:1] + "•••@" + dom
    return "•••• " + re.sub(r"\D", "", ascii_digits(t))[-4:]


def _secret(name: str) -> bytes:
    import secrets
    with pool().connection() as conn:
        conn.execute("INSERT INTO app_secrets (name, value) VALUES (%s, %s) ON CONFLICT (name) DO NOTHING", (name, secrets.token_hex(32)))
        r = conn.execute("SELECT value FROM app_secrets WHERE name = %s", (name,)).fetchone()
    return bytes.fromhex(r["value"] if isinstance(r, dict) else r[0])


def _stored_secret(name: str) -> bytes | None:
    """A secret already in app_secrets, without making one."""
    with pool().connection() as conn:
        r = conn.execute("SELECT value FROM app_secrets WHERE name = %s", (name,)).fetchone()
    return bytes.fromhex(r["value"] if isinstance(r, dict) else r[0]) if r else None


def _contact_secrets() -> tuple[bytes, bytes | None]:
    """(key for new fingerprints, older key still accepted). With CONTACT_KEY set as an environment secret, the key is
    no longer in the database, so a database dump alone cannot be used to recover phone numbers. Fingerprints made
    with the old in-database key keep working and are re-keyed when she next logs in with her phone or email (the
    number itself is never stored, so there is no other way to re-key them)."""
    from .config import get_settings
    env = get_settings().contact_key.strip()
    if env:
        return env.encode(), _stored_secret("contact")
    return _secret("contact"), None


def _fingerprint(key: bytes, number: str) -> str:
    return hmac.new(key, number.encode(), "sha256").hexdigest()


def contact_key(text: str, country: str = "BD") -> str:
    return _fingerprint(_contact_secrets()[0], normal_contact(text, country))


def contact_keys(text: str, country: str = "BD") -> list[str]:
    """Every fingerprint this phone or email may be stored under: the current key and spelling first, then older ones."""
    spelled = list(dict.fromkeys((normal_contact(text, country), _old_normal_contact(text, country),
                                  _old_normal_contact(ascii_digits(text), country))))
    if (n := spelled[0]).startswith("+52") and len(n) == 13:
        spelled.append("+521" + n[3:])  # a Mexican mobile stored with the old prefix
    return [_fingerprint(key, n) for key in _contact_secrets() if key for n in spelled]


def legacy_contact_keys() -> int:
    """Accounts whose phone or email fingerprint still uses the in-database key. At 0 (with CONTACT_KEY set), the
    app_secrets row named 'contact' can be deleted."""
    with pool().connection() as conn:
        r = conn.execute("SELECT count(*) AS n FROM accounts WHERE contact_key IS NOT NULL AND NOT contact_key_env").fetchone()
    return int(r["n"] if isinstance(r, dict) else r[0])


def create_account(name: str, pin: str, contact: str | None = None, country: str = "BD") -> dict | None | str:
    """None if the name is taken, "contact" if the phone or email already has an account."""
    import secrets

    from .config import get_settings
    acc_id = secrets.token_hex(12)
    cks = contact_keys(contact, country) if contact else []
    if cks:
        with pool().connection() as conn:
            if conn.execute("SELECT 1 FROM accounts WHERE contact_key = ANY(%s)", (cks,)).fetchone():
                return "contact"
    with pool().connection() as conn:
        if conn.execute("SELECT 1 FROM accounts WHERE name_key = ANY(%s)", (_name_keys(name),)).fetchone():
            return None
        r = conn.execute("INSERT INTO accounts (id, name_key, display_name, pin_hash, contact_key, contact_hint, contact_key_env) "
                         "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (name_key) DO NOTHING RETURNING id",
                         (acc_id, name_key(name), " ".join(name.split()), _pin_hash(pin), cks[0] if cks else None,
                          contact_hint(contact) if contact else None,
                          bool(cks) and bool(get_settings().contact_key.strip()))).fetchone()
    return {"id": acc_id, "name": " ".join(name.split())} if r else None


def account_hint(account_id: str) -> str | None:
    with pool().connection() as conn:
        r = conn.execute("SELECT contact_hint FROM accounts WHERE id = %s", (account_id,)).fetchone()
    return (r["contact_hint"] if isinstance(r, dict) else r[0]) if r else None


LOGIN_TRIES = ((8, 10), (40, 24 * 60))  # wrong PINs allowed, in how many minutes


def check_login(name: str, pin: str, country: str = "BD") -> dict | None | str:
    """She logs in with her name, or with her phone number or email, whichever country her phone is set to. None: wrong.
    "locked": too many wrong PINs. Wrong tries are counted in the database, so restarting the server does not give a
    guesser a fresh start, and per account, so trying the name and then the number is still the same account."""
    from .config import get_settings
    if is_contact(name):  # her country first; then the others, for a sister who logs in on a phone set to Kenya
        cks = list(dict.fromkeys(k for cc in (country, *_CC) for k in contact_keys(name, cc)))
        where, args = "contact_key = ANY(%s) ORDER BY array_position(%s, contact_key)", (cks, cks)
    else:
        cks, keys = [], _name_keys(name)
        where, args = "name_key = ANY(%s) ORDER BY array_position(%s, name_key)", (keys, keys)
    with pool().connection() as conn:
        row = conn.execute(f"SELECT id, display_name, pin_hash, contact_key FROM accounts WHERE {where} LIMIT 1", args).fetchone()
        who = row["id"] if row else _token_hash("try:" + name_key(name))  # never the name or number itself
        for limit, minutes in LOGIN_TRIES:
            n = conn.execute("SELECT count(*) AS n FROM login_fails WHERE who = %s AND at > now() - make_interval(mins => %s)",
                             (who, minutes)).fetchone()["n"]
            if n >= limit:
                return "locked"
        if not row or not _pin_ok(pin, row["pin_hash"]):
            conn.execute("INSERT INTO login_fails (who) VALUES (%s)", (who,))
            return None
        conn.execute("DELETE FROM login_fails WHERE who = %s", (who,))
        now = contact_key(name, country) if cks else None
        if now and row["contact_key"] in cks[1:] and row["contact_key"] in contact_keys(name, country):
            # she proved the number and the PIN: move her fingerprint to the current key and spelling
            conn.execute("""UPDATE accounts SET contact_key = %s, contact_key_env = %s WHERE id = %s
                            AND NOT EXISTS (SELECT 1 FROM accounts WHERE contact_key = %s)""",
                         (now, bool(get_settings().contact_key.strip()), row["id"], now))
    return {"id": row["id"], "name": row["display_name"]}


def new_token(account_id: str) -> str:
    import secrets
    token = secrets.token_urlsafe(32)
    with pool().connection() as conn:
        conn.execute("INSERT INTO account_tokens (token_hash, account_id) VALUES (%s, %s)", (_token_hash(token), account_id))
    return token


# A login lasts this many days on a phone. A shared phone should not stay logged in to her records for ever.
TOKEN_DAYS = 90


def account_for_token(token: str) -> dict | None:
    with pool().connection() as conn:
        r = conn.execute("SELECT a.id, a.display_name FROM account_tokens t JOIN accounts a ON a.id = t.account_id "
                         "WHERE t.token_hash = %s AND t.created_at > now() - make_interval(days => %s)",
                         (_token_hash(token), TOKEN_DAYS)).fetchone()
    if not r:
        return None
    return {"id": r["id"], "name": r["display_name"]} if isinstance(r, dict) else {"id": r[0], "name": r[1]}


def drop_token(token: str) -> None:
    with pool().connection() as conn:
        conn.execute("DELETE FROM account_tokens WHERE token_hash = %s", (_token_hash(token),))


def delete_account(account_id: str) -> None:
    with pool().connection() as conn:
        conn.execute("DELETE FROM accounts WHERE id = %s", (account_id,))


def list_chats(account_id: str) -> list[dict]:
    with pool().connection() as conn:
        rows = conn.execute("SELECT id, title, updated_at FROM chats WHERE account_id = %s ORDER BY updated_at DESC LIMIT 100",
                            (account_id,)).fetchall()
    out = []
    for r in rows:
        r = r if isinstance(r, dict) else {"id": r[0], "title": r[1], "updated_at": r[2]}
        out.append({"id": r["id"], "title": r["title"], "updated": r["updated_at"].isoformat()})
    return out


def get_chat(account_id: str, chat_id: str) -> dict | None:
    with pool().connection() as conn:
        c = conn.execute("SELECT id, title FROM chats WHERE id = %s AND account_id = %s", (chat_id, account_id)).fetchone()
        if not c:
            return None
        rows = conn.execute("SELECT role, text, extra, created_at FROM chat_messages WHERE chat_id = %s ORDER BY id",
                            (chat_id,)).fetchall()
    c = c if isinstance(c, dict) else {"id": c[0], "title": c[1]}
    msgs = []
    for r in rows:
        r = r if isinstance(r, dict) else {"role": r[0], "text": r[1], "extra": r[2], "created_at": r[3]}
        msgs.append({"role": r["role"], "text": r["text"], "extra": r["extra"], "at": r["created_at"].isoformat()})
    return {"id": c["id"], "title": c["title"], "messages": msgs}


def add_chat_messages(account_id: str, chat_id: str, title: str, messages: list[dict]) -> bool:
    """Creates the chat on its first messages. False if the chat belongs to someone else."""
    from psycopg.types.json import Jsonb
    with pool().connection() as conn:
        owner = conn.execute("SELECT account_id FROM chats WHERE id = %s", (chat_id,)).fetchone()
        if owner and (owner["account_id"] if isinstance(owner, dict) else owner[0]) != account_id:
            return False
        if not owner:
            conn.execute("INSERT INTO chats (id, account_id, title) VALUES (%s, %s, %s)", (chat_id, account_id, title))
        for m in messages:
            conn.execute("INSERT INTO chat_messages (chat_id, role, text, extra) VALUES (%s, %s, %s, %s)",
                         (chat_id, m["role"], m["text"], Jsonb(m.get("extra")) if m.get("extra") is not None else None))
        conn.execute("UPDATE chats SET updated_at = now() WHERE id = %s", (chat_id,))
    return True


def delete_chat(account_id: str, chat_id: str) -> None:
    with pool().connection() as conn:
        conn.execute("DELETE FROM chats WHERE id = %s AND account_id = %s", (chat_id, account_id))


# --- The console's activity log: tool, language, model and time only ------------------------------------------

def tts_get(key: str) -> bytes | None:
    with pool().connection() as conn:
        row = conn.execute("SELECT audio FROM tts_cache WHERE key = %s", (key,)).fetchone()
    return bytes(row["audio"]) if row else None


def tts_put(key: str, lang: str, audio: bytes, keep: int = 400) -> None:
    with pool().connection() as conn:
        conn.execute("INSERT INTO tts_cache (key, lang, audio) VALUES (%s,%s,%s) ON CONFLICT (key) DO NOTHING",
                     (key, lang, audio))
        conn.execute("DELETE FROM tts_cache WHERE key IN (SELECT key FROM tts_cache ORDER BY created_at DESC OFFSET %s)",
                     (keep,))


def add_activity(tool: str, lang: str | None, country: str | None, model: str | None, source: str | None,
                 ms: int, ok: bool) -> None:
    with pool().connection() as conn:
        conn.execute("INSERT INTO activity (tool, lang, country, model, source, ms, ok) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                     (tool, lang, country, model, source, ms, ok))


def recent_activity(limit: int = 12) -> dict:
    with pool().connection() as conn:
        rows = conn.execute("SELECT id, tool, lang, country, model, source, ms, ok, created_at FROM activity "
                            "ORDER BY id DESC LIMIT %s", (limit,)).fetchall()
        tools = conn.execute("SELECT tool, count(*) AS n, coalesce(percentile_cont(0.5) WITHIN GROUP (ORDER BY ms), 0) AS med "
                             "FROM activity WHERE created_at > now() - interval '30 days' GROUP BY tool").fetchall()
    return {"recent": [{"id": r["id"], "tool": r["tool"], "lang": r["lang"], "country": r["country"], "model": r["model"],
                        "source": r["source"], "ms": r["ms"], "ok": r["ok"], "at": r["created_at"].isoformat()} for r in rows],
            "tools": {r["tool"]: {"n": int(r["n"]), "median_ms": int(r["med"])} for r in tools}}
