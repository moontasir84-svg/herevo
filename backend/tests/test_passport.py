"""Credit passport: explainable score, her code, the metered lender check, the signature, the proof dividend."""
import datetime as dt

from fastapi.testclient import TestClient

from app import localtime, db, groups, khata, proofs, sms
from app.main import app

client = TestClient(app)
SID = "passport-test-session-01"


def _reset():
    with db.pool().connection() as conn:
        for t in ("witness_requests", "proofs", "circle", "passport_shares", "passport_checks"):
            conn.execute(f"DELETE FROM {t} WHERE owner = %s", (SID,))
        conn.execute("DELETE FROM khata WHERE owner = %s", (SID,))
        conn.execute("DELETE FROM groups WHERE owner = %s", (SID,))
        conn.execute("DELETE FROM partners WHERE name LIKE 'Test %%'")


def _month(n: int) -> str:
    d = localtime.today("BD").replace(day=10)
    for _ in range(n):
        d = (d.replace(day=1) - dt.timedelta(days=1)).replace(day=10)
    return d.isoformat()


def _lender(kind="lender"):
    r = client.post("/v1/partners", json={"name": f"Test {kind} MFI", "kind": kind, "country": "BD"})
    assert r.status_code == 200, r.text
    return r.json()


def test_her_passport_is_explained_shared_checked_signed_and_pays_her_group():
    _reset()
    gid = groups.create_group(SID, "Shapla", ["Rina", "Nasrin"], "Rangpur", "BD", "en", 50)
    first = None
    for n in range(5, -1, -1):  # six months of saving, one repayment
        e = khata.add(SID, {"kind": "saving", "title": "Saved in the group", "amount": 100, "happened_on": _month(n)}, "en")
        first = first or e
    khata.add(SID, {"kind": "loan", "title": "Loan from the group", "amount": 2000, "happened_on": _month(4)}, "en")
    for n in (3, 2, 1):
        khata.add(SID, {"kind": "repayment", "title": "Instalment", "amount": 200, "happened_on": _month(n)}, "en")

    p0 = client.get("/v1/passport", params={"session_id": SID}).json()
    f0 = {x["k"]: x for x in p0["factors"]}
    assert f0["confirmed"]["points"] == 0 and p0["raise"] == "confirmed"
    assert f0["regular"]["points"] == 20 and f0["intact"]["points"] == 5
    assert all(x["why"] for x in p0["factors"]) and p0["band"] in ("good", "building", "strong", "starting")

    # a neighbour confirms one saving from her own phone: the confirmed factor moves
    person = proofs.add_person(SID, "Joba", "01711122233", "neighbour")
    proofs.ask(SID, "khata", str(first["seq"]), [person["id"]], "Rina", "en")
    code = sms.outbox_for("01711122233")[0]["body"].split("YES ")[1][:4]
    assert proofs.answer_text("01711122233", "YES " + code)["status"] == "yes"
    p1 = client.get("/v1/passport", params={"session_id": SID}).json()
    assert {x["k"]: x for x in p1["factors"]}["confirmed"]["points"] > 0 and p1["score"] > p0["score"]
    assert p1["facts"]["confirmed_records"] == 1

    # she gives a code; a lender checks it with its API key
    share = client.post("/v1/passport/share", json={"session_id": SID, "partner": "Test branch"}).json()
    assert share["token"].startswith("CP-") and share["dividend_gid"] == gid
    lender = _lender()
    assert lender["api_key"].startswith("hk_") and "api_key" not in client.get(
        "/v1/partners/me", headers={"X-Api-Key": lender["api_key"]}).json()["partner"]
    assert client.get(f"/v1/lender/passport/{share['token']}").status_code == 401
    assert client.get(f"/v1/lender/passport/{share['token']}", headers={"X-Api-Key": _lender("ngo")["api_key"]}).status_code == 403
    fund_before = groups.board(groups.group_row(SID, gid))["totals"]["fund"]
    r = client.get(f"/v1/lender/passport/{share['token']}", headers={"X-Api-Key": lender["api_key"]})
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["passport"]["score"] == p1["score"] and got["passport"]["checked_by"] == "Test lender MFI"
    assert "Joba" not in r.text and "Rina" not in r.text and "01711122233" not in r.text  # no names, no numbers
    assert got["billing"] == {"fee": 0, "currency": "BDT", "dividend_to_her_group": 15}  # pilot: free, dividend still paid
    v = client.post("/v1/passport/verify", json={"passport": got["passport"], "signature": got["signature"]}).json()
    assert v["valid"] is True
    forged = {**got["passport"], "score": 99}
    assert client.post("/v1/passport/verify", json={"passport": forged, "signature": got["signature"]}).json()["valid"] is False

    # the dividend is in her group's fund, she sees who checked, and the lender's usage counts it
    assert groups.board(groups.group_row(SID, gid))["totals"]["fund"] == fund_before + 15
    mine = client.get("/v1/passport", params={"session_id": SID}).json()
    assert mine["shares"][0]["checks"][0]["by"] == "Test lender MFI" and mine["dividends"]["by_currency"]["BDT"] == 15
    use = client.get("/v1/partners/me", headers={"X-Api-Key": lender["api_key"]}).json()
    assert use["checks"] == 1 and use["dividends_to_groups"] == 15 and use["pilot_checks_left"] == 49

    # she cancels: the code stops working
    assert client.delete(f"/v1/passport/share/{share['token']}", params={"session_id": SID}).status_code == 200
    assert client.get(f"/v1/lender/passport/{share['token']}", headers={"X-Api-Key": lender["api_key"]}).status_code == 410


