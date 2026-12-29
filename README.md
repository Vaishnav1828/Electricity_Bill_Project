# ⚡ Bill Ahead

Know your electricity bill before it arrives, check it when it does, and split it fairly.

![This month's bill so far, where it is heading, and the budget](docs/this-month.png)

## What it does

- **Predicts this month's bill.** Read your meter now and then. The app shows where the bill is heading and how many units a day keep you inside your budget.
- **Checks the bill you get.** Enter the amount printed on your bill, and the app tells you if it doesn't match your units and rates.
- **Splits one bill between tenants or roommates.** Enter each room's small meter, and send everyone their share on WhatsApp. The shares always add up to the bill, to the paisa.
- **Knows Bangalore prices.** BESCOM home rates by month, including the pension surcharge, fuel adjustment, tax and Gruha Jyothi free units. Homes elsewhere can type in their own slabs.
- **Shows your usage.** The Analytics page compares this year with last year, shows where the money goes, your daily use, and all your homes together.
- **Spots unusual months** and shows what they cost you.
- **Shows what would save money.** Drag a slider to run the AC an hour less and see the rupees saved at your rates.
- Also: a forecast from past bills, PDF bills, CSV import and export, several homes per account, and a layout that works on phones.

Everything is free, and your data stays in one file on your computer.

## Run it

**On Windows:** [download the project](https://github.com/Vaishnav1828/Electricity_Bill_Project/archive/refs/heads/main.zip), right-click the file and choose **Extract All**, then double-click one of these in the new folder:

- **`start.bat`** opens the app with your own data. Sign up on the first page.
- **`start-demo.bat`** opens it with made-up data, to look around.

The first start takes a minute or two and needs [Python](https://www.python.org/downloads/) 3.10 or newer (tick **Add python.exe to PATH** when installing). If Windows shows a blue warning, choose **More info**, then **Run anyway**. Keep the black window open while you use the app.

**On Mac or Linux:**

```bash
pip install -r requirements.txt
python app.py            # or: python app.py --demo
```

The first account you create starts with the bills in `data/cleaned_electricity.csv`.

> **Check your load first.** The app starts with Bangalore (BESCOM) home prices and a 2 kW sanctioned load. Open **Rates** and enter the load printed on your bill, and your Gruha Jyothi units if you're registered.

## Put it online for free

[PythonAnywhere](https://www.pythonanywhere.com/pricing/)'s free plan keeps the saved data and needs no bank card.

1. Create a **Beginner** account. The username becomes your link: `https://USERNAME.pythonanywhere.com`.
2. On the **Web** tab, choose **Add a new web app**, **Manual configuration**, **Python 3.13**.
3. Open a **Bash** console from the **Consoles** tab, paste this and press Enter:

```bash
git clone https://github.com/Vaishnav1828/Electricity_Bill_Project.git && bash Electricity_Bill_Project/deploy/pythonanywhere.sh
```

To update it later, run `bash Electricity_Bill_Project/deploy/pythonanywhere.sh`. Free web apps stop after a month unless you extend them: click the button on the Web tab, or the link in the reminder email. Your data is kept either way.

Anyone with the link can create an account, and each person sees only their own homes.

## Sign in with Google

The Google button shows once the app has a Google client ID. It's free, needs no bank card, and takes about five minutes:

1. Open [Google Cloud's Clients page](https://console.cloud.google.com/auth/clients), log in with your Gmail, and create a project called `Bill Ahead`.
2. If Google asks you to set up the app first, enter the name `Bill Ahead` and your email, and choose **External**.
3. Choose **Create client**, then **Web application**.
4. Under **Authorized JavaScript origins**, add `http://localhost`, `http://localhost:5050`, and your online address if you have one, such as `https://USERNAME.pythonanywhere.com`.
5. Create it, copy the **Client ID** that ends in `.apps.googleusercontent.com`, and put it in `CLIENT_ID` in `billahead/google_login.py`.

The client ID isn't a secret. The **client secret** isn't used, so never put it in the project. The app keeps only the Google account's ID and email.

## Bangalore prices

For BESCOM homes (LT-1), checked on 28 December 2026:

| From | Per unit | Fixed, per kW a month | Pension surcharge, per unit |
|---|---|---|---|
| April 2024 | ₹5.90 | ₹120 | none |
| April 2025 | ₹5.80 | ₹145 | ₹0.36 |
| April 2026 | ₹5.80 | ₹150 | ₹0.35 |
| April 2027 | ₹5.75 | ₹160 | ₹0.34 |

Tax is 9% of the unit charge. The fuel adjustment (FPPCA) changes monthly. The app has October (−₹0.34), November (₹0.20) and December 2026 (−₹0.35). For other months, copy it from your bill, or add it to `billahead/bescom.py`.

Sources: [Deccan Herald on the 2025 tariff order](https://www.deccanherald.com/amp/story/india%2Fkarnataka%2Fhike-in-fixed-charge-to-raise-power-bill-in-karnataka-3466600), [tariff history](https://ebbillcalc.com/karnataka-electricity-tariff-changes/), [tax and surcharges](https://thediscombill.com/tariffs/karnataka/), [December 2026 fuel adjustment](https://thediscombill.com/orders/kerc-bescom-fppca-2026-12/). The official order is [on KERC's site](https://kerc.karnataka.gov.in/uploads/96731743148968.pdf).

## How the numbers work

| Number | How it's worked out |
|---|---|
| Bill | Units × the rate, plus surcharges, the fixed charge and tax |
| This month | Units used since the 1st, plus your daily average for the days left |
| Forecast | Your last three bills with newer ones counting more, or the same month last year adjusted for this year. The app tests both on your past bills and uses the better one |
| Unusual month | At least 30% and 20 units above what earlier bills suggested (or below last year's level) |
| Fair split | Everyone pays the bill's average price per unit. Units no room's meter counted, and the fixed charge, are shared equally |

It doesn't include late fees, arrears or solar credits, so a printed bill with those will show a difference.

## Files

| File | What's in it |
|---|---|
| `start.bat`, `start-demo.bat` | Double-click to start on Windows |
| `app.py` | Starts the app |
| `billahead/tariff.py` | Units to rupees |
| `billahead/bescom.py` | Bangalore prices |
| `billahead/analytics.py` | The Analytics page's sums |
| `billahead/insights.py` | Forecast, unusual months, this month's estimate |
| `billahead/split.py` | Fair splitting |
| `billahead/store.py` | The SQLite database |
| `billahead/google_login.py` | Checks Google sign-ins |
| `billahead/pages.py`, `accounts.py` | The web pages and log-in |
| `tests/` | Run with `pip install -r requirements-dev.txt`, then `python -m pytest` |
| `classic/` | The original terminal version. It needs `pip install pandas`. Run it from this folder: `python classic/step5_user_menu.py` |
| `wsgi.py` | For putting the app on a web host |
