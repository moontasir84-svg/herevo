"""The evidence file and the claim file: what she can put in front of a lawyer, a court, a shalish or a land office.

Evidence apps exist (for photos with a time stamp, or a diary of abuse), but they are for smartphones, in English,
and what they hold is still only her word. HerEvo's file is different in three ways:

- Each item (a photo, a voice recording, a paper, a note, an entry from her khata) gets a receipt signed by HerEvo
  with the file's fingerprint (sha256) and the time HerEvo received it. Anyone can later check the file existed
  then and has not changed since.
- People she chooses confirm the file from their own phones (the proof engine), so it carries other voices.
- A claim file adds the arithmetic: under the law HerEvo knows (Muslim personal law as applied in Bangladesh),
  her exact share of an estate, computed, never guessed by the AI, and a claim letter she can sign.

She shares a file with legal aid by a code she can cancel. Legal aid sees the whole file, words and pictures
included (unlike a lender), because that is what a lawyer needs. Legal aid never pays. She can delete a file
completely at any time.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import secrets

from psycopg.types.json import Jsonb

from . import db, proofs
from .localtime import label, today

MAX_FILE = 2_500_000          # bytes, after the app shrinks photos
MAX_PER_OWNER = 30_000_000
MIMES = {"image/jpeg", "image/png", "image/webp", "audio/webm", "audio/ogg", "audio/mp4", "audio/mpeg", "audio/wav",
         "application/pdf"}
ABOUT = ("violence", "land", "inheritance", "dower", "wages", "bribe", "other")


def _q(sql: str, args: tuple = (), one: bool = False):
    with db.pool().connection() as conn:
        cur = conn.execute(sql, args)
        if cur.description is None:
            return None
        return cur.fetchone() if one else cur.fetchall()


def _id(prefix: str) -> str:
    s = "".join(secrets.choice(proofs.ALPHABET) for _ in range(8))
    return f"{prefix}-{s[:4]}-{s[4:]}"


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


# ------------------------------------------------------------------ the file
def create(owner: str, title: str, about: str = "other", kind: str = "evidence", country: str = "BD", lang: str = "bn") -> dict:
    title = " ".join(title.split())[:140]
    if len(title) < 2:
        raise ValueError("give the file a title")
    cid = _id("CF")
    _q("""INSERT INTO case_files (id, owner, kind, title, about, country, lang) VALUES (%s,%s,%s,%s,%s,%s,%s)""",
       (cid, owner, "claim" if kind == "claim" else "evidence", title, about if about in ABOUT else "other", country, lang))
    return get(owner, cid)


def _row(owner: str, cid: str) -> dict:
    r = _q("SELECT * FROM case_files WHERE owner = %s AND id = %s", (owner, cid.upper()), one=True)
    if not r:
        raise LookupError("no such file")
    return r


def _items(cid: str) -> list[dict]:
    return _q("""SELECT id, kind, mime, sha256, size, caption, text, khata_seq, happened_on, received_at, receipt
                 FROM case_items WHERE case_id = %s ORDER BY coalesce(happened_on, received_at::date), id""", (cid,)) or []


def item_out(i: dict) -> dict:
    return {"id": i["id"], "kind": i["kind"], "mime": i["mime"], "sha256": i["sha256"], "size": i["size"], "caption": i["caption"],
            "text": i["text"], "khata_seq": i["khata_seq"], "happened_on": i["happened_on"].isoformat() if i["happened_on"] else None,
            "received_at": i["received_at"].isoformat(timespec="seconds"), "receipt": i["receipt"],
            "offline": proofs.offline(i["receipt"]["claim"], i["receipt"]["signature"]) if i.get("receipt") else None}


def fingerprint(cid: str) -> str:
    """The whole file in one hash: every item's fingerprint in order. Witnesses confirm this; a proof carries it."""
    rows = _q("SELECT sha256 FROM case_items WHERE case_id = %s ORDER BY id", (cid,)) or []
    r = _q("SELECT title, claim FROM case_files WHERE id = %s", (cid,), one=True)
    h = hashlib.sha256((cid + "|" + r["title"] + "|" + json.dumps(r["claim"] or {}, sort_keys=True)).encode())
    for x in rows:
        h.update(x["sha256"].encode())
    return h.hexdigest()


