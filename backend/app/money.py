"""Currency attached to an amount in a spoken or typed record.

Women say money the way people say it, not the way a form wants it: "৫ হাজার টাকা", "2 lakh taka", "shilingi elfu
tano", "dos mil pesos", "KSh 500/=", "$250" in a Mexican market. `spoken_numbers` first turns those number words into
plain digits; then one rule reads the amount next to its currency. Anything unclear (two amounts, a range, a currency
HerEvo does not keep) is left out, so HerEvo asks her instead of guessing.
"""
import re

from .text import canon

CURRENCY = {"BD": "BDT", "KE": "KES", "MX": "MXN"}
BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_UNITS = {
    "bdt": "BDT", "tk": "BDT", "taka": "BDT", "takar": "BDT", "takay": "BDT", "takai": "BDT", "takate": "BDT", "টাকা": "BDT", "৳": "BDT",
    "kes": "KES", "ksh": "KES", "kshs": "KES", "shilingi": "KES", "shillings": "KES", "shilling": "KES", "sh": "KES",
    "shs": "KES", "bob": "KES",
    "mxn": "MXN", "peso": "MXN", "pesos": "MXN", "varos": "MXN",
}
_NUMBER = r"[0-9]+(?:[.,][0-9]+)*"


def _amount_rule(units) -> re.Pattern:
    unit = "(?:" + "|".join(re.escape(u) for u in sorted(units, key=len, reverse=True)) + ")"
    return re.compile(
        rf"(?<![\w.,+\-])(?:(?P<before>{unit})\.?\s*(?P<after_amount>{_NUMBER})(?![\w+\-]|[.,][0-9])|"
        rf"(?P<before_amount>{_NUMBER})\s*(?P<after>{unit})(?![a-z0-9]))",
        re.IGNORECASE)


_AMOUNT = _amount_rule(_UNITS)
_AMOUNT_MX = _amount_rule([*_UNITS, "$"])  # "$" alone means pesos only for a woman in Mexico

# ---------------------------------------------------------------- number words
_SMALL = {
    # Bangla
    "এক": 1, "দুই": 2, "তিন": 3, "চার": 4, "পাঁচ": 5, "ছয়": 6, "সাত": 7, "আট": 8, "নয়": 9, "দশ": 10,
    "পনেরো": 15, "বিশ": 20, "কুড়ি": 20, "পঁচিশ": 25, "ত্রিশ": 30, "চল্লিশ": 40, "পঞ্চাশ": 50, "ষাট": 60, "সত্তর": 70, "আশি": 80,
    "নব্বই": 90, "দেড়": 1.5, "আড়াই": 2.5,
    # English
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90,
    # Kiswahili
    "moja": 1, "mbili": 2, "tatu": 3, "nne": 4, "tano": 5, "sita": 6, "saba": 7, "nane": 8, "tisa": 9, "kumi": 10,
    "ishirini": 20, "thelathini": 30, "arobaini": 40, "hamsini": 50, "sitini": 60, "sabini": 70, "themanini": 80,
    "tisini": 90,
    # Spanish
    "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "doce": 12,
    "quince": 15, "veinte": 20, "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70,
    "ochenta": 80, "noventa": 90, "cien": 100, "ciento": 100, "doscientos": 200, "trescientos": 300,
    "cuatrocientos": 400, "quinientos": 500, "seiscientos": 600, "setecientos": 700, "ochocientos": 800,
    "novecientos": 900,
}
for _w, _n in {"এক": 100, "দেড়": 150, "দুই": 200, "আড়াই": 250, "তিন": 300, "চার": 400,
               "পাঁচ": 500, "ছয়": 600, "সাত": 700, "আট": 800, "নয়": 900}.items():
    _SMALL[_w + "শো"] = _SMALL[_w + "শ"] = _n
_TIMES = {"শত": 100, "শো": 100, "hundred": 100, "হাজার": 1000, "hajar": 1000, "hazar": 1000, "thousand": 1000, "k": 1000, "mil": 1000,
          "লাখ": 100_000, "লক্ষ": 100_000, "lakh": 100_000, "lac": 100_000, "lakhs": 100_000, "কোটি": 10_000_000,
          "crore": 10_000_000, "million": 1_000_000, "millón": 1_000_000, "millones": 1_000_000}
