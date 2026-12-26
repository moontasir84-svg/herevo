"""The khata (খাতা, "ledger"): the record of a life lived without paper.

The courts, the land office, lenders and aid programmes believe only paper. The women HerEvo serves live without
it: their savings, the bribe they were asked for, the denmohor promised aloud, the threat, the paper they were
told to sign. HerEvo turns what she says, shows or does into dated, structured entries that she owns:

- Capture: she says it (voice or text), or a tool records it (Paper Lens, Office Whisper, the diary, a meeting).
  HerEvo Sense, our own model, reads it first; the big AI only when Sense is unsure; plain rules when both are
  away. She always confirms before anything is written.
- Seal: each entry carries a fingerprint (sha256) of its content and of the entry before it. Change or remove one
  and every fingerprint after it stops matching, so `verify` shows it at once. Mistakes are voided by a new entry,
  never edited away. Witnesses (other women in her group) confirm by voice; their confirmations are sealed too.
- Act: a partner (lender, legal aid, programme) gets a proof only with a consent she gives and can take back; the
  proof shows counts, totals and whether the seal holds, never her words. Coming-up dates become reminders, and
  HerEvo calls her about them.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import re
import secrets

from psycopg.types.json import Jsonb

from . import db, localtime
from .llm import get_llm
from .money import CURRENCY, stated_money
from .text import canon

log = logging.getLogger("herevo.khata")

KINDS = ("saving", "repayment", "loan", "income", "expense", "office_fee", "bribe_ask", "promise", "threat", "paper",
         "health", "land", "event")
MONEY_IN = ("saving", "income")
MONEY_KINDS = (*MONEY_IN, "repayment", "loan", "expense", "office_fee", "bribe_ask")
PURPOSES = {
    "credit": ("saving", "repayment", "loan", "income", "expense"),
    "legal": ("promise", "threat", "paper", "land", "bribe_ask", "office_fee", "event"),
    "programme": KINDS,
}


def _q(sql: str, args: tuple = (), one: bool = False):
    with db.pool().connection() as conn:
        cur = conn.execute(sql, args)
        if cur.description is None:
            return None
        return cur.fetchone() if one else cur.fetchall()


# ---------------------------------------------------------------- the seal
def genesis(owner: str) -> str:
    return hashlib.sha256(f"herevo-khata:{owner}".encode()).hexdigest()


def fingerprint(e: dict, prev_hash: str) -> str:
    """The entry's content and the fingerprint before it, in one fixed order. Witnesses are sealed separately."""
    amount = e.get("amount")
    body = {"seq": e["seq"], "kind": e["kind"], "title": e["title"], "amount": None if amount is None else f"{float(amount):.2f}",
            "currency": e.get("currency"), "person": e.get("person"), "place": e.get("place"),
            "happened_on": str(e["happened_on"]), "said": e.get("said"), "source": e["source"], "voids": e.get("voids"),
            "prev": prev_hash}
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def witness_seal(entry_hash: str, w: dict) -> str:
    return hashlib.sha256(json.dumps({"entry": entry_hash, "name": w["name"], "said": w.get("said"), "at": w["at"]},
                                     ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _clean(entry: dict, country: str) -> dict:
    """What she confirmed, trimmed to what a khata row can hold. A date that is not a date raises before anything is
    sealed."""
    kind = entry.get("kind") if entry.get("kind") in KINDS + ("void",) else "event"
    title = " ".join(str(entry.get("title") or "").split())[:160] or kind
    amount = entry.get("amount")
    try:
        amount = None if amount in (None, "") else round(float(amount), 2)
    except (TypeError, ValueError):
        amount = None
    if amount is not None and not (0 <= amount <= 100_000_000):
        amount = None
    day = entry.get("happened_on") or localtime.today(country)
    if isinstance(day, str):
        day = dt.date.fromisoformat(day[:10])
    return {"kind": kind, "title": title, "amount": amount,
            "currency": (entry.get("currency") or CURRENCY.get(country)) if amount is not None else None,
            "person": (entry.get("person") or None) and str(entry["person"])[:60],
            "place": (entry.get("place") or None) and str(entry["place"])[:80],
            "happened_on": day, "said": (entry.get("said") or None) and str(entry["said"])[:600],
            "source": entry.get("source") or "text", "voids": entry.get("voids")}


def _lock(conn, owner: str) -> None:
    """One writer at a time per khata: two entries never take the same place."""
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (owner,))


def _seal(conn, owner: str, row: dict, lang: str, country: str, sample: bool = False) -> int:
    """Put one clean row at the end of her khata. The caller holds the lock."""
    last = conn.execute("SELECT seq, hash FROM khata WHERE owner = %s ORDER BY seq DESC LIMIT 1", (owner,)).fetchone()
    row = {**row, "seq": (last["seq"] + 1) if last else 1}
    prev = last["hash"] if last else genesis(owner)
    row["hash"] = fingerprint(row, prev)
    conn.execute(
        """INSERT INTO khata (owner, seq, kind, title, amount, currency, person, place, happened_on, said, source,
                              lang, country, voids, prev_hash, hash, sample)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (owner, row["seq"], row["kind"], row["title"], row["amount"], row["currency"], row["person"], row["place"],
         row["happened_on"], row["said"], row["source"], lang, country, row["voids"], prev, row["hash"], sample))
    return row["seq"]


def add(owner: str, entry: dict, lang: str = "bn", country: str = "BD", sample: bool = False) -> dict:
    """Seal one entry at the end of her khata."""
    row = _clean(entry, country)
    with db.pool().connection() as conn, conn.transaction():
        _lock(conn, owner)
        seq = _seal(conn, owner, row, lang, country, sample)
    return by_seqs(owner, [seq])[0]


def save(owner: str, entries: list[dict], coming: list[dict], lang: str = "bn", country: str = "BD",
         request_id: str | None = None) -> dict:
    """One confirmation, all of it or none of it: the entries are sealed, the reminders are set and the request is
    marked done in one transaction. If anything is wrong nothing is written, so she can simply tap again; and the
    same confirmation sent twice (a lost answer, a second tap) is never sealed twice."""
    rows = [_clean(e, country) for e in entries]
    seqs, set_ids, repeat = [], [], False
    with db.pool().connection() as conn, conn.transaction():
        _lock(conn, owner)
        if request_id:
            conn.execute("INSERT INTO khata_requests (owner, request_id) VALUES (%s, %s) ON CONFLICT DO NOTHING", (owner, request_id))
            done = conn.execute("SELECT seqs FROM khata_requests WHERE owner = %s AND request_id = %s", (owner, request_id)).fetchone()
            repeat = bool(done and done["seqs"] is not None)
            seqs = list(done["seqs"]) if repeat else []
        if not repeat:
            seqs = [_seal(conn, owner, row, lang, country) for row in rows]
            set_ids = [_remind(conn, owner, c["due_at"], c["what"], c.get("kind") or "other", None, lang, "her", False)["id"]
                       for c in coming]
            if request_id:
                conn.execute("UPDATE khata_requests SET seqs = %s WHERE owner = %s AND request_id = %s", (seqs, owner, request_id))
    later = _q("SELECT * FROM reminders WHERE owner = %s AND id = ANY(%s) ORDER BY id", (owner, set_ids)) if set_ids else []
    res = {"sealed": by_seqs(owner, seqs), "coming": [reminder_out(r) for r in later], "seal": verify(owner)}
    return {**res, "repeat": True} if repeat else res


def by_seqs(owner: str, seqs: list[int]) -> list[dict]:
    rows = _q("SELECT * FROM khata WHERE owner = %s AND seq = ANY(%s) ORDER BY seq", (owner, seqs)) or []
    return [out(r) for r in rows]


def void(owner: str, seq: int, why: str | None = None, lang: str = "bn", country: str = "BD") -> dict:
    """Cross an entry out, once. A second tap gives back the crossing-out that is already there."""
    with db.pool().connection() as conn, conn.transaction():
        _lock(conn, owner)
        target = conn.execute("SELECT kind, title FROM khata WHERE owner = %s AND seq = %s", (owner, seq)).fetchone()
        if not target or target["kind"] == "void":
            raise ValueError("no such entry")
        done = conn.execute("SELECT seq FROM khata WHERE owner = %s AND voids = %s", (owner, seq)).fetchone()
        at = done["seq"] if done else _seal(conn, owner, _clean(
            {"kind": "void", "title": f"Voids entry {seq}: {target['title']}"[:160], "voids": seq, "said": why, "source": "text"},
            country), lang, country)
    return by_seqs(owner, [at])[0]


def witness(owner: str, seq: int, name: str, said: str | None = None) -> dict:
    e = _q("SELECT * FROM khata WHERE owner = %s AND seq = %s", (owner, seq), one=True)
    if not e or e["kind"] == "void":
        raise ValueError("no such entry")
    name = " ".join(name.split())[:40]
    if not name or any(w["name"] == name for w in e["witnesses"]):
        raise ValueError("this witness has already confirmed")
    w = {"name": name, "said": (said or None) and said[:300], "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    w["seal"] = witness_seal(e["hash"], w)
    _q("UPDATE khata SET witnesses = witnesses || %s WHERE id = %s", (Jsonb([w]), e["id"]))
    return out(_q("SELECT * FROM khata WHERE id = %s", (e["id"],), one=True))


def verify(owner: str) -> dict:
    """Recompute every fingerprint from the first entry. The first one that does not match is reported."""
    prev = genesis(owner)
    rows = _q("SELECT * FROM khata WHERE owner = %s ORDER BY seq", (owner,)) or []
    for r in rows:
        if r["prev_hash"] != prev or fingerprint(r, prev) != r["hash"]:
            return {"ok": False, "entries": len(rows), "broken_at": r["seq"]}
        for w in r["witnesses"]:
            if witness_seal(r["hash"], w) != w.get("seal"):
                return {"ok": False, "entries": len(rows), "broken_at": r["seq"], "witness": w.get("name")}
        prev = r["hash"]
    return {"ok": True, "entries": len(rows), "last_seal": prev[:12] if rows else None}


def out(r: dict) -> dict:
    return {"seq": r["seq"], "kind": r["kind"], "title": r["title"],
            "amount": None if r["amount"] is None else float(r["amount"]), "currency": r["currency"], "person": r["person"],
            "place": r["place"], "happened_on": str(r["happened_on"]), "said": r["said"], "source": r["source"],
            "voids": r["voids"], "witnesses": [{"name": w["name"], "said": w.get("said"), "at": w["at"]} for w in r["witnesses"]],
            "seal": r["hash"][:12], "sample": r["sample"]}


def entries(owner: str, limit: int | None = 200) -> list[dict]:
    """Newest first. Her screen shows the last 200; a proof or a passport counts every one (limit=None)."""
    rows = _q("SELECT * FROM khata WHERE owner = %s ORDER BY seq DESC LIMIT %s", (owner, limit)) or []
    voided = {r["voids"] for r in rows if r["kind"] == "void"}
    res = []
    for r in rows:
        o = out(r)
        o["voided"] = r["seq"] in voided
        res.append(o)
    return res


def _currency_totals(rows: list[dict], amount_key: str) -> dict:
    by_kind = {}
    for row in rows:
        group = by_kind.setdefault(row["kind"], {"n": 0, "amounts": {}})
        group["n"] += row.get("n", 1)
        amount, currency = row[amount_key], row["currency"]
        if amount is not None and currency:
            amounts = group["amounts"]
            amounts[currency] = round(amounts.get(currency, 0) + float(amount), 2)
    for group in by_kind.values():
        amounts = group["amounts"]
        group["currency"] = next(iter(amounts)) if len(amounts) == 1 else None
        group["total"] = next(iter(amounts.values())) if len(amounts) == 1 else (None if amounts else 0.0)
    return by_kind


def totals(owner: str) -> dict:
    rows = _q("""SELECT kind, currency, sum(amount) AS total, count(*) AS n FROM khata
                 WHERE owner = %s AND kind <> 'void' AND seq NOT IN (SELECT voids FROM khata WHERE owner = %s AND voids IS NOT NULL)
                 GROUP BY kind, currency""", (owner, owner)) or []
    witnessed = _q("SELECT count(*) AS n FROM khata WHERE owner = %s AND jsonb_array_length(witnesses) > 0", (owner,), one=True)["n"]
    return {"by_kind": _currency_totals(rows, "total"), "witnessed": witnessed}


# ---------------------------------------------------------------- consent and proof
def give_consent(owner: str, partner: str, purpose: str, said: str | None = None, days: int = 30) -> dict:
    if purpose not in PURPOSES:
        raise ValueError("purpose must be credit, legal or programme")
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    token = "HE-" + "".join(secrets.choice(alphabet) for _ in range(4)) + "-" + "".join(secrets.choice(alphabet) for _ in range(4))
    _q("""INSERT INTO khata_consents (token, owner, partner, purpose, said, expires_at)
          VALUES (%s,%s,%s,%s,%s, now() + make_interval(days => %s))""",
       (token, owner, " ".join(partner.split())[:80], purpose, (said or None) and said[:300], max(1, min(days, 365))))
    return consent_out(_q("SELECT * FROM khata_consents WHERE token = %s", (token,), one=True))


def consent_out(c: dict) -> dict:
    return {"token": c["token"], "partner": c["partner"], "purpose": c["purpose"], "expires_at": c["expires_at"].isoformat(),
            "revoked": c["revoked"], "views": c["views"],
            "active": not c["revoked"] and c["expires_at"] > dt.datetime.now(dt.timezone.utc)}


def consents(owner: str) -> list[dict]:
    return [consent_out(c) for c in _q("SELECT * FROM khata_consents WHERE owner = %s ORDER BY created_at DESC", (owner,)) or []]


def revoke(owner: str, token: str) -> bool:
    r = _q("UPDATE khata_consents SET revoked = true WHERE owner = %s AND token = %s RETURNING token", (owner, token), one=True)
    return bool(r)


def proof(token: str) -> dict | None:
    """What a partner sees: no name, no words, no people; counts, totals, dates and whether the seal holds."""
    c = _q("SELECT * FROM khata_consents WHERE token = %s", (token.strip().upper(),), one=True)
    if not c:
        return None
    co = consent_out(c)
    if not co["active"]:
        return {"token": c["token"], "active": False, "partner": c["partner"], "purpose": c["purpose"]}
    claimed = _q("""UPDATE khata_consents SET views = views + 1
                   WHERE token = %s AND NOT revoked AND expires_at > now() RETURNING token""",
                 (c["token"],), one=True)
    if not claimed:
        return {"token": c["token"], "active": False, "partner": c["partner"], "purpose": c["purpose"]}
    owner, kinds = c["owner"], PURPOSES[c["purpose"]]
    rows = [e for e in entries(owner, None) if e["kind"] in kinds and not e["voided"] and e["kind"] != "void"]
    seal = verify(owner)
    first = min((e["happened_on"] for e in rows), default=None)
    last = max((e["happened_on"] for e in rows), default=None)
    res = {"token": c["token"], "active": True, "partner": c["partner"], "purpose": c["purpose"],
           "expires_at": co["expires_at"], "seal": seal, "period": [first, last], "entries": len(rows),
           "witnessed": sum(1 for e in rows if e["witnesses"]), "by_kind": _currency_totals(rows, "amount")}
    if c["purpose"] == "credit":
        months = sorted({e["happened_on"][:7] for e in rows if e["kind"] in ("saving", "repayment")})
        res["months_saving_or_repaying"] = len(months)
    if c["purpose"] != "credit":
        res["by_kind"] = {kind: {"n": group["n"]} for kind, group in res["by_kind"].items()}
    if c["purpose"] == "legal":  # even a title may contain the person's words or a name
        res["timeline"] = [{"date": e["happened_on"], "kind": e["kind"], "witnessed": len(e["witnesses"])}
                           for e in sorted(rows, key=lambda x: x["happened_on"])]
    return res


# ---------------------------------------------------------------- coming up, and the call
def _remind(conn, owner, due_at, what, kind, href, lang, source, sample) -> dict:
    return conn.execute("""INSERT INTO reminders (owner, due_at, what, kind, href, lang, source, sample)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
                        (owner, due_at, what[:200], kind, href, lang, source, sample)).fetchone()


def add_reminder(owner: str, due_at: dt.datetime, what: str, kind: str = "other", href: str | None = None,
                 lang: str = "bn", source: str = "her", sample: bool = False) -> dict:
    with db.pool().connection() as conn:
        return reminder_out(_remind(conn, owner, due_at, what, kind, href, lang, source, sample))


def reminder_out(r: dict) -> dict:
    return {"id": r["id"], "due_at": r["due_at"].isoformat(), "what": r["what"], "kind": r["kind"], "href": r["href"],
            "status": r["status"]}


def reminders(owner: str) -> list[dict]:
    rows = _q("""SELECT * FROM reminders WHERE owner = %s AND status <> 'done' AND due_at > now() - interval '1 day'
                 ORDER BY due_at LIMIT 20""", (owner,)) or []
    return [reminder_out(r) for r in rows]


CALL = {
    "bn": "আসসালামু আলাইকুম, আমি HerEvo। মনে করিয়ে দিচ্ছি: {what}, {when}। দরকার হলে HerEvo খুলে আমাকে জিজ্ঞাসা করুন। ভালো থাকবেন।",
    "en": "Hello, this is HerEvo. A reminder: {what}, {when}. If you need help, open HerEvo and ask me. Take care.",
    "sw": "Habari, mimi ni HerEvo. Ninakukumbusha: {what}, {when}. Ukihitaji msaada, fungua HerEvo uniulize. Kwaheri.",
    "es": "Hola, soy HerEvo. Le recuerdo: {what}, {when}. Si necesita ayuda, abra HerEvo y pregúnteme. Cuídese.",
}
DAYS = {"bn": ("আজ", "আগামীকাল", "{n} দিন পর"), "en": ("today", "tomorrow", "in {n} days"),
        "sw": ("leo", "kesho", "baada ya siku {n}"), "es": ("hoy", "mañana", "en {n} días")}


def call_script(owner: str, rid: int, lang: str, country: str = "BD") -> dict | None:
    """What HerEvo says when it calls her. Real calls go through a voice provider; until one is connected, the app
    plays the same call on her screen."""
    r = _q("SELECT * FROM reminders WHERE owner = %s AND id = %s", (owner, rid), one=True)
    if not r:
        return None
    lang = lang if lang in CALL else "en"
    n = (r["due_at"].astimezone(localtime.tz(country)).date() - localtime.today(country)).days
    d = DAYS[lang]
    when = d[0] if n <= 0 else d[1] if n == 1 else d[2].format(n=n)
    if lang == "bn":
        when = when.translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))
    _q("UPDATE reminders SET status = 'called' WHERE id = %s", (rid,))
    return {"id": rid, "script": CALL[lang].format(what=r["what"], when=when), "provider": None}


