"""A helper's reply reaches her open page at once, is never lost on a cut-off request, and the helper sees it arrived."""
import threading
import time

from fastapi.testclient import TestClient

from app import db
from app.main import app

client = TestClient(app)


def _case(sid):
    uid = db.user_id_for("web", sid)
    db.upsert_user(uid, "web", "BD", "en")
    return uid, db.add_escalation(uid, "web", "test", "danger")


def test_a_waiting_page_gets_the_reply_the_moment_it_is_saved(recorder):
    sid = "app-live-inbox-0001"
    uid, eid = _case(sid)
    got = {}

    def wait():
        t0 = time.monotonic()
        got["r"] = client.get(f"/v1/inbox/{sid}", params={"wait": 10, "ack": 0}).json()
        got["s"] = time.monotonic() - t0

    th = threading.Thread(target=wait)
    th.start()
    time.sleep(0.6)
    db.add_inbox(uid, eid, "I'm here with you. Are you safe?", tg_message_id=777)
    th.join(15)
    assert got["r"]["messages"][0]["text"] == "I'm here with you. Are you safe?"
    assert got["s"] < 3.0  # not the next poll: at once (or at the 2 s re-check at worst)


def test_a_reply_stays_until_her_page_says_it_showed_it(recorder):
    sid = "app-live-inbox-0002"
    uid, eid = _case(sid)
    db.add_inbox(uid, eid, "First message", tg_message_id=901)
    r1 = client.get(f"/v1/inbox/{sid}", params={"ack": 0}).json()["messages"]
    r2 = client.get(f"/v1/inbox/{sid}", params={"ack": 0}).json()["messages"]  # the first request was cut off
    assert [m["text"] for m in r1] == [m["text"] for m in r2] == ["First message"]
    client.get(f"/v1/inbox/{sid}", params={"ack": r2[0]["id"]})
    time.sleep(0.3)
    assert client.get(f"/v1/inbox/{sid}", params={"ack": r2[0]["id"]}).json()["messages"] == []
    assert any("On her screen" in text for _, text in recorder.sent) and 901 in recorder.threaded


def test_older_pages_still_work_without_ack(recorder):
    sid = "app-live-inbox-0003"
    uid, eid = _case(sid)
    db.add_inbox(uid, eid, "Hello")
    assert [m["text"] for m in client.get(f"/v1/inbox/{sid}").json()["messages"]] == ["Hello"]
    assert client.get(f"/v1/inbox/{sid}").json()["messages"] == []
