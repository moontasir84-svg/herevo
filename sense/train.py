"""Train HerEvo Sense on the generated data; pick the best epoch on the generated dev set (never the test set).

Run: python3 sense/train.py --epochs 8 --out sense/out
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import time

import torch
from torch import nn

from model import KINDS, MOMENTS, PAPER, TAGS, URGENCY, Sense, Vocab


def load(path):
    return [json.loads(l) for l in open(path)]


def tag_ids(text: str, spans) -> list[int]:
    tags = [0] * len(text)
    for s, e, lab in spans or []:
        for i in range(s, min(e, len(text))):
            tags[i] = TAGS.index(("B-" if i == s else "I-") + lab)
    return [-100] + tags  # nothing to predict for the summary token


def batchify(rows, vocab):
    ids = [vocab.encode(r["text"]) for r in rows]
    n = max(len(x) for x in ids)
    X = torch.zeros(len(rows), n, dtype=torch.long)
    TG = torch.full((len(rows), n), -100, dtype=torch.long)
    M, U, K, P = [], [], [], []
    for i, (r, x) in enumerate(zip(rows, ids)):
        X[i, :len(x)] = torch.tensor(x)
        t = tag_ids(r["text"], r.get("spans"))[:len(x)]
        TG[i, :len(t)] = torch.tensor(t)
        say = r["task"] == "say"
        M.append(MOMENTS.index(r["moment"]) if say else -100)
        U.append(URGENCY.index(r["urgency"]) if say else -100)
        K.append(KINDS.index(r["kind"]) if say else -100)
        P.append(PAPER.index(r["paper"]) if not say else -100)
    return X, torch.tensor(M), torch.tensor(U), torch.tensor(K), torch.tensor(P), TG


def augment(r, rnd):
    """A little extra mess on the fly: a dropped or doubled character, or the whole thing in lower case."""
    t = r["text"]
    if r.get("spans") or len(t) < 10 or rnd.random() > .3:
        return r
    i = rnd.randrange(1, len(t) - 1)
    t = t[:i] + t[i + 1:] if rnd.random() < .5 else t[:i] + t[i] + t[i:]
    return dict(r, text=t)


def evaluate(model, rows, vocab, bs=256):
    model.eval()
    hit = {"moment": [0, 0], "urgency": [0, 0], "kind": [0, 0], "paper": [0, 0]}
    with torch.no_grad():
        for i in range(0, len(rows), bs):
            X, M, U, K, P, _ = batchify(rows[i:i + bs], vocab)
            m, u, k, p, _ = model(X)
            for name, logits, gold in (("moment", m, M), ("urgency", u, U), ("kind", k, K), ("paper", p, P)):
                ok = gold != -100
                hit[name][0] += int((logits.argmax(-1)[ok] == gold[ok]).sum())
                hit[name][1] += int(ok.sum())
    model.train()
    return {k: (a / b if b else None) for k, (a, b) in hit.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", default="sense/data/train.jsonl")
    ap.add_argument("--dev", default="sense/data/dev.jsonl")
    ap.add_argument("--out", default="sense/out")
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--bs", type=int, default=64)
    ap.add_argument("--lr", type=float, default=8e-4)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    torch.manual_seed(a.seed)
    rnd = random.Random(a.seed)
    torch.set_num_threads(max(1, os.cpu_count() or 1))
    os.makedirs(a.out, exist_ok=True)
    vocab = Vocab()
    vocab.save(os.path.join(a.out, "vocab.json"))
    train, dev = load(a.train), load(a.dev)
    model = Sense(len(vocab.chars))
    print("weights:", sum(p.numel() for p in model.parameters()))
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=0.01)
    steps = a.epochs * math.ceil(len(train) / a.bs)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, total_steps=steps, pct_start=0.08)
    ce = nn.CrossEntropyLoss(ignore_index=-100)
    ce_urg = nn.CrossEntropyLoss(ignore_index=-100, weight=torch.tensor([1.0, 2.0, 3.0]))  # missing "now" costs most
    best, t0 = -1, time.time()
    for ep in range(a.epochs):
        rnd.shuffle(train)
        tot = 0.0
        for i in range(0, len(train), a.bs):
            rows = [augment(r, rnd) for r in train[i:i + a.bs]]
            X, M, U, K, P, TG = batchify(rows, vocab)
            m, u, k, p, tg = model(X)
            parts = [(ce, m, M, 1.0), (ce_urg, u, U, 1.0), (ce, k, K, 1.0), (ce, p, P, 1.0), (ce, tg.reshape(-1, len(TAGS)), TG.reshape(-1), 0.5)]
            loss = sum(w * f(z, y) for f, z, y, w in parts if (y != -100).any())  # a batch with no paper sentence has no paper loss
            opt.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            tot += float(loss.detach())
        d = evaluate(model, dev, vocab)
        score = sum(v for v in d.values() if v is not None)
        print(f"epoch {ep + 1}: loss {tot / math.ceil(len(train) / a.bs):.3f} dev {json.dumps({k: round(v, 3) for k, v in d.items()})} {time.time() - t0:.0f}s", flush=True)
        if score > best:
            best = score
            torch.save(model.state_dict(), os.path.join(a.out, "sense.pt"))
    print("best dev score", round(best, 3))


if __name__ == "__main__":
    main()
