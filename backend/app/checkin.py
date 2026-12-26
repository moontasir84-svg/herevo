"""Health check-in: a minute a day for her body and her mind.

She notes how she slept, how much water she drank, her mood, a blood pressure reading if she has one, and any
symptoms she feels. HerEvo keeps it for her alone and looks at today and the last two weeks with fixed rules taken
from public health guidance, so the same reading always gets the same advice. It never names an illness and never
diagnoses: it says when to rest, when to see a health worker and when to get care now. The words are in the app, in her
language; this module returns what to say (a key), how serious it is, and where the rule comes from.

Sources for every rule are in RULE_SOURCES and are shown in the app.
"""
from __future__ import annotations

import datetime as dt

from . import db, localtime, packs

MOODS = ("great", "good", "okay", "low", "very_low")
SYMPTOMS = ("fever", "headache", "cough", "tired", "dizzy", "stomach_pain", "vomiting", "diarrhoea", "pain_urine", "rash",
            "heavy_bleeding", "chest_pain", "breathing", "fainting", "severe_headache", "blurred_vision", "swelling",
            "preg_bleeding", "baby_less")
URGENT_ALWAYS = ("chest_pain", "breathing", "fainting", "heavy_bleeding")
URGENT_PREGNANT = ("severe_headache", "blurred_vision", "swelling", "fever", "preg_bleeding", "baby_less")

RULE_SOURCES = {
    "bp_crisis": "American Heart Association, blood pressure categories (hypertensive crisis 180/120)",
    "bp_high": "WHO, Hypertension fact sheet (2023): 140/90 or higher on two different days",
    "bp_preg": "WHO, Managing complications in pregnancy and childbirth (IMPAC): blood pressure 140/90 or higher is a danger sign",
    "bp_low": "NHS, Low blood pressure (hypotension): below 90/60 with dizziness or fainting",
    "urgent": "WHO, Emergency triage assessment and treatment; NHS, When to call an ambulance",
    "pregnancy": "WHO, Recommendations on antenatal care (2016): danger signs in pregnancy",
    "fever_days": "WHO, Integrated management of adolescent and adult illness: fever for three days or more needs a check",
    "cough_weeks": "WHO, Tuberculosis fact sheet: a cough for two weeks or more should be checked",
    "mood_weeks": "WHO, Depression fact sheet: low mood most days for at least two weeks",
    "sleep": "WHO and the US CDC: adults need seven hours of sleep or more",
    "water": "WHO, Water, sanitation and hygiene: drink safe water through the day, more in heat",
    "urine": "NHS, Pain when peeing: see a GP or pharmacist, sooner with fever or pain in the back",
    "stomach": "WHO, Diarrhoea fact sheet: oral rehydration salts (ORS), and care when it lasts or there is blood",
}


def _f(x, lo, hi):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if lo <= v <= hi else None


def save(owner: str, c: dict, country: str) -> dict:
    """Keeps today's check-in (one per day: saving again replaces it) and returns it with what HerEvo says about it."""
    day = localtime.today(country)
    row = {"sleep_h": _f(c.get("sleep_h"), 0, 24), "water": _f(c.get("water"), 0, 40),
           "mood": c.get("mood") if c.get("mood") in MOODS else None,
           "bp_sys": _f(c.get("bp_sys"), 50, 260), "bp_dia": _f(c.get("bp_dia"), 30, 180),
           "symptoms": [s for s in dict.fromkeys(c.get("symptoms") or []) if s in SYMPTOMS][:12],
           "pregnant": bool(c.get("pregnant"))}
    if (row["bp_sys"] is None) != (row["bp_dia"] is None):
        row["bp_sys"] = row["bp_dia"] = None  # half a reading is no reading
    with db.pool().connection() as conn:
        conn.execute(
            """INSERT INTO health_checkins (owner, day, sleep_h, water, mood, bp_sys, bp_dia, symptoms, pregnant)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (owner, day) DO UPDATE SET sleep_h = EXCLUDED.sleep_h, water = EXCLUDED.water, mood = EXCLUDED.mood,
                 bp_sys = EXCLUDED.bp_sys, bp_dia = EXCLUDED.bp_dia, symptoms = EXCLUDED.symptoms, pregnant = EXCLUDED.pregnant,
                 updated_at = now()""",
            (owner, day, row["sleep_h"], row["water"], row["mood"], row["bp_sys"], row["bp_dia"], row["symptoms"], row["pregnant"]))
    return view(owner, country)


def history(owner: str, country: str, days: int = 14) -> list[dict]:
    since = localtime.today(country) - dt.timedelta(days=days - 1)
    with db.pool().connection() as conn:
        rows = conn.execute("SELECT * FROM health_checkins WHERE owner = %s AND day >= %s ORDER BY day", (owner, since)).fetchall()
    return [{"day": r["day"].isoformat(), "sleep_h": None if r["sleep_h"] is None else float(r["sleep_h"]),
             "water": None if r["water"] is None else float(r["water"]), "mood": r["mood"],
             "bp_sys": None if r["bp_sys"] is None else int(r["bp_sys"]), "bp_dia": None if r["bp_dia"] is None else int(r["bp_dia"]),
             "symptoms": list(r["symptoms"] or []), "pregnant": bool(r["pregnant"])} for r in rows]


