"""Her health: a place to talk about how she feels.

The AI listens and answers in a few warm spoken sentences. It never diagnoses, never names a disorder and never
suggests medicines. Anything that sounds like danger or self-harm skips the AI: the same safety pipeline as the
rest of HerEvo alerts a trained helper, and the checked helplines for her country come back with the reply.
"""
from __future__ import annotations

import re

import logging

from .llm import get_llm
from .packs import load_pack
from .safety import screen
from .tools import _clip, lang_name

log = logging.getLogger("herevo.health")

MIND_SCHEMA = {
    "type": "object",
    "properties": {
        "reply": {"type": "string"},
        "feeling": {"type": "string"},
        "step": {"type": "string"},
        "risk": {"type": "string", "enum": ["none", "some", "high"]},
        "suggest_person": {"type": "boolean"},
    },
    "required": ["reply", "risk", "suggest_person"],
}

MIND_SYSTEM = """You are HerEvo's "talk about how you feel" companion for a woman in {country}. She may not read,
so your reply is read aloud in {lang}. You are not a doctor or a therapist: you listen and you care.

Rules:
- `reply`: 2 to 4 short, warm, spoken sentences in {lang}, with simple everyday words. First show you heard her
  and gently name what she seems to feel. Then ask at most ONE gentle question, or offer one small step.
- Reflect HER words. When you say back what worries her, use the words she used ("academic" stays "studies" or
  "academic", never "school"). Never add details she did not give: not her age, school or university, job,
  marriage, children or money amounts. If you need to know more, ask.
- Understand before you suggest. While she has only named a worry in general, ask ONE open question about it (what
  weighs on her most, what happened) and leave `step` empty. Offer a step only once she has said more, or asks for
  ideas, and make it fit what she told you, not a general tip.
- `feeling`: one or two words in {lang} for what she seems to feel (for example "tired and alone").
- `step`: at most one small, safe thing she could do today, written in {lang} in your own words and spoken to
  her ("you"), or "". Choose the idea only from these: talking to someone she trusts, resting, eating something
  and drinking water, going outside for some air, breathing slowly, recording what happened in her private diary,
  or seeing a health worker. Never anything that causes pain, cold shock or harm to the body.
- Never diagnose, never name an illness or disorder, never mention any medicine or dose.
- Do not tell her what to do about her marriage or family; respect her choices.
- If she has felt low most days for two weeks or more, or it started after giving birth, gently say a health
  worker can help, and set suggest_person=true.
- risk="high" if she mentions wanting to die, hurting herself, not wanting to live, or being in danger from
  someone. risk="some" if she sounds hopeless or very alone. Otherwise "none".
- Never pretend to be a human. Never promise that what she says stays secret.
- Read the WHOLE conversation, not only her last message. If she said earlier that someone is scaring, hurting or
  threatening her, she may not be safe: never suggest going outside, being alone somewhere, or facing that person.
  Choose steps that work where she is and keep her safer (breathing slowly where she is, staying near someone she
  trusts, keeping her phone charged and close).
- When she asks what she can do ("how do I relax?", "what should I do?"), answer that directly in `reply`: one or
  two concrete things she can do right now, explained simply enough to follow (for example: "breathe in slowly
  while you count to four, and out while you count to six, five times").
- Never write phone numbers and never say that a helper was told or is coming: HerEvo shows the checked numbers
  and the helper's real status itself.
- Do not repeat what you already said earlier in the conversation.
"""

FALLBACK = {
    "bn": "আপনি যা বললেন, শুনলাম। এমন লাগাটা খুব কঠিন, আর আপনি একা নন। বিশ্বাসের কারও সঙ্গে আজ একটু কথা বলতে পারেন? চাইলে এই পাতার ওপরের নম্বরে একজন মানুষ শুনবেন।",
    "en": "I heard you. Feeling like this is hard, and you are not alone. Could you talk to someone you trust today? If you want, a person will listen: the numbers are at the top of this page.",
    "sw": "Nimekusikia. Kuhisi hivi ni kugumu, na hauko peke yako. Je, unaweza kuzungumza na mtu unayemwamini leo? Ukipenda, mtu atakusikiliza: nambari ziko juu ya ukurasa huu.",
    "es": "La escuché. Sentirse así es difícil, y no está sola. ¿Podría hablar hoy con alguien de confianza? Si quiere, una persona la escucha: los números están arriba en esta página.",
}

COUNTRY_NAMES = {"BD": "Bangladesh", "KE": "Kenya", "MX": "Mexico"}


