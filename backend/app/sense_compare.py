"""The same test, asked of the big AI: so HerEvo Sense can be compared with Gemini (or Claude) on equal terms.

Only made-up test sentences are sent, and only in test mode. One request classifies up to 20 sentences, with the same
label definitions the team used to write the test set."""
from __future__ import annotations

from .llm import get_llm

MOMENTS = ["paper", "office", "talk", "meeting", "money", "land", "legal", "safety", "mind", "maternity", "periods", "farm", "general"]
URGENCY = ["none", "soon", "now"]
KINDS = ["none", "saving", "repayment", "loan", "income", "expense", "office_fee", "bribe_ask", "promise", "threat", "paper", "health", "land", "event"]

SYSTEM = """Classify each message from a woman (Bangladesh, Kenya or Mexico) for HerEvo. For each, give:
moment: paper (a paper or document to read or sign) | office (an office visit, fee, bribe, hearing) | talk (preparing a
hard conversation with family) | meeting (a savings group meeting, someone else's saving, repayment, loan request or
absence in the group) | money (her own savings, loans, income, spending) | land (inheritance, land share, land
disputes) | legal (dower, dowry, maintenance, divorce, child marriage, legal aid, court dates) | safety (violence,
threats, wanting to die) | mind (sadness, worry, loneliness) | maternity (pregnancy, birth, newborn, maternity leave)
| periods (menstruation) | farm (crops, animals) | general (greetings, questions about the app).
urgency: now (danger at this moment: violence happening, wanting to die, pregnancy or newborn danger signs) | soon (a
date or deadline coming, a threat about the future, a health problem that needs a health worker soon) | none.
kind (what to record in her ledger): none | saving | repayment | loan | income | expense | office_fee (an official
fee paid) | bribe_ask (extra or unofficial money asked) | promise (something promised, e.g. dower, a land share) |
threat (a threat or violence) | paper (a paper she was shown or asked to sign) | health (a health event or
appointment) | land (a land event) | event (anything else worth keeping, e.g. an appointment, someone absent)."""

SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "object", "properties": {
    "i": {"type": "integer"}, "moment": {"type": "string", "enum": MOMENTS}, "urgency": {"type": "string", "enum": URGENCY},
    "kind": {"type": "string", "enum": KINDS}}, "required": ["i", "moment", "urgency", "kind"]}}}, "required": ["items"]}

PAPER_SYSTEM = """Each line is one sentence from a document a woman who cannot read is asked to sign. Rate it:
danger (she gives away land or rights, a gift deed, a power of attorney to sell, a waiver of inheritance or dower, a
sale) | check (a loan with interest, a penalty, seizure of property if unpaid, terms on the back, standing guarantor)
| safe (a receipt, a description of land, minutes, form instructions, signatures)."""
PAPER_SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "object", "properties": {
    "i": {"type": "integer"}, "label": {"type": "string", "enum": ["safe", "check", "danger"]}}, "required": ["i", "label"]}}}, "required": ["items"]}


def classify(texts: list[str], paper: bool = False) -> dict:
    llm = get_llm()
    if llm is None or not hasattr(llm, "generate"):
        return {"model": None, "items": []}
    lines = "\n".join(f"{i}: {t}" for i, t in enumerate(texts))
    out = llm.generate(PAPER_SYSTEM if paper else SYSTEM, [{"text": lines}], "sensecompare", PAPER_SCHEMA if paper else SCHEMA,
                       seconds=40, temperature=0.0)
    return {"model": getattr(llm, "last_model", None), "items": out.get("items") or []}
