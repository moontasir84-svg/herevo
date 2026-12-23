"""The khata: sealed entries, witnesses, voids, consent proofs, reminders and the call."""
import datetime as dt

from fastapi.testclient import TestClient

from app import localtime, db, khata, llm
from app.main import app

client = TestClient(app)
SID = "khata-test-0001"


def test_entries_are_sealed_in_a_chain_and_tampering_shows():
    a = khata.add(SID, {"kind": "saving", "title": "Saved 50", "amount": 50})
    b = khata.add(SID, {"kind": "repayment", "title": "Instalment", "amount": 220})
    assert (a["seq"], b["seq"]) == (1, 2) and a["currency"] == "BDT"
    assert khata.verify(SID) == {"ok": True, "entries": 2, "last_seal": b["seal"]}
    with db.pool().connection() as conn:  # someone changes an amount behind her back
        conn.execute("UPDATE khata SET amount = 5000 WHERE owner = %s AND seq = 1", (SID,))
    assert khata.verify(SID) == {"ok": False, "entries": 2, "broken_at": 1}


def test_a_mistake_is_voided_never_erased():
    khata.add(SID, {"kind": "income", "title": "Sold eggs", "amount": 600})
    v = khata.void(SID, 1, "wrong amount")
    assert v["kind"] == "void" and v["voids"] == 1
    got = {e["seq"]: e for e in khata.entries(SID)}
    assert got[1]["voided"] and khata.totals(SID)["by_kind"] == {}
    assert khata.verify(SID)["ok"]


def test_witnesses_are_sealed_too():
    khata.add(SID, {"kind": "threat", "title": "Threatened over the land"})
    e = khata.witness(SID, 1, "Nasrin", "I was there")
    assert e["witnesses"][0]["name"] == "Nasrin" and khata.verify(SID)["ok"]
    with db.pool().connection() as conn:
        conn.execute("""UPDATE khata SET witnesses = jsonb_set(witnesses, '{0,said}', '"I was not there"') WHERE owner = %s""", (SID,))
    assert khata.verify(SID)["ok"] is False


def test_she_says_it_checks_it_and_it_is_sealed():
    r = client.post("/v1/khata/understand", json={"session_id": SID, "text": "আজ সমিতিতে ৫০ টাকা জমা দিলাম", "lang": "bn"}).json()
    assert r["source"] in ("sense", "rules") and r["entries"][0]["kind"] == "saving" and r["entries"][0]["amount"] == 50
    assert client.get(f"/v1/khata?session_id={SID}").json()["entries"] == []  # nothing written yet
    saved = client.post("/v1/khata", json={"session_id": SID, "entries": r["entries"], "lang": "bn"}).json()
    assert saved["sealed"][0]["seq"] == 1 and saved["seal"]["ok"]


def test_the_ai_reads_a_longer_story(fake_llm):
    class Reader:
        model = "reader"

        def generate(self, system, parts, tool, schema, seconds=25, temperature=0.4):
            assert "never invent" in system
            return {"entries": [{"kind": "bribe_ask", "title": "Asked 5,000 at the land office", "amount": 5000, "person": "", "place": "land office", "days_ago": 1}],
                    "coming": [{"what": "Hearing at the land office", "days_ahead": 12, "kind": "hearing"}]}

    llm.set_llm(Reader())
    try:
        r = client.post("/v1/khata/understand", json={"session_id": SID, "text": "Yesterday the clerk asked me 5000 extra. The hearing is in 12 days.", "lang": "en"}).json()
    finally:
        llm.set_llm(None)
    assert r["source"] == "ai" and r["entries"][0]["kind"] == "bribe_ask"
    assert r["entries"][0]["happened_on"] == str(localtime.today("BD") - dt.timedelta(days=1))  # her yesterday, not the server's
    saved = client.post("/v1/khata", json={"session_id": SID, "entries": r["entries"], "coming": r["coming"], "lang": "en"}).json()
    assert saved["coming"][0]["kind"] == "hearing"


def test_a_partner_sees_a_proof_only_while_she_allows_it():
    khata.make_sample(SID, "BD", "bn")
    k = client.get(f"/v1/khata?session_id={SID}").json()
    assert k["seal"]["ok"] and len(k["entries"]) == 15 and k["totals"]["witnessed"] >= 8 and len(k["coming"]) == 3
    token = k["consents"][0]["token"]
    p = client.get(f"/v1/proof/{token}").json()
    assert p["active"] and p["purpose"] == "credit" and p["seal"]["ok"]
    assert p["by_kind"]["saving"]["total"] == 150 and p["by_kind"]["repayment"]["n"] == 4
    assert "threat" not in p["by_kind"] and "timeline" not in p  # a lender sees money only
    flat = str(p)
    assert "সমিতিতে" not in flat and "নাসরিন" not in flat  # no words, no names
    legal = client.post("/v1/khata/consent", json={"session_id": SID, "partner": "Legal aid", "purpose": "legal"}).json()
    lp = client.get(f"/v1/proof/{legal['token']}").json()
    assert {t["kind"] for t in lp["timeline"]} >= {"threat", "promise", "paper", "bribe_ask"}
    assert client.delete(f"/v1/khata/consent/{token}?session_id={SID}").json() == {"revoked": True}
    assert client.get(f"/v1/proof/{token}").json() == {"token": token, "active": False, "partner": p["partner"], "purpose": "credit"}


def test_herevo_calls_her_about_what_is_coming():
    khata.make_sample(SID, "BD", "bn")
    rid = client.get(f"/v1/khata?session_id={SID}").json()["coming"][1]["id"]
    c = client.post(f"/v1/reminders/{rid}/call", json={"session_id": SID, "lang": "bn"}).json()
    assert c["script"].startswith("আসসালামু আলাইকুম, আমি HerEvo") and "নামজারির শুনানি" in c["script"] and "১২ দিন পর" in c["script"]


def test_another_device_cannot_read_her_khata():
    khata.add(SID, {"kind": "saving", "title": "Saved", "amount": 50})
    assert client.get("/v1/khata?session_id=someone-else-01").json()["entries"] == []
    assert client.get("/v1/khata?session_id=acct-xyz-123456").status_code in (401, 403)


def test_a_retried_save_is_sealed_once():
    """Release gate: no duplicate writes. The phone lost the answer and she tapped again with the same confirmation:
    the server returns the entry it already sealed instead of sealing a second copy."""
    sid = "khata-retry-test-01"
    with db.pool().connection() as conn:
        conn.execute("DELETE FROM khata WHERE owner = %s", (sid,))
        conn.execute("DELETE FROM khata_requests WHERE owner = %s", (sid,))
    body = {"session_id": sid, "lang": "en", "country": "BD", "request_id": "k-retry-0001",
            "entries": [{"kind": "saving", "title": "Saved 100 in the group", "amount": 100, "currency": "BDT"}]}
    first = client.post("/v1/khata", json=body).json()
    again = client.post("/v1/khata", json=body).json()
    assert again["repeat"] and [e["seq"] for e in again["sealed"]] == [e["seq"] for e in first["sealed"]] == [1]
    assert len(khata.entries(sid)) == 1
    # a new confirmation (a new id) is a new entry, and a save without an id still works as before
    client.post("/v1/khata", json={**body, "request_id": "k-retry-0002"})
    client.post("/v1/khata", json={k: v for k, v in body.items() if k != "request_id"})
    assert len(khata.entries(sid)) == 3 and khata.verify(sid)["ok"]
    assert client.post("/v1/khata", json={**body, "request_id": "bad id!"}).status_code == 422
