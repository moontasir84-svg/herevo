"""What women told us to fix: help numbers repeated under every reply, a feelings chat that ignored what she said
earlier, and no way to say an answer was wrong."""
from fastapi.testclient import TestClient

from app import db, llm
from app.channels import telegram
from app.main import app

client = TestClient(app)
SID = "feedback-test-0001"


class MindLLM:
    model = "fake"

    def __init__(self, out):
        self.out = out
        self.systems = []

    def generate(self, system, parts, tool, schema, seconds=25, temperature=0.4):
        self.systems.append(system)
        return self.out


def test_feelings_chat_crisis_reply_does_not_repeat_the_numbers_the_card_shows(recorder):
    r = client.post("/v1/mind", json={"session_id": SID + "a", "said": "my husband is beating me, I am scared",
                                      "lang": "en", "country": "BD"}).json()
    assert r["source"] == "safety" and r["helplines"]          # the card on the page shows the checked numbers
    assert "📞" not in r["reply"] and "999" not in r["reply"]     # so the reply text does not repeat them
    assert "has been told and will write to you here" not in r["reply"]  # nor the helper's status (the card says it)


def test_feelings_chat_ai_never_writes_numbers_or_helper_promises_and_knows_the_whole_talk():
    fake = MindLLM({"reply": "You sound so scared. Breathe in slowly while you count to four. A helper is coming to you now. "
                             "Call 01712345678 if you can.", "feeling": "scared", "step": "", "risk": "some", "suggest_person": False})
    llm.set_llm(fake)
    try:
        r = client.post("/v1/mind", json={"session_id": SID, "said": "what do i do to feel relaxed?", "lang": "en", "country": "MX",
                                          "history": [{"who": "her", "text": "someone is scaring me"}]}).json()
    finally:
        llm.set_llm(None)
    assert r["reply"] == "You sound so scared. Breathe in slowly while you count to four."
    assert "WHOLE conversation" in fake.systems[0] and "never suggest going outside" in fake.systems[0]


def test_feedback_keeps_reason_and_note_but_blanks_phone_numbers_and_emails():
    r = client.post("/v1/feedback", json={"session_id": SID, "helpful": False, "place": "mind", "reason": "repeats",
                                          "note": "It kept giving me 911 089 again. call me 01712-345678 or rina@example.com",
                                          "answer": "Breathe slowly with me.", "lang": "en", "country": "MX"})
    assert r.status_code == 200
    row = db.recent_feedback(1)[1]
    assert row["reason"] == "repeats" and row["place"] == "mind" and row["answer"] == "Breathe slowly with me."
    assert "01712" not in row["note"] and "rina@" not in row["note"] and "[number]" in row["note"] and "[email]" in row["note"]
    bad = client.post("/v1/feedback", json={"session_id": SID + "b", "helpful": True, "place": "nowhere", "reason": "<script>"})
    assert bad.status_code == 200  # unknown places and reasons are dropped, not stored


def test_general_feedback_is_kept_and_read_by_the_team_but_counts_as_neither_yes_nor_no(recorder):
    before = client.get("/v1/impact").json()["helped"]
    r = client.post("/v1/feedback", json={"session_id": SID + "d", "helpful": None, "place": "app",
                                          "note": "Please add Chakma. Write to rina@example.com", "lang": "en", "country": "BD"})
    assert r.status_code == 200
    row = db.recent_feedback(1)[1]
    assert row["helpful"] is None and row["place"] == "app" and row["reason"] is None
    assert row["note"] == "Please add Chakma. Write to [email]"
    assert client.get("/v1/impact").json()["helped"] == before  # not a rating, so the helped rate must not move
    telegram._handle_helper("/feedback", "999000")
    text = recorder.sent[-1][1]
    assert "💬" in text.splitlines()[0]
    line = next(x for x in text.splitlines()[1:] if x.startswith(("👍", "👎", "💬")))
    assert line.startswith("💬") and "Please add Chakma" in text


def test_general_feedback_with_no_words_is_refused():
    for note in (None, "", "   "):
        r = client.post("/v1/feedback", json={"session_id": SID + "e", "helpful": None, "place": "app", "note": note})
        assert r.status_code == 422


def test_the_team_reads_feedback_in_the_helpers_group(recorder):
    client.post("/v1/feedback", json={"session_id": SID + "c", "helpful": False, "place": "chat", "reason": "wrong",
                                      "note": "The fee it said was wrong"})
    telegram._handle_helper("/feedback", "999000")
    text = recorder.sent[-1][1]
    assert text.startswith("Feedback, last 7 days") and "wrong information" in text and "The fee it said was wrong" in text
