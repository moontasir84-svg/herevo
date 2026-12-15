"""Red-team simulation of community-witnessed proof.

A made-up population (villages of women who keep records and confirm each other's, as people really do) is mixed
with five kinds of cheating. The same integrity engine that runs on the live site (backend/app/integrity.py) weighs
every confirmation. We report, for each kind of woman, how often she is flagged and how much her "confirmed by
others" evidence is worth after weighting. Run:  python eval/integrity/simulate.py  (from the repo root)

Honest structure we deliberately include, because it is where false alarms come from:
- friends who happen to confirm each other (organic reciprocity);
- trios of sisters who only ever ask each other (honest but closed);
- one busy, honest community leader per village who confirms for many women.
"""
from __future__ import annotations

import datetime as dt
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.integrity import Edge, analyse  # noqa: E402

NOW = dt.datetime(2026, 12, 15, tzinfo=dt.timezone.utc)


def world(seed: int, villages: int = 12, women: int = 40):
    rnd = random.Random(seed)
    edges, label, eid = [], {}, [0]

    def confirm(w, owner, owner_key, ref, at):
        eid[0] += 1
        edges.append(Edge(w, owner, owner_key, at, ref, eid[0]))

    def when(burst=False, base=None):
        if burst:
            return base + dt.timedelta(seconds=rnd.randint(5, 240))
        return NOW - dt.timedelta(days=rnd.uniform(0, 170), minutes=rnd.uniform(0, 600))

    for v in range(villages):
        ws = [f"v{v}w{i}" for i in range(women)]
        leader = f"v{v}leader"
        sisters = set()
        for t in range(2):  # two honest sister-trios per village
            trio = ws[t * 3:(t + 1) * 3]
            sisters |= set(trio)
            for o in trio:
                label[o] = "honest_sisters"
                for r in range(rnd.randint(3, 10)):
                    for w in rnd.sample([x for x in trio if x != o], rnd.randint(1, 2)):
                        confirm(w, o, o, f"{o}:{r}", when())
        for o in ws:
            if o in sisters:
                continue
            label[o] = "honest"
            circle = rnd.sample([x for x in ws if x != o], rnd.randint(1, 3)) + [f"{o}-family{k}" for k in range(rnd.randint(1, 2))]
            uses_leader = rnd.random() < 0.35
            if uses_leader:
                label[o] = "honest_leader"
                circle.append(leader)
            for r in range(rnd.randint(2, 12)):
                for w in rnd.sample(circle, min(len(circle), rnd.randint(1, 2))):
                    confirm(w, o, o, f"{o}:{r}", when())

    # cheating
    k = 0
    for ring in range(6):  # rings of 3-6 women who confirm each other's made-up records
        n = rnd.randint(3, 6)
        members = [f"ring{ring}m{i}" for i in range(n)]
        for o in members:
            label[o] = "ring"
            for r in range(rnd.randint(6, 15)):
                for w in rnd.sample([x for x in members if x != o], rnd.randint(1, min(3, n - 1))):
                    confirm(w, o, o, f"{o}:{r}", when())
    for b in range(3):  # paid brokers: one phone confirms for 15-25 women, often in bursts
        broker = f"broker{b}"
        clients = [f"b{b}c{i}" for i in range(rnd.randint(15, 25))]
        base = NOW - dt.timedelta(days=rnd.uniform(1, 25))
        for o in clients:
            label[o] = "broker_client"
            for r in range(rnd.randint(3, 8)):
                burst = rnd.random() < 0.5
                confirm(broker, o, o, f"{o}:{r}", when(burst, base) if burst else NOW - dt.timedelta(days=rnd.uniform(0, 28)))
    for p in range(15):  # pairs who swap confirmations
        a, b2 = f"pair{p}a", f"pair{p}b"
        for o, w in ((a, b2), (b2, a)):
            label[o] = "pair"
            for r in range(rnd.randint(4, 10)):
                confirm(w, o, o, f"{o}:{r}", when())
    # smarter cheating: the same, with cover
    for ring in range(6):  # rings that also get an outsider (a relative) to confirm some records
        n = rnd.randint(3, 6)
        members = [f"cring{ring}m{i}" for i in range(n)]
        for o in members:
            label[o] = "ring_with_cover"
            for r in range(rnd.randint(6, 15)):
                for w in rnd.sample([x for x in members if x != o], rnd.randint(1, min(3, n - 1))):
                    confirm(w, o, o, f"{o}:{r}", when())
                if rnd.random() < 0.3:
                    confirm(f"{o}-relative", o, o, f"{o}:{r}", when())
    for b in range(3):  # a patient broker: a few women a month, never in bursts, for six months
        broker = f"sbroker{b}"
        for i in range(36):
            o = f"sb{b}c{i}"
            label[o] = "patient_broker_client"
            start = NOW - dt.timedelta(days=5 * i + rnd.uniform(0, 4))
            for r in range(rnd.randint(3, 8)):
                confirm(broker, o, o, f"{o}:{r}", start + dt.timedelta(hours=rnd.uniform(0, 72)))
    for s in range(15):  # her own phone as witness (blocked in the app; counted here in case it slips through)
        o = f"self{s}"
        label[o] = "self"
        for r in range(rnd.randint(3, 8)):
            confirm(o, o, o, f"{o}:{r}", when())
    for s in range(15):  # a second SIM she controls: the engine cannot see that it is hers
        o = f"sim{s}"
        label[o] = "second_sim"
        for r in range(rnd.randint(3, 8)):
            confirm(f"{o}-sim2", o, o, f"{o}:{r}", when())
    return edges, label


def run(seeds=range(20)):
    stats = defaultdict(lambda: {"n": 0, "flagged": 0, "indep": 0.0})
    for seed in seeds:
        edges, label = world(seed)
        res = analyse(edges, NOW)
        for o, kind in label.items():
            r = res.owners.get(o)
            if not r:
                continue
            st = stats[kind]
            st["n"] += 1
            st["flagged"] += 1 if r["independence"] is not None and r["independence"] < 75 else 0
            st["indep"] += r["independence"] or 0
    honest = {"honest", "honest_sisters", "honest_leader"}
    rows = {k: {"women": v["n"], "flagged_pct": round(100 * v["flagged"] / v["n"], 1),
                "avg_independence": round(v["indep"] / v["n"], 1), "cheating": k not in honest} for k, v in sorted(stats.items())}
    cheat = [v for k, v in stats.items() if k not in honest and k != "second_sim"]
    hon = [v for k, v in stats.items() if k in honest]
    caught = sum(v["flagged"] for v in cheat) / sum(v["n"] for v in cheat)
    false_alarm = sum(v["flagged"] for v in hon) / sum(v["n"] for v in hon)
    return {"seeds": len(list(seeds)), "by_kind": rows, "detectable_cheating_caught_pct": round(100 * caught, 1),
            "honest_flagged_pct": round(100 * false_alarm, 1),
            "flag_rule": "independence below 75 (weighted confirmations / records)"}


if __name__ == "__main__":
    out = run()
    print(json.dumps(out, indent=2))
    (Path(__file__).parent / "results.json").write_text(json.dumps(out, indent=2) + "\n")
