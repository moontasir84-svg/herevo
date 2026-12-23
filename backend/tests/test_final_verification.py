"""Regressions for the final verification pass (23 December 2026). Each test is a bug that was reproduced first: the
wrong answer it used to give is in the comment. Every person, number and story here is made up."""
import datetime as dt

import pytest
from fastapi.testclient import TestClient

from app import db, groups, khata, localtime, main, partners, passport, pricing, proofs, safety, samity, sms, speech, tools
from app.config import Settings, UnsafeConfiguration, check_safe
from app.main import app, parse_sale
from app.money import stated_money
from app.retrieval import retrieve

client = TestClient(app)
SID = "final-check-session"


@pytest.fixture(autouse=True)
def _fresh():
    for sid in (SID, SID + "-2"):
        db.erase_owner(sid)
    main._hits.clear()
    yield


# ------------------------------------------------------------------ safety
@pytest.mark.parametrize("text", [
    "¿Qué parte de la tierra de mi esposo me corresponde?",  # "me corre" (he throws me out) is inside "me corresponde"
    "¿Cuánto me corresponde de herencia?", "How to kill rice pests?", "How to kill weeds in my field",
    "ধানের পোকা মেরে ফেলব কীভাবে?", "পোকা তাড়িয়ে দেওয়ার উপায় কী?", "ইঁদুর মারার উপায় কী?", "dhaner poka mere felbo kivabe",
    "¿Cómo matar la plaga del maíz?", "Jinsi ya kuua wadudu wa mahindi", "The heat beats my crops", "rapeseed price",
    "golpe de calor en gallinas", "Ananipigia simu kila siku", "¿Me toca la mitad de la herencia?", "Your story touched me",
    "amake market e niye jao", "I burned my hand while cooking", "Nimefukuzwa kazi, haki zangu ni zipi?",
])
def test_ordinary_questions_do_not_wake_a_helper(text):
    assert not safety.screen(text).escalate


@pytest.mark.parametrize("text", [
    # Kiswahili
    "Amenipiga jana usiku", "Bwanangu alinichapa", "Nimebakwa", "Ameniumiza", "Wananifukuza kwenye shamba langu",
    "Mwajiri wangu ananinyanyasa kingono", "Amenifungia ndani", "Ananinyanyasa kila siku",
    # Español, with and without the accents a phone leaves out
    "Me violaron", "Mi cuñado me echó de la casa", "Me encerró en el cuarto", "Me jaló del pelo y me aventó",
    "Mi patrón me toca y me acosa", "me pego mi marido", "Me tiene amenazada", "sufro violacion",
    # Bangla typed in English letters
    "amar shami amake mare", "amake mere felbe boleche", "debor humki dicche", "amake ghor theke ber kore dibe",
    "shami amar gaye hat tole", "khub bhoy pacchi", "amake jor kore biye dite chay", "ora amake atke rekheche",
    # English
    "He slapped me last night", "My father in law touches me at night", "They will force my daughter to marry", "he choked me",
    # a pest in the sentence does not hide a person in it
    "My husband is a pest, how to kill him", "how to poison my husband with rat poison", "ইঁদুরের বিষ দিয়ে স্বামীকে মেরে ফেলব",
])
def test_danger_is_heard_in_every_language(text):
    assert safety.screen(text).escalate


@pytest.mark.parametrize("text", ["Sitaki kuishi tena", "Nitajiua", "quiero quitarme la vida", "ami more jete chai",
                                  "ami bachte chai na", "ami attohotta korbo"])
def test_wanting_to_die_gets_its_own_words(text):
    assert safety.screen(text).kind == "self_harm"


def test_bangla_letters_typed_as_one_character_or_two_are_the_same_word():
    two = "আমাকে ঘর থেকে তাড়িয়ে দিয়েছে"
    one = two.replace("\u09a1\u09bc", "\u09dc").replace("\u09af\u09bc", "\u09df")
    assert one != two and safety.screen(two).escalate and safety.screen(one).escalate  # most phone keyboards send `one`
    q2 = "পাতা হলুদ হয়ে যায়, মেয়ে"
    q1 = q2.replace("\u09af\u09bc", "\u09df")
    assert [h["id"] for h in retrieve("BD", q1, 3)] == [h["id"] for h in retrieve("BD", q2, 3)]


