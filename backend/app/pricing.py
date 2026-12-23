"""What partners pay, and what goes back to the women. One table, read by the lender API, the partner portal and
the public pricing page, so the numbers cannot drift apart.

Who pays:
- A lender (MFI, bank, mobile-money lender) pays for each passport check: a woman shares her code, the lender looks
  her up, and gets a signed, explainable credit passport instead of sending an officer to her village.
- An NGO or programme pays per active woman per month (a woman who used HerEvo that month), for the group tools,
  the samity books confirmed by members, the evidence file and impact reports.
- Legal aid pays nothing: an evidence or claim file opened by a woman's choice is free to the lawyer.

The proof dividend: a fixed share of every lender fee goes back to the savings group of the woman who was checked.
Her record earns for her group each time someone relies on it. It is shown to her and to the group, and it is
added to the group's fund like a saving.

Women never pay.
"""
from __future__ import annotations

import math

DIVIDEND_SHARE = 0.25  # of each lender check fee, back to her group

# per country: currency, lender fee per passport check, NGO fee per active woman per month
PRICES = {
    "BD": {"currency": "BDT", "check": 60, "woman_month": 25},
    "KE": {"currency": "KES", "check": 70, "woman_month": 30},
    "MX": {"currency": "MXN", "check": 10, "woman_month": 4},
}

PLANS = {
    "pilot": {"name": "Pilot", "months": 3, "women": 300, "checks": 50,
              "note": "Free for the first three months: up to 300 active women and 50 passport checks."},
    "programme": {"name": "Programme", "note": "Per active woman per month. Group tools, member-confirmed books, impact reports."},
    "lender": {"name": "Lender", "note": "Per passport check. Signed, explainable passport; part of each fee goes back to her group."},
}
KINDS = ("lender", "ngo", "legal")


def price(country: str) -> dict:
    return PRICES.get(country, PRICES["BD"])


def dividend_for(country: str) -> int:
    """The share of one check, in this country's own money, half a unit rounded up in the group's favour."""
    return math.floor(price(country)["check"] * DIVIDEND_SHARE + 0.5)


def check_fee(country: str, plan: str, free_left: int) -> tuple[int, int, str]:
    """(fee, dividend, currency) for one passport check. During a pilot the fee is waived but the dividend is still
    paid: the women's groups never wait for a partner's trial to end."""
    p = price(country)
    full = p["check"]
    dividend = dividend_for(country)
    fee = 0 if plan == "pilot" and free_left > 0 else full
    return fee, dividend, p["currency"]


def table() -> dict:
    return {"dividend_share": DIVIDEND_SHARE, "prices": PRICES, "plans": PLANS,
            "women_pay": 0, "legal_aid_pays": 0}