# ---------------------------------------------------------------- understanding what she said
UNDERSTAND_SCHEMA = {
    "type": "object",
    "properties": {
        "entries": {"type": "array", "items": {"type": "object", "properties": {
            "kind": {"type": "string", "enum": list(KINDS)},
            "title": {"type": "string", "description": "a short title in her language, e.g. 'Saved 50 taka in the group'"},
            "amount": {"type": "number", "description": "the amount of money, or 0 if none"},
            "person": {"type": "string", "description": "who else was involved, or empty"},
            "place": {"type": "string", "description": "where, or empty"},
            "days_ago": {"type": "integer", "description": "0 today, 1 yesterday; negative if it is in the future"},
        }, "required": ["kind", "title", "amount", "days_ago"]}},
        "coming": {"type": "array", "items": {"type": "object", "properties": {
            "what": {"type": "string", "description": "a future appointment or deadline, short, her language"},
            "days_ahead": {"type": "integer"},
            "kind": {"type": "string", "enum": ["office", "hearing", "loan", "health", "meeting", "other"]},
        }, "required": ["what", "days_ahead", "kind"]}},
    },
    "required": ["entries", "coming"],
}

UNDERSTAND_SYSTEM = """You turn what a woman in {country} said into entries for her khata (her record book). She may
not read; write titles in {lang}, short and plain. Only record what she actually said happened: never invent
amounts, people or dates. One entry per event. Kinds: saving (she saved), repayment (she paid back a loan or
instalment), loan (she took a loan), income (she sold or earned), expense (she bought or spent), office_fee (she paid
an office an official fee), bribe_ask (someone asked her for extra or unofficial money), promise (someone promised
her something, e.g. denmohor or a share of land), threat (someone threatened or hurt her), paper (a paper she was
shown or asked to sign), health (a check-up, birth, illness, treatment), land (land use, a boundary, a crop),
event (anything else worth keeping). Future appointments or deadlines go in `coming`, not in entries."""

