"""Sign up, log in, and switch between homes."""
import re

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import LoginLimiter, demo, google_login

bp = Blueprint("accounts", __name__)
limiter = LoginLimiter()
# Checked when the username doesn't exist, so both cases take the same time.
NOBODY = generate_password_hash("nobody")


def check_password(password):
    if not 8 <= len(password) <= 200:
        raise ValueError("The password must be at least 8 characters long.")
    return password


def clean_name(text, label):
    name = " ".join((text or "").split())
    if not 1 <= len(name) <= 40:
        raise ValueError(f"{label} must be 1 to 40 characters long.")
    return name


def sign_in(user_id):
    session.clear()
    session["user_id"] = user_id
    return redirect(url_for("pages.this_month"))


def wrong_address_for_google():
    """Google's button works on http://localhost but not on http://127.0.0.1, which is the same place."""
    if request.method == "GET" and current_app.config["GOOGLE_CLIENT"] and request.host.startswith("127.0.0.1"):
        return redirect(request.url.replace("127.0.0.1", "localhost", 1))
    return None


@bp.route("/signup", methods=["GET", "POST"])
def signup():
    if g.user:
        return redirect(url_for("pages.this_month"))
    if elsewhere := wrong_address_for_google():
        return elsewhere
    username, problem = request.form.get("username", "").strip(), None
    if request.method == "POST":
        password = request.form.get("password", "")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,30}", username):
            problem = "Use 3 to 30 letters, numbers, dots, dashes or underscores for the username."
        else:
            try:
                user_id = g.store.add_user(username, generate_password_hash(check_password(password)),
                                           current_app.config["FIRST_BILLS"])
            except ValueError as error:
                problem = str(error)
            else:
                return sign_in(user_id)
    return render_template("account.html", mode="signup", username=username, problem=problem)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("pages.this_month"))
    if elsewhere := wrong_address_for_google():
        return elsewhere
    username, problem = request.form.get("username", "").strip()[:30], None
    connect = session.get("google") if request.values.get("connect") else None
    sample = demo if current_app.config["DEMO"] else None
    if request.method == "POST":
        key = username.lower()
        user = g.store.user_named(username)
        if limiter.blocked(key):
            problem = "Too many wrong tries. Wait five minutes, then try again."
        elif check_password_hash(user["password_hash"] if user else NOBODY,
                                 request.form.get("password", "")) and user:
            if connect:
                g.store.connect_google(user["id"], connect)
                flash(f"{connect['email']} is connected. You can use Google to log in from now on.")
            return sign_in(user["id"])
        else:
            limiter.failed(key)
            problem = "That username and password don't match."
    return render_template("account.html", mode="login", username=username, problem=problem, sample=sample,
                           connect=connect)


@bp.post("/google")
def google():
    """Google's button posts its answer here, to log in, sign up, or connect Google to the open account."""
    client = current_app.config["GOOGLE_CLIENT"]
    if not client:
        abort(404)
    who = google_login.read_token(request.form.get("credential", ""), session.pop("google_nonce", None), client)
    if g.user:
        g.store.connect_google(g.user["id"], who)
        flash(f"{who['email']} is connected. You can use Google to log in from now on.")
        return redirect(url_for("accounts.homes"))
    known = g.store.user_with_google(who["sub"])
    if known:
        return sign_in(known["id"])
    if not g.store.has_users():
        return sign_in(g.store.add_google_user(who, current_app.config["FIRST_BILLS"]))
    session["google"] = who
    return redirect(url_for("accounts.google_new"))


@bp.route("/google/new", methods=["GET", "POST"])
def google_new():
    who = session.get("google")
    if g.user or not who:
        return redirect(url_for("accounts.login"))
    if request.method == "POST":
        return sign_in(g.store.add_google_user(who))
    return render_template("google_new.html", email=who["email"])


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("accounts.login"))


@bp.post("/password")
def change_password():
    need_user()
    key = g.user["username"].lower()
    if limiter.blocked(key):
        raise ValueError("Too many wrong tries. Wait five minutes, then try again.")
    if not check_password_hash(g.user["password_hash"], request.form.get("current", "")):
        limiter.failed(key)
        raise ValueError("The current password is wrong.")
    g.store.set_password(g.user["id"], generate_password_hash(check_password(request.form.get("new", ""))))
    flash("Password changed.")
    return redirect(url_for("accounts.homes"))


def need_user():
    if g.user is None:
        abort(404)


@bp.get("/homes")
def homes():
    if g.user is None:
        return redirect(url_for("accounts.login"))
    return render_template("homes.html")


@bp.post("/homes")
def add_home():
    need_user()
    name = clean_name(request.form.get("name"), "The name")
    session["home_id"] = g.store.add_home(g.user["id"], name)
    flash(f"{name} added. You are looking at it now.")
    return redirect(url_for("pages.this_month"))


@bp.post("/homes/<int:home_id>/<action>")
def change_home(home_id, action):
    need_user()
    if home_id not in [h["id"] for h in g.homes]:
        abort(404)
    if action == "open":
        session["home_id"] = home_id
        return redirect(url_for("pages.this_month"))
    g.store.use_home(home_id)
    if action == "rename":
        g.store.rename_home(clean_name(request.form.get("name"), "The name"))
        flash("Name changed.")
    elif action == "delete":
        if len(g.homes) == 1:
            raise ValueError("You need at least one home. Add another before deleting this one.")
        g.store.delete_home()
        flash("Home deleted, with its bills and readings.")
    else:
        abort(404)
    return redirect(url_for("accounts.homes"))