_SW_TIMES = {"mia": 100, "elfu": 1000, "laki": 100_000, "milioni": 1_000_000}  # said before the number: elfu tano = 5,000
_JOIN = {"and", "na", "y"}
_WORD = "|".join(sorted((re.escape(w) for w in [*_SMALL, *_TIMES, *_SW_TIMES, *_JOIN]), key=len, reverse=True))
_BN = "\u0980-\u09ff"
_TOKEN = re.compile(rf"(?P<n>{_NUMBER})|(?<![a-zà-ÿ{_BN}])(?P<w>{_WORD})(?![a-zà-ÿ{_BN}])", re.IGNORECASE)


def _value(numeral: str) -> float | None:
    """1,170 · 1,50,000 · 2.5 · 1.500,50 -> a number; None when the grouping makes no sense."""
    parts = re.split(r"[.,]", numeral)
    integer, fraction = parts, ""
    if len(parts) > 1 and len(parts[-1]) <= 2:
        integer, fraction = parts[:-1], "." + parts[-1]
    if len(integer) > 1:
        western = all(len(group) == 3 for group in integer[1:])
        south_asian = len(integer[-1]) == 3 and all(len(group) == 2 for group in integer[1:-1])
        if not (western or south_asian):
            return None
    return float("".join(integer) + fraction)


def _run_value(run: list[tuple[str, float]]) -> float | None:
    """[("n", 2), ("x", 1000), ("n", 500)] -> 2500. None when the words do not make one number."""
    total, current, ceiling, i = 0.0, None, float("inf"), 0
    while i < len(run):
        kind, v = run[i]
        if kind == "sw":  # Kiswahili: the multiplier comes first
            n = run[i + 1][1] if i + 1 < len(run) and run[i + 1][0] == "n" else None
            if n is None and current is not None:  # "5 elfu", said the other way round
                total, current = total + current * v, None
            elif current is not None or v >= ceiling:
                return None
            else:
                total += v * (1 if n is None else n)
                i += n is not None
            ceiling = v
        elif kind == "x":
            if v >= ceiling:
                return None
            if v == 100:
                current = (1 if current is None else current) * 100
            else:
                total, current, ceiling = total + (1 if current is None else current) * v, None, v
        elif current is None and v < ceiling:
            current = v
        elif current is not None and v < 10 and current >= 20 and current % 10 == 0:
            current += v  # "twenty five", "cincuenta y dos"
        elif current is not None and current % 100 == 0 and v < 100:
            current += v  # "two hundred fifty"
        else:
            return None
        i += 1
    return total + (current or 0)


def spoken_numbers(text: str) -> str:
    """The same words with every number written in digits: "৫ হাজার টাকা" -> "5000 টাকা"."""
    text = canon(text).translate(BN_DIGITS)
    toks = [(m.start(), m.end(), m) for m in _TOKEN.finditer(text)]
    out, pos, i = [], 0, 0
    while i < len(toks):
        run, j, end = [], i, None
        while j < len(toks):
            s, e, m = toks[j]
            if end is not None and text[end:s].strip(" ") != "":
                break
            if m["n"]:
                v = _value(m["n"])
                if v is None:
                    break
                run.append(("n", v, s, e))
            else:
                w = m["w"].lower()
                if w in _JOIN:  # only between parts of one number: "elfu mbili na mia tano"
                    if not run or run[-1][0] == "j":
                        break
                    run.append(("j", 0, s, e))
                elif w == "k":  # only as in "5k"
                    if not run or run[-1][0] != "n" or run[-1][3] != s:
                        break
                    run.append(("x", 1000, s, e))
                elif w in _SW_TIMES:
                    run.append(("sw", _SW_TIMES[w], s, e))
                elif w in _TIMES:
                    run.append(("x", _TIMES[w], s, e))
                else:
                    run.append(("n", _SMALL[w], s, e))
            end, j = e, j + 1
        while run and run[-1][0] == "j":
            run.pop()
        value = _run_value([(k, v) for k, v, _, _ in run if k != "j"]) if run else None
        if value is None or not any(k in ("x", "sw") for k, *_ in run) and len(run) > 1 and any(k == "j" for k, *_ in run):
            i += 1  # not one number: leave this word as she wrote it and look again from the next one
            continue
        if len(run) == 1 and run[0][0] == "n" and toks[i][2]["n"]:
            i += 1  # a plain numeral already
            continue
        s, e = run[0][2], run[-1][3]
        out += [text[pos:s], f"{value:.2f}".rstrip("0").rstrip(".")]
        pos = e
        i += len(run)
    return "".join(out) + text[pos:]


