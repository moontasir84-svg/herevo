"""The samity confirmed by its members: each gets her own line by text; a NO is a dispute; share-out adds up."""
from fastapi.testclient import TestClient

from app import db, groups, proofs, sms
from app.main import app

client = TestClient(app)
SID = "samity-test-session-01"


def _reset():
    with db.pool().connection() as conn:
        for t in ("witness_requests", "proofs", "circle"):
            conn.execute(f"DELETE FROM {t} WHERE owner = %s", (SID,))
        conn.execute("DELETE FROM groups WHERE owner = %s", (SID,))


def test_members_confirm_their_own_lines_and_disputes_show():
    _reset()
    gid = groups.create_group(SID, "Shapla", ["Rina", "Nasrin", "Joba"], "Rangpur", "BD", "en", 50)
    g = groups.group_row(SID, gid)
    mems = groups.members(gid)
    phones = {"Rina": "01711100001", "Nasrin": "01711100002", "Joba": "01711100003"}
    for m in mems:
        r = client.post(f"/v1/groups/{gid}/members/{m['id']}/phone", json={"session_id": SID, "phone": phones[m["name"]]})
        assert r.status_code == 200
    meet = groups.start_meeting(gid)
    rina, nasrin, joba = mems
    groups.add_event(gid, meet["id"], "saving", rina["id"], 50, "Rina 50", "hand")
    groups.add_event(gid, meet["id"], "saving", nasrin["id"], 50, "Nasrin 50", "hand")
    groups.add_event(gid, meet["id"], "absent", joba["id"], 0, "Joba absent", "hand")
    groups.close_meeting(g)
    sent = client.post(f"/v1/groups/{gid}/meetings/{meet['id']}/confirm", json={"session_id": SID}).json()
    assert sent["sent"] == 3
    rina_text = sms.outbox_for(phones["Rina"])[0]["body"]
    assert "saved Tk 50" in rina_text or "saved 50" in rina_text.replace("Tk ", ""), rina_text
    assert "Your savings" in rina_text and "Shapla group book" in rina_text
    code = lambda ph: sms.outbox_for(ph)[0]["body"].split("YES ")[1][:4]
    assert proofs.answer_text(phones["Rina"], "YES " + code(phones["Rina"]))["status"] == "yes"
    assert proofs.answer_text(phones["Nasrin"], "NO " + code(phones["Nasrin"]))["status"] == "no"
    st = client.get(f"/v1/groups/{gid}/meetings/{meet['id']}/confirm", params={"session_id": SID}).json()
    by = {m["name"]: m["status"] for m in st["members"]}
    assert by == {"Rina": "yes", "Nasrin": "no", "Joba": "sent"}
    assert st["disputes"][0]["member"] == "Nasrin"
    assert client.get(f"/v1/groups/{gid}", params={"session_id": SID}).json()["credit"]["confirmed_pct"] == 50
    # a confirmed line becomes Rina's own proof of saving
    issued = proofs.issue(SID, "meeting", f"{gid}:{meet['id']}:{rina['id']}")
    assert issued["claim"]["type"] == "samity_line" and issued["claim"]["saved_to_date"] == 50
    assert proofs.public(issued["id"])["valid"]


def test_balances_and_share_out_add_up():
    _reset()
    gid = groups.create_group(SID, "Kodom", ["A", "B"], None, "BD", "en", 100)
    g = groups.group_row(SID, gid)
    a, b = groups.members(gid)
    m = groups.start_meeting(gid)
    groups.add_event(gid, m["id"], "saving", a["id"], 300, "", "hand")
    groups.add_event(gid, m["id"], "saving", b["id"], 100, "", "hand")
    groups.add_event(gid, m["id"], "fine", b["id"], 40, "", "hand")
    so = client.get(f"/v1/groups/{gid}/shareout", params={"session_id": SID}).json()
    assert so["fund"] == 440 and so["saved_total"] == 400
    pay = {x["name"]: x["payout"] for x in so["members"]}
    assert pay == {"A": 330, "B": 110} and sum(pay.values()) == so["fund"]
    bal = {x["name"]: x for x in client.get(f"/v1/groups/{gid}/balances", params={"session_id": SID}).json()["members"]}
    assert bal["A"]["saved"] == 300 and bal["B"]["fines"] == 40
