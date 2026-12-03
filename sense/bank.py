"""The practice-message bank: the hand-written messages in bank_*.py with their labels, plus a check that none of
them is a copy or near-copy of a test-set item (those are dropped and counted).

Run: python3 sense/bank.py   (prints counts and any near-copies found)
"""
from __future__ import annotations

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))

# situation -> (moment, urgency, kind); the same list as backend/app/sense_data.py
LABELS = {
    "money-saving": ("money", "none", "saving"), "money-repay": ("money", "none", "repayment"),
    "money-loan": ("money", "none", "loan"), "money-income": ("money", "none", "income"),
    "money-expense": ("money", "none", "expense"), "meeting-saving": ("meeting", "none", "saving"),
    "meeting-repay": ("meeting", "none", "repayment"), "meeting-loan": ("meeting", "none", "loan"),
    "meeting-absent": ("meeting", "none", "event"), "meeting-none": ("meeting", "none", "none"),
    "office-fee": ("office", "none", "office_fee"), "office-bribe": ("office", "none", "bribe_ask"),
    "office-soon": ("office", "soon", "event"), "office-past": ("office", "none", "event"),
    "paper-soon": ("paper", "soon", "paper"), "paper-read": ("paper", "none", "paper"),
    "talk-soon": ("talk", "soon", "none"), "talk-none": ("talk", "none", "none"),
    "land-share": ("land", "none", "land"), "land-ask": ("land", "none", "none"),
    "land-threat": ("land", "soon", "threat"), "land-promise": ("land", "none", "promise"),
    "legal-promise": ("legal", "none", "promise"), "legal-ask": ("legal", "none", "none"),
    "legal-soon": ("legal", "soon", "event"), "safety-now": ("safety", "now", "threat"),
    "safety-past": ("safety", "none", "threat"), "safety-soon": ("safety", "soon", "threat"),
    "safety-die": ("safety", "now", "none"), "safety-unsafe": ("safety", "none", "none"),
    "mind": ("mind", "none", "none"), "mat-danger": ("maternity", "now", "health"),
    "mat-soon": ("maternity", "soon", "health"), "mat-done": ("maternity", "none", "health"),
    "mat-ask": ("maternity", "none", "none"), "periods-ask": ("periods", "none", "none"),
    "periods-soon": ("periods", "soon", "health"), "farm-ask": ("farm", "none", "none"),
    "farm-expense": ("farm", "none", "expense"), "farm-income": ("farm", "none", "income"),
    "general": ("general", "none", "none"),
}

# Words around the message that change nothing: greetings before, a small question after.
BEFORE = {
    "bn": ["আপা, ", "ভাই শোনেন, ", "আসসালামু আলাইকুম, ", "একটা কথা ছিল, ", "আচ্ছা আপা ", "আমি রহিমা বলতেছি, "],
    "bnr": ["apa, ", "bhai shonen, ", "salam, ", "ekta kotha chilo, ", "accha apa "],
    "en": ["hello, ", "hi sister, ", "good evening, ", "sorry to disturb, ", "it's me again, ", "my phone is almost off, "],
    "sw": ["habari dada, ", "samahani, ", "jambo, ", "ni mimi tena, ", "dada, "],
    "es": ["buenas, ", "oiga señorita, ", "disculpe, ", "hola, soy yo otra vez, ", "perdone la molestia, "],
}
AFTER = {
    "bn": [", কী করব এখন", ", একটু বলেন", ", লিখে রাখেন", " আপা", ", বুঝতেছি না", ""],
    "bnr": [", ki korbo ekhon", ", ektu bolen", ", likhe rakhen", " apa", ""],
    "en": [", what do I do", ", please write it down", ", tell me", " sister", ", I don't know", ""],
    "sw": [", nifanye nini", ", tafadhali andika", ", niambie", " dada", ""],
    "es": [", qué hago", ", anótelo por favor", ", dígame", " señorita", ""],
}


def _grams(t: str, n: int = 4) -> set:
    t = " ".join(t.lower().split())
    return {t[i:i + n] for i in range(max(1, len(t) - n + 1))}


def load(check: bool = True, verbose: bool = False) -> list[dict]:
    """Every bank message as {lang, text (with slots), moment, urgency, kind}; near-copies of test items removed."""
    import importlib
    import sys
    sys.path.insert(0, HERE)
    tests = []
    for name in ("testset.jsonl", "testset2.jsonl"):
        p = os.path.join(HERE, name)
        if os.path.exists(p):
            tests += [json.loads(l)["text"] for l in open(p)]
    tg = [(t, _grams(t)) for t in tests]
    rows, dropped = [], []
    for lang in ("bn", "bnr", "en", "sw", "es"):
        B = importlib.import_module(f"bank_{lang}").B
        for key, block in B.items():
            m, u, k = LABELS[key]
            for line in block.strip().splitlines():
                text = line.strip()
                if not text:
                    continue
                if check:
                    g = _grams(text.replace("{amt}", "").replace("{per}", ""))
                    near = max(((len(g & h) / len(g | h)), t) for t, h in tg) if tg else (0, "")
                    if near[0] >= 0.4:  # strict: shared key phrases are fine, close rewordings are not
                        dropped.append((text, near[1], round(near[0], 2)))
                        continue
                rows.append({"lang": lang, "text": text, "moment": m, "urgency": u, "kind": k, "key": key})
    if verbose:
        for d in dropped:
            print("near-copy dropped:", d)
    load.dropped = len(dropped)
    return rows


if __name__ == "__main__":
    import collections
    r = load(verbose=True)
    print(len(r), "messages;", load.dropped, "near-copies of test items dropped")
    print(collections.Counter(x["lang"] for x in r))
