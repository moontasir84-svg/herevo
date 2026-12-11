"""Synthetic three-country UI regression run. Run with Python Playwright and Chromium."""

import json
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "http://herevo.test"
CASES = [
    ("BD", "bn", "BDT", "আজ সমিতিতে ১০০ টাকা জমা দিলাম"),
    ("KE", "sw", "KES", "Nimeweka shilingi 100 leo"),
    ("MX", "es", "MXN", "Ahorré 100 pesos hoy"),
]


def verify_country(browser, index):
    country, lang, currency, text = CASES[index]
    other = CASES[(index + 1) % len(CASES)][0]
    entry = {"kind": "saving", "title": "Fixture deposit", "amount": 99,
             "currency": currency, "happened_on": "2026-12-11"}
    writes, asks, errors, passed = [], [], [], []
    state = {"ask": "ai", "proof": True, "lens": True, "draft": True}
    page = browser.new_page(viewport={"width": 390, "height": 844}, service_workers="block", reduced_motion="reduce")
    page.set_default_timeout(5500)
    page.on("pageerror", lambda error: errors.append(str(error)))
    preferences = {"country": country, "lang": lang, "voice": False}
    page.add_init_script(f"for (const [k,v] of Object.entries({json.dumps(preferences)})) "
                         "localStorage.setItem('herevo.' + k, JSON.stringify(v));")

    def handle(route):
        url = urlsplit(route.request.url)
        if url.netloc != "herevo.test":
            return route.abort()
        request = route.request
        if url.path == "/v1/khata":
            if request.method == "POST":
                writes.extend(request.post_data_json["entries"])
                return route.fulfill(json={"ok": True})
            rows = [{**e, "seq": i + 1, "seal": "fixture", "witnesses": []} for i, e in enumerate(writes)]
            return route.fulfill(json={"entries": rows, "coming": [], "consents": [], "totals": {"by_kind": {}, "witnessed": 0},
                                       "seal": {"ok": True, "entries": len(rows)}})
        if url.path == "/v1/khata/understand":
            return route.fulfill(status=200 if state["draft"] else 503,
                                 json={"entries": [entry], "coming": [], "source": "sense"})
        if url.path == "/v1/proof/HE-TEST-TEST":
            return route.fulfill(json={"active": state["proof"], "seal": {"ok": True}, "token": "HE-TEST-TEST",
                                       "partner": "Fixture partner", "purpose": "credit", "entries": 2, "witnessed": 0,
                                       "expires_at": "2026-12-30T00:00:00Z",
                                       "by_kind": {"saving": {"n": 2, "total": None, "amounts": {"BDT": 100, "KES": 200}}}})
        if url.path == "/v1/ask":
            data = request.post_data_json
            asks.append(data)
            selected = data.get("law_country", data["country"])
            out = {"reply": "Synthetic response: " + data["text"], "case_country": selected,
                   "law_country": data.get("law_country"), "reply_language": "en", "citations": [],
                   "answered_by": "fallback", "safety": "OK"}
            if state["ask"] == "ai":
                out.update(answered_by="gemini", model="gemini-fixture",
                           citations=[{"title": "Fixture source", "source": "Fixture publisher", "review_status": "draft",
                                       "source_url": f"https://example.test/{selected}"}])
            elif state["ask"] == "safety":
                out.update(answered_by="safety_rule", safety="ESCALATE", helper_alerted=False, law_country=None, case_country=None)
            return route.fulfill(json=out)
        if url.path == "/v1/lens":
            saved = json.loads((WEB / "samples/samples.json").read_text(encoding="utf-8"))
            result = saved[request.post_data_json["sample"]]["reading"]["en"]
            return route.fulfill(status=200 if state["lens"] else 503,
                                 json={**result, "source": "ai", "model": "vision-fixture", "country": "BD"})
        path = WEB / ("app.html" if url.path in ("/", "/chat") else url.path.lstrip("/"))
        return route.fulfill(path=path) if path.is_file() else route.fulfill(status=404, json={})

    def go(screen):
        page.evaluate("(screen) => { location.hash = screen; }", screen)
        expect(page.locator(".view-" + screen.split("/")[0])).to_be_visible()

    def ask(message):
        page.locator(".cfield textarea").fill(message)
        page.locator(".cfield textarea").press("Enter")
        expect(page.locator(".msg.herevo .bub > p").last).to_have_text("Synthetic response: " + message)

    page.route("**/*", handle)
    page.goto(ORIGIN + "/chat", wait_until="domcontentloaded")
    expect(page.locator(".view-chat .composer2")).to_be_visible()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    page.locator(".bar .sos").click()
    page.locator(".sos-list .soft").click()
    expect(page.locator(".cfield textarea")).to_have_value(page.evaluate("t('helperRequest')"))
    assert not asks
    page.locator(".cbar .cam").click()
    expect(page.locator(".view-lens")).to_be_visible()
    go("more")
    page.locator(".view-more a.ask").click()
    expect(page.locator(".view-chat .composer2")).to_be_visible()
    assert "/chat" == urlsplit(page.url).path
    go("home")
    page.locator(".langbtn").click()
    page.locator(".sheet .pick").first.locator("button").nth(1).click()
    assert page.evaluate("S.country") == country and page.evaluate("S.lang") == "en"
    passed.append("language independent of location")

    go("chat")
    page.locator(".lawbar button").click()
    page.locator(".sheet .clist button").nth((index + 1) % len(CASES)).click()
    ask("Fixture question about another country")
    assert asks[-1]["country"] == country and asks[-1]["law_country"] == other
    passed.append("case country independent of location")

    bubble = page.locator(".msg.herevo").last
    expect(bubble.locator(".origin")).to_contain_text("gemini-fixture")
    bubble.locator("summary").click()
    expect(bubble.locator(".why a")).to_have_attribute("href", f"https://example.test/{other}")
    expect(bubble.locator(".draft")).to_contain_text("Draft")
    passed.append("AI provenance and draft citation")

    state["ask"] = "fallback"
    ask("Fixture unsupported question")
    expect(page.locator(".msg.herevo .origin").last).to_contain_text("Fallback")
    assert page.locator(".msg.herevo .why a").count() == 1
    passed.append("unsupported question adds no citation")

    state["ask"] = "safety"
    ask("Fixture escalation")
    bubble = page.locator(".msg.herevo").last
    bubble.locator("summary").click()
    expect(bubble.locator(".why")).to_contain_text("Delivery to a helper is unconfirmed")
    passed.append("helper delivery uncertainty shown")

    go("khata")
    capture = page.locator(".kcap input")
    capture.fill(text)
    page.locator(".kcap button[type=submit]").click()
    expect(page.locator(".sheet .origin")).to_contain_text("HerEvo Sense")
    assert writes == []
    passed.append("proposal stays unsealed")

    page.locator(".sheet input[type=number]").fill("100")
    page.locator(".sheet select").select_option(currency)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator(".sheet button[type=submit]").evaluate("(button) => { button.click(); button.click(); }")
    expect(page.locator(".kents li")).to_have_count(1)
    assert len(writes) == 1 and writes[0]["amount"] == 100 and writes[0]["currency"] == currency
    passed.append("edited amount and currency submitted once")

    state["draft"] = False
    capture.fill(text)
    page.locator(".kcap button[type=submit]").click()
    expect(page.locator(".kcap .savelabel")).to_be_visible()
    expect(capture).to_have_value(text)
    passed.append("draft failure keeps input")

    go("proof/HE-TEST-TEST")
    expect(page.locator(".kproof")).to_contain_text("BDT")
    expect(page.locator(".kproof")).to_contain_text("KES")
    expect(page.locator(".kproof")).to_contain_text("Expires")
    passed.append("proof shows separate totals and expiry")

    go("home")
    state["proof"] = False
    go("proof/HE-TEST-TEST")
    expect(page.locator(".kproof.off")).to_be_visible()
    expect(page.locator(".kptable")).to_have_count(0)
    passed.append("inactive proof hides totals")

    go("lens")
    page.locator(".sample").first.click()
    expect(page.locator(".view-lens .origin")).to_contain_text("vision-fixture")
    passed.append("live vision result labeled")

    go("home")
    state["lens"] = False
    go("lens")
    page.locator(".sample").first.click()
    expect(page.locator(".view-lens .origin")).to_contain_text("Saved fictional reading")
    passed.append("provider outage uses labeled saved sample")

    assert not errors, errors
    page.close()
    print(f"{country}: {len(passed)}/12 synthetic UI checks passed")
    return len(passed)


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        total = sum(verify_country(browser, index) for index in range(len(CASES)))
        print(f"Total: {total}/36. All API and provider responses were simulated.")
