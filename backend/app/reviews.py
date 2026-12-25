"""Which guidance a real person has checked, who, and when (data/reviews.yaml). Shown with every answer.

A sign-off belongs to the exact text that was read. Change one word and it no longer counts; after a year it is due again.
With no sign-off HerEvo says so ("not yet reviewed by a lawyer"), instead of leaving her to guess."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from functools import lru_cache

import yaml

from .packs import load_pack, packs_dir

VALID_DAYS = 365
WHO = {"rights": "law", "safety": "law", "health": "health"}  # which kind of reviewer an entry needs; anything else: an expert


def entry_hash(entry: dict, lang: str | None = None) -> str:
    """The words a reviewer signs. kind=facts covers the English text and its source; kind=language one translation."""
    loc = (entry.get("local") or {}).get(lang) if lang else None
    body = [loc["title"], " ".join(loc["text"].split())] if loc else [entry["title"], " ".join(entry["text"].split()), entry["source"]]
    return hashlib.sha256(json.dumps(body, ensure_ascii=False).encode()).hexdigest()[:12]


@lru_cache
def signoffs() -> list[dict]:
    path = packs_dir().parent / "reviews.yaml"
    if not path.exists():
        return []
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("signoffs") or []


def _latest(country: str, entry: dict, kind: str, lang: str | None, today: dt.date) -> dict:
    mine = [s for s in signoffs() if s.get("country") == country and s.get("entry") == entry["id"] and s.get("kind") == kind
            and (kind == "facts" or s.get("lang") == lang)]
    if not mine:
        return {"status": "none"}
    s = max(mine, key=lambda x: str(x["on"]))
    on = dt.date.fromisoformat(str(s["on"]))
    if s.get("text") != entry_hash(entry, lang if kind == "language" else None):
        return {"status": "changed"}
    if on > today or (today - on).days > VALID_DAYS:
        return {"status": "due"}
    return {"status": "reviewed", "by": s["by"], "role": s["role"], "on": on.isoformat()}


def of(country: str, chunk_id: str, lang: str = "en", today: dt.date | None = None) -> dict | None:
    """{needs, updated, facts: {...}, language: {...} | None} for one source, or None when the entry is unknown."""
    pack = load_pack(country)
    entry = next((e for e in pack["entries"] if e["id"] == chunk_id.split("#")[0]), None)
    if not entry:
        return None
    today = today or dt.date.today()
    translated = lang != "en" and lang in (entry.get("local") or {})
    return {"needs": WHO.get(entry["module"], "expert"),
            "updated": str(entry.get("updated") or pack.get("entries_updated") or pack["version"]),
            "facts": _latest(country, entry, "facts", None, today),
            "language": _latest(country, entry, "language", lang, today) if translated else None}


def counts(country: str) -> dict:
    """How many entries of a pack a person has signed, for the Command Center."""
    entries = load_pack(country)["entries"]
    return {"entries": len(entries), "facts": sum(of(country, e["id"])["facts"]["status"] == "reviewed" for e in entries)}