_WORDS = {
    "bribe_ask": r"ঘুষ|বাড়তি টাকা|বেশি টাকা চা|উপরি|bribe|extra money|hongo|kitu kidogo|mordida|soborno",
    "threat": r"হুমকি|মারবে|মেরেছে|মারধর|threat|beat me|hit me|kunitisha|kunipiga|amenaz|me peg",
    "promise": r"দেনমোহর|কথা দিয়েছে|প্রতিশ্রুতি|promised|promise|ahadi|aliahidi|prometi",
    "repayment": r"কিস্তি|শোধ|ফেরত দিলাম|repaid|instalment|installment|paid back|rejesh|abon[éo]|pagu[ée] la cuota",
    "loan": r"ঋণ নিলাম|ধার নিলাম|লোন নিলাম|borrowed|took a loan|nilikopa|mkopo|pr[ée]stamo",
    "saving": r"জমা|সঞ্চয়|সঞ্চয়|saved|saving|akiba|nimeweka|ahorr",
    "office_fee": r"ফি দিলাম|অফিসে দিলাম|fee|ada ya|tarifa|pagu[ée] en la oficina",
    "income": r"বিক্রি করলাম|বিক্রি|আয় হলো|sold|earned|nimeuza|nilipata|vend[íi]|gan[ée]",
    "expense": r"কিনলাম|খরচ|bought|spent|nimenunua|gast[ée]|compr[ée]",
    "health": r"ডাক্তার|চেকআপ|হাসপাতাল|ক্লিনিক|doctor|clinic|check-?up|kliniki|daktari|m[ée]dic|consulta",
    "paper": r"কাগজ|দলিল|সই|paper|deed|sign|karatasi|hati|papel|escritura|firm",
    "land": r"জমি|খেত|land|field|shamba|ardhi|terreno|parcela",
}
_FUTURE = r"আগামী|কাল যাব|পরশু|তারিখে|next|tomorrow|on the \d|kesho|wiki ijayo|mañana|pr[óo]xim"
_YESTERDAY = r"গতকাল|yesterday|jana|ayer"
def rules_understand(text: str, lang: str, country: str) -> dict:
    """Without any AI: amounts by pattern, the kind by its words, yesterday or today. Good enough to be confirmed."""
    text = canon(text)
    money = stated_money(text, country)
    amount = money[0] if money else None
    kind = next((k for k, rx in _WORDS.items() if re.search(rx, text, re.IGNORECASE)), "event")
    if re.search(_FUTURE, text, re.IGNORECASE) and kind in ("office_fee", "health", "paper", "event", "land"):
        return {"entries": [], "coming": [{"what": text[:120], "days_ahead": localtime.days_ahead(text, country) or 1, "kind": "office" if kind in ("office_fee", "paper") else "health" if kind == "health" else "other"}], "source": "rules"}
    days_ago = 1 if re.search(_YESTERDAY, text, re.IGNORECASE) else 0
    return {"entries": [{"kind": kind, "title": text[:120], "amount": amount, "person": "", "place": "", "days_ago": days_ago}],
            "coming": [], "source": "rules"}


