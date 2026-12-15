"""Witnessed proof: a witness confirms from her own phone, HerEvo signs, anyone can check, and tampering shows."""
from fastapi.testclient import TestClient

from app import db, khata, proofs, sms
from app.main import app

client = TestClient(app)
SID = "proof-test-session-01"


def _reset():
    with db.pool().connection() as conn:
        conn.execute("DELETE FROM witness_requests WHERE owner = %s", (SID,))
        conn.execute("DELETE FROM proofs WHERE owner = %s", (SID,))
        conn.execute("DELETE FROM circle WHERE owner = %s", (SID,))
        conn.execute("DELETE FROM khata WHERE owner = %s", (SID,))


def test_a_phone_witness_makes_a_signed_proof_anyone_can_check():
    _reset()
    e = khata.add(SID, {"kind": "saving", "title": "Paid into the group", "amount": 100, "happened_on": "2026-12-14"}, "en", "BD")
    r = client.post("/v1/circle", json={"session_id": SID, "name": "Nasrin", "phone": "01711-000111", "relation": "group member"})
    assert r.status_code == 200 and r.json()["phone_hint"].endswith("0111")
    assert client.post("/v1/circle", json={"session_id": SID, "name": "Again", "phone": "+8801711000111"}).status_code == 400  # one phone, one witness
    pid = r.json()["id"]
    sent = client.post("/v1/witness/ask", json={"session_id": SID, "kind": "khata", "ref": str(e["seq"]), "people": [pid],
                                                 "asker": "Rina", "lang": "en"}).json()
    assert sent["sent"][0]["status"] == "sent"
    text = sms.outbox_for("01711000111")[0]["body"]  # what reached her phone
    assert "Rina says" in text and "100 BDT" in text and "/w/" in text
    code = text.split("YES ")[1][:4]
    assert client.post("/v1/proofs", json={"session_id": SID, "kind": "khata", "ref": str(e["seq"])}).status_code == 400  # nobody yet
    assert proofs.answer_text("+8801711000222", f"YES {code}") is None  # another phone cannot answer for her
    assert proofs.answer_text("01711000111", f"yes {code}")["status"] == "yes"
    issued = client.post("/v1/proofs", json={"session_id": SID, "kind": "khata", "ref": str(e["seq"]), "holder": "Rina B."}).json()
    claim = issued["claim"]
    assert claim["amount"] == 100 and claim["witnesses"][0]["via"] == "sms" and "Paid" not in str(claim)  # no words in a proof
    assert "0111" not in str(claim)  # no number either
    pub = client.get(f"/v1/proofs/{issued['id']}.json").json()
    assert pub["valid"] and pub["record_unchanged"] and not pub["revoked"]
    key = client.get("/.well-known/herevo-proof-key").json()["key"]
    assert proofs.check(pub["claim"], pub["signature"], key)
    assert not proofs.check({**pub["claim"], "amount": 1000}, pub["signature"], key)  # change one number: the signature fails
    page = client.get(f"/p/{issued['id']}").text
    assert "Genuine" in page and "100 BDT" in page
    # the khata itself shows the phone-confirmed witness, and its seal still holds
    assert khata.verify(SID)["ok"]
    # tampering with the record afterwards shows on the proof page
    with db.pool().connection() as conn:
        conn.execute("UPDATE khata SET amount = 900 WHERE owner = %s AND seq = %s", (SID, e["seq"]))
        conn.execute("UPDATE khata SET hash = 'x' WHERE owner = %s AND seq = %s", (SID, e["seq"]))
    assert not client.get(f"/v1/proofs/{issued['id']}.json").json()["record_unchanged"]
    assert client.post(f"/v1/proofs/{issued['id']}/revoke", params={"session_id": SID}).status_code == 200
    assert "Revoked" in client.get(f"/p/{issued['id']}").text


def test_the_witness_link_and_the_simulator():
    _reset()
    e = khata.add(SID, {"kind": "repayment", "title": "Loan instalment", "amount": 250, "happened_on": "2026-12-10"}, "bn", "BD")
    pid = client.post("/v1/circle", json={"session_id": SID, "name": "শেফালি", "phone": "01811000333"}).json()["id"]
    client.post("/v1/witness/ask", json={"session_id": SID, "kind": "khata", "ref": str(e["seq"]), "people": [pid], "asker": "রিনা"})
    msgs = client.get("/v1/sim/sms", params={"phone": "01811000333"}).json()["messages"]
    assert "রিনা বলছেন" in msgs[0]["body"]
    token = msgs[0]["body"].split("/w/")[1].split()[0]
    assert "এটা কি সত্যি?" in client.get(f"/w/{token}").text
    assert "ধন্যবাদ" in client.post(f"/w/{token}", data={"answer": "yes"}).text
    assert "আগেই" in client.post(f"/w/{token}", data={"answer": "no"}).text  # one answer only
    st = client.get("/v1/witness/status", params={"session_id": SID, "kind": "khata", "ref": str(e["seq"])}).json()
    assert st["requests"][0]["status"] == "yes" and st["requests"][0]["channel"] == "link"