def _run(hist: list[dict], sym: str, today: dt.date) -> int:
    """Days in a row, ending today, on which she noted this symptom."""
    days = {h["day"] for h in hist if sym in h["symptoms"]}
    n, d = 0, today
    while d.isoformat() in days:
        n += 1
        d -= dt.timedelta(days=1)
    return n


def advice(hist: list[dict], today: dt.date) -> list[dict]:
    """What HerEvo says about today and the last two weeks: [{key, level, n?, source}], the most serious first.
    level is "urgent" (get care now), "see" (see a health worker soon) or "tip"."""
    cur = next((h for h in hist if h["day"] == today.isoformat()), None)
    out: list[dict] = []

    def add(key, level, source, **kw):
        out.append({"key": key, "level": level, "source": RULE_SOURCES[source], **kw})
    if cur:
        s, d, sym, preg = cur["bp_sys"], cur["bp_dia"], set(cur["symptoms"]), cur["pregnant"]
        for x in URGENT_ALWAYS:
            if x in sym:
                add("u_" + x, "urgent", "urgent")
        if preg:
            for x in URGENT_PREGNANT:
                if x in sym:
                    add("p_" + x, "urgent", "pregnancy")
        elif "severe_headache" in sym and "blurred_vision" in sym:
            add("u_head_vision", "urgent", "urgent")
        if s is not None and d is not None:
            if s >= 180 or d >= 120:
                add("bp_crisis", "urgent", "bp_crisis")
            elif preg and (s >= 140 or d >= 90):
                add("bp_preg", "urgent", "bp_preg")
            elif s >= 140 or d >= 90:
                highs = sum(1 for h in hist if h["bp_sys"] is not None and (h["bp_sys"] >= 140 or h["bp_dia"] >= 90))
                add("bp_high_again" if highs >= 2 else "bp_high", "see", "bp_high", n=highs)
            elif (s < 90 or d < 60) and sym & {"dizzy", "fainting"}:
                add("bp_low", "see", "bp_low")
            else:
                add("bp_ok", "tip", "bp_high")
        if "fever" in sym and not preg:
            n = _run(hist, "fever", today)
            add("fever_days" if n >= 3 else "fever", "see" if n >= 3 else "tip", "fever_days", n=n)
        if "cough" in sym:
            first = min((h["day"] for h in hist if "cough" in h["symptoms"]), default=today.isoformat())
            if (today - dt.date.fromisoformat(first)).days >= 13:
                add("cough_weeks", "see", "cough_weeks")
        if sym & {"diarrhoea", "vomiting"}:
            n = max(_run(hist, "diarrhoea", today), _run(hist, "vomiting", today))
            add("stomach_days" if n >= 2 else "stomach", "see" if n >= 2 else "tip", "stomach", n=n)
        if "pain_urine" in sym:
            add("pain_urine", "see", "urine")
        if cur["mood"] == "very_low":
            add("mood_today", "tip", "mood_weeks")
        if cur["water"] is not None and cur["water"] < 4:
            add("water_low", "tip", "water")
    low = sum(1 for h in hist if h["mood"] in ("low", "very_low"))
    if low >= 5 and len(hist) >= 7:
        add("mood_weeks", "see", "mood_weeks", n=low)
    sleeps = [h["sleep_h"] for h in hist[-5:] if h["sleep_h"] is not None]
    if len(sleeps) >= 3 and sum(sleeps) / len(sleeps) < 6:
        add("sleep_short", "tip", "sleep", n=round(sum(sleeps) / len(sleeps), 1))
    order = {"urgent": 0, "see": 1, "tip": 2}
    seen, uniq = set(), []
    for a in sorted(out, key=lambda a: order[a["level"]]):
        if a["key"] not in seen:
            seen.add(a["key"])
            uniq.append(a)
    return uniq


def _contacts(country: str) -> list[dict]:
    try:
        pack = packs.load_pack(country)
    except Exception:  # noqa: BLE001
        return []
    keep = [c for c in pack.get("contacts", []) if c.get("kind") in ("emergency", "health")]
    return [{"kind": c["kind"], "name": c.get("name"), "names": c.get("names") or {}, "phone": c.get("phone")} for c in keep]


def view(owner: str, country: str) -> dict:
    today = localtime.today(country)
    hist = history(owner, country)
    cur = next((h for h in hist if h["day"] == today.isoformat()), None)
    bps = [h for h in hist if h["bp_sys"] is not None]
    return {"today": today.isoformat(), "checkin": cur, "history": hist, "advice": advice(hist, today),
            "contacts": _contacts(country), "days": len(hist),
            "averages": {"sleep_h": _avg([h["sleep_h"] for h in hist]), "water": _avg([h["water"] for h in hist]),
                         "bp": f"{round(_avg([h['bp_sys'] for h in bps]))}/{round(_avg([h['bp_dia'] for h in bps]))}" if bps else None},
            "symptoms": list(SYMPTOMS), "moods": list(MOODS)}


def _avg(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 1) if xs else None
