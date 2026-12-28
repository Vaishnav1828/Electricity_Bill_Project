from datetime import date
from decimal import Decimal as D

import pytest

from billahead import analytics, bescom, money
from billahead.insights import finished_months, forecast, month_so_far, recent_average, unusual_months
from billahead.split import split_bill
from billahead.tariff import SAMPLE, Tariff


@pytest.mark.parametrize("units, total", [
    (0, "105.00"),      # only the ₹100 fixed charge + 5%
    (100, "472.50"),    # 350 + 100, + 5%
    (120, "577.50"),    # 350 + 20 x 5 + 100, + 5%
    (250, "1338.75"),   # 350 + 500 + 50 x 6.5 + 100, + 5%
    (500, "3202.50"),   # 350 + 500 + 1300 + 800 + 100, + 5%
])
def test_slab_billing(units, total):
    assert SAMPLE.total(units) == D(total)


def test_units_for_is_the_reverse_of_total():
    for budget in (472.5, 1000, 3000):
        units = SAMPLE.units_for(budget)
        assert SAMPLE.total(units) <= D(str(budget)) < SAMPLE.total(units + D("0.1"))
    assert SAMPLE.units_for(50) == 0


def test_slabs_must_rise():
    with pytest.raises(ValueError):
        Tariff("x", ((D(200), D(1)), (D(100), D(2)), (None, D(3))), D(0), D(0))


def test_indian_commas():
    assert money(1234567.5, 2) == "₹12,34,567.50"
    assert money(999) == "₹999"
    assert money(-1500) == "−₹1,500"


BILLS = {"2025-01": 120, "2025-02": 150, "2025-03": 90, "2025-04": 200}


def test_forecast_from_few_bills():
    guess = forecast(BILLS)
    assert (guess["month"], guess["method"]) == ("2025-05", "recent")
    assert guess["units"] == pytest.approx((150 + 2 * 90 + 3 * 200) / 6)
    assert guess["typical_error"] is None  # one test is not enough to claim an accuracy
    assert forecast({}) is None


def test_forecast_uses_last_year_when_that_works_better():
    year = [100, 100, 150, 250, 350, 330, 250, 220, 200, 150, 110, 100]
    history = {f"{2023 + i // 12}-{i % 12 + 1:02d}": year[i % 12] for i in range(27)}
    guess = forecast(history)
    assert guess["method"] == "last_year"
    assert guess["units"] == pytest.approx(250)


def test_unusual_months():
    found = unusual_months(BILLS)
    assert list(found) == ["2025-04"]
    assert found["2025-04"]["expected"] == pytest.approx(recent_average(BILLS, "2025-04"))


def test_month_so_far():
    readings = [(date(2026, 11, 26), 1000.0), (date(2026, 12, 1), 1050.0), (date(2026, 12, 11), 1150.0)]
    now = month_so_far(readings, date(2026, 12, 12))
    assert (now["used"], now["elapsed"], now["days_left"]) == (100, 10, 21)
    assert now["expected"] == pytest.approx(310)
    assert not now["start_is_estimate"]
    assert now["path"][0] == 0 and now["path"][-1] == 100


def test_month_so_far_when_readings_start_mid_month():
    now = month_so_far([(date(2026, 12, 11), 500.0), (date(2026, 12, 21), 600.0)], date(2026, 12, 21))
    assert now["used"] == pytest.approx(200) and now["start_is_estimate"]
    assert now["expected"] == pytest.approx(310)


def test_month_so_far_needs_a_reading_this_month():
    old = [(date(2026, 10, 1), 1.0), (date(2026, 11, 1), 5.0)]
    assert month_so_far(old, date(2026, 12, 5)) is None
    assert month_so_far(old[:1], date(2026, 10, 5)) is None


def test_finished_months():
    readings = [(date(2026, 10, 27), 0.0), (date(2026, 11, 6), 100.0), (date(2026, 12, 6), 400.0)]
    assert finished_months(readings, {}) == [{"month": "2026-11", "units": 300}]
    assert finished_months(readings, {"2026-11": 1}) == []


def bill_for(units, printed=None):
    return SAMPLE.bill(units) | {"units": units, "printed": printed}