def understand(text: str, lang: str, country: str) -> dict:
    """One short thing she said: HerEvo Sense first (our own model, on this server, when it is sure). A longer story
    with several things in it: the AI first, since Sense writes one entry per message. Then plain rules."""
    text = canon(text)

    def by_sense():
        try:
            from . import sense
            s = sense.read(text)
            if s and s.get("sure"):
                return sense.to_khata(s, text, lang, country)
        except Exception as e:  # noqa: BLE001 - our model is an extra layer, never a single point of failure
            log.info("sense not used: %s", e)
        return None
    short = len(text) <= 140 and not re.search(r"[.।?!]\s+\S", text.strip())
    if short and (got := by_sense()) and (got["entries"] or got["coming"]):
        return got
    llm = get_llm()
    if llm is not None and hasattr(llm, "generate"):
        try:
            raw = llm.generate(UNDERSTAND_SYSTEM.format(country={"BD": "Bangladesh", "KE": "Kenya", "MX": "Mexico"}.get(country, country),
                                                        lang={"bn": "Bangla", "en": "English", "sw": "Kiswahili", "es": "Spanish"}.get(lang, "English")),
                               [{"text": text[:1500]}], "khata", UNDERSTAND_SCHEMA, seconds=20, temperature=0.1)
            ents = [e for e in raw.get("entries") or [] if e.get("kind") in KINDS and e.get("title")]
            for e in ents:
                e["amount"] = e.get("amount") or None
                e["days_ago"] = max(-60, min(int(e.get("days_ago") or 0), 3650))
            coming = [c for c in raw.get("coming") or [] if c.get("what")]
            if ents or coming:
                return {"entries": ents[:6], "coming": coming[:4], "source": "ai",
                        "model": getattr(llm, "last_model", llm.model)}
        except Exception as e:  # noqa: BLE001
            log.warning("khata AI failed: %s", e)
    if not short and (got := by_sense()) and (got["entries"] or got["coming"]):
        return got
    return rules_understand(text, lang, country)


