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
