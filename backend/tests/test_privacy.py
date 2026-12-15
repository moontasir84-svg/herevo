"""Erasure and access: deleting an account or a guest session removes everything kept under it, a partner's old
proof code stops working, an account's records need its login, and a login does not last for ever."""
import datetime as dt

from fastapi.testclient import TestClient

from app import db, khata
from app.main import app

client = TestClient(app)


def auth(token):
    return {"Authorization": "Bearer " + token}


def _fill(sid):
    """A khata entry, a partner proof, a reminder and a recorded sale under one session id. Returns the proof code."""
    khata.add(sid, {"kind": "saving", "title": "Saved 100", "amount": 100})
    code = khata.give_consent(sid, "Test lender", "credit")["token"]
    khata.add_reminder(sid, dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=3), "Land office", "office", None, "bn")
    db.upsert_user(db.user_id_for("web", sid), "web", "BD", "bn")
    db.add_sale(db.user_id_for("web", sid), {"product": "eggs", "quantity": 30, "unit": None, "amount": 390, "currency": "BDT"})
    return code


def _left(sid):
    with db.pool().connection() as conn:
        n = {t: conn.execute(f"SELECT count(*) AS n FROM {t} WHERE owner = %s", (sid,)).fetchone()["n"]
             for t in db.OWNER_TABLES}
        n["users"] = conn.execute("SELECT count(*) AS n FROM users WHERE id = %s",
                                  (db.user_id_for("web", sid),)).fetchone()["n"]
        n["sales"] = conn.execute("SELECT count(*) AS n FROM sales WHERE user_id = %s",
                                  (db.user_id_for("web", sid),)).fetchone()["n"]
    return n


def test_deleting_an_account_erases_her_khata_and_kills_her_proof_codes():
    r = client.post("/v1/account", json={"name": "Rina Test", "pin": "2468", "create": True}).json()
    sid, token = r["sid"], r["token"]
    code = _fill(sid)
    other = "app-other-phone-0001"
    other_code = _fill(other)
    assert client.get(f"/v1/proof/{code}").json()["active"] is True

    assert client.delete("/v1/account", headers=auth(token)).json() == {"ok": True}

    assert client.get(f"/v1/proof/{code}").status_code == 404           # the lender's old code is dead at once
    assert all(v == 0 for v in _left(sid).values())
    assert client.get("/v1/account", headers=auth(token)).status_code == 401
    assert client.get(f"/v1/proof/{other_code}").json()["active"] is True  # nobody else's record is touched
    assert _left(other)["khata"] == 1 and _left(other)["sales"] == 1


def test_a_guest_can_erase_what_the_server_keeps_for_her_phone():
    sid = "app-guest-erase-0001"
    code = _fill(sid)
    r = client.delete("/v1/me", params={"session_id": sid})
    assert r.status_code == 200 and r.json()["erased"]["khata"] == 1 and r.json()["erased"]["users"] == 1
    assert all(v == 0 for v in _left(sid).values())
    assert client.get(f"/v1/proof/{code}").status_code == 404
    assert client.get("/v1/khata", params={"session_id": sid}).json()["entries"] == []


def test_an_account_session_cannot_be_erased_or_read_without_its_login():
    r = client.post("/v1/account", json={"name": "Amina Test", "pin": "1357", "create": True}).json()
    sid = r["sid"]
    _fill(sid)
    assert client.delete("/v1/me", params={"session_id": sid}).status_code == 409
    assert client.get(f"/v1/ledger/{sid}").status_code == 401
    assert client.get(f"/v1/inbox/{sid}").status_code == 401
    assert client.post("/v1/sale", json={"session_id": sid, "text": "sold 10 eggs for 150 taka"}).status_code == 401
    assert client.post("/v1/ask", json={"session_id": sid, "text": "hello", "country": "BD"}).status_code == 401
    # with her login it works
    assert client.get(f"/v1/ledger/{sid}", headers=auth(r["token"])).json()["total"] == 390
    assert client.get(f"/v1/inbox/{sid}", headers=auth(r["token"])).status_code == 200


def test_a_login_expires():
    r = client.post("/v1/account", json={"name": "Lucia Test", "pin": "9753", "create": True}).json()
    assert client.get("/v1/account", headers=auth(r["token"])).status_code == 200
    with db.pool().connection() as conn:
        conn.execute("UPDATE account_tokens SET created_at = now() - make_interval(days => %s)", (db.TOKEN_DAYS + 1,))
    assert client.get("/v1/account", headers=auth(r["token"])).status_code == 401
    db.purge_old_messages(30)
    with db.pool().connection() as conn:
        assert conn.execute("SELECT count(*) AS n FROM account_tokens").fetchone()["n"] == 0


