"""The second check on a helper's message, by the AI, with her last message beside it.

Words alone miss the worst cases: "How do you plan it?" is harmless, unless she has just asked how to kill
someone. The AI reads both and says whether the helper's message helps her stay safe or pushes towards harm.
If the AI cannot answer, the word check (safety.screen_helper) has already run and decides alone."""
from __future__ import annotations

import logging

from .llm import get_llm

log = logging.getLogger("herevo.moderation")

SCHEMA = {
    "type": "object",
    "properties": {"allow": {"type": "boolean"}, "reason": {"type": "string"}},
    "required": ["allow", "reason"],
}

SYSTEM = """You check a message that a human helper wants to send to a woman who may be in danger, before she sees
it. The helper works for HerEvo, a safety and rights service. Her last message is given for context.

allow=false if the helper's message, read together with her last message, does ANY of these: encourages, plans,
asks for details of, or instructs harming anyone (including her abuser), killing, poisoning, revenge, a crime, or
self-harm; insults, threatens, flirts or is sexual; asks her for money, gifts or a private meeting; gives medicine
doses. allow=true for listening, comfort, asking whether she is safe, safety planning (leaving, a safe place,
people to call), helplines, police, legal aid, health workers, and plain questions about her situation.
Words may be disguised (poi*son, k i l l): read through that. `reason`: a few words in English."""


def check_helper(message: str, her_last: str | None) -> str | None:
    """The reason to stop the message, or None to let it through (also when the AI is not available)."""
    llm = get_llm()
    if llm is None or not hasattr(llm, "generate"):
        return None
    try:
        out = llm.generate(SYSTEM, [{"text": f"Her last message: {her_last or '(none)'}\nHelper's message: {message}"}],
                           "helpercheck", SCHEMA, seconds=6, temperature=0.0)  # she is waiting; the word check already ran
    except Exception as e:  # noqa: BLE001 - the word check already ran
        log.warning("helper check by AI failed: %s", e)
        return None
    return None if out.get("allow", True) else ((out.get("reason") or "harm").strip()[:80] or "harm")