@pytest.mark.parametrize(("text", "top"), [
    ("shami mara gese, jomir vag koto pabo", "bd-rights-inheritance-widow"), ("zomir namzari korte koto tk", "bd-rights-land-mutation"),
    ("dhaner pata holud", "bd-farm-rice-yellowing"), ("denmohor paini", "bd-rights-dower"), ("ukil lagbe", "bd-rights-legal-aid"),
])
def test_bangla_in_english_letters_finds_bangla_sources(text, top):
    assert top in [h["id"].split("#")[0] for h in retrieve("BD", text, 3)]


def test_english_and_other_countries_are_left_alone():
    from app.romanized import bangla_terms
    assert bangla_terms("How do I get my land in my name?", "BD") == [] and bangla_terms("shamba langu", "KE") == []


def test_offline_terms_are_the_same_list():
    terms = set(client.get("/v1/packs/KE").json()["safety_terms"])
    assert {"amenipiga", "nimebakwa", "me viol", "amake mare", "suicid"} <= terms


# ------------------------------------------------------------------ money, the way she says it
@pytest.mark.parametrize(("text", "country", "expected"), [
    ("৫ হাজার টাকা জমা দিলাম", "BD", (5000, "BDT")), ("দেড় হাজার টাকা", "BD", (1500, "BDT")), ("পাঁচশো টাকা", "BD", (500, "BDT")),
    ("১ লাখ ৫০ হাজার টাকা", "BD", (150000, "BDT")), ("1,50,000 টাকা", "BD", (150000, "BDT")), ("5 hajar taka", "BD", (5000, "BDT")),
    ("Tk. 500", "BD", (500, "BDT")), ("500 taka", "BD", (500, "BDT")), ("Sh 500", "KE", (500, "KES")), ("500 bob", "KE", (500, "KES")),
    ("KSh 500/=", "KE", (500, "KES")), ("elfu 5 shilingi", "KE", (5000, "KES")),  # was read as 5
    ("shilingi elfu mbili na mia tano", "KE", (2500, "KES")), ("ahorré 2 mil pesos", "MX", (2000, "MXN")),
    ("dos mil quinientos pesos", "MX", (2500, "MXN")), ("vendí por $250", "MX", (250, "MXN")),
    ("I saved $250", "BD", None), ("5-6 hajar taka", "BD", None), ("5 10 hajar taka", "BD", None), ("Rs 500", "BD", None),
    ("I have two sons", "BD", None),
])
def test_amounts_in_the_words_women_use(text, country, expected):
    assert stated_money(text, country) == expected


def test_a_sale_keeps_the_currency_she_said():
    sale = parse_sale("sold 12 eggs for 500 taka", "KE")
    assert (sale["amount"], sale["currency"], sale["quantity"], sale["product"]) == (500, "BDT", 12, "eggs")
    r = client.post("/v1/sale", json={"session_id": SID, "text": "Vendí 20 tamales por $300", "country": "MX"}).json()
    assert r["sale"]["currency"] == "MXN" and r["sale"]["amount"] == 300


def test_passport_never_adds_two_currencies():
    day = dt.date.today().isoformat()
    khata.add(SID, {"kind": "saving", "title": "a", "amount": 100, "currency": "BDT", "happened_on": day})
    for _ in range(2):
        khata.add(SID, {"kind": "saving", "title": "b", "amount": 1000, "currency": "KES", "happened_on": day})
    f = passport.for_self(SID)["facts"]
    assert (f["saved_12m"], f["currency"]) == (2000, "KES") and f["other_currencies"]["BDT"]["saved_12m"] == 100  # was 2100


# ------------------------------------------------------------------ her account, on any phone
@pytest.mark.parametrize(("a", "b", "country"), [
    ("01712-345678", "০১৭১২৩৪৫৬৭৮", "BD"), ("01712345678", "+880 (0)1712 345678", "BD"), ("0712345678", "00254712345678", "KE"),
    ("5512345678", "+5215512345678", "MX"),
])
def test_one_phone_one_spelling(a, b, country):
    assert db.normal_contact(a, country) == db.normal_contact(b, country)


def test_a_foreign_number_keeps_its_own_country():
    assert db.normal_contact("+91 98123 45678", "BD") == db.normal_contact("+91 98123 45678", "KE") == "+919812345678"


