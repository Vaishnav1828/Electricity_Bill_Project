"""Adds up a person's bills for the Analytics page."""
from datetime import timedelta
from decimal import Decimal

from .months import days_in, month_name, shift


def report(homes, period):
    """`homes` is a list of {"name", "bills"}. Covers the `period` months up to the latest bill."""
    months_with_bills = [b["month"] for home in homes for b in home["bills"]]
    if not months_with_bills:
        return None
    last = max(months_with_bills)
    window = [shift(last, -n) for n in range(period - 1, -1, -1)]
    window = [m for m in window if m >= min(months_with_bills)]
    by_month = {}
    for number, home in enumerate(homes):
        for bill in home["bills"]:
            by_month.setdefault(bill["month"], {})[number] = bill

    chosen = [(m, n, b) for m in window for n, b in by_month.get(m, {}).items()]
    units = sum(b["units"] for _, _, b in chosen)
    cost = sum((b["total"] for _, _, b in chosen), Decimal(0))
    days = sum(days_in(m) for m in window if m in by_month)

    # Compare only months that the same home has a bill for in both years.
    now = before = 0
    pairs = 0
    for month, number, bill in chosen:
        earlier = by_month.get(shift(month, -12), {}).get(number)
        if earlier:
            now, before, pairs = now + bill["units"], before + earlier["units"], pairs + 1
    change = {"percent": (now - before) / before * 100, "units": now - before, "months": pairs} if before else None

    def year_earlier(month):
        """Last year's units, only if every home billed this month was billed then too."""
        earlier = by_month.get(shift(month, -12), {})
        if not by_month[month].keys() <= earlier.keys():
            return None
        return sum(earlier[n]["units"] for n in by_month[month])

    totals = [{"month": m, "units": sum(b["units"] for b in by_month[m].values()),
               "cost": sum((b["total"] for b in by_month[m].values()), Decimal(0)),
               "before": year_earlier(m)}
              for m in window if m in by_month]
    parts = [
        ("Units", sum((b["energy"] + b["surcharge"] + b["fuel"] for _, _, b in chosen), Decimal(0))),
        ("Fixed charges", sum((b["fixed"] + b["true_up"] for _, _, b in chosen), Decimal(0))),
        ("Tax", sum((b["duty"] for _, _, b in chosen), Decimal(0)))]
    charged = sum(amount for _, amount in parts)
    per_home = [{"name": home["name"], "units": sum(b["units"] for _, n, b in chosen if n == number),
                 "cost": sum((b["total"] for _, n, b in chosen if n == number), Decimal(0))}
                for number, home in enumerate(homes)]
    return {
        "first": window[0], "last": last, "units": units, "cost": cost, "per_day": units / days,
        "per_unit": cost / Decimal(str(units)) if units else None, "change": change,
        "highest": max(totals, key=lambda t: t["units"]), "lowest": min(totals, key=lambda t: t["units"]),
        "months": totals[::-1],
        "parts": [{"name": name, "amount": amount, "share": float(amount / charged * 100) if charged else 0}
                  for name, amount in parts],
        "free": sum((b["free"] for _, _, b in chosen), Decimal(0)),
        "homes": sorted(per_home, key=lambda h: -h["units"]),
        "chart": [{"month": month_name(t["month"], short=True), "units": t["units"], "before": t["before"],
                   "beforeMonth": month_name(shift(t["month"], -12), short=True)} for t in totals]}


def daily_use(readings, today, days=60):
    """Average units a day between meter readings, for readings in the last `days` days."""
    since = today - timedelta(days=days)
    return [{"from": f"{a.day} {a:%b}", "to": f"{b.day} {b:%b}", "days": (b - a).days,
             "perDay": round((y - x) / (b - a).days, 2)}
            for (a, x), (b, y) in zip(readings, readings[1:]) if b >= since and b <= today]
