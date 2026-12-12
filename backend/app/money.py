"""Currency attached to a numeric amount in a spoken or typed record."""
import re

CURRENCY = {"BD": "BDT", "KE": "KES", "MX": "MXN"}
BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_UNITS = {
    "bdt": "BDT", "tk": "BDT", "taka": "BDT", "টাকা": "BDT", "৳": "BDT",
    "kes": "KES", "ksh": "KES", "shilingi": "KES", "shillings": "KES",
    "mxn": "MXN", "peso": "MXN", "pesos": "MXN",
}
_UNIT = r"(?:" + "|".join(_UNITS) + r")"
_NUMBER = r"[0-9]+(?:[.,][0-9]+)*"
_AMOUNT = re.compile(
    rf"(?<![\w.,+\-])(?:(?P<before>{_UNIT})\s*(?P<after_amount>{_NUMBER})(?![\w+\-]|[.,][0-9])|"
    rf"(?P<before_amount>{_NUMBER})\s*(?P<after>{_UNIT})(?![a-z0-9]))",
    re.IGNORECASE,
)


def stated_money(text: str) -> tuple[float, str] | None:
    """One unambiguous currency amount. Ambiguous totals need the user's input."""
    matches = list(_AMOUNT.finditer(text.translate(BN_DIGITS)))
    if len(matches) != 1:
        return None
    match = matches[0]
    unit = match["before"] or match["after"]
    numeral = match["before_amount"] or match["after_amount"]
    parts = re.split(r"[.,]", numeral)
    integer = parts
    fraction = ""
    if len(parts) > 1 and len(parts[-1]) <= 2:
        integer, fraction = parts[:-1], "." + parts[-1]
    if len(integer) > 1:
        western = all(len(group) == 3 for group in integer[1:])
        south_asian = len(integer[-1]) == 3 and all(len(group) == 2 for group in integer[1:-1])
        if not (western or south_asian):
            return None
    amount = float("".join(integer) + fraction)
    return (amount, _UNITS[unit.lower()]) if 0 <= amount <= 100_000_000 else None


def numbers_in(text: str) -> set[float]:
    """Every number written in the text (Bangla digits too), e.g. {5.0, 300.0} for "5 kg rice for 300"."""
    out = set()
    for raw in re.findall(_NUMBER, text.translate(BN_DIGITS)):
        try:
            out.add(float(raw.replace(",", "")))
        except ValueError:
            pass
    return out


def sale_backed(amount: float | None, currency: str | None, text: str, home_currency: str | None) -> bool:
    """Does her own message back the amount and currency the AI wants to write down?
    A named currency must match exactly. With no currency named, the amount must be one of her numbers and the
    currency must be her country's. A missing amount invents nothing, so it passes."""
    if amount is None:
        return True
    stated = stated_money(text)
    if stated:
        return stated == (float(amount), currency)
    if _AMOUNT.search(text.translate(BN_DIGITS)):
        return False  # several amounts with currencies: ambiguous, ask her
    return currency == home_currency and float(amount) in numbers_in(text)