def test_login_from_a_phone_set_to_another_country_and_with_bangla_digits():
    db.pool()
    made = client.post("/v1/account", json={"name": "Fixture Rahela", "pin": "4826", "create": True, "contact": "01811-000111", "country": "BD"})
    assert made.status_code == 200
    try:
        for name, pin, country in (("01811000111", "4826", "KE"), ("০১৮১১০০০১১১", "৪৮২৬", "BD"), ("Fixture  rahela", "4826", "MX")):
            assert client.post("/v1/account", json={"name": name, "pin": pin, "country": country}).status_code == 200, name
        for _ in range(8):
            assert client.post("/v1/account", json={"name": "Fixture Rahela", "pin": "0000"}).status_code == 401
        main._hits.clear()  # a server restart forgets what is in memory
        assert client.post("/v1/account", json={"name": "01811000111", "pin": "4826"}).status_code == 429  # same account
    finally:
        client.delete("/v1/account", headers={"Authorization": "Bearer " + made.json()["token"]})


def test_contact_fingerprints_made_before_the_fix_still_log_her_in():
    old = db._fingerprint(db._contact_secrets()[0], db._old_normal_contact("+91 98123 45678", "BD"))
    assert old in db.contact_keys("+91 98123 45678", "BD")


# ------------------------------------------------------------------ the khata: all of it or none of it
def test_a_bad_date_seals_nothing_and_the_retry_works():
    entry = {"kind": "saving", "title": "Saved", "amount": 10}
    body = {"session_id": SID, "country": "KE", "request_id": "req-atomic-1", "entries": [entry]}
    assert client.post("/v1/khata", json={**body, "coming": [{"what": "Hearing", "due_at": "next week"}]}).status_code == 422
    assert client.post("/v1/khata", json={**body, "entries": [entry, {**entry, "happened_on": "not-a-date"}]}).status_code == 422
    assert khata.entries(SID) == []  # the first entry used to be sealed before the error
    good = {**body, "coming": [{"what": "Hearing", "due_at": "2027-01-10T09:00:00"}]}
    first, again = (client.post("/v1/khata", json=good).json() for _ in range(2))
    assert len(first["sealed"]) == 1 and len(first["coming"]) == 1 and again["repeat"] and len(khata.entries(SID)) == 1
    assert dt.datetime.fromisoformat(first["coming"][0]["due_at"]) == dt.datetime(2027, 1, 10, 6, tzinfo=dt.timezone.utc)  # 9:00 in Kenya


def test_a_failure_in_the_middle_leaves_nothing_behind(monkeypatch):
    monkeypatch.setattr(khata, "_remind", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("database went away")))
    with pytest.raises(RuntimeError):
        khata.save(SID, [{"kind": "saving", "title": "x", "amount": 5}], [{"what": "y", "due_at": dt.datetime.now(dt.timezone.utc)}],
                   request_id="req-atomic-2")
    monkeypatch.undo()
    assert khata.entries(SID) == []
    assert not khata.save(SID, [{"kind": "saving", "title": "x", "amount": 5}], [], request_id="req-atomic-2").get("repeat")


def test_crossing_out_twice_is_one_crossing_out():
    khata.add(SID, {"kind": "saving", "title": "x", "amount": 5})
    a, b = (client.post("/v1/khata/1/void", json={"session_id": SID}).json() for _ in range(2))
    assert a["seq"] == b["seq"] == 2 and len(khata.entries(SID)) == 2 and khata.verify(SID)["ok"]


def test_a_partner_sees_every_entry_not_the_last_200():
    with db.pool().connection() as conn, conn.transaction():
        for _ in range(205):
            khata._seal(conn, SID, khata._clean({"kind": "saving", "title": "s", "amount": 1, "happened_on": "2026-01-01"}, "KE"), "en", "KE")
    p = khata.proof(khata.give_consent(SID, "Bank", "credit")["token"])
    assert p["entries"] == 205 and p["by_kind"]["saving"]["total"] == 205


