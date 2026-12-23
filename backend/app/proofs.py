"""Witnessed proof: the engine under the credit passport, the evidence file, the claim file and the samity.

A woman without paper has people who saw: the women in her group, a neighbour, the shopkeeper. Until now a
"witness" in HerEvo was a name she typed herself, which proves nothing. Here a witness confirms from her own phone:
she gets a text ("Rina says she paid 100 taka into the group on 14 Dec. Is that true? Reply YES 4821 or NO 4821"),
and answers by text, by the *USSD menu on any basic phone, or by a one-time link. One phone is one witness.

Once people have confirmed, HerEvo issues a proof: a small JSON statement of what is proven (never her words, never
a witness's number), signed with HerEvo's Ed25519 key. Anyone can check it at /p/<id>, or offline with the public
key at /.well-known/herevo-proof-key. She can revoke it. A witness who confirms for many different women in a short
time is shown as such on the proof, so a lender or a court can weigh it.
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import re
import secrets

from psycopg.types.json import Jsonb

from . import db, sms
from .localtime import label
from .text import canon

ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ"  # no 0/O, 1/I/L, U
MAX_ASKS_PER_DAY = 20
MAX_LINES_PER_DAY = 200  # a meeting's own lines, one to each member's phone: counted apart, so a group of 25 all get theirs
BUSY_WITNESS = 8  # confirming for more different women than this in 30 days is shown on the proof
ASK = {
    "bn": "HerEvo: {who} বলছেন: \"{what}\"। এটা কি সত্যি? উত্তর দিন: YES {code} (হ্যাঁ) বা NO {code} (না)। অথবা {link}",
    "en": "HerEvo: {who} says: \"{what}\". Is this true? Reply YES {code} or NO {code}. Or open {link}",
    "sw": "HerEvo: {who} anasema: \"{what}\". Je, ni kweli? Jibu YES {code} (ndiyo) au NO {code} (hapana). Au fungua {link}",
    "es": "HerEvo: {who} dice: \"{what}\". ¿Es verdad? Responda YES {code} (sí) o NO {code}. O abra {link}",
}
ASK_RECORD = {  # a member checking her own line in the group's book
    "bn": "HerEvo · {who} সমিতির খাতা: \"{what}\"। ঠিক আছে? উত্তর দিন: YES {code} (ঠিক) বা NO {code} (ভুল)। অথবা {link}",
    "en": "HerEvo · {who} group book: \"{what}\". Is this right? Reply YES {code} or NO {code}. Or open {link}",
    "sw": "HerEvo · daftari la kikundi {who}: \"{what}\". Ni sahihi? Jibu YES {code} au NO {code}. Au fungua {link}",
    "es": "HerEvo · libreta del grupo {who}: \"{what}\". ¿Es correcto? Responda YES {code} o NO {code}. O abra {link}",
}
THANKS = {"bn": "HerEvo: ধন্যবাদ, আপনার উত্তর রাখা হলো।", "en": "HerEvo: Thank you, your answer is recorded.",
          "sw": "HerEvo: Asante, jibu lako limehifadhiwa.", "es": "HerEvo: Gracias, su respuesta quedó registrada."}
YES = {"YES", "Y", "HA", "HAN", "HYA", "হ্যাঁ", "হা", "NDIYO", "NDIO", "SI", "SÍ"}
NO = {"NO", "N", "NA", "না", "HAPANA", "LA"}
KIND_WORDS = {
    "saving": {"en": "saved", "bn": "সঞ্চয় করেছি", "sw": "niliweka akiba", "es": "ahorré"},
    "repayment": {"en": "repaid", "bn": "কিস্তি দিয়েছি", "sw": "nililipa deni", "es": "pagué"},
    "income": {"en": "earned", "bn": "আয় করেছি", "sw": "nilipata", "es": "gané"},
}


def _q(sql: str, args: tuple = (), one: bool = False):
    with db.pool().connection() as conn:
        cur = conn.execute(sql, args)
        if cur.description is None:
            return None
        return cur.fetchone() if one else cur.fetchall()


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


# ------------------------------------------------------------------ signing
def _key():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return Ed25519PrivateKey.from_private_bytes(db._secret("proof_ed25519")[:32])


def public_key() -> str:
    from cryptography.hazmat.primitives import serialization
    raw = _key().public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def canonical(claim: dict) -> bytes:
    return json.dumps(claim, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def sign(claim: dict) -> str:
    return base64.urlsafe_b64encode(_key().sign(canonical(claim))).decode().rstrip("=")


def offline(claim: dict, signature: str, base_url: str = "") -> str:
    """A link that carries the whole signed claim, so any phone can check it with no server: /v#<claim>.<signature>.
    The claim is deflated to keep the QR small; the verifier page checks the signature over the exact bytes."""
    import zlib
    z = zlib.compressobj(9, zlib.DEFLATED, -15)
    packed = z.compress(canonical(claim)) + z.flush()
    return f"{base_url}/v#{base64.urlsafe_b64encode(packed).decode().rstrip('=')}.{signature}"


def check(claim: dict, signature: str, key: str | None = None) -> bool:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    pad = lambda s: s + "=" * (-len(s) % 4)
    try:
        pub = Ed25519PublicKey.from_public_bytes(base64.urlsafe_b64decode(pad(key or public_key())))
        pub.verify(base64.urlsafe_b64decode(pad(signature)), canonical(claim))
        return True
    except (InvalidSignature, ValueError):
        return False


# ------------------------------------------------------------------ her circle: the people who can confirm
def add_person(owner: str, name: str, phone: str, relation: str | None, country: str = "BD") -> dict:
    name = " ".join(name.split())[:40]
    if not name or not db.is_contact(phone) or "@" in phone:
        raise ValueError("a name and a phone number are needed")
    number = db.normal_contact(phone, country)
    key = db.contact_key(number, country)
    keys = db.contact_keys(number, country)  # the current key, and the older one while phones are re-keyed
    from . import integrity
    if integrity.own_key(owner) in keys:
        raise ValueError("you cannot be your own witness: choose someone else who saw it")
    if _q("SELECT 1 FROM circle WHERE owner = %s AND phone_key = ANY(%s) AND active", (owner, keys), one=True):
        raise ValueError("this number is already in your circle")
    r = _q("""INSERT INTO circle (owner, name, relation, phone_enc, phone_key, phone_hint, country)
              VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id, name, relation, phone_hint, created_at""",
           (owner, name, (relation or "")[:40] or None, sms.seal_phone(number), key, db.contact_hint(number), country), one=True)
    return {**r, "created_at": r["created_at"].isoformat()}


def circle(owner: str) -> list[dict]:
    rows = _q("""SELECT c.id, c.name, c.relation, c.phone_hint,
                        (SELECT count(*) FROM witness_requests w WHERE w.circle_id = c.id AND w.status = 'yes') AS confirmed
                 FROM circle c WHERE c.owner = %s AND c.active ORDER BY c.id""", (owner,)) or []
    return [dict(r) for r in rows]


def remove_person(owner: str, cid: int) -> None:
    _q("UPDATE circle SET active = false WHERE owner = %s AND id = %s", (owner, cid))


# ------------------------------------------------------------------ what can be witnessed
def _khata_subject(owner: str, ref: str, lang: str) -> dict:
    e = _q("SELECT * FROM khata WHERE owner = %s AND seq = %s", (owner, int(ref)), one=True)
    if not e or e["kind"] == "void":
        raise ValueError("no such entry")
    amount = None if e["amount"] is None else float(e["amount"])
    money = f" {amount:,.0f} {e['currency']}" if amount is not None else ""
    what = f"{e['title']}{money}, {label(e['happened_on'], lang, True)}"
    return {"hash": e["hash"], "statement": what[:140],
            "claim": {"type": "record", "kind": e["kind"], "amount": amount, "currency": e["currency"],
                      "date": e["happened_on"].isoformat(), "country": e["country"]}}


SUBJECTS = {"khata": _khata_subject}  # the evidence file, claims and the samity add theirs


def subject(owner: str, kind: str, ref: str, lang: str = "bn") -> dict:
    if kind not in SUBJECTS:
        raise ValueError("unknown kind")
    return SUBJECTS[kind](owner, str(ref), lang)


# ------------------------------------------------------------------ asking and answering
def _code() -> str:
    return "".join(secrets.choice("23456789") for _ in range(4))


def ask(owner: str, kind: str, ref: str, person_ids: list[int], asker: str, lang: str = "bn", base_url: str = "") -> list[dict]:
    """Text each chosen person a question they can answer from any phone."""
    asker = " ".join((asker or "").split())[:30] or {"bn": "একজন সদস্য", "sw": "Mwanachama", "es": "Una socia"}.get(lang, "A member")
    sub = subject(owner, kind, ref, lang)
    lines = kind == "meeting"
    sent_today = _q("""SELECT count(*) AS n FROM witness_requests WHERE owner = %s AND created_at > now() - interval '1 day'
                       AND (subject_kind = 'meeting') = %s""", (owner, lines), one=True)["n"]
    if sent_today + len(person_ids) > (MAX_LINES_PER_DAY if lines else MAX_ASKS_PER_DAY):
        raise PermissionError("too many requests today")
    out = []
    for pid in person_ids[:3]:
        p = _q("SELECT * FROM circle WHERE owner = %s AND id = %s AND active", (owner, pid), one=True)
        if not p:
            continue
        if _q("""SELECT 1 FROM witness_requests WHERE owner = %s AND subject_kind = %s AND subject_ref = %s
                 AND circle_id = %s AND status IN ('sent', 'yes')""", (owner, kind, str(ref), pid), one=True):
            continue  # already asked
        code, token = _code(), secrets.token_urlsafe(12)
        tpl = ASK_RECORD if kind == "meeting" else ASK
        text = tpl.get(lang, tpl["en"]).format(who=asker, what=sub["statement"], code=code, link=f"{base_url}/w/{token}")
        r = _q("""INSERT INTO witness_requests (owner, circle_id, subject_kind, subject_ref, subject_hash, statement, asker,
                                                code, token, lang, expires_at)
                  VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, now() + interval '14 days') RETURNING id""",
               (owner, pid, kind, str(ref), sub["hash"], sub["statement"], asker, code, token, lang), one=True)
        sent = sms.send(sms.open_phone(p["phone_enc"]), text, p["country"])
        out.append({"id": r["id"], "person": p["name"], "status": "sent", "delivery": sent["status"]})
    return out


def requests_for(owner: str, kind: str, ref: str) -> list[dict]:
    rows = _q("""SELECT w.id, c.name AS person, c.relation, w.status, w.channel, w.answered_at, w.created_at
                 FROM witness_requests w JOIN circle c ON c.id = w.circle_id
                 WHERE w.owner = %s AND w.subject_kind = %s AND w.subject_ref = %s ORDER BY w.id""",
              (owner, kind, str(ref))) or []
    return [{**r, "answered_at": r["answered_at"] and r["answered_at"].isoformat(), "created_at": r["created_at"].isoformat()}
            for r in rows]


def _record(req: dict, yes: bool, channel: str) -> dict:
    status = "yes" if yes else "no"
    _q("UPDATE witness_requests SET status = %s, channel = %s, answered_at = now() WHERE id = %s", (status, channel, req["id"]))
    if yes and req["subject_kind"] == "khata":  # the khata shows phone-confirmed witnesses like any other
        from . import khata
        name = _q("SELECT name FROM circle WHERE id = %s", (req["circle_id"],), one=True)["name"]
        try:
            khata.witness(req["owner"], int(req["subject_ref"]), name, f"Confirmed from her own phone ({channel})")
        except ValueError:
            pass
    return {"ok": True, "status": status}


def answer_text(phone: str, text: str, country: str = "BD") -> dict | None:
    """An SMS reply such as "YES 4821". Matched by the sender's number and the code, nothing else."""
    words = re.findall(r"[^\s.,!?।]+", db.ascii_digits(canon(text)).strip().upper())
    code = next((w for w in words if re.fullmatch(r"\d{4}", w)), None)
    word = next((w for w in words if w in YES or w in NO), None)
    if not code or not word:
        return None
    keys = db.contact_keys(db.normal_contact(phone, country), country)
    req = _q("""SELECT w.* FROM witness_requests w JOIN circle c ON c.id = w.circle_id
                WHERE c.phone_key = ANY(%s) AND w.code = %s AND w.status = 'sent' AND w.expires_at > now()
                ORDER BY w.id DESC LIMIT 1""", (keys, code), one=True)
    if not req:
        return None
    res = _record(req, word in YES, "sms")
    sms.send(phone, THANKS.get(req["lang"], THANKS["en"]), country)
    return res


