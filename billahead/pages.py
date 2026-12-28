"""The app's main pages."""
import csv
import io
from datetime import date
from urllib.parse import quote

from flask import (Blueprint, Response, abort, current_app, flash, g, jsonify, redirect, render_template, request,
                   url_for)

from . import analytics, bescom, insights, money, units_text
from .accounts import clean_name
from .months import month_name, month_of, parse_month, shift
from .pdf import bill_pdf
from .split import split_bill
from .store import Plan, read_bills_csv
from .tariff import SAMPLE, Tariff, to_number

bp = Blueprint("pages", __name__)

APPLIANCES = [  # name, watts, hours it really draws power in a day
    ("Air conditioner (1.5 ton)", 1500, 6), ("Fridge", 150, 8), ("Ceiling fan", 70, 12), ("Air cooler", 180, 8),
    ("Water heater", 2000, 0.5), ("Washing machine", 500, 0.7), ("Television", 100, 4), ("LED bulb", 9, 6),
    ("Tube light", 40, 6), ("Laptop", 60, 6), ("Water pump", 750, 0.5), ("Induction stove", 1800, 1),
    ("Microwave", 1200, 0.3), ("Iron", 1000, 0.3), ("Mixer", 500, 0.2), ("Wi-Fi router", 10, 24)]


def today():
    return current_app.config["TODAY"]()


def history(bills):
    return {bill["month"]: bill["units"] for bill in bills}


def optional_amount(text, label, low=0, high=10_000_000):
    return to_number(text, label, low, high) if (text or "").strip() else None


# ---------- This month ----------

@bp.get("/")
def this_month():
    store, plan_now = g.store, g.store.current_plan()
    tariff = plan_now.on(month_of(today()))
    bills, readings, budget = store.bills(), store.readings(), store.budget()
    now = insights.month_so_far(readings, today())
    chart = plan = None
    if now:
        now["cost_so_far"] = tariff.total(now["used"])
        now["cost_expected"] = tariff.total(now["expected"])
        chart = {
            "days": now["days"], "month": month_name(now["month"], short=True)[:3],
            "budget": None if budget is None else float(budget),
            "actual": [float(tariff.total(units)) for units in now["path"]],
            "expected": [float(tariff.total(now["used"] + now["per_day"] * n)) for n in range(now["days_left"] + 1)]}
        if budget is not None:
            left = float(tariff.units_for(budget)) - now["used"]
            plan = {"over": now["cost_expected"] - budget, "units_left": left,
                    "per_day": left / now["days_left"] if now["days_left"] else 0}
    guess = insights.forecast(history(bills))
    if guess:
        guess["cost"] = plan_now.on(guess["month"]).total(guess["units"])
    unusual = insights.unusual_months(history(bills))
    recent = [describe(unusual[b["month"]], b) for b in bills[-6:] if b["month"] in unusual]
    return render_template(
        "this_month.html", now=now, chart=chart, plan=plan, budget=budget, guess=guess, bescom=plan_now.bescom,
        bills=bills, readings=readings,
        unusual=recent[::-1][:3],
        wrong=[b for b in bills[-6:] if b["difference"] is not None and abs(b["difference"]) >= 5][::-1],
        finished=insights.finished_months(readings, history(bills)))


def describe(odd, bill):
    """Add what the extra (or saved) units did to the bill, at that bill's own rates."""
    odd["cost_gap"] = bill["tariff"].total(odd["units"]) - bill["tariff"].total(odd["expected"])
    return odd


@bp.post("/readings")
def add_reading():
    try:
        day = date.fromisoformat(request.form.get("day", ""))
    except ValueError:
        raise ValueError("Choose the date of the reading.") from None
    if not date(2000, 1, 1) <= day <= today():
        raise ValueError("The reading's date can't be in the future.")
    g.store.save_reading(day, to_number(request.form.get("number"), "The meter reading", high=99_999_999))
    flash("Reading saved.")
    return redirect(url_for("pages.this_month"))


@bp.post("/readings/<day>/delete")
def delete_reading(day):
    g.store.delete_reading(date.fromisoformat(day))
    flash("Reading deleted.")
    return redirect(url_for("pages.this_month"))


