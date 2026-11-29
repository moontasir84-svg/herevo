"""The Journey Engine, the expert portal and the command center."""
from fastapi.testclient import TestClient

from app import llm
from app.main import app

client = TestClient(app)
SID = "journey-test-0001"


class GoalLLM:
    model = "fake"
    hears_audio = True

    def __init__(self, out):
        self.out = out
        self.calls = []

    def generate(self, system, parts, tool, schema, seconds=25, temperature=0.4):
        self.calls.append(system)
        return self.out


def test_goal_from_her_words_becomes_staged_steps_through_tools():
    fake = GoalLLM({"title": "Start a small egg business", "kind": "business", "ask": "How many hens do you have?",
                    "steps": [{"stage": "earn", "title": "Write down each sale", "tool": "money"},
                              {"stage": "discover", "title": "Tell me your skills and time", "tool": "chat"},
                              {"stage": "plan", "title": "Work out costs with your own prices", "tool": "business"},
                              {"stage": "learn", "title": "Learn how to price eggs", "tool": "learn", "lesson": "price"},
                              {"stage": "act", "title": "See your share", "tool": "share"},
                              {"stage": "grow", "title": "Made-up tool", "tool": "rocket"}]})
    llm.set_llm(fake)
    try:
        g = client.post("/v1/goals", json={"session_id": SID, "text": "I have 5,000 taka and want to start a business from home",
                                           "lang": "en", "country": "KE"}).json()
    finally:
        llm.set_llm(None)
    assert g["title"] == "Start a small egg business" and g["ask"] == "How many hens do you have?"
    assert [s["stage"] for s in g["steps"]] == ["discover", "plan", "learn", "earn", "grow"]  # sorted; Kenya: no share
    assert g["steps"][-1]["tool"] == "chat" and g["steps"][2]["lesson"] == "price"
    assert "Never invent prices" in fake.calls[0]
    g = client.post(f"/v1/goals/{g['id']}/step", json={"session_id": SID, "index": 0}).json()
    assert g["progress"] == 20 and g["next"] == 1 and g["stage"] == "plan"
    assert client.get("/v1/goals", params={"session_id": SID}).json()["goals"][0]["id"] == g["id"]
    assert client.get("/v1/goals", params={"session_id": "someone-else-1"}).json()["goals"] == []


def test_goal_without_ai_uses_a_saved_path_and_puts_danger_first():
    llm.set_llm(None)
    g = client.post("/v1/goals", json={"session_id": SID, "text": "আমি ডিমের ব্যবসা করতে চাই", "lang": "bn", "country": "BD"}).json()
    assert g["kind"] == "business" and g["source"] == "saved" and g["steps"][0]["stage"] == "discover"
    assert any(s["tool"] == "business" for s in g["steps"])
    g = client.post("/v1/goals", json={"session_id": SID, "text": "He will kill me, I want to save money to leave",
                                       "lang": "en", "country": "BD"}).json()
    assert g["steps"][0]["tool"] == "call"


def test_portal_and_command_center():
    client.post("/v1/groups/sample", json={"session_id": SID, "country": "BD"})
    p = client.get("/v1/portal", params={"session_id": SID}).json()
    assert p["kpis"]["open"] > 0 and p["cases"][0]["group"]
    land = next(c for c in p["cases"] if c["kind"] == "land" and c["status"] != "resolved")
    assert land["assigned"] and land["notes"]
    p = client.post(f"/v1/portal/cases/{land['id']}", json={"session_id": SID, "text": "Hearing booked", "next_date": "2026-12-15",
                                                              "assigned": "FIDA lawyer", "status": "office"}).json()
    c = next(x for x in p["cases"] if x["id"] == land["id"])
    assert c["next_date"] == "2026-12-15" and c["assigned"] == "FIDA lawyer" and c["status"] == "office" and c["notes"][-1]["text"] == "Hearing booked"
    assert client.get("/v1/portal", params={"session_id": "someone-else-1"}).json()["cases"] == []
    cc = client.get("/v1/command").json()
    assert {p["country"] for p in cc["packs"]} == {"BD", "KE", "MX"} and cc["circle"]["sample_groups"] == 3
    assert cc["circle"]["groups"] == 0 and "Salma" not in str(cc)


def test_activity_log_keeps_tool_and_time_only():
    from app import db
    llm.set_llm(None)
    client.post("/v1/goals", json={"session_id": SID, "text": "I want to save money", "lang": "en", "country": "BD"})
    client.post("/v1/counter", json={"session_id": SID, "place": "land_office", "lang": "en", "heard": "Pay me five thousand"})
    a = client.get("/v1/activity").json()
    tools = [r["tool"] for r in a["recent"]]
    assert tools[:2] == ["counter", "goal"] and a["recent"][1]["lang"] == "en" and a["recent"][0]["ms"] >= 0
    assert "save money" not in str(a) and "five thousand" not in str(a)