def answer_code(phone: str, code: str, yes: bool, country: str = "BD") -> dict | None:
    """The USSD menu: the caller's own number and the code from the text."""
    keys = db.contact_keys(db.normal_contact(phone, country), country)
    req = _q("""SELECT w.* FROM witness_requests w JOIN circle c ON c.id = w.circle_id
                WHERE c.phone_key = ANY(%s) AND w.code = %s AND w.status = 'sent' AND w.expires_at > now()
                ORDER BY w.id DESC LIMIT 1""", (keys, db.ascii_digits(code).strip()), one=True)
    return _record(req, yes, "ussd") if req else None


def pending_for_phone(phone: str, country: str = "BD") -> list[dict]:
    keys = db.contact_keys(db.normal_contact(phone, country), country)
    rows = _q("""SELECT w.code, w.statement, w.asker, w.lang FROM witness_requests w JOIN circle c ON c.id = w.circle_id
                 WHERE c.phone_key = ANY(%s) AND w.status = 'sent' AND w.expires_at > now() ORDER BY w.id DESC LIMIT 5""", (keys,)) or []
    return [dict(r) for r in rows]


def by_token(token: str) -> dict | None:
    return _q("SELECT * FROM witness_requests WHERE token = %s", (token,), one=True)


def answer_token(token: str, yes: bool) -> dict | None:
    req = _q("SELECT * FROM witness_requests WHERE token = %s AND status = 'sent' AND expires_at > now()", (token,), one=True)
    return _record(req, yes, "link") if req else None


