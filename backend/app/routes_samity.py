"""Web routes for the samity confirmed by its members: phones, balances, confirmations, disputes, share-out."""
from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from . import samity
from .routes_proof import _base

router = APIRouter()


def _group(gid: str, session_id: str, authorization: str | None) -> dict:
    from .main import _group as group
    return group(gid, session_id, authorization)


class PhoneIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)
    phone: str = Field(min_length=6, max_length=24)


class SessionOnly(BaseModel):
    session_id: str = Field(min_length=8, max_length=100)


@router.post("/v1/groups/{gid}/members/{mid}/phone")
def member_phone(gid: str, mid: int, body: PhoneIn, authorization: str | None = Header(default=None)):
    g = _group(gid, body.session_id, authorization)
    try:
        return samity.set_phone(g["owner"], gid, mid, body.phone)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/v1/groups/{gid}/balances")
def group_balances(gid: str, session_id: str, authorization: str | None = Header(default=None)):
    return {"members": samity.balances(_group(gid, session_id, authorization))}


@router.post("/v1/groups/{gid}/meetings/{meeting_id}/confirm")
def meeting_confirm(gid: str, meeting_id: int, body: SessionOnly, request: Request, authorization: str | None = Header(default=None)):
    g = _group(gid, body.session_id, authorization)
    try:
        sent = samity.ask_members(g["owner"], gid, meeting_id, _base(request))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {**sent, "members": samity.confirmations(g["owner"], gid, meeting_id)}


@router.get("/v1/groups/{gid}/meetings/{meeting_id}/confirm")
def meeting_confirmations(gid: str, meeting_id: int, session_id: str, authorization: str | None = Header(default=None)):
    g = _group(gid, session_id, authorization)
    return {"members": samity.confirmations(g["owner"], gid, meeting_id), "disputes": samity.disputes(g["owner"], gid)}


@router.get("/v1/groups/{gid}/shareout")
def shareout(gid: str, session_id: str, authorization: str | None = Header(default=None)):
    return samity.share_out(_group(gid, session_id, authorization))


@router.post("/v1/groups/{gid}/shareout/send")
def shareout_send(gid: str, body: SessionOnly, authorization: str | None = Header(default=None)):
    g = _group(gid, body.session_id, authorization)
    return {"sent": samity.send_share_out(g["owner"], gid)}
