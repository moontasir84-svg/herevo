"""Instant delivery of a helper's reply to her open page.

Her page keeps one request open (/v1/inbox/{session}?wait=25). When a helper's message is saved, the request that
is waiting for her is woken at once (same server process), so the reply appears within a moment instead of at the
next poll. If the server ever runs several processes, each waiting request also re-checks the database every couple
of seconds, so a reply is never missed, only a little slower.
"""
from __future__ import annotations

import asyncio
import threading

_loop: asyncio.AbstractEventLoop | None = None
_waiting: dict[str, set[asyncio.Event]] = {}
_lock = threading.Lock()


def bind(loop: asyncio.AbstractEventLoop) -> None:
    global _loop
    _loop = loop


def notify(uid: str) -> None:
    """Called from any thread when a message for `uid` is saved."""
    loop = _loop
    if loop is None or loop.is_closed():
        return
    with _lock:
        events = list(_waiting.get(uid, ()))
    for ev in events:
        loop.call_soon_threadsafe(ev.set)


async def wait(uid: str, seconds: float) -> bool:
    """True if woken by a new message for `uid` within `seconds`."""
    bind(asyncio.get_running_loop())
    ev = asyncio.Event()
    with _lock:
        _waiting.setdefault(uid, set()).add(ev)
    try:
        await asyncio.wait_for(ev.wait(), seconds)
        return True
    except asyncio.TimeoutError:
        return False
    finally:
        with _lock:
            s = _waiting.get(uid)
            if s is not None:
                s.discard(ev)
                if not s:
                    _waiting.pop(uid, None)


def waiting(uid: str) -> bool:
    with _lock:
        return bool(_waiting.get(uid))
