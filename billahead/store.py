"""Everything that touches the SQLite database."""
import csv
import io
import json
import secrets
import sqlite3
from datetime import date
from decimal import Decimal

from . import bescom
from .months import parse_month
from .tariff import Tariff, to_number

SCHEMA = """
CREATE TABLE IF NOT EXISTS app (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE, password_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS homes (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL, budget TEXT);
CREATE TABLE IF NOT EXISTS tariffs (
    id INTEGER PRIMARY KEY, home_id INTEGER NOT NULL REFERENCES homes(id) ON DELETE CASCADE,
    name TEXT NOT NULL, slabs TEXT NOT NULL, fixed TEXT NOT NULL, duty_percent TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bills (
    home_id INTEGER NOT NULL REFERENCES homes(id) ON DELETE CASCADE, month TEXT NOT NULL,
    units REAL NOT NULL CHECK (units >= 0), printed_amount TEXT,
    tariff_id INTEGER NOT NULL REFERENCES tariffs(id) ON DELETE CASCADE, PRIMARY KEY (home_id, month));
CREATE TABLE IF NOT EXISTS readings (
    home_id INTEGER NOT NULL REFERENCES homes(id) ON DELETE CASCADE, day TEXT NOT NULL,
    number REAL NOT NULL CHECK (number >= 0), PRIMARY KEY (home_id, day));
CREATE TABLE IF NOT EXISTS appliances (
    id INTEGER PRIMARY KEY, home_id INTEGER NOT NULL REFERENCES homes(id) ON DELETE CASCADE,
    name TEXT NOT NULL, watts REAL NOT NULL, quantity INTEGER NOT NULL, hours REAL NOT NULL);
CREATE TABLE IF NOT EXISTS rooms (
    id INTEGER PRIMARY KEY, home_id INTEGER NOT NULL REFERENCES homes(id) ON DELETE CASCADE,
    name TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS room_readings (
    room_id INTEGER NOT NULL REFERENCES rooms(id) ON DELETE CASCADE, month TEXT NOT NULL,
    start REAL NOT NULL, finish REAL NOT NULL CHECK (finish >= start), PRIMARY KEY (room_id, month));
"""


# Columns added after the first version. Older database files get them on the next start.
NEW_COLUMNS = (("tariffs", "bescom TEXT"), ("bills", "fuel TEXT"),
               ("users", "google_sub TEXT"), ("users", "email TEXT"))


class Plan:
    """A home's prices. BESCOM prices depend on the month; typed-in ones don't."""

    def __init__(self, tariff=None, bescom_options=None):
        self.tariff, self.bescom = tariff, bescom_options

    def on(self, month, fuel=None):
        """The tariff for a month, with that month's fuel adjustment if you know it."""
        if self.bescom:
            return bescom.tariff_for(month, self.bescom["load_kw"], self.bescom["free_units"],
                                     self.bescom["true_up"], fuel)
        return self.tariff


DEFAULT_PLAN = Plan(bescom_options={"load_kw": Decimal(2), "free_units": Decimal(0), "true_up": Decimal(0),
                                    "confirmed": False})


