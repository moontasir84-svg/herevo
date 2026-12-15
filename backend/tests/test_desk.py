"""The helper desk: translations both ways, three one-tap first replies, reminders for waiting cases, response stats."""
import time
import uuid

from app import db, desk, llm
from app.channels import telegram
from app.pipeline import handle

HELPER = "999000"


class DeskLLM:
    model = "fake"

    def __init__(self):
        self.calls = []

    def respond(self, *a, **k):
        raise AssertionError("not used")

    def generate(self, system, parts, tool, schema, seconds=25, temperature=0.4):
        self.calls.append(tool)
        text = parts[0]["text"]
        if tool == "translation":
            if "English" in system:
                return {"text": "I don't want to live any more"}
            return {"text": "আমি এখানে আছি। আপনি কি এখন নিরাপদ?"}
        if tool == "case_card":
            return {"summary": "She says she does not want to live; alone at home.", "risk": "high",
                    "replies": ["আমি এখানে আছি, আপনার কথা শুনছি। আপনি কি এই মুহূর্তে নিরাপদ?",
                                "আপনার কাছে কি এমন কেউ আছেন, যিনি এখন আপনার পাশে থাকতে পারেন?",
                                "কিছু খেয়ে নিন, ঘুমের ওষুধ খেয়ে নয়"],  # names a means: must be dropped
                    "replies_en": ["I'm here and listening. Are you safe right now?", "Is anyone near who could be with you now?",
                                   "(unsafe)"]}
        if tool == "helpercheck":
            return {"allow": True, "reason": ""}
        if tool == "crisis_reply":
            raise TimeoutError("use the written reply")
        raise AssertionError(tool)


def _uid():
    uid = db.user_id_for("test", "desk-" + uuid.uuid4().hex[:10])
    db.upsert_user(uid, "web", "BD", "bn")
    return uid


def _wait_for(recorder, needle, seconds=5):
    end = time.time() + seconds
    while time.time() < end:
        if any(needle in t for _, t in recorder.sent):
            return [t for _, t in recorder.sent if needle in t][-1]
        time.sleep(0.05)
    raise AssertionError(f"no {needle!r} in {recorder.sent}")


def test_case_card_translation_and_one_tap_reply(recorder):
    fake = DeskLLM()
    llm.set_llm(fake)
    try:
        uid = _uid()
        r = handle(uid=uid, channel="web", text="আমি আর বাঁচতে চাই না")
        eid = r.escalation_id
        assert "🌐 Case #%d in English: I don't want to live any more" % eid == _wait_for(recorder, "in English")
        card = _wait_for(recorder, "🧭 Case #%d" % eid)
        assert "🟠 high" in card and "alone at home" in card and "Are you safe right now?" in card
        assert "ঘুমের ওষুধ" not in card  # a suggestion naming a means never reaches the helper
        sugg = db.pool().connection().__enter__().execute(
            "SELECT id, text FROM helper_suggestions WHERE case_id = %s ORDER BY id", (eid,)).fetchall()
        assert len(sugg) == 2
        # the helper taps "Send 1"
        telegram.handle_update({"callback_query": {"id": "cb1", "data": f"sg:{sugg[0]['id']}", "message": {"chat": {"id": int(HELPER)}}}})
        assert db.take_inbox(uid)[0]["text"] == sugg[0]["text"]
        assert db.escalation(eid)["contacted_at"] is not None
        # tapping again does not send it twice
        telegram.handle_update({"callback_query": {"id": "cb2", "data": f"sg:{sugg[0]['id']}", "message": {"chat": {"id": int(HELPER)}}}})
        assert db.take_inbox(uid) == []
        # a helper who writes English: she reads Bangla, the helper is told
        telegram.handle_update({"update_id": 1, "message": {"message_id": 5, "chat": {"id": int(HELPER), "type": "group"},
                                                            "text": f"/reply {eid} I'm here. Are you safe now?"}})
        assert db.take_inbox(uid)[0]["text"] == "আমি এখানে আছি। আপনি কি এখন নিরাপদ?"
        assert "translated into Bangla" in [t for w, t in recorder.sent if w == HELPER][-1]
    finally:
        llm.set_llm(None)


def test_a_waiting_case_pings_the_helpers_again(recorder):
    uid = _uid()
    eid = db.add_escalation(uid, "web", "test", "self_harm")
    with db.pool().connection() as conn:
        conn.execute("UPDATE escalations SET created_at = now() - interval '7 minutes' WHERE id = %s", (eid,))
    assert desk.nudge_waiting() >= 1
    assert "⏰ Case #%d (SELF-HARM RISK) has waited 7 min" % eid in recorder.sent[-1][1]
    before = len(recorder.sent)
    desk.nudge_waiting()  # not again within 10 minutes
    assert not any(f"Case #{eid}" in t for _, t in recorder.sent[before:])
    db.mark_contacted(eid)
    with db.pool().connection() as conn:
        conn.execute("UPDATE escalations SET last_nudge_at = now() - interval '20 minutes' WHERE id = %s", (eid,))
    desk.nudge_waiting()  # answered: no more reminders
    assert not any(f"Case #{eid}" in t for _, t in recorder.sent[before:])
    s = desk.stats()
    assert s["cases"] >= 1 and s["answered"] >= 1 and s["median_first_reply_min"] is not None
