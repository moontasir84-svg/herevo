"""Her day, not the server's.

The server's clock runs in UTC. For a woman in Dhaka the server is still in yesterday until 6 in the morning; for a
woman in Mexico it is already tomorrow from 6 in the evening. An entry in her khata, a meeting and a reminder all
belong to the day where she is. None of the three countries changes its clocks (Mexico stopped in 2022), so a fixed
offset per country is exact and needs no time-zone files on the server. A new country adds one line here.
"""
from __future__ import annotations

import datetime as dt
import re

from .text import canon

OFFSET_HOURS = {"BD": 6, "KE": 3, "MX": -6}


def tz(country: str | None) -> dt.timezone:
    return dt.timezone(dt.timedelta(hours=OFFSET_HOURS.get((country or "BD").upper(), 0)))


def today(country: str | None) -> dt.date:
    return dt.datetime.now(tz(country)).date()


def at(day: dt.date, hour: int, country: str | None, minute: int = 0) -> dt.datetime:
    """That hour on that day, where she lives (with its offset, so it means the same moment everywhere)."""
    return dt.datetime.combine(day, dt.time(hour, minute), tz(country))


def aware(when: dt.datetime, country: str | None) -> dt.datetime:
    """A date and time sent without an offset is her local time, never the server's."""
    return when if when.tzinfo is not None else when.replace(tzinfo=tz(country))


MONTHS = {"bn": "জানু ফেব্রু মার্চ এপ্রিল মে জুন জুলাই আগস্ট সেপ্টে অক্টো নভে ডিসে".split(),
          "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
          "sw": "Jan Feb Mac Apr Mei Jun Jul Ago Sep Okt Nov Des".split(),
          "es": "ene feb mar abr may jun jul ago sep oct nov dic".split()}


def label(day: dt.date, lang: str, year: bool = False) -> str:
    """"23 Dec", "২৩ ডিসে", "23 dic": a date in a message or paper is in the language of the message."""
    s = f"{day.day:02d} {MONTHS.get(lang, MONTHS['en'])[day.month - 1]}" + (f" {day.year}" if year else "")
    return s.translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")) if lang == "bn" else s


# ---------------------------------------------------------------- the day she named
_BN = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_IN_2 = r"পরশু|\bporshu\b|day after tomorrow|kesho kutwa|\bpasado ma[ñn]ana"
_IN_1 = r"আগামীকাল|আগামী কাল|কালকে যা|কাল যা|কাল সকালে|\bagamikal\b|\btomorrow\b|\bkesho\b|(?<!la )(?<!por la )(?<!esta )\bma[ñn]ana\b(?! (?:pasada|anterior))"
_TODAY = r"আজ (?:বিকেলে|বিকালে|সন্ধ্যায়|রাতে)|\bthis (?:afternoon|evening)\b|\btonight\b|leo jioni|esta (?:tarde|noche)"
_WEEK = r"আগামী সপ্তাহ|\bnext week\b|wiki ijayo|(?:la )?(?:pr[óo]xima semana|semana que viene)"
_N_DAYS = (r"(\d{1,3}) দিন (?:পর|পরে|বাদে)|\bin (\d{1,3}) days?\b|baada ya siku (\d{1,3})|\ben (\d{1,3}) d[ií]as")
_N_WEEKS = (r"(\d{1,2}) সপ্তাহ (?:পর|পরে)|\bin (\d{1,2}) weeks?\b|baada ya wiki (\d{1,2})|\ben (\d{1,2}) semanas?")
_WEEKDAYS = [("সোমবার", "monday", "jumatatu", "lunes"), ("মঙ্গলবার", "tuesday", "jumanne", "martes"),
             ("বুধবার", "wednesday", "jumatano", "miércoles"), ("বৃহস্পতিবার", "thursday", "alhamisi", "jueves"),
             ("শুক্রবার", "friday", "ijumaa", "viernes"), ("শনিবার", "saturday", "jumamosi", "sábado"),
             ("রবিবার", "sunday", "jumapili", "domingo")]
_NEXT = r"আগামী|সামনের|এই|\b(?:next|on|this coming)\b|ijayo|\b(?:el|pr[óo]ximo|este)\b"
_PAST = r"গত|গেছে|করলাম|দিলাম|ছিল|\b(?:last|was|went|paid|did|pasado|pas[óo]|fui|pagu[ée])\b|iliyopita|nili|\balinii?"


def days_ahead(text: str, country: str | None = None) -> int | None:
    """How many days from today is the day she named, when it is clearly still to come; otherwise None.
    Word patterns only, no AI: a reminder on the wrong day is worse than one she has to set herself."""
    t = canon(text).lower().translate(_BN)
    for rx, per in ((_N_DAYS, 1), (_N_WEEKS, 7)):
        if m := re.search(rx, t):
            return int(next(g for g in m.groups() if g)) * per
    for rx, n in ((_IN_2, 2), (_IN_1, 1), (_WEEK, 7), (_TODAY, 0)):
        if re.search(rx, t):
            return n
    if re.search(_NEXT, t) and not re.search(_PAST, t):
        for i, names in enumerate(_WEEKDAYS):
            if any(canon(n) in t for n in names):
                return (i - today(country).weekday() - 1) % 7 + 1  # the next one, never today
    return None
