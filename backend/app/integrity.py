"""Can a stranger trust a confirmation? The integrity engine weighs each one.

The obvious attack on community-witnessed proof is collusion: "my friends will say YES for me, I'll say YES for
them." HerEvo does not try to call anyone a cheat. It weighs each confirmation by how independent it is, shows the
weight and the reason on the proof and the passport, and lets the lender, the court or the NGO decide.

Who is who: every phone is known only by its keyed fingerprint (the same one for a witness in a circle and for a
woman's own account), so the engine can see that two records are linked without ever seeing a number.

A confirmation counts for less when:
- self        the witness's phone is the woman's own phone (worth 0; also refused when she adds the witness);
- reciprocal  she, in turn, confirmed that witness's own records (worth 0.5: friends vouching for each other);
- closed      she and her witnesses form a small, dense circle that confirms almost only itself (worth 0.25);
- busy        the witness confirmed for many different women: more than 8 in 30 days, or more than 20 in six
                months (worth 0.5: a broker, or a very busy leader);
- batch       the witness answered a burst of requests within minutes (worth 0.5).

The core, `analyse`, is a pure function over confirmation edges, so the same code runs on the live database and in
the red-team simulation (eval/integrity) that measures how often it catches each kind of collusion.
"""
from __future__ import annotations

import datetime as dt
import time
from collections import defaultdict
from dataclasses import dataclass, field

BUSY = 8                 # distinct women in 30 days ...
BUSY_LONG = 20           # ... or in 180 days (a patient broker)
BATCH_N, BATCH_MIN = 10, 10   # answers within minutes
RING_MIN, RING_MAX, RING_DENSITY, RING_INSIDE = 3, 8, 0.6, 0.8
WEIGHT = {"self": 0.0, "closed": 0.25, "reciprocal": 0.5, "busy": 0.5, "batch": 0.5}


@dataclass
class Edge:
    witness: str               # the witness phone's fingerprint
    owner: str                 # the woman's id (session or account)
    owner_key: str | None      # her own phone's fingerprint, when known
    at: dt.datetime
    ref: str = ""              # which record (kind:ref)
    id: int = 0


@dataclass
class Result:
    weights: dict = field(default_factory=dict)        # edge id -> (weight, [flags])
    owners: dict = field(default_factory=dict)         # owner -> {"independence", "flags", "confirmations", "effective"}
    rings: list = field(default_factory=list)          # lists of node ids


def _node(e: Edge) -> str:
    return e.owner_key or "owner:" + e.owner


def _sccs(nodes: set, out: dict) -> list[list[str]]:
    """Strongly connected components (iterative Tarjan)."""
    index, low, on, stack, res, counter = {}, {}, set(), [], [], [0]
    for root in nodes:
        if root in index:
            continue
        work = [(root, iter(out.get(root, ())))]
        index[root] = low[root] = counter[0]; counter[0] += 1; stack.append(root); on.add(root)
        while work:
            v, it = work[-1]
            nxt = next(it, None)
            if nxt is not None:
                if nxt not in index:
                    index[nxt] = low[nxt] = counter[0]; counter[0] += 1; stack.append(nxt); on.add(nxt)
                    work.append((nxt, iter(out.get(nxt, ()))))
                elif nxt in on:
                    low[v] = min(low[v], index[nxt])
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[v])
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop(); on.discard(w); comp.append(w)
                    if w == v:
                        break
                res.append(comp)
    return res


