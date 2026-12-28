"""Bangalore (BESCOM) prices for homes, category LT-1.

Energy, fixed charge and pension surcharge are from the KERC tariff order of
27 March 2025, which set three years at once; 2024-25 is from the order before.
The fuel adjustment (FPPCA) changes every month: add each new notice to FUEL.
Checked on 28 December 2026.

When KERC announces new prices, add a line to YEARS.
"""
from decimal import Decimal as D

from .tariff import Tariff

# First month, ₹ per unit, fixed ₹ per kW of sanctioned load, pension and gratuity surcharge ₹ per unit
YEARS = (
    ("2024-04", D("5.90"), D(120), D(0)),
    ("2025-04", D("5.80"), D(145), D("0.36")),
    ("2026-04", D("5.80"), D(150), D("0.35")),
    ("2027-04", D("5.75"), D(160), D("0.34")),
)
FIRST_MONTH = YEARS[0][0]

# ₹ per unit; minus means money back
FUEL = {"2026-10": D("-0.34"), "2026-11": D("0.20"), "2026-12": D("-0.35")}

TAX_PERCENT = D(9)  # on the energy charge
FREE_LIMIT = D(200)  # above this, Gruha Jyothi homes pay the whole bill
TRUE_UP_MONTHS = ("2026-05", "2027-04")  # "FY25 True up Charges" run between these


def prices_for(month):
    """The year's prices. Months before our first year use that first year."""
    found = YEARS[0]
    for year in YEARS:
        if year[0] <= month:
            found = year
    return found


def tariff_for(month, load_kw, free_units=D(0), true_up=D(0), fuel=None):
    _, rate, per_kw, surcharge = prices_for(month)
    start, end = TRUE_UP_MONTHS
    return Tariff(
        name=f"Bangalore (BESCOM) home, {load_kw:f} kW", slabs=((None, rate),), fixed=per_kw * load_kw,
        duty_percent=TAX_PERCENT, duty_on_fixed=False, surcharge=surcharge,
        fuel=FUEL.get(month, D(0)) if fuel is None else fuel,
        true_up=true_up if start <= month <= end else D(0),
        free_units=min(free_units, FREE_LIMIT), free_limit=FREE_LIMIT)