# ------------------------------------------------------------------ the proof itself
def _proof_id() -> str:
    s = "".join(secrets.choice(ALPHABET) for _ in range(8))
    return f"HP-{s[:4]}-{s[4:]}"


def _independence(circle_id: int) -> int:
    """How many different women this witness's phone confirmed for in 30 days."""
    r = _q("""SELECT count(DISTINCT w.owner) AS n FROM witness_requests w JOIN circle c ON c.id = w.circle_id
              WHERE c.phone_key = (SELECT phone_key FROM circle WHERE id = %s) AND w.status = 'yes'
              AND w.answered_at > now() - interval '30 days'""", (circle_id,), one=True)
    return int(r["n"])


def issue(owner: str, kind: str, ref: str, holder: str | None = None, base_url: str = "") -> dict:
    sub = subject(owner, kind, ref)
    yes = _q("""SELECT w.*, c.relation FROM witness_requests w JOIN circle c ON c.id = w.circle_id
                WHERE w.owner = %s AND w.subject_kind = %s AND w.subject_ref = %s AND w.status = 'yes'
                AND w.subject_hash = %s ORDER BY w.answered_at""", (owner, kind, str(ref), sub["hash"])) or []
    if not yes:
        raise ValueError("no one has confirmed this yet")
    from . import integrity
    integrity.refresh()
    witnesses, miss = [], 1.0
    for i, w in enumerate(yes, 1):
        busy = _independence(w["circle_id"])
        weight, flags = integrity.weight(w["id"]) if kind != "meeting" else (1.0, [])
        if busy > BUSY_WITNESS and "busy" not in flags:
            flags, weight = flags + ["busy"], min(weight, integrity.WEIGHT["busy"])
        miss *= 1 - weight
        witnesses.append({"w": i, "relation": w["relation"], "via": w["channel"], "at": w["answered_at"].isoformat(timespec="seconds"),
                          "busy": "busy" in flags, "weight": weight, "flags": flags})
    claim = {"v": 1, "issuer": "HerEvo", "id": _proof_id(), "subject": kind, **sub["claim"],
             "record_hash": sub["hash"], "witnesses": witnesses, "independence": round(100 * (1 - miss)), "holder": (holder or "").strip()[:40] or None,
             "issued_at": _now().isoformat(timespec="seconds")}
    sig = sign(claim)
    _q("""INSERT INTO proofs (id, owner, subject_kind, subject_ref, claim, signature) VALUES (%s,%s,%s,%s,%s,%s)""",
       (claim["id"], owner, kind, str(ref), Jsonb(claim), sig))
    return {"id": claim["id"], "claim": claim, "signature": sig, "url": f"{base_url}/p/{claim['id']}",
            "offline": offline(claim, sig, base_url)}


