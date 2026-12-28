"""Made-up data for `python app.py --demo`."""
from datetime import timedelta

from werkzeug.security import generate_password_hash

from .months import first_day, month_of, shift
from .store import Store

USERNAME, PASSWORD = "demo", "demo1234"  # shown on the demo's log-in page

# Typical units for January to December in a home that runs an AC in summer.
YEAR = [118, 112, 156, 232, 318, 296, 238, 221, 204, 163, 124, 121]
WOBBLE = [4, -6, 9, -3, 7, 2, -8, 5, 74, -4, 6, -2, 3, 8, -5, 1, 6, -3]


def fill_with_demo_data(app):
    today = app.config["TODAY"]()
    this_month = month_of(today)
    store = Store(app.config["DATABASE"])
    user_id = store.add_user(USERNAME, generate_password_hash(PASSWORD))
    store.rename_home("Family home")
    for back in range(18, 0, -1):
        month = shift(this_month, -back)
        growth = 1.06 if back <= 12 else 1
        store.add_bill(month, round(YEAR[int(month[5:]) - 1] * growth + WOBBLE[18 - back]))
    # Readings every few days, starting before this month so its first day is known.
    day, number = first_day(this_month) - timedelta(days=4), 8412.0
    per_day = YEAR[today.month - 1] * 1.25 / 30
    readings = 0
    while day <= today:
        store.save_reading(day, round(number, 1))
        step = 4 + readings % 2
        number += per_day * step * (1.12 if readings % 3 == 0 else 0.94)
        day += timedelta(days=step)
        readings += 1
    store.set_budget(round(store.current_plan().on(this_month).total(YEAR[today.month - 1] * 1.24), -1))
    for appliance in (("Air conditioner (1.5 ton)", 1500, 1, 1.0), ("Fridge", 150, 1, 8), ("Ceiling fan", 70, 3, 6),
                      ("Water heater", 2000, 1, 0.4), ("LED bulb", 9, 6, 5), ("Television", 100, 1, 4)):
        store.add_appliance(*appliance)
    latest = store.bills()[-1]
    numbers = []
    for name, share, start in (("Ground floor", 0.46, 2210), ("First floor", 0.31, 1874), ("Studio", 0.15, 955)):
        store.add_room(name)
        numbers.append((store.rooms()[-1]["id"], start, start + round(latest["units"] * share)))
    store.save_room_readings(latest["month"], numbers)
    main_home = store.home_id
    store.add_home(user_id, "Shop")
    for back in range(14, 0, -1):
        store.add_bill(shift(this_month, -back), 88 + WOBBLE[-back] // 2 + (14 - back))
    store.use_home(main_home)
    store.close()