# "I saved 100 taka today, Joba saw it": the person she names as having seen it, by plain patterns in her four
# languages. Used when the models found nobody, and to finish a name a model cut short ("Rin" for "Rina").
_NOT_A_NAME = {"i", "we", "he", "she", "they", "it", "my", "me", "you", "today", "yesterday", "tomorrow", "everyone",
               "nobody", "somebody", "someone", "the", "and", "but", "also", "who", "mother", "father", "husband",
               "আমি", "আমরা", "আপা", "ভাবি", "বোন", "খালা", "আমার", "তোমার", "তার", "তাঁর", "ওনার", "উনার", "ওর", "সবার", "সে", "তিনি", "ও", "উনি", "তারা", "সবাই", "কেউ", "আজ", "আজকে", "কাল", "গতকাল", "এটা", "সেটা", "তা",
               "yo", "ella", "él", "ellos", "nadie", "alguien", "todos", "hoy", "ayer", "mimi", "yeye", "wao", "leo", "jana", "kila", "mtu"}
_W = r"[A-Z][a-zà-ÿ']{1,20}"
_SAW = [
    rf"\b({_W}(?: {_W})?)\s+(?:saw|watched|witnessed|was there|was with me|counted it|has seen|can confirm)",
    rf"\b(?:in front of|witnessed by|seen by|watched by|with my friend|with my sister)\s+({_W})",
    rf"\b({_W})\s+(?:aliona|ameona|alishuhudia|anaweza kuthibitisha)",
    rf"\b(?:mbele ya)\s+({_W})",
    rf"\b({_W})\s+(?:lo vio|la vio|lo vi[óo]|vio|fue testigo|estaba ah[íi])",
    rf"\b(?:delante de|frente a|en presencia de)\s+({_W})",
    r"([\u0980-\u09FF]{2,20})(?:\s+আপা|\s+ভাবি|\s+বোন)?\s+(?:দেখেছে|দেখেছেন|দেখেছিল|দেখল|দেখলেন|সাক্ষী)",
    r"([\u0980-\u09FF]{2,20}?)(?:\s+আপা|\s+ভাবি|\s+বোন|\s+খালা)?(?:এর|র)?\s+সামনে",
    r"\b([a-z]{3,15})\s+(?:dekheche|dekhechen|dekhlo|dekhse|saksi|sakkhi)\b",
]