def proofs_of(owner: str) -> list[dict]:
    rows = _q("SELECT id, subject_kind, subject_ref, claim, revoked, views, issued_at FROM proofs WHERE owner = %s ORDER BY issued_at DESC",
              (owner,)) or []
    return [{**r, "issued_at": r["issued_at"].isoformat()} for r in rows]


def revoke(owner: str, pid: str) -> bool:
    r = _q("UPDATE proofs SET revoked = true WHERE owner = %s AND id = %s RETURNING id", (owner, pid), one=True)
    return bool(r)


def public(pid: str, count_view: bool = True) -> dict | None:
    """What anyone may see about a proof: the claim, whether the signature holds, whether it was revoked."""
    r = _q("SELECT * FROM proofs WHERE id = %s", (pid.upper(),), one=True)
    if not r:
        return None
    if count_view:
        _q("UPDATE proofs SET views = views + 1 WHERE id = %s", (r["id"],))
    still = True
    if r["subject_kind"] in SUBJECTS:
        try:
            still = subject(r["owner"], r["subject_kind"], r["subject_ref"])["hash"] == r["claim"]["record_hash"]
        except ValueError:
            still = False
    return {"id": r["id"], "claim": r["claim"], "signature": r["signature"], "valid": check(r["claim"], r["signature"]),
            "revoked": r["revoked"], "record_unchanged": still, "public_key": public_key(),
            "offline": offline(r["claim"], r["signature"])}
