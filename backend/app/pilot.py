"""The pilot scorecard: do women come back in weeks 2, 6 and 12? Counted from what the app already keeps (dates only), so a pilot
needs no extra form for it. No name, message or id leaves this file, and a group smaller than MIN_WOMEN is never shown.

A woman's first day is the first day she asked something or saved a record. "Week 2" is days 8 to 14 after it, "week 6" days
36 to 42, "week 12" days 78 to 84. She counts for a week only once that week is over for her, so a new pilot does not look bad
because women started yesterday."""
from __future__ import annotations

import datetime as dt
import time

from . import db

WINDOWS = {"week2": (8, 14), "week6": (36, 42), "week12": (78, 84)}
MIN_WOMEN = 5
LOOK_BACK_DAYS = 180
_cache: tuple[float, dict] | None = None


def score(active: dict[str, set[dt.date]], records: dict[str, set[dt.date]], today: dt.date) -> dict:
    """active: every day each woman did anything. records: the days she saved something in her khata."""
    def rate(yes: int, of: int) -> dict:
        return {"of": of, "yes": yes, "pct": round(100 * yes / of)} if of >= MIN_WOMEN else {"of": None, "yes": None, "pct": None}
    first = {w: min(days) for w, days in active.items() if days}
    out = {"women": len(first) if len(first) >= MIN_WOMEN else None, "min_women": MIN_WOMEN}
    week1 = [w for w, d in first.items() if (today - d).days > 7]
    out["first_record"] = rate(sum(any(0 <= (x - first[w]).days <= 7 for x in records.get(w, ())) for w in week1), len(week1))
    for name, (a, b) in WINDOWS.items():
        due = [w for w, d in first.items() if (today - d).days > b]
        out[name] = rate(sum(any(a <= (x - first[w]).days <= b for x in active[w]) for w in due), len(due))
    return out


def scorecard(today: dt.date | None = None) -> dict:
    global _cache
    if today is None and _cache and time.monotonic() - _cache[0] < 600:
        return _cache[1]
    active: dict[str, set[dt.date]] = {}
    records: dict[str, set[dt.date]] = {}
    with db.pool().connection() as conn:
        # Only women whose first day is inside the window: someone who came back after a year is not a new participant.
        for r in conn.execute("""SELECT t.user_id AS w, t.created_at::date AS d FROM turns t JOIN users u ON u.id = t.user_id
                                 WHERE u.channel IN ('web', 'telegram') AND u.created_at > now() - make_interval(days => %s)
                                 GROUP BY 1, 2""", (LOOK_BACK_DAYS,)).fetchall():
            active.setdefault(r["w"], set()).add(r["d"])
        for r in conn.execute("""SELECT owner, created_at::date AS d, min(min(created_at)) OVER (PARTITION BY owner) AS since FROM khata
                                 WHERE NOT sample GROUP BY 1, 2""").fetchall():
            if (dt.datetime.now(dt.timezone.utc) - r["since"]).days > LOOK_BACK_DAYS:
                continue
            w = db.user_id_for("web", r["owner"])  # the khata keeps the session, the chat its fingerprint: one woman
            active.setdefault(w, set()).add(r["d"])
            records.setdefault(w, set()).add(r["d"])
    out = score(active, records, today or dt.date.today())
    if today is None:
        _cache = (time.monotonic(), out)
    return out
