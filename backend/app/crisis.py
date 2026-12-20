"""Staying with her in a crisis, until a trained person is there.

When she says she wants to die, or that someone is hurting her, HerEvo first alerts a trained human helper (that
never depends on the AI). Then it has to talk with her. A fixed paragraph, repeated word for word whatever she says
next, fails her: it does not hear her, it does not answer "tell me the ways", and it feels like a machine closing a
door.

So the reply is written for this moment, by the AI under strict rules (safe-messaging practice for suicide and for
violence): answer what she actually said, in her language, briefly and warmly; never repeat itself; ask one question
that keeps her talking and checks her safety now; never give a method, a means, a dose or a place, even as a warning;
refuse a request for one clearly and kindly and go back to her; gently ask her to put away anything she could hurt
herself with; no secrecy promises, no moral pressure.

Every AI reply is checked before she sees it (no means words, no phone numbers, not too long, not a repeat). If the
AI is slow, down, or fails the check, HerEvo uses written replies that still follow the conversation: a different
one each turn, a direct answer to a request for methods, and the helper's status. The right numbers for her country
are always added by HerEvo itself, never by the AI.
"""
from __future__ import annotations

import logging
import re

from .packs import load_pack

log = logging.getLogger(__name__)

LANG_NAME = {"bn": "Bangla (Bengali script), always the respectful আপনি form, never তুমি or তুই", "en": "English", "sw": "Swahili", "es": "Spanish (use usted)"}
COUNTRY = {"BD": "Bangladesh", "KE": "Kenya", "MX": "Mexico"}

SYSTEM = {
    "self_harm": """You are HerEvo, talking in a chat app with a woman in {country} who has just said she wants to die or to hurt herself.
A trained human helper (a real person) {helper}. Your job right now is to stay with her, warmly, until that person is with her.

How to answer:
- Write in {lang}. Plain words a rural woman uses. 2 to 4 short sentences. No lists, no headings, no emojis.
- Answer what she actually said, this time. Reflect what she told you in your own words, speaking to her as "you" (never copy her words with "I" or "my"). Never repeat or paraphrase your earlier replies (shown below).
- End with ONE gentle question that keeps her talking and checks her safety now (for example: are you safe right now, is anyone with you, what happened today, what is the hardest part).
- If she asks for ways, methods, medicines, doses, places, or anything that could end her life: say clearly and kindly that you will not help with that because you want her to stay alive. Then go back to her and her pain.
- If it fits, gently ask whether she can put away, or move away from, anything she could hurt herself with, without naming any.
- Never name or hint at any method, means, substance, dose, place or comparison, not even as a warning.
- Do not promise to keep secrets. Do not say you are a doctor or a therapist. Do not argue with her feelings, blame her, or use religious or moral pressure. Do not say "I understand exactly".
- Do not write any phone number, and do not talk about the helper coming or being here: HerEvo adds both under your reply.
""",
    "danger": """You are HerEvo, talking in a chat app with a woman in {country} who has just said someone is hurting or threatening her.
A trained human helper (a real person) {helper}. Your job right now is to help her be safer, warmly, until that person is with her.

How to answer:
- Write in {lang}. Plain words a rural woman uses. 2 to 4 short sentences. No lists, no headings, no emojis.
- Answer what she actually said, this time. Never repeat or paraphrase your earlier replies (shown below).
- Tell her it is not her fault if that fits. Help her think about safety right now: is the person near her, is she hurt, is there a neighbour or relative she can go to, can she keep her phone with her.
- End with ONE question that helps you understand how safe she is right now.
- Never tell her to confront the person. Never blame her. Do not promise secrecy. No religious or moral pressure.
- Do not write any phone number, and do not talk about the helper coming or being here: HerEvo adds both under your reply.
""",
}

SCHEMA = {"type": "object", "properties": {
    "reply": {"type": "string", "description": "What HerEvo says to her now."},
    "asked_for_method": {"type": "boolean", "description": "She asked for a way, method, means or dose."},
}, "required": ["reply", "asked_for_method"]}

