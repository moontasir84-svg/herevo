"""Bugs found while using the live site on 25 Dec 2026. Each test failed before its fix."""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import answer_checks, db, groups, passport, pipeline, sms, tools
from app.main import app
from app.pipeline import handle

client = TestClient(app)
WEB = Path(__file__).resolve().parents[2] / "web"
PAGE = (WEB / "app.html").read_text(encoding="utf-8")
SID = "release-checks-0001"


def _uid(name="rel", lang="bn", cc="BD"):
    uid = db.user_id_for("test", name)
    db.upsert_user(uid, "test", cc, lang)
    return uid


def _said(**kw):
    return dict({"intent": "ADVICE", "confidence": .9, "safety": "OK", "covered": True, "answer": "ঠিক আছে।", "answer_en": "All right.",
                 "cited_ids": ["bd-farm-rice-yellowing#0"]}, **kw)


# ------------------------------------------------------------ numbers she is told to call
def test_a_garbled_helpline_is_mended_and_real_words_are_left_alone():
    known = {"16123", "109", "999", "09612119911"}
    mend = answer_checks.mend_numbers
    assert mend("কৃষি কল সেন্টার ১৬১২জ নম্বরে ফোন করুন", known) == ("কৃষি কল সেন্টার ১৬১২৩ নম্বরে ফোন করুন", [])
    assert mend("Call 1612x today", known) == ("Call 16123 today", [])
    for fine in ("৩টি ডিম", "১৬১২৩তে ফোন করুন", "৫০০টাকা জমা", "১০০জন নারী", "২০১৮সালের আইন", "Call 109 or 999.", "ফোন করুন ০৯৬১২-১১৯৯১১ নম্বরে"):
        assert mend(fine, known) == (fine, []), fine


def test_an_invented_number_to_call_is_caught_but_other_numbers_are_not():
    known = {"16123", "999", "112"}
    assert answer_checks.mend_numbers("Call the helpline on 16199 now.", known)[1] == ["16199"]
    assert answer_checks.mend_numbers("Piga simu 0800 720 999", known)[1] == ["0800720999"]
    assert answer_checks.mend_numbers("১৬২৯৯ নম্বরে ফোন করুন", known)[1] == ["16299"]
    for fine in ("You saved 1500 taka in 2026.", "Call 999 / 112 now", "The fee is 1,170 taka.", "Llame al 999."):
        assert answer_checks.mend_numbers(fine, known)[1] == [], fine


def test_the_answer_she_gets_has_the_right_helpline(fake_llm):
    fake_llm.next = _said(answer="আপনার উপজেলা কৃষি কর্মকর্তার সঙ্গে কথা বলুন বা কৃষি কল সেন্টার ১৬১২জ নম্বরে ফোন করুন।",
                              steps=["১৬১২জ নম্বরে ফোন করুন"])
    r = handle(uid=_uid(), channel="test", text="আমার ধানের পাতা হলুদ হয়ে যাচ্ছে", country="BD")
    assert "১৬১২৩" in r.reply and "১৬১২জ" not in r.reply and r.steps == ["১৬১২৩ নম্বরে ফোন করুন"]


def test_an_answer_with_an_invented_helpline_is_not_shown(fake_llm):
    fake_llm.next = _said(answer="ধান বিশেষজ্ঞের হেল্পলাইন ১৬২৯৯ নম্বরে এখনই ফোন করুন।")
    r = handle(uid=_uid(), channel="test", text="আমার ধানের পাতা হলুদ হয়ে যাচ্ছে", country="BD")
    assert "১৬২৯৯" not in r.reply and r.answered_by == "fallback" and r.citations


# ------------------------------------------------------------ her language
SW = "Unaweza kuweka akiba katika kikundi chako au benki. Usiweke pesa nyumbani kwa sababu inaweza kupotea."


@pytest.mark.parametrize("text,lang,ok", [
    (SW, "en", False), (SW, "sw", True), ("You can save in your group or with a bank near you.", "en", True),
    ("Puede ahorrar en su grupo o en un banco cerca de su casa.", "sw", False), ("ঠিক আছে। আপনার দলে জমা রাখুন, ঘরে নয়।", "bn", True),
    ("You can save in your group or with a bank near you.", "bn", False), ("FIDA Kenya, Nairobi", "sw", True)])
def test_an_answer_in_another_language_is_noticed(text, lang, ok):
    assert answer_checks.in_language(text, lang) is ok


