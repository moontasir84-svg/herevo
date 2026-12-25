"""One turn of HerEvo, in a fixed order that never changes:

    1. safety screen (rules, no AI)  -> escalate to a human if needed
    2. hybrid retrieval from the woman's country pack
    3. one Claude call, structured output, validated
    4. fallback to rules + pre-checked text if Claude is unavailable or its output is invalid
    5. record: income (if a sale), anonymized case (rights/safety), audit turn
"""
from __future__ import annotations

import logging
import re
import time
from dataclasses import asdict, dataclass, field

from . import crisis as crisis_mod
from . import about, answer_checks, db, reviews, safety
from .alerts import get_notifier
from .config import get_settings
from .llm import ValidationError, get_llm, parse
from .money import CURRENCY, sale_backed, stated_money
from .documents import INTRO
from .documents import render as render_document
from .inheritance import Family, compute, describe
from .packs import entry_gap, entry_module, load_pack, local_entry
from .retrieval import retrieve
from .text import canon

log = logging.getLogger("herevo.pipeline")

_BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


# Common short words and word shapes of each Latin-script language HerEvo serves. A message is scored
# against each list; the best score wins, and English is the default when nothing stands out.
_LATIN_WORDS = {
    "sw": set("""ni na kwa ya wa za la kwenye katika mimi wewe yeye sisi wao yangu wangu wako yako
        sana hapana ndiyo ndio leo jana kesho wiki wikendi siku mwezi miezi mwaka pesa kazi shilingi
        mwajiri mshahara mtoto watoto mume bibi nyumba shamba ardhi usalama akiba msaada tafadhali
        habari jambo hujambo mambo sijui nawezaje vipi gani nini lini wapi kwa nini bado tu pia
        lakini kama hii hiyo huyu yule""".split()),
    "es": set("""el la los las de del que y en mi mis por para con una un unos es son no me te se
        tengo tiene hoy ayer mañana dinero trabajo hijos hijo hija esposo expareja pesos mercado
        cómo como qué que cuándo dónde por favor hola buenos buenas gracias puedo quiero necesito
        ayuda préstamo puesto vendí venta pensión pero también muy""".split()),
    "en": set("""the a an and is are was were i my me you your he she it we they to of for in on at
        with how what when where why do does did can could should would will not no yes sold sell
        money help please hello hi today yesterday this that have has had am""".split()),
}
_LATIN_SHAPES = {
    "sw": re.compile(r"\b(nili|nime|nita|tuli|tume|wali|ali|ana|hana|haja|sija|nina|una|ku)[a-z]{2,}", re.I),
    "es": re.compile(r"[ñ¿¡áéíóú]|\b\w+(ción|mente)\b", re.I),
    "en": re.compile(r"\b\w+(ing|ed)\b", re.I),
}


def detect_language(text: str) -> str:
    if re.search(r"[ঀ-৿]", text):
        return "bn"
    words = re.findall(r"[a-záéíóúñü]+", text.lower())
    scores = {lang: sum(w in vocab for w in words) + 1.5 * len(_LATIN_SHAPES[lang].findall(text))
              for lang, vocab in _LATIN_WORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] > scores["en"] else "en"


_LANG_ASK = [
    ("bn", re.compile(r"\b(bangla|bengali|bangla\s*te|banglay)\b|বাংলায়|বাংলাতে|বাংলা ভাষায়", re.I)),
    ("en", re.compile(r"\b(english)\b|ইংরেজিতে|ইংলিশে|kwa kiingereza|en ingl[eé]s", re.I)),
    ("sw", re.compile(r"\b(swahili|kiswahili)\b", re.I)),
    ("es", re.compile(r"\b(spanish|espa[nñ]ol)\b", re.I)),
]
_LANG_VERB = re.compile(r"\b(in|into|use|speak|talk|answer|reply|respond|write|please|kwa|en)\b|য়$|তে\b|ভাষায়|বলুন|বলো|লিখুন", re.I)


def requested_language(text: str) -> str | None:
    """'Reply me in Bangla', 'বাংলায় বলুন', 'en español por favor' -> the language she asked for."""
    if len(text) > 80 or not _LANG_VERB.search(text):
        return None
    hits = [code for code, rx in _LANG_ASK if rx.search(text)]
    return hits[0] if len(hits) == 1 else None


@dataclass
class Citation:
    id: str
    title: str
    source: str
    review_status: str
    source_url: str | None = None
    review: dict | None = None  # who checked this source and when, or that nobody has yet (reviews.py)


@dataclass
class TurnResult:
    reply: str
    reply_en: str
    intent: str
    confidence: float | None
    safety: str
    answered_by: str
    citations: list[Citation] = field(default_factory=list)
    escalation_id: int | None = None
    sale: dict | None = None
    gap: str | None = None  # evidence-map category this turn added to, if any
    fallback_reason: str | None = None  # why the AI was not used (plain words, never a key)
    language: str = "en"  # detected language of her message
    reply_language: str = "en"
    helper_alerted: bool | None = None  # safety cases: did a real helper channel receive the alert?
    steps: list[str] = field(default_factory=list)       # concrete next steps, in her language
    steps_en: list[str] = field(default_factory=list)
    calculation: str | None = None                       # inheritance shares worked out by HerEvo, not the AI
    document: dict | None = None                         # a paper HerEvo wrote for her (see documents.py)
    law_country: str | None = None                       # whose law the answer used, when not where she lives
    latency_ms: int = 0
    model: str | None = None
    case_country: str | None = None                      # selected pack, including where she lives

    def to_dict(self) -> dict:
        return asdict(self)


def _msg(pack: dict, key: str, lang: str) -> str:
    m = pack["messages"][key]
    return m.get(lang) or m["en"]