def witness_named(text: str) -> str:
    """The person she says saw it, or empty. Never a pronoun or a day word."""
    for rx in _SAW:
        for m in re.finditer(rx, text):
            who = m.group(1).strip()
            words = [w for w in who.split() if w.lower() not in _NOT_A_NAME and w + "র" not in _NOT_A_NAME]
            if words and len(" ".join(words)) >= 2 and not any(ch.isdigit() for ch in who):
                name = " ".join(words)
                return name[:1].upper() + name[1:] if name.isascii() else name
    return ""


def full_name(person: str, text: str) -> str:
    """A model's name, made whole when it cut a name in her words short ("Rin" in "Rina saw it")."""
    person = (person or "").strip()
    if not person:
        return ""
    m = re.search(r"(?<![\w\u0980-\u09FF])" + re.escape(person) + r"[\w\u0980-\u09FF]*", text, re.IGNORECASE)
    return m.group(0) if m else person


COMING_KINDS = {"event": "other", "health": "health", "paper": "office", "office_fee": "office", "land": "other"}


def proposal(text: str, lang: str, country: str) -> dict:
    """Turn what she said into entries she can check and confirm. Nothing is written until she says yes."""
    text = canon(text)
    u = understand(text, lang, country)
    today = localtime.today(country)
    money = stated_money(text, country)
    ahead = localtime.days_ahead(text, country)
    if ahead is not None and u["source"] != "ai" and len(u["entries"]) == 1 and u["entries"][0]["kind"] in COMING_KINDS:
        e = u["entries"][0]  # "Kesho kutwa nina mkutano": a day that has not come yet is a reminder, not a record
        u = {**u, "entries": [], "coming": [{"what": e["title"], "kind": COMING_KINDS[e["kind"]], "days_ahead": ahead}]}
    props = []
    for e in u["entries"]:
        ago = int(e.get("days_ago") or 0)
        amount, currency = money if money and len(u["entries"]) == 1 and e["kind"] in MONEY_KINDS else (None, CURRENCY.get(country))
        who = full_name(e.get("person") or "", text) or (witness_named(text) if len(u["entries"]) == 1 else "")
        props.append({"kind": e["kind"], "title": e["title"], "amount": amount, "person": who or None,
                      "place": e.get("place") or None, "happened_on": str(today - dt.timedelta(days=max(ago, 0))),
                      "currency": currency, "said": text[:600]})
    coming = []
    for c in u["coming"]:
        # her own words for the day win over a model's count; "today" stays today, at the next full hour
        n = ahead if ahead is not None and len(u["coming"]) == 1 else c.get("days_ahead")
        n = max(0, min(int(1 if n is None else n), 3650))
        hour = 9 if n else min(23, max(9, dt.datetime.now(localtime.tz(country)).hour + 1))
        coming.append({"what": c["what"], "kind": c.get("kind") or "other",
                       "due_at": localtime.at(today + dt.timedelta(days=n), hour, country).isoformat()})
    return {"entries": props, "coming": coming, "source": u["source"], "model": u.get("model")}


