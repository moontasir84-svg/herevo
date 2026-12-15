"""The integrity engine: self, reciprocal, closed circles, busy and batch witnesses, and what proofs and passports show."""
import datetime as dt
import random

from fastapi.testclient import TestClient

from app import db, integrity, khata, proofs, sms
from app.integrity import Edge, analyse
from app.main import app

client = TestClient(app)
NOW = dt.datetime(2026, 12, 15, tzinfo=dt.timezone.utc)


def _e(i, w, o, ref, minutes=0):
    return Edge(w, "acct-" + o, o, NOW - dt.timedelta(minutes=minutes), ref, i)


def test_core_signals():
    edges, i = [], 0
    ring = ["A", "B", "C", "D"]
    for o in ring:
        for w in ring:
            if w != o:
                i += 1
                edges.append(_e(i, w, o, f"{o}:{w}", minutes=i * 37))
    edges += [_e(100, "Y", "X", "x1"), _e(101, "X", "Y", "y1"), _e(102, "H", "Z", "z1"), _e(103, "S", "S", "s1")]
    for k in range(10):  # one phone confirms for ten women in a week
        edges.append(_e(200 + k, "BROKER", f"c{k}", f"c{k}:1", minutes=k * 600))
    for k in range(12):  # a burst: twelve answers in four minutes
        edges.append(_e(300 + k, "FAST", f"f{k}", f"f{k}:1", minutes=k * 0.3))
    r = analyse(edges, NOW)
    assert r.rings == [["A", "B", "C", "D"]]
    assert r.owners["acct-A"]["independence"] == 25 and r.owners["acct-A"]["flags"] == ["closed"]
    assert r.owners["acct-X"]["flags"] == ["reciprocal"] and r.owners["acct-X"]["independence"] == 50
    assert r.owners["acct-Z"]["independence"] == 100 and r.owners["acct-Z"]["flags"] == []
    assert r.owners["acct-S"]["flags"] == ["self"] and r.owners["acct-S"]["independence"] == 0
    assert "busy" in r.owners["acct-c0"]["flags"] and "batch" in r.owners["acct-f0"]["flags"]


def test_a_sparse_honest_village_is_not_flagged():
    rnd = random.Random(7)
    women = [f"w{i}" for i in range(40)]
    edges, i = [], 0
    for o in women:
        for r in range(6):
            i += 1
            edges.append(_e(i, rnd.choice([x for x in women if x != o] + [o + "-husband"] * 3), o, f"{o}:{r}", minutes=rnd.randint(0, 200000)))
    res = analyse(edges, NOW)
    assert not res.rings
    assert sum(1 for v in res.owners.values() if v["independence"] < 75) <= 2


def _account(name, phone):
    r = client.post("/v1/account", json={"name": name, "pin": "4821", "create": True, "contact": phone})
    assert r.status_code == 200, r.text
    return r.json()


def test_mutual_witnesses_count_half_and_self_is_refused():
    suffix = str(random.randint(10**5, 10**6))
    pa, pb = "0171" + suffix + "1", "0171" + suffix + "2"
    a, b = _account("Integrity A " + suffix, pa), _account("Integrity B " + suffix, pb)
    ha, hb = {"authorization": "Bearer " + a["token"]}, {"authorization": "Bearer " + b["token"]}
    assert client.post("/v1/circle", json={"session_id": a["sid"], "name": "Me", "phone": pa}, headers=ha).status_code == 400
    ea = khata.add(a["sid"], {"kind": "saving", "title": "Saved", "amount": 100, "happened_on": dt.date.today().isoformat()}, "en")
    eb = khata.add(b["sid"], {"kind": "saving", "title": "Saved", "amount": 100, "happened_on": dt.date.today().isoformat()}, "en")
    wa = client.post("/v1/circle", json={"session_id": a["sid"], "name": "B", "phone": pb}, headers=ha).json()
    wb = client.post("/v1/circle", json={"session_id": b["sid"], "name": "A", "phone": pa}, headers=hb).json()
    proofs.ask(a["sid"], "khata", str(ea["seq"]), [wa["id"]], "A", "en")
    proofs.ask(b["sid"], "khata", str(eb["seq"]), [wb["id"]], "B", "en")
    for ph in (pb, pa):
        code = sms.outbox_for(ph)[0]["body"].split("YES ")[1][:4]
        assert proofs.answer_text(ph, "YES " + code)["status"] == "yes"
    p = client.get("/v1/passport", params={"session_id": a["sid"]}, headers=ha).json()
    assert "mutual_witnesses" in p["flags"] and p["facts"]["confirmed_pct"] == 50 and p["facts"]["confirmed_raw_pct"] == 100
    proof = proofs.issue(a["sid"], "khata", str(ea["seq"]))
    w = proof["claim"]["witnesses"][0]
    assert w["flags"] == ["reciprocal"] and w["weight"] == 0.5 and proof["claim"]["independence"] == 50
    page = client.get(f"/p/{proof['id']}").text
    assert "Independence 50%" in page and "confirmed for each other" in page
