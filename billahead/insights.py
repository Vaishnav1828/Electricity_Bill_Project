"""The thinking part: forecast, unusual months and this month's running total.

Everything here is plain arithmetic, so each number can be explained.
"""
from datetime import timedelta
from statistics import mean

from .months import days_in, first_day, month_of, shift


# ---------- Forecast ----------

def recent_average(history, target):
    """Average of the last three bills, with newer ones counting more (3, 2, 1)."""
    past = sorted(m for m in history if m < target)[-3:]
    if not past:
        return None
    weights = range(1, len(past) + 1)
    return sum(history[m] * w for m, w in zip(past, weights)) / sum(weights)


def same_month_last_year(history, target):
    """Last year's figure for the month, scaled by how this year compares so far."""
    base = history.get(shift(target, -12))
    if not base:
        return None
    pairs = [(history[m], history[shift(m, -12)]) for m in (shift(target, -i) for i in (1, 2, 3))
             if m in history and history.get(shift(m, -12))]
    trend = sum(a for a, _ in pairs) / sum(b for _, b in pairs) if pairs else 1
    return base * min(1.3, max(0.7, trend))


METHODS = {"recent": recent_average, "last_year": same_month_last_year}


def past_errors(history, method):
    """How far off a method would have been for each month, using only earlier months."""
    errors = {}
    for month in sorted(history):
        earlier = {m: u for m, u in history.items() if m < month}
        guess = METHODS[method](earlier, month) if len(earlier) >= 3 else None
        if guess is not None:
            errors[month] = abs(history[month] - guess)
    return errors


def forecast(history):
    """Predict the month after the latest bill with whichever method did better so far."""
    if not history:
        return None
    target = shift(max(history), 1)
    errors = {name: past_errors(history, name) for name in METHODS}
    method = "recent"
    if same_month_last_year(history, target) is not None:
        shared = errors["recent"].keys() & errors["last_year"].keys()
        if len(shared) >= 3 and (mean(errors["last_year"][m] for m in shared)
                                 <= mean(errors["recent"][m] for m in shared)):
            method = "last_year"
    tested = [errors[method][m] for m in sorted(errors[method])[-12:]]
    return {"month": target, "units": METHODS[method](history, target), "method": method,
            "bills_used": min(3, len(history)), "tested": len(tested),
            "typical_error": mean(tested) if len(tested) >= 2 else None}


# ---------- Unusual months ----------

def unusual_months(history):
    """Months at least 30% and 20 units away from what earlier bills suggested."""
    found = {}
    for month in sorted(history):
        earlier = {m: u for m, u in history.items() if m < month}
        if len(earlier) < 3:
            continue
        expected, compared_to = same_month_last_year(earlier, month), "last_year"
        if expected is None:
            expected, compared_to = recent_average(earlier, month), "recent"
        gap = history[month] - expected
        if gap < 0 and compared_to == "recent":
            continue  # without last year to compare with, a drop is usually just the season
        if abs(gap) >= max(20, 0.3 * expected):
            found[month] = {"month": month, "units": history[month], "expected": expected,
                            "gap": gap, "compared_to": compared_to}
    return found


# ---------- Meter readings ----------

def meter_at(readings, day):
    """The meter's number at the start of a day, worked out between two readings."""
    for (day_a, a), (day_b, b) in zip(readings, readings[1:]):
        if day_a <= day <= day_b:
            return a + (b - a) * (day - day_a).days / (day_b - day_a).days
    return readings[0][1] if readings and readings[0][0] == day else None


def month_so_far(readings, today):
    """Units used this month and where the month is heading.

    `readings` is a list of (date, number) in date order. A reading counts as
    taken at the start of its day. Returns None until there is enough to go on.
    """
    month = month_of(today)
    start, days = first_day(month), days_in(month)
    readings = [r for r in readings if r[0] <= today]
    if len(readings) < 2 or readings[-1][0] < start:
        return None
    last_day, last_number = readings[-1]
    elapsed = (last_day - start).days

    # Speed over roughly the last month, used where this month can't tell us yet.
    window = [r for r in readings if r[0] >= last_day - timedelta(days=31)]
    if len(window) < 2:
        window = readings[-2:]
    recent_speed = (last_number - window[0][1]) / (last_day - window[0][0]).days

    at_start = meter_at(readings, start)
    used = last_number - at_start if at_start is not None else recent_speed * elapsed
    speed = used / elapsed if elapsed >= 3 else recent_speed

    path = []  # units used by the start of each day, up to the last reading
    for n in range(elapsed + 1):
        number = meter_at(readings, start + timedelta(days=n))
        path.append(max(0, used - (last_number - number)) if number is not None else recent_speed * n)
    return {"month": month, "days": days, "elapsed": elapsed, "days_left": days - elapsed,
            "last_day": last_day, "used": used, "per_day": speed,
            "expected": used + speed * (days - elapsed),
            "start_is_estimate": all(day != start for day, _ in readings), "path": path}


def finished_months(readings, billed):
    """Full months covered by readings that have no bill yet."""
    if len(readings) < 2:
        return []
    done, month = [], month_of(readings[0][0])
    while month < month_of(readings[-1][0]):
        start = meter_at(readings, first_day(month))
        end = meter_at(readings, first_day(shift(month, 1)))
        if start is not None and end is not None and month not in billed:
            done.append({"month": month, "units": round(end - start, 1)})
        month = shift(month, 1)
    return done


# ---------- Appliances ----------

def appliance_units(watts, quantity, hours):
    """Units in a 30-day month. One unit is 1,000 watts for one hour."""
    return watts * quantity * hours * 30 / 1000
