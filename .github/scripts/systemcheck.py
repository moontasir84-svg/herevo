"""End-to-end check of the live HerEvo: proof engine, samity, passport, lender API, files, USSD, partners.
Made-up data only (the live site runs in test mode). Run by .github/workflows/systemcheck.yml."""
import json
import os
import random
import sys
import time
import urllib.parse
import urllib.request

B = os.environ.get("BASE", "https://herevo.onrender.com")
WANT = os.environ.get("WANT", "")
SID = f"ci-check-{random.randint(10**6, 10**7)}"
PH = lambda: "0171" + str(random.randint(10**6, 9 * 10**6))  # noqa: E731
ok = True


def call(method, path, body=None, form=None, headers=None, raw=False):
    data, hd = None, dict(headers or {})
    if body is not None:
        data, hd["content-type"] = json.dumps(body).encode(), "application/json"
    if form is not None:
        data, hd["content-type"] = urllib.parse.urlencode(form).encode(), "application/x-www-form-urlencoded"
    req = urllib.request.Request(B + path, data=data, method=method, headers=hd)
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            txt = r.read().decode()
            return r.status, (txt if raw else json.loads(txt))
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))


for i in range(40):  # wait for the deploy
    st, v = call("GET", "/v1/version")
    if st == 200 and (not WANT or WANT in json.dumps(v)):
        break
    time.sleep(15)
print("version", v)
check("deployed version", not WANT or WANT in json.dumps(v))

# samity confirmed by its members
st, g = call("POST", "/v1/groups", {"session_id": SID, "name": "CI Shapla", "members": ["Rina", "Nasrin"], "place": "Test",
                                     "country": "BD", "lang": "en", "weekly_saving": 50})
gid, mems = g["group"]["id"], g["members"]
rp, np_ = PH(), PH()
for m, p in zip(mems, (rp, np_)):
    call("POST", f"/v1/groups/{gid}/members/{m['id']}/phone", {"session_id": SID, "phone": p})
call("POST", f"/v1/groups/{gid}/meeting", {"session_id": SID})
for m in mems:
    call("POST", f"/v1/groups/{gid}/events", {"session_id": SID, "kind": "saving", "member_id": m["id"], "amount": 50})
call("POST", f"/v1/groups/{gid}/close", {"session_id": SID})
st, b = call("GET", f"/v1/groups/{gid}?session_id={SID}")
mid = b["meeting"]["id"]
st, r = call("POST", f"/v1/groups/{gid}/meetings/{mid}/confirm", {"session_id": SID})
check("member lines texted", st == 200 and r.get("sent") == 2, r)
st, sm = call("GET", f"/v1/sim/sms?phone={rp}")
body = sm["messages"][0]["body"] if st == 200 and sm["messages"] else ""
check("member got her line", "group book" in body, body)
st, u = call("POST", "/v1/ussd", form={"sessionId": "ci", "serviceCode": "*384#", "phoneNumber": rp, "text": "0*2"}, raw=True)
check("USSD shows the request", st == 200 and u.startswith("CON"), u)
st, u = call("POST", "/v1/ussd", form={"sessionId": "ci", "serviceCode": "*384#", "phoneNumber": rp, "text": "0*2*1"}, raw=True)
check("USSD answer recorded", "Thank you" in u, u)
code = body.split("YES ")[1][:4] if "YES " in body else "0000"
st, sm2 = call("GET", f"/v1/sim/sms?phone={np_}")
c2 = sm2["messages"][0]["body"].split("YES ")[1][:4]
call("POST", "/v1/sim/sms/reply", form={"phone": np_, "text": "NO " + c2})
st, c = call("GET", f"/v1/groups/{gid}/meetings/{mid}/confirm?session_id={SID}")
check("dispute shows", st == 200 and len(c.get("disputes", [])) == 1, c)
st, u = call("POST", "/v1/ussd", form={"sessionId": "ci", "serviceCode": "*384#", "phoneNumber": rp, "text": "0*1"}, raw=True)
check("USSD balance", "saved Tk 50" in u, u)

# credit passport and lender API
st, k = call("POST", "/v1/khata", {"session_id": SID, "entries": [{"kind": "saving", "title": "Saved", "amount": 100, "currency": "BDT",
                                                                    "happened_on": time.strftime("%Y-%m-%d")}], "country": "BD", "lang": "en"})
