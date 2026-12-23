"""Bangla typed in English letters: "dhaner pata holud" is ধানের পাতা হলুদ.

Many women write this way because their phone has no Bangla keyboard. Everyone spells differently (jomi, jami, zomi), so
a word list would never end. Instead both sides are turned into the same rough sound: consonants that people swap (sh/s,
v/bh/b, z/j, chh/ch) become one letter, and the vowels one of three. A word she typed is then looked up among the Bangla
words of the country pack, and the pack is searched with the real Bangla word. No AI, no network, about a millisecond.
"""
from __future__ import annotations

import re
from functools import lru_cache

from .text import STOPWORDS, canon, stem, tokens

_CONS = {"ক": "k", "খ": "k", "গ": "g", "ঘ": "g", "ঙ": "n", "চ": "c", "ছ": "c", "জ": "j", "ঝ": "j", "ঞ": "n", "ট": "t",
         "ঠ": "t", "ড": "d", "ঢ": "d", "ণ": "n", "ত": "t", "থ": "t", "দ": "d", "ধ": "d", "ন": "n", "প": "p", "ফ": "p",
         "ব": "b", "ভ": "b", "ম": "m", "য": "j", "র": "r", "ল": "l", "শ": "s", "ষ": "s", "স": "s", "হ": "h", "ৎ": "t", "ং": "n"}
_VOW = {"া": "A", "ি": "I", "ী": "I", "ে": "I", "ৈ": "O", "ু": "O", "ূ": "O", "ো": "O", "ৌ": "O", "ৃ": "I",
        "আ": "A", "অ": "O", "ই": "I", "ঈ": "I", "এ": "I", "ঐ": "O", "উ": "O", "ঊ": "O", "ও": "O", "ঔ": "O", "ঋ": "I"}
_NUKTA, _HASANTA = "\u09bc", "\u09cd"
Sound = tuple[tuple[str, str], ...]  # (consonant, the vowel after it): "?" where the script leaves the vowel unsaid


def sound_bn(word: str) -> Sound:
    w, out = canon(word).replace("ক্ষ", "ক").replace("জ্ঞ", "গ"), []
    i = 0
    while i < len(w):
        ch, nxt = w[i], w[i + 1: i + 2]
        if ch == _HASANTA:
            if nxt == "য" or nxt == "ব" and w[i - 1: i] != "ম":  # written, not heard: ব্যাংক "bank", স্বামী "shami"
                i += 1
        elif nxt == _NUKTA:  # য় is a glide, ড় and ঢ় are r
            if ch != "য":
                out.append(["r", "?"])
            i += 1
        elif ch in _CONS:
            if out and out[-1][0] == _CONS[ch] and out[-1][1] == "?" and w[i - 1: i] == _HASANTA:
                pass  # a doubled letter is one sound
            else:
                out.append([_CONS[ch], "?"])
        elif ch in _VOW:
            if ch == "ঋ":
                out.append(["r", "I"])
            elif ch == "ৃ" and out:
                out.append(["r", "I"])
            elif out and out[-1][1] == "?":
                out[-1][1] = _VOW[ch]
            elif not out:
                out.append(["", _VOW[ch]])
        i += 1
    return tuple((c, v) for c, v in out)


_LATIN = [("chh", "c"), ("ch", "c"), ("sh", "s"), ("kh", "k"), ("gh", "g"), ("jh", "j"), ("th", "t"), ("dh", "d"), ("ph", "p"),
          ("bh", "b"), ("rh", "r"), ("ng", "n"), ("z", "j"), ("v", "b"), ("f", "p"), ("q", "k"), ("x", "k"), ("w", ""), ("y", "")]


def sound_latin(word: str) -> Sound:
    w = re.sub(r"(.)\1+", r"\1", word.lower())
    for a, b in _LATIN:
        w = w.replace(a, b)
    out: list[list[str]] = []
    for ch in w:
        v = {"a": "A", "o": "O", "u": "O", "e": "I", "i": "I"}.get(ch)
        if v is None:
            if not ch.isalpha():
                continue
            if out and out[-1] == [ch, ""]:
                continue
            out.append([ch, ""])
        elif not out:
            out.append(["", v])
        elif out[-1][1] == "":
            out[-1][1] = v
    return tuple((c, v) for c, v in out)


def _same(typed: Sound, real: Sound) -> bool:
    if len(typed) != len(real) or [c for c, _ in typed] != [c for c, _ in real]:
        return False
    wrong = sum(1 for (_, a), (_, b) in zip(typed, real) if a != b and not (b == "?" and a in ("", "O", "A")))
    return wrong == 0 or wrong == 1 and len(typed) >= 4  # a long word may have one odd vowel, a short one may not


_ENDINGS = ("gulor", "gulo", "der", "ter", "tar", "er", "te", "ke", "ta", "ti", "r", "e")
_ENGLISH = set("""the a an is are am was i my me you your he she we they it this that of to for in on at and or not do does did
    how what when where who why can could will would should have has had need want get with from about if there any land
    husband money help""".split())


@lru_cache(maxsize=4)
def _vocabulary(country: str) -> tuple[dict[tuple[str, ...], list[tuple[Sound, str]]], int]:
    """The Bangla words of the pack's keywords and titles, by the consonants they are made of."""
    from .packs import load_pack
    words: set[str] = set()
    for e in load_pack(country)["entries"]:
        text = f"{e.get('keywords', '')} {((e.get('local') or {}).get('bn') or {}).get('title', '')}"
        words |= {t for t in tokens(text) if re.search("[\u0980-\u09ff]", t) and t not in STOPWORDS}
    by: dict[tuple[str, ...], list[tuple[Sound, str]]] = {}
    for w in sorted(words):  # sorted: the same question must find the same sources on every server start
        for form in dict.fromkeys((w, stem(w))):
            s = sound_bn(form)
            if sum(1 for c, _ in s if c) >= 2:
                by.setdefault(tuple(c for c, _ in s), []).append((s, stem(w)))
    return by, len(words)


def bangla_terms(text: str, country: str) -> list[str]:
    """The pack's Bangla words that sound like the words she typed. Empty for Bangla script, and for English."""
    if country != "BD" or re.search("[\u0980-\u09ff]", text):
        return []
    words = [t for t in tokens(text) if t.isascii() and t.isalpha()]
    if sum(w in _ENGLISH for w in words) >= 2:
        return []
    by, _ = _vocabulary(country)
    out: list[str] = []
    for w in words:
        forms = [w] + [w[: -len(e)] for e in _ENDINGS if w.endswith(e) and len(w) - len(e) >= 3]
        for form in forms:
            s = sound_latin(form)
            hits = [real for sound, real in by.get(tuple(c for c, _ in s), []) if _same(s, sound)]
            if hits:
                out += [h for h in dict.fromkeys(hits) if h not in out]
                break
    return out