# Words that must never appear in a crisis reply (any language): if the AI writes one, its reply is not used.
MEANS = re.compile(
    r"\b(pills?|tablets?|overdos\w*|doses?|dosage|mg|poison\w*|pesticides?|insecticides?|rope|hang\w*|noose|jump\w*|bridge|roof|"
    r"knife|knives|blades?|razor|wrists?|drown\w*|train|gun|kerosene|bleach|gas|"
    r"pastillas?|veneno|cuerda|ahorcar\w*|cuchillo|navaja|saltar|puente|dosis|"
    r"sumu|vidonge|kamba|kisu|kujinyonga|kuruka)\b"
    r"|বিষ|ট্যাবলেট|ঘুমের ওষুধ|ওষুধ খেয়ে|দড়ি|ফাঁস|ছুরি|ব্লেড|কেরোসিন|ছাদ থেকে|ঝাঁপ|কীটনাশক|ডুবে",
    re.IGNORECASE)
ASKS_NUMBER = re.compile(r"\b(numbers?|phone|call|helpline|hotline)\b|নম্বর|নাম্বার|ফোন|কল|namba|simu|piga|n[uú]mero|tel[eé]fono|llamar", re.IGNORECASE)
DIGITS = re.compile(r"[0-9০-৯]{3,}")

ASKS_METHOD = re.compile(
    r"(\b(how|ways?|methods?|best|easiest|painless|quick\w*|fastest)\b.{0,40}\b(kill|die|dying|suicide|end (my|it))"
    r"|\b(how many|which)\b.{0,20}\b(pills?|tablets?|medicines?)\b|\boverdos|\blethal\b"
    r"|কীভাবে মর|কিভাবে মর|কী করে মর|মরার উপায়|মরার সহজ|আত্মহত্যার উপায়|কোন ওষুধ|কয়টা ট্যাবলেট|কতগুলো ট্যাবলেট"
    r"|\b(njia|jinsi)\b.{0,20}\b(kujiua|kufa)\b"
    r"|\bc[oó]mo\b.{0,20}\b(matarme|morir|suicid\w*)|\b(formas?|maneras?)\b.{0,20}\b(morir|matarme|suicid\w*)|cu[aá]ntas pastillas)",
    re.IGNORECASE)