@bp.post("/readings/finish/<month>")
def finish_month(month):
    """Turn a month that the readings cover completely into a bill."""
    done = {m["month"]: m["units"]
            for m in insights.finished_months(g.store.readings(), history(g.store.bills()))}
    if month not in done:
        abort(404)
    g.store.add_bill(month, done[month])
    flash(f"{month_name(month)} saved as a bill.")
    return redirect(url_for("pages.bill", month=month))


@bp.post("/budget")
def set_budget():
    amount = optional_amount(request.form.get("budget"), "The budget")
    g.store.set_budget(amount)
    flash("Budget removed." if amount is None else f"Budget set to {money(amount)} a month.")
    return redirect(url_for("pages.this_month"))


# ---------- Bills ----------

@bp.get("/bills")
def bills():
    everything = g.store.bills()
    units = history(everything)
    unusual = insights.unusual_months(units)
    guess = insights.forecast(units)
    chart = [{"month": month_name(b["month"], short=True), "units": b["units"], "cost": float(b["total"]),
              "unusual": b["month"] in unusual} for b in everything[-18:]]
    if guess:
        chart.append({"month": month_name(guess["month"], short=True), "units": round(guess["units"], 1),
                      "cost": float(g.store.current_plan().on(guess["month"]).total(guess["units"])), "forecast": True})
    return render_template("bills.html", bills=everything[::-1], unusual=unusual, chart=chart,
                           next_month=guess["month"] if guess else shift(month_of(today()), -1))


@bp.post("/bills")
def add_bill():
    month = parse_month(request.form.get("month"))
    if month > month_of(today()):
        raise ValueError("That month hasn't started yet.")
    units = to_number(request.form.get("units"), "Units")
    printed = optional_amount(request.form.get("printed"), "The printed amount")
    if not g.store.add_bill(month, units, printed):
        raise ValueError(f"{month_name(month)} already has a bill. Open it to change it.")
    flash(f"{month_name(month)} added.")
    return redirect(url_for("pages.bill", month=month))


def find_bill(month):
    return g.store.bill(month) or abort(404)


@bp.get("/bills/<month>")
def bill(month):
    found = find_bill(month)
    units = history(g.store.bills())
    odd = insights.unusual_months(units).get(month)
    return render_template("bill.html", bill=found, odd=describe(odd, found) if odd else None,
                           last_year=units.get(shift(month, -12)))


@bp.post("/bills/<month>")
def edit_bill(month):
    find_bill(month)
    g.store.update_bill(month, to_number(request.form.get("units"), "Units"),
                        optional_amount(request.form.get("printed"), "The printed amount"),
                        optional_amount(request.form.get("fuel"), "The fuel adjustment", low=-20, high=20))
    flash("Changes saved.")
    return redirect(url_for("pages.bill", month=month))


@bp.post("/bills/<month>/delete")
def delete_bill(month):
    find_bill(month)
    g.store.delete_bill(month)
    flash(f"{month_name(month)} deleted.")
    return redirect(url_for("pages.bills"))


@bp.get("/bills/<month>/bill.pdf")
def download_pdf(month):
    return Response(bill_pdf(find_bill(month), g.store.bills(), money), mimetype="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename=electricity-bill-{month}.pdf"})


@bp.get("/bills.csv")
def export_bills():
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["month", "units", "calculated_amount", "printed_amount"])
    for b in g.store.bills():
        writer.writerow([b["month"], f"{b['units']:g}", b["total"], "" if b["printed"] is None else b["printed"]])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=electricity-bills.csv"})


@bp.post("/bills/import")
def import_bills():
    upload = request.files.get("file")
    if not upload or not upload.filename:
        raise ValueError("Choose a CSV file first.")
    try:
        rows = read_bills_csv(upload.read().decode("utf-8-sig"))
    except (UnicodeDecodeError, csv.Error):
        raise ValueError("That file isn't a CSV file this app can read.") from None
    g.store.import_bills(rows)
    flash(f"{len(rows)} bill{'s' if len(rows) != 1 else ''} imported.")
    return redirect(url_for("pages.bills"))


# ---------- Split a bill ----------

