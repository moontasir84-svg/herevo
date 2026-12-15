"""A member with a basic phone: USSD menu and SMS keywords. Provider callbacks need the secret outside test mode."""
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app import db, groups, proofs, routes_proof, sms
from app.main import app

client = TestClient(app)
SID = "ussd-test-session-0001"
PHONE = "+8801711155566"


def _reset():
    with db.pool().connection() as conn:
        for t in ("witness_requests", "proofs", "circle", "passport_shares"):
            conn.execute(f"DELETE FROM {t} WHERE owner = %s", (SID,))
        conn.execute("DELETE FROM groups WHERE owner = %s", (SID,))


def dial(text: str, phone: str = PHONE) -> str:
    r = client.post("/v1/ussd", data={"sessionId": "s1", "serviceCode": "*384*42#", "phoneNumber": phone, "text": text})
    assert r.status_code == 200
    return r.text


def test_member_uses_herevo_from_a_basic_phone():
    _reset()
    assert dial("").startswith("CON HerEvo\n1 Amar sonchoy")
    assert "English" in dial("") and dial("0").startswith("CON HerEvo\n1 My savings")
    assert dial("0*1").startswith("END Your number is not in a group")

    gid = groups.create_group(SID, "Shapla", ["Rina", "Nasrin"], "Rangpur", "BD", "bn", 50)
    rina = groups.members(gid)[0]
    client.post(f"/v1/groups/{gid}/members/{rina['id']}/phone", json={"session_id": SID, "phone": "01711155566"})
    m = groups.start_meeting(gid)
    groups.add_event(gid, m["id"], "saving", rina["id"], 150, None, "hand")
    groups.close_meeting(groups.group_row(SID, gid))
    assert dial("1") == "END Shapla: sonchoy Tk 150, baki rin Tk 0"
    assert dial("0*1") == "END Shapla: saved Tk 150, loan left Tk 0"

    # the group asks her to confirm her line; she answers from the menu
    client.post(f"/v1/groups/{gid}/meetings/{m['id']}/confirm", json={"session_id": SID})
    screen = dial("0*2")
    assert screen.startswith("CON \"") and "1 Yes, true" in screen
    assert dial("0*2*1") == "END Thank you. Your answer is recorded."
    st = client.get(f"/v1/groups/{gid}/meetings/{m['id']}/confirm", params={"session_id": SID}).json()
    assert any(x["status"] == "yes" and x["channel"] == "ussd" for x in st["members"])
    assert dial("0*2") == "END No requests right now."

    # her passport code arrives by SMS, to her phone only
    assert dial("3").startswith("END Apnar passport code")
    assert "CP-" in sms.outbox_for(PHONE)[0]["body"]
    assert "109" in dial("4") and "16430" in dial("0*4")

    # the same by SMS keywords
    client.post("/v1/sim/sms/reply", data={"phone": PHONE, "text": "BAL"})
    assert "sonchoy Tk 150" in sms.outbox_for(PHONE)[0]["body"]
    client.post("/v1/sim/sms/reply", data={"phone": PHONE, "text": "help"})
    assert "999" in sms.outbox_for(PHONE)[0]["body"]


def test_provider_callbacks_need_the_secret_when_live(monkeypatch):
    monkeypatch.setattr(routes_proof, "get_settings", lambda: SimpleNamespace(is_test=False))
    monkeypatch.setenv("AT_CALLBACK_KEY", "s3cret-key")
    assert client.post("/v1/ussd", data={"phoneNumber": PHONE, "text": ""}).status_code == 403
    assert client.post("/v1/sms/inbound", data={"from": PHONE, "text": "YES 1234"}).status_code == 403
    assert client.post("/v1/ussd?key=s3cret-key", data={"phoneNumber": PHONE, "text": ""}).status_code == 200
    monkeypatch.delenv("AT_CALLBACK_KEY")
    assert client.post("/v1/ussd?key=", data={"phoneNumber": PHONE, "text": ""}).status_code == 403