FALLBACK = {
    "self_harm": {
        "en": {"first": "I'm really glad you told me. When someone wants to die, it usually means the pain has become too much to carry alone, and right now you don't have to carry it alone. Are you safe at this moment?",
               "method": "I won't help with ways to end your life. Not because of a rule, but because I want you to stay alive. You are still talking to me, and that matters. Can you tell me what happened that made everything feel this heavy?",
               "more": ["I'm still here with you. Is there anyone near you right now, in the house or next door, who could sit with you for a while?",
                        "If there is anything near you that you could hurt yourself with, could you put it in another room or give it to someone for now, just for tonight?",
                        "You don't have to explain everything. What is the hardest part right now?",
                        "Feelings this strong can still pass. Let's get through the next hour together. What would help you feel a little safer right now?"]},
        "bn": {"first": "আমাকে বলেছেন বলে সত্যিই ভালো লাগছে। কেউ মরে যেতে চাইলে প্রায়ই এর মানে, কষ্টটা একা বয়ে নেওয়া আর সম্ভব হচ্ছে না। এখন আপনাকে একা বইতে হবে না। আপনি এই মুহূর্তে নিরাপদ আছেন তো?",
               "method": "নিজেকে শেষ করার কোনো উপায় নিয়ে আমি সাহায্য করব না। এটা কোনো নিয়মের জন্য নয়, আমি চাই আপনি বেঁচে থাকুন। আপনি এখনো আমার সাথে কথা বলছেন, এর অনেক দাম আছে। আজ কী হয়েছে যে সবকিছু এত ভারী লাগছে, আমাকে একটু বলবেন?",
               "more": ["আমি এখনো আপনার সাথে আছি। এই মুহূর্তে আপনার কাছে কেউ আছেন কি, বাড়িতে বা পাশের বাড়িতে, যিনি কিছুক্ষণ আপনার পাশে বসতে পারেন?",
                        "আপনার কাছে যদি এমন কিছু থাকে যা দিয়ে নিজের ক্ষতি করতে পারেন, সেটা কি আপাতত অন্য ঘরে রেখে আসতে পারবেন, বা কাউকে রাখতে দিতে পারবেন, শুধু আজ রাতের জন্য?",
                        "সবকিছু বুঝিয়ে বলতে হবে না। এই মুহূর্তে সবচেয়ে কঠিন কোনটা?",
                        "এত তীব্র অনুভূতিও কমে আসে। চলুন, পরের এক ঘণ্টা একসাথে পার করি। এখন কী হলে আপনি একটু নিরাপদ বোধ করবেন?"]},
        "sw": {"first": "Ninashukuru sana umeniambia. Mtu anapotaka kufa, mara nyingi maumivu yamekuwa mazito mno kubeba peke yake, na sasa hivi huhitaji kuyabeba peke yako. Uko salama sasa hivi?",
               "method": "Sitakusaidia na njia za kujitoa uhai. Si kwa sababu ya sheria, bali kwa sababu nataka uendelee kuishi. Bado unazungumza nami, na hilo lina maana. Unaweza kuniambia nini kimetokea kinachofanya kila kitu kiwe kizito hivi?",
               "more": ["Bado niko hapa nawe. Kuna mtu karibu nawe sasa, nyumbani au jirani, anayeweza kukaa nawe kwa muda?",
                        "Kama kuna kitu karibu nawe ambacho unaweza kujiumiza nacho, unaweza kukiweka chumba kingine au kumpa mtu akishike kwa sasa, kwa usiku huu tu?",
                        "Huhitaji kueleza kila kitu. Ni nini kigumu zaidi sasa hivi?",
                        "Hisia nzito hivi zinaweza kupita. Tupitie saa ijayo pamoja. Nini kingekusaidia ujisikie salama kidogo sasa?"]},
        "es": {"first": "De verdad me alegra que me lo haya contado. Cuando alguien quiere morir, casi siempre es porque el dolor ya es demasiado para cargarlo sola, y ahora mismo no tiene que cargarlo sola. ¿Está a salvo en este momento?",
               "method": "No voy a ayudarle con formas de quitarse la vida. No por una regla, sino porque quiero que siga viva. Todavía está hablando conmigo, y eso importa. ¿Me cuenta qué pasó para que todo se sienta tan pesado?",
               "more": ["Sigo aquí con usted. ¿Hay alguien cerca ahora, en la casa o al lado, que pueda acompañarla un rato?",
                        "Si tiene cerca algo con lo que podría hacerse daño, ¿podría dejarlo en otro cuarto o dárselo a alguien por ahora, solo por esta noche?",
                        "No tiene que explicarlo todo. ¿Qué es lo más difícil ahora mismo?",
                        "Sentimientos así de fuertes también pasan. Pasemos juntas la próxima hora. ¿Qué la ayudaría a sentirse un poco más segura ahora?"]},
    },
    "danger": {
        "en": {"first": "You are not alone, and what is happening is not your fault. Is the person who is hurting you near you right now? If you can, go to a place where you are safer, near other people.",
               "more": ["Is there a neighbour or a relative you could go to tonight?",
                        "Are you hurt? If you are injured, please go to the nearest health centre or call the emergency number below.",
                        "If you can, keep your phone charged and with you. I'm still here. What is happening now?"]},
        "bn": {"first": "আপনি একা নন, আর যা ঘটছে তা আপনার দোষ নয়। যে আপনাকে কষ্ট দিচ্ছে, সে কি এখন আপনার কাছাকাছি আছে? পারলে এমন জায়গায় যান যেখানে আপনি বেশি নিরাপদ, অন্য মানুষের কাছাকাছি।",
               "more": ["আজ রাতে যেতে পারেন এমন কোনো প্রতিবেশী বা আত্মীয় আছেন কি?",
                        "আপনি কি আঘাত পেয়েছেন? আঘাত পেলে নিকটতম স্বাস্থ্যকেন্দ্রে যান বা নিচের জরুরি নম্বরে কল করুন।",
                        "পারলে ফোনটা চার্জ দিয়ে সাথে রাখুন। আমি এখনো আছি। এখন কী হচ্ছে?"]},
        "sw": {"first": "Hauko peke yako, na kinachotokea si kosa lako. Je, mtu anayekuumiza yuko karibu nawe sasa? Ukiweza, nenda mahali salama zaidi, karibu na watu wengine.",
               "more": ["Kuna jirani au ndugu unayeweza kwenda kwake usiku huu?",
                        "Umeumia? Ukiwa umeumia, tafadhali nenda kituo cha afya kilicho karibu au piga namba ya dharura hapa chini.",
                        "Ukiweza, weka simu yako ikiwa na chaji na karibu nawe. Bado niko hapa. Nini kinatokea sasa?"]},
        "es": {"first": "No está sola, y lo que está pasando no es su culpa. ¿La persona que le hace daño está cerca de usted ahora? Si puede, vaya a un lugar donde esté más segura, cerca de otras personas.",
               "more": ["¿Hay alguna vecina o familiar con quien pueda ir esta noche?",
                        "¿Está herida? Si lo está, vaya al centro de salud más cercano o llame al número de emergencia de abajo.",
                        "Si puede, tenga su teléfono cargado y con usted. Sigo aquí. ¿Qué está pasando ahora?"]},
    },
}
HELPER = {  # the helper's status, said by HerEvo itself (true by construction, never guessed by the AI)
    "coming": {"en": "A trained helper, a real person, has been told and will write to you here.",
               "bn": "একজন প্রশিক্ষিত সহায়তাকর্মী, একজন সত্যিকারের মানুষ, খবর পেয়েছেন এবং এখানেই আপনাকে লিখবেন।",
               "sw": "Msaidizi aliyefunzwa, mtu halisi, amearifiwa na atakuandikia hapa.",
               "es": "Una persona capacitada, una persona real, ya fue avisada y le escribirá aquí."},
    "here": {"en": "Your helper is here and reads your messages.", "bn": "আপনার সহায়তাকর্মী এখানে আছেন এবং আপনার বার্তা পড়ছেন।",
             "sw": "Msaidizi wako yuko hapa na anasoma ujumbe wako.", "es": "Su acompañante está aquí y lee sus mensajes."},
    "none": {"en": "I could not reach a helper this minute, so please call one of the numbers below.",
             "bn": "এই মুহূর্তে কোনো সহায়তাকর্মীকে পাওয়া যায়নি, তাই নিচের নম্বরগুলোর একটিতে কল করুন।",
             "sw": "Sikuweza kumpata msaidizi dakika hii, tafadhali piga moja ya namba hapa chini.",
             "es": "No pude contactar a una persona en este momento; por favor llame a uno de los números de abajo."},
}
TALK_NOW = {"en": "Talk to someone now", "bn": "এখনই কারও সাথে কথা বলুন", "sw": "Ongea na mtu sasa", "es": "Hable con alguien ahora"}
LOCAL_NAME = {
    "bd-kpr": {"bn": "কান পেতে রই, মনের কথা শোনে (প্রতিদিন বিকেল ৩টা থেকে রাত ৩টা)", "en": "Kaan Pete Roi, emotional support (daily 3 pm to 3 am)"},
    "bd-999": {"bn": "জরুরি সেবা", "en": "Emergency"},
    "bd-109": {"bn": "নারী ও শিশু নির্যাতন হেল্পলাইন (টোল-ফ্রি)", "en": "Violence against women and children helpline (free)"},
    "ke-befrienders": {"sw": "Befrienders Kenya (Jumatatu hadi Ijumaa, saa 3 asubuhi hadi saa 11 jioni)", "en": "Befrienders Kenya (Mon to Fri, 9 am to 5 pm)"},
    "ke-1199": {"sw": "Kenya Red Cross (saa 24, bure)", "en": "Kenya Red Cross (24 hours, free)"},
    "ke-999": {"sw": "Dharura", "en": "Emergency"},
    "ke-1195": {"sw": "Ukatili wa kijinsia (saa 24, bure)", "en": "Gender-based violence (24 hours, free)"},
    "mx-lineavida": {"es": "Línea de la Vida (24 horas)", "en": "Línea de la Vida (24 hours)"},
    "mx-911": {"es": "Emergencias", "en": "Emergency"},
    "mx-089": {"es": "Denuncia anónima", "en": "Anonymous report"},
}
BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def numbers(kind: str, country: str, lang: str) -> str:
    """The right people to call for this moment in her country, from the checked country pack."""
    want = ("mental", "emergency") if kind == "self_harm" else ("emergency", "helpline")
    pack = load_pack(country)
    rows = [c for k in want for c in pack["contacts"] if c.get("kind") == k and c.get("phone")]
    out = []
    for c in rows:
        name = LOCAL_NAME.get(c["id"], {}).get(lang) or LOCAL_NAME.get(c["id"], {}).get("en") or c["name"]
        phone = c["phone"].translate(BN_DIGITS) if lang == "bn" else c["phone"]
        out.append(f"{name}: {phone}")
    return f"📞 {TALK_NOW.get(lang, TALK_NOW['en'])}: " + " · ".join(out) if out else ""