class Store:
    """Database access. Everything below `use_home` works on that one home only."""

    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.home_id = None

    def close(self):
        self.db.close()

    def set_up(self):
        self.db.executescript(SCHEMA)
        for table, column in NEW_COLUMNS:
            have = [row["name"] for row in self.db.execute(f"PRAGMA table_info({table})")]
            if column.split()[0] not in have:
                self.db.execute(f"ALTER TABLE {table} ADD COLUMN {column}")
        with self.db:
            self.db.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_account_per_google ON users (google_sub)")
            self.db.execute("INSERT OR IGNORE INTO app VALUES ('secret_key', ?)", (secrets.token_hex(32),))
        return self.db.execute("SELECT value FROM app WHERE key = 'secret_key'").fetchone()[0]

    # Accounts
    def add_user(self, username, password_hash, first_bills=None):
        """Create an account with one home. The very first account gets the bills already in the project."""
        first = not self.has_users()
        rows = read_bills_csv(first_bills.read_text(encoding="utf-8-sig")) if (
            first and first_bills and first_bills.exists()) else []
        try:
            with self.db:
                user_id = self.db.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                                          (username, password_hash)).lastrowid
                self.home_id = self._insert_home(user_id, "My home")
                self._upsert_bills(rows)
        except sqlite3.IntegrityError:
            raise ValueError("That username is taken. Try another one.") from None
        return user_id

    def add_google_user(self, google, first_bills=None):
        """An account without a password. Sign-up never allows a colon, so these usernames can't clash."""
        user_id = self.add_user(f"google:{google['sub']}", "!", first_bills)
        self.connect_google(user_id, google)
        return user_id

    def user_with_google(self, sub):
        return self.db.execute("SELECT * FROM users WHERE google_sub = ?", (sub,)).fetchone()

    def connect_google(self, user_id, google):
        try:
            with self.db:
                self.db.execute("UPDATE users SET google_sub = ?, email = ? WHERE id = ?",
                                (google["sub"], google["email"], user_id))
        except sqlite3.IntegrityError:
            raise ValueError(f"{google['email']} already belongs to another account here.") from None

    def has_users(self):
        return self.db.execute("SELECT 1 FROM users").fetchone() is not None

    def user_named(self, username):
        return self.db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()

    def user(self, user_id):
        return self.db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    def set_password(self, user_id, password_hash):
        with self.db:
            self.db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id))

    # Homes
    def homes(self, user_id):
        return self.db.execute("SELECT * FROM homes WHERE user_id = ? ORDER BY id", (user_id,)).fetchall()

    def use_home(self, home_id):
        self.home_id = home_id

    def _insert_home(self, user_id, name):
        home_id = self.db.execute("INSERT INTO homes (user_id, name) VALUES (?, ?)", (user_id, name)).lastrowid
        self.home_id = home_id
        self._insert_plan(DEFAULT_PLAN)
        return home_id

    def add_home(self, user_id, name):
        with self.db:
            return self._insert_home(user_id, name)

    def rename_home(self, name):
        with self.db:
            self.db.execute("UPDATE homes SET name = ? WHERE id = ?", (name, self.home_id))

    def delete_home(self):
        with self.db:
            self.db.execute("DELETE FROM homes WHERE id = ?", (self.home_id,))

    # Rates. A bill remembers the rates it was made with, so new rates never
    # change an old bill unless you ask for that.
    def _insert_plan(self, plan):
        if plan.bescom:
            options = json.dumps(plan.bescom, default=str)
            row = ("Bangalore (BESCOM)", "[]", "0", "0", options)
        else:
            tariff = plan.tariff
            slabs = json.dumps([[None if limit is None else str(limit), str(rate)] for limit, rate in tariff.slabs])
            row = (tariff.name, slabs, str(tariff.fixed), str(tariff.duty_percent), None)
        return self.db.execute("INSERT INTO tariffs (home_id, name, slabs, fixed, duty_percent, bescom) "
                               "VALUES (?, ?, ?, ?, ?, ?)", (self.home_id, *row)).lastrowid

    def plans(self):
        found = {}
        for row in self.db.execute("SELECT * FROM tariffs WHERE home_id = ? ORDER BY id", (self.home_id,)):
            if row["bescom"]:
                options = json.loads(row["bescom"])
                for key in ("load_kw", "free_units", "true_up"):
                    options[key] = Decimal(options[key])
                found[row["id"]] = Plan(bescom_options=options)
            else:
                slabs = tuple((None if limit is None else Decimal(limit), Decimal(rate))
                              for limit, rate in json.loads(row["slabs"]))
                found[row["id"]] = Plan(Tariff(row["name"], slabs, Decimal(row["fixed"]),
                                               Decimal(row["duty_percent"])))
        return found

    def current_plan_id(self):
        return self.db.execute("SELECT MAX(id) FROM tariffs WHERE home_id = ?", (self.home_id,)).fetchone()[0]

    def current_plan(self):
        return self.plans()[self.current_plan_id()]

    def save_plan(self, plan, change_old_bills):
        with self.db:
            new_id = self._insert_plan(plan)
            if change_old_bills:
                self.db.execute("UPDATE bills SET tariff_id = ? WHERE home_id = ?", (new_id, self.home_id))

    # Bills
    def bills(self):
        """All bills, oldest first, each with its full breakdown."""
        plans = self.plans()
        rows = self.db.execute("SELECT * FROM bills WHERE home_id = ? ORDER BY month", (self.home_id,))
        return [self._bill(row, plans) for row in rows]

    def bill(self, month):
        row = self.db.execute("SELECT * FROM bills WHERE home_id = ? AND month = ?", (self.home_id, month)).fetchone()
        return self._bill(row, self.plans()) if row else None

    @staticmethod
    def _bill(row, plans):
        plan = plans[row["tariff_id"]]
        tariff = plan.on(row["month"], None if row["fuel"] is None else Decimal(row["fuel"]))
        bill = tariff.bill(row["units"])
        printed = Decimal(row["printed_amount"]) if row["printed_amount"] is not None else None
        bill.update(month=row["month"], units=row["units"], tariff=tariff, tariff_name=tariff.name, printed=printed,
                    difference=None if printed is None else printed - bill["total"], is_bescom=bool(plan.bescom),
                    fuel_unknown=bool(plan.bescom) and row["fuel"] is None and row["month"] not in bescom.FUEL)
        return bill

    def add_bill(self, month, units, printed=None):
        """Returns False if that month already has a bill."""
        try:
            with self.db:
                self.db.execute("INSERT INTO bills (home_id, month, units, printed_amount, tariff_id) "
                                "VALUES (?, ?, ?, ?, ?)",
                                (self.home_id, month, float(units), None if printed is None else str(printed),
                                 self.current_plan_id()))
            return True
        except sqlite3.IntegrityError:
            return False

    def update_bill(self, month, units, printed, fuel=None):
        with self.db:
            self.db.execute("UPDATE bills SET units = ?, printed_amount = ?, fuel = ? WHERE home_id = ? AND month = ?",
                            (float(units), None if printed is None else str(printed),
                             None if fuel is None else str(fuel), self.home_id, month))

    def delete_bill(self, month):
        with self.db:
            self.db.execute("DELETE FROM room_readings WHERE month = ? AND room_id IN "
                            "(SELECT id FROM rooms WHERE home_id = ?)", (month, self.home_id))
            self.db.execute("DELETE FROM bills WHERE home_id = ? AND month = ?", (self.home_id, month))

    def import_bills(self, rows):
        with self.db:
            self._upsert_bills(rows)

    def _upsert_bills(self, rows):
        tariff_id = self.current_plan_id()
        self.db.executemany(
            "INSERT INTO bills (home_id, month, units, printed_amount, tariff_id) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(home_id, month) DO UPDATE SET units = excluded.units, "
            "printed_amount = COALESCE(excluded.printed_amount, printed_amount)",
            [(self.home_id, month, float(units), None if printed is None else str(printed), tariff_id)
             for month, units, printed in rows])

    # Meter readings
    def readings(self):
        return [(date.fromisoformat(row["day"]), row["number"])
                for row in self.db.execute("SELECT * FROM readings WHERE home_id = ? ORDER BY day",
                                           (self.home_id,))]

    def save_reading(self, day, number):
        """Meters only count up, so a reading must fit between its neighbours."""
        number = float(number)
        for other_day, other in self.readings():
            if other_day < day and other > number:
                raise ValueError(f"The meter showed {other:,.1f} on {other_day:%d %b %Y}, so a later reading "
                                 "can't be lower. If the meter was replaced, delete the old readings first.")
            if other_day > day and other < number:
                raise ValueError(f"The meter showed {other:,.1f} on {other_day:%d %b %Y}, so an earlier reading "
                                 "can't be higher.")
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO readings VALUES (?, ?, ?)", (self.home_id, day.isoformat(), number))

    def delete_reading(self, day):
        with self.db:
            self.db.execute("DELETE FROM readings WHERE home_id = ? AND day = ?", (self.home_id, day.isoformat(),))

    # Appliances
    def appliances(self):
        return [dict(row) for row in self.db.execute("SELECT * FROM appliances WHERE home_id = ? ORDER BY id",
                                                      (self.home_id,))]

    def add_appliance(self, name, watts, quantity, hours):
        with self.db:
            self.db.execute("INSERT INTO appliances (home_id, name, watts, quantity, hours) VALUES (?, ?, ?, ?, ?)",
                            (self.home_id, name, float(watts), int(quantity), float(hours)))

    def delete_appliance(self, appliance_id):
        with self.db:
            self.db.execute("DELETE FROM appliances WHERE id = ? AND home_id = ?", (appliance_id, self.home_id))

    # Budget
    def budget(self):
        amount = self.db.execute("SELECT budget FROM homes WHERE id = ?", (self.home_id,)).fetchone()[0]
        return None if amount is None else Decimal(amount)

    def set_budget(self, amount):
        with self.db:
            self.db.execute("UPDATE homes SET budget = ? WHERE id = ?",
                            (None if amount is None else str(amount), self.home_id))

    # Rooms with their own small meter (sub-meter), for splitting a bill
    def rooms(self):
        return self.db.execute("SELECT * FROM rooms WHERE home_id = ? AND active ORDER BY id",
                               (self.home_id,)).fetchall()

    def add_room(self, name):
        with self.db:
            self.db.execute("INSERT INTO rooms (home_id, name) VALUES (?, ?)", (self.home_id, name))

    def remove_room(self, room_id):
        """Hide the room from new splits. Months already split keep it."""
        with self.db:
            self.db.execute("UPDATE rooms SET active = 0 WHERE id = ? AND home_id = ?", (room_id, self.home_id))

    def room_readings(self, month):
        return self.db.execute(
            "SELECT room_id, name, start, finish, finish - start AS units FROM room_readings "
            "JOIN rooms ON rooms.id = room_id WHERE home_id = ? AND month = ? ORDER BY room_id",
            (self.home_id, month)).fetchall()

    def last_room_numbers(self, month):
        """Each room's meter number at the end of its latest split before this month."""
        return {row["room_id"]: row["finish"] for row in self.db.execute(
            "SELECT room_id, finish, MAX(month) FROM room_readings JOIN rooms ON rooms.id = room_id "
            "WHERE home_id = ? AND month < ? GROUP BY room_id", (self.home_id, month))}

    def save_room_readings(self, month, numbers):
        """`numbers` is a list of (room_id, start, finish)."""
        with self.db:
            self.db.execute("DELETE FROM room_readings WHERE month = ? AND room_id IN "
                            "(SELECT id FROM rooms WHERE home_id = ?)", (month, self.home_id))
            self.db.executemany("INSERT INTO room_readings (room_id, month, start, finish) VALUES (?, ?, ?, ?)",
                                [(room_id, month, float(a), float(b)) for room_id, a, b in numbers])


def read_bills_csv(text):
    """Read (month, units, printed amount) rows. Any bad row stops the whole import."""
    reader = csv.DictReader(io.StringIO(text))
    columns = {(name or "").strip().lower(): name for name in reader.fieldnames or []}
    month_column = columns.get("month") or columns.get("date")
    units_column = columns.get("units") or columns.get("electricity_kwh")
    printed_column = columns.get("printed_amount")
    if not month_column or not units_column:
        raise ValueError("The file needs a 'month' column and a 'units' column.")
    rows, seen = [], set()
    for row in reader:
        try:
            month = parse_month(row[month_column])
            units = to_number(row[units_column], "Units")
            printed = (row.get(printed_column) or "").strip() if printed_column else ""
            printed = to_number(printed, "Printed amount", high=10_000_000) if printed else None
            if month in seen:
                raise ValueError(f"{month} appears twice.")
        except ValueError as problem:
            raise ValueError(f"Line {reader.line_num}: {problem} Nothing was imported.") from None
        seen.add(month)
        rows.append((month, units, printed))
    if not rows:
        raise ValueError("The file has no bills in it.")
    return rows
