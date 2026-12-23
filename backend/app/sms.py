"""Text messages to and from basic phones.

Sending goes through Africa's Talking when AT_USERNAME and AT_API_KEY are set (it reaches Kenya, and through its
partners other countries; "sandbox" as the username uses its free simulator). Otherwise every message is kept in the
outbox, so the basic-phone simulator in the app can show it: that is how a test run or a demo works with no phone
bill. Numbers are never stored in the clear: a keyed fingerprint finds them, and the number itself is encrypted.
"""
from __future__ import annotations

import base64
import hashlib
import logging
import os

import httpx

from . import db
from .config import get_settings

log = logging.getLogger("herevo.sms")


def _fernet():
    """The key for the numbers of the people she adds. With CONTACT_KEY set it comes from that environment secret, so a
    copy of the database cannot open them. Numbers sealed with the older in-database key still open."""
    from cryptography.fernet import Fernet, MultiFernet

    def key(secret: bytes) -> Fernet:
        return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret).digest()))
    env, old = get_settings().contact_key.strip(), db._stored_secret("phone")
    if env:
        return MultiFernet([key(b"herevo-phone:" + env.encode()), *([key(old)] if old else [])])
    return key(old or db._secret("phone"))


def seal_phone(phone: str) -> str:
    return _fernet().encrypt(phone.encode()).decode()


def open_phone(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()


def provider() -> str:
    return "africastalking" if os.environ.get("AT_USERNAME") and os.environ.get("AT_API_KEY") else "outbox"


def send(phone: str, body: str, country: str = "BD") -> dict:
    """Send one text. Always written to the outbox (fingerprint, not the number); sent for real when a provider is set."""
    number = db.normal_contact(phone, country)
    key = db.contact_key(number, country)
    status, how = "kept", provider()
    if how == "africastalking":
        try:
            user = os.environ["AT_USERNAME"]
            host = "api.sandbox.africastalking.com" if user == "sandbox" else "api.africastalking.com"
            data = {"username": user, "to": number, "message": body}
            if os.environ.get("AT_SENDER"):
                data["from"] = os.environ["AT_SENDER"]
            r = httpx.post(f"https://{host}/version1/messaging", data=data, timeout=20,
                           headers={"apiKey": os.environ["AT_API_KEY"], "Accept": "application/json"})
            status = "sent" if r.status_code < 300 else f"failed {r.status_code}"
        except Exception as exc:  # noqa: BLE001 - the request stays answerable by USSD or link
            status = f"failed {type(exc).__name__}"
            log.warning("sms send failed: %s", type(exc).__name__)
    with db.pool().connection() as conn:
        conn.execute("INSERT INTO sms_outbox (to_key, body, provider, status) VALUES (%s, %s, %s, %s)",
                     (key, body, how, status))
    return {"status": status, "provider": how}


def outbox_for(phone: str, country: str = "BD", limit: int = 20) -> list[dict]:
    """What was sent to this number (the simulator; test mode only)."""
    keys = db.contact_keys(db.normal_contact(phone, country), country)
    with db.pool().connection() as conn:
        rows = conn.execute("SELECT body, status, created_at FROM sms_outbox WHERE to_key = ANY(%s) ORDER BY id DESC LIMIT %s",
                            (keys, limit)).fetchall()
    return [{"body": r["body"], "status": r["status"], "at": r["created_at"].isoformat()} for r in rows]
