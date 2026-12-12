"""Money maths. Plain rules, never AI.

Razorpay expects amounts in paise (1 rupee = 100 paise) as a whole number.
We use Decimal, not float, because float arithmetic can turn 12500.10 into
12500.099999... and produce a link for the wrong amount.
"""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

_NUM_CLEAN = re.compile(r"[^\d.\-]")


def parse_amount(value) -> Decimal | None:
    """Turn '₹12,500.00', 'Rs. 12500/-', 'INR 12,500' or 12500 into Decimal('12500.00')."""
    if value is None:
        return None
    if isinstance(value, (int, Decimal)):
        return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if isinstance(value, float):
        return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    text = str(value).strip()
    if not text:
        return None
    text = text.replace("/-", "")
    text = re.sub(r"(?i)\b(rs|inr)\.?", "", text)
    text = _NUM_CLEAN.sub("", text)
    if text in {"", ".", "-"}:
        return None
    try:
        return Decimal(text).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None


def rupees_to_paise(rupees) -> int:
    """12500.5 -> 1250050. Rounds half-up to the nearest paisa."""
    amount = parse_amount(rupees)
    if amount is None:
        raise ValueError(f"Not a valid amount: {rupees!r}")
    return int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def paise_to_rupees(paise: int) -> Decimal:
    return (Decimal(int(paise)) / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def format_inr(paise: int | None, symbol: str = "₹") -> str:
    """Indian digit grouping: 1250050 paise -> '₹12,500.50'; 12345678900 -> '₹12,34,56,789.00'."""
    if paise is None:
        return "-"
    negative = paise < 0
    rupees, p = divmod(abs(int(paise)), 100)
    digits = str(rupees)
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ",".join(groups + [tail])
    text = f"{symbol}{digits}" + (f".{p:02d}" if p else "")
    return f"-{text}" if negative else text


# ---------------------------------------------------------------- amount in words
_UNITS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen".split())}
_TENS = {w: 10 * i for i, w in enumerate("_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()) if i > 1}
_SCALES = {"thousand": 10**3, "lakh": 10**5, "lakhs": 10**5, "lac": 10**5, "lacs": 10**5,
           "crore": 10**7, "crores": 10**7, "million": 10**6}
_FILLER = {"rupees", "rupee", "inr", "rs", "only", "and", "of", "amount", "total", "in", "words", "indian"}


def _words_to_int(tokens: list[str]) -> int | None:
    total, current, seen = 0, 0, False
    for t in tokens:
        if t in _UNITS:
            current += _UNITS[t]
        elif t in _TENS:
            current += _TENS[t]
        elif t == "hundred":
            current = (current or 1) * 100
        elif t in _SCALES:
            total += (current or 1) * _SCALES[t]
            current = 0
        elif t in _FILLER:
            continue
        else:
            return None            # a word we don't understand: better no answer than a wrong one
        seen = True
    return total + current if seen else None


def words_to_amount(text: str | None) -> Decimal | None:
    """'Rupees One Lakh Sixty One Thousand Four Hundred Sixty Only' -> Decimal('161460.00').
    Handles '... and Ninety Two Paise' and '... Point Six Five'. Returns None if it can't be sure."""
    if not text:
        return None
    t = re.sub(r"[^a-z ]", " ", text.lower().replace("-", " ").replace("&", " and "))
    tokens = t.split()
    paise = 0
    if "paise" in tokens or "paisa" in tokens:
        cut = tokens.index("paise" if "paise" in tokens else "paisa")
        before, after = tokens[:cut], tokens[cut + 1:]
        if any(w not in _FILLER for w in after) or "and" not in before:
            return None
        split = len(before) - 1 - before[::-1].index("and")
        p = _words_to_int(before[split + 1:])
        if p is None or p > 99:
            return None
        paise, tokens = p, before[:split]
    elif "point" in tokens:
        cut = tokens.index("point")
        digits = [w for w in tokens[cut + 1:] if w not in _FILLER]
        if not digits or any(w not in _UNITS or _UNITS[w] > 9 for w in digits):
            return None
        paise = int(("".join(str(_UNITS[w]) for w in digits) + "0")[:2])
        tokens = tokens[:cut]
    rupees = _words_to_int(tokens)
    if rupees is None:
        return None
    return (Decimal(rupees) + Decimal(paise) / 100).quantize(Decimal("0.01"))
