import io
from datetime import date
from pathlib import Path

import pytest

from billahead import create_app
from billahead.accounts import limiter
from billahead.demo import fill_with_demo_data

FIRST_BILLS = Path(__file__).parent.parent / "data" / "cleaned_electricity.csv"
TODAY = date(2026, 12, 28)


@pytest.fixture
def app(tmp_path):
    limiter.failures.clear()
    return create_app(tmp_path / "test.db", first_bills=FIRST_BILLS, today=lambda: TODAY)


def sign_up(app, name="asha"):
    client = app.test_client()
    assert client.post("/signup", data={"username": name, "password": "long enough"}).status_code == 302
    return client


def post(client, url, **data):
    return client.post(url, data=data, follow_redirects=True, headers={"Referer": "http://localhost/"}).text


def test_pages_need_a_login(app):
    sign_up(app)
    for url in ("/", "/bills", "/split", "/savings", "/rates", "/homes", "/bills.csv", "/api/estimate?units=5"):
        assert app.test_client().get(url).headers["Location"] == "/login"


def test_first_visit_goes_to_sign_up(app):
    assert app.test_client().get("/").headers["Location"] == "/signup"


def test_first_account_gets_the_existing_bills_and_others_do_not(app):
    assert "Apr 2025" in sign_up(app).get("/bills").text
    assert "No bills yet" in sign_up(app, "ravi").get("/bills").text


def test_login(app):
    sign_up(app)
    client = app.test_client()
    assert "don&#39;t match" in client.post("/login", data={"username": "asha", "password": "wrong"}).text
    assert client.post("/login", data={"username": "ASHA", "password": "long enough"}).status_code == 302
    assert client.get("/").status_code == 200
    client.post("/logout")
    assert client.get("/").status_code == 302


def test_guessing_passwords_gets_blocked(app):
    sign_up(app)
    client = app.test_client()
    for _ in range(5):
        client.post("/login", data={"username": "asha", "password": "wrong"})
    assert "Too many" in client.post("/login", data={"username": "asha", "password": "long enough"}).text


def test_people_cannot_touch_each_others_homes(app):
    asha, ravi = sign_up(app), sign_up(app, "ravi")
    post(asha, "/rooms", name="Attic")
    post(asha, "/appliances", name="Fan", watts=70, quantity=1, hours=5)
    for action in ("open", "rename", "delete"):
        assert ravi.post(f"/homes/1/{action}", data={"name": "mine"}).status_code == 404
    ravi.post("/rooms/1/delete")
    ravi.post("/appliances/1/delete")
    assert ravi.get("/bills/2025-04").status_code == 404
    assert "Attic" in asha.get("/split").text and "Fan" in asha.get("/savings").text


def test_posts_from_other_sites_are_refused(app):
    client = sign_up(app)
    reply = client.post("/bills/2025-04/delete", headers={"Origin": "https://evil.example"})
    assert reply.status_code == 403
    assert client.get("/bills/2025-04").status_code == 200


def test_bill_life_cycle_and_check(app):
    client = sign_up(app)
    assert "₹577.50" in post(client, "/bills", month="2025-05", units="120")
    assert "already has a bill" in post(client, "/bills", month="2025-05", units="1")
    assert "is right" in post(client, "/bills/2025-05", units="120", printed="578")
    assert "₹122.50 more" in post(client, "/bills/2025-05", units="120", printed="700")
    assert client.get("/bills/2025-05/bill.pdf").data.startswith(b"%PDF")
    assert "deleted" in post(client, "/bills/2025-05/delete")
    assert client.get("/bills/2025-05").status_code == 404


@pytest.mark.parametrize("units", ["abc", "-5", "nan", "inf", "", "1e9"])
def test_bad_units_get_a_message_not_a_crash(app, units):
    assert "Units must be" in post(sign_up(app), "/bills", month="2025-05", units=units)


