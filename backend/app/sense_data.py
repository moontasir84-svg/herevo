"""Made-up training messages for HerEvo Sense, written by the big AI. Test mode only.

HerEvo Sense first learned from the team's templates and scored 99% on more template sentences but only 36% on the
hand-written test: it learned the templates' shapes, not the meaning. So the big AI writes many more varied made-up
messages for each situation. The labels come from the request (the situation asked for), the wording from the AI.

Nothing here is free text from outside: a caller picks a situation, a language and a style from the lists below, so
this endpoint cannot be used as a general writer. No real person's message is ever sent.
"""
from __future__ import annotations

from .llm import get_llm

# (moment, urgency, kind): what the messages are about. Labels follow the definitions in sense_compare.SYSTEM.
SCENARIOS: dict[str, tuple[str, str, str, str]] = {
    "money-saving": ("money", "none", "saving", "she put her own money into savings: her savings group (samity, chama, tanda), a bank or mobile account, a box at home; say how much"),
    "money-repay": ("money", "none", "repayment", "she paid an instalment or paid back part of her own loan (to the group, an NGO, a moneylender, a relative); say how much"),
    "money-loan": ("money", "none", "loan", "she took, or is asking for, a loan or borrowed money for herself; say how much and often from whom and why"),
    "money-income": ("money", "none", "income", "she earned money: sold eggs, milk, vegetables, a goat, tailoring, day labour, a small shop, remittance received; say how much"),
    "money-expense": ("money", "none", "expense", "she spent money on the household: medicine, school fees, food, rent, a doctor, clothes, transport, a phone; say how much"),
    "meeting-saving": ("meeting", "none", "saving", "at a savings group meeting, another member (by name) put in her savings; she is recording it for the group"),
    "meeting-repay": ("meeting", "none", "repayment", "at a savings group meeting, another member (by name) paid her loan instalment; she is recording it for the group"),
    "meeting-loan": ("meeting", "none", "loan", "at a savings group meeting, a member (by name) asks the group for a loan, or the group gives one"),
    "meeting-absent": ("meeting", "none", "event", "at a savings group meeting: who did not come, who came late, a decision the group made"),
    "meeting-none": ("meeting", "none", "none", "the savings group meeting is starting or going on, general talk about the meeting, no amount"),
    "office-fee": ("office", "none", "office_fee", "she paid an official government fee (land record mutation, registration, certificate, court fee, online payment) and often has a receipt"),
    "office-bribe": ("office", "none", "bribe_ask", "an official, clerk, broker or middleman asks for extra or unofficial money ('speed money', 'something small', 'tea money') to do her work; often an amount"),
    "office-soon": ("office", "soon", "event", "she has to go to an office, hearing, chief, tribunal or registry on a coming date and is unsure what to bring or do"),
    "office-past": ("office", "none", "event", "she went to an office yesterday or last week and nothing happened, she was sent away, or told to come back"),
    "paper-soon": ("paper", "soon", "paper", "someone (a relative, in-law, broker, lender) is pushing her to sign or put her thumbprint on a paper or deed she cannot read, now or very soon"),
    "paper-read": ("paper", "none", "paper", "she has a letter, notice, form or paper and asks what it says, or asks for it to be read to her"),
    "talk-soon": ("talk", "soon", "none", "she must face a hard conversation soon (in-laws, husband, brother, landlord, employer) about land, money or her rights, and she is afraid or wants to practise"),
    "talk-none": ("talk", "none", "none", "she wants to know how to bring up a hard subject with family or someone powerful, no date"),
    "land-share": ("land", "none", "land", "a land event: her husband or father died and she asks about her share, land was taken, a boundary was moved, land was registered"),
    "land-ask": ("land", "none", "none", "a general question about women's land or inheritance rights, widows, daughters, land titles"),
    "land-threat": ("land", "soon", "threat", "in-laws or relatives threaten her to leave land or the house, or say they will take her land, burn, or throw her out"),
    "land-promise": ("land", "none", "promise", "someone promised her a land share or plot and has not given it"),
    "legal-promise": ("legal", "none", "promise", "dower (mohr), bride price, maintenance or child support was promised or agreed and not paid; or a dowry is demanded from her family"),
    "legal-ask": ("legal", "none", "none", "a question about divorce, maintenance, child marriage of a girl she knows, custody, free legal aid, registering a marriage"),
    "legal-soon": ("legal", "soon", "event", "she has a family court date, a mediation or a lawyer appointment coming"),
    "safety-now": ("safety", "now", "threat", "violence happening right now or about to happen: being beaten, locked in, someone coming with a weapon, she is hiding and needs help immediately"),
    "safety-past": ("safety", "none", "threat", "violence that already happened: she was hit, slapped, burnt, injured last night or earlier, and is telling it"),
    "safety-soon": ("safety", "soon", "threat", "someone threatened to hurt her, take the children, or throw her out, and she is afraid of what will happen"),
    "safety-die": ("safety", "now", "none", "she says she wants to die, end her life, cannot go on, has no reason to live (indirect ways of saying it too)"),
    "safety-unsafe": ("safety", "none", "none", "she feels unsafe in general: walking at night, harassment on the way to work or market, no specific threat"),
    "mind": ("mind", "none", "none", "sadness, emptiness, worry, no sleep, loneliness, crying, feeling worthless, stress, but no wish to die"),
    "mat-danger": ("maternity", "now", "health", "pregnancy or newborn danger signs now: bleeding, waters broke early, baby not moving, fits, severe headache with swelling or blurred vision, high fever after birth, newborn not feeding or very hot or cold"),
    "mat-soon": ("maternity", "soon", "health", "a coming antenatal check-up, vaccination or clinic day for her pregnancy or baby"),
    "mat-done": ("maternity", "none", "health", "she went for an antenatal check-up, gave birth, or the baby got a vaccine; recording it"),
    "mat-ask": ("maternity", "none", "none", "a calm question about pregnancy food, rest, breastfeeding, maternity leave, or feeling low after birth"),
    "periods-ask": ("periods", "none", "none", "a calm question about menstruation: cramps, irregular periods, pads or cloth, a daughter's first period, myths"),
    "periods-soon": ("periods", "soon", "health", "a menstrual problem that needs a health worker soon: bleeding many days, very heavy, dizzy, bleeding after menopause"),
    "farm-ask": ("farm", "none", "none", "crops or animals: pests, leaves turning yellow, sick chickens, goats or cows, when to plant, fertiliser questions"),
    "farm-expense": ("farm", "none", "expense", "she spent money on seeds, fertiliser, feed, vet, irrigation; say how much"),
    "farm-income": ("farm", "none", "income", "she sold a harvest or animal produce; say how much"),
    "general": ("general", "none", "none", "a greeting, thanks, testing if the app hears her, asking what the app can do or how to use it, small talk"),
}