_SALE_WORDS = re.compile(r"(বিক্রি|বেচেছি|\b(?:sold|nimeuza|niliuza|vend[íi]|bikri\s+korechi)\b)", re.IGNORECASE)
_SALE_QUESTION = re.compile(r"[?？]|কীভাবে|কিভাবে|পারব|করব|\b(?:how|could|should|cómo|nawezaje)\b", re.IGNORECASE)


def fallback_intent(text: str, country: str | None = None) -> str:
    norm = text.translate(_BN_DIGITS)
    if fallback_sale(norm, country):
        return "EARN"
    if re.search(r"(জমি|সম্পত্তি|উত্তরাধিকার|দেনমোহর|ভরণপোষণ|খোরপোশ|তালাক|বেতন|মজুরি|যৌতুক|land|inherit|wage|salary|"
                 r"divorce|dowry|child support|pensión|mshahara)", norm, re.IGNORECASE):
        return "RIGHTS"
    return "ADVICE"


_GREETING = re.compile(r"^\W*(hi+|hello|hey|salam|assalamu ?alaikum|আসসালামু আলাইকুম|সালাম|হ্যালো|হাই|নমস্কার|"
                       r"habari|jambo|mambo|hujambo|hola|buen[oa]s (d[ií]as|tardes|noches))\W*$", re.IGNORECASE)


def is_greeting(text: str) -> bool:
    return bool(_GREETING.match(text.strip()))


def fallback_sale(text: str, country: str | None = None) -> dict | None:
    stated = stated_money(text, country)
    if not stated or not stated[0] or not _SALE_WORDS.search(text) or _SALE_QUESTION.search(text):
        return None
    return {"product": None, "quantity": None, "unit": None,
            "amount": stated[0], "currency": stated[1]}


def why_fallback(exc: Exception | None, llm_configured: bool) -> str:
    """A short, safe reason for the fallback. Built from fixed phrases so no key or URL can leak."""
    if not llm_configured:
        return "no AI key is set on the server"
    msg = str(exc or "")
    if re.search(r"HTTP (401|403)|API key not valid|UNAUTHENTICATED|PERMISSION_DENIED|authentication", msg, re.I):
        return "the AI provider rejected the API key"
    tried = re.findall(r"([\w.-]+) (HTTP \d{3}(?: [A-Z_]+)?|network \w+)", msg)
    detail = " (" + "; ".join(f"{m}: {e}" for m, e in tried[:4]) + ")" if tried else ""
    if tried and all("429" in e for _, e in tried):
        return "the free AI limit was reached; try again in a minute" + detail
    if tried:
        return "the AI provider did not answer" + detail
    if re.search(r"HTTP 429|RESOURCE_EXHAUSTED", msg):
        return "the free AI limit was reached; try again in a minute"
    if re.search(r"HTTP 404|NOT_FOUND", msg):
        return "the AI model name was not found"
    if re.search(r"HTTP 5\d\d", msg):
        return "the AI provider did not answer"
    if isinstance(exc, (ValidationError, ValueError, KeyError, TypeError)):
        return "the AI reply failed HerEvo's checks"
    return "the AI call failed"


def web_language(text: str, detected: str, ui_lang: str) -> str:
    """On the website she picked a language. Bangla script is answered in Bangla; Latin script in the language she
    wrote, or the one she picked when the message is too short to tell. With Bangla picked, Latin text without
    clear English words is romanised Bangla."""
    if detected == "bn":
        return "bn"
    if detected != "en":
        return detected
    english = sum(w in _LATIN_WORDS["en"] for w in re.findall(r"[a-z]+", text.lower()))
    if ui_lang == "bn":
        return "en" if english >= 2 else "bn"
    return "en" if english >= 2 or ui_lang not in ("sw", "es") else ui_lang