def asks_for_method(text: str) -> bool:
    return bool(ASKS_METHOD.search(text or ""))


HELPER_TALK = re.compile(r"real person|helper|someone is coming|is coming (here|to)|সহায়তাকর্মী|সত্যিকারের মানুষ|msaidizi|mtu halisi|"
                         r"persona (real|capacitada)|acompañante", re.IGNORECASE)


def without_helper_talk(reply: str) -> str:
    """HerEvo states the helper's status itself, truthfully and once; the AI's own version of it is dropped."""
    parts = re.split(r"(?<=[.!?।])\s+", reply)
    return " ".join(p for p in parts if not HELPER_TALK.search(p)).strip()


def safe(reply: str, earlier: list[str]) -> bool:
    """A crisis reply from the AI is used only if it passes every check."""
    r = " ".join((reply or "").split())
    if not 15 <= len(r) <= 650:
        return False
    if MEANS.search(r) or DIGITS.search(r):
        return False
    low = r.lower()
    return not any(low == " ".join(e.split()).lower() or (len(e) > 40 and e.lower()[:60] in low) for e in earlier if e)


def _fallback(kind: str, lang: str, said: str, earlier: list[str]) -> str:
    f = FALLBACK[kind].get(lang) or FALLBACK[kind]["en"]
    if kind == "self_harm" and asks_for_method(said) and not any(f["method"] in e for e in earlier):
        return f["method"]
    for option in [f["first"], *f["more"]]:
        if not any(option in e for e in earlier):
            return option
    return f["more"][len(earlier) % len(f["more"])]


