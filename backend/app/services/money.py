import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal


@dataclass(frozen=True)
class Money:
    amount: Decimal  # a string in JSON
    currency: str


def to_money(amount: Decimal, currency: str, minor_units: int) -> Money:
    """Show the currency's own number of decimal places: 2 for EUR, none for JPY."""
    smallest_unit = Decimal(1).scaleb(-minor_units)
    return Money(amount.quantize(smallest_unit, ROUND_HALF_UP), currency)


def parse_amount(text: str, minor_units: int) -> Decimal:
    """Read a typed amount exactly. Raises ValueError with a message for the user."""
    # 12 digits before the point is what NUMERIC(14, 2) can hold. Decimal() alone would
    # also accept 1e5, NaN, Infinity and digits from other scripts.
    match = re.fullmatch(r"[0-9]{1,12}(?:\.([0-9]+))?", text.strip())
    if not match:
        raise ValueError(
            "Enter an amount such as 85000, with up to 12 digits and no commas"
        )
    if len(match[1] or "") > minor_units:
        raise ValueError(
            f"Use at most {minor_units} decimal places in this currency"
            if minor_units
            else "This currency has no decimal places"
        )
    amount = Decimal(match[0])
    if amount == 0:
        raise ValueError("Enter an amount above 0")
    return amount