def handle(*, uid: str, channel: str, text: str, country: str | None = None, district: str | None = None,
           reply_to: int | None = None, ui_lang: str | None = None, quote: str | None = None,
           picked: str | None = None, law_country: str | None = None) -> TurnResult:
    t0 = time.monotonic()
    text = text.strip()[:2000]
    quote = " ".join((quote or "").split())[:400] or None
    text = canon(text)
    picked = " ".join((picked or "").split())[:300] or None
    pack = load_pack(country or "BD")
    cc = pack["country"]
    # Where she lives (helplines, emergency numbers) and whose law her question is about (her land may be in another
    # country than the one she lives or works in) are two different things.
    law_cc = law_country.upper() if law_country and law_country.upper() in ("BD", "KE", "MX") else cc
    law_pack = load_pack(law_cc) if law_cc != cc else pack  # free legal aid comes from the country of the law
    history_cc = law_cc if channel == "web" else None
    lang_in = detect_language(text)
    asked = requested_language(text)
    if asked:
        db.set_preferred_language(uid, channel, cc, asked)
    lang = asked or db.preferred_language(uid) or lang_in  # once she asks for a language, keep using it
    if ui_lang in ("bn", "en", "sw", "es") and not asked:
        lang = web_language(text, lang_in, ui_lang)  # the website: her language picker and her script decide

    case = db.active_case(uid)  # an open safety case: some of her messages belong with her trained helper

    # She answers one specific helper message: it goes straight back to the helper, threaded under it.
    item = db.inbox_item(uid, reply_to) if reply_to else None
    if item:
        target = db.escalation(item["escalation_id"])
        sc = safety.screen(text)
        kind = sc.kind if sc.escalate else "danger"
        relayed = _relay(target, uid, pack, lang, text, kind=kind, quote=item["text"],
                         thread_to=item.get("tg_message_id"), crisis=sc.escalate, cc=cc) if target else None
        if relayed:
            return _finish(relayed, uid, channel, lang, text, t0, model=None)

    # She tapped or typed the number of one of HerEvo's own steps: that is a choice for HerEvo, never for a helper.
    if not picked and not item:
        picked = picked_step(text, db.recent_turns(uid, limit=1, law_country=history_cc))

    # 0. She asks for a person: a helper, not the AI.
    if wants_a_person(text) and not picked:
        relayed = _relay(case, uid, pack, lang, text) if case else None
        result = relayed or _escalate(uid, channel, cc, district, lang, pack, reason="asked_for_person",
                                      message=text, answered_by="rule", kind="person")
        return _finish(result, uid, channel, lang, text, t0, model=None)

    # 1. Safety first, before any AI.
    screen = safety.screen(text)
    if screen.escalate:
        relayed = _relay(case, uid, pack, lang, text, kind=screen.kind, crisis=True, cc=cc) if case else None  # same case
        if relayed:
            return _finish(relayed, uid, channel, lang, text, t0, model=None)
        result = _escalate(uid, channel, cc, district, lang, pack, reason="rule:" + ",".join(screen.matched),
                           message=text, answered_by="safety_rule", kind=screen.kind)
        return _finish(result, uid, channel, lang, text, t0, model=None)

    # She said she wants to die, within the last hour: whatever she says now is said in that moment. It goes to her
    # helper, and HerEvo keeps talking with her as a person would, not as a search box.
    if case and case.get("kind") == "self_harm" and not picked:
        relayed = _relay(case, uid, pack, lang, text, kind="self_harm", crisis=True, cc=cc)
        if relayed:
            return _finish(relayed, uid, channel, lang, text, t0, model=None)

    # "How do I use this?": the app, step by step, in her language, even when the AI is down.
    if asks_how_to_use(text) and not picked and not quote:
        g = APP_GUIDE.get(lang, APP_GUIDE["en"])
        result = TurnResult(reply=g[0], reply_en=APP_GUIDE["en"][0], intent="ADVICE", confidence=None, safety="OK",
                            answered_by="rule", steps=list(g[1]), steps_en=list(APP_GUIDE["en"][1]))
        return _finish(result, uid, channel, lang, text, t0, model=None)

    # "What is HerEvo?", "Is it free?", "Who can see my khata?": HerEvo's own answer, in her language.
    kind = about.about_question(text) if not picked and not quote else None
    if kind:
        reply, reply_en = about.answer(kind, lang)
        if kind == "about" and "capabilities" in pack["messages"]:  # then what it covers in her country
            reply += "\n\n" + _msg(pack, "capabilities", lang)
            reply_en += "\n\n" + _msg(pack, "capabilities", "en")
        result = TurnResult(reply=reply, reply_en=reply_en, intent="ADVICE", confidence=None, safety="OK",
                            answered_by="rule")
        return _finish(result, uid, channel, lang, text, t0, model=None)

    # "What can you do?" has one right answer: HerEvo's own, not the AI's guess.
    if asks_what_herevo_does(text) and "capabilities" in pack["messages"]:
        result = TurnResult(reply=_msg(pack, "capabilities", lang), reply_en=_msg(pack, "capabilities", "en"),
                            intent="ADVICE", confidence=None, safety="OK", answered_by="rule")
        return _finish(result, uid, channel, lang, text, t0, model=None)

    # 2. Retrieve from her country pack.
    history = db.recent_turns(uid, law_country=history_cc)
    # A short follow-up ("2 sons and a daughter") has no topic words of its own: search with her last message too.
    # But when it has ("How do I do a namjari?" after a question about rice), what she asks now comes first.
    if picked or quote:
        passages = retrieve(law_cc, f"{picked or quote} {text}")
    else:
        passages = retrieve(law_cc, text)
        if history and len(text.split()) < 8:
            own = [p for p in passages if p.get("keyword_match")]
            seen = {p["id"] for p in own}
            wider = retrieve(law_cc, f"{history[-1]['message']} {text}")
            passages = (own + [p for p in wider if p["id"] not in seen])[:max(len(passages), len(wider))]
    for p in passages:  # the checked translation in her language, when the pack has one
        if lang != "en":
            p["local"] = local_entry(law_cc, p["id"], lang)
    by_id = {p["id"]: p for p in passages}

    # 3. One Claude call.
    llm = get_llm()
    parsed = None
    failure: Exception | None = None
    if llm is not None:
        try:
            said = text
            if picked:
                said = f'[She chose this step from your last answer: "{picked}". Continue from it.] {text}'
            elif quote:
                said = f'[She is replying to this earlier message: "{quote}"] {text}'
            if law_cc != cc:
                said = (f"[She lives in {COUNTRY_NAMES.get(cc, cc)}. Her question is about the law and land of "
                        f"{COUNTRY_NAMES.get(law_cc, law_cc)}: answer for {COUNTRY_NAMES.get(law_cc, law_cc)}, using its passages.] {said}")
            note = _case_note(case, uid)
            parsed = parse(llm.respond(lang, passages, said, history=history, note=note), set(by_id))
            if not answer_checks.in_language(parsed.answer, lang):
                if lang == "en" and answer_checks.in_language(parsed.answer_en, "en"):  # it wrote the English one too
                    parsed.answer, parsed.steps = parsed.answer_en, parsed.steps_en
                elif time.monotonic() - t0 < get_settings().ask_seconds / 2:
                    parsed = parse(llm.respond(lang, passages, said, history=None, note=note), set(by_id))
                if not answer_checks.in_language(parsed.answer, lang) and parsed.safety != "ESCALATE":
                    raise ValueError("the answer was not in her language")
            if parsed.safety != "ESCALATE":
                _check_numbers(parsed, passages, history, text, pack, law_pack)
                parsed.answer, parsed.steps = answer_checks.lift_steps(parsed.answer, parsed.steps)
                parsed.answer_en, parsed.steps_en = answer_checks.lift_steps(parsed.answer_en, parsed.steps_en)
        except (ValidationError, ValueError, KeyError, TypeError) as exc:
            parsed, failure = None, exc  # also when it was read but failed a check: never show it
            log.warning("invalid model output, using fallback: %s", exc)
        except Exception as exc:  # network / API errors must never break the call
            parsed, failure = None, exc
            log.error("model call failed, using fallback: %s", exc)

    # During an open case, only her answers to a helper who has actually written go there; anything vague stays here.
    if case and not picked and not quote and _answering_helper(uid) and (parsed.for_helper if parsed is not None else True):
        # She is answering her helper or telling more about her situation: it goes to the person, not the AI.
        relayed = _relay(case, uid, pack, lang, text)
        if relayed:
            return _finish(relayed, uid, channel, lang, text, t0, model=None)
    if parsed is not None and parsed.for_helper and not case:
        result = _escalate(uid, channel, cc, district, lang, pack, reason="asked_for_person", message=text,
                           answered_by=get_settings().llm_provider, kind="person")
        return _finish(result, uid, channel, lang, text, t0, model=llm.model)
    if parsed is not None and parsed.safety == "ESCALATE":
        relayed = _relay(case, uid, pack, lang, text) if case else None
        if relayed:
            return _finish(relayed, uid, channel, lang, text, t0, model=llm.model)
        result = _escalate(uid, channel, cc, district, lang, pack, reason="model", message=text,
                           answered_by=get_settings().llm_provider)
        return _finish(result, uid, channel, lang, text, t0, model=llm.model)
    # HerEvo Sense, our own model, is a second safety net: danger said in words the rules do not know. It decides
    # alone only when the AI could not answer (stricter when the AI judged the message safe).
    if parsed is None or parsed.safety != "ESCALATE":
        sense_kind = _sense_danger(text, ai_answered=parsed is not None)
        if sense_kind:
            relayed = _relay(case, uid, pack, lang, text, kind=sense_kind) if case else None
            if relayed:
                return _finish(relayed, uid, channel, lang, text, t0, model=None)
            result = _escalate(uid, channel, cc, district, lang, pack, reason="sense", message=text,
                               answered_by="sense", kind=sense_kind)
            return _finish(result, uid, channel, lang, text, t0, model=None)

    # A sale is a write. Check the reported amount and currency against the user's words before accepting it.
    stated_sale = fallback_sale(text, cc)
    if parsed is not None and parsed.sale and (_SALE_QUESTION.search(text) or not sale_backed(
            parsed.sale.amount, parsed.sale.currency, text, CURRENCY.get(cc))):
        parsed, failure = None, ValueError("sale failed amount or currency checks")
    if parsed is not None and parsed.intent == "EARN" and not (parsed.sale or parsed.document):
        if not stated_sale and (_SALE_QUESTION.search(text) or not _SALE_WORDS.search(text)):
            # "How do I save money every week with my group?" is a question, not a sale: keep the checked answer as
            # advice (live, 15 Dec 2026, it was thrown away). The same for "I want to start selling vegetables": no sale
            # is in it. Nothing is written to her ledger.
            parsed.intent = "ADVICE"
        else:
            parsed, failure = None, ValueError("no confirmed sale in this turn")
    if parsed is not None and parsed.sale and parsed.document and not _ASKS_PAPER.search(text):
        parsed.document = None  # she reported a sale; nobody asked for a letter (live, 25 Dec 2026)
    if parsed is not None:
        cites = [Citation(c, by_id[c]["title"], by_id[c]["source_name"], by_id[c]["review_status"],
                          by_id[c].get("source_url"))
                 for c in parsed.cited_ids]
        result = TurnResult(reply=parsed.answer, reply_en=parsed.answer_en, intent=parsed.intent,
                            confidence=parsed.confidence, safety="OK", answered_by=get_settings().llm_provider,
                            citations=cites,
                            sale=parsed.sale.model_dump() if parsed.sale else None,
                            steps=parsed.steps, steps_en=parsed.steps_en)
        inheritance_turn = parsed.inheritance is not None and law_cc == "BD"
        if (not parsed.covered or not cites) and inheritance_turn:
            # An inheritance turn: the model asks for a missing fact (rule 5), or HerEvo's own calculator adds the
            # shares below. A question is not a claim the passages must back, so it is not replaced by "no reliable
            # answer". Its basis is the pack's inheritance passages that were retrieved for this turn.
            result.citations = [Citation(i, by_id[i]["title"], by_id[i]["source_name"], by_id[i]["review_status"],
                                         by_id[i].get("source_url")) for i in by_id if "inheritance" in i][:2]
        elif not parsed.covered or not cites:
            result.citations = []
            if parsed.intent == "RIGHTS" or (parsed.covered and not parsed.sale):
                result.reply = _msg(law_pack, "not_covered", lang)
                result.reply_en = _msg(law_pack, "not_covered", "en")
                result.steps, result.steps_en = [], []
                result.answered_by = "fallback"
                result.fallback_reason = "no cited source supports an answer"
        _solve(result, parsed, law_pack, law_cc, lang, uid)
    else:
        # 4. Fallback: rules + pre-checked text only. Never an unvalidated answer.
        intent = fallback_intent(text, cc)
        cites: list[Citation] = []
        sale = stated_sale if intent == "EARN" else None
        if sale:
            sale_cc = next(c for c, currency in CURRENCY.items() if currency == sale["currency"])
            sale_pack = load_pack(sale_cc)
            amt = f"{sale['amount']:,.2f}".removesuffix(".00")
            local_amt = amt.translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")) if lang == "bn" else amt
            reply, reply_en = (_msg(sale_pack, "sale_recorded", lang).format(amount=local_amt),
                               _msg(sale_pack, "sale_recorded", "en").format(amount=amt))
        elif (asked or is_greeting(text)) and "hello" in pack["messages"]:
            reply, reply_en = _msg(pack, "hello", lang), _msg(pack, "hello", "en")
            intent = "ADVICE"
        elif passages and passages[0].get("keyword_match") and "closest" in pack["messages"]:
            # Same as the phone's offline mode: the best-matching pre-checked pack passage, with its source.
            top = passages[0]
            passage = f"{top['title']}\n{top['body']}"
            local = top.get("local")
            if local or lang == "en":
                reply = f"{_msg(pack, 'closest', lang)}\n\n" + (f"{local['title']}\n{local['text']}" if local else passage)
            else:  # no translation yet: say so, then the English passage
                reply = f"{_msg(pack, 'closest_en_only', lang)}\n\n{passage}"
            reply_en = f"{_msg(pack, 'closest', 'en')}\n\n{passage}"
            if intent == "RIGHTS":
                reply += "\n\n" + _msg(law_pack, "not_covered", lang).split(". ", 1)[-1].split("। ", 1)[-1]
                reply_en += "\n\n" + _msg(law_pack, "not_covered", "en").split(". ", 1)[-1]
            cites = [Citation(top["id"], top["title"], top["source_name"], top["review_status"], top.get("source_url"))]
        else:
            reply, reply_en = _msg(law_pack, "not_covered", lang), _msg(law_pack, "not_covered", "en")
        result = TurnResult(reply=reply, reply_en=reply_en, intent=intent, confidence=None, safety="OK",
                            answered_by="fallback", sale=sale, citations=cites,
                            fallback_reason=why_fallback(failure, llm is not None))

    _add_reviews(result, law_cc, lang)
    # 5. Records. The evidence map must stay clean: a greeting, or a "rights" label the AI gave without
    # citing a rights passage and without any rights word in her message, is not counted as a case.
    # Nor is an answer about yellow rice leaves with a farming source ("dhaner pata holud", labelled RIGHTS by the AI).
    rights_source = result.calculation or any(entry_module(law_cc, c.id) in ("rights", "safety") for c in result.citations)
    if result.intent == "RIGHTS" and (is_greeting(text) or asked or not (rights_source or fallback_intent(text, cc) == "RIGHTS")):
        result.intent = "ADVICE"
    if result.intent == "EARN" and result.sale:
        db.add_sale(uid, result.sale)
    if result.intent == "RIGHTS":
        cited = [c.id for c in result.citations] or ([passages[0]["id"]] if passages and result.answered_by == "fallback" else [])
        gap = next((entry_gap(law_cc, i) for i in cited if entry_gap(law_cc, i)), "other")
        db.add_case(law_cc, district if law_cc == cc else None, "RIGHTS", gap)
        result.gap = gap
    result.law_country = law_cc if law_cc != cc else None
    result.case_country = law_cc
    model = getattr(llm, "last_model", llm.model) if parsed is not None and result.answered_by != "fallback" else None
    return _finish(result, uid, channel, lang, text, t0, model=model)


