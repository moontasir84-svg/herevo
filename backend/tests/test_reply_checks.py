"""One wrong optional extra in a model reply must not throw away a good answer; the safety-critical parts stay strict."""
import pytest

from app.llm import ValidationError, parse

GOOD = {"intent": "ADVICE", "confidence": 0.9, "safety": "OK", "covered": True,
        "answer": "Save a small amount at every meeting.", "answer_en": "Save a small amount at every meeting.",
        "cited_ids": ["p1", "made-up"]}


def test_a_wrong_sale_or_extra_is_dropped_not_fatal():
    r = parse(dict(GOOD, sale={"amount": 0, "currency": "BDT"}, inheritance={"deceased": "husband", "complete": True,
              "land_amount": 0}, document={"type": "not_a_paper"}, steps=[f"step {i}" for i in range(11)],
              confidence=90), {"p1"})
    assert r.sale is None and r.inheritance is None and r.document is None
    assert len(r.steps) == 6 and r.confidence == 0.9 and r.cited_ids == ["p1"]


def test_missing_english_copy_and_null_lists_are_tolerated():
    r = parse(dict(GOOD, answer_en="", cited_ids=None, steps=None, for_helper=None), {"p1"})
    assert r.answer_en == GOOD["answer"] and r.cited_ids == [] and r.steps == [] and r.for_helper is False


def test_a_valid_sale_is_kept():
    r = parse(dict(GOOD, intent="EARN", sale={"product": "eggs", "amount": 120, "currency": "BDT"}), {"p1"})
    assert r.sale and r.sale.amount == 120


@pytest.mark.parametrize("bad", [{"intent": "SOMETHING"}, {"safety": "MAYBE"}, {"answer": ""}, {"covered": None}])
def test_safety_critical_fields_stay_strict(bad):
    with pytest.raises(ValidationError):
        parse(dict(GOOD, **bad), {"p1"})


def test_escalate_still_forces_safety_intent():
    assert parse(dict(GOOD, safety="ESCALATE"), {"p1"}).intent == "SAFETY"
