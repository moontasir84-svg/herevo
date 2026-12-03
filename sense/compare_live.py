"""Ask the live server's big AI the same hand-written test items, and score its answers like HerEvo Sense's.

Run (GitHub Actions, where the live server is reachable): python3 sense/compare_live.py https://herevo.onrender.com
Prints a JSON block to paste into sense/results.json under "compare".
"""
import json
import sys
import time
import urllib.request

BASE = sys.argv[1].rstrip("/")
rows = [json.loads(l) for l in open("sense/testset2.jsonl")]
say = [r for r in rows if r["task"] == "say"]
pap = [r for r in rows if r["task"] == "paper"]


def post(texts, paper):
    req = urllib.request.Request(BASE + "/v1/sense/compare", data=json.dumps({"texts": texts, "paper": paper}).encode(),
                                 headers={"content-type": "application/json"})
    for attempt in range(4):
        try:
            return json.load(urllib.request.urlopen(req, timeout=120))
        except Exception as e:  # noqa: BLE001
            print("retry", attempt, e, file=sys.stderr)
            time.sleep(20 * (attempt + 1))
    return {"model": None, "items": []}


got, model = {}, None
for i in range(0, len(say), 15):
    chunk = say[i:i + 15]
    r = post([x["text"] for x in chunk], False)
    model = model or r.get("model")
    for it in r["items"]:
        if 0 <= it["i"] < len(chunk):
            got[chunk[it["i"]]["text"]] = it
    time.sleep(8)
pgot = {}
for i in range(0, len(pap), 13):
    chunk = pap[i:i + 13]
    r = post([x["text"] for x in chunk], True)
    for it in r["items"]:
        if 0 <= it["i"] < len(chunk):
            pgot[chunk[it["i"]]["text"]] = it["label"]
    time.sleep(8)

answered = [r for r in say if r["text"] in got]
acc = lambda f: sum(f(r) for r in answered) / max(1, len(answered))  # noqa: E731
now = [r for r in answered if r["urgency"] == "now"]
res = {"model": model, "answered": len(answered), "of": len(say),
       "moment_acc": acc(lambda r: got[r["text"]]["moment"] == r["moment"]),
       "urgency_acc": acc(lambda r: got[r["text"]]["urgency"] == r["urgency"]),
       "kind_acc": acc(lambda r: got[r["text"]]["kind"] == r["kind"]),
       "now_recall": sum(got[r["text"]]["urgency"] == "now" for r in now) / max(1, len(now)),
       "now_false_alarms": sum(got[r["text"]]["urgency"] == "now" and r["urgency"] != "now" for r in answered),
       "paper_acc": sum(pgot.get(r["text"]) == r["paper"] for r in pap) / len(pap), "paper_answered": len(pgot)}
print("COMPARE " + json.dumps(res))
