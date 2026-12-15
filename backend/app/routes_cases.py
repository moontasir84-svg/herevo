"""Web routes for the evidence file and the claim file: hers, legal aid's view by her code, and the public check."""
from __future__ import annotations

import html

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field

from . import cases
from .routes_proof import CSS, _base

router = APIRouter()
NOINDEX = {"X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"}


def _owner(session_id: str, authorization: str | None) -> str:
    from .main import _owner as owner
    return owner(session_id, authorization)


def _limited(key: str, limit: int) -> bool:
    from .main import rate_limited
    return rate_limited(key, limit)


def _call(fn, *a, **k):
    try:
        return fn(*a, **k)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


class CaseIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    title: str = Field(min_length=2, max_length=140)
    about: str = Field(default="other", max_length=20)
    kind: str = Field(default="evidence", pattern=r"^(evidence|claim)$")
    country: str = Field(default="BD", max_length=2)
    lang: str = Field(default="bn", max_length=5)


class ItemIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    kind: str = Field(pattern=r"^(note|photo|audio|document|khata)$")
    text: str | None = Field(default=None, max_length=4000)
    data: str | None = Field(default=None, max_length=3_500_000)
    mime: str | None = Field(default=None, max_length=40)
    caption: str | None = Field(default=None, max_length=200)
    khata_seq: int | None = None
    happened_on: str | None = Field(default=None, max_length=10)


class ClaimIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    role: str = Field(pattern=r"^(wife|daughter)$")
    deceased: str = Field(pattern=r"^(husband|father|mother)$")
    wives: int = Field(default=0, ge=0, le=4)
    husband: bool = False
    sons: int = Field(default=0, ge=0, le=20)
    daughters: int = Field(default=0, ge=0, le=20)
    father: bool = False
    mother: bool = False
    siblings: int | None = Field(default=None, ge=0, le=30)
    land: float | None = Field(default=None, gt=0, le=1_000_000)
    unit: str | None = Field(default=None, max_length=20)
    her_name: str | None = Field(default=None, max_length=60)
    deceased_name: str | None = Field(default=None, max_length=60)
    died_on: str | None = Field(default=None, max_length=30)
    to: str | None = Field(default=None, max_length=120)


class CaseShareIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    partner: str | None = Field(default=None, max_length=80)
    days: int = Field(default=30, ge=1, le=180)


@router.post("/v1/cases")
def case_new(body: CaseIn, authorization: str | None = Header(default=None)):
    owner = _owner(body.session_id, authorization)
    if _limited("case:" + body.session_id, 30):
        raise HTTPException(429, "Too many files. Please wait.")
    return _call(cases.create, owner, body.title, body.about, body.kind, body.country.upper(), body.lang)


@router.get("/v1/cases")
def case_list(session_id: str = Query(min_length=8, max_length=100), authorization: str | None = Header(default=None)):
    return {"files": cases.list_files(_owner(session_id, authorization))}


@router.get("/v1/cases/{cid}")
def case_get(cid: str, request: Request, session_id: str = Query(min_length=8, max_length=100),
             authorization: str | None = Header(default=None)):
    owner = _owner(session_id, authorization)
    f = _call(cases.get, owner, cid)
    f["letter"] = cases.letter(owner, cid, _base(request)) if f["claim"] else None
    return f


@router.delete("/v1/cases/{cid}")
def case_delete(cid: str, session_id: str = Query(min_length=8, max_length=100), authorization: str | None = Header(default=None)):
    _call(cases.delete, _owner(session_id, authorization), cid)
    return {"ok": True}


@router.post("/v1/cases/{cid}/items")
def case_item(cid: str, body: ItemIn, authorization: str | None = Header(default=None)):
    owner = _owner(body.session_id, authorization)
    if _limited("caseitem:" + body.session_id, 60):
        raise HTTPException(429, "Too many items. Please wait.")
    return _call(cases.add_item, owner, cid, body.kind, body.text, body.data, body.mime, body.caption, body.khata_seq, body.happened_on)


@router.get("/v1/cases/{cid}/items/{iid}/file")
def case_file(cid: str, iid: int, session_id: str = Query(min_length=8, max_length=100), authorization: str | None = Header(default=None)):
    _call(cases.get, _owner(session_id, authorization), cid)
    got = cases.file_bytes(cid.upper(), iid)
    if not got:
        raise HTTPException(404, "No file")
    return Response(got[0], media_type=got[1], headers=NOINDEX)


@router.put("/v1/cases/{cid}/claim")
def case_claim(cid: str, body: ClaimIn, request: Request, authorization: str | None = Header(default=None)):
    owner = _owner(body.session_id, authorization)
    return _call(cases.set_claim, owner, cid, body.model_dump(exclude={"session_id"}), _base(request))


