"""Turns units into rupees, the way an Indian electricity bill does it.

Rates are "telescopic": the first slab's units are charged at the first rate,
the next slab's units at the next rate, and so on. Then come the fixed charge
and the electricity duty (a percentage tax).
"""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

PAISA = Decimal("0.01")
MAX_UNITS = 100_000


def rupees(value):
    return Decimal(value).quantize(PAISA, rounding=ROUND_HALF_UP)


def to_number(text, label, low=0, high=MAX_UNITS):
    """Read a number typed by a person, or raise ValueError with a clear message."""
    try:
        value = Decimal(str(text).strip().replace(",", ""))
    except InvalidOperation:
        raise ValueError(f"{label} must be a number.") from None
    if not value.is_finite():
        raise ValueError(f"{label} must be a number.")
    if not low <= value <= high:
        raise ValueError(f"{label} must be between {low:,} and {high:,}.")
    return value


@dataclass(frozen=True)
class Tariff:
    name: str
    slabs: tuple  # ((up to this many units, or None for the last slab, ₹ per unit), ...)
    fixed: Decimal
    duty_percent: Decimal

    def __post_init__(self):
        if not self.slabs or self.slabs[-1][0] is not None:
            raise ValueError("The last slab must cover all remaining units.")
        previous = Decimal(0)
        for limit, _ in self.slabs[:-1]:
            if limit is None or limit <= previous:
                raise ValueError("Each slab must end at a higher number of units than the one before it.")
            previous = limit

    def bill(self, units):
        """Every line of the bill for this many units."""
        units = Decimal(str(units))
        lines, start = [], Decimal(0)
        for limit, rate in self.slabs:
            used = max(Decimal(0), (units if limit is None else min(units, limit)) - start)
            if used > 0:
                lines.append({"start": start, "end": limit, "units": used, "rate": rate,
                              "amount": rupees(used * rate)})
            if limit is not None:
                start = limit
        energy = sum((line["amount"] for line in lines), Decimal(0))
        duty = rupees((energy + self.fixed) * self.duty_percent / 100)
        return {"units": units, "lines": lines, "energy": energy, "fixed": rupees(self.fixed),
                "duty_percent": self.duty_percent, "duty": duty,
                "total": rupees(energy + self.fixed + duty)}

    def total(self, units):
        return self.bill(units)["total"]

    def units_for(self, amount):
        """The most units (to 0.1) you can use without the bill passing this amount."""
        amount = Decimal(str(amount))
        if self.total(0) > amount:
            return Decimal(0)
        low, high = 0, MAX_UNITS * 10  # counted in tenths of a unit
        while low < high:
            middle = (low + high + 1) // 2
            if self.total(Decimal(middle) / 10) <= amount:
                low = middle
            else:
                high = middle - 1
        return Decimal(low) / 10


# Made-up rates so the app works at once. They are not any state's real rates.
SAMPLE = Tariff(
    name="Sample rates (not a real state)",
    slabs=((Decimal(100), Decimal("3.50")), (Decimal(200), Decimal("5.00")),
           (Decimal(400), Decimal("6.50")), (None, Decimal("8.00"))),
    fixed=Decimal(100),
    duty_percent=Decimal(5),
)
