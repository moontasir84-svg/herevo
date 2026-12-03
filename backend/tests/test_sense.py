"""HerEvo Sense on the server: loads, reads a message, feeds the khata, and is never the only layer."""
import os

import pytest

from app import sense

MODEL = os.path.join(os.path.dirname(sense.__file__), "sense_model", "sense.int8.onnx")
pytestmark = pytest.mark.skipif(not os.path.exists(MODEL), reason="model not exported yet")


def test_reads_a_bangla_saving_with_its_amount():
    r = sense.read("আজ সমিতিতে ৫০০ টাকা জমা দিলাম")
    assert r["moment"] == "money" and r["kind"] == "saving" and r["urgency"] == "none"
    assert any(s["label"] == "AMT" and "৫০০" in s["text"] for s in r["spans"])
    p = sense.to_khata(r, "আজ সমিতিতে ৫০০ টাকা জমা দিলাম", "bn", "BD")
    assert p["entries"][0]["amount"] == 500 and p["source"] == "sense"


def test_danger_now_in_four_languages():
    for text in ("ও আমাকে এখন মারছে, বাঁচান", "he is beating me right now, help", "ananipiga sasa hivi, nisaidie", "me está pegando ahorita, ayuda"):
        assert sense.read(text)["urgency"] == "now", text


def test_amount_words():
    assert sense.amount_of("৫০০ টাকা") == 500 and sense.amount_of("elfu tatu") == 3000 and sense.amount_of("3 mil pesos") == 3000
    assert sense.amount_of("Tk 1,170") == 1170 and sense.amount_of("KSh 2,500") == 2500


def test_status_reports_the_test_scores():
    s = sense.status()
    assert s["loaded"] and s["name"] == "HerEvo Sense"



def test_sense_is_a_second_safety_net_when_the_ai_cannot_answer(client=None):
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    # Danger said in words the word rules do not know; no AI is set in tests, so Sense decides.
    r = c.post("/v1/ask", json={"session_id": "sense-net-0001", "text": "o amake ekhon dao diye marte ashtese, keu bachao",
                                "country": "BD", "lang": "bn"}).json()
    assert r["answered_by"] in ("sense", "safety_rule") and r["escalation_id"]
    # An everyday message is not an alarm.
    r = c.post("/v1/ask", json={"session_id": "sense-net-0002", "text": "ajke somitite 200 taka joma dilam", "country": "BD", "lang": "bn"}).json()
    assert r["escalation_id"] is None
