"""HerEvo Sense: our own model, on the server.

A small character-level transformer (sense/model.py) trained by the team on made-up examples in Bangla, Bangla typed
in Latin letters, English, Kiswahili and Spanish. It reads what she said and answers four things at once: which
moment this is, how urgent it is, what (if anything) goes into her khata, and where the amount, people and dates
are. A fifth head rates a sentence from a paper: safe, check, or danger. The same file runs in her phone's browser.

It is an extra layer, never the only one: below its confidence threshold HerEvo asks the big AI, and the safety
screen always runs as well. Scores on the hand-written test set: sense_model/results.json.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import re
import threading

import numpy as np

from .money import _value, spoken_numbers
from .text import canon

log = logging.getLogger("herevo.sense")
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sense_model")
MAXLEN = 192
SURE = 0.80  # below this the big AI decides
_lock = threading.Lock()
_state: dict = {}


def _load():
    with _lock:
        if "sess" in _state or "error" in _state:
            return _state.get("sess")
        try:
            import onnxruntime as ort
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 1
            _state["sess"] = ort.InferenceSession(os.path.join(HERE, "sense.int8.onnx"), opts, providers=["CPUExecutionProvider"])
            chars = json.load(open(os.path.join(HERE, "vocab.json")))
            _state["index"] = {c: i for i, c in enumerate(chars)}
            _state["labels"] = json.load(open(os.path.join(HERE, "labels.json")))
            try:
                _state["results"] = json.load(open(os.path.join(HERE, "results.json")))
            except OSError:
                _state["results"] = {}
        except Exception as e:  # noqa: BLE001 - no model file or no runtime: HerEvo runs without it
            _state["error"] = str(e)
            log.info("HerEvo Sense not loaded: %s", e)
        return _state.get("sess")


def grams(text: str, index: dict, buckets: int) -> list[int]:
    """The word pieces, the same as sense/model.py grams() (kept here so the server needs no torch)."""
    out = []
    for w in text[: MAXLEN - 1].lower().split():
        w = [0] + [index.get(c, 1) for c in w] + [0]
        for n in (2, 3, 4, 5):
            for i in range(len(w) - n + 1):
                h = 2166136261 ^ n
                for x in w[i:i + n]:
                    h = ((h ^ x) * 16777619) & 0xFFFFFFFF
                out.append(1 + h % (buckets - 1))
    return out[:768] or [0]


def _softmax(z):
    z = z - z.max()
    e = np.exp(z)
    return e / e.sum()


def _spans(text, tags, names):
    out, cur = [], None
    for i, t in enumerate(tags[1:len(text) + 1]):
        lab = names[t]
        if lab.startswith("B-") or (lab.startswith("I-") and (cur is None or cur[2] != lab[2:])):
            if cur:
                out.append(cur)
            cur = [i, i + 1, lab[2:]]
        elif lab.startswith("I-") and cur:
            cur[1] = i + 1
        else:
            if cur:
                out.append(cur)
            cur = None
    if cur:
        out.append(cur)
    keep = []
    for s, e, lab in out:
        t = text[s:e].strip()
        # a stray letter or two is noise; an amount must have a number in it
        if len(t) >= 3 and (lab != "AMT" or re.search(r"[0-9০-৯]|elfu|mia|mil|হাজার|শো|শ", t)):
            keep.append({"text": t, "label": lab})
    return keep


def read(text: str) -> dict | None:
    """What HerEvo Sense makes of one message, or None if the model is not available."""
    text = canon(text)
    sess = _load()
    if sess is None or not text.strip():
        return None
    idx, L = _state["index"], _state["labels"]
    ids = np.array([[2] + [idx.get(c, 1) for c in text[: MAXLEN - 1]]], dtype=np.int64)
    gids = np.array([grams(text, idx, L.get("buckets", 1 << 16))], dtype=np.int64)
    m, u, k, p, tg = sess.run(None, {"ids": ids, "gids": gids})
    pm, pu, pk, pp = _softmax(m[0]), _softmax(u[0]), _softmax(k[0]), _softmax(p[0])
    res = {"moment": L["moments"][int(pm.argmax())], "moment_p": round(float(pm.max()), 3),
           "urgency": L["urgency"][int(pu.argmax())], "urgency_p": round(float(pu.max()), 3),
           "kind": L["kinds"][int(pk.argmax())], "kind_p": round(float(pk.max()), 3),
           "paper": L["paper"][int(pp.argmax())], "paper_p": round(float(pp.max()), 3),
           "spans": _spans(text, tg[0].argmax(-1).tolist(), L["tags"])}
    res["sure"] = res["kind_p"] >= SURE and res["moment_p"] >= SURE
    return res


def amount_of(span: str) -> float | None:
    """The amount in a span Sense marked as money. Two different numbers in one span is not an amount."""
    found = re.findall(r"[0-9]+(?:[.,][0-9]+)*", spoken_numbers(span))
    values = {_value(x) for x in found} - {None}
    return values.pop() if len(values) == 1 else None


# "Leo nimeweka akiba" is "today I saved", not somebody called Leo: the model can mark a day word at the start as a name.
_DAY_WORDS = {"bn": "আজ আজকে কাল গতকাল আগামীকাল aj ajke kal gotokal", "sw": "leo jana juzi kesho", "es": "hoy ayer anteayer mañana",
              "en": "today yesterday tomorrow"}


def _person(spans: list[dict], lang: str) -> str:
    """The first name in the message, without a day word of her language in front of it."""
    days = _DAY_WORDS.get(lang, "").split()
    for x in spans:
        words = x["text"].split() if x["label"] == "PER" else []
        while words and words[0].lower() in days:
            words.pop(0)
        if len(" ".join(words)) >= 3:
            return " ".join(words)
    return ""


def to_khata(s: dict, text: str, lang: str, country: str) -> dict:
    """Sense's reading as a khata proposal, in the same shape the AI and the rules give."""
    if s["kind"] == "none":
        return {"entries": [], "coming": [], "source": "sense"}
    amts = {amount_of(x["text"]) for x in s["spans"] if x["label"] == "AMT"} - {None}
    amt = amts.pop() if len(amts) == 1 else None  # two amounts in one message: ask her, never pick the first
    person = _person(s["spans"], lang)
    when = next((x["text"] for x in s["spans"] if x["label"] == "DATE"), "")
    future = s["urgency"] == "soon" and s["kind"] in ("event", "health", "paper")
    if future:
        return {"entries": [], "coming": [{"what": text[:120], "days_ahead": 1, "kind": {"health": "health", "paper": "office"}.get(s["kind"], "office")}], "source": "sense"}
    ago = 1 if re.search(r"গতকাল|gotokal|yesterday|jana|ayer", when, re.IGNORECASE) else 0
    return {"entries": [{"kind": s["kind"], "title": text[:120], "amount": amt, "person": person, "place": "", "days_ago": ago}],
            "coming": [], "source": "sense"}


def status() -> dict:
    loaded = _load() is not None
    r = _state.get("results") or {}
    return {"loaded": loaded, "name": "HerEvo Sense", "stage": "ready" if loaded else "training",
            "accuracy": r.get("moment_acc"), "now_recall": r.get("now_recall"), "test_items": (r.get("n_say") or 0) + (r.get("n_paper") or 0),
            "weights": r.get("weights"), "size_mb": r.get("size_mb"), "test2": r.get("test2"),
            "rules_baseline": r.get("rules_baseline"), "trained_on": dt.date(2026, 12, 3).isoformat()}