def test_future_and_nonsense_months(app):
    client = sign_up(app)
    assert "hasn&#39;t started" in post(client, "/bills", month="2027-01", units="5")
    assert "not a real date" in post(client, "/bills", month="2025-13", units="5")


def test_csv_import_is_all_or_nothing(app):
    client = sign_up(app)
    def send(text):
        return client.post("/bills/import", data={"file": (io.BytesIO(text), "b.csv")}, follow_redirects=True).text
    assert "Line 3" in send(b"month,units\n2025-06,100\n2025-07,abc\n")
    assert client.get("/bills/2025-06").status_code == 404
    assert "Line 2" in send(b"month,units\n2025-06\n")
    assert "2 bills imported" in send(b"month,units\n2025-06,100\n2025-04,210\n")
    assert "210" in client.get("/bills/2025-04").text
    assert "isn&#39;t a CSV" in send(b"\xff\xfe\x00")
    exported = client.get("/bills.csv").data
    assert "5 bills imported" in send(exported)  # what it exports, it can read back


def test_new_rates_leave_old_bills_alone_unless_asked(app):
    client = sign_up(app)
    rates = {"name": "My company", "limit": ["100", ""], "rate": ["1", "2"], "fixed": "0", "duty": "0"}
    client.post("/rates", data=rates)
    assert "₹997.50" in client.get("/bills/2025-04").text
    client.post("/rates", data=rates | {"old_bills": "1"})
    assert "₹300.00" in client.get("/bills/2025-04").text
    bad = client.post("/rates", data=rates | {"limit": ["100", "50", ""], "rate": ["1", "2", "3"]}).text
    assert "higher number of units" in bad and 'value="50"' in bad


def test_meter_readings_budget_and_finishing_a_month(app):
    client = sign_up(app)
    post(client, "/readings", day="2026-10-30", number="1000")
    post(client, "/readings", day="2026-12-01", number="1320")
    post(client, "/readings", day="2026-12-21", number="1520")
    assert "can&#39;t be lower" in post(client, "/readings", day="2026-12-22", number="1500")
    assert "future" in post(client, "/readings", day="2026-12-29", number="1600")
    page = post(client, "/budget", budget="1000")
    assert "December 2026 is heading for" in page and "over</b>" in page
    assert "300 units" in page  # November, ready to become a bill
    assert "November 2026" in post(client, "/readings/finish/2026-11")


def test_split(app):
    client = sign_up(app)
    post(client, "/rooms", name="Up")
    post(client, "/rooms", name="Down")
    page = post(client, "/split/2025-03", start_1="0", finish_1="50", start_2="100", finish_2="130")
    assert "Who pays what" in page and "wa.me" in page
    # Next month starts from last month's end, and a lower number is refused.
    assert 'value="130"' in client.get("/split/2025-04").text
    assert "lower than the first" in post(client, "/split/2025-04", start_1="50", finish_1="40",
                                          start_2="130", finish_2="150")


def test_text_from_people_is_escaped(app):
    client = sign_up(app)
    assert "<script>x" not in post(client, "/rooms", name="<script>x</script>")


def test_homes(app):
    client = sign_up(app)
    post(client, "/homes", name="Shop")
    assert "No bills yet" in client.get("/bills").text
    post(client, "/homes/1/open")
    assert "Apr 2025" in client.get("/bills").text
    post(client, "/homes/1/delete")
    assert "need at least one" in post(client, "/homes/2/delete")


@pytest.mark.parametrize("today", [date(2026, 12, 28), date(2027, 1, 1), date(2027, 3, 2), date(2028, 2, 29)])
def test_demo_works_on_any_day(tmp_path, today):
    app = create_app(tmp_path / "demo.db", demo=True, today=lambda: today)
    fill_with_demo_data(app)
    for url in ("/", "/bills", "/split", "/savings", "/rates", "/homes"):
        assert app.test_client().get(url).status_code == 200