def analyse(edges: list[Edge], now: dt.datetime | None = None) -> Result:
    now = now or dt.datetime.now(dt.timezone.utc)
    res = Result()
    out: dict[str, set] = defaultdict(set)      # witness node -> owner nodes it confirmed for
    into: dict[str, list] = defaultdict(list)   # owner node -> witness nodes (one per confirmation)
    for e in edges:
        out[e.witness].add(_node(e))
        into[_node(e)].append(e.witness)
    nodes = set(out) | set(into)

    # busy: distinct women in 30 days; batch: bursts of answers
    recent: dict[str, set] = defaultdict(set)
    times: dict[str, list] = defaultdict(list)
    for e in edges:
        if e.at >= now - dt.timedelta(days=30):
            recent[e.witness].add(e.owner)
        times[e.witness].append(e.at)
    ever: dict[str, set] = defaultdict(set)
    for e in edges:
        ever[e.witness].add(e.owner)
    busy = {w for w, s in recent.items() if len(s) > BUSY} | {w for w, s in ever.items() if len(s) > BUSY_LONG}
    batch = set()
    for w, ts in times.items():
        ts.sort()
        j = 0
        for i in range(len(ts)):
            while ts[i] - ts[j] > dt.timedelta(minutes=BATCH_MIN):
                j += 1
            if i - j + 1 >= BATCH_N:
                batch.add(w)
                break

    # closed circles: small, dense groups that confirm almost only each other
    closed_member: set = set()
    for comp in _sccs(nodes, out):
        n = len(comp)
        if not RING_MIN <= n <= RING_MAX:
            continue
        cs = set(comp)
        pairs = sum(1 for a in comp for b in out.get(a, ()) if b in cs and b != a)
        if pairs / (n * (n - 1)) < RING_DENSITY:
            continue
        if all(into[v] and sum(1 for w in into[v] if w in cs) / len(into[v]) >= RING_INSIDE for v in comp if v in into):
            res.rings.append(sorted(comp))
            closed_member |= cs

    per_owner: dict[str, list] = defaultdict(list)
    for e in edges:
        flags = []
        me = _node(e)
        if e.owner_key and e.witness == e.owner_key:
            flags.append("self")
        elif me in closed_member and e.witness in closed_member:
            flags.append("closed")
        elif e.owner_key and e.witness in out.get(e.owner_key, ()):  # she confirmed for the witness, too
            flags.append("reciprocal")
        if e.witness in busy:
            flags.append("busy")
        if e.witness in batch:
            flags.append("batch")
        w = min([WEIGHT[f] for f in flags], default=1.0)
        res.weights[e.id] = (w, flags)
        per_owner[e.owner].append((e.ref, w, flags))

    for owner, rows in per_owner.items():
        best: dict[str, float] = {}
        for ref, w, _ in rows:          # a record is as strong as its best confirmation
            best[ref] = max(best.get(ref, 0.0), w)
        fl = sorted({f for _, _, fs in rows for f in fs})
        eff = sum(best.values())
        res.owners[owner] = {"independence": round(100 * eff / len(best)) if best else None, "flags": fl,
                             "confirmations": len(rows), "records": len(best), "effective": round(eff, 2)}
    return res


# ------------------------------------------------------------------ the live database
_CACHE: dict = {"at": 0.0, "res": None}


def _load(days: int = 180) -> list[Edge]:
    from . import db
    with db.pool().connection() as conn:
        rows = conn.execute("""SELECT w.id, w.owner, w.subject_kind, w.subject_ref, w.answered_at, c.phone_key,
                                      a.contact_key AS owner_key
                               FROM witness_requests w JOIN circle c ON c.id = w.circle_id
                               LEFT JOIN accounts a ON w.owner = 'acct-' || a.id
                               WHERE w.status = 'yes' AND w.subject_kind <> 'meeting'
                               AND w.answered_at > now() - make_interval(days => %s)""", (days,)).fetchall()
    return [Edge(r["phone_key"], r["owner"], r["owner_key"], r["answered_at"], f"{r['subject_kind']}:{r['subject_ref']}", r["id"])
            for r in rows]


def current(max_age: float = 30.0) -> Result:
    if _CACHE["res"] is None or time.time() - _CACHE["at"] > max_age:
        _CACHE["res"], _CACHE["at"] = analyse(_load()), time.time()
    return _CACHE["res"]


def refresh() -> Result:
    _CACHE["res"] = None
    return current()


def for_owner(owner: str) -> dict:
    return current().owners.get(owner, {"independence": None, "flags": [], "confirmations": 0, "records": 0, "effective": 0})


def weight(request_id: int) -> tuple[float, list]:
    return current().weights.get(request_id, (1.0, []))


def own_key(owner: str) -> str | None:
    """Her own phone's fingerprint, when she has an account with a phone number."""
    if not owner.startswith("acct-"):
        return None
    from . import db
    with db.pool().connection() as conn:
        r = conn.execute("SELECT contact_key FROM accounts WHERE id = %s", (owner[5:],)).fetchone()
    return r["contact_key"] if r else None