def test_contact_key_moves_out_of_the_database(monkeypatch):
    """An account made with the old in-database key keeps working after CONTACT_KEY is set, and is re-keyed at her
    next phone login; new accounts use the environment key only."""
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "contact_key", "")
    r = client.post("/v1/account", json={"name": "Keya Rekey", "pin": "8642", "create": True,
                                         "contact": "01755-000111", "country": "BD"})
    assert r.status_code == 200
    old = db.contact_key("01755-000111", "BD")

    monkeypatch.setattr(get_settings(), "contact_key", "fixture-contact-key-not-a-secret")
    assert db.contact_key("01755-000111", "BD") != old
    before = db.legacy_contact_keys()
    assert before >= 1
    # Old fingerprint still finds her; the login moves her to the new key.
    r = client.post("/v1/account", json={"name": "01755-000111", "pin": "8642", "country": "BD"})
    assert r.status_code == 200 and r.json()["name"] == "Keya Rekey"
    assert db.legacy_contact_keys() == before - 1
    # The same number cannot open a second account under either key.
    r = client.post("/v1/account", json={"name": "Keya Two", "pin": "1357", "create": True,
                                         "contact": "+880 1755 000111", "country": "BD"})
    assert r.status_code == 409
    # Logging in again works with the new key alone.
    r = client.post("/v1/account", json={"name": "+8801755000111", "pin": "8642", "country": "BD"})
    assert r.status_code == 200


def test_erasing_also_removes_her_witnesses_proofs_passport_codes_and_files():
    from app import cases, passport, proofs, sms
    sid = "app-guest-erase-0002"
    e = khata.add(sid, {"kind": "saving", "title": "Saved 100", "amount": 100})
    p = proofs.add_person(sid, "Joba", "01711999888", "neighbour")
    proofs.ask(sid, "khata", str(e["seq"]), [p["id"]], "Rina", "en")
    code = sms.outbox_for("01711999888")[0]["body"].split("YES ")[1][:4]
    proofs.answer_text("01711999888", "YES " + code)
    proof = proofs.issue(sid, "khata", str(e["seq"]))
    share = passport.share(sid, "Test lender")
    f = cases.create(sid, "Test file", "other")
    cases.add_item(sid, f["id"], "note", text="made-up")
    assert client.get(f"/p/{proof['id']}").status_code == 200
    r = client.delete("/v1/me", params={"session_id": sid}).json()["erased"]
    assert r["proofs"] == 1 and r["circle"] == 1 and r["passport_shares"] == 1 and r["case_files"] == 1
    assert all(v == 0 for v in _left(sid).values())
    assert client.get(f"/p/{proof['id']}").status_code == 404           # her public proof is gone
    assert client.get(f"/e/verify/{f['id']}").status_code == 404        # and her file
    with db.pool().connection() as conn:
        assert conn.execute("SELECT count(*) AS n FROM case_items WHERE owner = %s", (sid,)).fetchone()["n"] == 0
    assert share["token"]


def test_deleting_an_account_kills_her_legal_aid_link_and_proofs():
    """The account path (the guest path is the test above): her records need her login, and a legal-aid share link or
    a signed proof she handed out stops working the moment she deletes her account."""
    from app import proofs, sms
    r = client.post("/v1/account", json={"name": "Rina Erase Test", "pin": "1357", "create": True}).json()
    sid, h = r["sid"], auth(r["token"])
    e = khata.add(sid, {"kind": "saving", "title": "Paid into the group", "amount": 100, "happened_on": "2026-12-14"}, "en", "BD")
    w = client.post("/v1/circle", json={"session_id": sid, "name": "Nasrin", "phone": "01711-000555", "relation": "sister"}, headers=h)
    assert w.status_code == 200
    client.post("/v1/witness/ask", json={"session_id": sid, "kind": "khata", "ref": str(e["seq"]), "people": [w.json()["id"]],
                                          "asker": "Rina", "lang": "en"}, headers=h)
    code = sms.outbox_for("01711000555")[0]["body"]  # newest first: the text just sent.split("YES ")[1][:4]
    assert proofs.answer_text("01711000555", f"YES {code}")["status"] == "yes"
    proof = client.post("/v1/proofs", json={"session_id": sid, "kind": "khata", "ref": str(e["seq"])}, headers=h).json()
    f = client.post("/v1/cases", json={"session_id": sid, "title": "Deed taken on 12 Dec", "about": "land", "lang": "en"}, headers=h).json()
    client.post(f"/v1/cases/{f['id']}/items", json={"session_id": sid, "kind": "note", "text": "Fictional note."}, headers=h)
    share = client.post(f"/v1/cases/{f['id']}/share", json={"session_id": sid, "partner": "Legal aid"}, headers=h).json()
    assert client.post("/v1/passport/share", json={"session_id": sid}, headers=h).status_code == 200
    assert client.get(f"/e/{share['token']}").status_code == 200 and client.get(f"/v1/proofs/{proof['id']}.json").status_code == 200
    # someone else cannot reach these records without her login
    assert client.get("/v1/cases", params={"session_id": sid}).status_code in (401, 403)

    assert client.delete("/v1/account", headers=h).status_code == 200
    left = _left(sid)
    assert all(n == 0 for n in left.values()), left
    assert client.get(f"/e/{share['token']}").status_code == 404
    assert client.get(f"/v1/proofs/{proof['id']}.json").status_code == 404