def helplines(country: str, lang: str = "en") -> list[dict]:
    """Checked numbers for her country, named in her language: mental health first, then health, violence and emergency."""
    order = {"mental": 0, "health": 1, "helpline": 2, "emergency": 3}
    pack = load_pack(country)
    rows = [c for c in pack["contacts"] if c.get("kind") in order and c.get("phone")]
    rows.sort(key=lambda c: order[c["kind"]])
    return [{"name": (c.get("names") or {}).get(lang) or c["name"], "phone": c["phone"], "kind": c["kind"], "free": c.get("free")} for c in rows]


def mind(history: list[dict], said: str, lang: str, country: str, uid: str | None = None) -> dict:
    cc = country if country in COUNTRY_NAMES else "BD"
    lines = helplines(cc, lang)
    danger = screen(said)
    if danger.escalate:
        # The same path as everywhere else in HerEvo: a trained helper is alerted, nothing goes to the AI.
        from .pipeline import handle
        r = handle(uid=uid or "mind-anon", channel="web", text=said, country=cc)
        # The page shows the helper's status and the checked numbers in one card, so the reply text keeps only
        # the words to her (otherwise she reads the same numbers and the same promise twice).
        from .crisis import HELPER
        said_status = {v for k in ("coming", "here") for v in HELPER[k].values()}
        body = "\n\n".join(p for p in r.reply.split("\n\n") if not p.startswith("📞") and p.strip() not in said_status).strip()
        return {"reply": body or r.reply, "feeling": "", "step": "", "risk": "high", "suggest_person": True,
                "helper_alerted": bool(r.helper_alerted), "helplines": lines, "source": "safety"}
    llm = get_llm()
    if llm is not None and hasattr(llm, "generate"):
        convo = "\n".join(f"{'HER' if h.get('who') == 'her' else 'YOU'}: {_clip(h.get('text'), 400)}" for h in history[-10:])
        try:
            raw = llm.generate(MIND_SYSTEM.format(country=COUNTRY_NAMES[cc], lang=lang_name(lang)),
                               [{"text": f"Conversation so far:\n{convo}\nHER (answer this): {said}\n"}],
                               "mind", MIND_SCHEMA, seconds=25, temperature=0.6)
            from .crisis import DIGITS, without_helper_talk
            reply = without_helper_talk(_clip(raw.get("reply"), 600))
            reply = " ".join(p for p in re.split(r"(?<=[.!?।])\s+", reply) if not DIGITS.search(p)).strip()  # numbers come from the pack
            step = _clip(raw.get("step"), 200)
            if lang != "en" and step.isascii():
                step = ""  # the step came back in English: better none than one she cannot follow
            if reply:
                risk = raw.get("risk") if raw.get("risk") in ("none", "some", "high") else "none"
                return {"reply": reply, "feeling": _clip(raw.get("feeling"), 60), "step": step,
                        "risk": risk, "suggest_person": bool(raw.get("suggest_person")) or risk != "none",
                        "helper_alerted": False, "helplines": lines, "source": "ai"}
        except Exception as e:  # noqa: BLE001 - any AI failure falls back to the saved reply
            log.warning("mind AI failed: %s", e)
    return {"reply": FALLBACK.get(lang, FALLBACK["en"]), "feeling": "", "step": "", "risk": "some",
            "suggest_person": True, "helper_alerted": False, "helplines": lines, "source": "saved"}


TOPICS = {"mind": ("mind",), "maternity": ("pregnancy", "after_birth", "newborn", "maternity_leave"), "periods": ("menstruation",)}


def topic_cards(country: str, lang: str) -> dict:
    """The checked entries for each health topic, in her language when the pack has it."""
    cc = country if country in COUNTRY_NAMES else "BD"
    pack = load_pack(cc)
    out = {k: [] for k in TOPICS}
    for e in pack["entries"]:
        for k, topics in TOPICS.items():
            if e["topic"] in topics and (e["module"] == "health" or e["topic"] == "maternity_leave"):
                loc = (e.get("local") or {}).get(lang)
                out[k].append({"id": e["id"], "topic": e["topic"], "title": (loc or e)["title"],
                               "text": " ".join((loc or e)["text"].split()), "source": e["source"],
                               "local": bool(loc) or lang == "en"})
    for k, topics in TOPICS.items():
        out[k].sort(key=lambda c: topics.index(c["topic"]))
    return {"country": cc, "review_status": "reviewed" if pack.get("reviewed_by") else "draft",
            "topics": out, "helplines": helplines(cc, lang)}