st, pp = call("GET", f"/v1/passport?session_id={SID}")
check("her passport", st == 200 and 0 <= pp["score"] <= 100 and len(pp["factors"]) == 6, pp)
st, sh = call("POST", "/v1/passport/share", {"session_id": SID, "partner": "CI lender"})
st, lender = call("POST", "/v1/partners", {"name": "CI check lender", "kind": "lender", "country": "BD"})
key = {"X-Api-Key": lender["api_key"]}
st, got = call("GET", f"/v1/lender/passport/{sh['token']}", headers=key)
check("lender check", st == 200 and got["billing"]["dividend_to_her_group"] == 15, got)
st, v2 = call("POST", "/v1/passport/verify", {"passport": got["passport"], "signature": got["signature"]})
check("passport signature verifies", v2.get("valid") is True, v2)
st, inv = call("GET", "/v1/partners/me/invoice", headers=key)
check("lender invoice", st == 200 and inv["lines"][0]["qty"] == 1, inv)

# evidence and claim files
st, f = call("POST", "/v1/cases", {"session_id": SID, "title": "CI claim", "about": "inheritance", "kind": "claim", "lang": "en"})
call("POST", f"/v1/cases/{f['id']}/items", {"session_id": SID, "kind": "note", "text": "made-up note"})
st, cl = call("PUT", f"/v1/cases/{f['id']}/claim", {"session_id": SID, "role": "daughter", "deceased": "father", "sons": 2,
                                                     "daughters": 1, "wives": 1, "land": 160})
check("claim share 7/40 = 28", st == 200 and cl["hers"]["num"] == 7 and cl["hers"]["den"] == 40 and cl["hers"]["land"] == 28, cl)
st, es = call("POST", f"/v1/cases/{f['id']}/share", {"session_id": SID})
st, page = call("GET", f"/e/{es['token']}", raw=True)
check("legal-aid page", st == 200 and "made-up note" in page and "7/40" in page)
call("DELETE", f"/v1/cases/{f['id']}?session_id={SID}")
# a proof, its independence, and its offline link checked with only the public key
wp = PH()
st, person = call("POST", "/v1/circle", {"session_id": SID, "name": "CI witness", "phone": wp, "relation": "neighbour"})
st, kh = call("GET", f"/v1/khata?session_id={SID}")
seq = kh["entries"][0]["seq"]
call("POST", "/v1/witness/ask", {"session_id": SID, "kind": "khata", "ref": str(seq), "people": [person["id"]], "asker": "CI", "lang": "en"})
st, sm3 = call("GET", f"/v1/sim/sms?phone={wp}")
c3 = sm3["messages"][0]["body"].split("YES ")[1][:4]
call("POST", "/v1/sim/sms/reply", form={"phone": wp, "text": "YES " + c3})
st, proof = call("POST", "/v1/proofs", {"session_id": SID, "kind": "khata", "ref": str(seq)})
check("proof with independence", st == 200 and proof["claim"].get("independence") == 100, proof)
import base64, zlib  # noqa: E401,E402
frag = proof["offline"].split("#", 1)[1]
packed, sig = frag.split(".")
msg = zlib.decompress(base64.urlsafe_b64decode(packed + "=" * (-len(packed) % 4)), -15)
st, key = call("GET", "/.well-known/herevo-proof-key")
try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    pk = key["key"]
    Ed25519PublicKey.from_public_bytes(base64.urlsafe_b64decode(pk + "=" * (-len(pk) % 4))).verify(
        base64.urlsafe_b64decode(sig + "=" * (-len(sig) % 4)), msg)
    good = True
except Exception as e:  # noqa: BLE001
    good = False
    print("verify error", e, key)
check("offline link verifies with only the public key", good)
st, vpage = call("GET", "/v", raw=True)
check("offline checker page", st == 200 and "edVerify" in vpage and "__HEREVO_KEY__" not in vpage)
t0 = time.time()
st, ib = call("GET", f"/v1/inbox/{SID}?wait=2&ack=0")
check("helper inbox waits and answers", st == 200 and ib == {"messages": []} and 1.5 <= time.time() - t0 < 15, (st, ib))
st, cmd = call("GET", "/v1/command")
check("helper response times in the command centre", st == 200 and "median_first_reply_min" in (cmd.get("helpers") or {}))
st, pr = call("GET", "/v1/pricing")
check("pricing", st == 200 and pr["dividend_share"] == 0.25)
st, app = call("GET", "/", raw=True)
check("app has the new screens", st == 200 and "PassportView" in app and "CasesView" in app and "PartnersView" in app)
print("ALL PASSED" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
