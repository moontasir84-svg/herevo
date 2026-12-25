"""Checks on what the AI wrote, before she sees or hears it. Plain code, no AI.

Three things went wrong in live answers although the facts given to the AI were right (25 Dec 2026):
  - a helpline came out as "১৬১২জ" instead of ১৬১২৩: a number she cannot call;
  - an English question got a Swahili answer, because her earlier messages were in Swahili;
  - the numbered steps were written into the spoken text as well as into the step list.
"""
from __future__ import annotations

import re

_TO_ASCII = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_TO_BANGLA = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
_JOIN = re.compile(r"(?<=\d)[ ,.\-–/](?=\d)")
_RUN = re.compile(r"\+?\d(?:[ \-–]?\d)*")
# Words that say "this number is for calling", just before or just after it.
_CALL_BEFORE = re.compile(r"(?:\bcall|\bdial|\bphone|\bring|helpline|hotline|number|\bnamba|\bnambari|\bpiga|\bsimu|\bllame|\bllamar|\bmarque|"
                          r"tel[ée]fono|n[úu]mero|l[íi]nea|নম্বর|নাম্বার|ফোন|কল|হেল্পলাইন|সেন্টার)[^.।!?\d]{0,28}$", re.IGNORECASE)
_CALL_AFTER = re.compile(r"^[^\w\d.।!?]{0,3}(?:-?এ|-?তে)?\s*(?:নম্বর|নাম্বার|ফোন|কল|এ ফোন|এ কল|number)", re.IGNORECASE)
_LETTERS = r"[^\W\d_ঁ-ঃা-্]"


def numbers_in(*texts: str) -> set[str]:
    """Every number in the texts, in ASCII digits, as written and with its separators taken out ("09612-119911")."""
    out: set[str] = set()
    for t in texts:
        a = (t or "").translate(_TO_ASCII)
        out |= set(re.findall(r"\d+", a))
        out |= {re.sub(r"\D", "", m) for m in _RUN.findall(a)}
        out |= set(re.findall(r"\d+", _JOIN.sub("", a)))
    return out


def mend_numbers(text: str, known: set[str]) -> tuple[str, list[str]]:
    """(text with garbled numbers put right, phone numbers in it that no source gave).

    Garbled: the digits run straight into a letter where the last digit belongs, and exactly one known number starts
    with those digits and is one digit longer. "১৬১২জ" is mended to ১৬১২৩; "৩টি", "১৬১২৩তে" and "৫০০টাকা" are left."""
    a = text.translate(_TO_ASCII)
    out, last = [], 0
    for m in re.finditer(rf"(?<!\d)(\d{{2,14}})({_LETTERS})(?![\wা-ৌ])", a):
        run = m.group(1)
        if run in known:
            continue
        fits = [k for k in known if len(k) == len(run) + 1 and k.startswith(run)]
        if len(fits) == 1:
            bangla = re.search(r"[০-৯]", text[m.start():m.end()])
            out += [text[last:m.start()], fits[0].translate(_TO_BANGLA) if bangla else fits[0]]
            last = m.end()
    text = "".join(out) + text[last:]
    a = text.translate(_TO_ASCII)
    unknown = []
    for m in _RUN.finditer(a):
        digits = re.sub(r"\D", "", m.group())
        if not 3 <= len(digits) <= 14 or digits in known:
            continue
        parts = re.findall(r"\d+", m.group())
        if len(parts) > 1 and all(p in known for p in parts):  # "999 112", two known numbers side by side
            continue
        if _CALL_BEFORE.search(a[:m.start()]) or _CALL_AFTER.search(a[m.end():]):
            unknown.append(digits)
    return text, unknown


def in_language(text: str, lang: str) -> bool:
    """False only when the text is clearly in another of HerEvo's languages (names and short replies pass)."""
    bn = len(re.findall(r"[ঀ-৿]", text))
    latin = len(re.findall(r"[A-Za-zÀ-ÿ]", text))
    if bn + latin < 25:
        return True
    if lang == "bn":
        return bn >= latin
    if bn > latin:
        return False
    from .pipeline import _LATIN_WORDS
    words = re.findall(r"[a-záéíóúñü]+", text.lower())
    score = {k: sum(w in v for w in words) for k, v in _LATIN_WORDS.items()}
    if lang not in score:
        return True
    top = max(score, key=score.get)
    return top == lang or score[top] < 4 or score[top] < 2 * score[lang]


_ITEM = re.compile(r"(?:(?<=\s)|^)([1-9১-৯])[.)।]\s+")


def lift_steps(answer: str, steps: list[str]) -> tuple[str, list[str]]:
    """'... Do this. 1. Go there 2. Take the paper' -> the text before it, and the steps as a list. The numbers are read
    aloud as "one full stop", and the same steps were shown again below. Left alone unless it really counts 1, 2, …"""
    marks = list(_ITEM.finditer(answer))
    if len(marks) < 2 or [int(m.group(1).translate(_TO_ASCII)) for m in marks] != list(range(1, len(marks) + 1)):
        return answer, steps
    items = [answer[m.end():n.start() if n else len(answer)].strip() for m, n in zip(marks, marks[1:] + [None])]
    head = answer[:marks[0].start()].strip()
    if len(head) < 12 or not all(items):
        return answer, steps
    if steps:
        words = lambda s: set(re.findall(r"\w{3,}", s.lower()))  # noqa: E731
        have = words(" ".join(steps))
        inline = words(" ".join(items))
        if not inline or len(inline & have) < .5 * len(inline):
            return answer, steps  # it says something the list does not: keep every word
        return head, steps
    return head, items[:6]