@pytest.mark.parametrize("units, printed, rooms", [
    (250, None, [100, 80, 40]), (250, D("1500.01"), [100, 80, 40]), (100, None, [70, 70, 1]),
    (0, None, [0, 0]), (250, D("50"), [10, 20, 30]), (333, None, [111.1, 0, 7.7]), (0, D("0"), [0]),
])
def test_shares_always_add_up_to_the_bill(units, printed, rooms):
    bill = bill_for(units, printed)
    result = split_bill(bill, [{"name": str(i), "units": u} for i, u in enumerate(rooms)])
    assert sum(s["amount"] for s in result["shares"]) == (bill["total"] if printed is None else printed)
    assert all(s["amount"] >= 0 for s in result["shares"])
    assert result["over"] == (sum(rooms) > units)


def test_equal_use_pays_equal_and_more_use_pays_more():
    result = split_bill(bill_for(300), [{"name": n, "units": u} for n, u in (("a", 100), ("b", 100), ("c", 50))])
    a, b, c = (s["amount"] for s in result["shares"])
    assert abs(a - b) <= D("0.01") and a > c
    assert result["common_units"] == 50


@pytest.mark.parametrize("month, units, total", [
    ("2025-01", 120, "1011.72"),   # 708 + 240 fixed + 63.72 tax
    ("2025-05", 120, "1091.84"),   # 696 + 290 + 43.20 surcharge + 62.64
    ("2026-09", 200, "1634.40"),   # 1160 + 300 + 70 + 104.40
    ("2026-12", 200, "1564.40"),   # and 70 back for fuel
    ("2027-05", 100, "980.75"),    # 575 + 320 + 34 + 51.75
])
def test_bescom_bills(month, units, total):
    assert bescom.tariff_for(month, D(2)).total(units) == D(total)


def test_gruha_jyothi():
    home = bescom.tariff_for("2026-09", D(2), free_units=D(100))
    full = bescom.tariff_for("2026-09", D(2))
    assert home.total(100) == 0
    assert home.total(150) == D("333.60")  # 50 x (5.80 + 9% + 0.35)
    assert home.total(201) == full.total(201)


def test_true_up_only_in_its_months():
    assert [bescom.tariff_for(m, D(1), true_up=D(50)).true_up for m in ("2026-04", "2026-05", "2027-04", "2027-05")] \
        == [0, 50, 50, 0]


def test_the_bill_lines_add_up():
    for tariff in (SAMPLE, bescom.tariff_for("2026-12", D("2.5"), D(90), D("40.10"))):
        for units in (0, 33.3, 90, 91, 200, 777):
            bill = tariff.bill(units)
            assert sum(amount for _, _, amount in bill["rows"]) == bill["total"]


def test_analytics_compares_only_matching_months():
    tariff = bescom.tariff_for("2026-09", D(2))
    bills = [tariff.bill(u) | {"units": u, "month": m} for m, u in
             (("2025-08", 100), ("2026-07", 500), ("2026-08", 150))]
    found = analytics.report([{"name": "a", "bills": bills}], 12)
    assert found["units"] == 650
    assert found["change"] == {"percent": 50, "units": 50, "months": 1}
    assert sum(p["share"] for p in found["parts"]) == pytest.approx(100)
    assert analytics.report([{"name": "a", "bills": []}], 12) is None


def test_a_new_home_does_not_look_like_a_rise_in_use():
    tariff = bescom.tariff_for("2026-09", D(2))
    old = [tariff.bill(100) | {"units": 100, "month": m} for m in ("2025-08", "2026-08")]
    found = analytics.report([{"name": "a", "bills": old}, {"name": "b", "bills": old[1:]}], 12)
    assert found["change"]["percent"] == 0
    assert found["chart"][-1]["units"] == 200 and found["chart"][-1]["before"] is None


def test_daily_use():
    found = analytics.daily_use([(date(2026, 12, 1), 10.0), (date(2026, 12, 6), 35.0)], date(2026, 12, 28))
    assert found == [{"from": "1 Dec", "to": "6 Dec", "days": 5, "perDay": 5}]
