"""Regressions for explicit currency, jurisdiction, and grounded output."""
import pytest
from fastapi.testclient import TestClient

from app import db, khata
from app.main import app
from app.money import stated_money
from app.pipeline import handle

client = TestClient(app)
SID = "readiness-fixture"


def test_chat_and_home_serve_the_same_app_shell():
    home = client.get("/")
    chat = client.get("/chat?lang=es")
    assert chat.status_code == home.status_code == 200
    assert chat.headers["content-type"].startswith("text/html")
    assert chat.content == home.content


@pytest.mark.parametrize(("text", "expected"), [
    ("আজ সমিতিতে ১০০ টাকা জমা দিলাম", (100, "BDT")),
    ("aj somitite 100taka joma dilam", (100, "BDT")),
    ("Nimeweka KES 100.25 leo", (100.25, "KES")),
    ("Ahorré 1.200,50 pesos hoy", (1200.5, "MXN")),
    ("I saved BDT 100 and MXN 100", None),
    ("Hearing on 2026-12-11", None),
    ("I paid -100 MXN", None),
])
def test_stated_amount_and_currency(text, expected):
    assert stated_money(text) == expected


def test_khata_and_credit_proof_preserve_each_currency():
    for amount, currency in [(100, "BDT"), (200.25, "KES"), (300, "MXN")]:
        response = client.post("/v1/khata", json={"session_id": SID, "country": "BD", "entries": [
            {"title": "Fixture deposit", "kind": "saving", "amount": amount, "currency": currency},
        ]})
        assert response.status_code == 200 and response.json()["sealed"][0]["currency"] == currency
    expected = {"n": 3, "currency": None, "total": None, "amounts": {"BDT": 100, "KES": 200.25, "MXN": 300}}
    assert khata.totals(SID)["by_kind"]["saving"] == expected
    grant = khata.give_consent(SID, "Fixture partner", "credit")
    assert khata.proof(grant["token"])["by_kind"]["saving"] == expected
    assert khata.revoke(SID, grant["token"])
    assert not khata.proof(grant["token"])["active"]


def test_legal_and_programme_proof_exclude_free_text_and_amounts():
    khata.add(SID, {"title": "Fixture private name", "said": "Private words", "kind": "office_fee", "amount": 1200})
    for purpose in ("legal", "programme"):
        grant = khata.give_consent(SID, "Fixture partner", purpose)
        result = khata.proof(grant["token"])
        assert result["by_kind"]["office_fee"] == {"n": 1}
        assert "Fixture private name" not in str(result) and "Private words" not in str(result)


def test_web_followup_does_not_import_another_countrys_model_context(fake_llm, recorder):
    uid = db.user_id_for("web", SID)
    db.upsert_user(uid, "web", "KE", "en")
    handle(uid=uid, channel="web", text="My land inheritance case is in Bangladesh", country="KE", law_country="BD")
    r = handle(uid=uid, channel="web", text="Mi expareja no paga la pensión de mis hijos", country="KE", law_country="MX")
    assert fake_llm.calls[-1]["history"] == []
    assert r.law_country == "MX"
    assert r.citations and all(c.id.startswith("mx-") and c.source_url for c in r.citations)


def test_model_cannot_invent_a_legal_source_or_record_an_advice_question(fake_llm, recorder):
    uid = db.user_id_for("web", SID)
    db.upsert_user(uid, "web", "MX", "es")
    fake_llm.next = {"intent": "RIGHTS", "confidence": 1, "safety": "OK", "covered": True,
                     "answer": "Unsubstantiated information", "answer_en": "Unsubstantiated information",
                     "cited_ids": ["bd-made-up#0"]}
    r = handle(uid=uid, channel="web", text="Mi expareja no paga la pensión", country="MX")
    assert r.answered_by == "fallback" and not r.citations and "Unsubstantiated" not in r.reply
    fake_llm.next = {"intent": "EARN", "confidence": 1, "safety": "OK", "covered": True,
                     "answer": "Recorded a sale", "answer_en": "Recorded a sale", "cited_ids": [],
                     "sale": {"amount": 100, "currency": "MXN"}}
    r = handle(uid=uid, channel="web", text="¿Cómo puedo vender arroz a 100 pesos?", country="MX")
    assert r.intent != "EARN" and not db.ledger(uid)