# ---------------------------------------------------------------- a sample khata, to see it working
SAMPLE = {  # (days from today, kind, amount, witness, titles by language)
    "items": [
        (-91, "saving", 50, "N", {"bn": "সমিতিতে ৫০ টাকা জমা", "en": "Saved 50 in the group", "sw": "Nimeweka akiba kwenye kikundi", "es": "Ahorré 50 en el grupo"}),
        (-84, "saving", 50, "N", {"bn": "সমিতিতে ৫০ টাকা জমা", "en": "Saved 50 in the group", "sw": "Nimeweka akiba kwenye kikundi", "es": "Ahorré 50 en el grupo"}),
        (-77, "saving", 50, None, {"bn": "সমিতিতে ৫০ টাকা জমা", "en": "Saved 50 in the group", "sw": "Nimeweka akiba kwenye kikundi", "es": "Ahorré 50 en el grupo"}),
        (-63, "promise", 50000, None, {"bn": "বিয়ের সময় দেনমোহর ৫০,০০০ টাকা ঠিক হয়েছিল, এখনো পাইনি", "en": "Denmohor of 50,000 agreed at the wedding, not yet paid", "sw": "Mahari iliahidiwa harusini, bado sijapewa", "es": "En la boda se acordaron 50,000 de dote, aún no los recibo"}),
        (-49, "paper", None, None, {"bn": "হেবা দলিলে সই করতে বলা হলো, সই করিনি", "en": "Asked to sign a gift deed for my land, did not sign", "sw": "Niliambiwa nitie sahihi hati ya kutoa ardhi, sikutia", "es": "Me pidieron firmar una donación de mi terreno, no firmé"}),
        (-42, "threat", None, "S", {"bn": "দেবর জমি ছেড়ে দিতে হুমকি দিল", "en": "Brother-in-law threatened me to give up the land", "sw": "Shemeji alinitishia niache ardhi", "es": "Mi cuñado me amenazó para que deje el terreno"}),
        (-35, "loan", 2000, "N", {"bn": "সমিতি থেকে ২,০০০ টাকা ঋণ, হাঁস কেনার জন্য", "en": "Loan of 2,000 from the group, to buy ducks", "sw": "Mkopo kutoka kikundi, kununua kuku", "es": "Préstamo de 2,000 del grupo, para comprar gallinas"}),
        (-28, "repayment", 220, "N", {"bn": "কিস্তি ২২০ টাকা দিলাম", "en": "Paid an instalment of 220", "sw": "Nimerejesha rejesho la mkopo", "es": "Pagué una cuota de 220"}),
        (-21, "income", 600, None, {"bn": "১২টা ডিম আর একটা হাঁস বিক্রি", "en": "Sold 12 eggs and a duck", "sw": "Nimeuza mayai 12 na kuku mmoja", "es": "Vendí 12 huevos y una gallina"}),
        (-21, "repayment", 220, "N", {"bn": "কিস্তি ২২০ টাকা দিলাম", "en": "Paid an instalment of 220", "sw": "Nimerejesha rejesho la mkopo", "es": "Pagué una cuota de 220"}),
        (-14, "bribe_ask", 5000, "S", {"bn": "ভূমি অফিসে নামজারির জন্য ৫,০০০ টাকা চাইল", "en": "Land office asked 5,000 for the mutation", "sw": "Ofisi ya ardhi iliomba pesa za ziada", "es": "En la oficina de tierras me pidieron 5,000 de más"}),
        (-12, "office_fee", 1170, None, {"bn": "নামজারির সরকারি ফি ১,১৭০ টাকা অনলাইনে দিলাম", "en": "Paid the official mutation fee of 1,170 online", "sw": "Nimelipa ada rasmi mtandaoni", "es": "Pagué la tarifa oficial en línea"}),
        (-14, "repayment", 220, "N", {"bn": "কিস্তি ২২০ টাকা দিলাম", "en": "Paid an instalment of 220", "sw": "Nimerejesha rejesho la mkopo", "es": "Pagué una cuota de 220"}),
        (-7, "repayment", 220, None, {"bn": "কিস্তি ২২০ টাকা দিলাম", "en": "Paid an instalment of 220", "sw": "Nimerejesha rejesho la mkopo", "es": "Pagué una cuota de 220"}),
        (-5, "health", None, None, {"bn": "গর্ভকালীন চেকআপ (৪ মাস), সব ঠিক আছে", "en": "Pregnancy check-up (4 months), all well", "sw": "Kliniki ya ujauzito (miezi 4), salama", "es": "Control prenatal (4 meses), todo bien"}),
    ],
    "coming": [
        (5, "loan", "#mybiz", {"bn": "কিস্তি ২২০ টাকা দেওয়ার দিন", "en": "Instalment of 220 due", "sw": "Siku ya kurejesha mkopo", "es": "Vence la cuota de 220"}),
        (12, "hearing", "#counter/land_office", {"bn": "ভূমি অফিসে নামজারির শুনানি, সকাল ১০:৩০", "en": "Mutation hearing at the land office, 10:30 am", "sw": "Kikao ofisi ya ardhi, saa 4:30 asubuhi", "es": "Audiencia en la oficina de tierras, 10:30"}),
        (20, "health", "#health/maternity", {"bn": "গর্ভকালীন চেকআপ (৫ম মাস)", "en": "Pregnancy check-up (5th month)", "sw": "Kliniki ya ujauzito (mwezi wa 5)", "es": "Control prenatal (5.º mes)"}),
    ],
    "witnesses": {"bn": {"N": ("নাসরিন", "আমি সভায় ছিলাম, ঠিক আছে।"), "S": ("শেফালী", "আমি সাক্ষী, আমি সেখানে ছিলাম।")},
                  "en": {"N": ("Nasrin", "I was at the meeting, it is right."), "S": ("Shefali", "I am a witness, I was there.")},
                  "sw": {"N": ("Atieno", "Nilikuwa mkutanoni, ni kweli."), "S": ("Wanjiru", "Mimi ni shahidi, nilikuwepo.")},
                  "es": {"N": ("Rosa", "Yo estuve en la reunión, es cierto."), "S": ("María", "Soy testigo, yo estaba ahí.")}},
    "partner": {"bn": "নমুনা ঋণদাতা (উদাহরণ)", "en": "Sample lender (example)", "sw": "Mkopeshaji wa mfano", "es": "Prestamista de ejemplo"},
}


def make_sample(owner: str, country: str = "BD", lang: str = "bn") -> dict:
    """A sample woman's khata (made up, marked as a sample): three months of entries, witnesses, coming-up dates and
    one consent. It is never put on the public warning map."""
    if _q("SELECT 1 FROM khata WHERE owner = %s LIMIT 1", (owner,), one=True):
        return {"made": False}
    lang = lang if lang in ("bn", "en", "sw", "es") else "en"
    today = localtime.today(country)
    scale = 5 if country == "KE" else 1
    for days, kind, amount, w, titles in sorted(SAMPLE["items"], key=lambda x: x[0]):
        e = add(owner, {"kind": kind, "title": titles[lang], "amount": None if amount is None else amount * scale,
                        "happened_on": today + dt.timedelta(days=days), "source": "sample"}, lang, country, sample=True)
        if w:
            name, said = SAMPLE["witnesses"][lang][w]
            witness(owner, e["seq"], name, said)
    for days, kind, href, titles in SAMPLE["coming"]:
        add_reminder(owner, localtime.at(today + dt.timedelta(days=days), 9, country),
                     titles[lang], kind, href, lang, "sample", sample=True)
    give_consent(owner, SAMPLE["partner"][lang], "credit", days=30)
    return {"made": True}
