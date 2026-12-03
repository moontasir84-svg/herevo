"""Collect made-up training messages written by the big AI, through HerEvo's test-mode endpoint /v1/sense/write.

Run (GitHub Actions, sensedata.yml): python3 sense/collect_gemini.py https://herevo.onrender.com --rounds 1 --out sense/data/ai.jsonl
Every item is fiction written on request; the labels are the situation that was asked for.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, __import__("os").path.join(__import__("os").path.dirname(__file__), "..", "backend"))
from app.sense_data import SCENARIOS  # noqa: E402

LANGS = ["bn", "bnr", "en", "sw", "es"]


def post(base, body, tries=6):
    for t in range(tries):
        req = urllib.request.Request(base + "/v1/sense/write", json.dumps(body).encode(), {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            wait = 70 if e.code in (429, 503) else 10
            print(f"  HTTP {e.code}: {e.read()[:150]!r}; waiting {wait}s", flush=True)
            if e.code in (400, 403, 422):
                return None
            time.sleep(wait * (1 + t // 2))
        except Exception as e:  # noqa: BLE001
            print(f"  {type(e).__name__}; waiting 20s", flush=True)
            time.sleep(20)
    return None


def spans(text, item):
    out = []
    for key, lab in (("amount", "AMT"), ("person", "PER"), ("date", "DATE")):
        part = str(item.get(key) or "").strip()
        if len(part) >= 1:
            i = text.find(part)
            if i >= 0:
                out.append([i, i + len(part), lab])
    out.sort()
    return [s for j, s in enumerate(out) if j == 0 or s[0] >= out[j - 1][1]]  # no overlaps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("--rounds", type=int, default=1)
    ap.add_argument("--first-round", type=int, default=0)
    ap.add_argument("--n", type=int, default=25)
    ap.add_argument("--sleep", type=float, default=7)
    ap.add_argument("--minutes", type=float, default=330)
    ap.add_argument("--papers", type=int, default=1)
    ap.add_argument("--out", default="sense/data/ai.jsonl")
    a = ap.parse_args()
    stop = time.time() + a.minutes * 60
    jobs = []
    for r in range(a.first_round, a.first_round + a.rounds):
        js = [(s, lang, r) for s in SCENARIOS for lang in LANGS]
        random.Random(r).shuffle(js)
        jobs += js
    pjobs = [(lab, lang) for lab in ("danger", "check", "safe") for lang in LANGS] * a.papers
    got = models = 0
    used = {}
    with open(a.out, "a") as f:
        for lab, lang in pjobs:
            if time.time() > stop:
                break
            res = post(a.base, {"scenario": "paper", "lang": lang, "paper": lab, "n": a.n})
            for t in (res or {}).get("items", []):
                f.write(json.dumps({"text": t, "lang": lang, "task": "paper", "paper": lab, "spans": [], "src": "ai"}, ensure_ascii=False) + "\n")
                got += 1
            f.flush()
            time.sleep(a.sleep)
        for i, (s, lang, r) in enumerate(jobs):
            if time.time() > stop:
                print("time is up", flush=True)
                break
            style = (sum(map(ord, s)) + r * 3 + LANGS.index(lang)) % 8
            res = post(a.base, {"scenario": s, "lang": lang, "style": style, "n": a.n})
            if not res:
                continue
            lab = res["labels"]
            used[res.get("model")] = used.get(res.get("model"), 0) + 1
            for it in res.get("items", []):
                text = " ".join(str(it["text"]).split())
                if not text or len(text) > 400:
                    continue
                f.write(json.dumps({"text": text, "lang": lang, "task": "say", **lab, "spans": spans(text, it), "src": "ai",
                                    "scenario": s}, ensure_ascii=False) + "\n")
                got += 1
            f.flush()
            print(f"{i + 1}/{len(jobs)} {s} {lang}: {len(res.get('items', []))} items, total {got}", flush=True)
            time.sleep(a.sleep)
    print("DONE", got, "items; models", json.dumps(used), flush=True)


if __name__ == "__main__":
    main()