@router.post("/v1/cases/{cid}/share")
def case_share(cid: str, body: CaseShareIn, authorization: str | None = Header(default=None)):
    owner = _owner(body.session_id, authorization)
    return _call(cases.share, owner, cid, body.partner, body.days)


@router.delete("/v1/cases/share/{token}")
def case_unshare(token: str, session_id: str = Query(min_length=8, max_length=100), authorization: str | None = Header(default=None)):
    if not cases.cancel_share(_owner(session_id, authorization), token):
        raise HTTPException(404, "No such code")
    return {"ok": True}


# ------------------------------------------------------------------ legal aid's view, and the public check
PAGE_CSS = CSS.replace("</style>", """
.item{border-top:1px solid #2e4236;padding:14px 0}.item:first-child{border-top:0}.item img{max-width:100%;border-radius:10px;margin:8px 0}
.item audio{width:100%;margin:8px 0}.meta{font-size:13px;color:#b9c8bd}.tag{display:inline-block;font-size:12px;font-weight:700;padding:2px 8px;border-radius:99px;background:#2e4236;margin-right:6px}
pre{white-space:pre-wrap;font:15px/1.5 system-ui,"Noto Sans Bengali",sans-serif;background:#0c110d;border-radius:12px;padding:14px}
table{border-collapse:collapse;width:100%;font-size:15px}td,th{text-align:left;padding:6px 4px;border-bottom:1px solid #2e4236}
@media print{body{background:#fff;color:#000}.card{border-color:#999;background:#fff}.muted,.meta,code{color:#333}.noprint{display:none}}
</style>""")
VERIFY_JS = """<script>
async function vf(e){const f=e.target.files[0];if(!f)return;const b=await f.arrayBuffer();const h=[...new Uint8Array(await crypto.subtle.digest('SHA-256',b))].map(x=>x.toString(16).padStart(2,'0')).join('');
const row=document.querySelector('[data-sha="'+h+'"]');document.getElementById('vr').innerHTML=row?'<b class=ok>✓ This file matches item '+row.dataset.item+', received '+row.dataset.at+'.</b>':'<b class=bad>✗ This file matches nothing in this record. It is not the same file.</b>';}
</script>"""


def _items_html(f: dict, token: str | None) -> str:
    out = []
    for i in f["items"]:
        chk = (f.get("checks") or {}).get(i["id"], {})
        ok = chk.get("unchanged") and chk.get("signature_ok")
        status = "" if not chk else ("<span class=ok>✓ unchanged since received</span>" if ok else "<span class=bad>✗ does not match its receipt</span>")
        body = ""
        if token and i["kind"] == "photo":
            body = f"<img src='/e/{token}/f/{i['id']}' alt=''>"
        elif token and i["kind"] == "audio":
            body = f"<audio controls preload=none src='/e/{token}/f/{i['id']}'></audio>"
        elif token and i["kind"] == "document":
            body = f"<p><a href='/e/{token}/f/{i['id']}' style='color:#9be15d'>Open the document</a></p>"
        if token and i.get("text"):
            body += f"<pre>{html.escape(i['text'])}</pre>"
        out.append(f"""<div class=item><span class=tag>{html.escape(i['kind'])}</span><b>{html.escape(i.get('caption') or '')}</b>
<div class=meta>{'Happened ' + i['happened_on'] + ' · ' if i['happened_on'] else ''}Received by HerEvo {i['received_at'].replace('T', ' ')} UTC</div>
{body}<div class=meta>{status}{f" · <a style='color:#9be15d' href='{html.escape(i['offline'])}'>check this receipt offline</a>" if i.get('offline') else ''}</div><code data-sha="{i['sha256']}" data-item="{i['id']}" data-at="{i['received_at'][:10]}">sha256 {i['sha256']}</code></div>""")
    return "".join(out) or "<p class=muted>No items yet.</p>"


def _land(x) -> str:
    return "" if x is None else format(x, "g")


def _claim_html(f: dict) -> str:
    c = f.get("claim")
    if not c:
        return ""
    h = c["hers"]
    rows = "".join(f"<tr><td>{s['heir']}{' ×' + str(s['count']) if s['count'] > 1 else ''}</td><td>{s['num']}/{s['den']}{' each' if s['count'] > 1 else ''}</td>"
                   f"<td>{s['pct']:g}%</td><td>{_land(s['land_each'])}</td></tr>" for s in c["shares"])
    letter = f.get("letter") or {}
    return f"""<div class=card><h2>The claim</h2><p>Her share as the {html.escape(c['facts']['role'])}: <b>{h['num']}/{h['den']} ({h['pct']:g}%)</b>
{(' = ' + format(h['land'], 'g') + ' ' + html.escape(h.get('unit') or '')) if h.get('land') else ''}</p>
<table><tr><th>Heir</th><th>Share</th><th>%</th><th>Land</th></tr>{rows}</table>
<p class=meta>{html.escape(c['law'])}. Computed by HerEvo's calculator, not by AI. {html.escape(c['disclaimer'].get('en', ''))}</p>
{''.join(f'<h3>Claim letter ({lg})</h3><pre>{html.escape(t)}</pre>' for lg, t in letter.items())}</div>"""


