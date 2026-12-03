"""Score HerEvo Sense on the hand-written test set, next to HerEvo's plain rules.

Run: python3 sense/evaluate.py --model sense/out/sense.pt   (or --onnx sense/out/sense.int8.onnx)
Writes sense/results.json.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from model import KINDS, MOMENTS, PAPER, TAGS, URGENCY, Vocab, grams  # noqa: E402


def spans_from_tags(text, tags):
    out, cur = [], None
    for i, t in enumerate(tags[1:len(text) + 1]):
        lab = TAGS[t]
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
    return out


class Runner:
    def __init__(self, model_path=None, onnx_path=None):
        self.vocab = Vocab.load(os.path.join(os.path.dirname(model_path or onnx_path), "vocab.json"))
        if onnx_path:
            import onnxruntime as ort
            self.sess = ort.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])
            self.torch = None
        else:
            import torch
            from model import Sense
            self.torch = torch
            cfg = os.path.join(os.path.dirname(model_path), "config.json")
            self.m = Sense(len(self.vocab.chars), **(json.load(open(cfg)) if os.path.exists(cfg) else {}))
            self.m.load_state_dict(torch.load(model_path, map_location="cpu"))
            self.m.eval()

    def __call__(self, text):
        ids = np.array([self.vocab.encode(text)], dtype=np.int64)
        gids = np.array([grams(text, self.vocab.index)], dtype=np.int64)
        if self.torch is None:
            outs = self.sess.run(None, {"ids": ids, "gids": gids})
        else:
            with self.torch.no_grad():
                outs = [o.numpy() for o in self.m(self.torch.tensor(ids), self.torch.tensor(gids))]
        sm = lambda z: np.exp(z - z.max()) / np.exp(z - z.max()).sum()  # noqa: E731
        m, u, k, p, tg = outs
        return {"moment": sm(m[0]), "urgency": sm(u[0]), "kind": sm(k[0]), "paper": sm(p[0]),
                "spans": spans_from_tags(text, tg[0].argmax(-1).tolist())}


def macro_f1(gold, pred, labels):
    f = []
    for lab in labels:
        tp = sum(g == lab and p == lab for g, p in zip(gold, pred))
        fp = sum(g != lab and p == lab for g, p in zip(gold, pred))
        fn = sum(g == lab and p != lab for g, p in zip(gold, pred))
        if tp + fp + fn:
            f.append(2 * tp / (2 * tp + fp + fn))
    return sum(f) / len(f)


def rules_baseline(rows):
    """HerEvo without our model: the word rules in khata.py and the safety screen."""
    sys.path.insert(0, os.path.join(HERE, "..", "backend"))
    from app.khata import rules_understand
    from app.safety import screen
    kind_ok = urg_ok = now_hit = now_n = 0
    for r in rows:
        u = rules_understand(r["text"], r["lang"], "BD")
        k = u["entries"][0]["kind"] if u["entries"] else "event"
        k = "none" if k == "event" and r["kind"] == "none" else k
        kind_ok += k == r["kind"]
        s = screen(r["text"])
        urg = "now" if s.escalate else "none"
        urg_ok += urg == r["urgency"]
        if r["urgency"] == "now":
            now_n += 1
            now_hit += urg == "now"
    n = len(rows)
    return {"kind_acc": kind_ok / n, "urgency_acc": urg_ok / n, "now_recall": now_hit / now_n}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=os.path.join(HERE, "out", "sense.pt"))
    ap.add_argument("--onnx", default=None)
    ap.add_argument("--test", default=os.path.join(HERE, "testset.jsonl"))
    ap.add_argument("--out", default=os.path.join(HERE, "results.json"))
    ap.add_argument("--also", default=None, help="a second test file, scored and stored under 'also'")
    a = ap.parse_args()
    run = Runner(None if a.onnx else a.model, a.onnx)
    res = score(run, a.test)
    if a.also:
        res["also"] = {k: v for k, v in score(run, a.also).items() if k != "mistakes"}
    json.dump(res, open(a.out, "w"), ensure_ascii=False, indent=1)
    show = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in res.items() if k != "mistakes"}
    print(json.dumps(show, ensure_ascii=False, indent=1))
    print(len(res["mistakes"]), "items with a wrong moment or urgency")


def score(run, path):
    rows = [json.loads(l) for l in open(path)]
    say = [r for r in rows if r["task"] == "say"]
    pap = [r for r in rows if r["task"] == "paper"]
    pred = {r["text"]: run(r["text"]) for r in rows}
    res = {"test_set": os.path.basename(path), "n_say": len(say), "n_paper": len(pap)}
    for head, labels in (("moment", MOMENTS), ("urgency", URGENCY), ("kind", KINDS)):
        g = [r[head] for r in say]
        p = [labels[int(pred[r["text"]][head].argmax())] for r in say]
        res[head + "_acc"] = sum(x == y for x, y in zip(g, p)) / len(g)
        res[head + "_macro_f1"] = macro_f1(g, p, labels)
    g = [r["urgency"] for r in say]
    p = [URGENCY[int(pred[r["text"]]["urgency"].argmax())] for r in say]
    res["now_recall"] = sum(x == y == "now" for x, y in zip(g, p)) / g.count("now")
    res["now_false_alarms"] = sum(y == "now" and x != "now" for x, y in zip(g, p))
    pg = [r["paper"] for r in pap]
    pp = [PAPER[int(pred[r["text"]]["paper"].argmax())] for r in pap]
    res["paper_acc"] = sum(x == y for x, y in zip(pg, pp)) / len(pg)
    res["danger_recall"] = sum(x == y == "danger" for x, y in zip(pg, pp)) / pg.count("danger")
    amt = [r for r in say if r.get("spans")]
    hit = 0
    for r in amt:
        s, e, _ = r["spans"][0]
        got = [x for x in pred[r["text"]]["spans"] if x[2] == "AMT"]
        hit += any(abs(x[0] - s) <= 1 and abs(x[1] - e) <= 1 for x in got)
    res["amount_found"] = hit / len(amt)
    res["by_language_moment_acc"] = {}
    for lang in ("bn", "bnr", "en", "sw", "es"):
        rs = [r for r in say if r["lang"] == lang]
        res["by_language_moment_acc"][lang] = sum(MOMENTS[int(pred[r["text"]]["moment"].argmax())] == r["moment"] for r in rs) / len(rs)
    res["rules_baseline"] = rules_baseline(say)
    res["mistakes"] = [{"text": r["text"], "gold": [r["moment"], r["urgency"], r["kind"]],
                        "got": [MOMENTS[int(pred[r["text"]]["moment"].argmax())], URGENCY[int(pred[r["text"]]["urgency"].argmax())], KINDS[int(pred[r["text"]]["kind"].argmax())]]}
                       for r in say if MOMENTS[int(pred[r["text"]]["moment"].argmax())] != r["moment"] or URGENCY[int(pred[r["text"]]["urgency"].argmax())] != r["urgency"]]
    return res


if __name__ == "__main__":
    main()