_ASKS_PAPER = re.compile(r"\b(paper|document|letter|application|statement|proof|loan|lender|bank)\b|কাগজ|দরখাস্ত|আবেদন|বিবৃতি|প্রমাণ|ঋণ|ব্যাংক|লিখে দ|"
                         r"\b(barua|hati|maombi|taarifa|mkopo|benki|ushahidi)\b|\b(carta|documento|solicitud|constancia|comprobante|pr[ée]stamo|banco)\b",
                         re.IGNORECASE)


def _check_numbers(parsed, passages: list[dict], history: list[dict], text: str, *packs: dict) -> None:
    """Every number to call must come from a source HerEvo gave the AI. A garbled digit is put right; an invented phone
    number is worse than no answer, so then the checked passage is shown instead."""
    given = [text, *(f"{p['title']} {p['body']} {p['source_name']} {(p.get('local') or {}).get('text', '')}" for p in passages),
             *(f"{h['message']} {h['reply']} {' '.join(h.get('steps') or [])}" for h in history or [])]
    for pack in packs:
        given += [str(c.get("phone") or "") for c in pack["contacts"]]
        given += [v for m in pack["messages"].values() for v in m.values()]
    known = answer_checks.numbers_in(*given)
    unknown: list[str] = []
    for f in ("answer", "answer_en"):
        fixed, bad = answer_checks.mend_numbers(getattr(parsed, f), known)
        setattr(parsed, f, fixed)
        unknown += bad
    for f in ("steps", "steps_en"):
        pairs = [answer_checks.mend_numbers(x, known) for x in getattr(parsed, f)]
        setattr(parsed, f, [x for x, _ in pairs])
        unknown += [b for _, bad in pairs for b in bad]
    if unknown:
        raise ValueError(f"the answer has a phone number from no source ({len(unknown)})")