def test_an_english_question_after_swahili_turns_gets_an_english_answer(fake_llm):
    en = "You can keep your savings in your group or in a bank near you."
    fake_llm.next = _said(answer=SW, answer_en=en, steps=["Nenda benki"], steps_en=["Go to the bank"],
                          cited_ids=[pipeline.retrieve("KE", "savings account bank")[0]["id"]])
    r = handle(uid=_uid("en1", "en", "KE"), channel="web", text="How do I open a savings account at the bank?", country="KE", ui_lang="en")
    assert r.reply == en and r.steps == ["Go to the bank"]


# ------------------------------------------------------------ steps, papers, labels
def test_numbered_steps_are_not_read_out_twice():
    a = "Your sale is saved. 1. Write it in your khata every day. 2. Show the record to a lender."
    assert answer_checks.lift_steps(a, []) == ("Your sale is saved.", ["Write it in your khata every day.", "Show the record to a lender."])
    assert answer_checks.lift_steps(a, ["Write it in your khata every day", "Show your record to a lender"])[0] == "Your sale is saved."
    for same in ("Section 5. The law protects you.", "Wait 1. day", "আইন ১৯৬১। আপনার অধিকার আছে।"):
        assert answer_checks.lift_steps(same, []) == (same, [])


def test_reporting_a_sale_does_not_write_a_paper_nobody_asked_for(fake_llm):
    sale = {"product": "ডিম", "quantity": 12, "unit": "টি", "amount": 150, "currency": "BDT"}
    doc = {"type": "income_statement", "fields": []}
    fake_llm.next = _said(intent="EARN", answer="১৫০ টাকার ডিম বিক্রি লেখা হলো।", sale=sale, document=doc)
    r = handle(uid=_uid("egg"), channel="test", text="আজ ১২টা ডিম ১৫০ টাকায় বিক্রি করলাম", country="BD")
    assert r.sale["amount"] == 150 and r.document is None
    fake_llm.next = _said(intent="EARN", answer="১৫০ টাকার ডিম বিক্রি লেখা হলো।", sale=sale, document=doc)
    r = handle(uid=_uid("egg"), channel="test", text="আজ ডিম ১৫০ টাকায় বিক্রি করলাম, ঋণের জন্য কাগজ বানিয়ে দিন", country="BD")
    assert r.document


def test_a_rice_question_labelled_rights_is_not_counted_as_a_case(fake_llm):
    fake_llm.next = _said(intent="RIGHTS", answer="ধানের পাতা হলুদ হলে নাইট্রোজেনের অভাব হতে পারে।")
    r = handle(uid=_uid("dhan"), channel="test", text="dhaner pata holud hoye jacche", country="BD")
    assert r.intent == "ADVICE" and r.gap is None and db.evidence() == []


def test_wanting_to_start_a_business_is_advice_not_a_lost_answer(fake_llm):
    cid = pipeline.retrieve("KE", "biashara mkopo akiba")[0]["id"]
    ans = "Anza kidogo, andika kila unachouza, na weka akiba ya biashara kando."
    fake_llm.next = _said(intent="EARN", answer=ans, cited_ids=[cid])
    r = handle(uid=_uid("biz", "sw", "KE"), channel="test", text="Nataka kuanza biashara ya mboga", country="KE")
    assert r.intent == "ADVICE" and r.reply == ans and r.sale is None


def test_a_new_short_question_is_not_answered_with_the_last_topic():
    """Without the AI, "How do I do a namjari?" after a rice question got the rice answer again."""
    uid = _uid("two")
    first = handle(uid=uid, channel="test", text="আমার ধানের পাতা হলুদ হয়ে যাচ্ছে", country="BD")
    second = handle(uid=uid, channel="test", text="নামজারি কীভাবে করব?", country="BD")
    assert first.citations[0].id.startswith("bd-farm-rice") and not second.citations[0].id.startswith("bd-farm")


def test_unpaid_wages_in_kenya_are_practised_with_the_employer():
    steps = tools._clean_steps([{"tool": "rehearse", "title": "Practise", "scenario": "ke_home"}], "KE", "My employer has not paid me for two months")
    assert steps[0]["scenario"] == "ke_wages"
    steps = tools._clean_steps([{"tool": "rehearse", "title": "Practise", "scenario": "ke_home"}], "KE", "My brother-in-law wants the land")
    assert steps[0]["scenario"] == "ke_home"


