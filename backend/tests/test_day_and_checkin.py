"""My day, the health check-in, and the fixes from the final test (witness names, birth registration, no network)."""
import datetime as dt

import httpx
import pytest
from fastapi.testclient import TestClient

from app import checkin, day, khata, localtime
from app.main import app

client = TestClient(app)
SID = "app-test-day-0001"


# ---------------------------------------------------------------- the person she names is the one asked to confirm
@pytest.mark.parametrize("said,lang,who", [
    ("I saved 100 taka today, Joba saw it", "en", "Joba"),
    ("আজ সমিতিতে ১০০ টাকা জমা দিলাম, জবা দেখেছে।", "bn", "জবা"),
    ("রিনা আপার সামনে ৫০০ টাকা দিলাম", "bn", "রিনা"),
    ("I saved 500 taka, Rina saw it", "en", "Rina"),
    ("Nimeweka akiba shilingi 200 leo, Amina aliona", "sw", "Amina"),
    ("Hoy ahorré 200 pesos, Lupe lo vio", "es", "Lupe"),
])
def test_named_witness_is_found(said, lang, who):
    p = khata.proposal(said, lang, {"sw": "KE", "es": "MX"}.get(lang, "BD"))
    assert p["entries"] and p["entries"][0]["person"] == who


@pytest.mark.parametrize("said", ["I saved 100 taka today", "I saw it myself", "আমি দেখেছি, ১০০ টাকা জমা", "আমার সামনে টাকা দিলাম",
                                  "I saved 200 with BRAC", "Today I saved 50"])
def test_no_witness_is_invented(said):
    assert khata.witness_named(said) == ""


def test_a_name_cut_short_is_made_whole():
    assert khata.full_name("Rin", "I saved 500 taka, Rina saw it") == "Rina"
    assert khata.full_name("", "anything") == ""


def test_witness_typed_on_the_check_sheet_is_kept():
    r = client.post("/v1/khata", json={"session_id": SID, "lang": "en", "country": "BD", "entries": [
        {"kind": "saving", "title": "Saved at the group", "amount": 100, "currency": "BDT", "person": "Joba", "happened_on": str(dt.date.today())}]})
    assert r.status_code == 200
    got = client.get("/v1/khata", params={"session_id": SID}).json()["entries"]
    assert got[0]["person"] == "Joba"


# ---------------------------------------------------------------- birth registration is in the Bangladesh pack
def test_birth_registration_is_answered_from_the_pack():
    from app import packs
    pack = packs.load_pack("BD")
    e = next(x for x in pack["entries"] if x["id"] == "bd-rights-birth-registration")
    assert "45 days" in e["text"] and "25 taka" in e["text"] and e["local"]["bn"]["text"]
    from app import retrieval
    hits = retrieval.retrieve("BD", "How do I register my baby's birth? Is there a fee?", 3)
    assert hits[0]["id"].startswith("bd-rights-birth-registration")
    hits = retrieval.retrieve("BD", "জন্ম নিবন্ধন করতে কত টাকা লাগে?", 3)
    assert hits[0]["id"].startswith("bd-rights-birth-registration")


# ---------------------------------------------------------------- tests never reach the internet
def test_network_is_off_in_tests():
    with pytest.raises(httpx.ConnectError):
        httpx.get("https://example.com")


# ---------------------------------------------------------------- My day
@pytest.mark.parametrize("said,kind,time,ahead", [
    ("remind me to pay the school fee at 5", "task", "17:00", 0),
    ("call mum tomorrow morning at 9", "task", "09:00", 1),
    ("drink water every day", "habit", None, None),
    ("take iron tablet every morning at 8", "medicine", "08:00", None),
    ("বিকাল ৫টায় স্কুলের বেতন দিতে হবে", "task", "17:00", 0),
    ("আগামীকাল সকাল ১০টায় ব্যাংকে যেতে হবে", "task", "10:00", 1),
    ("প্রতিদিন রাতে ৯টায় ওষুধ খাওয়া", "medicine", "21:00", None),
    ("Nikumbushe kulipa karo kesho saa 3 asubuhi", "task", "09:00", 1),
    ("Recuérdame llamar al doctor mañana a las 10", "task", "10:00", 1),
    ("buy rice", "task", None, None),
])
def test_day_reads_day_time_and_repeats(said, kind, time, ahead):
    [x] = day.rules_understand(said, "BD")
    assert (x["kind"], x["time"], x["days_ahead"]) == (kind, time, ahead)
    assert not x["title"].lower().startswith("remind me")