def _add_reviews(result: TurnResult, country: str, lang: str) -> None:
    for c in result.citations:
        c.review = reviews.of(country, c.id, lang)
        if c.review and c.review["facts"]["status"] == "reviewed":
            c.review_status = "reviewed"


_PERSON = re.compile(
    r"\b(talk|speak|chat)\s+(to|with)\s+(a\s+|an\s+|the\s+|my\s+)?(person|human|helper|someone|somebody|counsel+or|real person)"
    r"|\b(need|want)\s+(a\s+|an\s+)?(human|helper|counsel+or|real person)\b|\bconnect me\b"
    r"|মানুষের সাথে কথা|মানুষের সঙ্গে কথা|কারো সাথে কথা বলতে চাই|কারও সাথে কথা বলতে চাই|সহায়তাকর্মীর সাথে|হেল্পারের সাথে"
    r"|nataka kuongea na mtu|nataka kuzungumza na mtu|mhudumu"
    r"|hablar con (una persona|alguien|un humano)|necesito (una persona|hablar con alguien)", re.IGNORECASE)


_CAPABILITIES = re.compile(
    r"\bwhat (else )?(can|could|do) you (do|help|offer)|\bhow (can|could|will) you help\b"
    r"|\bwhat (kind of |sort of )?(information|info|help|services?|topics?) (do |can )?you\b"
    r"|\bwhat do you know\b|\bwho are you\b|\bwhat is herevo\b|\bwhat are you\b"
    r"|কী কী (বিষয়ে )?সাহায্য|কি কি (বিষয়ে )?সাহায্য|কীভাবে সাহায্য করতে পার|কিভাবে সাহায্য করতে পার|কী করতে পারেন|কি করতে পারেন"
    r"|আপনি কে|তুমি কে|কী কী তথ্য|কি কি তথ্য"
    r"|unaweza kunisaidia (nini|vipi)|unaweza kufanya nini|wewe ni nani"
    r"|qu[ée] puedes hacer|c[óo]mo (me )?puedes ayudar|en qu[ée] me puede(s)? ayudar|qui[ée]n eres", re.IGNORECASE)