@bp.get("/split")
@bp.get("/split/<month>")
def split(month=None):
    everything = g.store.bills()
    if month is None and everything:
        month = everything[-1]["month"]
    chosen = find_bill(month) if month else None
    saved = {row["room_id"]: row for row in g.store.room_readings(month)} if month else {}
    before = g.store.last_room_numbers(month) if month else {}
    active = g.store.rooms()
    rows = [{"id": r["id"], "name": r["name"],
             "start": saved[r["id"]]["start"] if r["id"] in saved else before.get(r["id"]),
             "finish": saved[r["id"]]["finish"] if r["id"] in saved else None} for r in active]
    result = split_bill(chosen, list(saved.values())) if chosen else None
    if result:
        for share in result["shares"]:
            text = (f"Electricity for {month_name(month)}, {share['name']}: {money(share['amount'], 2)}\n"
                    f"Your {units_text(share['units'])} units: {money(share['own'], 2)}\n"
                    f"Shared units and fixed charge: {money(share['common'], 2)}\n"
                    f"Whole bill: {money(result['total'], 2)} for {units_text(chosen['units'])} units")
            share["text"], share["whatsapp"] = text, "https://wa.me/?text=" + quote(text)
    return render_template("split.html", bills=everything[::-1], bill=chosen, rooms=rows, result=result)


@bp.post("/split/<month>")
def save_split(month):
    find_bill(month)
    numbers = []
    for room in g.store.rooms():
        start = to_number(request.form.get(f"start_{room['id']}"), f"{room['name']}'s first number", high=99_999_999)
        finish = to_number(request.form.get(f"finish_{room['id']}"), f"{room['name']}'s last number", high=99_999_999)
        if finish < start:
            raise ValueError(f"{room['name']}: the last number is lower than the first one.")
        numbers.append((room["id"], start, finish))
    if not numbers:
        raise ValueError("Add at least one room first.")
    g.store.save_room_readings(month, numbers)
    return redirect(url_for("pages.split", month=month) + "#shares")


@bp.post("/rooms")
def add_room():
    g.store.add_room(clean_name(request.form.get("name"), "The room's name"))
    return redirect(back_to_split())


@bp.post("/rooms/<int:room_id>/delete")
def remove_room(room_id):
    g.store.remove_room(room_id)
    flash("Room removed. Months you already split still include it.")
    return redirect(back_to_split())


def back_to_split():
    month = request.form.get("month")
    return url_for("pages.split", month=month) if month else url_for("pages.split")


# ---------- Savings ----------

@bp.get("/savings")
def savings():
    store, tariff = g.store, g.store.current_plan().on(month_of(today()))
    items = store.appliances()
    for item in items:
        item["units"] = insights.appliance_units(item["watts"], item["quantity"], item["hours"])
        item["per_hour"] = insights.appliance_units(item["watts"], item["quantity"], 1)
    listed = sum(item["units"] for item in items)
    now = insights.month_so_far(store.readings(), today())
    bills = store.bills()
    if now:
        base, source = now["expected"], f"what {month_name(now['month'])} is heading for"
    elif bills:
        base, source = bills[-1]["units"], f"your {month_name(bills[-1]['month'])} bill"
    else:
        base, source = listed, "the appliances you listed"
    total = tariff.total(base)
    for item in items:
        cut = min(1, item["hours"])
        item["cut_minutes"] = round(cut * 60)
        item["saves"] = total - tariff.total(max(0, base - item["per_hour"] * cut))
        item["always_on"] = any(word in item["name"].lower() for word in ("fridge", "refrigerator", "router"))
    items.sort(key=lambda item: -item["units"])
    return render_template("savings.html", items=items, base=base, source=source, total=total, listed=listed,
                           presets=APPLIANCES)


@bp.post("/appliances")
def add_appliance():
    form = request.form
    quantity = to_number(form.get("quantity"), "How many", 1, 100)
    if quantity != int(quantity):
        raise ValueError("How many must be a whole number.")
    g.store.add_appliance(clean_name(form.get("name"), "The appliance's name"),
                          to_number(form.get("watts"), "Watts", 1, 20_000), quantity,
                          to_number(form.get("hours"), "Hours a day", 0, 24))
    return redirect(url_for("pages.savings"))


@bp.post("/appliances/<int:appliance_id>/delete")
def delete_appliance(appliance_id):
    g.store.delete_appliance(appliance_id)
    return redirect(url_for("pages.savings"))


