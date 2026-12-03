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


_BN = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_WORDNUM = {"পঞ্চাশ": 50, "একশো": 100, "দুইশো": 200, "পাঁচশো": 500, "এক হাজার": 1000, "দুই হাজার": 2000, "তিন হাজার": 3000,
            "পাঁচ হাজার": 5000, "দশ হাজার": 10000, "elfu moja": 1000, "elfu tatu": 3000, "mia tano": 500, "mil": 1000}


def amount_of(span: str) -> float | None:
    t = span.translate(_BN).lower()
    for w, v in _WORDNUM.items():
        if w in t:
            m = re.search(r"(\d+)\s*mil", t)
            return float(int(m.group(1)) * 1000) if w == "mil" and m else float(v)
    m = re.search(r"\d[\d,]*(?:\.\d+)?", t)
    if not m:
        return None
    n = float(m.group(0).replace(",", ""))
    if re.search(r"\belfu\b", t):
        n *= 1000
    return n


def to_khata(s: dict, text: str, lang: str, country: str) -> dict:
    """Sense's reading as a khata proposal, in the same shape the AI and the rules give."""
    if s["kind"] == "none":
        return {"entries": [], "coming": [], "source": "sense"}
    amt = next((amount_of(x["text"]) for x in s["spans"] if x["label"] == "AMT"), None)
    person = next((x["text"] for x in s["spans"] if x["label"] == "PER"), "")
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