def test_day_splits_a_list():
    got = day.rules_understand("buy rice\ncall Rina\nfinish the report by 6 pm", "BD")
    assert [g["title"] for g in got] == ["Buy rice", "Call Rina", "Finish the report"] and got[2]["time"] == "18:00"


def test_day_flow_end_to_end():
    p = client.post("/v1/day/understand", json={"session_id": SID, "text": "remind me to pay the school fee at 5", "lang": "en", "country": "BD"}).json()
    assert p["items"][0]["due_on"] == localtime.today("BD").isoformat() and p["items"][0]["time"] == "17:00"
    assert client.get("/v1/day", params={"session_id": SID}).json()["summary"]["left"] == 0  # nothing kept before she says yes
    items = p["items"] + [{"kind": "habit", "title": "Drink water"}, {"kind": "medicine", "title": "Iron tablet", "time": "08:00"},
                          {"kind": "task", "title": "Visit the bank", "due_on": (localtime.today("BD") + dt.timedelta(days=2)).isoformat()}]
    saved = client.post("/v1/day/items", json={"session_id": SID, "items": items, "lang": "en", "country": "BD"}).json()["saved"]
    assert len(saved) == 4
    v = client.get("/v1/day", params={"session_id": SID, "country": "BD"}).json()
    assert len(v["now"]) == 1 and len(v["habits"]) == 1 and len(v["medicines"]) == 1 and len(v["later"]) == 1
    assert [i["time"] for i in v["plan"]] == ["08:00", "17:00"]
    fee = v["now"][0]["id"]
    water = v["habits"][0]["id"]
    assert client.post(f"/v1/day/items/{fee}/done", json={"session_id": SID, "country": "BD"}).json()["done"] is True
    w = client.post(f"/v1/day/items/{water}/done", json={"session_id": SID, "country": "BD"}).json()
    assert w["done"] is True and w["streak"] == 1 and w["week"][-1] is True
    v = client.get("/v1/day", params={"session_id": SID, "country": "BD"}).json()
    assert v["summary"]["done"] == 2 and len(v["done"]) == 1
    assert client.post(f"/v1/day/items/{water}/done", json={"session_id": SID, "done": False, "country": "BD"}).json()["done"] is False
    assert client.delete(f"/v1/day/items/{fee}", params={"session_id": SID}).status_code == 200
    assert client.delete(f"/v1/day/items/{fee}", params={"session_id": SID}).status_code == 404


def test_day_items_belong_to_her():
    saved = client.post("/v1/day/items", json={"session_id": SID, "items": [{"title": "Mine"}]}).json()["saved"]
    other = "app-someone-else-01"
    assert client.post(f"/v1/day/items/{saved[0]['id']}/done", json={"session_id": other}).status_code == 404
    assert client.delete(f"/v1/day/items/{saved[0]['id']}", params={"session_id": other}).status_code == 404
    assert client.get("/v1/day", params={"session_id": other}).json()["all"] == []


def test_day_refuses_bad_input():
    assert client.post("/v1/day/items", json={"session_id": SID, "items": [{"title": "x", "time": "25:00"}]}).status_code == 422
    assert client.post("/v1/day/items", json={"session_id": SID, "items": [{"title": "x", "kind": "party"}]}).status_code == 422
    assert client.post("/v1/day/items", json={"session_id": SID, "items": []}).status_code == 422


def test_habit_streak_counts_days_in_a_row():
    today = dt.date(2026, 12, 26)
    r = {"id": 1, "kind": "habit", "title": "Walk", "due_on": None, "due_time": None, "done_at": None,
         "marks": ["2026-12-23", "2026-12-24", "2026-12-25"]}
    assert day._row(r, today)["streak"] == 3 and day._row(r, today)["done"] is False
    r["marks"].append("2026-12-26")
    assert day._row(r, today)["streak"] == 4


# ---------------------------------------------------------------- health check-in
def _ck(**kw):
    return client.post("/v1/checkin", json={"session_id": SID, "country": "BD", **kw})


def test_checkin_saves_and_replaces_today():
    assert _ck(sleep_h=7, water=6, mood="good").status_code == 200
    v = _ck(sleep_h=8, water=8, mood="great").json()
    assert v["checkin"]["sleep_h"] == 8 and v["days"] == 1 and v["checkin"]["mood"] == "great"
    assert any(c["kind"] == "emergency" and c["phone"] == "999" for c in v["contacts"])


