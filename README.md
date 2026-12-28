# ⚡ Bill Ahead

Know your electricity bill before it arrives, check it when it does, and split it fairly.

![This month's bill so far, where it is heading, and the budget](docs/this-month.png)

## What it does

- **Predicts this month's bill.** Read your meter now and then. The app shows where the bill is heading and how many units a day keep you inside your budget.
- **Checks the bill you get.** Enter the amount printed on your bill, and the app tells you if it doesn't match your units and rates.
- **Splits one bill between tenants or roommates.** Enter each room's small meter, and send everyone their share on WhatsApp. The shares always add up to the bill, to the paisa.
- **Spots unusual months** and shows what they cost you.
- **Shows what would save money.** Drag a slider to run the AC an hour less and see the rupees saved at your rates.
- Also: a forecast from past bills, PDF bills, CSV import and export, several homes per account, and a layout that works on phones.

Everything is free, and your data stays in one file on your computer.

## Run it

You need Python 3.10 or newer.

```bash
pip install -r requirements.txt
python app.py --demo     # try it with made-up data
python app.py            # use your own
```

Then open <http://127.0.0.1:5050>. The first account you create starts with the bills in `data/cleaned_electricity.csv`.

> **Set your rates first.** The app starts with sample rates that belong to no real state. Open **Rates** and copy the slabs, fixed charge and duty from a recent bill.

## How the numbers work

| Number | How it's worked out |
|---|---|
| Bill | Each slab's units × that slab's rate, plus the fixed charge, plus duty (a percentage of both) |
| This month | Units used since the 1st, plus your daily average for the days left |
| Forecast | Your last three bills with newer ones counting more, or the same month last year adjusted for this year. The app tests both on your past bills and uses the better one |
| Unusual month | At least 30% and 20 units above what earlier bills suggested (or below last year's level) |
| Fair split | Everyone pays the bill's average price per unit. Units no room's meter counted, and the fixed charge, are shared equally |

It doesn't include subsidies, fuel surcharges, late fees or arrears, so a printed bill with those will show a difference.

## Files

| File | What's in it |
|---|---|
| `app.py` | Starts the app |
| `billahead/tariff.py` | Units to rupees |
| `billahead/insights.py` | Forecast, unusual months, this month's estimate |
| `billahead/split.py` | Fair splitting |
| `billahead/store.py` | The SQLite database |
| `billahead/pages.py`, `accounts.py` | The web pages and log-in |
| `tests/` | Run with `pip install -r requirements-dev.txt`, then `python -m pytest` |
| `classic/` | The original terminal version. It needs `pip install pandas`. Run it from this folder: `python classic/step5_user_menu.py` |
| `wsgi.py` | For putting the app on a web host |
