"""A partner (an NGO or programme officer with an account) follows a group only with its leader's one-time code, sees
numbers and cases without member names, and loses access the moment the leader ends it or deletes the group."""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
LEADER = "partner-test-leader-01"


def _officer(name):
    r = client.post("/v1/account", json={"name": name, "pin": "5791", "create": True})
    assert r.status_code == 200
    j = r.json()
    return j["sid"], {"Authorization": "Bearer " + j["token"]}


def test_partner_follows_a_group_with_the_leaders_code_and_loses_it_when_ended():
    client.post("/v1/groups/sample", json={"session_id": LEADER, "country": "BD"})
    gid = client.get("/v1/groups", params={"session_id": LEADER}).json()["groups"][0]["id"]
    sid, hdr = _officer("Programme Officer Partnertest")

    # Before a code: nothing of the leader's groups.
    assert client.get("/v1/programme", params={"session_id": sid}, headers=hdr).json()["groups"] == []
    assert client.get("/v1/portal", params={"session_id": sid}, headers=hdr).json()["cases"] == []

    code = client.post(f"/v1/groups/{gid}/partners", json={"session_id": LEADER, "partner": "Legal aid, Kurigram"}).json()["code"]
    assert code.startswith("HG-") and len(code) == 12

    # Only an account can follow; a stranger cannot make a code for someone else's group.
    assert client.post("/v1/programme/join", json={"session_id": "guest-phone-0001", "code": code}).status_code == 403
    assert client.post(f"/v1/groups/{gid}/partners", json={"session_id": "someone-else-1", "partner": "x y"}).status_code == 404

    r = client.post("/v1/programme/join", json={"session_id": sid, "code": code.lower().replace("-", " ")}, headers=hdr)
    assert r.status_code == 200 and r.json()["partner"] == "Legal aid, Kurigram"
    # One use only.
    assert client.post("/v1/programme/join", json={"session_id": sid, "code": code}, headers=hdr).status_code == 404

    prog = client.get("/v1/programme", params={"session_id": sid}, headers=hdr).json()
    assert [g["id"] for g in prog["groups"]] == [gid] and prog["groups"][0]["followed"] is True
    cases = client.get("/v1/portal", params={"session_id": sid}, headers=hdr).json()["cases"]
    assert cases and all(c["group_id"] == gid and c["member"] is None for c in cases)  # no member names for partners
    # The leader still sees names in her own portal.
    assert any(c["member"] for c in client.get("/v1/portal", params={"session_id": LEADER}).json()["cases"] if c["group_id"] == gid)
    # The partner can work on the case, but cannot open the group's books.
    open_case = next(c for c in cases if c["status"] != "resolved")
    r = client.post(f"/v1/portal/cases/{open_case['id']}", json={"session_id": sid, "text": "Called the union office"}, headers=hdr)
    assert r.status_code == 200
    assert client.get(f"/v1/groups/{gid}", params={"session_id": sid}, headers=hdr).status_code == 404

    links = client.get(f"/v1/groups/{gid}/partners", params={"session_id": LEADER}).json()["partners"]
    assert [x["partner"] for x in links] == ["Legal aid, Kurigram"]
    assert client.delete(f"/v1/groups/{gid}/partners/{links[0]['id']}", params={"session_id": LEADER}).json()["partners"] == []

    assert client.get("/v1/programme", params={"session_id": sid}, headers=hdr).json()["groups"] == []
    assert client.get("/v1/portal", params={"session_id": sid}, headers=hdr).json()["cases"] == []
    r = client.post(f"/v1/portal/cases/{open_case['id']}", json={"session_id": sid, "text": "again"}, headers=hdr)
    assert r.status_code == 404


def test_deleting_the_partners_account_removes_her_links():
    leader = "partner-test-leader-02"
    client.post("/v1/groups/sample", json={"session_id": leader, "country": "KE"})
    gid = client.get("/v1/groups", params={"session_id": leader}).json()["groups"][0]["id"]
    sid, hdr = _officer("Programme Officer Leaving")
    code = client.post(f"/v1/groups/{gid}/partners", json={"session_id": leader, "partner": "Chama programme"}).json()["code"]
    assert client.post("/v1/programme/join", json={"session_id": sid, "code": code}, headers=hdr).status_code == 200
    assert len(client.get(f"/v1/groups/{gid}/partners", params={"session_id": leader}).json()["partners"]) == 1
    assert client.delete("/v1/account", headers=hdr).status_code == 200
    assert client.get(f"/v1/groups/{gid}/partners", params={"session_id": leader}).json()["partners"] == []
