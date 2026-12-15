"""Web routes for the credit passport (hers), partner sign-up, and the lender API (metered)."""
from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field

from . import partners, passport, pricing, proofs

router = APIRouter()


def _owner(session_id: str, authorization: str | None) -> str:
    from .main import _owner as owner
    return owner(session_id, authorization)


def _limited(key: str, limit: int) -> bool:
    from .main import rate_limited
    return rate_limited(key, limit)


def _partner(x_api_key: str | None, authorization: str | None) -> dict:
    p = partners.by_key(x_api_key or authorization)
    if not p:
        raise HTTPException(401, "A partner API key is needed (header X-Api-Key). Sign up at /v1/partners.")
    return p


# ------------------------------------------------------------------ hers
@router.get("/v1/passport")
def my_passport(session_id: str = Query(min_length=8, max_length=100), authorization: str | None = Header(default=None)):
    owner = _owner(session_id, authorization)
    return {**passport.for_self(owner), "shares": passport.shares(owner), "dividends": passport.dividends(owner)}


class ShareIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    partner: str | None = Field(default=None, max_length=80)
    days: int = Field(default=14, ge=1, le=90)
    holder: str = Field(default="self", pattern=r"^(self|member)$")
    group_id: str | None = Field(default=None, max_length=40)
    member_id: int | None = None
    dividend_gid: str | None = Field(default=None, max_length=40)


@router.post("/v1/passport/share")
def passport_share(body: ShareIn, authorization: str | None = Header(default=None)):
    owner = _owner(body.session_id, authorization)
    if _limited("pshare:" + body.session_id, 20):
        raise HTTPException(429, "Too many codes. Please wait.")
    try:
        return passport.share(owner, body.partner, body.days, body.holder, body.group_id, body.member_id, body.dividend_gid)
    except ValueError as e:
        raise HTTPException(404, str(e))


@router.delete("/v1/passport/share/{token}")
def passport_cancel(token: str, session_id: str = Query(min_length=8, max_length=100),
                    authorization: str | None = Header(default=None)):
    if not passport.cancel(_owner(session_id, authorization), token):
        raise HTTPException(404, "No such code")
    return {"ok": True}


@router.get("/v1/groups/{gid}/members/{mid}/passport")
def member_passport(gid: str, mid: int, session_id: str = Query(min_length=8, max_length=100),
                    authorization: str | None = Header(default=None)):
    from .main import _group
    _group(gid, session_id, authorization)
    try:
        return passport.for_member(gid, mid)
    except ValueError as e:
        raise HTTPException(404, str(e))


# ------------------------------------------------------------------ partners
class PartnerIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    kind: str = Field(pattern=r"^(lender|ngo|legal)$")
    country: str = Field(default="BD", max_length=2)
    email: str | None = Field(default=None, max_length=120)
    plan: str | None = Field(default=None, max_length=20)


@router.post("/v1/partners")
def partner_sign_up(body: PartnerIn):
    if _limited("partner-signup", 30):
        raise HTTPException(429, "Too many sign-ups. Please wait.")
    try:
        return partners.sign_up(body.name, body.kind, body.country, body.email, body.plan)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/v1/partners/me")
def partner_me(month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
               x_api_key: str | None = Header(default=None), authorization: str | None = Header(default=None)):
    p = _partner(x_api_key, authorization)
    return partners.usage(p["id"], month)


@router.get("/v1/partners/me/invoice")
def partner_invoice(month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
                    x_api_key: str | None = Header(default=None), authorization: str | None = Header(default=None)):
    return partners.invoice(_partner(x_api_key, authorization)["id"], month)


class JoinIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    code: str | None = Field(default=None, max_length=20)


@router.post("/v1/groups/{gid}/programme")
def group_join(gid: str, body: JoinIn, authorization: str | None = Header(default=None)):
    from .main import _group
    g = _group(gid, body.session_id, authorization)
    try:
        return partners.join(g["id"], g["owner"], body.code)
    except ValueError as e:
        raise HTTPException(404, str(e))


@router.post("/v1/partners/me/rotate")
def partner_rotate(x_api_key: str | None = Header(default=None), authorization: str | None = Header(default=None)):
    p = _partner(x_api_key, authorization)
    return {"api_key": partners.rotate_key(p["id"])}


@router.get("/v1/pricing")
def pricing_table():
    return pricing.table()


# ------------------------------------------------------------------ the lender API
@router.get("/v1/lender/passport/{token}")
def lender_check(token: str, x_api_key: str | None = Header(default=None), authorization: str | None = Header(default=None)):
    p = _partner(x_api_key, authorization)
    if p["kind"] != "lender":
        raise HTTPException(403, "Passport checks are for lender accounts.")
    if _limited("lcheck:" + p["id"], 120):
        raise HTTPException(429, "Too many checks. Please wait.")
    try:
        return passport.check(p, token)
    except LookupError:
        raise HTTPException(404, "No such passport code. Ask her for the code on her HerEvo screen.")
    except PermissionError as e:
        raise HTTPException(410, str(e))


class VerifyIn(BaseModel):
    passport: dict
    signature: str = Field(min_length=10, max_length=200)


@router.post("/v1/passport/verify")
def passport_verify(body: VerifyIn):
    """Anyone holding a passport a lender stored can check it was issued by HerEvo and not changed since."""
    return {"valid": proofs.check(body.passport, body.signature), "public_key": proofs.public_key()}