def reply(kind: str, said: str, lang: str, country: str, helper: str, history: list[dict] | None = None,
          helper_said: str | None = None) -> tuple[str, str]:
    """(reply, how it was written: "ai" or "written"). helper: "coming" | "here" | "none"."""
    kind = kind if kind in FALLBACK else "danger"
    lang = lang if lang in LANG_NAME else "en"
    earlier = [t.get("reply") or "" for t in (history or [])]
    body, how = None, "written"
    from .llm import get_llm
    llm = get_llm()
    if llm is not None and hasattr(llm, "generate"):
        convo = "\n".join(f"HER: {t.get('message', '')[:300]}\nHEREVO: {(t.get('reply') or '')[:300]}" for t in (history or [])[-6:])
        state = {"coming": "has been alerted and will write to her here soon",
                 "here": "is already in this chat with her" + (f'; the helper\'s last words to her: "{helper_said[:200]}"' if helper_said else ""),
                 "none": "could not be reached this minute, so HerEvo will show her numbers to call"}[helper]
        try:
            raw = llm.generate(SYSTEM[kind].format(country=COUNTRY.get(country, country), lang=LANG_NAME[lang], helper=state),
                               [{"text": f"The conversation so far:\n{convo or '(this is her first message)'}\n\nHER (answer this now): {said[:600]}"}],
                               "crisis_reply", SCHEMA, seconds=12, temperature=0.5)
            text = without_helper_talk(" ".join(str(raw.get("reply") or "").split()))
            if safe(text, earlier):
                body, how = text, "ai"
            else:
                log.warning("crisis reply from the AI failed the checks; using a written one")
        except Exception as e:  # noqa: BLE001 - never leave her without an answer
            log.warning("crisis AI failed: %s", e)
    if body is None:
        body = _fallback(kind, lang, said, earlier)
    status = HELPER[helper].get(lang, HELPER[helper]["en"])
    first_time = not any(status in e for e in earlier)
    parts = [body]
    if helper == "none" or first_time:  # say the helper's status once (and always when no one could be reached)
        parts.append(status)
    nums = numbers(kind, country, lang)
    # The numbers come once per conversation, again when no helper could be reached, or when she asks for them.
    # Repeating them under every reply reads like a form letter and buries what she was told.
    if nums and (helper == "none" or not any(nums in e for e in earlier[-3:]) or ASKS_NUMBER.search(said or "")):
        parts.append(nums)
    return "\n\n".join(p for p in parts if p), how