def test_spanish_from_the_server_is_always_usted():
    from app import health, khata
    texts = [pipeline.APP_GUIDE["es"][0], *pipeline.APP_GUIDE["es"][1], health.FALLBACK["es"], pipeline.HELPER_UNCONFIRMED["es"], khata.CALL["es"]]
    for x in texts:
        assert not re.search(r"\b(tú|te|tu|tus|puedes|quieres|necesitas|estás|toca|prueba|abre|cuéntame|pregúntame|contacta)\b", x, re.I), x


# ------------------------------------------------------------ helplines and codes
def test_helplines_have_names_in_her_language():
    for cc, lang in (("BD", "bn"), ("KE", "sw")):
        for c in client.get("/v1/contacts/" + cc).json()["contacts"]:
            assert c["names"].get(lang), (cc, c["id"])
    names = [x["name"] for x in client.get("/v1/health/KE?lang=sw").json()["helplines"]]
    assert "Polisi: dharura" in names


def test_a_group_leader_never_sees_a_members_code_but_can_stop_it():
    gid = groups.create_group(SID, "Kodom", ["Asha", "Mita"], "Bogura", "BD", "en", 50)
    asha = groups.members(gid)[0]
    client.post(f"/v1/groups/{gid}/members/{asha['id']}/phone", json={"session_id": SID, "phone": "01711133355"})
    client.post("/v1/passport/share", json={"session_id": SID, "holder": "member", "group_id": gid, "member_id": asha["id"]})
    code = sms.outbox_for("01711133355")[0]["body"].split("code is ")[1][:12]
    page = client.get("/v1/passport", params={"session_id": SID})
    assert code not in page.text
    row = page.json()["shares"][0]
    assert row["token"] is None and row["member"] == "Asha" and row["active"]
    assert client.delete(f"/v1/passport/share/{row['ref']}", params={"session_id": "someone-else-0001"}).status_code == 404
    assert client.delete(f"/v1/passport/share/{row['ref']}", params={"session_id": SID}).json() == {"ok": True}
    assert not client.get("/v1/passport", params={"session_id": SID}).json()["shares"][0]["active"]
    passport._q("DELETE FROM passport_shares WHERE owner = %s", (SID,))


# ------------------------------------------------------------ the page
def test_shared_styles_are_not_inside_a_phone_only_rule():
    """The passport, evidence, witness and partner pages had no styles above 479 px: icons filled the screen."""
    css = PAGE[PAGE.index("<style"):PAGE.index("</style>")]
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    depth, block, inside = 0, "", {}
    for m in re.finditer(r"([^{}]*)([{}])", css):
        head = m.group(1).strip()
        if m.group(2) == "{":
            if depth == 0:
                block = head
            for sel in (".ppcard", ".ppring", ".tbtn", ".cfcard", ".wqr", ".hlbanner", ".ptcols", ".codebox"):
                if head == sel:
                    inside.setdefault(sel, []).append(block if block.startswith("@") else "")
            depth += 1
        else:
            depth -= 1
    assert depth == 0
    for sel in (".ppcard", ".ppring", ".tbtn", ".cfcard", ".wqr", ".hlbanner", ".ptcols", ".codebox"):
        assert "" in inside.get(sel, []), sel


def test_the_map_label_is_styled_and_cleared_and_no_code_leaves_for_a_cdn():
    assert ".jvm-tooltip{position:absolute" in PAGE and "clearMapTips();" in PAGE.split("function route(){")[1][:600]
    assert "cdnjs.cloudflare.com" not in PAGE and "npm/jsvectormap" not in PAGE
    for f in set(re.findall(r"'(/lib/[^']+)'", PAGE)):
        assert (WEB / f.lstrip("/")).is_file(), f


def test_a_call_link_dials_one_number():
    """Kenya's "999 / 112" was joined into tel:999112."""
    body = PAGE.split("const telNum = ")[1].split("\n")[0]
    assert "split(" in body and "c.phone.split(' ')" not in PAGE


def test_every_page_shows_the_prices_from_the_one_price_table():
    """The programme page said "[price to be set]" while the partner page already sold at Tk 25 and Tk 60."""
    from app.pricing import PRICES
    block = PAGE.split("const BIZ_PRICES = ")[1].split("plans:")[0]
    for cc, p in PRICES.items():
        assert re.search(rf"{cc}:\{{check:{p['check']}, woman_month:{p['woman_month']}\}}", block), cc
    assert "price to be set" not in PAGE


def test_spanish_question_marks_and_little_words_do_not_search():
    from app.text import query_terms
    assert query_terms("¿Es normal que la regla duela tanto?") == ["normal", "regla", "duela", "tanto"]
    assert query_terms("¡Je, akiba yangu iko wapi?") == ["akiba", "iko"]