# ---------------------------------------------------------------- the amount
def _said_as_money(text: str, country: str | None) -> str:
    """Money said without naming the currency, where the way it is said leaves no doubt: "250/=" in Kenya and "250/-" in
    Bangladesh are prices, and "nimeuza mahindi kwa elfu tatu" is "for three thousand". Only when no currency is named."""
    home = {"KE": "shilingi", "BD": "টাকা"}.get(country or "")
    if not home or re.search(rf"(?<![a-z])(?:{'|'.join(map(re.escape, _UNITS))})(?![a-z])", text, re.IGNORECASE):
        return text
    text = re.sub(r"(?<=[0-9০-৯])\s?/[-=](?![0-9])", f" {home}", text)
    if country == "KE":
        text = re.sub(r"\b(kwa) (?=(?:elfu|mia|laki)\b)", rf"\1 {home} ", text, flags=re.IGNORECASE)
    return text


def find_money(text: str, country: str | None = None) -> tuple[float, str, str, int, int] | None:
    """(amount, currency, the text in digits, start, end) for the one amount she named with its currency, else None."""
    text = _said_as_money(text, country)
    plain = re.sub(r"(?<=[0-9])\s?/[-=](?![0-9])", "", spoken_numbers(text))  # "500/=" and "500/-" are just 500
    matches = list((_AMOUNT_MX if country == "MX" else _AMOUNT).finditer(plain))
    if len(matches) != 1:
        return None
    match = matches[0]
    if match["before_amount"] and re.search(rf"(?:[0-9]|{'|'.join(map(re.escape, _TIMES))})\s+$", plain[:match.start()], re.IGNORECASE):
        return None  # "5 10 hajar taka" (five or ten thousand?): two numbers side by side, so ask her
    unit = match["before"] or match["after"]
    amount = _value(match["before_amount"] or match["after_amount"])
    if amount is None or not 0 <= amount <= 100_000_000:
        return None
    return amount, "MXN" if unit == "$" else _UNITS[unit.lower()], plain, match.start(), match.end()


def stated_money(text: str, country: str | None = None) -> tuple[float, str] | None:
    """One unambiguous currency amount. Ambiguous totals need the user's input."""
    found = find_money(text, country)
    return found[:2] if found else None


def numbers_in(text: str) -> set[float]:
    """Every number in the text (Bangla digits and number words too), e.g. {5.0, 300.0} for "5 kg rice for 300"."""
    out = set()
    for source in (text.translate(BN_DIGITS), spoken_numbers(text)):
        for raw in re.findall(_NUMBER, source):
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
    country = next((cc for cc, cur in CURRENCY.items() if cur == home_currency), None)
    stated = stated_money(text, country)
    if stated:
        return stated == (float(amount), currency)
    if _AMOUNT.search(spoken_numbers(text)):
        return False  # several amounts with currencies: ambiguous, ask her
    return currency == home_currency and float(amount) in numbers_in(text)


def totals_text(rows, amount: str = "amount", currency: str = "currency") -> str:
    """"1,000 BDT" or "1,000 BDT + 500 MXN": money in two currencies is never added into one number."""
    by: dict[str, float] = {}
    for r in rows:
        by[r[currency]] = by.get(r[currency], 0.0) + float(r[amount])
    return " + ".join(f"{v:,.2f}".removesuffix(".00") + f" {c}" for c, v in by.items()) or "0"
