"""Splits one electricity bill fairly between rooms or tenants.

The rule:
  * Everyone pays the same average price per unit, so nobody is blamed for the
    units that happened to fall in the most expensive slab.
  * Units no room's meter counted (stairs, pump, wiring loss) are shared equally.
  * The fixed charge, with its duty, is shared equally.
The shares always add up to the bill, to the paisa.
"""
from decimal import ROUND_DOWN, Decimal

from .tariff import PAISA, rupees


def split_bill(bill, rooms):
    """`rooms` is a list of dicts with a name and units. Returns None if there are none."""
    if not rooms:
        return None
    total = bill["total"] if bill["printed"] is None else bill["printed"]
    count = len(rooms)
    main_units = Decimal(str(bill["units"]))
    room_units = [Decimal(str(room["units"])) for room in rooms]
    counted = sum(room_units)

    fixed = min(total, rupees(bill["fixed"] * (1 + bill["duty_percent"] / 100)))
    energy = total - fixed
    # If the rooms' meters add up to more than the main one, spread the cost over what they show.
    units_paid_for = max(main_units, counted)
    if units_paid_for == 0:
        fixed, energy, price = total, Decimal(0), Decimal(0)
    else:
        price = energy / units_paid_for
    common_units = units_paid_for - counted

    exact = [units * price + (common_units * price + fixed) / count for units in room_units]
    amounts = [amount.quantize(PAISA, rounding=ROUND_DOWN) for amount in exact]
    # Hand out the leftover paise, starting with whoever lost most to rounding down.
    leftover = int((total - sum(amounts)) / PAISA)
    for i in sorted(range(count), key=lambda i: exact[i] - amounts[i], reverse=True)[:leftover]:
        amounts[i] += PAISA

    shares = [{"name": room["name"], "units": float(units), "own": rupees(units * price), "amount": amount}
              for room, units, amount in zip(rooms, room_units, amounts)]
    for share in shares:
        share["common"] = share["amount"] - share["own"]
    return {"total": total, "price": price, "common_units": float(common_units), "fixed": fixed,
            "counted": float(counted), "over": counted > main_units, "shares": shares}