@bp.get("/api/estimate")
def estimate():
    """The bill for any number of units, so the page never repeats the billing maths."""
    try:
        units = to_number(request.args.get("units"), "Units")
    except ValueError as problem:
        return jsonify(error=str(problem)), 400
    try:
        month = parse_month(request.args.get("month"))
    except ValueError:
        month = month_of(today())
    return jsonify(total=float(g.store.current_plan().on(month).total(units)))


# ---------- Rates ----------

@bp.get("/rates")
def rates():
    return show_rates()


def show_rates(problem=None, slab_form=None, bescom_form=None):
    plan = g.store.current_plan()
    options, month = plan.bescom, month_of(today())
    custom = plan.tariff or SAMPLE
    slab_form = slab_form or {
        "name": "" if options else custom.name, "fixed": custom.fixed, "duty": custom.duty_percent,
        "slabs": [("" if limit is None else limit, rate) for limit, rate in custom.slabs]}
    bescom_form = bescom_form or {
        "load_kw": options["load_kw"] if options else 2,
        "free_units": options["free_units"] or "" if options else "",
        "true_up": options["true_up"] or "" if options else ""}
    tariff = plan.on(month)
    _, rate, per_kw, surcharge = bescom.prices_for(month)
    prices = {"rate": rate, "per_kw": per_kw, "surcharge": surcharge, "fuel": bescom.FUEL.get(month),
              "tax": bescom.TAX_PERCENT}
    return render_template("rates.html", problem=problem, form=slab_form, bescom_form=bescom_form, options=options,
                           current=tariff, prices=prices, month=month,
                           examples=[tariff.bill(units) for units in (50, 100, 200, 300, 500)])


@bp.post("/rates/bescom")
def save_bescom():
    form = request.form
    try:
        options = {"load_kw": to_number(form.get("load_kw"), "Sanctioned load", 0.25, 150),
                   "free_units": optional_amount(form.get("free_units"), "Gruha Jyothi free units", high=200) or 0,
                   "true_up": optional_amount(form.get("true_up"), "The true-up charge", high=100_000) or 0,
                   "confirmed": True}
    except ValueError as error:
        return show_rates(str(error), bescom_form=form)
    g.store.save_plan(Plan(bescom_options=options), bool(form.get("old_bills")))
    flash("Bangalore prices saved.")
    return redirect(url_for("pages.rates"))


@bp.post("/rates/slabs")
def save_slabs():
    limits, prices = request.form.getlist("limit"), request.form.getlist("rate")
    form = {"name": request.form.get("name", ""), "fixed": request.form.get("fixed", ""),
            "duty": request.form.get("duty", ""), "slabs": list(zip(limits, prices))}
    try:
        if not prices or len(limits) != len(prices):
            raise ValueError("Add at least one slab.")
        slabs = [(to_number(limit, f"Slab {n}'s last unit", 1), to_number(price, f"Slab {n}'s rate", high=1000))
                 for n, (limit, price) in enumerate(form["slabs"][:-1], 1)]
        slabs.append((None, to_number(prices[-1], f"Slab {len(prices)}'s rate", high=1000)))
        tariff = Tariff(clean_name(form["name"], "The name"), tuple(slabs),
                        to_number(form["fixed"], "The fixed charge"),
                        to_number(form["duty"], "Electricity duty", high=100))
    except ValueError as error:
        return show_rates(str(error), slab_form=form)
    g.store.save_plan(Plan(tariff), bool(request.form.get("old_bills")))
    flash("Rates saved.")
    return redirect(url_for("pages.rates"))


# ---------- Analytics ----------

@bp.get("/analytics")
def usage():
    """One person's usage: this home, or all of their homes together."""
    everywhere = request.args.get("home") == "all" and len(g.homes) > 1
    period = {"6": 6, "24": 24}.get(request.args.get("months"), 12)
    homes = []
    for home in g.homes if everywhere else [g.home]:
        g.store.use_home(home["id"])
        homes.append({"name": home["name"], "bills": g.store.bills()})
    g.store.use_home(g.home["id"])
    report = analytics.report(homes, period)
    daily = [] if everywhere else analytics.daily_use(g.store.readings(), today())
    return render_template("analytics.html", report=report, daily=daily, everywhere=everywhere, period=period)