def get(owner: str, cid: str) -> dict:
    r = _row(owner, cid)
    items = _items(r["id"])
    return {"id": r["id"], "kind": r["kind"], "title": r["title"], "about": r["about"], "country": r["country"],
            "lang": r["lang"], "claim": r["claim"], "created_at": r["created_at"].isoformat(),
            "items": [item_out(i) for i in items], "fingerprint": fingerprint(r["id"])[:16],
            "witnesses": proofs.requests_for(owner, "case", r["id"]),
            "shares": shares(owner, r["id"])}


def list_files(owner: str) -> list[dict]:
    rows = _q("""SELECT f.id, f.kind, f.title, f.about, f.created_at, count(i.id) AS items,
                        min(coalesce(i.happened_on, i.received_at::date)) AS first, max(coalesce(i.happened_on, i.received_at::date)) AS last
                 FROM case_files f LEFT JOIN case_items i ON i.case_id = f.id WHERE f.owner = %s
                 GROUP BY f.id ORDER BY f.created_at DESC""", (owner,)) or []
    return [{**r, "created_at": r["created_at"].isoformat(), "first": r["first"].isoformat() if r["first"] else None,
             "last": r["last"].isoformat() if r["last"] else None} for r in rows]


def delete(owner: str, cid: str) -> None:
    r = _row(owner, cid)
    _q("DELETE FROM case_files WHERE id = %s", (r["id"],))  # items and shares go with it
    _q("UPDATE witness_requests SET status = 'no' WHERE owner = %s AND subject_kind = 'case' AND subject_ref = %s AND status = 'sent'",
       (owner, r["id"]))


# ------------------------------------------------------------------ items, each with a signed receipt
def _receipt(cid: str, iid: int, sha: str, size: int, mime: str | None, at: dt.datetime) -> dict:
    claim = {"v": 1, "issuer": "HerEvo", "type": "receipt", "file": cid, "item": iid, "sha256": sha, "size": size,
             "mime": mime, "received_at": at.isoformat(timespec="seconds")}
    return {"claim": claim, "signature": proofs.sign(claim)}


