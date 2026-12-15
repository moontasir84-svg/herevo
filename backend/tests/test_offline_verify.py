"""Offline checking: the link carries the signed claim; the page's own Ed25519 code (no server) accepts genuine
proofs and rejects changed ones. The JavaScript is run with Node when it is installed."""
import base64
import json
import shutil
import subprocess
import zlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import proofs
from app.main import app

client = TestClient(app)
WEB = Path(__file__).resolve().parents[2] / "web" / "verify.html"


def _unpack(link: str) -> tuple[bytes, str]:
    p, s = link.split("#", 1)[1].split(".")
    return zlib.decompress(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)), -15), s


def test_offline_link_round_trips_and_page_has_the_key():
    claim = {"v": 1, "issuer": "HerEvo", "id": "HP-TEST-0001", "kind": "saving", "amount": 100.0, "note": "সঞ্চয়"}
    sig = proofs.sign(claim)
    msg, s = _unpack(proofs.offline(claim, sig, "https://x"))
    assert msg == proofs.canonical(claim) and s == sig
    page = client.get("/v").text
    assert proofs.public_key() in page and "__HEREVO_KEY__" not in page


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_the_pages_own_verifier_in_node(tmp_path):
    claims = [{"v": 1, "id": f"HP-T{i}", "kind": "saving", "amount": 50 * i, "w": "সাক্ষী"} for i in range(5)]
    vec = []
    for c in claims:
        sig = proofs.sign(c)
        msg, _ = _unpack(proofs.offline(c, sig))
        vec.append({"msg": base64.b64encode(msg).decode(), "sig": sig})
    (tmp_path / "v.json").write_text(json.dumps({"key": proofs.public_key(), "vec": vec}))
    script = tmp_path / "t.mjs"
    script.write_text(f"""
import fs from 'fs';
const html = fs.readFileSync({json.dumps(str(WEB))}, 'utf8');
const code = '//' + html.split('// ---- Ed25519')[1].split('// ---- the payload')[0];
const d = JSON.parse(fs.readFileSync({json.dumps(str(tmp_path / 'v.json'))}, 'utf8'));
const u = (s) => {{ s = s.replace(/-/g, '+').replace(/_/g, '/'); s += '='.repeat((4 - s.length % 4) % 4); return Uint8Array.from(Buffer.from(s, 'base64')); }};
let good = 0, bad = 0;
for (const plain of [false, true]) {{
  const subtle = plain ? {{importKey: async () => {{ throw 0; }}, digest: crypto.subtle.digest.bind(crypto.subtle)}} : crypto.subtle;
  const verify = new Function('crypto', code + '; return edVerify;')({{subtle}});
  for (const v of d.vec) {{
    if (await verify(u(d.key), u(v.sig), u(v.msg))) good++;
    const m = u(v.msg); m[5] ^= 1; if (!(await verify(u(d.key), u(v.sig), m))) bad++;
  }}
}}
console.log(JSON.stringify({{good, bad}}));
""")
    out = json.loads(subprocess.run(["node", str(script)], capture_output=True, text=True, timeout=60).stdout)
    assert out == {"good": 10, "bad": 10}


def test_simulated_collusion_is_caught_and_honest_women_are_not_flagged():
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "eval" / "integrity"))
    import simulate
    r = simulate.run(range(3))
    k = r["by_kind"]
    assert r["detectable_cheating_caught_pct"] >= 95
    assert k["honest"]["flagged_pct"] <= 1 and k["honest_leader"]["flagged_pct"] <= 1
    assert k["ring"]["avg_independence"] <= 30 and k["pair"]["avg_independence"] <= 50