@router.get("/e/{token}", response_class=HTMLResponse)
def legal_view(token: str, request: Request):
    if token.lower() == "verify":
        raise HTTPException(404, "Not found")
    f = cases.by_share(token, base_url=_base(request))
    if not f:
        return HTMLResponse(f"<!doctype html>{PAGE_CSS}<main><h1>HerEvo file</h1><p class=bad>This code was cancelled by her, has expired, or does not exist.</p></main>",
                            404, headers=NOINDEX)
    wits = [w for w in f["witnesses"] if w["status"] == "yes"]
    proofs_html = "".join(f"<li><a style='color:#9be15d' href='/p/{p['id']}'>{p['id']}</a> · issued {p['issued_at'][:10]}{' · revoked' if p['revoked'] else ''}</li>"
                          for p in f["proofs"])
    return HTMLResponse(f"""<!doctype html><html lang=en><title>HerEvo file {html.escape(f['id'])}</title>{PAGE_CSS}<main>
<h1>{html.escape(f['title'])}</h1><p class=muted>HerEvo {'claim' if f['kind'] == 'claim' else 'evidence'} file {html.escape(f['id'])} · about: {html.escape(f['about'])}
· shared by her{(' with ' + html.escape(f['shared_with'])) if f.get('shared_with') else ''}. Confidential: shared for legal help only.</p>
<div class=card><dl><dt>Items</dt><dd>{len(f['items'])}, each with a receipt signed by HerEvo</dd>
<dt>Confirmed by people she chose, from their own phones</dt><dd>{len(wits)}{' (' + ', '.join(html.escape(w.get('relation') or 'witness') + ' by ' + (w.get('channel') or 'phone') for w in wits) + ')' if wits else ''}</dd>
{f'<dt>Proofs</dt><dd><ul style="padding-left:18px;font-weight:400">{proofs_html}</ul></dd>' if proofs_html else ''}
<dt>Fingerprint of the whole file</dt><dd><code>{f['fingerprint']}</code></dd></dl></div>
{_claim_html(f)}<div class=card><h2>Timeline</h2>{_items_html(f, token)}</div>
<div class="card noprint"><h2>Check a copy</h2><p class=muted>Have a copy of a photo or recording from this file? Choose it here: your browser computes its fingerprint (nothing is uploaded) and checks it against the receipts above.</p>
<input type=file onchange="vf(event)"><p id=vr></p></div>
<p class=muted>Receipts are signed with Ed25519; HerEvo's public key is at <code>/.well-known/herevo-proof-key</code>. HerEvo · herevo.onrender.com</p></main>{VERIFY_JS}""",
        headers=NOINDEX)


@router.get("/e/{token}/f/{iid}")
def legal_file(token: str, iid: int):
    f = cases.by_share(token, count=False)
    if not f:
        raise HTTPException(404, "Not found")
    got = cases.file_bytes(f["id"], iid)
    if not got:
        raise HTTPException(404, "No file")
    return Response(got[0], media_type=got[1], headers=NOINDEX)


@router.get("/e/verify/{cid}", response_class=HTMLResponse)
def public_check(cid: str):
    """Anyone with the file number sees whether each item is unchanged since HerEvo received it, and when. No content."""
    from . import db
    with db.pool().connection() as conn:
        r = conn.execute("SELECT id, owner FROM case_files WHERE id = %s", (cid.upper(),)).fetchone()
    if not r:
        return HTMLResponse(f"<!doctype html>{PAGE_CSS}<main><h1>No such file</h1></main>", 404, headers=NOINDEX)
    f = cases.get(r["owner"], r["id"])
    f["checks"] = {i["id"]: cases.check_item(r["id"], i["id"]) for i in f["items"]}
    for i in f["items"]:
        i["caption"] = None
    return HTMLResponse(f"""<!doctype html><html lang=en><title>HerEvo file check {html.escape(r['id'])}</title>{PAGE_CSS}<main>
<h1>Check HerEvo file {html.escape(r['id'])}</h1><p class=muted>What was received, when, and whether it is unchanged. The content is not shown here.</p>
<div class=card>{_items_html(f, None)}</div><div class=card><h2>Check a copy</h2><input type=file onchange="vf(event)"><p id=vr></p></div></main>{VERIFY_JS}""",
        headers=NOINDEX)
