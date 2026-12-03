"""Prego Cafe - mobile-first order taking web app."""
import os
import secrets
import sqlite3
from datetime import date, timedelta
from functools import wraps

from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "prego.db")
KEY_PATH = os.path.join(DATA_DIR, "secret.key")
os.makedirs(DATA_DIR, exist_ok=True)


def load_secret_key():
    """Persist the key so sessions survive restarts."""
    if not os.path.exists(KEY_PATH):
        with open(KEY_PATH, "w") as f:
            f.write(secrets.token_hex(32))
        os.chmod(KEY_PATH, 0o600)
    with open(KEY_PATH) as f:
        return f.read().strip()


app = Flask(__name__)
app.secret_key = load_secret_key()
app.permanent_session_lifetime = timedelta(hours=2)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    name TEXT NOT NULL,
    mobile TEXT NOT NULL,
    is_admin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    items TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'new',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- Owner mobile numbers that receive an SMS when a new order is submitted.
CREATE TABLE IF NOT EXISTS owner_numbers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    label TEXT,
    mobile TEXT NOT NULL UNIQUE,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    with sqlite3.connect(DB_PATH) as db:
        db.executescript(SCHEMA)


def login_required(view):
    @wraps(view)
    def wrapped(*a, **kw):
        if not g.user:
            return redirect(url_for("login"))
        return view(*a, **kw)
    return wrapped


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*a, **kw):
        if not g.user["is_admin"]:
            abort(403)
        return view(*a, **kw)
    return wrapped


@app.before_request
def load_user():
    g.user = None
    uid = session.get("user_id")
    if uid:
        g.user = get_db().execute(
            "SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
        if g.user is None:
            session.clear()


def ordinal(n):
    return "%d%s" % (n, "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


@app.context_processor
def inject_today():
    d = date.today()
    return {"today": f"{d:%A} {ordinal(d.day)} of {d:%B %Y}"}


@app.context_processor
def inject_alert_state():
    if g.get("user") and g.user["is_admin"]:
        row = get_db().execute("SELECT COALESCE(MAX(id), 0) FROM orders").fetchone()
        return {"latest_order_id": row[0]}
    return {}


@app.after_request
def no_cache(resp):
    if g.get("user"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


# ---------- auth ----------
@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("home"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute(
            "SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session.permanent = True
            session["user_id"] = user["id"]
            return redirect(url_for("home"))
        flash("Invalid username or password.", "error")
    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("home"))
    form = {}
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip()
                for k in ("username", "name", "mobile")}
        password = request.form.get("password", "")
        errors = []
        if not form["username"]:
            errors.append("Username is required.")
        if len(password) < 6:
            errors.append("Password must be at least 6 characters.")
        if not form["name"]:
            errors.append("Name is required.")
        digits = "".join(c for c in form["mobile"] if c.isdigit())
        if len(digits) < 8:
            errors.append("Please enter a valid mobile number.")
        if not errors:
            try:
                db = get_db()
                # Nobody is admin by default; promote with scripts/make_admin.sh
                is_admin = 0
                db.execute(
                    "INSERT INTO users (username, password_hash, name, mobile,"
                    " is_admin) VALUES (?, ?, ?, ?, ?)",
                    (form["username"], generate_password_hash(password, method="pbkdf2:sha256:600000"),
                     form["name"], form["mobile"], is_admin))
                db.commit()
                flash("Registration successful. Please sign in.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                errors.append("That username is already taken.")
        for e in errors:
            flash(e, "error")
    return render_template("register.html", form=form)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------- pages ----------
@app.route("/")
def index():
    return redirect(url_for("home" if g.user else "login"))


@app.route("/home")
@login_required
def home():
    return render_template("home.html", active="home")


@app.route("/place-order")
@login_required
def place_order():
    return render_template("place_order.html", active="place_order")


@app.route("/orders")
@login_required
def view_orders():
    return render_template("view_orders.html", active="orders")


@app.route("/admin")
@admin_required
def admin():
    return render_template("admin.html", active="admin")


@app.route("/admin/api/new-orders")
@admin_required
def api_new_orders():
    """Polled by admin browsers every 15s for orders newer than ?since=<id>."""
    since = request.args.get("since", 0, type=int)
    rows = get_db().execute(
        "SELECT o.id, o.items, o.created_at, u.name, u.mobile FROM orders o "
        "JOIN users u ON u.id = o.user_id WHERE o.id > ? ORDER BY o.id",
        (since,)).fetchall()
    orders = [dict(r) for r in rows]
    latest = orders[-1]["id"] if orders else since
    return {"orders": orders, "latest": latest}


@app.route("/analytics")
@login_required
def analytics():
    return render_template("analytics.html", active="analytics")


@app.errorhandler(403)
def forbidden(_e):
    return render_template("error.html", message="Admins only."), 403


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8006)), debug=True)