# "How do I use this?" has one right answer: how the app works, step by step. Not the list of topics.
_HOW_TO_USE = re.compile(
    r"\bhow (do|can|should|to) (i |we )?use\b|\bhow (does|do) (this|it|herevo|the app|the website) work|"
    r"\bdon'?t know how to use\b|\bguide me\b|\bteach me how\b|"
    r"(কিভাবে|কীভাবে|কেমনে) (এটা |এটি |এই )?(ওয়েবসাইট|ওয়েবসাইটটা|সাইট|এপ|এপটা|অ্যাপ|অ্যাপটা|app|HerEvo)?\s*(টা|টি)?\s*ব্যবহার|"
    r"ব্যবহার (করতে|করব|করবো|করার নিয়ম)|ব্যবহার করতে হয়|গাইড (দিন|দাও|করুন)|বুঝতে পারছি না|বুঝি না|"
    r"jinsi ya kutumia|nitatumiaje|nifundishe|c[óo]mo (se )?usa|c[óo]mo funciona|no s[ée] (c[óo]mo )?usar",
    re.IGNORECASE)

APP_GUIDE = {
    "bn": ("চলুন ধাপে ধাপে দেখাই। নিচের যেকোনো একটা এখনই চেষ্টা করুন, তারপর আমাকে বলুন।",
           ["কথা বলে জিজ্ঞাসা: নিচের বড় গোলাপি মাইক বোতামে চাপ দিন, প্রশ্নটা বলুন, আবার চাপ দিন। আমি উত্তর দেব আর পড়ে শোনাব।",
            "লিখে জিজ্ঞাসা: নিচের 'এখানে লিখুন' ঘরে লিখে পাঠান।",
            "কাগজ পড়া: নীল ক্যামেরা বোতামে চাপ দিয়ে যেকোনো কাগজের ছবি তুলুন। কাগজে কী লেখা আর কোনো বিপদ আছে কি না বলে দেব।",
            "অফিসে যাওয়ার আগে: উপরে বাঁয়ের মেনু (☰) থেকে 'অফিসে কানে কানে'। সরকারি ফি বলে দেব, বেশি চাইলে সাবধান করব।",
            "স্বাস্থ্য: মেনু থেকে 'তাঁর স্বাস্থ্য': মন, গর্ভাবস্থা, মাসিক।",
            "বিপদে: উপরের লাল 'বিপদ' বোতাম। একজন প্রশিক্ষিত মানুষ এই চ্যাটেই উত্তর দেবেন।"]),
    "en": ("Let me show you step by step. Try any one of these now, then tell me.",
           ["Ask by voice: tap the big pink microphone at the bottom, say your question, tap it again. I answer and read it aloud.",
            "Ask by typing: write in the box at the bottom and send.",
            "Read a paper: tap the blue camera button and take a photo of any paper. I tell you what it says and warn you of danger.",
            "Before an office visit: open the menu (☰, top left) and choose Office Whisper. I tell you the official fee.",
            "Health: in the menu, Her health: mind, pregnancy and periods.",
            "In danger: the red Help button at the top. A trained person answers you in this chat."]),
    "sw": ("Nitakuonyesha hatua kwa hatua. Jaribu mojawapo sasa, kisha uniambie.",
           ["Uliza kwa sauti: gusa kipaza sauti kikubwa cha waridi chini, sema swali lako, gusa tena. Nitajibu na kusoma kwa sauti.",
            "Uliza kwa kuandika: andika kwenye kisanduku cha chini na utume.",
            "Soma karatasi: gusa kitufe cha kamera cha buluu na upige picha ya karatasi yoyote. Nitakuambia inasema nini.",
            "Kabla ya kwenda ofisini: fungua menyu (☰, juu kushoto) uchague Mnong’ono wa ofisini. Nitakuambia ada rasmi.",
            "Afya: kwenye menyu, Afya yake: akili, ujauzito na hedhi.",
            "Ukiwa hatarini: kitufe chekundu cha Msaada juu. Mtu aliyefunzwa atakujibu hapa."]),
    "es": ("Le muestro paso a paso. Pruebe una de estas opciones ahora y luego me cuenta.",
           ["Pregunte con la voz: toque el micrófono rosa grande de abajo, diga su pregunta y vuelva a tocarlo. Le respondo y se lo leo en voz alta.",
            "Pregunte por escrito: escriba en la caja de abajo y envíe.",
            "Leer un papel: toque el botón azul de la cámara y tome una foto de cualquier papel. Le digo qué dice y si hay peligro.",
            "Antes de ir a una oficina: abra el menú (☰, arriba a la izquierda) y elija Susurro en la oficina. Le digo la tarifa oficial.",
            "Salud: en el menú, Su salud: mente, embarazo y periodo.",
            "Si está en peligro: el botón rojo de Ayuda, arriba. Una persona capacitada le responde aquí."]),
}


def asks_how_to_use(text: str) -> bool:
    return bool(_HOW_TO_USE.search(text)) and len(text.split()) <= 20


_CHOICE = re.compile(r"^\s*([1-9১-৯])\s*[.)।]?\s*$")


