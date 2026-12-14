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


def test_a_sale_without_a_currency_word_is_still_recorded_in_her_currency(fake_llm, recorder):
    from app.money import sale_backed
    uid = db.user_id_for("web", "s-sale-plain-01")
    db.upsert_user(uid, "web", "BD", "bn")
    for text in ("আজ ৩০০ তে চাল বিক্রি করেছি", "I sold 5 kg rice for 300"):
        fake_llm.next = {"intent": "EARN", "confidence": 0.9, "safety": "OK", "covered": True, "answer": "লিখে রাখলাম।",
                         "answer_en": "Recorded.", "cited_ids": [],
                         "sale": {"product": "rice", "quantity": None, "unit": None, "amount": 300, "currency": "BDT"}}
        r = handle(uid=uid, channel="web", text=text, country="BD")
        assert r.intent == "EARN" and r.sale["amount"] == 300 and "not available" not in r.reply_en, text
    # an amount she never said, or another country's currency, is still refused
    assert not sale_backed(350, "BDT", "আজ ৩০০ তে চাল বিক্রি করেছি", "BDT")
    assert not sale_backed(300, "KES", "I sold rice for 300", "BDT")
    assert not sale_backed(300, "BDT", "I sold rice for 300 pesos", "BDT")


def test_questions_about_herevo_itself_get_herevo_s_own_answer(fake_llm, recorder):
    uid = db.user_id_for("web", "s-about-herevo-01")
    db.upsert_user(uid, "web", "BD", "en")
    r = handle(uid=uid, channel="web", text="What is HerEvo?", country="BD")
    assert r.answered_by == "rule" and r.reply.startswith("HerEvo is a free helper for women")
    assert "I can help you with" in r.reply  # then the topics for her country
    r = handle(uid=uid, channel="web", text="HerEvo কী?", country="BD", ui_lang="bn")
    assert r.reply.startswith("HerEvo নারীদের জন্য") and r.reply_en.startswith("HerEvo is a free helper")
    assert handle(uid=uid, channel="web", text="Is HerEvo free?", country="BD").reply.startswith("Yes. HerEvo is free")
    assert "proof code" in handle(uid=uid, channel="web", text="Who can see my khata?", country="BD").reply
    assert handle(uid=uid, channel="web", text="¿Qué es HerEvo?", country="MX", ui_lang="es").reply.startswith("HerEvo es")
    # an ordinary question that mentions paying still goes to the real answer, not to this text
    fake_llm.next = {"intent": "RIGHTS", "confidence": 0.9, "safety": "OK", "covered": True, "answer": "Fees vary.",
                     "answer_en": "Fees vary.", "cited_ids": []}
    r = handle(uid=uid, channel="web", text="Do I have to pay to register land?", country="BD")
    assert not r.reply.startswith("Yes. HerEvo is free")