def test_member_passport_from_the_group_book():
    _reset()
    gid = groups.create_group(SID, "Kodom", ["Asha", "Mita"], "Bogura", "BD", "en", 50)
    g = groups.group_row(SID, gid)
    asha, mita = groups.members(gid)
    for i in range(3):
        m = groups.start_meeting(gid, dt.date.today() - dt.timedelta(days=7 * (2 - i)))
        groups.add_event(gid, m["id"], "saving", asha["id"], 50, None, "hand")
        if i < 2:
            groups.add_event(gid, m["id"], "saving", mita["id"], 50, None, "hand")
        groups.close_meeting(g)
    pa = client.get(f"/v1/groups/{gid}/members/{asha['id']}/passport", params={"session_id": SID}).json()
    pm = client.get(f"/v1/groups/{gid}/members/{mita['id']}/passport", params={"session_id": SID}).json()
    assert pa["holder"] == "member" and pa["facts"]["meetings_saved_at"] == 3 and pm["facts"]["meetings_saved_at"] == 2
    assert pa["facts"]["saved_total"] == 150 and pa["facts"]["currency"] == "BDT"
    body = {"session_id": SID, "holder": "member", "group_id": gid, "member_id": asha["id"]}
    assert client.post("/v1/passport/share", json=body).status_code == 404  # no phone yet: nowhere to send her code
    client.post(f"/v1/groups/{gid}/members/{asha['id']}/phone", json={"session_id": SID, "phone": "01711133344"})
    share = client.post("/v1/passport/share", json=body).json()
    assert share["token"] is None and share["sent_to_her_phone"]  # the leader never sees it
    text = sms.outbox_for("01711133344")[0]["body"]
    share["token"] = text.split("code is ")[1][:12]
    lender = _lender()
    got = client.get(f"/v1/lender/passport/{share['token']}", headers={"Authorization": "Bearer " + lender["api_key"]}).json()
    assert got["passport"]["holder"] == "member" and "Asha" not in str(got)
    assert client.get("/v1/pricing").json()["dividend_share"] == 0.25


def test_ngo_programme_and_invoices():
    _reset()
    ngo = _lender("ngo")
    gid = groups.create_group(SID, "Joba", ["Asha", "Mita", "Lily"], "Rangpur", "BD", "en", 50)
    assert client.post(f"/v1/groups/{gid}/programme", json={"session_id": SID, "code": "pt_nope"}).status_code == 404
    assert client.post(f"/v1/groups/{gid}/programme", json={"session_id": SID, "code": ngo["id"]}).json()["partner"] == "Test ngo MFI"
    asha, mita, _ = groups.members(gid)
    m = groups.start_meeting(gid)
    groups.add_event(gid, m["id"], "saving", asha["id"], 50, None, "hand")
    groups.add_event(gid, m["id"], "saving", mita["id"], 50, None, "hand")
    use = client.get("/v1/partners/me", headers={"X-Api-Key": ngo["api_key"]}).json()
    assert use["programme"]["groups"] == 1 and use["programme"]["active_women"] == 2 and use["programme"]["saved"] == 100
    inv = client.get("/v1/partners/me/invoice", headers={"X-Api-Key": ngo["api_key"]}).json()
    assert inv["lines"][0]["qty"] == 2 and inv["total"] == 0 and inv["lines"][0]["note"] == "free in the pilot"
    lender = _lender()
    inv2 = client.get("/v1/partners/me/invoice", headers={"X-Api-Key": lender["api_key"]}).json()
    assert inv2["lines"][0]["what"] == "Passport checks" and inv2["women_pay"] == 0