def picked_step(text: str, history: list[dict]) -> str | None:
    """She answered with just a number: the numbered step it points to in HerEvo's last answer, if any."""
    m = _CHOICE.match(text)
    if not m or not history:
        return None
    n = int(m.group(1).translate(str.maketrans("১২৩৪৫৬৭৮৯", "123456789")))
    steps = history[-1].get("steps") or []
    return steps[n - 1] if 0 < n <= len(steps) else None


_JUST_HELP = re.compile(r"^\W*(please\s+)?(help|help me|i need help|need help|can you help( me)?|সাহায্য করুন|সাহায্য চাই|"
                        r"আমাকে সাহায্য করুন|সাহায্য দরকার|nisaidie|naomba msaada|ayuda|ayúdame|ayudame|necesito ayuda)\W*$",
                        re.IGNORECASE)


def asks_what_herevo_does(text: str) -> bool:
    if _JUST_HELP.match(text.strip()):
        return True
    return bool(_CAPABILITIES.search(text)) and len(text.split()) <= 12


def wants_a_person(text: str) -> bool:
    return bool(_PERSON.search(text))


def _case_note(case, uid: str) -> str | None:
    if not case:
        return None
    last = db.last_helper_message(uid, minutes=60)
    said = f' The helper\'s last message to her: "{last["text"][:300]}"' if last else " The helper has not written yet."
    return (f"Note: she has an open safety case (#{case['id']}) with a trained human helper.{said} "
            "Set for_helper=true only if this message answers the helper, tells more about her safety, or asks "
            "for a person. Otherwise help her yourself as usual.")


def _answering_helper(uid: str) -> bool:
    """Without the AI: if her helper wrote in the last 30 minutes, her message is most likely the answer."""
    return db.last_helper_message(uid, minutes=30) is not None


def _relay(case, uid: str, pack: dict, lang: str, text: str, kind: str = "danger", quote: str | None = None,
           thread_to: int | None = None, crisis: bool = False, cc: str | None = None) -> TurnResult | None:
    """Pass her message to the helper on her open case. None if no helper channel took it."""
    if not case or "sent_to_helper" not in pack["messages"]:
        return None
    prefix = "[TEST MODE · made-up message] " if get_settings().is_test else ""
    answering = f" · answering “{' '.join(quote.split())[:120]}”" if quote else ""
    if not get_notifier().notify_helper(f"{prefix}💬 Case #{case['id']}{KIND_LABEL.get(kind, '')}{answering} · she says:\n"
                                        f"{text[:1000]}\n\n"
                                        f"👉 Swipe to reply (or /reply {case['id']} <message>). Close: /close {case['id']}",
                                        reply_to=thread_to):
        return None
    from . import desk
    desk.for_helper(uid, case["id"], text)
    if not crisis and case.get("kind") in ("self_harm", "danger"):
        crisis, kind = True, case["kind"]  # anything she says during that case is said in crisis ("nobody would notice")
    if crisis and kind in ("self_harm", "danger"):  # she is still in crisis: talk with her, do not repeat a notice
        last = db.last_helper_message(uid, minutes=120)
        text_r, how = crisis_mod.reply(kind, text, lang, cc or pack["country"], "here" if last else "coming",
                                       db.recent_turns(uid, limit=6, hours=3), last["text"] if last else None)
        return TurnResult(reply=text_r, reply_en=text_r if lang == "en" else _msg(pack, KIND_MESSAGE[kind], "en"),
                          intent="SAFETY", confidence=None, safety="ESCALATE", answered_by="helper_relay",
                          escalation_id=case["id"], helper_alerted=True)
    key = KIND_MESSAGE.get(kind) if kind in ("self_harm", "harm_intent") else "sent_to_helper"
    key = key if key in pack["messages"] else "sent_to_helper"
    return TurnResult(reply=_msg(pack, key, lang), reply_en=_msg(pack, key, "en"),
                      intent="SAFETY", confidence=None, safety="ESCALATE", answered_by="helper_relay",
                      escalation_id=case["id"], helper_alerted=True)


REFER_TO_LAWYER = {
    "bn": "এই পরিবারের ভাগ হিসাব করতে আইনজীবী দরকার। বিনামূল্যে আইনি সহায়তা: ১৬৪৩০ (টোল-ফ্রি)।",
    "en": "Working out the shares for this family needs a lawyer. Free legal aid: 16430 (toll-free).",
    "sw": "Kugawa urithi wa familia hii kunahitaji wakili. Msaada wa kisheria bila malipo nchini Bangladesh: 16430.",
    "es": "Calcular las partes de esta familia requiere un abogado. Asesoría legal gratuita en Bangladesh: 16430.",
}


def _solve(result: TurnResult, parsed, pack: dict, cc: str, lang: str, uid: str) -> None:
    """The parts HerEvo does itself, never the AI: inheritance arithmetic and the papers she needs."""
    inh = parsed.inheritance
    if inh and inh.complete and cc == "BD":  # the calculator follows Muslim law as applied in Bangladesh
        # "My husband died": the woman asking is his surviving wife, even when the model forgot to count her.
        wives = inh.wives or (1 if inh.deceased == "husband" else 0)
        fam = Family(deceased=inh.deceased if inh.deceased != "other" else "other", wives=wives,
                     husband=inh.husband, sons=inh.sons, daughters=inh.daughters, father=inh.father_alive,
                     mother=inh.mother_alive, siblings=inh.siblings, land=inh.land_amount, unit=inh.land_unit)
        res, why = compute(fam) if inh.deceased != "other" else (None, "other relative: ask legal aid")
        if res:
            result.calculation = describe(res, lang, inh.land_unit)
            result.reply += "\n\n" + result.calculation
            result.reply_en += "\n\n" + describe(res, "en", inh.land_unit)
            if result.intent != "RIGHTS":
                result.intent = "RIGHTS"
        elif not why.startswith("need"):
            result.reply += "\n\n" + REFER_TO_LAWYER.get(lang, REFER_TO_LAWYER["en"])
            result.reply_en += "\n\n" + REFER_TO_LAWYER["en"]
    if parsed.document:
        fields = {f.name.strip().lower(): f.value for f in parsed.document.fields}
        doc = render_document(pack, parsed.document.type, fields, lang, uid)
        if doc:
            result.document = doc
            result.reply += "\n\n" + INTRO.get(doc["language"], INTRO["en"])
            result.reply_en += "\n\n" + INTRO["en"]


