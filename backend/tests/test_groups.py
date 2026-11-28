"""HerEvo Circle: the meeting fills the group's books; plain code checks every number the AI reads."""
from fastapi.testclient import TestClient

from app import db, groups, llm
from app.main import app

client = TestClient(app)
SID = "circle-test-0001"
NAMES = ["Salma", "Rina", "Nasrin", "Joba", "Shefali", "Morjina"]


class MeetLLM:
    """Plays the AI: returns whatever events the test sets for the next stretch of the meeting."""
    model = "fake"
    hears_audio = True

    def __init__(self):
        self.next = []
        self.calls = []

    def generate(self, system, parts, tool, schema, seconds=25, temperature=0.4):
        self.calls.append({"system": system, "parts": parts})
        out = {"events": self.next, "heard": "ঠিক যা বলা হলো" if "image" in parts[0] else ""}
        self.next = []
        return out


def _make(fake=None, lang="en", country="BD", weekly=50, opening=10000):
    if fake is not None:
        llm.set_llm(fake)
    r = client.post("/v1/groups", json={"session_id": SID, "name": "Charpara Nari Samity", "place": "Holokhana",
                                        "country": country, "lang": lang, "weekly_saving": weekly,
                                        "opening_fund": opening, "members": NAMES})
    assert r.status_code == 200, r.text
    return r.json()


def _heard(gid, text=None, audio=None):
    r = client.post(f"/v1/groups/{gid}/heard", json={"session_id": SID, "text": text, "audio": audio})
    assert r.status_code == 200, r.text
    return r.json()


def test_meeting_fills_the_books_and_checks_every_number():
    fake = MeetLLM()
    try:
        b = _make(fake)
        gid = b["group"]["id"]
        assert [m["name"] for m in b["members"]] == NAMES

        fake.next = [{"type": "absent", "members": ["Morjina"]},
                     {"type": "saving", "members": ["Rina"], "amount": 50},
                     {"type": "saving", "members": ["Nasrin"], "amount": 0},          # amount not said: the weekly saving
                     {"type": "saving", "members": ["Rina"], "amount": 50},           # said twice: counted once
                     {"type": "saving", "members": ["Fatema"], "amount": 50},         # not a member: dropped
                     {"type": "repayment", "members": ["Nasrin"], "amount": 200}]
        out = _heard(gid, "Morjina is absent. Rina 50. Nasrin pays her saving and 200 instalment.")
        b = out["board"]
        assert b["today"] == {"present": 5, "total": 6, "saved": 100, "repaid": 200, "lent": 0}
        assert b["totals"]["fund"] == 10000 + 100 + 200
        st = {m["name"]: m["status"] for m in b["members"]}
        assert st["Rina"] == "paid" and st["Morjina"] == "absent" and st["Salma"] == "wait"
        fake.next = [{"type": "loan_request", "members": ["Shefali"], "amount": 5000, "purpose": "cow"}]
        out = _heard(gid, "Shefali asks 5000 for a cow")
        # the AI is told who has paid already, so "the others paid" can be resolved
        assert "paid: Rina, Nasrin" in fake.calls[-1]["system"] and "(Salma, Joba, Shefali)" in fake.calls[-1]["system"]
        assert out["results"][0]["fund_ok"] is True
        fake.next = [{"type": "loan_decision", "members": [], "approved": True, "votes_for": 5, "votes_against": 0}]
        out = _heard(gid, "everyone agrees")
        r = out["results"][0]
        assert r["kind"] == "loan_out" and r["amount"] == 5000 and r["instalment"] == 525 and r["instalments"] == 10
        assert out["board"]["totals"]["fund"] == 10300 - 5000
        assert out["board"]["totals"]["lent_out"] == 5250 - 200 or out["board"]["totals"]["lent_out"] == 5250

        fake.next = [{"type": "loan_request", "members": ["Joba"], "amount": 900000}]
        _heard(gid, "Joba wants 900000")
        fake.next = [{"type": "loan_decision", "members": ["Joba"], "approved": True}]
        r = _heard(gid, "yes")["results"][0]
        assert r["ok"] is False and r["why"] == "fund"  # a loan bigger than the fund is never written down

        fake.next = [{"type": "problem", "members": ["Joba"], "kind": "land",
                      "detail": "Since her husband died, her brother-in-law wants her off the land."},
                     {"type": "bribe", "members": [], "place": "union_parishad", "detail": "500 extra for a birth certificate"}]
        out = _heard(gid, "Joba's land; the union office wants 500 extra")
        kinds = {c["kind"] for c in out["board"]["cases"]}
        assert kinds == {"land", "bribe"}
        land = next(c for c in out["board"]["cases"] if c["kind"] == "land")
        assert land["member"] == "Joba" and land["plan"]["steps"] and land["status"] == "rights"
        with db.pool().connection() as conn:
            assert conn.execute("SELECT count(*) AS n FROM radar").fetchone()["n"] == 1  # anonymous warning map

        closed = client.post(f"/v1/groups/{gid}/close", json={"session_id": SID}).json()
        s = closed["summary"]
        assert "5 of 6 came today" in s and "Tk 100 saved and Tk 200 repaid" in s and "Tk 5,300" in s
        assert "Shefali's loan of Tk 5,000 was approved: Tk 525 a week for 10 weeks" in s
        assert "Joba's land problem" in s and "warning map" in s
        assert closed["board"]["meeting"]["status"] == "closed"
    finally:
        llm.set_llm(None)


