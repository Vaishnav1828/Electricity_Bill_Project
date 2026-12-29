"""Bill Ahead: know your electricity bill before it arrives, check it, and split it fairly."""
import secrets
import time
from datetime import date
from decimal import Decimal
from urllib.parse import urlsplit

from flask import Flask, flash, g, redirect, render_template, request, session, url_for

from . import google_login
from .months import month_name
from .store import Store


def money(value, places=None):
    """₹ with Indian commas: 123456.5 -> ₹1,23,456.50 (whole rupees unless places is given)."""
    text = f"{abs(value):.{places or 0}f}"
    whole, dot, paise = text.partition(".")
    head, tail = whole[:-3], whole[-3:]
    while head:
        head, tail = head[:-2], f"{head[-2:]},{tail}"
    sign = "−" if value < 0 and float(text) else ""
    return f"{sign}₹{tail}{dot}{paise}"


def units_text(value):
    return f"{float(value):,.1f}".removesuffix(".0")


def plain(value):
    """A number the way a person would type it, for form boxes: never 6.3E+2."""
    return f"{value:f}" if isinstance(value, Decimal) else value


def create_app(database, first_bills=None, demo=False, online=False, today=date.today,
               google_client=None):
    app = Flask(__name__)
    if google_client is None:
        google_client = "" if demo else google_login.client_id()
    store = Store(database)
    app.secret_key = store.set_up()
    store.close()
    app.config.update(DATABASE=database, FIRST_BILLS=first_bills, DEMO=demo, TODAY=today,
                      GOOGLE_CLIENT=google_client,
                      SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=online,
                      MAX_CONTENT_LENGTH=1_000_000)
    if demo:  # a separate cookie, so trying the demo doesn't sign you out of your own copy
        app.config["SESSION_COOKIE_NAME"] = "billahead_demo"
    app.jinja_env.filters.update(money=money, units=units_text, plain=plain, month=month_name,
                                 day=lambda d: f"{d.day} {d:%b}")

    @app.before_request
    def open_store():
        if request.endpoint == "static":
            return None
        # Log-in only works over https when online, so send plain http visitors there.
        if online and request.headers.get("X-Forwarded-Proto") == "http":
            return redirect(request.url.replace("http://", "https://", 1))
        # Only accept form posts that come from this site's own pages.
        origin = request.headers.get("Origin")
        if request.method == "POST" and origin and origin.split("://")[-1] != request.host:
            return render_template("message.html", title="That didn't come from this site",
                                   text="Go back to the app and try again."), 403
        g.store = Store(app.config["DATABASE"])
        g.user = g.home = None
        user_id = session.get("user_id")
        if user_id:
            g.user = g.store.user(user_id)
        if g.user is None:
            if request.blueprint != "accounts":
                return redirect(url_for("accounts.login" if g.store.has_users() else "accounts.signup"))
            return None
        g.homes = g.store.homes(g.user["id"])
        g.home = next((h for h in g.homes if h["id"] == session.get("home_id")), g.homes[0])
        g.store.use_home(g.home["id"])
        return None

    @app.teardown_request
    def close_store(_error):
        if "store" in g:
            g.store.close()

    @app.context_processor
    def page_basics():
        name = None
        if g.get("user"):
            name = g.user["email"] if g.user["username"].startswith("google:") else g.user["username"]
        return {"demo": demo, "today": app.config["TODAY"](), "account_name": name,
                "google_client": app.config["GOOGLE_CLIENT"], "google_nonce": google_nonce}

    @app.after_request
    def referrer_rule(response):
        # Google's button needs the page's address, also from http://localhost.
        response.headers["Referrer-Policy"] = ("strict-origin-when-cross-origin" if request.is_secure or online
                                               else "no-referrer-when-downgrade")
        return response

    @app.errorhandler(ValueError)
    def bad_input(problem):
        """Forms raise ValueError with a message for the person; show it on the page they came from."""
        if request.method != "POST":
            raise problem
        flash(str(problem), "error")
        return redirect(back_url())

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("message.html", title="Nothing here",
                               text="This page doesn't exist, or it was deleted."), 404

    @app.errorhandler(413)
    def too_big(_error):
        return render_template("message.html", title="That file is too big",
                               text="Choose a CSV file smaller than 1 MB."), 413

    from . import accounts, pages
    app.register_blueprint(accounts.bp)
    app.register_blueprint(pages.bp)
    return app


def google_nonce():
    return session.setdefault("google_nonce", secrets.token_urlsafe(24))


def back_url():
    """The page the form was on, never another site."""
    referrer = urlsplit(request.referrer or "")
    if referrer.netloc != request.host:
        return url_for("pages.this_month")
    # One leading slash only: "//name" would lead to another site.
    return "/" + referrer.path.lstrip("/") + (f"?{referrer.query}" if referrer.query else "")


class LoginLimiter:
    """Slows down password guessing: five wrong tries, then a five-minute wait."""

    def __init__(self, tries=5, wait=300):
        self.tries, self.wait, self.failures = tries, wait, {}

    def blocked(self, name):
        recent = [t for t in self.failures.get(name, []) if time.monotonic() - t < self.wait]
        if recent:
            self.failures[name] = recent
        else:
            self.failures.pop(name, None)
        return len(recent) >= self.tries

    def failed(self, name):
        self.failures.setdefault(name, []).append(time.monotonic())