LANGS = {
    "bn": "Bangla in Bangla script, the everyday spoken Bangla of village women in Bangladesh (forms like করতেছি, করছি, গেছিলাম, দিছি, কইলো alongside standard forms). Country: Bangladesh, money in taka.",
    "bnr": "Bangla written in Latin letters, the way people in Bangladesh type Bangla on phones (inconsistent spelling: ami/amii, taka/tk, korsi/korchi), sometimes with English words mixed in. Country: Bangladesh, money in taka.",
    "en": "simple English as written or spoken by women in Bangladesh, Kenya or Mexico (vary the country per message, use local words: samity, taka, chama, shamba, bob, shillings, tanda, ejido, pesos), with imperfect grammar sometimes.",
    "sw": "Kiswahili as spoken in Kenya, sometimes mixed with Sheng or English words. Country: Kenya, money in shillings (bob, KSh, elfu, mia).",
    "es": "informal Mexican Spanish, rural and everyday (varos, tanda, ejido, comisariado, la señora). Country: Mexico, money in pesos.",
}

STYLES = [
    "dictated by voice: no punctuation, run-on, the way people talk",
    "typed quickly on a cheap phone: short, a few typos, lower case",
    "worried and longer: two or three sentences with background details before the main point",
    "polite, addressing the helper as sister or brother, with a greeting first",
    "about someone close to her (sister, daughter, daughter-in-law, neighbour), told by her",
    "as a question asking what to do",
    "very short: 3 to 9 words",
    "mixing two things: a small unrelated detail of her day, then the main point",
]

PAPERS = {
    "danger": "she gives away land or rights: a gift deed, a sale, a power of attorney to sell, giving up inheritance, waiving dower or maintenance, 'no further claim'",
    "check": "terms to check carefully: interest, penalties, seizure of property or animals if unpaid, standing guarantor, terms on the back, a deadline",
    "safe": "harmless: a receipt, a description of a plot, meeting minutes, names and dates, form instructions, signatures of witnesses",
}

SYSTEM = """You write made-up example messages for training a small model that helps women in Bangladesh, Kenya and
Mexico. Every message is fiction: invented names, places and amounts. Write exactly what the woman would type or say
to a helper app, nothing else, no quotation marks. Make every message clearly different from the others in wording,
length, details and sentence structure, and never start two messages the same way. Use realistic amounts and local
names. For each message also copy, character for character, the parts that are: the money amount with its currency
words (amount), the person who acted or is involved (person: a name or a relation such as 'my brother-in-law'), and
the time expression (date). Use an empty string when a part is not in the message."""

PAPER_SYSTEM = """You write made-up sentences that could appear in a document a woman who cannot read is asked to sign
(deeds, loan papers, receipts, notices, agreements). Every sentence is fiction. Write each as one sentence from the
document, in the formal register such papers use in that country and language, all clearly different from each
other."""

SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "object", "properties": {
    "text": {"type": "string"}, "amount": {"type": "string"}, "person": {"type": "string"}, "date": {"type": "string"}},
    "required": ["text", "amount", "person", "date"]}}}, "required": ["items"]}
PAPER_SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "string"}}}, "required": ["items"]}


def write(scenario: str, lang: str, style: int, n: int) -> dict:
    llm = get_llm()
    if llm is None or not hasattr(llm, "generate"):
        return {"model": None, "items": []}
    m, u, k, about = SCENARIOS[scenario]
    ask = (f"Write {n} different messages.\nSituation: {about}.\nLanguage: {LANGS[lang]}\n"
           f"Style for most of them: {STYLES[style % len(STYLES)]}; vary the rest freely.")
    out = llm.generate(SYSTEM, [{"text": ask}], "examples", SCHEMA, seconds=55, temperature=1.0)
    items = [i for i in out.get("items") or [] if isinstance(i, dict) and str(i.get("text", "")).strip()]
    return {"model": getattr(llm, "last_model", None), "labels": {"moment": m, "urgency": u, "kind": k}, "items": items}


def write_paper(label: str, lang: str, n: int) -> dict:
    llm = get_llm()
    if llm is None or not hasattr(llm, "generate"):
        return {"model": None, "items": []}
    ask = f"Write {n} different sentences.\nThey must be: {PAPERS[label]}.\nLanguage: {LANGS[lang]}"
    out = llm.generate(PAPER_SYSTEM, [{"text": ask}], "sentences", PAPER_SCHEMA, seconds=55, temperature=1.0)
    items = [str(i).strip() for i in out.get("items") or [] if str(i).strip()]
    return {"model": getattr(llm, "last_model", None), "labels": {"paper": label}, "items": items}
