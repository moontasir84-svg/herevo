"""Evidence and claim files: signed receipts, tamper check, witnesses, exact shares and letter, legal-aid code."""
import base64
import hashlib

from fastapi.testclient import TestClient

from app import cases, db, proofs, sms
from app.main import app

client = TestClient(app)
SID = "cases-test-session-001"
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"fake-photo-bytes" * 20).decode()


def _reset():
    with db.pool().connection() as conn:
        conn.execute("DELETE FROM case_files WHERE owner = %s", (SID,))
        for t in ("witness_requests", "proofs", "circle"):
            conn.execute(f"DELETE FROM {t} WHERE owner = %s", (SID,))


def test_evidence_file_receipts_witness_share_and_tamper():
    _reset()
    f = client.post("/v1/cases", json={"session_id": SID, "title": "He threatened me on 12 Dec", "about": "violence", "lang": "en"}).json()
    cid = f["id"]
    assert cid.startswith("CF-")
    note = client.post(f"/v1/cases/{cid}/items", json={"session_id": SID, "kind": "note", "text": "He said he would take the land.",
                                                        "happened_on": "2026-12-12"}).json()
    photo = client.post(f"/v1/cases/{cid}/items", json={"session_id": SID, "kind": "photo", "data": PNG, "mime": "image/png",
                                                         "caption": "The torn deed"}).json()
    assert photo["sha256"] == hashlib.sha256(base64.b64decode(PNG)).hexdigest()
    assert proofs.check(photo["receipt"]["claim"], photo["receipt"]["signature"])
    assert client.post(f"/v1/cases/{cid}/items", json={"session_id": SID, "kind": "photo", "data": PNG, "mime": "text/html"}).status_code == 422
    assert client.get(f"/v1/cases/{cid}/items/{photo['id']}/file", params={"session_id": SID}).content == base64.b64decode(PNG)
    assert client.get(f"/v1/cases/{cid}", params={"session_id": "someone-else-000"}).status_code == 404

    # a sister confirms the file from her phone; a proof is issued over the file as it stands
    p = proofs.add_person(SID, "Mina", "01711144455", "sister")
    proofs.ask(SID, "case", cid, [p["id"]], "Rina", "en")
    code = sms.outbox_for("01711144455")[0]["body"].split("YES ")[1][:4]
    assert "He threatened me" in sms.outbox_for("01711144455")[0]["body"]
    proofs.answer_text("01711144455", "YES " + code)
    proof = proofs.issue(SID, "case", cid)
    assert proof["claim"]["file"] == cid and proof["claim"]["items"] == 2

    # legal aid opens it by her code and sees the content; the public check shows no content
    sh = client.post(f"/v1/cases/{cid}/share", json={"session_id": SID, "partner": "BLAST Rangpur"}).json()
    page = client.get(f"/e/{sh['token']}")
    assert page.status_code == 200 and "He said he would take the land." in page.text and "unchanged since received" in page.text
    assert proof["id"] in page.text and "noindex" in page.headers["x-robots-tag"]
    assert client.get(f"/e/{sh['token']}/f/{photo['id']}").content == base64.b64decode(PNG)
    pub = client.get(f"/e/verify/{cid}")
    assert pub.status_code == 200 and "take the land" not in pub.text and photo["sha256"] in pub.text

    # someone changes the stored photo: the page says so, and the proof says the record changed
    with db.pool().connection() as conn:
        conn.execute("UPDATE case_items SET data = %s WHERE id = %s", (b"other", photo["id"]))
    assert "does not match its receipt" in client.get(f"/e/{sh['token']}").text
    assert cases.check_item(cid, note["id"])["unchanged"]
    client.post(f"/v1/cases/{cid}/items", json={"session_id": SID, "kind": "note", "text": "later"})
    assert proofs.public(proof["id"])["record_unchanged"] is False

    # she cancels the code, then deletes the file entirely
    client.delete(f"/v1/cases/share/{sh['token']}", params={"session_id": SID})
    assert client.get(f"/e/{sh['token']}").status_code == 404
    assert client.delete(f"/v1/cases/{cid}", params={"session_id": SID}).status_code == 200
    assert client.get(f"/e/verify/{cid}").status_code == 404


def test_claim_file_exact_share_and_letter():
    _reset()
    f = client.post("/v1/cases", json={"session_id": SID, "title": "My share of father's land", "about": "inheritance",
                                       "kind": "claim", "lang": "bn"}).json()
    body = {"session_id": SID, "role": "daughter", "deceased": "father", "sons": 2, "daughters": 1, "wives": 1, "land": 160,
            "unit": "decimals", "her_name": "Rina Begum", "deceased_name": "Abdul Karim", "died_on": "3 March 2025"}
    c = client.put(f"/v1/cases/{f['id']}/claim", json=body).json()
    # wife 1/8; children share 7/8 as 2:2:1 -> daughter 7/40
    assert c["hers"]["num"] == 7 and c["hers"]["den"] == 40 and c["hers"]["land"] == 28
    assert "7/40" in c["letter"]["en"] and "Rina Begum" in c["letter"]["en"] and "৭/৪০" in c["letter"]["bn"]
    bad = {**body, "role": "wife"}
    assert client.put(f"/v1/cases/{f['id']}/claim", json=bad).status_code == 422
    sh = client.post(f"/v1/cases/{f['id']}/share", json={"session_id": SID}).json()
    page = client.get(f"/e/{sh['token']}").text
    assert "Claim letter" in page and "7/40" in page
