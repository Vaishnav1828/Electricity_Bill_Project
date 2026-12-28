"""Turns units into rupees, the way an Indian electricity bill does it.

Rates are "telescopic": the first slab's units are charged at the first rate,
the next slab's units at the next rate, and so on. Then come any per-unit
surcharges, the fixed charge and the electricity duty (a percentage tax).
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
    duty_on_fixed: bool = True  # whether the fixed charge is taxed too
    surcharge: Decimal = Decimal(0)  # ₹ per unit
    fuel: Decimal = Decimal(0)  # ₹ per unit, can be negative
    true_up: Decimal = Decimal(0)  # ₹ a month
    free_units: Decimal = Decimal(0)  # free if you use no more than this
    free_limit: Decimal = Decimal(0)  # above this nothing is free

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
        surcharge, fuel, fixed = rupees(units * self.surcharge), rupees(units * self.fuel), rupees(self.fixed)
        true_up = rupees(self.true_up)
        fixed_duty = rupees(self.fixed * self.duty_percent / 100) if self.duty_on_fixed else Decimal(0)
        duty = rupees((energy + (self.fixed if self.duty_on_fixed else 0)) * self.duty_percent / 100)
        full = max(Decimal(0), energy + surcharge + fuel + fixed + true_up + duty)
        total, standing = full, min(full, fixed + true_up + fixed_duty)
        if self.free_units and units <= self.free_limit:
            # Up to the free units nothing is payable; past them, only the extra units are.
            extra = max(Decimal(0), units - self.free_units)
            total = min(full, rupees(extra * (self.slabs[0][1] * (1 + self.duty_percent / 100)
                                              + self.surcharge + self.fuel)))
            standing = Decimal(0)
        return {"units": units, "lines": lines, "energy": energy, "surcharge": surcharge, "fuel": fuel,
                "fuel_rate": self.fuel, "fixed": fixed, "true_up": true_up, "duty": duty,
                "duty_percent": self.duty_percent, "free": full - total,
                "standing": standing,  # what is payable however many units are used
                "total": total, "rows": self._rows(units, lines, surcharge, fuel, fixed, true_up, duty, total - full)}

    def _rows(self, units, lines, surcharge, fuel, fixed, true_up, duty, free):
        """The bill as (charge, how, amount) lines, for the page and the PDF."""
        rows = []
        for line in lines:
            if len(self.slabs) == 1:
                label = "Units used"
            elif line["end"]:
                label = f"Units {line['start'] + 1:f} to {line['end']:f}"
            else:
                label = f"Units above {line['start']:f}"
            rows.append((label, f"{float(line['units']):,.10g} × ₹{line['rate']}", line["amount"]))
        if surcharge:
            rows.append(("Pension surcharge", f"{float(units):,.10g} × ₹{self.surcharge}", surcharge))
        if fuel:
            sign = "−" if self.fuel < 0 else ""
            rows.append(("Fuel adjustment", f"{float(units):,.10g} × {sign}₹{abs(self.fuel)}", fuel))
        rows.append(("Fixed charge", "", fixed))
        if true_up:
            rows.append(("2024-25 true-up", "", true_up))
        rows.append(("Electricity tax", f"{self.duty_percent:f}%", duty))
        if free:
            rows.append(("Gruha Jyothi", "", free))
        return rows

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


# A starting point for typing in your own slabs. Not any state's real rates.
SAMPLE = Tariff(
    name="Sample rates (not a real state)",
    slabs=((Decimal(100), Decimal("3.50")), (Decimal(200), Decimal("5.00")),
           (Decimal(400), Decimal("6.50")), (None, Decimal("8.00"))),
    fixed=Decimal(100),
    duty_percent=Decimal(5),
)