def add_item(owner: str, cid: str, kind: str, text: str | None = None, data_b64: str | None = None, mime: str | None = None,
             caption: str | None = None, khata_seq: int | None = None, happened_on: str | None = None) -> dict:
    r = _row(owner, cid)
    blob = None
    if kind == "note":
        text = (text or "").strip()[:4000]
        if not text:
            raise ValueError("the note is empty")
        sha = hashlib.sha256(text.encode()).hexdigest()
        size = len(text.encode())
    elif kind == "khata":
        e = _q("SELECT * FROM khata WHERE owner = %s AND seq = %s", (owner, int(khata_seq or 0)), one=True)
        if not e or e["kind"] == "void":
            raise ValueError("no such khata entry")
        sha, size, text = e["hash"], 0, e["title"]
        happened_on = happened_on or e["happened_on"].isoformat()
    elif kind in ("photo", "audio", "document"):
        if mime not in MIMES:
            raise ValueError("this kind of file is not accepted")
        try:
            blob = base64.b64decode((data_b64 or "").split(",", 1)[-1], validate=True)
        except ValueError:
            raise ValueError("the file could not be read")
        if not blob or len(blob) > MAX_FILE:
            raise ValueError("the file is too big (2.5 MB at most)")
        used = _q("SELECT coalesce(sum(size), 0) AS n FROM case_items WHERE owner = %s", (owner,), one=True)["n"]
        if used + len(blob) > MAX_PER_OWNER:
            raise ValueError("your files are full: delete an old file first")
        sha, size = hashlib.sha256(blob).hexdigest(), len(blob)
    else:
        raise ValueError("unknown kind")
    day = None
    if happened_on:
        try:
            day = dt.date.fromisoformat(happened_on[:10])
        except ValueError:
            day = None
    at = _now()
    row = _q("""INSERT INTO case_items (case_id, owner, kind, mime, data, sha256, size, caption, text, khata_seq, happened_on, received_at)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
             (r["id"], owner, kind, mime, blob, sha, size, (caption or "").strip()[:200] or None, text, khata_seq, day, at), one=True)
    rec = _receipt(r["id"], row["id"], sha, size, mime, at)
    _q("UPDATE case_items SET receipt = %s WHERE id = %s", (Jsonb(rec), row["id"]))
    i = _q("""SELECT id, kind, mime, sha256, size, caption, text, khata_seq, happened_on, received_at, receipt
              FROM case_items WHERE id = %s""", (row["id"],), one=True)
    return item_out(i)


def file_bytes(cid: str, iid: int) -> tuple[bytes, str] | None:
    r = _q("SELECT data, mime FROM case_items WHERE case_id = %s AND id = %s AND data IS NOT NULL", (cid, iid), one=True)
    return (bytes(r["data"]), r["mime"]) if r else None


def check_item(cid: str, iid: int) -> dict:
    """Recompute the fingerprint of what is stored and check the receipt's signature."""
    r = _q("SELECT * FROM case_items WHERE case_id = %s AND id = %s", (cid, iid), one=True)
    if not r:
        raise LookupError("no such item")
    if r["data"] is not None:
        now = hashlib.sha256(bytes(r["data"])).hexdigest()
    elif r["kind"] == "note":
        now = hashlib.sha256((r["text"] or "").encode()).hexdigest()
    else:
        e = _q("SELECT hash FROM khata WHERE owner = %s AND seq = %s", (r["owner"], r["khata_seq"]), one=True)
        now = e["hash"] if e else ""
    rec = r["receipt"] or {}
    return {"unchanged": now == r["sha256"] == (rec.get("claim") or {}).get("sha256"),
            "signature_ok": bool(rec) and proofs.check(rec["claim"], rec["signature"])}


# ------------------------------------------------------------------ the claim: her exact share, and a letter
ROLE = {"wife": "wife", "daughter": "daughter"}
LETTER = {
    "en": """To: {to}

Subject: Claim to my lawful share of the estate of my late {rel}, {dname}

I, {her}, am the {role} of the late {dname}, who died on {died}. Under Muslim personal law as applied in Bangladesh, the heirs are: {heirs}.

My share is {frac} of the estate ({pct}%){land}.

I ask that my share be recorded in my name, and that no sale, transfer or mutation of this property be made without my written consent.

Attached: {n} documents and records. Each carries a HerEvo receipt showing when it was received and that it has not been changed since. File {cid}; verify at {url}.

{her}
Date: {today}""",
    "bn": """বরাবর: {to}

বিষয়: আমার মরহুম {rel} {dname}-এর সম্পত্তিতে আমার আইনসঙ্গত অংশের দাবি

আমি, {her}, মরহুম {dname}-এর {role}। তিনি {died} তারিখে মারা যান। বাংলাদেশে প্রযোজ্য মুসলিম পারিবারিক আইন অনুযায়ী তাঁর ওয়ারিশ: {heirs}।

সম্পত্তিতে আমার অংশ {frac} ({pct}%){land}।

আমার অংশ আমার নামে লিপিবদ্ধ করার এবং আমার লিখিত সম্মতি ছাড়া এই সম্পত্তির কোনো বিক্রি, হস্তান্তর বা নামজারি না করার আবেদন জানাচ্ছি।

সংযুক্ত: {n}টি কাগজ ও হিসাব। প্রতিটির সঙ্গে HerEvo-র রসিদ আছে, যা দেখায় কবে এটি পাওয়া গেছে এবং তারপর বদলানো হয়নি। ফাইল {cid}; যাচাই: {url}

{her}
তারিখ: {today}""",
}
REL = {"en": {"husband": "husband", "father": "father", "mother": "mother", "wife": "wife"},
       "bn": {"husband": "স্বামী", "father": "বাবা", "mother": "মা", "wife": "স্ত্রী"}}
ROLE_WORD = {"en": {"wife": "wife", "daughter": "daughter"}, "bn": {"wife": "স্ত্রী", "daughter": "মেয়ে"}}
HEIR_WORD = {"en": {"wife": ("wife", "wives"), "husband": ("husband",) * 2, "son": ("son", "sons"), "daughter": ("daughter", "daughters"),
                    "mother": ("mother",) * 2, "father": ("father",) * 2},
             "bn": {"wife": ("স্ত্রী", "স্ত্রী"), "husband": ("স্বামী",) * 2, "son": ("ছেলে", "ছেলে"), "daughter": ("মেয়ে", "মেয়ে"),
                    "mother": ("মা",) * 2, "father": ("বাবা",) * 2}}
BN = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def set_claim(owner: str, cid: str, facts: dict, base_url: str = "") -> dict:
    from .inheritance import DISCLAIMER, Family, compute
    r = _row(owner, cid)
    if r["country"] != "BD":
        raise ValueError("the share calculation is for Bangladesh only; keep your evidence here and ask legal aid")
    role = facts.get("role")
    if role not in ROLE:
        raise ValueError("say whether you are the wife or a daughter")
    f = Family(deceased=facts.get("deceased", "husband"), wives=int(facts.get("wives") or 0), husband=bool(facts.get("husband")),
               sons=int(facts.get("sons") or 0), daughters=int(facts.get("daughters") or 0), father=bool(facts.get("father")),
               mother=bool(facts.get("mother")), siblings=facts.get("siblings"), land=facts.get("land") or None)
    if role == "wife" and (f.deceased != "husband" or f.wives < 1):
        raise ValueError("as the wife, the one who died is your husband, and at least one wife survives")
    if role == "daughter" and (f.deceased not in ("father", "mother") or f.daughters < 1):
        raise ValueError("as a daughter, the one who died is your father or mother, and at least one daughter survives")
    result, reason = compute(f)
    if result is None:
        raise ValueError("this family needs a lawyer to work out: " + reason)
    mine = next(s for s in result.shares if s.heir == role)
    claim = {"facts": {k: facts.get(k) for k in ("deceased", "wives", "husband", "sons", "daughters", "father", "mother", "siblings",
                                                  "land", "unit", "role", "her_name", "deceased_name", "died_on", "to")},
             "shares": [{"heir": s.heir, "count": s.count, "num": s.each.numerator, "den": s.each.denominator,
                         "pct": round(float(s.each) * 100, 3), "land_each": s.land_each} for s in result.shares],
             "hers": {"num": mine.each.numerator, "den": mine.each.denominator, "pct": round(float(mine.each) * 100, 3),
                      "land": mine.land_each, "unit": facts.get("unit")},
             "law": "Muslim personal law (Hanafi) as applied in Bangladesh", "disclaimer": DISCLAIMER}
    _q("UPDATE case_files SET claim = %s WHERE id = %s", (Jsonb(claim), r["id"]))
    return {**claim, "letter": letter(owner, r["id"], base_url)}


def letter(owner: str, cid: str, base_url: str = "", lang: str | None = None) -> dict | None:
    r = _row(owner, cid)
    c = r["claim"]
    if not c:
        return None
    out = {}
    for lg in ("bn", "en"):
        fx, hers = c["facts"], c["hers"]
        names = HEIR_WORD[lg]
        heirs = ", ".join(f"{s['count']} {names[s['heir']][1]}" if s["count"] > 1 else names[s["heir"]][0] for s in c["shares"])
        land = ""
        if hers.get("land"):
            land = (f" = {hers['land']:g} {hers.get('unit') or ''}".rstrip() if lg == "en"
                    else f" = {hers['land']:g} {hers.get('unit') or ''}".rstrip())
        d = (lambda x: str(x).translate(BN)) if lg == "bn" else str
        land = d(land)
        text = LETTER[lg].format(
            to=fx.get("to") or ("the Assistant Commissioner (Land)" if lg == "en" else "সহকারী কমিশনার (ভূমি)"),
            rel=REL[lg].get(fx["deceased"], fx["deceased"]), dname=fx.get("deceased_name") or "…", her=fx.get("her_name") or "…",
            role=ROLE_WORD[lg][fx["role"]], died=d(fx.get("died_on") or "…"), heirs=d(heirs), frac=d(f"{hers['num']}/{hers['den']}"),
            pct=d(f"{hers['pct']:g}"), land=land, n=d(len(_items(r["id"]))), cid=r["id"], url=f"{base_url}/e/verify/{r['id']}",
            today=label(today("BD"), lg, True))
        out[lg] = text
    return out


# ------------------------------------------------------------------ the witness subject: the file as it stands
def _case_subject(owner: str, ref: str, lang: str) -> dict:
    r = _row(owner, ref)
    n = _q("SELECT count(*) AS n FROM case_items WHERE case_id = %s", (r["id"],), one=True)["n"]
    return {"hash": fingerprint(r["id"]), "statement": r["title"][:140],
            "claim": {"type": "file", "kind": r["about"], "items": n, "date": dt.date.today().isoformat(), "country": r["country"],
                      "file": r["id"]}}


proofs.SUBJECTS["case"] = _case_subject


# ------------------------------------------------------------------ sharing with legal aid
def share(owner: str, cid: str, partner: str | None = None, days: int = 30) -> dict:
    r = _row(owner, cid)
    token = _id("EV")
    _q("""INSERT INTO case_shares (token, owner, case_id, partner, expires_at) VALUES (%s,%s,%s,%s, now() + make_interval(days => %s))""",
       (token, owner, r["id"], (" ".join((partner or "").split())[:80]) or None, max(1, min(int(days), 180))))
    return next(s for s in shares(owner, r["id"]) if s["token"] == token)


def shares(owner: str, cid: str) -> list[dict]:
    rows = _q("SELECT * FROM case_shares WHERE owner = %s AND case_id = %s ORDER BY created_at DESC", (owner, cid)) or []
    now = _now()
    return [{"token": s["token"], "partner": s["partner"], "views": s["views"], "expires_at": s["expires_at"].isoformat(),
             "active": not s["revoked"] and s["expires_at"] > now} for s in rows]


def cancel_share(owner: str, token: str) -> bool:
    return bool(_q("UPDATE case_shares SET revoked = true WHERE owner = %s AND token = %s RETURNING token", (owner, token.upper()), one=True))


def by_share(token: str, count: bool = True, base_url: str = "") -> dict | None:
    s = _q("SELECT * FROM case_shares WHERE token = %s", (token.upper(),), one=True)
    if not s or s["revoked"] or s["expires_at"] <= _now():
        return None
    if count:
        _q("UPDATE case_shares SET views = views + 1 WHERE token = %s", (s["token"],))
    f = get(s["owner"], s["case_id"])
    f["proofs"] = [p for p in proofs.proofs_of(s["owner"]) if p["subject_kind"] == "case" and p["subject_ref"] == s["case_id"]]
    f["checks"] = {i["id"]: check_item(s["case_id"], i["id"]) for i in f["items"]}
    f["letter"] = letter(s["owner"], s["case_id"], base_url) if f["claim"] else None
    f["shared_with"] = s["partner"]
    return f