def test_bangla_summary_and_voice_recording():
    fake = MeetLLM()
    try:
        gid = _make(fake, lang="bn")["group"]["id"]
        fake.next = [{"type": "saving", "members": ["Rina", "Salma"], "amount": 50}]
        out = _heard(gid, audio="UklGRgAAAAA=")
        assert out["heard"] == "ঠিক যা বলা হলো" and out["board"]["today"]["saved"] == 100
        assert "image" in fake.calls[-1]["parts"][0]  # the recording itself went to the AI: one fast step
        s = client.post(f"/v1/groups/{gid}/close", json={"session_id": SID}).json()["summary"]
        assert "আজ ৬ জনের মধ্যে ৬ জন এসেছেন" in s and "১০০ টাকা সঞ্চয়" in s and "১০,১০০ টাকা" in s
    finally:
        llm.set_llm(None)


def test_without_ai_simple_lines_still_work_and_champion_can_tap_and_undo():
    llm.set_llm(None)
    b = _make(None)
    gid = b["group"]["id"]
    out = _heard(gid, "Rina saving 50 taka")
    assert out["source"] == "rules" and out["board"]["today"]["saved"] == 50
    rina = next(m for m in out["board"]["members"] if m["name"] == "Rina")
    salma = next(m for m in out["board"]["members"] if m["name"] == "Salma")
    b = client.post(f"/v1/groups/{gid}/events", json={"session_id": SID, "kind": "saving", "member_id": salma["id"]}).json()
    assert b["today"]["saved"] == 100
    b = client.post(f"/v1/groups/{gid}/events", json={"session_id": SID, "kind": "absent", "member_id": salma["id"]}).json()
    assert b["today"]["saved"] == 50 and {m["name"]: m["status"] for m in b["members"]}["Salma"] == "absent"
    eid = next(e["id"] for e in b["events"] if e["member_id"] == rina["id"])
    b = client.delete(f"/v1/groups/{gid}/events/{eid}", params={"session_id": SID}).json()
    assert b["today"]["saved"] == 0


def test_groups_are_private_to_their_owner():
    gid = _make(None)["group"]["id"]
    assert client.get(f"/v1/groups/{gid}", params={"session_id": "someone-else-01"}).status_code == 404
    assert client.get("/v1/groups", params={"session_id": "someone-else-01"}).json()["groups"] == []
    assert client.get("/v1/groups", params={"session_id": "acct-abc"}).status_code == 401  # an account needs its login


def test_sample_groups_fill_the_programme_view_without_names():
    r = client.post("/v1/groups/sample", json={"session_id": SID, "country": "BD"}).json()
    assert len(r["created"]) == 3
    assert client.post("/v1/groups/sample", json={"session_id": SID, "country": "BD"}).json()["created"] == []  # once
    p = client.get("/v1/programme", params={"session_id": SID}).json()
    assert p["kpis"]["groups"] == 3 and p["kpis"]["members"] == 38
    states = {g["name"]: g["credit"] for g in p["groups"]}
    assert states["চরপাড়া নারী সমিতি"] == "ready" and states["পাঁচগাছি নারী দল"] == "visit"
    assert p["pipeline"][0]["stage"] == "open" and p["pipeline"][0]["n"] >= p["pipeline"][-1]["n"]
    assert p["offices"] and "Salma" not in str(p) and "সালমা" not in str(p)  # numbers only, no member names
    with db.pool().connection() as conn:
        assert conn.execute("SELECT count(*) AS n FROM radar").fetchone()["n"] == 0  # made-up data stays off the map
    g = next(x for x in p["groups"] if x["credit"] == "ready")
    b = client.get(f"/v1/groups/{g['id']}", params={"session_id": SID}).json()
    assert b["credit"]["shareable"] is True and b["credit"]["weeks"] >= 26


def test_violence_case_is_never_named_aloud():
    fake = MeetLLM()
    try:
        gid = _make(fake)["group"]["id"]
        fake.next = [{"type": "problem", "members": ["Nasrin"], "kind": "violence", "detail": "Her husband beats her."}]
        b = _heard(gid, "Nasrin: my husband beats me")["board"]
        assert any(c["kind"] == "violence" for c in b["cases"])  # the case exists for her and the champion
        s = client.post(f"/v1/groups/{gid}/close", json={"session_id": SID}).json()["summary"]
        assert "Nasrin" not in s and "safety" not in s
    finally:
        llm.set_llm(None)


def test_meeting_schema_has_no_empty_enum_values():
    def walk(x):
        if isinstance(x, dict):
            assert "" not in x.get("enum", []), x  # Gemini refuses an empty enum value
            for v in x.values():
                walk(v)
    walk(groups.MEET_SCHEMA)


def test_rules_reading_knows_the_speaker():
    mems = [{"id": 1, "name": "Salma"}, {"id": 2, "name": "Rina"}, {"id": 3, "name": "Shefali"}]
    assert groups.rules_events("Salma: let's start. Shefali has not come today, she is absent.", mems, 50) == [
        {"type": "absent", "members": ["Shefali"], "said": " let's start. Shefali has not come today, she is absent."}]
    assert groups.rules_events("Rina: here is my saving, 50.", mems, 50)[0]["members"] == ["Rina"]


def test_money_formats():
    assert groups.money(116800, "BD", "en") == "Tk 1,16,800"
    assert groups.money(116800, "BD", "bn") == "১,১৬,৮০০ টাকা"
    assert groups.money(412000, "KE", "sw") == "KSh 412,000"
    assert groups.money(1500, "MX", "es") == "$1,500"