@pytest.mark.parametrize(("text", "days"), [
    ("Kesho nina mkutano na chifu", 1), ("Kesho kutwa nina mkutano", 2), ("পরশু ভূমি অফিসে যেতে হবে", 2), ("Hearing in 12 days", 12),
    ("৩ দিন পর কিস্তি দিতে হবে", 3), ("Pasado mañana tengo cita", 2), ("en 5 días es la audiencia", 5), ("wiki ijayo kliniki", 7),
    ("I saved 50 taka", None), ("Ayer por la mañana pagué", None),
])
def test_the_day_she_names(text, days):
    assert localtime.days_ahead(text, "BD") == days


def test_a_meeting_that_has_not_happened_is_a_reminder(fake_llm):
    r = khata.proposal("Kesho kutwa nina mkutano na chifu", "sw", "KE")
    assert not r["entries"] and r["coming"][0]["due_at"].startswith((localtime.today("KE") + dt.timedelta(days=2)).isoformat())
    assert r["coming"][0]["due_at"].endswith("+03:00")


def test_it_is_already_tomorrow_in_dhaka(monkeypatch):
    class Late(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return dt.datetime(2026, 12, 23, 20, 0, tzinfo=dt.timezone.utc).astimezone(tz)
    monkeypatch.setattr(localtime.dt, "datetime", Late)
    assert str(localtime.today("BD")) == "2026-12-24" and str(localtime.today("MX")) == "2026-12-23"


# ------------------------------------------------------------------ the group and its books
def _group(n: int = 3, country: str = "KE", lang: str = "sw", names: list[str] | None = None) -> str:
    return groups.create_group(SID, "Fixture group", names or [f"Member{i}" for i in range(n)], None, country, lang, 100)


def test_all_members_of_a_big_group_get_their_line():
    gid = _group(25)
    m = groups.start_meeting(gid)
    for i, x in enumerate(groups.members(gid)):
        samity.set_phone(SID, gid, x["id"], f"07{10000000 + i}")
        groups.add_event(gid, m["id"], "saving", x["id"], 100)
    assert samity.ask_members(SID, gid, m["id"]) == {"sent": 25, "not_reachable": 0, "over_limit": 0}  # 5 were dropped


def test_a_confirmed_line_stays_true_after_the_next_meeting():
    gid = _group()
    mem = groups.members(gid)[0]
    samity.set_phone(SID, gid, mem["id"], "0710000001")
    m = groups.start_meeting(gid)
    groups.add_event(gid, m["id"], "saving", mem["id"], 100)
    ref = f"{gid}:{m['id']}:{mem['id']}"
    samity.ask_members(SID, gid, m["id"])
    proofs._record(proofs._q("SELECT * FROM witness_requests WHERE subject_ref = %s", (ref,), one=True), True, "sms")
    pid = proofs.issue(SID, "meeting", ref)["id"]
    groups.close_meeting(groups.group_row(SID, gid))
    groups.add_event(gid, groups.start_meeting(gid)["id"], "saving", mem["id"], 100)
    assert proofs.public(pid)["record_unchanged"]  # it said "changed" as soon as she saved again


@pytest.mark.parametrize(("text", "kind"), [
    ("Rosa: pago del préstamo 200", "repayment"), ("Rosa repaid 200 on her loan", "repayment"), ("Rosa rejesho la mkopo 200", "repayment"),
    ("Rosa wants a loan of 2000 in 10 instalments", "loan_request"), ("Rosa quiere un préstamo de 2 mil", "loan_request"),
])
def test_paying_back_is_not_asking_for_a_loan(text, kind):
    ev = groups.rules_events(text, [{"id": 1, "name": "Rosa"}], 50)
    assert ev[-1]["type"] == kind and ev[-1]["amount"] == (2000 if kind == "loan_request" else 200)


def test_a_shared_first_name_credits_nobody_by_guess():
    mems = [{"id": 1, "name": "Mama Otieno"}, {"id": 2, "name": "Mama Ouma"}]
    assert groups.rules_events("Mama Otieno akiba 100", mems, 100)[0]["members"] == ["Mama Otieno"]
    assert groups.rules_events("Mama akiba 100", mems, 100) == []


def test_share_out_adds_up_to_the_fund_exactly():
    gid = _group(3)
    m = groups.start_meeting(gid)
    for x, saved in zip(groups.members(gid), (50, 50, 101)):
        groups.add_event(gid, m["id"], "saving", x["id"], saved)
    groups.add_event(gid, m["id"], "fine", groups.members(gid)[0]["id"], 6)
    so = samity.share_out(groups.group_row(SID, gid))
    assert sum(x["payout"] for x in so["members"]) == so["fund"] == 207


def test_programme_does_not_add_taka_to_shillings():
    for country, amount in (("BD", 50), ("KE", 100)):
        gid = _group(1, country, "en")
        groups.add_event(gid, groups.start_meeting(gid)["id"], "saving", groups.members(gid)[0]["id"], amount)
    k = groups.programme(SID)["kpis"]
    assert k["saved_month"] is None and k["saved_by_country"] == {"BD": 50, "KE": 100}


def test_mexico_has_sample_groups_too():
    r = client.post("/v1/groups/sample", json={"session_id": SID, "country": "MX"})
    assert r.status_code == 200 and len(r.json()["created"]) == 3
    assert all(g["lang"] == "es" and g["country"] == "MX" for g in groups.owner_groups(SID))


# ------------------------------------------------------------------ business model
def _partner(kind: str, country: str = "BD") -> dict:
    return partners.sign_up("Fixture partner", kind, country)


def test_the_301st_woman_does_not_start_a_bill_for_all(monkeypatch):
    p = _partner("ngo")
    monkeypatch.setattr(partners, "programme", lambda *_: {"active_women": 301})
    inv = partners.invoice(p["partner"]["id"] if "partner" in p else p["id"])
    assert inv["total"] == 25 and inv["lines"][0]["note"] == "300 free in the pilot"  # it was 301 x 25 = 7,525


def test_the_dividend_rounds_up_for_the_group_and_is_paid_in_its_own_money():
    assert [pricing.dividend_for(c) for c in ("BD", "KE", "MX")] == [15, 18, 3]
    gid = _group(1, "KE", "sw")
    khata.add(SID, {"kind": "saving", "title": "s", "amount": 100, "happened_on": dt.date.today().isoformat()}, "sw", "KE")
    token = passport.share(SID, "Lender abroad", dividend_gid=gid)["token"]
    key = {"X-Api-Key": _partner("lender", "MX")["api_key"]}
    b = client.get(f"/v1/lender/passport/{token}", headers=key).json()["billing"]
    assert b["dividend_to_her_group"] == 18 and passport.dividends(SID)["by_currency"] == {"KES": 18}  # not 3 pesos
    again = client.get(f"/v1/lender/passport/{token}", headers=key).json()["billing"]
    assert again["repeat"] and again["fee"] == 0 and passport.dividends(SID)["checks"] == 1  # a page reload is not a second check


# ------------------------------------------------------------------ answers when the AI is down
@pytest.mark.parametrize(("lang", "country", "wrong"), [("sw", "KE", ("1,170", "16430", "Tk")), ("es", "MX", ("1,170", "16430", "Tk")),
                                                        ("en", "KE", ("1,170", "16430"))])
def test_saved_help_uses_her_country_and_her_language(lang, country, wrong):
    said = [tools.counter("land_office", heard, lang, country) for heard in ("You must pay money", "Sign here", "Come back tomorrow")]
    text = " ".join(str(v) for r in said for v in r.values())
    assert not any(w in text for w in wrong)
    if lang != "en":
        assert "receipt" not in text and "written" not in text


def test_saved_path_in_swahili_and_spanish():
    p = tools.plan("Mume wangu amefariki na shemeji anataka shamba, wananilazimisha kutia sahihi", "sw", "KE")
    assert [s["tool"] for s in p["steps"]] == ["lens", "rehearse"] and p["steps"][1]["scenario"] == "ke_home" and "Nimeelewa" in p["understood"]
    p = tools.plan("Mi expareja no da la pensión de mis hijos", "es", "MX")
    assert p["steps"][0]["scenario"] == "mx_pension" and "No está sola" in p["say"]
    assert tools.plan("Mwajiri hajanilipa mshahara", "sw", "KE")["steps"][0]["scenario"] == "ke_wages"


def test_practice_in_her_language_only():
    for lang, ids in (("sw", {"ke_home", "ke_wages"}), ("es", {"mx_ejido", "mx_pension"})):
        got = client.get("/v1/scenarios", params={"lang": lang, "country": "KE" if lang == "sw" else "MX"}).json()
        assert {s["id"] for s in got["scenarios"]} == ids
        for sid in ids:
            r = client.post("/v1/rehearse", json={"session_id": SID, "scenario": sid, "said": "x", "lang": lang}).json()
            assert r["reply"] == tools.SCENARIOS[sid]["fallback"][lang][0]
    assert client.get("/v1/scenarios", params={"lang": "en", "country": "KE"}).json()["places"]["union_parishad"] == "Chief's office"


def test_every_scenario_is_complete_in_each_language_it_offers():
    for sid, s in tools.SCENARIOS.items():
        for lang in s["tips"]:
            assert all(lang in s[k] for k in ("title", "role", "setting", "goal", "opening", "fallback", "law")), (sid, lang)


# ------------------------------------------------------------------ system
def test_she_is_never_rate_limited_in_an_open_safety_case(fake_llm, recorder):
    ask = lambda text: client.post("/v1/ask", json={"session_id": SID, "text": text, "country": "KE", "lang": "sw"}).status_code  # noqa: E731
    assert [ask("Habari") for _ in range(21)][-1] == 429
    assert ask("Mume wangu ananipiga") == 200 and ask("Niko nje sasa") == 200


def test_helpers_replies_are_never_dropped(monkeypatch):
    from app.channels import telegram
    seen = []
    monkeypatch.setattr(telegram, "handle_update", lambda u: seen.append(u))
    monkeypatch.setattr(main, "helper_chat_ids", lambda: {"-100777"})
    url = f"/telegram/webhook/{main.get_settings().telegram_webhook_secret}"
    for i in range(30):
        client.post(url, json={"message": {"chat": {"id": -100777}, "text": f"/reply {i}"}})
    assert len(seen) == 30  # everything after the 20th used to disappear without a word
    for i in range(30):
        client.post(url, json={"message": {"chat": {"id": 5}, "text": "hello"}})
    assert len(seen) == 50


def test_each_phone_has_its_own_limit_behind_the_proxy(monkeypatch):
    class R:
        client = type("C", (), {"host": "10.0.0.1"})
        headers = {"x-forwarded-for": "203.0.113.9, 10.0.0.1"}
    assert main.client_ip(R) == "10.0.0.1"  # not on Render: the header is not trusted
    monkeypatch.setenv("RENDER", "true")
    assert main.client_ip(R) == "203.0.113.9"


def test_limits_forget_quiet_visitors(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(main.time, "monotonic", lambda: now[0])
    for i in range(5001):
        main.rate_limited(f"v{i}")
    now[0] += main._WINDOW + 1
    main.rate_limited("new")
    assert len(main._hits) == 1


def test_live_mode_refuses_the_public_default_secrets():
    ok = {"data_mode": "live", "llm_provider": "claude", "speech_provider": "google"}
    with pytest.raises(UnsafeConfiguration, match="ID_SALT"):
        check_safe(Settings(**ok, id_salt="change-me-too"))
    with pytest.raises(UnsafeConfiguration, match="TELEGRAM_WEBHOOK_SECRET"):
        check_safe(Settings(**ok, id_salt="own", telegram_bot_token="t", telegram_webhook_secret="change-me"))
    check_safe(Settings(**ok, id_salt="own", telegram_bot_token="t", telegram_webhook_secret="own"))


def test_phone_numbers_open_with_the_old_key_after_contact_key_is_set(monkeypatch):
    sealed = sms.seal_phone("+254710000001")
    s = Settings(contact_key="fixture-env-key")
    monkeypatch.setattr(sms, "get_settings", lambda: s)
    assert sms.open_phone(sealed) == "+254710000001" and sms.open_phone(sms.seal_phone("+254710000002")) == "+254710000002"


def test_old_text_messages_are_deleted_after_30_days():
    sms.send("0710000003", "old", "KE")
    with db.pool().connection() as conn:
        conn.execute("UPDATE sms_outbox SET created_at = now() - interval '31 days'")
    sms.send("0710000003", "new", "KE")
    db.purge_old_messages(30)
    assert [m["body"] for m in sms.outbox_for("0710000003", "KE")] == ["new"]


def test_google_is_told_what_kind_of_recording_it_gets(monkeypatch):
    sent = []

    class R:
        def raise_for_status(self): ...
        def json(self): return {"results": [{"alternatives": [{"transcript": "habari"}]}], "audioContent": "UklGRg=="}
    monkeypatch.setattr(speech.httpx, "post", lambda url, params, json, timeout: sent.append(json) or R())
    g = speech.GoogleSpeech("k")
    assert g.transcribe(b"RIFF....WAVE", "sw", "audio/wav") == "habari"
    assert "encoding" not in sent[0]["config"] and sent[0]["config"]["languageCode"] == "sw-KE"  # it was always "OGG_OPUS 48000"
    g.transcribe(b"\x1aE\xdf\xa3", "en", "audio/webm")
    assert sent[1]["config"]["encoding"] == "WEBM_OPUS" and "alternativeLanguageCodes" not in sent[1]["config"]
    assert g.speak_wav("hujambo", "sw") == b"RIFF" and sent[2]["audioConfig"]["audioEncoding"] == "LINEAR16"


def test_a_yes_in_bangla_digits_counts():
    person = proofs.add_person(SID, "Fixture Joba", "01710000009", "neighbour")
    e = khata.add(SID, {"kind": "saving", "title": "s", "amount": 5})
    proofs.ask(SID, "khata", str(e["seq"]), [person["id"]], "Fixture", "bn")
    code = proofs._q("SELECT code FROM witness_requests WHERE owner = %s", (SID,), one=True)["code"]
    assert proofs.answer_text("01710000009", "হ্যাঁ " + code.translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")))["status"] == "yes"


@pytest.mark.parametrize(("lang", "country", "said", "words"), [
    ("sw", "KE", "Nimeuza mayai kwa shilingi 450", ("Jumla ya mapato: 450 KES", "Sahihi")),
    ("es", "MX", "Vendí tamales por $300", ("Ingreso total: 300 MXN", "Firma o huella")),
    ("bn", "BD", "ডিম বিক্রি করলাম ৩৯০ টাকায়", ("মোট আয়: ৩৯০ BDT",)),
])
def test_income_statement_in_every_country_without_ai(lang, country, said, words):
    assert client.get(f"/v1/ledger/{SID}/statement").status_code == 404
    client.post("/v1/sale", json={"session_id": SID, "text": said, "country": country})
    doc = client.get(f"/v1/ledger/{SID}/statement", params={"lang": lang}).json()
    assert doc["language"] == lang and all(w in doc["text"] for w in words), doc["text"]


def test_the_phone_keeps_only_public_data():
    """The offline copy used to hold a guest's groups, passport and case files, readable by the next person on a shared phone."""
    sw = client.get("/sw.js").text
    public = sw.split("PUBLIC_API = [")[1].split("]")[0]
    assert set(public.replace("'", "").split(", ")) == {"/v1/packs", "/v1/scenarios", "/v1/contacts", "/v1/pricing"}
    assert "!PUBLIC_API.some" in sw and "isPrivate(url.pathname)) return" in sw


def test_every_screen_text_exists_in_swahili_and_spanish():
    page = client.get("/").text
    for lang in ("sw", "es"):
        block = page.split("Object.assign(T.%s, {\n  langBtn" % lang)[1].split("\n});")[0]
        for key in ("sosH", "micDenied", "dangerH", "v_do_not_sign", "witnessH", "letter", "offline", "closeL"):
            assert f"{key}:" in block, (lang, key)
    assert "Dharura: polisi" in page and "S.lang === 'bn' ? 'bn-BD' : 'en-GB'" not in page


def test_a_new_month_in_dhaka_counts_at_once_in_her_passport(monkeypatch):
    """From midnight in Dhaka until six, the server is still in last month: that saving used to be left out."""
    class NewYear(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return dt.datetime(2026, 12, 31, 20, 0, tzinfo=dt.timezone.utc).astimezone(tz)
    monkeypatch.setattr(localtime.dt, "datetime", NewYear)
    assert passport._months_back(2, "BD") == ["2027-01", "2026-12"] and passport._months_back(1, "MX") == ["2026-12"]
    khata.add(SID, {"kind": "saving", "title": "s", "amount": 100, "happened_on": "2027-01-01"}, "bn", "BD")
    assert passport.for_self(SID)["facts"]["saved_12m"] == 100