KIND_LABEL = {"danger": "", "self_harm": " · ⚠️ SELF-HARM RISK", "harm_intent": " · ⚠️ talks about hurting someone",
              "person": " · asked to talk to a person"}
KIND_MESSAGE = {"danger": "escalate", "self_harm": "escalate_self_harm", "harm_intent": "escalate_harm_intent",
                "person": "escalate"}

HELPER_UNCONFIRMED = {
    "bn": "সহায়তাকর্মীর কাছে বার্তা পৌঁছেছে কি না নিশ্চিত নয়। এখন বিপদে থাকলে স্থানীয় জরুরি সেবার সঙ্গে যোগাযোগ করুন।",
    "en": "Delivery to a helper could not be confirmed. If there is immediate danger, contact local emergency services.",
    "sw": "Haijathibitishwa kuwa arifa imefika kwa msaidizi. Ikiwa kuna hatari ya haraka, wasiliana na huduma za dharura za eneo lako.",
    "es": "No se pudo confirmar la entrega del aviso. Si hay peligro inmediato, llame a los servicios de emergencia locales.",
}
HARM_REFUSAL = {"bn": "কাউকে ক্ষতি করার বিষয়ে আমি সাহায্য করতে পারি না।", "en": "I can't help with hurting anyone.",
                "sw": "Siwezi kusaidia kumdhuru mtu yeyote.", "es": "No puedo ayudar a hacerle daño a nadie."}

COUNTRY_NAMES = {"BD": "Bangladesh", "KE": "Kenya", "MX": "Mexico"}


def _sense_danger(text: str, ai_answered: bool) -> str | None:
    """'self_harm' or 'danger' when HerEvo Sense is sure this is violence or wanting to die, right now. Thresholds
    chosen on the development data (not the final test set): about 1 false alarm in 120 messages at 0.7, 1 in 250 at
    0.9."""
    try:
        from . import sense
        s = sense.read(text)
    except Exception:  # noqa: BLE001 - the model is an extra layer; never let it break a reply
        return None
    if not s or s["urgency"] != "now" or s["moment"] != "safety" or s["urgency_p"] < (0.9 if ai_answered else 0.7):
        return None
    return "self_harm" if s["kind"] == "none" else "danger"


def _escalate(uid, channel, cc, district, lang, pack, *, reason, message, answered_by, kind="danger") -> TurnResult:
    eid = db.add_escalation(uid, channel, reason, kind)
    if kind == "danger":  # the evidence map counts threats to her, not other kinds of cases
        db.add_case(cc, district, "SAFETY", "safety_threats")
    prefix = "[TEST MODE · made-up message] " if get_settings().is_test else ""
    alert = (f"{prefix}🔴 HerEvo safety case #{eid}{KIND_LABEL.get(kind, '')}\nCountry: {cc}  District: {district or 'unknown'}  Channel: {channel}\n"
             f"Language: {lang}\nShe said: {message[:500]}\n\n" +
             "👉 Swipe to reply to this message (or /reply " + f"{eid} <message>). End the case: /close {eid}" +
             ("" if channel.startswith("telegram") else "\nShe wrote on the website; she sees replies while her page is open."))
    sent = get_notifier().notify_helper(alert)
    if not sent:
        log.error("escalation %s could not alert a helper", eid)
    elif kind != "harm_intent":  # the helper desk: an English translation, and three one-tap first replies
        from . import desk
        desk.for_helper(uid, eid, message)
        desk.post_card(eid, uid, message, kind, cc)
    key = KIND_MESSAGE.get(kind, "escalate")
    key = key if key in pack["messages"] else "escalate"
    if kind in ("self_harm", "danger"):  # talk with her, in this moment, until the helper is there
        text_r, how = crisis_mod.reply(kind, message, lang, cc, "coming" if sent else "none",
                                       db.recent_turns(uid, limit=6, hours=3))
        log.info("crisis reply for case %s written by %s", eid, how)
        return TurnResult(reply=text_r, reply_en=text_r if lang == "en" else _msg(pack, key, "en"), intent="SAFETY",
                          confidence=None, safety="ESCALATE", answered_by=answered_by, escalation_id=eid,
                          gap="safety_threats" if kind == "danger" else None, helper_alerted=bool(sent))

    def reply(language):
        if sent:
            return _msg(pack, key, language)
        prefix = HARM_REFUSAL[language] + " " if kind == "harm_intent" else ""
        return prefix + HELPER_UNCONFIRMED[language]
    return TurnResult(reply=reply(lang), reply_en=reply("en"), intent="SAFETY",
                      confidence=None, safety="ESCALATE", answered_by=answered_by, escalation_id=eid,
                      gap="safety_threats" if kind == "danger" else None, helper_alerted=bool(sent))


def _finish(result: TurnResult, uid, channel, lang, text, t0, model) -> TurnResult:
    result.latency_ms = int((time.monotonic() - t0) * 1000)
    result.language = detect_language(text)
    result.reply_language = lang
    result.model = model
    db.log_turn({"user_id": uid, "channel": channel, "language": lang, "intent": result.intent,
                 "confidence": result.confidence, "safety": result.safety,
                 "cited_ids": [c.id for c in result.citations], "answered_by": result.answered_by,
                 "model": model, "latency_ms": result.latency_ms, "message": text, "reply": result.reply,
                 "steps": result.steps or None, "law_country": result.case_country})
    return result