@pytest.mark.parametrize("kw,key,level", [
    ({"bp_sys": 185, "bp_dia": 100}, "bp_crisis", "urgent"),
    ({"bp_sys": 150, "bp_dia": 95}, "bp_high", "see"),
    ({"bp_sys": 145, "bp_dia": 92, "pregnant": True}, "bp_preg", "urgent"),
    ({"bp_sys": 85, "bp_dia": 55, "symptoms": ["dizzy"]}, "bp_low", "see"),
    ({"bp_sys": 118, "bp_dia": 76}, "bp_ok", "tip"),
    ({"symptoms": ["chest_pain"]}, "u_chest_pain", "urgent"),
    ({"symptoms": ["breathing"]}, "u_breathing", "urgent"),
    ({"symptoms": ["severe_headache", "blurred_vision"]}, "u_head_vision", "urgent"),
    ({"symptoms": ["swelling"], "pregnant": True}, "p_swelling", "urgent"),
    ({"symptoms": ["fever"], "pregnant": True}, "p_fever", "urgent"),
    ({"symptoms": ["fever"]}, "fever", "tip"),
    ({"symptoms": ["pain_urine"]}, "pain_urine", "see"),
    ({"water": 2}, "water_low", "tip"),
    ({"mood": "very_low"}, "mood_today", "tip"),
])
def test_checkin_advice(kw, key, level):
    adv = _ck(**kw).json()["advice"]
    assert any(a["key"] == key and a["level"] == level and a["source"] for a in adv), adv
    assert adv == sorted(adv, key=lambda a: {"urgent": 0, "see": 1, "tip": 2}[a["level"]])


def test_checkin_normal_day_has_nothing_urgent():
    adv = _ck(sleep_h=7.5, water=7, mood="good", bp_sys=116, bp_dia=74).json()["advice"]
    assert not [a for a in adv if a["level"] != "tip"]


def _past(owner, days_ago, **kw):
    from app import db
    with db.pool().connection() as conn:
        conn.execute("INSERT INTO health_checkins (owner, day, sleep_h, water, mood, bp_sys, bp_dia, symptoms) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                     (owner, localtime.today("BD") - dt.timedelta(days=days_ago), kw.get("sleep_h"), kw.get("water"), kw.get("mood"),
                      kw.get("bp_sys"), kw.get("bp_dia"), kw.get("symptoms", [])))


def test_checkin_looks_at_the_last_two_weeks():
    for d in (1, 2):
        _past(SID, d, symptoms=["fever"], sleep_h=4, mood="low", bp_sys=150, bp_dia=95)
    _past(SID, 13, symptoms=["cough"], mood="low")
    for d in (3, 4, 5):
        _past(SID, d, mood="low", sleep_h=5)
    keys = {a["key"]: a for a in _ck(symptoms=["fever", "cough"], sleep_h=5, mood="low", bp_sys=148, bp_dia=92).json()["advice"]}
    assert keys["fever_days"]["level"] == "see" and keys["fever_days"]["n"] == 3
    assert keys["cough_weeks"]["level"] == "see"
    assert keys["bp_high_again"]["level"] == "see"
    assert keys["mood_weeks"]["level"] == "see"
    assert keys["sleep_short"]["level"] == "tip"


def test_checkin_refuses_bad_input_and_keeps_no_half_reading():
    assert _ck(symptoms=["made_up"]).status_code == 422
    assert _ck(mood="ecstatic").status_code == 422
    assert _ck(bp_sys=300, bp_dia=90).status_code == 422
    v = _ck(bp_sys=120).json()
    assert v["checkin"]["bp_sys"] is None


def test_checkin_is_hers_alone_and_goes_with_her_account():
    _ck(mood="good", symptoms=["tired"])
    assert client.get("/v1/checkin", params={"session_id": "app-someone-else-01"}).json()["checkin"] is None
    client.post("/v1/day/items", json={"session_id": SID, "items": [{"title": "Mine"}]})
    from app import db
    out = db.erase_owner(SID)
    assert out["health_checkins"] == 1 and out["day_items"] == 1
    assert client.get("/v1/checkin", params={"session_id": SID}).json()["days"] == 0


def test_every_rule_names_its_source():
    assert set(checkin.RULE_SOURCES) >= {"bp_crisis", "bp_high", "bp_preg", "urgent", "pregnancy", "mood_weeks"}
    assert all(len(v) > 20 for v in checkin.RULE_SOURCES.values())
