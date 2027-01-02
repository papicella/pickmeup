"""Prego Cafe - mobile-first order taking web app."""
import base64
import calendar
import ipaddress
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import closing, nullcontext
from functools import lru_cache
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from functools import wraps

from cryptography.hazmat.primitives import serialization
from flask import (Flask, abort, flash, g, has_request_context, redirect, render_template,
                   request, send_from_directory, session, url_for)
from py_vapid import Vapid
from pywebpush import WebPushException, webpush
import menu
import loyalty
import menu_loader
import prices
import trial
import segno
from flask.sessions import SecureCookieSessionInterface
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("PREGO_DATA_DIR") or os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "prego.db")
KEY_PATH = os.path.join(DATA_DIR, "secret.key")
os.makedirs(DATA_DIR, exist_ok=True)

# ---------------------------------------------------------------------------
# Which shop this is. Everything shop-specific that is not code (name, logo, welcome text, footer) lives in
# shops/<SHOP>.json, and the shop's images in static/<static_dir>/. A new shop = a new settings file, a new
# image folder and SHOP=<name> when deploying; no code changes.
# ---------------------------------------------------------------------------
SHOP = os.environ.get("SHOP", "pregocafe").strip()


WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def load_reminder_settings(path, r):
    """Optional "reminders" block in the shop file: {"time": "08:00", "days": ["Mon", ...]} (the shop's local time)."""
    r = r if isinstance(r, dict) else {}
    t = r.get("time", "08:00")
    if not isinstance(t, str) or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t):
        raise SystemExit(f"{path}: reminders.time must look like 08:00 (24-hour clock, the shop's local time)")
    days = r.get("days", ["Mon", "Tue", "Wed", "Thu", "Fri"])
    if not isinstance(days, list) or not days or any(d not in WEEKDAYS for d in days):
        raise SystemExit(f"{path}: reminders.days must be a list of {', '.join(WEEKDAYS)}")
    idx = sorted({WEEKDAYS.index(d) for d in days})
    hh, mm = int(t[:2]), int(t[3:])
    if idx == [0, 1, 2, 3, 4]:
        text = "on weekdays"
    elif len(idx) == 7:
        text = "every day"
    else:
        text = "on " + ", ".join(WEEKDAY_NAMES[i] + "s" for i in idx)
    return {"time": t, "hour": hh, "minute": mm, "weekdays": idx, "days_text": text,
            "time_text": f"{hh % 12 or 12}:{mm:02d} {'am' if hh < 12 else 'pm'}"}


def clock_text(h, m):
    return f"{h % 12 or 12}:{m:02d} {'am' if h < 12 else 'pm'}"


def load_hours_settings(path, h):
    """Optional "hours" block: {"open": "04:30", "close": "16:30", "days": [...]} (the shop's local time).
    Leave it out and the shop can take orders at any time. Customers cannot order outside the hours (staff can)."""
    if h is None:
        return None
    if not isinstance(h, dict):
        raise SystemExit(f"{path}: hours must be like {{\"open\": \"04:30\", \"close\": \"16:30\"}}")
    out = {}
    for k in ("open", "close"):
        v = h.get(k)
        if not isinstance(v, str) or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v):
            raise SystemExit(f"{path}: hours.{k} must look like 04:30 (24-hour clock, the shop's local time)")
        out[k + "_min"] = int(v[:2]) * 60 + int(v[3:])
    if out["open_min"] >= out["close_min"]:
        raise SystemExit(f"{path}: hours.open must be earlier than hours.close (same day)")
    days = h.get("days", WEEKDAYS)
    if not isinstance(days, list) or not days or any(d not in WEEKDAYS for d in days):
        raise SystemExit(f"{path}: hours.days must be a list of {', '.join(WEEKDAYS)}")
    out["weekdays"] = sorted({WEEKDAYS.index(d) for d in days})
    text = f"{clock_text(*divmod(out['open_min'], 60))} to {clock_text(*divmod(out['close_min'], 60))}"
    if len(out["weekdays"]) < 7:
        text += " on " + ", ".join(WEEKDAY_NAMES[i] + "s" for i in out["weekdays"])
    out["text"] = text
    return out


# Looks a shop can choose with "theme" in shops/<shop>.json. Each name needs static/themes/<name>.css (the colours).
# "lightcoffee" is the original look. Every shop must name its theme (a missing "theme" stops the app at start). To add a theme: copy
# static/themes/lightcoffee.css, change the colours, and add a line here (the phone's top-bar colour, a label and three
# swatch colours). The Settings > Look picker builds itself from this list, so nothing else needs to change.
THEMES = {
    # browser_color: the phone's top bar. label/swatches: what the owner sees in Settings > Look (top bar, buttons, page).
    "lightcoffee": {"browser_color": "#3b2a20", "label": "Light coffee", "swatches": ["#3b2a20", "#8b5e3c", "#e9ddcc"]},
    "sage":        {"browser_color": "#233a2c", "label": "Sage",         "swatches": ["#233a2c", "#4d7358", "#e8eee4"]},
    "midnight":    {"browser_color": "#1d2a44", "label": "Midnight",     "swatches": ["#1d2a44", "#3f5b8c", "#e6eaf2"]},
    "teal":        {"browser_color": "#12403f", "label": "Teal",         "swatches": ["#12403f", "#1f7a78", "#e4efee"]},
    "gunmetal":    {"browser_color": "#2a3036", "label": "Gunmetal",     "swatches": ["#2a3036", "#55636f", "#e7eaec"]},
    "plum":        {"browser_color": "#2e1f3d", "label": "Plum",         "swatches": ["#2e1f3d", "#6b4a8a", "#ece7f0"]},
    "ocean":       {"browser_color": "#123c63", "label": "Ocean",        "swatches": ["#123c63", "#1f6aa5", "#e3eef7"]},
    "darkroast":   {"browser_color": "#1e1410", "label": "Dark roast",   "swatches": ["#1e1410", "#a3622f", "#e6dcd2"]},
    "royal":       {"browser_color": "#120a70", "label": "Royal blue",   "swatches": ["#120a70", "#17099a", "#e3e0fa"]},
    "ruby":        {"browser_color": "#4a0c12", "label": "Ruby red",     "swatches": ["#4a0c12", "#a3151f", "#f8eaeb"]},
    "terracotta":  {"browser_color": "#43210f", "label": "Terracotta",   "swatches": ["#43210f", "#b5502f", "#f6e9df"]},
    "forest":      {"browser_color": "#10301c", "label": "Forest",       "swatches": ["#10301c", "#1f6035", "#e6efe7"]},
    "charcoal":    {"browser_color": "#1b1b1f", "label": "Charcoal and gold", "swatches": ["#1b1b1f", "#d9a62e", "#ececee"]},
    "deepmidnight": {"browser_color": "#0a1429", "label": "Deep midnight", "swatches": ["#0a1429", "#2b4a85", "#e1e7f3"]},
    "black":       {"browser_color": "#050506", "label": "Black",        "swatches": ["#050506", "#ffb020", "#e8e8ea"]},
    "tangerine":   {"browser_color": "#4a1d07", "label": "Tangerine",    "swatches": ["#4a1d07", "#c2410c", "#fbeee2"]},
}


def load_shop(name):
    """Read and check shops/<name>.json; stop with a clear message if it is wrong (never run as the wrong shop)."""
    if not re.fullmatch(r"[a-z0-9_-]{1,40}", name):
        raise SystemExit(f"SHOP={name!r} is not a valid shop name (lower-case letters, numbers, - and _ only).")
    path = os.path.join(BASE_DIR, "shops", f"{name}.json")
    try:
        with open(path, encoding="utf-8") as f:
            s = json.load(f)
    except FileNotFoundError:
        raise SystemExit(f"No settings file for shop {name!r}: expected {path}")
    except ValueError as e:
        raise SystemExit(f"The settings file {path} is not valid JSON: {e}")
    missing = [k for k in ("name", "short_name", "full_name", "description", "static_dir", "logo", "theme", "welcome", "footer") if k not in s]
    for k, parts in (("welcome", ("greeting", "title", "question")), ("footer", ("address_lines", "phone"))):
        missing += [f"{k}.{p}" for p in parts if p not in (s.get(k) or {})]
    if missing:
        raise SystemExit(f"The settings file {path} is missing: {', '.join(missing)}")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", s["static_dir"]) or not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", s["logo"]):
        raise SystemExit(f"{path}: static_dir / logo may only use letters, numbers, . - and _")
    if not os.path.isfile(os.path.join(BASE_DIR, "static", s["static_dir"], s["logo"])):
        raise SystemExit(f"{path}: the logo static/{s['static_dir']}/{s['logo']} does not exist")
    for icon in ("icon-192.png", "icon-512.png", "apple-touch-icon.png"):    # the Home Screen / notification icons
        if not os.path.isfile(os.path.join(BASE_DIR, "static", s["static_dir"], "icons", icon)):
            raise SystemExit(f"{path}: the icon static/{s['static_dir']}/icons/{icon} does not exist")
    theme = str(s["theme"]).strip()
    if theme not in THEMES or not os.path.isfile(os.path.join(BASE_DIR, "static", "themes", f"{theme}.css")):
        raise SystemExit(f"{path}: theme must be one of {', '.join(sorted(THEMES))}, not {theme!r}")
    s["theme"] = theme
    s["theme_color"] = THEMES[theme]["browser_color"]        # the phone's address-bar / app-switcher colour
    tz_name = str(s.get("timezone") or "Australia/Melbourne").strip()      # the shop's own clock; a missing one means Melbourne
    try:
        ZoneInfo(tz_name)
    except Exception:
        raise SystemExit(f"{path}: timezone must be a time zone name such as Australia/Melbourne, Australia/Sydney, "
                         f"Australia/Brisbane, Australia/Adelaide, Australia/Perth, Australia/Darwin or Australia/Hobart, not {tz_name!r}")
    s["timezone"] = tz_name
    s["reminders"] = load_reminder_settings(path, s.get("reminders"))
    s["hours"] = load_hours_settings(path, s.get("hours"))
    s["icons_dir"] = f"{s['static_dir']}/icons"
    s["logo_file"] = f"{s['static_dir']}/{s['logo']}"                         # as url_for('static', filename=...) wants it
    s["footer"]["phone_tel"] = re.sub(r"[^+\d]", "", s["footer"]["phone"])   # +61456444211 for the tap-to-call link
    # the plan decides which paid features the cafe has. "standard" unless the owner says "plus" here or with the
    # PLAN setting when deploying (each cafe is its own deploy, so the owner controls it).
    plan = str(os.environ.get("PLAN") or s.get("plan") or "standard").strip().lower()
    if plan not in ("standard", "plus"):
        raise SystemExit(f"{path}: plan must be 'standard' or 'plus', not {plan!r}")
    s["plan"] = plan
    # free trial: last free day, or blank. TRIAL_ENDS (set at deploy) wins over the shop file. See trial.py.
    s["trial_ends"] = trial.parse(os.environ.get("TRIAL_ENDS") or s.get("trial_ends"), f"{path}: trial_ends")
    s["key"] = name
    return s


SHOP_SETTINGS = load_shop(SHOP)
if SHOP_SETTINGS.get("trial_ends"):
    print(f"[prego] free trial: {SHOP_SETTINGS['trial_ends']} is the last free day ({trial.status(SHOP_SETTINGS)['state']})", flush=True)


def load_secret_key():
    """Session signing key. In the cloud it comes from the SECRET_KEY environment variable
    (Secret Manager); locally it is generated once and saved so sessions survive restarts."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    if not os.path.exists(KEY_PATH):
        with open(KEY_PATH, "w") as f:
            f.write(secrets.token_hex(32))
        os.chmod(KEY_PATH, 0o600)
    with open(KEY_PATH) as f:
        return f.read().strip()


app = Flask(__name__)
# Behind Cloud Run's proxy: use the real https address and host when building links (e.g. the QR code)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.secret_key = load_secret_key()
# How long someone stays signed in after their last visit to the app. Staff keep a shop phone signed in for a week, so it
# is not asking them to sign in again after a quiet spell. A customer who leaves "Keep me signed in on this phone" ticked
# (the default, and what registering does) stays signed in for 30 days after their last visit, so a regular is not typing a
# password every morning; one who unticks it (a borrowed or shared phone) is signed out after 2 hours. Flask checks a
# session cookie's age against one app-wide number, so that is set to the longest, and each person's own limit is applied
# below (the cookie expiry in the interface, and an idle check in load_user, because a cookie can be replayed after the
# browser forgets it).
STAFF_SESSION = timedelta(days=7)
CUSTOMER_SESSION = timedelta(hours=2)
CUSTOMER_KEEP_SESSION = timedelta(days=30)
app.permanent_session_lifetime = max(STAFF_SESSION, CUSTOMER_KEEP_SESSION)


class ShopSessions(SecureCookieSessionInterface):
    def get_expiration_time(self, app, session):
        if session.permanent:
            return datetime.now(timezone.utc) + (STAFF_SESSION if session.get("adm") else
                                                 CUSTOMER_KEEP_SESSION if session.get("keep") else CUSTOMER_SESSION)
        return None


app.session_interface = ShopSessions()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1")   # on when served over HTTPS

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
-- A customer's saved ("favourite") orders. items_json holds the same item fields an order
-- uses (ids only), so names always come from the live menu and are re-checked on use.
CREATE TABLE IF NOT EXISTS favorites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    name TEXT NOT NULL COLLATE NOCASE,
    items_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (user_id, name)
);
-- Small on/off switches and messages set by the owner (e.g. ordering_paused).
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
-- Pictures the owner uploads (so far only the Home page photo, name 'home'). Kept in the shop's own database so Litestream backs them up with everything else.
CREATE TABLE IF NOT EXISTS shop_images (
    name TEXT PRIMARY KEY,
    mime TEXT NOT NULL,
    data BLOB NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- "Sold out today": an admin marks a drink or food item sold out; the row carries the local date it was set, so it stops counting at midnight by itself.
CREATE TABLE IF NOT EXISTS sold_out (
    kind TEXT NOT NULL,              -- 'drink' or 'food'
    item_id INTEGER NOT NULL,
    day TEXT NOT NULL,               -- local date (the shop's clock) it was marked, e.g. 2026-12-31
    PRIMARY KEY (kind, item_id)
);
-- Suggestion Box: short ideas from customers; only admins can mark one implemented or rejected (status).
CREATE TABLE IF NOT EXISTS suggestions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',   -- pending | implemented | rejected
    decided_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_suggestions_created ON suggestions (created_at);
-- Admin phones that get a push notification (even when locked) when an order comes in.
CREATE TABLE IF NOT EXISTS push_subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    endpoint TEXT NOT NULL UNIQUE,
    p256dh TEXT NOT NULL,
    auth TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- Failed sign-in / password attempts, so guessing a password can be slowed down (see throttle_* below).
CREATE TABLE IF NOT EXISTS login_failures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scope TEXT NOT NULL,            -- 'login:<ip>|<username>', 'ip:<ip>' or 'pw:<user id>'
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_login_failures ON login_failures (scope, created_at);
-- Fast lookup of one customer's orders, newest first (View Orders)
CREATE INDEX IF NOT EXISTS idx_orders_user ON orders (user_id, created_at);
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
        db.executescript(menu.MENU_SCHEMA)
        menu.migrate_menu(db)
        menu.food_price_optional(db)
        menu.add_sections(db)
        menu.seed_menu(db)
        menu.add_iced_drinks(db)
        menu.add_extra_shot(db)
        menu.add_weak(db)
        menu.set_default_size_small(db)
        menu.fix_magic_spelling(db)
        menu.add_piccolo(db)
        menu.iced_medium_large_only(db)
        if "line_cents" not in {r[1] for r in db.execute("PRAGMA table_info(order_items)")}:
            db.execute("ALTER TABLE order_items ADD COLUMN line_cents INTEGER")   # price saved with the line (NULL = none saved)
        if "food_id" not in {r[1] for r in db.execute("PRAGMA table_info(order_items)")}:
            db.execute("ALTER TABLE order_items ADD COLUMN food_id INTEGER REFERENCES food_items(id)")   # set on a food line (no product, no size)
        cols = {r[1] for r in db.execute("PRAGMA table_info(orders)")}
        if "completed_at" not in cols:
            db.execute("ALTER TABLE orders ADD COLUMN completed_at TEXT")
        if "repeat_alerts" not in cols:     # how many "still waiting" re-alerts have gone to the staff phones for this order
            db.execute("ALTER TABLE orders ADD COLUMN repeat_alerts INTEGER NOT NULL DEFAULT 0")
        ucols = {r[1] for r in db.execute("PRAGMA table_info(users)")}
        if "alerts_enabled" not in ucols:   # order alerts default ON for every account
            db.execute("ALTER TABLE users ADD COLUMN alerts_enabled INTEGER NOT NULL DEFAULT 1")
        if "must_change_password" not in ucols:   # set when staff reset a password: the customer must pick their own
            db.execute("ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0")
        if "pw_version" not in ucols:             # bumped on every password change/reset; signs out other devices
            db.execute("ALTER TABLE users ADD COLUMN pw_version INTEGER NOT NULL DEFAULT 0")
        if "reminder_on" not in ucols:            # customer morning reminder: OFF until the customer turns it on
            db.execute("ALTER TABLE users ADD COLUMN reminder_on INTEGER NOT NULL DEFAULT 0")
        if "ready_push_on" not in ucols:          # "your order is ready" phone notification: OFF until the customer turns it on
            db.execute("ALTER TABLE users ADD COLUMN ready_push_on INTEGER NOT NULL DEFAULT 0")
        if "reminder_last" not in ucols:          # the shop's date of the last reminder sent (never twice a day)
            db.execute("ALTER TABLE users ADD COLUMN reminder_last TEXT")
        if "comments" not in cols:   # free-text note the customer adds when ordering
            db.execute("ALTER TABLE orders ADD COLUMN comments TEXT NOT NULL DEFAULT ''")
        if "completed_by" not in cols:
            db.execute("ALTER TABLE orders ADD COLUMN completed_by INTEGER REFERENCES users(id)")
        if "free_drink" not in cols:   # 1 = the customer used a loyalty-card free drink on this order
            db.execute("ALTER TABLE orders ADD COLUMN free_drink INTEGER NOT NULL DEFAULT 0")
        if "pickup_at" not in cols:   # NULL = make it now (always the default); otherwise the UTC time the customer asked to collect it
            db.execute("ALTER TABLE orders ADD COLUMN pickup_at TEXT")
        if "customer_seen" not in cols:   # has the customer been told their order is ready?
            db.execute("ALTER TABLE orders ADD COLUMN customer_seen INTEGER NOT NULL DEFAULT 0")
            db.execute("UPDATE orders SET customer_seen = 1 WHERE status = 'done'")   # old orders: nothing to announce
        if "is_test" not in cols:   # 1 = the owner's "send a test order": removed when it is marked Done, never counted
            db.execute("ALTER TABLE orders ADD COLUMN is_test INTEGER NOT NULL DEFAULT 0")
        fcols = {r[1] for r in db.execute("PRAGMA table_info(favorites)")}
        if "is_usual" not in fcols:   # the one favourite a customer marks as "my usual"
            db.execute("ALTER TABLE favorites ADD COLUMN is_usual INTEGER NOT NULL DEFAULT 0")
        scols = {r[1] for r in db.execute("PRAGMA table_info(suggestions)")}
        if "status" not in scols:   # early version of the table had a simple implemented yes/no
            db.execute("ALTER TABLE suggestions ADD COLUMN status TEXT NOT NULL DEFAULT 'pending'")
            db.execute("ALTER TABLE suggestions ADD COLUMN decided_at TEXT")
            if "implemented" in scols:
                db.execute("UPDATE suggestions SET status='implemented', decided_at=implemented_at WHERE implemented=1")
        # Indexes last: they use columns that the steps above may have just added
        db.executescript("""
            CREATE INDEX IF NOT EXISTS idx_orders_status_completed ON orders (status, completed_at);
            CREATE INDEX IF NOT EXISTS idx_orders_user_status ON orders (user_id, status);   -- makes search counts instant
            CREATE INDEX IF NOT EXISTS idx_items_order ON order_items (order_id);
            CREATE INDEX IF NOT EXISTS idx_extras_item ON order_item_extras (order_item_id);
        """)
        # A brand-new shop can ship its own menu (shops/<shop>.load-menu.json): loaded once, only while it has no orders
        loaded = menu_loader.load_shop_file(db, os.path.join(BASE_DIR, "shops", f"{SHOP}.load-menu.json"))
        if loaded:
            print(f"[prego] menu loaded from shops/{SHOP}.load-menu.json: {loaded['drinks']} drinks, "
                  f"{loaded['sections']} sections", flush=True)


def login_required(view):
    @wraps(view)
    def wrapped(*a, **kw):
        if not g.user:
            if request.path.startswith(("/api/", "/admin/api/")):
                # a background check from a page left open after the session ended: say so plainly, so the
                # page can stop asking (a redirect to the login page just looked like a normal answer)
                log_signed_out(request.path)
                return {"error": "You have been signed out. Please sign in again.", "signed_out": True}, 401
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


def log_signed_out(path):
    """Say WHY a background check was refused (401), so a burst of them in the logs explains itself:
    no-cookie = no session at all (signed out, expired or cleared); user-missing = account deleted;
    password-changed = password reset since this device signed in. Only fires on a refusal, never on normal polling."""
    ua = "".join(ch for ch in request.headers.get("User-Agent", "") if ch.isprintable())[:70]
    print(f"[prego] signed-out poll: reason={getattr(g, 'auth_reason', 'no-cookie')} path={path} ua={ua}", flush=True)


@app.before_request
def load_user():
    g.user = None
    g.auth_reason = "no-cookie"
    uid = session.get("user_id")
    if uid:
        g.user = get_db().execute(
            "SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
        if g.user is None:
            g.auth_reason = "user-missing"
        elif session.get("pwv", 0) != g.user["pw_version"]:
            g.auth_reason = "password-changed"
            g.user = None
        if g.user is not None:
            staff = bool(g.user["is_admin"])
            now = int(time.time())
            limit = CUSTOMER_KEEP_SESSION if session.get("keep") else CUSTOMER_SESSION
            if not staff and now - session.get("ts", now) > limit.total_seconds():
                g.user = None                  # a customer idle past their limit (30 days if they chose to stay signed in, else 2 hours) is signed out; staff get a week
                g.auth_reason = "expired"
            else:
                session["adm"] = staff         # the cookie's expiry follows this
                session["ts"] = now            # last visit
        if g.user is None:
            session.clear()        # deleted account, or the password was changed/reset since this device signed in


@app.before_request
def force_password_change():
    """After a staff reset the customer must choose their own password before using anything else."""
    if not g.user or not g.user["must_change_password"]:
        return None
    if request.endpoint in ("change_password", "logout", "static", "web_manifest", "service_worker"):
        return None
    if request.path.startswith(("/api/", "/admin/api/")):
        return {"error": "Please choose a new password first.", "must_change_password": True}, 403
    flash("Please choose your own new password to carry on.", "error")
    return redirect(url_for("change_password"))


# Database timestamps are stored in UTC; everything shown to people is the shop's local time ("timezone" in the shop file, Melbourne if missing).
LOCAL_TZ = ZoneInfo(SHOP_SETTINGS["timezone"])


def to_local(ts):
    """Convert a stored UTC 'YYYY-MM-DD HH:MM:SS' string to a datetime on the shop's clock."""
    return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S").replace(
        tzinfo=timezone.utc).astimezone(LOCAL_TZ)


def fmt_local(ts, with_date=True):
    d = to_local(ts)
    clock = f"{d.hour % 12 or 12}:{d:%M} {'am' if d.hour < 12 else 'pm'}"
    return f"{d:%A} {ordinal(d.day)} of {d:%B %Y}, {clock}" if with_date else clock


app.jinja_env.filters["localdt"] = fmt_local


def ordinal(n):
    return "%d%s" % (n, "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


# The customer guide is the same for every shop, so its address lives here rather than in a shop file.
CUSTOMER_GUIDE_URL = "https://github.com/papicella/pickmeup/blob/main/docs/pickmeup-customers.md"


def current_theme(db=None):
    """The look in use: the owner's pick in Settings if it is still a real theme, else the one in the shop's settings file."""
    row = (db or get_db()).execute("SELECT value FROM settings WHERE key='theme'").fetchone()
    return row["value"] if row and row["value"] in THEMES else SHOP_SETTINGS["theme"]


@app.context_processor
def inject_shop():
    theme = current_theme()
    return {"shop": SHOP_SETTINGS, "customer_guide_url": CUSTOMER_GUIDE_URL,
            "theme_name": theme, "theme_color": THEMES[theme]["browser_color"], "splash_screens": SPLASH_SCREENS}


@app.context_processor
def inject_loyalty_promo():
    """'Every 10th drink is free' for the sign-in and register pages (only those two, so other pages cost no query)."""
    if request.endpoint in ("login", "register") and not g.get("user"):
        db = get_db()
        return {"loy_promo": loyalty.promo_target(db, SHOP_SETTINGS), "auth_hero": home_photo_version(db)}      # the shop photo, if it has one, tops these two pages
    return {}


@app.context_processor
def inject_trial_notice():
    """The free-trial countdown, for staff only."""
    if not (g.get("user") and g.user["is_admin"]):
        return {}
    return {"trial_notice": trial.staff_notice(SHOP_SETTINGS)}


@app.context_processor
def inject_today():
    d = datetime.now(LOCAL_TZ)
    return {"today": f"{d:%A} {ordinal(d.day)} of {d:%B %Y}"}


# ---------- pause ordering ----------
PAUSE_DEFAULT_MSG = "We’re not taking orders right now. Please check back soon."
PAUSE_MSG_MAX = 140


def _json_schedule():
    """The opening hours in the shop's settings file as seven entries (Monday to Sunday): (open_min, close_min), or None when closed that day.
    None overall means the file has no hours at all (always open)."""
    h = SHOP_SETTINGS.get("hours")
    if not h:
        return None
    return [(h["open_min"], h["close_min"]) if d in h["weekdays"] else None for d in range(7)]


def _clean_schedule(days):
    """A saved schedule if it is seven entries of None or [open_min, close_min] that make sense, else None."""
    if not isinstance(days, list) or len(days) != 7:
        return None
    out = []
    for d in days:
        if d is None:
            out.append(None)
        elif (isinstance(d, (list, tuple)) and len(d) == 2 and all(isinstance(x, int) and not isinstance(x, bool) for x in d)
              and 0 <= d[0] < d[1] <= 1439):
            out.append((d[0], d[1]))
        else:
            return None
    return out


def hours_schedule(db=None):
    """The opening hours in force: seven entries (Monday to Sunday) of (open_min, close_min) or None when closed that day,
    or None overall when the shop takes orders at any time. What the owner saved in Settings > Shop Hours wins; otherwise
    the hours in the shop's settings file are used (so a shop that never opens that page behaves exactly as before)."""
    row = None
    try:
        if db is None and has_request_context():
            db = get_db()
        if db is not None:
            row = db.execute("SELECT value FROM settings WHERE key='shop_hours'").fetchone()
        else:
            with closing(sqlite3.connect(DB_PATH)) as c:
                row = c.execute("SELECT value FROM settings WHERE key='shop_hours'").fetchone()
    except sqlite3.Error:
        row = None
    if row:
        try:
            saved = json.loads(row[0])
        except (TypeError, ValueError):
            saved = None
        if isinstance(saved, dict):
            if saved.get("on") is False:
                return None
            sched = _clean_schedule(saved.get("days"))
            if sched:
                return sched
    return _json_schedule()


SPECIAL_MAX_DAYS_AHEAD = 90      # a one-day change can be set up to this far ahead
SPECIAL_MAX_KEPT = 40


def hours_special(db=None):
    """One-day changes to the opening hours: {"2027-01-01": (open_min, close_min) or None for closed all day}. They beat the
    weekly hours on that date only. A date that has passed is never asked about again, and is dropped the next time hours are saved."""
    row = None
    try:
        if db is None and has_request_context():
            db = get_db()
        if db is not None:
            row = db.execute("SELECT value FROM settings WHERE key='hours_special'").fetchone()
        else:
            with closing(sqlite3.connect(DB_PATH)) as c:
                row = c.execute("SELECT value FROM settings WHERE key='hours_special'").fetchone()
        raw = json.loads(row[0]) if row else {}
    except (sqlite3.Error, TypeError, ValueError):
        return {}
    out = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            try:
                date.fromisoformat(k)
            except (TypeError, ValueError):
                continue
            if v is None:
                out[k] = None
            elif (isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(x, int) and not isinstance(x, bool) for x in v) and 0 <= v[0] < v[1] <= 1439):
                out[k] = (v[0], v[1])
    return out


def day_hours(sched, special, d):
    """The hours for one calendar date: a one-day change if there is one, else that weekday's normal hours. (open_min, close_min), or None when closed.
    A shop with no set hours is open all day apart from any one-day changes."""
    key = d.isoformat()
    if key in special:
        return special[key]
    return sched[d.weekday()] if sched else (0, 1440)


def hours_summary(sched):
    """The hours in words, for example "Mon to Fri 4:30 am to 4:30 pm, Sat and Sun closed". None when there are no set hours."""
    if not sched:
        return None
    parts, i = [], 0
    while i < 7:
        j = i
        while j + 1 < 7 and sched[j + 1] == sched[i]:
            j += 1
        days = WEEKDAYS[i] if i == j else (f"{WEEKDAYS[i]} and {WEEKDAYS[j]}" if j == i + 1 else f"{WEEKDAYS[i]} to {WEEKDAYS[j]}")
        when = "closed" if sched[i] is None else f"{clock_text(*divmod(sched[i][0], 60))} to {clock_text(*divmod(sched[i][1], 60))}"
        parts.append(f"{days} {when}")
        i = j + 1
    return ", ".join(parts)


def shop_closed(now=None):
    """True when the shop's opening hours (Settings > Shop Hours, or the shop's settings file; the shop's local time) say it is closed right now."""
    sched, special = hours_schedule(), hours_special()
    if not sched and not special:
        return False
    now = now or datetime.now(LOCAL_TZ)
    day = day_hours(sched, special, now.date())
    minutes = now.hour * 60 + now.minute
    return not (day and day[0] <= minutes < day[1])


def next_open_phrase(now=None):
    """When the shop next opens, in words: "today at 4:30 am", "tomorrow at 4:30 am", "on Monday at 4:30 am"."""
    sched, special = hours_schedule(), hours_special()
    if not sched and not special:
        return None
    now = now or datetime.now(LOCAL_TZ)
    today = day_hours(sched, special, now.date())
    if today and now.hour * 60 + now.minute < today[0]:
        return f"today at {clock_text(*divmod(today[0], 60))}"
    for d in range(1, 9):
        day = now.date() + timedelta(days=d)
        h = day_hours(sched, special, day)
        if h:
            when = "" if (not sched and h[0] == 0) else f" at {clock_text(*divmod(h[0], 60))}"      # no weekly hours: just "tomorrow"
            return f"tomorrow{when}" if d == 1 else f"on {WEEKDAY_NAMES[day.weekday()]}{when}"
    return None


def hours_note(now=None):
    """The opening-hours line on the Home page (None when the shop has no set hours)."""
    sched, special = hours_schedule(), hours_special()
    if not sched and not special:
        return None
    now = now or datetime.now(LOCAL_TZ)
    today = day_hours(sched, special, now.date())
    if today and not sched and today == (0, 1440):
        return None                                           # no set hours and no change today: nothing to say
    if today:
        if now.hour * 60 + now.minute >= today[1]:
            return None        # closing time has passed: the "We are closed ... we open tomorrow" banner already says it
        return f"Open today {clock_text(*divmod(today[0], 60))} to {clock_text(*divmod(today[1], 60))}"
    nxt = next_open_phrase(now)
    return f"Closed today. We open {nxt}." if nxt else "Closed today."


def get_ordering(db):
    """Can this person order right now? Customers cannot while ordering is paused by staff or outside opening
    hours; staff (admins) always can. 'paused' is the staff switch, 'closed' is the opening hours."""
    rows = dict(db.execute("SELECT key, value FROM settings WHERE key IN ('ordering_paused','pause_message')").fetchall())
    staff = bool(g.user and g.user["is_admin"])
    trial_over = trial.ordering_is_off(SHOP_SETTINGS) and not staff      # free trial ended: customers wait, staff carry on
    paused = rows.get("ordering_paused") == "1" or trial_over
    closed = shop_closed()
    hours = SHOP_SETTINGS.get("hours")
    if trial_over:
        msg = trial.OVER_MESSAGE
    elif paused:
        msg = (rows.get("pause_message") or "").strip() or PAUSE_DEFAULT_MSG
    elif closed:
        msg = f"We\u2019re closed right now. We open {next_open_phrase()}."
    else:
        msg = (rows.get("pause_message") or "").strip() or PAUSE_DEFAULT_MSG
    return {"paused": paused, "closed": closed, "message": msg,
            "blocked": (paused or closed) and not (g.user and g.user["is_admin"]),   # blocked = this person cannot order right now
            "staff": bool(g.user and g.user["is_admin"])}


def shop_status(db):
    """One live line for the customer Home page: whether the shop is taking orders, how many are being made, and the usual wait.
    It only ever counts orders (no names). {"state": "open" | "closed" | "paused", "text": ...}"""
    o = get_ordering(db)
    if o["paused"]:
        return {"state": "paused", "text": "Ordering is paused right now"}
    if o["closed"]:
        nxt = next_open_phrase()
        return {"state": "closed", "text": "Closed right now" + (f" \u00b7 we open {nxt}" if nxt else "")}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    waiting = db.execute("SELECT COUNT(*) FROM orders o WHERE o.status='new' AND (" + start_sql("o") + ") <= ?", (now,)).fetchone()[0]     # booked-for-later orders are not due yet
    parts = ["Open now", "No queue right now" if waiting == 0 else f"{waiting} order{'' if waiting == 1 else 's'} being made"]
    est = estimated_wait_min(db)
    if est:
        parts.append(f"usually ready in about {est} min")
    return {"state": "open", "text": " \u00b7 ".join(parts)}


@app.route("/api/shop-status")
@login_required
def api_shop_status():
    """The Home page status line, refreshed when someone comes back to the app (no timer, so it never keeps the service awake)."""
    return shop_status(get_db())


ORDER_MAX_WAITING = 3     # one customer's orders waiting to be made at once
ORDER_MAX_PER_HOUR = 10   # orders one customer can place in an hour (staff are exempt)


def order_limit_reply(db):
    """Stops one account flooding the cafe with orders. Staff placing orders are not limited."""
    if not g.get("user") or g.user["is_admin"]:
        return None
    waiting = db.execute("SELECT COUNT(*) FROM orders WHERE user_id=? AND status='new'", (g.user["id"],)).fetchone()[0]
    hour = db.execute("SELECT COUNT(*) FROM orders WHERE user_id=? AND created_at >= datetime('now','-1 hour')",
                      (g.user["id"],)).fetchone()[0]
    if waiting >= ORDER_MAX_WAITING:
        return {"error": f"You already have {waiting} orders waiting to be made. Please wait until one is ready, "
                         "or ask at the counter."}, 429
    if hour >= ORDER_MAX_PER_HOUR:
        return {"error": "You have placed a lot of orders in the last hour. Please ask at the counter."}, 429
    return None


def ordering_blocked(db):
    """Call first in every endpoint that places an order: a friendly 'paused' reply, or None to carry on."""
    st = get_ordering(db)
    if st["blocked"]:
        return {"error": st["message"], "paused": st["paused"], "closed": st["closed"], "message": st["message"]}, 503
    return order_limit_reply(db)


@app.context_processor
def inject_ordering():
    if not g.get("user"):
        return {}
    return {"ordering": get_ordering(get_db())}


@app.route("/api/ordering-status")
@login_required
def api_ordering_status():
    return get_ordering(get_db())


@app.route("/admin/api/ordering", methods=["POST"])
@admin_required
def admin_set_ordering():
    data = request.get_json(silent=True) or {}
    msg = " ".join(str(data.get("message") or "").split())[:PAUSE_MSG_MAX]
    db = get_db()
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('ordering_paused', ?)", ("1" if data.get("paused") else "0",))
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('pause_message', ?)", (msg,))
    db.commit()
    return get_ordering(db)


@app.after_request
def no_cache(resp):
    if g.get("user") and request.endpoint not in ("home_photo", "item_photo", "splash"):     # the home photo and launch screens are cached (its address changes whenever it does)
        resp.headers["Cache-Control"] = "no-store"
    # browser safety headers: never shown inside another site's frame, no content-type guessing, HTTPS only
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    resp.headers.setdefault("Content-Security-Policy", "frame-ancestors 'none'; base-uri 'self'")
    if request.is_secure:
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return resp


# ---------- auth ----------
# ---------------------------------------------------------------------------
# Slowing down password guessing, and rules for passwords
# ---------------------------------------------------------------------------
THROTTLE_MINUTES = 15
THROTTLE_LIMITS = {"login": 5, "ip": 20, "pw": 5}     # failed attempts allowed in THROTTLE_MINUTES
THROTTLE_MSG = f"Too many attempts. Please wait {THROTTLE_MINUTES} minutes and try again."


def client_ip():
    return request.remote_addr or "unknown"          # the real visitor address (ProxyFix reads it from Cloud Run)


def throttled(db, *scopes):
    """True if any of these scopes has used up its failed attempts in the last THROTTLE_MINUTES."""
    for sc in scopes:
        limit = THROTTLE_LIMITS[sc.split(":", 1)[0]]
        n = db.execute("SELECT COUNT(*) FROM login_failures WHERE scope=? AND created_at >= datetime('now', ?)",
                       (sc, f"-{THROTTLE_MINUTES} minutes")).fetchone()[0]
        if n >= limit:
            return True
    return False


def note_failure(db, *scopes):
    for sc in scopes:
        db.execute("INSERT INTO login_failures (scope) VALUES (?)", (sc,))
    db.execute("DELETE FROM login_failures WHERE created_at < datetime('now', '-1 day')")   # keep the table tiny
    db.commit()


def clear_failures(db, *scopes):
    for sc in scopes:
        db.execute("DELETE FROM login_failures WHERE scope=?", (sc,))
    db.commit()


PASSWORD_MIN = 8
# the passwords people (and attackers) try first; compared in lower case
COMMON_PASSWORDS = set("""
password password1 password12 password123 password1234 passw0rd p@ssw0rd p@ssword pass1234 passpass
12345678 123456789 1234567890 12341234 11111111 00000000 12121212 87654321 123123123 11223344 1q2w3e4r
qwertyui qwerty123 qwerty12 qwertyuiop qwerty1234 asdfghjk asdf1234 zxcvbnm1 1qaz2wsx qazwsxedc abcd1234
abc12345 abcdefgh abcd12345 aa123456 a1234567 a12345678 iloveyou iloveyou1 iloveyou2 sunshine monkey123
football baseball princess dragon123 master123 letmein1 letmein12 letmein123 welcome1 welcome12 welcome123
admin123 admin1234 administrator changeme changeme1 trustno1 superman1 batman123 starwars1 michael1
jennifer1 charlie1 shadow12 football1 baseball1 whatever1 freedom1 secret123 summer2020 summer2021 summer2022
summer2023 summer2024 summer2025 summer2026 winter2026 spring2026 autumn2026 melbourne melbourne1 australia
australia1 coffee123 coffee1234 coffeecoffee espresso1 latte123 barista1 prego123 prego1234 pregocafe pregocafe1
pregoespresso prego2026 pregocoffee
""".split())


def password_problem(password, username=""):
    """None if the password is acceptable for a new password, else a message for the customer."""
    if len(password) < PASSWORD_MIN:
        return f"Password must be at least {PASSWORD_MIN} characters."
    low = password.lower()
    if low in COMMON_PASSWORDS or len(set(low)) == 1:
        return "That password is too easy to guess. Please choose a different one."
    if username and low == username.lower():
        return "Your password can not be the same as your username."
    return None


def landing_page(user):
    """Where someone goes after signing in: admins to the Admin page, customers to Home."""
    return url_for("admin") if user["is_admin"] else url_for("home")


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(landing_page(g.user))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        db = get_db()
        ip = client_ip()
        who = f"login:{ip}|{username.lower()}"        # one visitor guessing one account
        anywho = f"ip:{ip}"                            # one visitor trying many accounts
        if throttled(db, who, anywho):                 # checked first, so guessing costs the attacker and not us
            flash(THROTTLE_MSG, "error")
            return render_template("login.html"), 429
        user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            clear_failures(db, who)
            session.clear()
            session.permanent = True
            session["user_id"] = user["id"]
            session["pwv"] = user["pw_version"]
            session["adm"] = bool(user["is_admin"])      # sets how long this sign-in lasts (a week for staff)
            session["keep"] = request.form.get("keep") == "1"      # the "Keep me signed in on this phone" box: 30 days for a customer instead of 2 hours
            log_activity("login", user["username"])
            return redirect(landing_page(user))
        # only a real account name is logged; whatever was typed for an unknown one could be anything
        log_activity("login failed", user["username"] if user else "(unknown)")
        note_failure(db, who, anywho)
        flash("Invalid username or password.", "error")
    return render_template("login.html")


@app.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    """A signed-in customer (or admin) changes their own password: must give the old one, and the new one must differ."""
    if request.method == "POST":
        old = request.form.get("old_password", "")
        new = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")
        db = get_db()
        row = db.execute("SELECT password_hash FROM users WHERE id=?", (g.user["id"],)).fetchone()
        pwscope = f"pw:{g.user['id']}"
        if throttled(db, pwscope):
            flash(THROTTLE_MSG, "error")
        elif not check_password_hash(row["password_hash"], old):
            note_failure(db, pwscope)
            flash("Your current password is not right.", "error")
        elif password_problem(new, g.user["username"]):
            flash(password_problem(new, g.user["username"]).replace("Password must", "Your new password must"), "error")
        elif new == old:
            flash("Your new password must be different from your current password.", "error")
        elif new != confirm:
            flash("The two new passwords do not match.", "error")
        else:
            version = g.user["pw_version"] + 1
            db.execute("UPDATE users SET password_hash=?, must_change_password=0, pw_version=? WHERE id=?",
                       (generate_password_hash(new, method="pbkdf2:sha256:600000"), version, g.user["id"]))
            db.commit()
            clear_failures(db, pwscope)
            session["pwv"] = version      # this device stays signed in; any other device is signed out
            flash("Your password has been changed.", "success")
            return redirect(url_for("change_password"))
    return render_template("change_password.html", active="password")


USERNAME_RE = re.compile(r"[A-Za-z0-9._-]{3,30}")
TAKEN_MSG = "That username is already taken - please pick a different one."


def username_problem(db, username):
    """None if this username can be used for a new account, otherwise a message for the customer."""
    if not username:
        return "Please choose a username."
    if not USERNAME_RE.fullmatch(username):
        return "Usernames are 3 to 30 characters: letters, numbers, dots, dashes or underscores (no spaces)."
    if db.execute("SELECT 1 FROM users WHERE username = ? COLLATE NOCASE", (username,)).fetchone():
        return TAKEN_MSG
    return None


MOBILE_MSG = "Please enter an Australian mobile number, like 0412 345 678."


def clean_mobile(raw):
    """(mobile saved as '04XX XXX XXX', None) or (None, message).
    Accepts Australian mobiles only: 04.. or +61 4.. (spaces, dashes and brackets are fine)."""
    raw = " ".join((raw or "").split())
    if not raw:
        return None, "Please enter your mobile number."
    if not re.fullmatch(r"\+?[0-9 ()-]+", raw):
        return None, MOBILE_MSG
    digits = re.sub(r"[\s()\-]", "", raw)
    if digits.startswith("+61"):                       # +61 412 345 678  or  +61 0412 345 678
        digits = "0" + digits[3:].lstrip("0")
    elif digits.startswith("61") and len(digits) == 11:  # 61412345678
        digits = "0" + digits[2:]
    if not re.fullmatch(r"04\d{8}", digits):
        return None, MOBILE_MSG
    return f"{digits[:4]} {digits[4:7]} {digits[7:]}", None


def optional_mobile(raw):
    """Sign-up mobile is optional: blank is fine and is saved as "" (the column stays NOT NULL, so no table change).
    If a number is typed it must still be a proper Australian mobile."""
    if not " ".join((raw or "").split()):
        return "", None
    return clean_mobile(raw)


@app.route("/api/username-available")
def api_username_available():
    """Used by the register page to tell people straight away if a username is taken."""
    username = (request.args.get("username") or "").strip()
    problem = username_problem(get_db(), username)
    return {"available": problem is None, "message": problem or "That username is available."}


@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("home"))
    form = {}
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip()
                for k in ("username", "name", "mobile")}
        form["name"] = " ".join(form["name"].split())      # tidy stray spaces
        password = request.form.get("password", "")
        errors = []
        db = get_db()
        problem = username_problem(db, form["username"])
        if problem:
            errors.append(problem)
        pw_problem = password_problem(password, form["username"])
        if pw_problem:
            errors.append(pw_problem)
        if not form["name"]:
            errors.append("Please enter your name.")
        mobile, mobile_problem = optional_mobile(form["mobile"])
        if mobile_problem:
            errors.append(mobile_problem)
        form["mobile"] = mobile or form["mobile"]
        if not errors:
            try:
                # Nobody is admin by default; promote with scripts/make_admin.sh
                is_admin = 0
                db.execute(
                    "INSERT INTO users (username, password_hash, name, mobile,"
                    " is_admin) VALUES (?, ?, ?, ?, ?)",
                    (form["username"], generate_password_hash(password, method="pbkdf2:sha256:600000"),
                     form["name"], mobile, is_admin))
                db.commit()
                log_activity("registered", form["username"])
                # sign them straight in: they are standing at the counter wanting a coffee, not retyping a password
                new = db.execute("SELECT id, pw_version FROM users WHERE username = ?", (form["username"],)).fetchone()
                session.clear()
                session.permanent = True
                session["user_id"] = new["id"]
                session["pwv"] = new["pw_version"]
                session["keep"] = True          # registering at the counter on their own phone: stay signed in (Logout is always one tap away)
                return redirect(url_for("home"))
            except sqlite3.IntegrityError:      # someone took it in the last second
                errors.append(TAKEN_MSG)
        for e in errors:
            flash(e, "error")
    return render_template("register.html", form=form)


@app.route("/logout", methods=["POST"])
def logout():
    if g.user:
        log_activity("logout", g.user["username"])
    session.clear()
    return redirect(url_for("login"))


# ---------- estimated wait ("usually ready in about N min") ----------
WAIT_ESTIMATE_DAYS = 30            # look at orders finished in the last month
WAIT_ESTIMATE_MIN_ORDERS = 5       # fewer than this and no estimate is shown (a guess from two orders would mislead)
WAIT_ESTIMATE_MAX_MINUTES = 60     # a wait longer than this was most likely a forgotten order, so it is left out
WAIT_ESTIMATE_SHOW_MAX = 45        # if the usual wait is longer than this, say nothing rather than put off customers on a shaky number


# ---------------------------------------------------------------------------
# Pickup time. Always optional and OFF until an admin switches it on (Settings > Shop Hours). An order with no pickup time is
# "make it now", exactly as before. A booked order is for later today only, and staff start it PICKUP_PREP_LEAD_MIN before.
# ---------------------------------------------------------------------------
PICKUP_PREP_LEAD_MIN = 10      # staff start a booked order this long before its pickup time (its "start by" time)
PICKUP_MENU_MIN_AHEAD = 10     # the order page offers times from this far ahead
PICKUP_MIN_AHEAD_MIN = 5       # the server needs at least this much notice when the order arrives (a little slack for slow phones)
PICKUP_MAX_AHEAD_MIN = 180     # and no more than this far ahead
PICKUP_STEP_MIN = 5            # times are offered every 5 minutes
# A pickup time is a 5-minute slot. The owner sets how many booked orders one slot may hold (Settings > Shop Hours, only once pickup
# times are on); a full slot shows as Full and the server refuses it. Staff can still book a full slot. "As soon as possible" orders never count.
PICKUP_SLOT_CAP_DEFAULT, PICKUP_SLOT_CAP_MAX = 30, 99
PICKUP_LOCK = threading.Lock()   # "is that slot full?" and saving the order happen together (one worker, several threads)
# SQL for an order's "start by" time (UTC text, comparable): the placed time, or the pickup time less the lead when it is booked
START_SQL = ("CASE WHEN {a}.pickup_at IS NOT NULL AND {a}.pickup_at > datetime({a}.created_at, '+%d minutes') "
             "THEN datetime({a}.pickup_at, '-%d minutes') ELSE {a}.created_at END" % (PICKUP_PREP_LEAD_MIN, PICKUP_PREP_LEAD_MIN))


def start_sql(alias="o"):
    return START_SQL.format(a=alias)


def pickup_enabled(db):
    row = db.execute("SELECT value FROM settings WHERE key='pickup_times'").fetchone()
    return bool(row) and row["value"] == "1"


def order_start_utc(created_at, pickup_at):
    """When staff should start this order (UTC 'YYYY-MM-DD HH:MM:SS'): when it was placed, or shortly before a booked pickup time."""
    if pickup_at:
        fmt = "%Y-%m-%d %H:%M:%S"
        start = datetime.strptime(pickup_at, fmt) - timedelta(minutes=PICKUP_PREP_LEAD_MIN)
        if start > datetime.strptime(created_at, fmt):
            return start.strftime(fmt)
    return created_at


def pickup_fields(r):
    """What the order lists need to show a booked order: its pickup time in words (None when it is make-it-now) and the start-by time."""
    p = r["pickup_at"]
    start = order_start_utc(r["created_at"], p)
    return {"pickup_at": fmt_local(p, with_date=False) if p else None,
            "start_at": fmt_local(start, with_date=False) if p else None,        # "5:30 pm": when staff should start a booked order
            "start_utc": start.replace(" ", "T") + "Z"}


def orders_ahead(db, r):
    """How many pending orders will be made before this make-it-now order: earlier ones whose start-by time has come.
    None for a booked order (the customer is told its pickup time instead)."""
    if r["pickup_at"]:
        return None
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    return db.execute("SELECT COUNT(*) FROM orders o WHERE o.status='new' AND o.id < ? AND (" + start_sql("o") + ") <= ?",
                      (r["id"], now)).fetchone()[0]


def pickup_slot_cap(db):
    """How many booked orders one pickup slot may hold (the owner's number, or 30)."""
    row = db.execute("SELECT value FROM settings WHERE key='pickup_slot_cap'").fetchone()
    try:
        n = int(row["value"]) if row else PICKUP_SLOT_CAP_DEFAULT
    except (TypeError, ValueError):
        n = PICKUP_SLOT_CAP_DEFAULT
    return n if 1 <= n <= PICKUP_SLOT_CAP_MAX else PICKUP_SLOT_CAP_DEFAULT


def _utc_text(local_dt):
    return local_dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def slot_booked(db, local_dt):
    """Orders already booked for the 5-minute slot this shop-time falls in."""
    a = local_dt.replace(minute=local_dt.minute // PICKUP_STEP_MIN * PICKUP_STEP_MIN, second=0, microsecond=0)
    return db.execute("SELECT COUNT(*) FROM orders WHERE pickup_at >= ? AND pickup_at < ?",
                      (_utc_text(a), _utc_text(a + timedelta(minutes=PICKUP_STEP_MIN)))).fetchone()[0]


def full_slots_today(db, now):
    """Start minute (since midnight, shop time) of every slot that is already full today."""
    cap = pickup_slot_cap(db)
    day0 = now.replace(hour=0, minute=0, second=0, microsecond=0)
    counts = {}
    for r in db.execute("SELECT pickup_at FROM orders WHERE pickup_at >= ? AND pickup_at < ?",
                        (_utc_text(day0), _utc_text(day0 + timedelta(days=1)))):
        lt = to_local(r["pickup_at"])
        k = (lt.hour * 60 + lt.minute) // PICKUP_STEP_MIN * PICKUP_STEP_MIN
        counts[k] = counts.get(k, 0) + 1
    return sorted(k for k, n in counts.items() if n >= cap)


def pickup_menu_config(db, now=None):
    """What the order page needs to offer pickup times: {"on": False}, or the window of today's times it may offer."""
    if not pickup_enabled(db):
        return {"on": False}
    now = now or datetime.now(LOCAL_TZ)
    sched, special = hours_schedule(db), hours_special(db)
    open_min, close_min = 0, 1439
    if sched or special:
        day = day_hours(sched, special, now.date())
        if not day:
            return {"on": False}                       # closed all day today
        open_min, close_min = day[0], min(day[1], 1439)
    return {"on": True, "now_min": now.hour * 60 + now.minute + now.second / 60, "open_min": open_min, "close_min": close_min,
            "min_ahead": PICKUP_MENU_MIN_AHEAD, "max_ahead": PICKUP_MAX_AHEAD_MIN, "step": PICKUP_STEP_MIN,
            "full": full_slots_today(db, now), "cap": pickup_slot_cap(db)}


def parse_pickup(db, raw, now=None, staff=False):
    """(pickup_at_utc or None, error). No pickup time (or "asap") = make it now. A time is "HH:MM" today, on the shop's clock."""
    if raw in (None, "", "asap", False):
        return None, None
    if not pickup_enabled(db):
        return None, "This shop isn't taking pickup times at the moment. Please choose as soon as possible."
    m = re.fullmatch(r"(\d{2}):(\d{2})", raw) if isinstance(raw, str) else None
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None, "That pickup time isn't valid."
    now = now or datetime.now(LOCAL_TZ)
    target = now.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
    ahead = (target - now).total_seconds() / 60
    if ahead < PICKUP_MIN_AHEAD_MIN:
        return None, "That pickup time is too soon or has passed. Please choose a later time, or as soon as possible."
    if ahead > PICKUP_MAX_AHEAD_MIN:
        return None, f"Pickup times can be booked up to {PICKUP_MAX_AHEAD_MIN // 60} hours ahead."
    sched, special = hours_schedule(db), hours_special(db)
    if sched or special:
        day = day_hours(sched, special, now.date())
        tm = target.hour * 60 + target.minute
        if not day or not (day[0] <= tm <= day[1]):
            return None, "We're closed at that time. Please choose a time when we're open."
    if not staff and slot_booked(db, target) >= pickup_slot_cap(db):
        return None, "That pickup time is full. Please choose another time, or as soon as possible."
    return target.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), None


def estimated_wait_min(db, now=None):
    """The shop's usual wait in whole minutes (order placed to staff tapping Ready), or None when there is not enough history.
    It is the middle (median) of recent finished orders, so a few odd ones do not move it. Orders placed at about this time of
    day (within an hour) are used when there are enough of them, because the morning rush is slower than a quiet afternoon."""
    now = now or datetime.now(LOCAL_TZ)
    since = (now.astimezone(timezone.utc) - timedelta(days=WAIT_ESTIMATE_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
    rows = db.execute("SELECT created_at, completed_at FROM orders WHERE status='done' AND completed_at IS NOT NULL AND pickup_at IS NULL AND created_at >= ? "
                      "ORDER BY id DESC LIMIT 300", (since,)).fetchall()
    all_waits, near = [], []
    for r in rows:
        try:
            made = datetime.strptime(r["created_at"], "%Y-%m-%d %H:%M:%S")
            m = (datetime.strptime(r["completed_at"], "%Y-%m-%d %H:%M:%S") - made).total_seconds() / 60
        except (TypeError, ValueError):
            continue
        if not 0 <= m <= WAIT_ESTIMATE_MAX_MINUTES:
            continue
        all_waits.append(m)
        if abs(to_local(r["created_at"]).hour - now.hour) <= 1:
            near.append(m)
    sample = near if len(near) >= WAIT_ESTIMATE_MIN_ORDERS else all_waits
    if len(sample) < WAIT_ESTIMATE_MIN_ORDERS:
        return None
    sample.sort()
    mid = len(sample) // 2
    median = sample[mid] if len(sample) % 2 else (sample[mid - 1] + sample[mid]) / 2
    minutes = max(1, int(median + 0.5))
    return minutes if minutes <= WAIT_ESTIMATE_SHOW_MAX else None


def friendly_greeting(first_name, now=None):
    """"Good morning, Sam" by the shop's local time (4am to noon morning, noon to 5pm afternoon, 5pm to 10pm evening), else "Hi Sam"."""
    h = (now or datetime.now(LOCAL_TZ)).hour
    part = "Good morning" if 4 <= h < 12 else "Good afternoon" if 12 <= h < 17 else "Good evening" if 17 <= h < 22 else "Hi"
    return f"{part}, {first_name}"


STANDARD_GREETING = "Hi {first_name}, welcome to"      # the greeting every shop starts with; a shop that wrote its own keeps it


# ---------- pages ----------
@app.route("/")
def index():
    return redirect(landing_page(g.user) if g.user else url_for("login"))


@app.route("/home")
@login_required
def home():
    db = get_db()
    usual = db.execute("SELECT id, name, items_json FROM favorites WHERE user_id=? AND is_usual=1", (g.user["id"],)).fetchone()
    usual_text = usual_total = ""
    if usual:       # what is in the usual, shown under the button so people see what one tap will order
        lines, err = build_order_lines(db, json.loads(usual["items_json"]))
        if lines and not err and prices.prices_visible(db, SHOP_SETTINGS):
            _cents, total = priced_lines(db, lines)
            usual_total = prices.cents_text(total) if total is not None else ""
        if lines and not err:
            usual_text = "; ".join((f"{l['qty']} \u00d7 " if l["qty"] > 1 else "") + " \u00b7 ".join([l["p"]["name"]] + line_options(l))
                                   for l in lines)
    msg = db.execute("SELECT value FROM settings WHERE key='shop_message'").fetchone()
    # offer the morning reminder only to a customer who has had an order and has a usual to be reminded about
    offer_reminder = bool(usual) and not g.user["is_admin"] and db.execute(
        "SELECT 1 FROM orders WHERE user_id=? AND status='done' LIMIT 1", (g.user["id"],)).fetchone() is not None
    return render_template("home.html", active="home", usual=usual, offer_reminder=offer_reminder, usual_text=usual_text, usual_total=usual_total,
                           hours_line=hours_note(), shop_message=(msg["value"] if msg else ""), pulse=None if g.user["is_admin"] else shop_status(db),
                           loyalty=loyalty.status(db, SHOP_SETTINGS, g.user["id"]), hero=home_photo_version(db),
                           greeting_line=(friendly_greeting(g.user["name"].split()[0]) if SHOP_SETTINGS["welcome"]["greeting"] == STANDARD_GREETING
                                          and not g.user["is_admin"] else
                                          SHOP_SETTINGS["welcome"]["greeting"].replace("{first_name}", g.user["name"].split()[0])))


@app.route("/api/menu")
@login_required
def api_menu():
    db = get_db()
    m = menu.get_menu(db, prices=prices.prices_visible(db, SHOP_SETTINGS), sold_out=sold_out_set(db), photos=item_photo_versions(db))
    m["estimate_min"] = estimated_wait_min(db)      # "usually ready in about N min", or None when there is not enough history
    m["pickup"] = pickup_menu_config(db)            # {"on": False} unless the shop has switched pickup times on
    return m


def sold_out_set(db):
    """What an admin has marked sold out today, as {("drink", id), ("food", id)}. Rows from earlier days no longer count."""
    today = datetime.now(LOCAL_TZ).strftime("%Y-%m-%d")
    return {(r["kind"], r["item_id"]) for r in db.execute("SELECT kind, item_id FROM sold_out WHERE day=?", (today,))}


def menu_snapshot(db):
    """The Menu & Prices data, plus which items are sold out today (so the page can show the button state)."""
    snap = prices.snapshot(db, SHOP_SETTINGS)
    sold = sold_out_set(db)
    for d in snap["drinks"]:
        d["sold_out"] = ("drink", d["id"]) in sold
    for f in snap["food"]:
        f["sold_out"] = ("food", f["id"]) in sold
    for sec in snap["sections"]:
        for f in sec["items"]:
            f["sold_out"] = ("food", f["id"]) in sold
    photos = item_photo_versions(db)          # empty unless the shop has the Plus plan
    for d in snap["drinks"]:
        if ("drink", d["id"]) in photos:
            d["photo"] = photos[("drink", d["id"])]
    for f in snap["food"] + [f for sec in snap["sections"] for f in sec["items"]]:
        if ("food", f["id"]) in photos:
            f["photo"] = photos[("food", f["id"])]
    snap["photo_count"], snap["photo_limit"] = len(photos), ITEM_PHOTO_LIMIT
    snap["sold_out_count"] = sum(1 for k in sold if (k[0] == "drink" and any(d["id"] == k[1] for d in snap["drinks"]))
                                 or (k[0] == "food" and (any(f["id"] == k[1] for f in snap["food"])
                                                         or any(f["id"] == k[1] for sec in snap["sections"] for f in sec["items"]))))
    return snap


def build_order_lines(db, raw_items, allow_sold_out=False):
    """Validate the cart against the menu tables; return (lines, error). allow_sold_out is only for saving or editing a
    favourite (a saved template: a drink that is sold out today is still a fine favourite; the order itself re-checks)."""
    if not isinstance(raw_items, list) or not raw_items or len(raw_items) > 30:
        return None, "Your order is empty."
    sold = set() if allow_sold_out else sold_out_set(db)
    lines = []
    for it in raw_items:
        if isinstance(it, dict) and it.get("food_id") is not None:     # a food line: just the item and how many
            try:
                food_id, qty = int(it["food_id"]), int(it.get("quantity", 1))
            except (TypeError, ValueError):
                return None, "Invalid item in order."
            if not 1 <= qty <= 20:
                return None, "Quantity must be between 1 and 20."
            food = db.execute("SELECT f.*, s.name AS section_name FROM food_items f LEFT JOIN menu_sections s ON s.id=f.section_id "
                              "WHERE f.id=? AND f.active=1 AND (f.section_id IS NULL OR s.active=1)", (food_id,)).fetchone()
            if not food:
                return None, "That item is no longer available."
            if ("food", food["id"]) in sold:
                return None, f"Sorry, {food['name']} is sold out today."
            lines.append({"p": {"id": None, "name": food["name"]}, "food": food, "size": None, "milk": None, "amt": None,
                          "sugar": None, "flavour": None, "qty": qty, "extras": []})
            continue
        try:
            pid, size_id = int(it["product_id"]), int(it["size_id"])
            qty = int(it.get("quantity", 1))
            extra_ids = {int(x) for x in it.get("extra_ids", [])}
            milk_id = int(it["milk_type_id"]) if it.get("milk_type_id") else None
            amt_id = int(it["milk_amount_id"]) if it.get("milk_amount_id") else None
            sugar_id = int(it["sugar_id"]) if it.get("sugar_id") else None
            flavour_id = int(it["flavour_id"]) if it.get("flavour_id") else None
        except (KeyError, TypeError, ValueError):
            return None, "Invalid item in order."
        if not 1 <= qty <= 20:
            return None, "Quantity must be between 1 and 20."
        p = db.execute("SELECT * FROM products WHERE id=? AND active=1", (pid,)).fetchone()
        size = db.execute(
            "SELECT s.* FROM product_sizes ps JOIN sizes s ON s.id=ps.size_id "
            "WHERE ps.product_id=? AND s.id=?", (pid, size_id)).fetchone()
        if not p or not size:
            return None, "That item is no longer available."
        if ("drink", p["id"]) in sold:
            return None, f"Sorry, {p['name']} is sold out today."
        milk = amt = None
        if p["milk_mode"] == "none":
            milk_id = amt_id = None
        else:
            if milk_id:
                milk = db.execute("SELECT * FROM milk_types WHERE id=? AND active=1", (milk_id,)).fetchone()
                if not milk:
                    return None, "Invalid milk choice."
            elif p["milk_mode"] == "required":
                return None, f"Please choose a milk for {p['name']}."
            if milk and p["allow_milk_amount"] and amt_id:
                amt = db.execute("SELECT * FROM milk_amounts WHERE id=? AND active=1", (amt_id,)).fetchone()
                if not amt:
                    return None, "Invalid milk amount."
        sugar = None
        if p["allow_sugar"]:
            if sugar_id:
                sugar = db.execute("SELECT * FROM sugar_options WHERE id=? AND active=1", (sugar_id,)).fetchone()
                if not sugar:
                    return None, "Invalid sugar choice."
            else:   # nothing chosen = the default, "No sugar"
                sugar = db.execute("SELECT * FROM sugar_options WHERE is_default=1 AND active=1 "
                                   "ORDER BY sort_order LIMIT 1").fetchone()
        flavour = None
        if p["allow_flavour"]:
            if flavour_id:
                flavour = db.execute("SELECT * FROM flavour_options WHERE id=? AND active=1", (flavour_id,)).fetchone()
                if not flavour:
                    return None, "Invalid flavour choice."
            else:   # nothing chosen = the default, "None"
                flavour = db.execute("SELECT * FROM flavour_options WHERE is_default=1 AND active=1 "
                                     "ORDER BY sort_order LIMIT 1").fetchone()
        extras = db.execute(
            "SELECT e.* FROM product_extras pe JOIN extras e ON e.id=pe.extra_id "
            "WHERE pe.product_id=? AND e.active=1", (pid,)).fetchall()
        allowed = {e["id"]: e for e in extras}
        if not extra_ids <= set(allowed):
            return None, "Invalid extra selected."
        lines.append({"p": p, "size": size, "milk": milk, "amt": amt, "sugar": sugar, "flavour": flavour, "qty": qty,
                      "extras": [allowed[i] for i in sorted(extra_ids)]})
    return lines, None


def line_options(l):
    """The choices on one validated order line, as a list of names (defaults left out)."""
    opts = [l["size"]["name"]] if l["size"] else []         # a food line has no size or other choices
    if l["milk"]:
        opts.append(l["milk"]["name"])
    if l["amt"] and not l["amt"]["name"] == "Standard":
        opts.append(l["amt"]["name"])
    if l["sugar"] and not l["sugar"]["is_default"]:
        opts.append(l["sugar"]["name"])
    if l["flavour"] and not l["flavour"]["is_default"]:
        opts.append(l["flavour"]["name"])
    opts += [e["name"] for e in l["extras"]]
    return opts


def describe_line(l):
    opts = line_options(l)
    return f"{l['qty']} x {l['p']['name']}" + (f" ({', '.join(opts)})" if opts else "")


COMMENT_MAX = 300


def log_activity(event, username, detail=""):
    """One short line per real action (sign in, order, ...) saying WHO did it, so the logs show real use.
    Nothing here touches the database or the request path beyond a print, and polling is never logged."""
    who = "".join(ch for ch in str(username) if ch.isprintable())[:40]
    print(f"[prego] activity: {event} user={who}" + (f" {detail}" if detail else ""), flush=True)


def show_mobile(m, is_admin=False):
    """Admin accounts have no mobile number: show "admin". A customer who chose not to give one: "no number"."""
    if m and m.strip():
        return m
    return "admin" if is_admin else "no number"


def wants_free_drink(db, data, lines):
    """(free_drink, error) for an order request: did the customer ask to use a loyalty-card free drink, and may they?"""
    if not isinstance(data, dict) or data.get("free_drink") is not True:
        return False, None
    err = loyalty.redeem_error(db, SHOP_SETTINGS, g.user["id"], lines)
    return (err is None), err


def save_order(db, user_id, lines, comments="", free_drink=False, pickup_at=None):
    """Insert an order and its lines; returns (order_id, summary). pickup_at is UTC text for a booked order, None for make-it-now."""
    summary = "; ".join(describe_line(l) for l in lines)
    order_id = db.execute("INSERT INTO orders (user_id, items, comments, free_drink, pickup_at) VALUES (?, ?, ?, ?, ?)",
                          (user_id, summary, comments, 1 if free_drink else 0, pickup_at)).lastrowid
    log_activity("order placed", g.user["username"] if g.get("user") else f"id{user_id}", f"order=#{order_id}")
    show_prices = prices.prices_visible(db, SHOP_SETTINGS)
    for l in lines:
        saved = line_cents_for(db, l) if show_prices else None   # only saved while prices are showing; earlier orders are priced when viewed
        if l.get("food"):
            db.execute("INSERT INTO order_items (order_id, food_id, product_name, quantity, line_cents) VALUES (?,?,?,?,?)",
                       (order_id, l["food"]["id"], l["food"]["name"], l["qty"], saved))
            continue
        item_id = db.execute(
            "INSERT INTO order_items (order_id, product_id, product_name, size_id, size_name,"
            " milk_type_id, milk_type_name, milk_amount_id, milk_amount_name, sugar_id, sugar_name, flavour_id, flavour_name, quantity, line_cents)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (order_id, l["p"]["id"], l["p"]["name"], l["size"]["id"], l["size"]["name"],
             l["milk"]["id"] if l["milk"] else None, l["milk"]["name"] if l["milk"] else None,
             l["amt"]["id"] if l["amt"] else None, l["amt"]["name"] if l["amt"] else None,
             l["sugar"]["id"] if l["sugar"] else None, l["sugar"]["name"] if l["sugar"] else None,
             l["flavour"]["id"] if l["flavour"] else None, l["flavour"]["name"] if l["flavour"] else None,
             l["qty"], saved)).lastrowid
        for e in l["extras"]:
            db.execute("INSERT INTO order_item_extras (order_item_id, extra_id, extra_name) VALUES (?,?,?)",
                       (item_id, e["id"], e["name"]))
    db.commit()
    who = db.execute("SELECT name FROM users WHERE id=?", (user_id,)).fetchone()
    note = f"{who['name'] if who else 'A customer'}: {summary}"
    if free_drink:
        note = "FREE DRINK - " + note
    if pickup_at:
        note = f"FOR {fmt_local(pickup_at, with_date=False)} - " + note
    if comments:
        note += f" (Note: {comments})"
    notify_admins_async(f"New order #{order_id}", note[:180], tag=f"order-{order_id}")
    return order_id, summary


@app.route("/api/orders", methods=["POST"])
@login_required
def api_place_order():
    data = request.get_json(silent=True) or {}
    db = get_db()
    paused = ordering_blocked(db)
    if paused:
        return paused
    lines, err = build_order_lines(db, data.get("items"))
    if err:
        return {"error": err}, 400
    comments = " ".join(str(data.get("comments") or "").split())   # trim, collapse whitespace/newlines
    if len(comments) > COMMENT_MAX:
        return {"error": f"Comments are too long (maximum {COMMENT_MAX} characters)."}, 400
    free, err = wants_free_drink(db, data, lines)
    if err:
        return {"error": err}, 400
    with (PICKUP_LOCK if data.get("pickup") not in (None, "", "asap", False) else nullcontext()):    # a booked time is checked and saved together
        pickup, err = parse_pickup(db, data.get("pickup"), staff=bool(g.user["is_admin"]))
        if err:
            return {"error": err}, 400
        order_id, summary = save_order(db, g.user["id"], lines, comments, free, pickup)
    return {"order_id": order_id, "summary": summary, "comments": comments, "free_drink": free,
            "pickup": fmt_local(pickup, with_date=False) if pickup else None, **placed_total(db, order_id)}, 201


def old_order_items(db, order_id):
    """(items, error): one of this customer's own orders turned back into cart items the menu can re-check."""
    old = db.execute("SELECT * FROM orders WHERE id=? AND user_id=?", (order_id, g.user["id"])).fetchone()
    if not old:
        return None, ("Order not found.", 404)
    if old["status"] != "done":
        return None, ("Only completed orders can be re-ordered.", 400)
    items = []
    for it in db.execute("SELECT * FROM order_items WHERE order_id=?", (order_id,)):
        if it["food_id"]:
            items.append({"food_id": it["food_id"], "quantity": it["quantity"]})
            continue
        if not it["product_id"] or not it["size_id"]:
            return None, ("This older order can't be re-ordered.", 400)
        extra_ids = [r["extra_id"] for r in db.execute(
            "SELECT extra_id FROM order_item_extras WHERE order_item_id=? AND extra_id IS NOT NULL",
            (it["id"],))]
        items.append({"product_id": it["product_id"], "size_id": it["size_id"],
                      "milk_type_id": it["milk_type_id"], "milk_amount_id": it["milk_amount_id"],
                      "sugar_id": it["sugar_id"], "flavour_id": it["flavour_id"],
                      "quantity": it["quantity"], "extra_ids": extra_ids})
    return items, None


@app.route("/api/orders/<int:order_id>/reorder", methods=["POST"])
@login_required
def api_reorder(order_id):
    """Place a new order identical to one of the customer's own COMPLETED orders."""
    db = get_db()
    paused = ordering_blocked(db)
    if paused:
        return paused
    items, bad = old_order_items(db, order_id)
    if bad:
        return {"error": bad[0]}, bad[1]
    lines, err = build_order_lines(db, items)
    if err:
        return {"error": "Some items are no longer available, so this order can't be repeated."}, 400
    new_id, summary = save_order(db, g.user["id"], lines)
    return {"order_id": new_id, "summary": summary, **placed_total(db, new_id)}, 201


@app.route("/api/orders/<int:order_id>/cart")
@login_required
def api_order_as_cart(order_id):
    """A past order of this customer's as cart lines (the Place Order page's own shape), so "Change and order" can
    load it into the cart. Items that are no longer on the menu are left out and counted in `skipped`."""
    db = get_db()
    items, bad = old_order_items(db, order_id)
    if bad:
        return {"error": bad[0]}, bad[1]
    lines, kept = [], []
    for item in items:                       # check one at a time so a single retired item doesn't lose the lot
        one, err = build_order_lines(db, [item])
        if not err and one:
            lines.append(one[0])
            kept.append(item)
    if not lines:
        return {"error": "None of the items in this order are on the menu any more."}, 400
    show_money = prices.prices_visible(db, SHOP_SETTINGS)
    cart = []
    for l in lines:
        cents = line_cents_for(db, l) if show_money else None
        if l.get("food"):
            line = {"food": True, "foodId": l["food"]["id"], "name": l["food"]["name"], "qty": l["qty"], "section": l["food"]["section_name"] or ""}
            if cents is not None:
                line["unit"], line["cents"] = cents // l["qty"], cents
        else:
            line = {"productId": l["p"]["id"], "name": l["p"]["name"], "sizeId": l["size"]["id"], "sizeName": l["size"]["name"],
                    "milkId": l["milk"]["id"] if l["milk"] else None, "milkName": l["milk"]["name"] if l["milk"] else None,
                    "amountId": l["amt"]["id"] if l["amt"] else None, "amountName": l["amt"]["name"] if l["amt"] else None,
                    "sugarId": l["sugar"]["id"] if l["sugar"] else None, "sugarName": l["sugar"]["name"] if l["sugar"] else None,
                    "sugarIsDefault": bool(l["sugar"] and l["sugar"]["is_default"]),
                    "flavourId": l["flavour"]["id"] if l["flavour"] else None, "flavourName": l["flavour"]["name"] if l["flavour"] else None,
                    "flavourIsDefault": bool(l["flavour"] and l["flavour"]["is_default"]),
                    "extras": [{"id": e["id"], "name": e["name"]} for e in l["extras"]], "qty": l["qty"],
                    "cents": cents}
            if cents is None:
                line.pop("cents")
        cart.append(line)
    comments = db.execute("SELECT comments FROM orders WHERE id=?", (order_id,)).fetchone()["comments"] or ""
    return {"lines": cart, "skipped": len(items) - len(lines), "comments": comments}


# ---------- favourites (internal names keep the American spelling: table, API paths, functions) ----------
FAV_MAX, FAV_NAME_MAX = 10, 40


def line_payload(l):
    """A validated line back into the id-only form that is stored and re-validated later."""
    if l.get("food"):
        return {"food_id": l["food"]["id"], "quantity": l["qty"]}
    return {"product_id": l["p"]["id"], "size_id": l["size"]["id"],
            "milk_type_id": l["milk"]["id"] if l["milk"] else None,
            "milk_amount_id": l["amt"]["id"] if l["amt"] else None,
            "sugar_id": l["sugar"]["id"] if l["sugar"] else None,
            "flavour_id": l["flavour"]["id"] if l["flavour"] else None,
            "extra_ids": [e["id"] for e in l["extras"]], "quantity": l["qty"]}


def get_favorite(db, fid):
    return db.execute("SELECT * FROM favorites WHERE id=? AND user_id=?", (fid, g.user["id"])).fetchone()


@app.route("/favourites")
@login_required
def favorites():
    return render_template("favorites.html", active="favorites")


@app.route("/favorites")
@login_required
def favorites_old_address():
    return redirect(url_for("favorites"))     # the page used to be spelled /favorites


@app.route("/api/favorites")
@login_required
def api_favorites_list():
    db = get_db()
    show_prices = prices.prices_visible(db, SHOP_SETTINGS)
    photos = item_photo_versions(db)
    out = []
    for f in db.execute("SELECT * FROM favorites WHERE user_id=? ORDER BY is_usual DESC, name COLLATE NOCASE",
                        (g.user["id"],)):
        lines, err = build_order_lines(db, json.loads(f["items_json"]))
        item = {"id": f["id"], "name": f["name"], "usual": bool(f["is_usual"]), "available": err is None,
                "items": [{"qty": l["qty"], "name": l["p"]["name"], "options": line_options(l), "photo": line_photo(l, photos), **({"food": True, "section": l["food"]["section_name"] or ""} if l.get("food") else {})}
                          for l in lines] if lines else []}
        if show_prices and lines and err is None:       # priced on today's list; absent entirely while prices are off
            cents, total = priced_lines(db, lines)
            for row, c in zip(item["items"], cents):
                row["price"] = None if c is None else prices.cents_text(c)
            item["total"] = None if total is None else prices.cents_text(total)
        out.append(item)
    return {"favorites": out, "max": FAV_MAX}


@app.route("/api/favorites", methods=["POST"])
@login_required
def api_favorites_create():
    data = request.get_json(silent=True) or {}
    name = " ".join(str(data.get("name") or "").split())
    if not name:
        return {"error": "Please give your favourite a name."}, 400
    if len(name) > FAV_NAME_MAX:
        return {"error": f"The name is too long (maximum {FAV_NAME_MAX} characters)."}, 400
    db = get_db()
    lines, err = build_order_lines(db, data.get("items"))
    if err:
        return {"error": err}, 400
    if db.execute("SELECT COUNT(*) FROM favorites WHERE user_id=?", (g.user["id"],)).fetchone()[0] >= FAV_MAX:
        return {"error": f"You can save up to {FAV_MAX} favourites. Delete one first."}, 400
    try:
        fid = db.execute("INSERT INTO favorites (user_id, name, items_json) VALUES (?,?,?)",
                         (g.user["id"], name, json.dumps([line_payload(l) for l in lines]))).lastrowid
    except sqlite3.IntegrityError:
        return {"error": "You already have a favourite with that name."}, 400
    db.commit()
    had_usual = db.execute("SELECT 1 FROM favorites WHERE user_id=? AND is_usual=1", (g.user["id"],)).fetchone() is not None
    return {"id": fid, "name": name, "has_usual": had_usual}, 201


@app.route("/api/favorites/<int:fid>/edit")
@login_required
def api_favorites_edit_view(fid):
    """What the Edit sheet starts with: the name and every saved line that is still on the menu. A line whose drink or food
    has gone is left out and counted in "dropped", so a favourite with a removed item can be mended instead of deleted."""
    db = get_db()
    f = get_favorite(db, fid)
    if not f:
        return {"error": "Favourite not found."}, 404
    raw = json.loads(f["items_json"])
    good, dropped = [], 0
    for r in raw if isinstance(raw, list) else []:
        lines, err = build_order_lines(db, [r], allow_sold_out=True)
        if err:
            dropped += 1
        else:
            good.extend(lines)
    cents = priced_lines(db, good)[0] if good and prices.prices_visible(db, SHOP_SETTINGS) else [None] * len(good)
    photos = item_photo_versions(db)
    items = [{"qty": l["qty"], "name": l["p"]["name"], "desc": ", ".join(line_options(l)), "cents": c,
              "payload": line_payload(l), "photo": line_photo(l, photos),
              **({"food": True, "section": l["food"]["section_name"] or ""} if l.get("food") else {})}
             for l, c in zip(good, cents)]
    return {"id": f["id"], "name": f["name"], "usual": bool(f["is_usual"]), "items": items, "dropped": dropped}


@app.route("/api/favorites/<int:fid>", methods=["PUT"])
@login_required
def api_favorites_update(fid):
    """Save changes to one of my favourites: a new name and/or a new list of items. It stays my usual if it was."""
    db = get_db()
    f = get_favorite(db, fid)
    if not f:
        return {"error": "Favourite not found."}, 404
    data = request.get_json(silent=True) or {}
    name = " ".join(str(data.get("name") or "").split())
    if not name:
        return {"error": "Please give your favourite a name."}, 400
    if len(name) > FAV_NAME_MAX:
        return {"error": f"The name is too long (maximum {FAV_NAME_MAX} characters)."}, 400
    lines, err = build_order_lines(db, data.get("items"), allow_sold_out=True)
    if err:
        return {"error": err}, 400
    try:
        db.execute("UPDATE favorites SET name=?, items_json=? WHERE id=? AND user_id=?",
                   (name, json.dumps([line_payload(l) for l in lines]), fid, g.user["id"]))
    except sqlite3.IntegrityError:
        return {"error": "You already have a favourite with that name."}, 400
    db.commit()
    return {"id": fid, "name": name, "usual": bool(f["is_usual"])}


@app.route("/api/favorites/<int:fid>", methods=["DELETE"])
@login_required
def api_favorites_delete(fid):
    db = get_db()
    n = db.execute("DELETE FROM favorites WHERE id=? AND user_id=?", (fid, g.user["id"])).rowcount
    db.commit()
    return ({"ok": True}, 200) if n else ({"error": "Favourite not found."}, 404)


@app.route("/api/favorites/<int:fid>/usual", methods=["POST"])
@login_required
def api_favorites_usual(fid):
    """Mark this favourite as the customer's usual (only one at a time), or clear it if it already is."""
    db = get_db()
    f = get_favorite(db, fid)
    if not f:
        return {"error": "Favourite not found."}, 404
    make = not f["is_usual"]
    db.execute("UPDATE favorites SET is_usual=0 WHERE user_id=?", (g.user["id"],))
    if make:
        db.execute("UPDATE favorites SET is_usual=1 WHERE id=?", (fid,))
    db.commit()
    return {"usual": make, "name": f["name"]}


@app.route("/api/favorites/<int:fid>/order", methods=["POST"])
@login_required
def api_favorites_order(fid):
    """Place a new order straight from a saved favourite."""
    db = get_db()
    paused = ordering_blocked(db)
    if paused:
        return paused
    f = get_favorite(db, fid)
    if not f:
        return {"error": "Favourite not found."}, 404
    lines, err = build_order_lines(db, json.loads(f["items_json"]))
    if err:
        return {"error": "Some drinks in this favourite are no longer available. Please delete it and make a new one."}, 400
    free, err = wants_free_drink(db, request.get_json(silent=True), lines)
    if err:
        return {"error": err}, 400
    order_id, summary = save_order(db, g.user["id"], lines, "", free)
    return {"order_id": order_id, "summary": summary, "name": f["name"], "free_drink": free, **placed_total(db, order_id)}, 201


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


@app.route("/counter")
@admin_required
def counter():
    """Counter screen: a full-screen, always-on view of the orders waiting, for an iPad or phone on a stand by the machine."""
    return render_template("counter.html", active="counter")


# ---- "Get your shop ready" checklist and the test order (admin only) -----------------------------------------
def setup_state(db):
    try:
        row = db.execute("SELECT value FROM settings WHERE key='setup'").fetchone()
        state = json.loads(row["value"]) if row else {}
    except (TypeError, ValueError):
        state = {}
    return state if isinstance(state, dict) else {}


def mark_setup(db, key):
    """Remember that the owner has done (or looked at) one step of the checklist."""
    state = setup_state(db)
    if not state.get(key):
        state[key] = True
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('setup', ?)", (json.dumps(state),))
        db.commit()


def setup_steps(db):
    state = setup_state(db)
    return [
        {"key": "alerts", "title": "Turn on alerts on this phone or tablet", "note": "So it rings when an order arrives.",
         "href": url_for("alerts"), "done": db.execute("SELECT 1 FROM push_subscriptions WHERE user_id=? LIMIT 1", (g.user["id"],)).fetchone() is not None},
        {"key": "hours", "title": "Check your opening hours", "note": "Customers can only order while you are open.",
         "href": url_for("shop_hours"), "done": bool(state.get("hours"))},
        {"key": "menu", "title": "Check your menu", "note": "Add, remove or rename drinks and food.",
         "href": url_for("prices_page"), "done": bool(state.get("menu"))},
        {"key": "poster", "title": "Print the counter poster", "note": "Customers scan it to open your app.",
         "href": url_for("poster"), "done": bool(state.get("poster"))},
        {"key": "test", "title": "Send a test order", "note": "Hear the alert and see the order arrive. It is removed when you tap Done.",
         "href": None, "done": bool(state.get("test"))},
    ]


@app.route("/admin/api/setup", methods=["GET", "POST"])
@admin_required
def api_setup():
    db = get_db()
    if request.method == "POST":
        if (request.get_json(silent=True) or {}).get("hide") is True:
            mark_setup(db, "hidden")
        return {"ok": True}
    steps = setup_steps(db)
    done = all(s["done"] for s in steps)
    running = db.execute("SELECT 1 FROM orders WHERE status='done' AND is_test=0 LIMIT 1").fetchone() is not None   # a shop that has already served customers is not new
    return {"steps": steps, "show": not done and not running and not setup_state(db).get("hidden")}


def remove_order(db, order_id):
    db.execute("DELETE FROM order_item_extras WHERE order_item_id IN (SELECT id FROM order_items WHERE order_id=?)", (order_id,))
    db.execute("DELETE FROM order_items WHERE order_id=?", (order_id,))
    db.execute("DELETE FROM orders WHERE id=?", (order_id,))
    db.commit()


@app.route("/admin/api/test-order", methods=["POST"])
@admin_required
def api_test_order():
    """A pretend order from the signed-in owner: rings the alerts and lands on the counter screen like a real one, and is deleted
    when it is marked Done, so it never reaches the reports, the loyalty card or the customer list."""
    db = get_db()
    for r in db.execute("SELECT id FROM orders WHERE is_test=1").fetchall():       # only ever one lying around
        remove_order(db, r["id"])
    p = db.execute("SELECT p.id FROM products p JOIN categories c ON c.id=p.category_id WHERE p.active=1 AND c.active=1 "
                   "ORDER BY c.sort_order, p.sort_order, p.id LIMIT 1").fetchone()
    size = db.execute("SELECT size_id FROM product_sizes WHERE product_id=? ORDER BY is_default DESC, size_id LIMIT 1",
                      (p["id"],)).fetchone() if p else None
    if not p or not size:
        return {"error": "Add a drink to your menu first, then try again."}, 400
    item = {"product_id": p["id"], "size_id": size["size_id"], "quantity": 1}
    milk = db.execute("SELECT id FROM milk_types WHERE active=1 ORDER BY sort_order LIMIT 1").fetchone()
    if milk:
        item["milk_type_id"] = milk["id"]
    lines, err = build_order_lines(db, [item])
    if err:
        return {"error": err}, 400
    order_id, _ = save_order(db, g.user["id"], lines, "TEST ORDER: nothing to make. Tap Done and it is removed.")
    db.execute("UPDATE orders SET is_test=1 WHERE id=?", (order_id,))
    db.commit()
    log_activity("test order", g.user["username"], f"order=#{order_id}")
    return {"ok": True, "order_id": order_id}, 201


SHOP_MESSAGE_MAX = 140


@app.route("/admin/api/shop-message", methods=["GET", "POST"])
@admin_required
def api_shop_message():
    """The short note customers see on their Home page ("Banana bread fresh today"). An empty message clears it."""
    db = get_db()
    if request.method == "POST":
        msg = " ".join(str((request.get_json(silent=True) or {}).get("message") or "").split())[:SHOP_MESSAGE_MAX]
        if msg:
            db.execute("INSERT INTO settings (key, value) VALUES ('shop_message', ?) "
                       "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (msg,))
        else:
            db.execute("DELETE FROM settings WHERE key='shop_message'")
        db.commit()
    row = db.execute("SELECT value FROM settings WHERE key='shop_message'").fetchone()
    return {"message": row["value"] if row else "", "max": SHOP_MESSAGE_MAX}


# Browsers and phones ask for these at the site root; answer them (the icons live in the shop's own folder)
@app.route("/favicon.ico")
@app.route("/apple-touch-icon.png")
@app.route("/apple-touch-icon-precomposed.png")
@app.route("/apple-touch-icon-<variant>.png")      # odd sizes some phones try, e.g. apple-touch-icon-240x240.png
def root_icons(variant=None):
    if variant is not None and not re.fullmatch(r"\d{2,4}x\d{2,4}(-precomposed)?", variant):
        abort(404)
    name = "apple-touch-icon.png" if "apple" in request.path else "icon-192.png"
    resp = send_from_directory(os.path.join(app.static_folder, SHOP_SETTINGS["icons_dir"]), name, mimetype="image/png")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


# Launch screen for the app when it is opened from an iPhone or iPad Home Screen (without one, iOS shows a blank page while the app loads).
# iOS wants one image per screen size, so each is drawn on request from the shop's own icon, then kept in memory. Android builds its own from the manifest.
# (css width, css height, pixel ratio) in portrait; iPads also get the landscape version, for a counter iPad that is turned on its side.
_PHONES = [(320, 568, 2), (375, 667, 2), (414, 736, 3), (375, 812, 3), (414, 896, 2), (414, 896, 3),
           (390, 844, 3), (428, 926, 3), (393, 852, 3), (430, 932, 3), (402, 874, 3), (440, 956, 3)]
_PADS = [(744, 1133, 2), (768, 1024, 2), (810, 1080, 2), (820, 1180, 2), (834, 1112, 2),
         (834, 1194, 2), (834, 1210, 2), (1024, 1366, 2), (1032, 1376, 2)]
SPLASH_SCREENS = []          # what base.html lists: the media query and the image's pixel size
for _w, _h, _r in _PHONES + _PADS:
    _q = f"(device-width:{_w}px) and (device-height:{_h}px) and (-webkit-device-pixel-ratio:{_r})"
    SPLASH_SCREENS.append({"media": _q + " and (orientation:portrait)", "size": f"{_w * _r}x{_h * _r}"})
    if (_w, _h, _r) in _PADS:
        SPLASH_SCREENS.append({"media": _q + " and (orientation:landscape)", "size": f"{_h * _r}x{_w * _r}"})
SPLASH_SIZES = {tuple(int(n) for n in s["size"].split("x")) for s in SPLASH_SCREENS}


@lru_cache(maxsize=64)
def splash_png(width, height):
    """The shop's icon centred on a plain screen the colour of the icon's own background, so the icon's edges disappear into it."""
    from PIL import Image, ImageDraw          # imported here so the app still starts if Pillow is ever missing
    import io
    icon = Image.open(os.path.join(app.static_folder, SHOP_SETTINGS["icons_dir"], "icon-512.png")).convert("RGB")
    side = min(icon.width, int(min(width, height) * 0.36))
    icon = icon.resize((side, side), Image.LANCZOS)
    mask = Image.new("L", (side * 4, side * 4), 0)                  # rounded corners, drawn large then shrunk so the edge is smooth
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, side * 4 - 1, side * 4 - 1), radius=int(side * 4 * 0.2237), fill=255)
    mask = mask.resize((side, side), Image.LANCZOS)
    canvas = Image.new("RGB", (width, height), icon.getpixel((0, 0)))
    canvas.paste(icon, ((width - side) // 2, (height - side) // 2), mask)
    buf = io.BytesIO()
    canvas.save(buf, "PNG", compress_level=6)
    return buf.getvalue()


@app.route("/splash/<int:width>x<int:height>.png")
def splash(width, height):
    if (width, height) not in SPLASH_SIZES:            # only the real phone and iPad sizes, so nobody can ask for a huge picture
        abort(404)
    resp = app.response_class(splash_png(width, height), mimetype="image/png")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@app.route("/.well-known/assetlinks.json")
def asset_links():
    """Android Chrome asks whether an Android app is tied to this site. None is, so say so (an empty list)."""
    return app.response_class("[]", mimetype="application/json")


@app.route("/settings")
@login_required
def settings():
    """Settings for everyone (text size, saved on the device). Admins also get the pause-ordering switch. Alerts, QR Poster, Suggestions and Password are tabs inside Settings."""
    themes = [{"name": n, "label": t["label"], "swatches": t["swatches"]} for n, t in THEMES.items()]
    return render_template("settings.html", active="settings", themes=themes, current_theme=current_theme(),
                           loyalty_plus=loyalty.plan_is_plus(SHOP_SETTINGS),
                           hero=home_photo_version(get_db()) if g.user["is_admin"] else None,
                           hours_text=hours_summary(hours_schedule()))


@app.route("/api/loyalty")
@login_required
def api_loyalty():
    """This customer's loyalty card, or {"enabled": false} when the shop has it off."""
    st = loyalty.status(get_db(), SHOP_SETTINGS, g.user["id"])
    return {"enabled": True, **st} if st else {"enabled": False}


def loyalty_settings(db):
    return {"plus": loyalty.plan_is_plus(SHOP_SETTINGS), "enabled": loyalty.enabled(db, SHOP_SETTINGS),
            "target": loyalty.target(db), "choices": list(loyalty.TARGET_CHOICES)}


@app.route("/admin/api/loyalty", methods=["GET", "POST"])
@admin_required
def api_loyalty_settings():
    db = get_db()
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        on = data.get("enabled") is True
        ok, err = loyalty.set_options(db, SHOP_SETTINGS, on, data.get("target"))
        if not ok:
            return {"error": err, "upgrade": not loyalty.plan_is_plus(SHOP_SETTINGS)}, (
                403 if not loyalty.plan_is_plus(SHOP_SETTINGS) else 400)
        log_activity("loyalty " + ("on" if on else "off"), g.user["username"])
    return loyalty_settings(db)


# ---------- Shop Hours (admins set them in Settings; customers cannot order outside them, staff always can) ----------
HOURS_GROUPS = (("weekdays", "Weekdays (Monday to Friday)", (0, 1, 2, 3, 4)), ("sat", "Saturday", (5,)), ("sun", "Sunday", (6,)))


def _hhmm(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def hours_form(db):
    """The hours as the Shop Hours page shows them: on/off, and open/close (or None for closed) for weekdays, Saturday and Sunday."""
    sched = hours_schedule(db)
    on = bool(sched)
    if not on:      # no set hours: show sensible starting times for when the owner switches them on
        sched = [(7 * 60, 15 * 60)] * 5 + [(8 * 60, 12 * 60), None]
    out = {"on": on}
    for key, _label, days in HOURS_GROUPS:
        d = sched[days[0]]
        out[key] = {"open": _hhmm(d[0]), "close": _hhmm(d[1])} if d else None
    return out


def _special_text(h):
    return "Closed all day" if not h else f"{clock_text(*divmod(h[0], 60))} to {clock_text(*divmod(h[1], 60))}"


def special_list(db, now=None):
    """The upcoming one-day changes, soonest first, as the Shop Hours page lists them."""
    today = (now or datetime.now(LOCAL_TZ)).date()
    out = []
    for k, h in sorted(hours_special(db).items()):
        d = date.fromisoformat(k)
        if d >= today:
            out.append({"date": k, "label": f"{WEEKDAY_NAMES[d.weekday()]} {d.day} {d:%B}", "text": _special_text(h), "closed": h is None, "today": d == today,
                    "times": None if h is None else f"{_hhmm(h[0])}|{_hhmm(h[1])}"})
    return out


@app.route("/settings/hours")
@admin_required
def shop_hours():
    mark_setup(get_db(), "hours")
    db = get_db()
    times = [(_hhmm(m), clock_text(*divmod(m, 60))) for m in range(0, 24 * 60, 15)]      # the choices in the dropdowns: every 15 minutes
    return render_template("hours.html", active="hours", form=hours_form(db), groups=[(k, label) for k, label, _d in HOURS_GROUPS],
                           pickup_on=pickup_enabled(db), pickup_cap=pickup_slot_cap(db), pickup_cap_max=PICKUP_SLOT_CAP_MAX, hours_text=hours_summary(hours_schedule(db)), times=times, time_values={v for v, _l in times},
                           specials=special_list(db), today_iso=datetime.now(LOCAL_TZ).date().isoformat(),
                           max_iso=(datetime.now(LOCAL_TZ).date() + timedelta(days=SPECIAL_MAX_DAYS_AHEAD)).isoformat(),
                           week_defaults=[[_hhmm(h[0]), _hhmm(h[1])] if h else None for h in (hours_schedule(db) or [None] * 7)],
                           time_label=lambda v: clock_text(int(v[:2]), int(v[3:])))


@app.route("/admin/api/pickup", methods=["GET", "POST"])
@admin_required
def api_pickup():
    """Admins only: switch pickup times on or off for this shop (off by default; make-it-now stays the default either way), and
    set how many booked orders one 5-minute pickup slot may hold. The number can only be set while pickup times are on."""
    db = get_db()
    if request.method == "POST":
        body = request.get_json(silent=True) or {}
        on = body.get("enabled") if "enabled" in body or "cap" not in body else pickup_enabled(db)
        if not isinstance(on, bool):
            return {"error": "Choose on or off."}, 400
        cap = None
        if "cap" in body:
            cap = body["cap"]
            if not on:
                return {"error": "Turn pickup times on first."}, 400
            if isinstance(cap, bool) or not isinstance(cap, int) or not 1 <= cap <= PICKUP_SLOT_CAP_MAX:
                return {"error": f"Choose a whole number from 1 to {PICKUP_SLOT_CAP_MAX}."}, 400
        if "enabled" in body:
            db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('pickup_times', ?)", ("1" if on else "0",))
            log_activity("pickup times " + ("on" if on else "off"), g.user["username"])
        if cap is not None:
            db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('pickup_slot_cap', ?)", (str(cap),))
            log_activity("pickup slot cap set", g.user["username"], f"{cap} orders a slot")
        db.commit()
    return {"enabled": pickup_enabled(db), "cap": pickup_slot_cap(db)}


@app.route("/admin/api/hours", methods=["GET", "POST"])
@admin_required
def api_hours():
    db = get_db()
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        if data.get("on") is not True:
            value = {"on": False}
            summary = "no set hours"
        else:
            days = [None] * 7
            for key, label, idx in HOURS_GROUPS:
                v = data.get(key)
                if v is None:
                    continue
                if not isinstance(v, dict) or not all(isinstance(v.get(k), str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v.get(k)) for k in ("open", "close")):
                    return {"error": f"Please give {label} an opening and a closing time, or mark it closed."}, 400
                o, c = (int(v[k][:2]) * 60 + int(v[k][3:]) for k in ("open", "close"))
                if o >= c:
                    return {"error": f"{label}: it must open earlier in the day than it closes."}, 400
                for i in idx:
                    days[i] = [o, c]
            if not any(days):
                return {"error": "The shop needs to be open on at least one day. To take orders at any time, turn the hours off instead."}, 400
            value = {"on": True, "days": days}
            summary = hours_summary(_clean_schedule(days))
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('shop_hours', ?)", (json.dumps(value),))
        db.commit()
        log_activity("shop hours", g.user["username"], summary)
    return {"form": hours_form(db), "text": hours_summary(hours_schedule(db))}


@app.route("/admin/api/hours/special", methods=["GET", "POST"])
@admin_required
def api_hours_special():
    """Admins only: change the opening hours for one date (open at set times, or closed all day), or put that date back to normal.
    It affects only that date; the weekly hours return the next day by themselves."""
    db = get_db()
    today = datetime.now(LOCAL_TZ).date()
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        raw = data.get("date")
        try:
            d = date.fromisoformat(raw) if isinstance(raw, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw) else None
        except ValueError:
            d = None
        if d is None:
            return {"error": "Please choose a date."}, 400
        if d < today:
            return {"error": "That date has already passed. Please choose today or a later day."}, 400
        if d > today + timedelta(days=SPECIAL_MAX_DAYS_AHEAD):
            return {"error": f"You can change hours up to {SPECIAL_MAX_DAYS_AHEAD} days ahead."}, 400
        # keep only today and later (older ones are history), then apply this change
        current = {k: (list(v) if v else None) for k, v in hours_special(db).items() if date.fromisoformat(k) >= today}
        label = f"{WEEKDAY_NAMES[d.weekday()]} {d.day} {d:%B}"
        if data.get("remove") is True:
            current.pop(d.isoformat(), None)
            summary = f"{label}: back to normal hours"
        elif data.get("closed") is True:
            current[d.isoformat()] = None
            summary = f"{label}: closed all day"
        else:
            if not all(isinstance(data.get(k), str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", data.get(k)) for k in ("open", "close")):
                return {"error": "Please give an opening and a closing time, or mark the day closed."}, 400
            o, c = (int(data[k][:2]) * 60 + int(data[k][3:]) for k in ("open", "close"))
            if o >= c:
                return {"error": "It must open earlier in the day than it closes."}, 400
            current[d.isoformat()] = [o, c]
            summary = f"{label}: {_special_text((o, c))}"
        if len(current) > SPECIAL_MAX_KEPT:
            return {"error": "That is a lot of one-day changes. Please remove some first."}, 400
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('hours_special', ?)", (json.dumps(current),))
        db.commit()
        log_activity("one-day hours", g.user["username"], summary)
    return {"specials": special_list(db)}


# ---------- Home page photo (admin uploads it in Settings; with none the Home page looks as it always did) ----------
HOME_PHOTO_MAX_BYTES = 600 * 1024          # the browser shrinks the photo first (about 1200 pixels wide, roughly 150 to 300 KB), so this is generous
HOME_PHOTO_MIN_WIDTH, HOME_PHOTO_MAX_SIDE = 600, 4000
# Photos on menu items (Plus plan only). The Menu & Prices page crops each one square, about 400 pixels and roughly 40 KB, before
# sending it, so these limits are only a safety net against a huge or odd file. One shop can hold at most ITEM_PHOTO_LIMIT of them.
ITEM_PHOTO_MAX_BYTES = 120 * 1024
ITEM_PHOTO_MIN_SIDE, ITEM_PHOTO_MAX_SIDE = 200, 1600
ITEM_PHOTO_LIMIT = 100


def jpeg_size(data):
    """(width, height) read from a JPEG's header, or None if these bytes are not a JPEG we can read."""
    if len(data) < 4 or data[:3] != b"\xff\xd8\xff":
        return None
    i, n = 2, len(data)
    while i + 4 <= n:
        if data[i] != 0xFF:
            return None
        marker = data[i + 1]
        if marker == 0xFF:                     # padding byte
            i += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:      # markers with no length
            i += 2
            continue
        seg = int.from_bytes(data[i + 2:i + 4], "big")
        if seg < 2:
            return None
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):       # a "start of frame": height then width
            if i + 9 > n:
                return None
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        i += 2 + seg
    return None


def home_photo_version(db):
    """A number that changes whenever the Home photo does (used in its web address so browsers never show an old one), or None."""
    row = db.execute("SELECT updated_at FROM shop_images WHERE name='home'").fetchone()
    return "".join(ch for ch in row["updated_at"] if ch.isdigit()) if row else None


@app.route("/home-photo")
def home_photo():
    row = get_db().execute("SELECT mime, data FROM shop_images WHERE name='home'").fetchone()
    if not row:
        abort(404)
    resp = app.response_class(bytes(row["data"]), mimetype=row["mime"])
    resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return resp


def item_photo_versions(db):
    """{("drink"|"food", id): version} for every menu item that has a photo, or {} when the shop is not on the Plus plan (photos are
    a Plus feature, so on any other plan they are never sent to customers, even if some were uploaded earlier)."""
    if not loyalty.plan_is_plus(SHOP_SETTINGS):
        return {}
    out = {}
    for r in db.execute("SELECT name, updated_at FROM shop_images WHERE name LIKE 'item-%'"):
        _, kind, item_id = r["name"].split("-", 2)
        if item_id.isdigit():
            out[(kind, int(item_id))] = "".join(ch for ch in r["updated_at"] if ch.isdigit())
    return out


def line_photo(l, photos):
    """The picture address for one order line (a drink or a food item), or None when it has no photo."""
    kind, item_id = ("food", l["food"]["id"]) if l.get("food") else ("drink", l["p"]["id"])
    v = photos.get((kind, item_id))
    return f"/item-photo/{kind}/{item_id}?v={v}" if v else None


@app.route("/item-photo/<kind>/<int:item_id>")
@login_required
def item_photo(kind, item_id):
    if kind not in ("drink", "food") or not loyalty.plan_is_plus(SHOP_SETTINGS):
        abort(404)
    row = get_db().execute("SELECT mime, data FROM shop_images WHERE name=?", (f"item-{kind}-{item_id}",)).fetchone()
    if not row:
        abort(404)
    resp = app.response_class(bytes(row["data"]), mimetype=row["mime"])
    resp.headers["Cache-Control"] = "private, max-age=31536000, immutable"       # its address (?v=) changes whenever the photo does
    return resp


@app.route("/admin/api/item-photo/<kind>/<int:item_id>", methods=["POST", "DELETE"])
@admin_required
def api_item_photo(kind, item_id):
    """Admins only, Plus plan only. POST: the raw bytes of a small square JPEG for one drink or food item (the Menu & Prices page
    shrinks and crops it first). DELETE: back to the built-in icon. Both answer with the whole Menu & Prices data, like the other routes."""
    db = get_db()
    if kind not in ("drink", "food"):
        return {"error": "Unknown item."}, 404
    if not loyalty.plan_is_plus(SHOP_SETTINGS):
        return {"error": "Photos on your menu are part of the Plus plan."}, 403
    table = "products" if kind == "drink" else "food_items"
    item = db.execute(f"SELECT id, name FROM {table} WHERE id=?", (item_id,)).fetchone()
    if not item:
        return {"error": "That item no longer exists. Please refresh the page."}, 404
    name = f"item-{kind}-{item_id}"
    if request.method == "DELETE":
        db.execute("DELETE FROM shop_images WHERE name=?", (name,))
        db.commit()
        log_activity("item photo removed", g.user["username"], item["name"])
        return menu_snapshot(db)
    too_big = {"error": "That photo is too big. Please try a smaller one."}, 413
    if request.content_length is not None and request.content_length > ITEM_PHOTO_MAX_BYTES:
        return too_big
    data = request.stream.read(ITEM_PHOTO_MAX_BYTES + 1)
    if len(data) > ITEM_PHOTO_MAX_BYTES:
        return too_big
    size = jpeg_size(data)
    if not size:
        return {"error": "Please choose a photo (a JPEG or PNG picture)."}, 400
    w, h = size
    if min(w, h) < ITEM_PHOTO_MIN_SIDE or max(w, h) > ITEM_PHOTO_MAX_SIDE:
        return {"error": "Please choose a larger photo, at least %d pixels wide." % ITEM_PHOTO_MIN_SIDE}, 400
    have = db.execute("SELECT COUNT(*) FROM shop_images WHERE name LIKE 'item-%'").fetchone()[0]
    replacing = db.execute("SELECT 1 FROM shop_images WHERE name=?", (name,)).fetchone()
    if have >= ITEM_PHOTO_LIMIT and not replacing:
        return {"error": "You have reached the limit of %d photos. Remove one to add another." % ITEM_PHOTO_LIMIT}, 400
    db.execute("INSERT OR REPLACE INTO shop_images (name, mime, data, updated_at) VALUES (?, 'image/jpeg', ?, strftime('%Y%m%d%H%M%f','now'))", (name, data))
    db.commit()
    log_activity("item photo set", g.user["username"], f"{item['name']}, {w}x{h}, {len(data) // 1024} KB")
    return menu_snapshot(db)


@app.route("/admin/api/home-photo", methods=["POST", "DELETE"])
@admin_required
def api_home_photo():
    """Admins only. POST: the raw bytes of a JPEG (the Settings page shrinks and converts the photo first). DELETE: back to the plain look."""
    db = get_db()
    if request.method == "DELETE":
        db.execute("DELETE FROM shop_images WHERE name='home'")
        db.commit()
        log_activity("home photo removed", g.user["username"])
        return {"photo": None}
    if request.content_length is not None and request.content_length > HOME_PHOTO_MAX_BYTES:
        return {"error": "That photo is too big. Please try a smaller one."}, 413
    data = request.stream.read(HOME_PHOTO_MAX_BYTES + 1)
    if len(data) > HOME_PHOTO_MAX_BYTES:
        return {"error": "That photo is too big. Please try a smaller one."}, 413
    size = jpeg_size(data)
    if not size:
        return {"error": "Please choose a photo (a JPEG or PNG picture)."}, 400
    w, h = size
    if w < HOME_PHOTO_MIN_WIDTH or w > HOME_PHOTO_MAX_SIDE or h > HOME_PHOTO_MAX_SIDE or h < 1:
        return {"error": "Please choose a larger photo, at least %d pixels wide." % HOME_PHOTO_MIN_WIDTH}, 400
    db.execute("INSERT OR REPLACE INTO shop_images (name, mime, data, updated_at) VALUES ('home', 'image/jpeg', ?, strftime('%Y%m%d%H%M%f','now'))", (data,))
    db.commit()
    log_activity("home photo set", g.user["username"], f"{w}x{h}, {len(data) // 1024} KB")
    return {"photo": "/home-photo?v=" + home_photo_version(db)}


@app.route("/admin/api/theme", methods=["POST"])
@admin_required
def api_theme():
    """Save the shop's look (a theme from the curated list). Customers see it the next time a page loads."""
    name = (request.get_json(silent=True) or {}).get("theme")
    if not isinstance(name, str) or name not in THEMES:
        return {"error": "Please choose one of the looks on the list."}, 400
    db = get_db()
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('theme', ?)", (name,))
    db.commit()
    log_activity("theme", g.user["username"], f"-> {name}")
    return {"theme": name, "label": THEMES[name]["label"], "color": THEMES[name]["browser_color"]}


@app.route("/admin/api/pending-alerts")
@admin_required
def api_pending_alerts():
    """All pending orders. Each admin browser alerts on any it hasn't acknowledged yet."""
    db = get_db()
    rows = db.execute(
        "SELECT o.id, o.items, o.comments, o.created_at, COALESCE(u.name, 'Deleted user') AS name, "
        "COALESCE(u.mobile, 'no longer registered') AS mobile, COALESCE(u.is_admin, 0) AS u_admin FROM orders o "
        "LEFT JOIN users u ON u.id = o.user_id WHERE o.status='new' ORDER BY o.id LIMIT 50").fetchall()
    orders = []
    for r in rows:
        o = dict(r)
        o["placed_at"] = fmt_local(o.pop("created_at"), with_date=False)
        o["mobile"] = show_mobile(o["mobile"], o.pop("u_admin"))
        orders.append(o)
    return {"orders": orders, "enabled": bool(g.user["alerts_enabled"])}


@app.route("/admin/api/alerts-setting", methods=["POST"])
@admin_required
def api_alerts_setting():
    """Save this admin's alerts on/off choice (applies on every device they sign in on)."""
    enabled = (request.get_json(silent=True) or {}).get("enabled")
    if not isinstance(enabled, bool):
        return {"error": "Invalid value."}, 400
    db = get_db()
    db.execute("UPDATE users SET alerts_enabled=? WHERE id=?", (int(enabled), g.user["id"]))
    db.commit()
    return {"enabled": enabled}


def order_item_rows(db, order):
    """Structured lines for one order (falls back to the summary text for old orders).
    Each line also carries its price when (and only when) the shop is showing prices."""
    show_prices = prices.prices_visible(db, SHOP_SETTINGS)
    lines = []
    free_left = bool(order["free_drink"])          # loyalty card: the first drink line has one cup free
    for it in db.execute("SELECT * FROM order_items WHERE order_id=? ORDER BY id", (order["id"],)):
        opts = [it["size_name"]] if it["size_name"] else []
        if it["milk_type_name"]:
            opts.append(it["milk_type_name"])
        if it["milk_amount_name"] and it["milk_amount_name"] != "Standard":
            opts.append(it["milk_amount_name"])
        if it["sugar_name"] and it["sugar_name"] != "No sugar":
            opts.append(it["sugar_name"])
        if it["flavour_name"] and it["flavour_name"] != "None":
            opts.append(it["flavour_name"])
        opts += [e["extra_name"] for e in db.execute(
            "SELECT extra_name FROM order_item_extras WHERE order_item_id=?", (it["id"],))]
        line = {"qty": it["quantity"], "name": it["product_name"], "options": opts}
        if it["food_id"]:
            line["food"] = True          # the page draws a plate icon instead of a cup
            sec = db.execute("SELECT s.name FROM food_items f JOIN menu_sections s ON s.id=f.section_id WHERE f.id=?", (it["food_id"],)).fetchone()
            line["section"] = sec["name"] if sec else ""      # lets the icon be a smoothie or juice glass
        free_line = free_left and not it["food_id"]
        if free_line:
            free_left = False
            line["free"] = True                  # the pages show a "Free drink" tag on this line
        if show_prices:
            cents = prices.saved_line_price(db, it)
            if free_line and cents is not None:
                cents -= cents // it["quantity"]     # one cup of this line costs nothing
            line["price"] = None if cents is None else prices.cents_text(cents)
            line["cents"] = cents
        lines.append(line)
    if not lines and order["items"]:
        lines.append({"qty": 1, "name": order["items"], "options": []})
    return lines


def items_and_total(db, order):
    """{"items": [...lines...], "total": "$9.50"} - the total only appears when prices are showing."""
    lines = order_item_rows(db, order)
    return {"items": lines, "free_drink": bool(order["free_drink"]), **order_total_fields(db, lines)}


def line_cents_for(db, l):
    """Today's price of one validated cart line (food or drink), or None if any part has no price."""
    if l.get("food"):
        return None if l["food"]["price_cents"] is None else l["food"]["price_cents"] * l["qty"]
    return prices.line_price(db, l["p"]["id"], l["size"]["id"], l["milk"]["id"] if l["milk"] else None,
                             l["flavour"]["id"] if l["flavour"] else None, [e["id"] for e in l["extras"]], l["qty"])


def priced_lines(db, lines):
    """For validated cart lines (a saved favourite, the usual): [(cents or None, ...)] and the total in cents, or None.
    Uses today's prices. Only call this when prices are showing."""
    cents = [line_cents_for(db, l) for l in lines]
    return cents, (sum(cents) if cents and all(c is not None for c in cents) else None)


def placed_total(db, order_id):
    """{"total": "$13.80"} for an order just placed, or {} when prices are off (or it can't be priced in full)."""
    order = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    fields = order_total_fields(db, order_item_rows(db, order)) if order else {}
    return {"total": fields["total"]} if fields.get("total") else {}


def order_total_fields(db, lines):
    """{"total": "$9.50"} for an order's lines, or {} when prices are off. No total at all if any line has no price
    (so it is never too low): the page then shows the lines without a total."""
    if not lines or "cents" not in lines[0]:
        return {}
    cents = [l.get("cents") for l in lines]
    return {"total": prices.cents_text(sum(cents)) if all(c is not None for c in cents) else None}


@app.route("/manifest.webmanifest")
def web_manifest():
    """Tells phones how to show the app when it is saved to the Home Screen."""
    icon = lambda f, size, purpose: {"src": url_for("static", filename=SHOP_SETTINGS["icons_dir"] + "/" + f), "sizes": f"{size}x{size}",
                                     "type": "image/png", "purpose": purpose}
    return app.response_class(json.dumps({
        "name": SHOP_SETTINGS["name"], "short_name": SHOP_SETTINGS["short_name"], "description": SHOP_SETTINGS["description"],
        "start_url": "/", "scope": "/", "display": "standalone", "orientation": "portrait",
        "background_color": THEMES[current_theme()]["browser_color"], "theme_color": THEMES[current_theme()]["browser_color"],
        "icons": [icon("icon-192.png", 192, "any"), icon("icon-512.png", 512, "any"),
                  icon("icon-192.png", 192, "maskable"), icon("icon-512.png", 512, "maskable")],
    }), mimetype="application/manifest+json")


@app.route("/poster")
@admin_required
def poster():
    """Printable counter poster with a QR code that opens the register page."""
    mark_setup(get_db(), "poster")
    default = request.url_root.rstrip("/") + url_for("register")
    url, notice = default, None
    wanted = (request.args.get("url") or "").strip()
    if wanted:
        if re.fullmatch(r"https?://[^\s<>\"']{3,250}", wanted):
            url = wanted
        else:
            notice = "That address was not valid, so the standard one is shown. It must start with http:// or https://"
    qr = segno.make(url, error="q")        # "Q" = still scans if the print is scuffed or marked
    svg = qr.svg_inline(scale=1, border=4, dark="#2b1d15", light="#ffffff", omitsize=True)
    host = (request.host or "").split(":")[0]
    return render_template("poster.html", active="poster", qr_svg=svg, qr_url=url, default_url=default,
                           notice=notice, local_only=host in ("localhost", "127.0.0.1") and url == default,
                           shown_url=re.sub(r"^https?://", "", url))


# ---------- Prices tab (admin). Editing the lists is for every cafe; the prices and the switch are Plus only ----------
PLUS_NOTE = "Prices are available on Plus. Contact us to upgrade."


@app.route("/prices")
@admin_required
def prices_page():
    mark_setup(get_db(), "menu")
    return render_template("prices.html", active="prices")


@app.route("/admin/api/prices")
@admin_required
def api_prices():
    return menu_snapshot(get_db())


@app.route("/admin/api/prices", methods=["POST"])
@admin_required
def api_prices_save():
    if not prices.plan_is_plus(SHOP_SETTINGS):
        return {"error": PLUS_NOTE, "upgrade": True}, 403
    err = prices.set_prices(get_db(), request.get_json(silent=True) or {})
    if err:
        return {"error": err}, 400
    return menu_snapshot(get_db())


@app.route("/admin/api/prices/enabled", methods=["POST"])
@admin_required
def api_prices_enabled():
    data = request.get_json(silent=True) or {}
    ok, err, gaps = prices.set_switch(get_db(), SHOP_SETTINGS, data.get("enabled") is True)
    if not ok:
        return {"error": err, "missing": gaps, "upgrade": not prices.plan_is_plus(SHOP_SETTINGS)}, (
            403 if not prices.plan_is_plus(SHOP_SETTINGS) else 400)
    log_activity("prices " + ("on" if data.get("enabled") is True else "off"), g.user["username"])
    return menu_snapshot(get_db())


@app.route("/admin/api/options/<kind>", methods=["POST"])
@admin_required
def api_option_add(kind):
    if kind not in prices.KINDS:
        abort(404)
    data = request.get_json(silent=True) or {}
    price = data.get("price_cents")
    if price is not None and not prices.plan_is_plus(SHOP_SETTINGS):
        return {"error": PLUS_NOTE, "upgrade": True}, 403      # a price can only be set on Plus
    _id, err = prices.add_option(get_db(), SHOP_SETTINGS, kind, data.get("name"), price)
    if err:
        return {"error": err}, 400
    return menu_snapshot(get_db()), 201


@app.route("/admin/api/options/<kind>/<int:option_id>", methods=["POST"])
@admin_required
def api_option_update(kind, option_id):
    if kind not in prices.KINDS:
        abort(404)
    data = request.get_json(silent=True) or {}
    changes = {k: data[k] for k in ("name", "active", "move") if k in data}
    err = prices.update_option(get_db(), kind, option_id, changes)
    if err:
        return {"error": err}, 400
    return menu_snapshot(get_db())


@app.route("/admin/api/drinks", methods=["POST"])
@admin_required
def api_drink_add():
    data = request.get_json(silent=True) or {}
    if data.get("prices") and not prices.plan_is_plus(SHOP_SETTINGS):
        return {"error": PLUS_NOTE, "upgrade": True}, 403      # prices can only be set on Plus
    pid, err = prices.add_drink(get_db(), SHOP_SETTINGS, data)
    if err:
        return {"error": err}, 400
    log_activity("drink added", g.user["username"], f"name={str(data.get('name'))[:40]!r}")
    return menu_snapshot(get_db()), 201


@app.route("/admin/api/drinks/<int:product_id>", methods=["POST"])
@admin_required
def api_drink_update(product_id):
    data = request.get_json(silent=True) or {}
    changes = {k: data[k] for k in ("name", "active", "move", "edit") if k in data}
    if isinstance(changes.get("edit"), dict) and changes["edit"].get("prices") and not prices.plan_is_plus(SHOP_SETTINGS):
        return {"error": PLUS_NOTE, "upgrade": True}, 403      # prices can only be set on Plus
    err = prices.update_drink(get_db(), product_id, changes)
    if err:
        return {"error": err}, 400
    if "active" in changes:
        log_activity("drink " + ("restored" if changes["active"] else "removed"), g.user["username"], f"id={product_id}")
    if "edit" in changes:
        log_activity("drink edited", g.user["username"], f"id={product_id}")
    return menu_snapshot(get_db())


@app.route("/admin/api/food", methods=["POST"])
@admin_required
def api_food_add():
    data = request.get_json(silent=True) or {}
    if data.get("price_cents") is not None and not prices.plan_is_plus(SHOP_SETTINGS):
        return {"error": PLUS_NOTE, "upgrade": True}, 403      # prices can only be set on Plus; food itself is for every cafe
    _id, err = prices.add_food(get_db(), SHOP_SETTINGS, data)
    if err:
        return {"error": err}, 400
    log_activity("food added", g.user["username"], f"name={str(data.get('name'))[:40]!r}")
    return menu_snapshot(get_db()), 201


@app.route("/admin/api/food/<int:food_id>", methods=["POST"])
@admin_required
def api_food_update(food_id):
    data = request.get_json(silent=True) or {}
    if isinstance(data.get("edit"), dict) and data["edit"].get("price_cents") is not None and not prices.plan_is_plus(SHOP_SETTINGS):
        return {"error": PLUS_NOTE, "upgrade": True}, 403      # prices can only be set on Plus
    err = prices.update_food(get_db(), SHOP_SETTINGS, food_id, {k: data[k] for k in ("active", "edit") if k in data})
    if err:
        return {"error": err}, 400
    if "edit" in data:
        log_activity("food edited", g.user["username"], f"id={food_id}")
    if "active" in data:
        log_activity("food " + ("restored" if data["active"] else "removed"), g.user["username"], f"id={food_id}")
    return menu_snapshot(get_db())


@app.route("/admin/api/sold-out", methods=["POST"])
@admin_required
def api_sold_out():
    """Admins only: mark one drink or food item sold out for today, or put it back. {"kind": "drink"|"food", "id": n, "sold_out": bool}
    or {"clear": true} to put everything back on."""
    db = get_db()
    data = request.get_json(silent=True) or {}
    if data.get("clear") is True:
        db.execute("DELETE FROM sold_out")
        db.commit()
        log_activity("sold out cleared", g.user["username"])
        return menu_snapshot(db)
    kind = data.get("kind")
    try:
        item_id = int(data.get("id"))
    except (TypeError, ValueError):
        return {"error": "Which item?"}, 400
    if kind not in ("drink", "food") or not isinstance(data.get("sold_out"), bool):
        return {"error": "Which item?"}, 400
    table = "products" if kind == "drink" else "food_items"
    row = db.execute(f"SELECT name FROM {table} WHERE id=? AND active=1", (item_id,)).fetchone()
    if not row:
        return {"error": "That item is not on the menu."}, 404
    today = datetime.now(LOCAL_TZ).strftime("%Y-%m-%d")
    db.execute("DELETE FROM sold_out WHERE day<>?", (today,))          # tidy up yesterday's rows
    if data["sold_out"]:
        db.execute("INSERT OR REPLACE INTO sold_out (kind, item_id, day) VALUES (?,?,?)", (kind, item_id, today))
    else:
        db.execute("DELETE FROM sold_out WHERE kind=? AND item_id=?", (kind, item_id))
    db.commit()
    log_activity("sold out" if data["sold_out"] else "back on", g.user["username"], f"{kind} id={item_id}")
    return menu_snapshot(db)


@app.route("/admin/api/sections", methods=["POST"])
@admin_required
def api_section_add():
    data = request.get_json(silent=True) or {}
    _id, err = prices.add_section(get_db(), data)
    if err:
        return {"error": err}, 400
    log_activity("section added", g.user["username"], f"name={str(data.get('name'))[:40]!r}")
    snap = menu_snapshot(get_db())
    snap["new_section_id"] = _id
    return snap, 201


@app.route("/admin/api/sections/<int:section_id>", methods=["POST"])
@admin_required
def api_section_update(section_id):
    data = request.get_json(silent=True) or {}
    err = prices.update_section(get_db(), section_id, {k: data[k] for k in ("active", "name") if k in data})
    if err:
        return {"error": err}, 400
    if "name" in data:
        log_activity("section renamed", g.user["username"], f"id={section_id}")
    if "active" in data:
        log_activity("section " + ("restored" if data["active"] else "removed"), g.user["username"], f"id={section_id}")
    return menu_snapshot(get_db())


@app.route("/admin/api/pills/move", methods=["POST"])
@admin_required
def api_pill_move():
    """Move one pill of the order page a place to the left or right (admin only)."""
    data = request.get_json(silent=True) or {}
    err = menu.move_pill(get_db(), str(data.get("key") or ""), data.get("move"))
    if err:
        return {"error": err}, 400
    log_activity("pill moved", g.user["username"], f"{data.get('key')} {data.get('move')}")
    return menu_snapshot(get_db())


@app.route("/admin/api/sections/<int:section_id>/delete", methods=["POST"])
@admin_required
def api_section_delete(section_id):
    err = prices.delete_section(get_db(), section_id)
    if err:
        return {"error": err}, 400
    log_activity("section deleted", g.user["username"], f"id={section_id}")
    return menu_snapshot(get_db())


@app.route("/privacy")
def privacy():
    return render_template("privacy.html", active="privacy")


@app.route("/customers")
@admin_required
def users_page():
    return render_template("users.html", active="customers")


@app.route("/users")
@admin_required
def users_old_address():
    return redirect(url_for("users_page"))   # the page used to be called Users


def delete_block_reason(user_id, username, pending):
    """Why this user can't be deleted right now (None = fine). Checked again on the server."""
    if user_id == g.user["id"]:
        return "You can't delete your own account."
    if username.lower() == "admin":
        return "The admin account is protected."
    if pending:
        return f"Has {pending} pending order{'s' if pending != 1 else ''} - complete {'them' if pending != 1 else 'it'} first."
    return None


def reset_block_reason(user_id, username):
    """Why this account's password can't be reset by staff (None = fine). Checked again on the server."""
    if user_id == g.user["id"]:
        return "Use Change Passwd for your own password."
    if username.lower() == "admin":
        return "The admin account is protected."
    return None


TEMP_PW_ALPHABET = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"    # no 0/O or 1/l/I to misread


@app.route("/admin/api/users/<int:user_id>/reset-password", methods=["POST"])
@admin_required
def api_reset_password(user_id):
    """Give a customer who forgot their password a temporary one (shown once). They must choose their own at sign-in."""
    db = get_db()
    u = db.execute("SELECT id, username, name, pw_version FROM users WHERE id=?", (user_id,)).fetchone()
    if not u:
        return {"error": "Customer not found."}, 404
    reason = reset_block_reason(u["id"], u["username"])
    if reason:
        return {"error": reason}, 409
    temp = "".join(secrets.choice(TEMP_PW_ALPHABET) for _ in range(8))
    db.execute("UPDATE users SET password_hash=?, must_change_password=1, pw_version=? WHERE id=?",
               (generate_password_hash(temp, method="pbkdf2:sha256:600000"), u["pw_version"] + 1, u["id"]))
    db.commit()       # every device they were signed in on is now signed out
    return {"username": u["username"], "name": u["name"], "temp_password": temp}


@app.route("/admin/api/users")
@admin_required
def api_users():
    """Everyone who has registered. Explicit columns only - the password hash is never selected."""
    rows = get_db().execute(
        "SELECT u.id, u.username, u.name, u.mobile, u.is_admin, u.created_at, "
        "(SELECT COUNT(*) FROM orders o WHERE o.user_id = u.id) AS orders_total, "
        "(SELECT COUNT(*) FROM orders o WHERE o.user_id = u.id AND o.status = 'new') AS pending, "
        "(SELECT MAX(o.created_at) FROM orders o WHERE o.user_id = u.id) AS last_order "
        "FROM users u ORDER BY u.created_at DESC, u.id DESC").fetchall()
    users = [{"id": r["id"], "username": r["username"], "name": r["name"],
              "mobile": (r["mobile"] or "").strip(), "is_admin": bool(r["is_admin"]),
              "orders_total": r["orders_total"], "pending": r["pending"],
              "delete_block": delete_block_reason(r["id"], r["username"], r["pending"]),
              "reset_block": reset_block_reason(r["id"], r["username"]),
              "joined": fmt_local(r["created_at"]).rsplit(",", 1)[0],   # date only, the shop's time
              "last_order": fmt_local(r["last_order"]).rsplit(",", 1)[0] if r["last_order"] else None}
             for r in rows]
    return {"users": users, "total": len(users), "admins": sum(u["is_admin"] for u in users)}


@app.route("/admin/api/users/<int:user_id>/detail")
@admin_required
def api_user_detail(user_id):
    """What one customer usually has and what they have ordered lately (admin only; shown when a name is tapped)."""
    db = get_db()
    if not db.execute("SELECT 1 FROM users WHERE id=?", (user_id,)).fetchone():
        return {"error": "Customer not found."}, 404
    usual = None
    f = db.execute("SELECT name, items_json FROM favorites WHERE user_id=? AND is_usual=1", (user_id,)).fetchone()
    if f:
        lines, err = build_order_lines(db, json.loads(f["items_json"]))
        usual = {"name": f["name"], "available": err is None,
                 "items": [{"qty": l["qty"], "name": l["p"]["name"], "options": line_options(l), **({"food": True, "section": l["food"]["section_name"] or ""} if l.get("food") else {})} for l in lines] if lines else []}
    total = db.execute("SELECT COUNT(*) FROM orders WHERE user_id=?", (user_id,)).fetchone()[0]
    rows = db.execute("SELECT * FROM orders WHERE user_id=? ORDER BY created_at DESC, id DESC LIMIT 15", (user_id,)).fetchall()
    top = db.execute("SELECT oi.product_name AS n, SUM(oi.quantity) AS q FROM order_items oi JOIN orders o ON o.id = oi.order_id "
                     "WHERE o.user_id=? AND oi.food_id IS NULL GROUP BY oi.product_name ORDER BY q DESC, n LIMIT 1", (user_id,)).fetchone()
    return {"usual": usual, "orders_total": total,
            "favourite_drink": {"name": top["n"], "count": top["q"]} if top else None,
            "orders": [{"id": r["id"], "placed": fmt_local(r["created_at"]), "done": r["status"] == "done",
                        **items_and_total(db, r), "comments": r["comments"] or ""} for r in rows]}


@app.route("/admin/api/users/<int:user_id>", methods=["DELETE"])
@admin_required
def api_delete_user(user_id):
    """Delete an account and its favourites. Past orders are kept for records and analytics."""
    db = get_db()
    u = db.execute("SELECT id, username FROM users WHERE id=?", (user_id,)).fetchone()
    if not u:
        return {"error": "Customer not found."}, 404
    pending = db.execute("SELECT COUNT(*) FROM orders WHERE user_id=? AND status='new'", (user_id,)).fetchone()[0]
    reason = delete_block_reason(u["id"], u["username"], pending)
    if reason:
        return {"error": reason}, 409
    erase_user(db, user_id)
    db.commit()
    return {"ok": True, "deleted": u["username"]}


def erase_user(db, user_id):
    """Remove an account and everything personal tied to it. Past orders are kept (they only hold the drinks, times and notes)."""
    db.execute("DELETE FROM favorites WHERE user_id=?", (user_id,))
    db.execute("DELETE FROM suggestions WHERE user_id=?", (user_id,))
    db.execute("DELETE FROM push_subscriptions WHERE user_id=?", (user_id,))
    db.execute("DELETE FROM users WHERE id=?", (user_id,))


@app.route("/api/account/delete", methods=["POST"])
@login_required
def api_delete_own_account():
    """A customer deletes their own account. Needs their password, and not while an order is still pending."""
    if g.user["is_admin"]:
        return {"error": "Admin accounts are removed by another admin."}, 403
    db = get_db()
    scope = f"pw:{g.user['id']}"
    if throttled(db, scope):
        return {"error": THROTTLE_MSG}, 429
    password = str((request.get_json(silent=True) or {}).get("password") or "")
    row = db.execute("SELECT password_hash FROM users WHERE id=?", (g.user["id"],)).fetchone()
    if not row or not check_password_hash(row["password_hash"], password):
        note_failure(db, scope)
        return {"error": "That password is not right."}, 400
    pending = db.execute("SELECT COUNT(*) FROM orders WHERE user_id=? AND status='new'", (g.user["id"],)).fetchone()[0]
    if pending:
        return {"error": f"You still have {pending} order{'s' if pending != 1 else ''} being made. "
                         f"Please collect {'them' if pending != 1 else 'it'} first, then try again."}, 409
    erase_user(db, g.user["id"])
    db.commit()
    clear_failures(db, scope)
    session.clear()
    flash("Your account has been deleted. Thank you for ordering with us.", "success")
    return {"ok": True, "redirect": url_for("login")}


@app.route("/alerts")
@login_required
def alerts():
    return render_template("alerts.html", active="alerts")


# ---------------------------------------------------------------------------
# Phone push notifications for admins (Web Push). Free: Apple/Google deliver them, so an admin's
# locked iPhone gets a normal notification with the phone's alert sound when an order comes in.
# ---------------------------------------------------------------------------
def push_keys(db):
    """The site's push signing key (made once, kept in settings so it survives restarts and redeploys).
    Returns (Vapid object, public key as the browser wants it)."""
    row = db.execute("SELECT value FROM settings WHERE key='vapid_private_pem'").fetchone()
    if not row:
        v = Vapid()
        v.generate_keys()
        db.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('vapid_private_pem', ?)",
                   (v.private_pem().decode(),))
        db.commit()
        row = db.execute("SELECT value FROM settings WHERE key='vapid_private_pem'").fetchone()
    vapid = Vapid.from_pem(row[0].encode())
    raw = vapid.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return vapid, base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def send_push(db, subs, payload):
    """Send one notification to each subscription row. Dead phones (gone / unsubscribed) are removed.
    Returns (sent, failed, last_error)."""
    vapid, _pub = push_keys(db)
    subj = db.execute("SELECT value FROM settings WHERE key='push_subject'").fetchone()
    claims = {"sub": subj[0] if subj else "https://prego-cafe.example"}
    sent = failed = 0
    err = ""
    body = json.dumps(payload)
    for sub in subs:
        try:
            webpush(subscription_info={"endpoint": sub["endpoint"], "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]}},
                    data=body, vapid_private_key=vapid, vapid_claims=dict(claims), ttl=3600,
                    headers={"Urgency": "high"}, timeout=10)
            sent += 1
        except WebPushException as e:
            failed += 1
            code = getattr(e.response, "status_code", None)
            err = f"push service said {code}" if code else str(e)[:120]
            try:      # the push service usually says why in the body (e.g. the subscription was unsubscribed or expired)
                detail = " ".join((e.response.text or "").split())[:100] if e.response is not None else ""
            except Exception:
                detail = ""
            if detail:
                err += f": {detail}"
            if code in (404, 410):      # the phone removed the subscription: forget it
                db.execute("DELETE FROM push_subscriptions WHERE id=?", (sub["id"],))
                db.commit()
        except Exception as e:           # network trouble etc. - never let a notification problem affect an order
            failed += 1
            err = str(e)[:120]
    return sent, failed, err


def push_gone(err):
    """True when the push service says this phone's saved address is dead (404/410): the phone must subscribe again."""
    return "said 410" in (err or "") or "said 404" in (err or "")


def push_icon():
    """Where this shop's notification icon is (the phone's background script cannot read our settings itself)."""
    return f"/static/{SHOP_SETTINGS['icons_dir']}/icon-192.png"


def _notify_admins(title, body, tag):
    try:
        with closing(sqlite3.connect(DB_PATH)) as db:
            db.row_factory = sqlite3.Row
            subs = db.execute("SELECT s.* FROM push_subscriptions s JOIN users u ON u.id = s.user_id "
                              "WHERE u.is_admin = 1 AND u.alerts_enabled = 1").fetchall()
            if not subs:
                print(f"[prego] push {tag}: no admin phone is subscribed, nothing sent", flush=True)
            else:
                t0 = time.monotonic()
                sent, failed, err = send_push(db, subs, {"title": title, "body": body, "url": "/admin", "tag": tag, "icon": push_icon()})
                ms = int((time.monotonic() - t0) * 1000)
                print(f"[prego] push {tag}: {len(subs)} admin phone(s), {sent} accepted by the push service, {failed} failed"
                      + (f" ({err})" if failed else "") + f", {ms} ms", flush=True)
    except Exception as e:
        print(f"[prego] push error: {e}", flush=True)


def notify_admins_async(title, body, tag=None):
    """Tell every subscribed admin phone, in the background so placing an order is never slowed down."""
    threading.Thread(target=_notify_admins, args=(title, body, tag), daemon=True).start()


@app.route("/sw.js")
def service_worker():
    """The small background script that lets the phone show the notification. It must be served from the
    site root so it covers every page."""
    resp = send_from_directory(app.static_folder, "sw.js", mimetype="application/javascript", max_age=0)
    resp.headers["Service-Worker-Allowed"] = "/"
    return resp


@app.route("/api/push/key")
@app.route("/admin/api/push/key")          # old address, kept for pages still open from before
@login_required
def api_push_key():
    db = get_db()
    n = db.execute("SELECT COUNT(*) FROM push_subscriptions WHERE user_id=?", (g.user["id"],)).fetchone()[0]
    return {"key": push_keys(db)[1], "devices": n}


def push_endpoint_problem(endpoint):
    """Only real push services over https (never an address inside our own network)."""
    from urllib.parse import urlparse
    u = urlparse(endpoint or "")
    host = (u.hostname or "").lower()
    if u.scheme != "https" or not host or "." not in host or host == "localhost" or len(endpoint) > 1000:
        return "That does not look like a phone push address."
    try:
        ipaddress.ip_address(host)
        return "That does not look like a phone push address."
    except ValueError:
        return None


@app.route("/api/push/subscribe", methods=["POST"])
@app.route("/admin/api/push/subscribe", methods=["POST"])
@login_required
def api_push_subscribe():
    d = request.get_json(silent=True) or {}
    keys = d.get("keys") or {}
    endpoint, p256dh, auth = d.get("endpoint"), keys.get("p256dh"), keys.get("auth")
    if not (isinstance(endpoint, str) and isinstance(p256dh, str) and isinstance(auth, str)
            and 0 < len(p256dh) <= 200 and 0 < len(auth) <= 100):
        return {"error": "Incomplete subscription."}, 400
    bad = push_endpoint_problem(endpoint)
    if bad:
        return {"error": bad}, 400
    db = get_db()
    db.execute("INSERT INTO push_subscriptions (user_id, endpoint, p256dh, auth) VALUES (?,?,?,?) "
               "ON CONFLICT(endpoint) DO UPDATE SET user_id=excluded.user_id, p256dh=excluded.p256dh, auth=excluded.auth",
               (g.user["id"], endpoint, p256dh, auth))
    # keep at most 10 phones per person (newest win)
    db.execute("DELETE FROM push_subscriptions WHERE user_id=? AND id NOT IN "
               "(SELECT id FROM push_subscriptions WHERE user_id=? ORDER BY id DESC LIMIT 10)", (g.user["id"], g.user["id"]))
    if request.host_url.startswith("https://"):      # the push services want a contact address for the site
        db.execute("INSERT INTO settings (key, value) VALUES ('push_subject', ?) "
                   "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (request.host_url.rstrip("/"),))
    db.commit()
    n = db.execute("SELECT COUNT(*) FROM push_subscriptions WHERE user_id=?", (g.user["id"],)).fetchone()[0]
    return {"ok": True, "devices": n}


@app.route("/api/push/unsubscribe", methods=["POST"])
@app.route("/admin/api/push/unsubscribe", methods=["POST"])
@login_required
def api_push_unsubscribe():
    endpoint = (request.get_json(silent=True) or {}).get("endpoint")
    db = get_db()
    db.execute("DELETE FROM push_subscriptions WHERE endpoint=? AND user_id=?", (endpoint, g.user["id"]))
    db.commit()
    n = db.execute("SELECT COUNT(*) FROM push_subscriptions WHERE user_id=?", (g.user["id"],)).fetchone()[0]
    return {"ok": True, "devices": n}


@app.route("/admin/api/push/test", methods=["POST"])
@admin_required
def api_push_test():
    """Send a test notification to this admin's own phones and say how it went."""
    db = get_db()
    subs = db.execute("SELECT * FROM push_subscriptions WHERE user_id=?", (g.user["id"],)).fetchall()
    if not subs:
        return {"error": "No phone is set up yet. Switch on Phone notifications first."}, 400
    delay = (request.get_json(silent=True) or {}).get("delay")
    if isinstance(delay, int) and 1 <= delay <= 60:
        # "send it in N seconds" so the phone can be locked first: tests the real locked-phone path
        uid = g.user["id"]
        def later():
            time.sleep(delay)
            try:
                with closing(sqlite3.connect(DB_PATH)) as d2:
                    d2.row_factory = sqlite3.Row
                    ss = d2.execute("SELECT * FROM push_subscriptions WHERE user_id=?", (uid,)).fetchall()
                    sent, failed, err = send_push(d2, ss, {"title": "Test notification",
                                                           "body": SHOP_SETTINGS["name"] + " order notifications are working.",
                                                           "url": "/alerts", "tag": "test", "icon": push_icon()})
                    print(f"[prego] push test (delayed {delay}s): {len(ss)} phone(s), {sent} accepted by the push service, {failed} failed"
                          + (f" ({err})" if failed else ""), flush=True)
            except Exception as e:
                print(f"[prego] push test error: {e}", flush=True)
        threading.Thread(target=later, daemon=True).start()
        return {"scheduled": delay, "phones": len(subs)}
    sent, failed, err = send_push(db, subs, {"title": "Test notification",
                                             "body": SHOP_SETTINGS["name"] + " order notifications are working.",
                                             "url": "/alerts", "tag": "test", "icon": push_icon()})
    return {"sent": sent, "failed": failed, "error": err, "gone": push_gone(err)}


# ---------------------------------------------------------------------------
# Morning reminders: a customer who opts in (OFF by default) gets one notification at the shop's reminder
# time telling them to order their usual. Google Cloud Scheduler calls /internal/send-reminders each morning.
# ---------------------------------------------------------------------------
def usual_summary(db, user_id):
    """(favourite name, short drink text) for this customer's usual, or None if there is none that still works."""
    f = db.execute("SELECT name, items_json FROM favorites WHERE user_id=? AND is_usual=1", (user_id,)).fetchone()
    if not f:
        return None
    lines, err = build_order_lines(db, json.loads(f["items_json"]))
    if err or not lines:
        return None
    names = [l["p"]["name"] for l in lines]
    text = " + ".join(names[:2]) + (f" + {len(names) - 2} more" if len(names) > 2 else "")
    return f["name"], text


def reminder_state(db, user):
    r = SHOP_SETTINGS["reminders"]
    usual = usual_summary(db, user["id"])
    devices = db.execute("SELECT COUNT(*) FROM push_subscriptions WHERE user_id=?", (user["id"],)).fetchone()[0]
    return {"on": bool(user["reminder_on"]) and devices > 0, "devices": devices, "has_usual": bool(usual),
            "usual": usual[1] if usual else None, "time_text": r["time_text"], "days_text": r["days_text"]}


@app.route("/api/reminders")
@login_required
def api_reminders():
    return reminder_state(get_db(), g.user)


@app.route("/api/reminders", methods=["POST"])
@login_required
def api_reminders_set():
    on = (request.get_json(silent=True) or {}).get("on")
    if not isinstance(on, bool):
        return {"error": "Invalid value."}, 400
    db = get_db()
    if on and not db.execute("SELECT 1 FROM push_subscriptions WHERE user_id=?", (g.user["id"],)).fetchone():
        return {"error": "Turn on notifications on this phone first."}, 400
    db.execute("UPDATE users SET reminder_on=? WHERE id=?", (int(on), g.user["id"]))
    db.commit()
    return reminder_state(db, db.execute("SELECT * FROM users WHERE id=?", (g.user["id"],)).fetchone())


def reminder_payload(first, usual):
    text = usual[1] if usual else None
    body = f"Hi {first}! Ready for your usual? {text}" if text else f"Hi {first}! Ready to order your coffee?"
    return {"title": SHOP_SETTINGS["name"], "body": body[:180], "url": "/", "tag": "reminder", "icon": push_icon()}


@app.route("/api/reminders/test", methods=["POST"])
@login_required
def api_reminders_test():
    """Send this customer's own phones a sample reminder right now (does not count as today's reminder)."""
    db = get_db()
    subs = db.execute("SELECT * FROM push_subscriptions WHERE user_id=?", (g.user["id"],)).fetchall()
    if not subs:
        return {"error": "Turn on notifications on this phone first."}, 400
    first = (g.user["name"] or g.user["username"]).split()[0]
    sent, failed, err = send_push(db, subs, reminder_payload(first, usual_summary(db, g.user["id"])))
    return {"sent": sent, "failed": failed, "error": err, "gone": push_gone(err)}


@app.route("/api/ready-push")
@login_required
def api_ready_push():
    db = get_db()
    n = db.execute("SELECT COUNT(*) FROM push_subscriptions WHERE user_id=?", (g.user["id"],)).fetchone()[0]
    return {"on": bool(g.user["ready_push_on"]) and n > 0, "devices": n}


@app.route("/api/ready-push", methods=["POST"])
@login_required
def api_ready_push_set():
    on = (request.get_json(silent=True) or {}).get("on")
    if not isinstance(on, bool):
        return {"error": "Invalid value."}, 400
    db = get_db()
    n = db.execute("SELECT COUNT(*) FROM push_subscriptions WHERE user_id=?", (g.user["id"],)).fetchone()[0]
    if on and not n:
        return {"error": "Turn on notifications on this phone first."}, 400
    db.execute("UPDATE users SET ready_push_on=? WHERE id=?", (int(on), g.user["id"]))
    db.commit()
    return {"on": on and n > 0, "devices": n}


def ready_payload(order_id, items):
    return {"title": SHOP_SETTINGS["name"], "body": f"Your order #{order_id} is ready! {items or ''}".strip()[:180],
            "url": "/orders", "tag": f"ready-{order_id}", "icon": push_icon()}


@app.route("/api/ready-push/test", methods=["POST"])
@login_required
def api_ready_push_test():
    db = get_db()
    subs = db.execute("SELECT * FROM push_subscriptions WHERE user_id=?", (g.user["id"],)).fetchall()
    if not subs:
        return {"error": "Turn on notifications on this phone first."}, 400
    msg = ready_payload(0, "")
    msg["body"] = "Test: your order is ready! This is how the notification will look."
    sent, failed, err = send_push(db, subs, msg)
    return {"sent": sent, "failed": failed, "error": err, "gone": push_gone(err)}


def _notify_customer_ready(order_id):
    try:
        with closing(sqlite3.connect(DB_PATH)) as db:
            db.row_factory = sqlite3.Row
            o = db.execute("SELECT o.user_id, o.items, o.completed_by, u.ready_push_on FROM orders o "
                           "JOIN users u ON u.id = o.user_id WHERE o.id=?", (order_id,)).fetchone()
            # only for customers who switched it on, and not for orders they marked done themselves
            if not o or not o["ready_push_on"] or o["completed_by"] == o["user_id"]:
                return
            subs = db.execute("SELECT * FROM push_subscriptions WHERE user_id=?", (o["user_id"],)).fetchall()
            if subs:
                sent, failed, err = send_push(db, subs, ready_payload(order_id, o["items"]))
                if failed:
                    print(f"[prego] ready push: {sent} sent, {failed} failed ({err})", flush=True)
    except Exception as e:
        print(f"[prego] ready push error: {e}", flush=True)


def notify_customer_ready_async(order_id):
    threading.Thread(target=_notify_customer_ready, args=(order_id,), daemon=True).start()


REMINDER_TOKEN = os.environ.get("REMINDER_TOKEN", "")      # shared secret with Cloud Scheduler (from Secret Manager)
REMINDER_WINDOW_HOURS = 3        # a reminder is only sent within this long after the reminder time


def run_reminders(force=False, dry=False):
    """Send today's reminders. Returns counts only (no names). Safe to call more than once: nobody gets two a day."""
    r = SHOP_SETTINGS["reminders"]
    now = datetime.now(LOCAL_TZ)
    out = {"sent": 0, "failed": 0, "eligible": 0, "skipped": ""}
    if not force:
        start = now.replace(hour=r["hour"], minute=r["minute"], second=0, microsecond=0)
        if now.weekday() not in r["weekdays"]:
            out["skipped"] = "not a reminder day"
            return out
        if shop_closed(now):
            out["skipped"] = "the shop is closed"
            return out
        if not (start <= now < start + timedelta(hours=REMINDER_WINDOW_HOURS)):
            out["skipped"] = "outside the reminder time window"
            return out
    today = now.date().isoformat()
    midnight_utc = now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with closing(sqlite3.connect(DB_PATH)) as db:
        db.row_factory = sqlite3.Row
        paused = db.execute("SELECT value FROM settings WHERE key='ordering_paused'").fetchone()
        if paused and paused[0] == "1":
            out["skipped"] = "ordering is paused"
            return out
        users = db.execute(
            "SELECT id, name, username FROM users WHERE reminder_on=1 AND COALESCE(reminder_last,'') != ? "
            "AND id IN (SELECT user_id FROM push_subscriptions) "
            "AND id NOT IN (SELECT user_id FROM orders WHERE created_at >= ?)", (today, midnight_utc)).fetchall()
        for u in users:
            usual = usual_summary(db, u["id"])
            if not usual:                      # a reminder needs a usual that still works
                continue
            out["eligible"] += 1
            if dry:
                continue
            subs = db.execute("SELECT * FROM push_subscriptions WHERE user_id=?", (u["id"],)).fetchall()
            first = (u["name"] or u["username"]).split()[0]
            sent, failed, _err = send_push(db, subs, reminder_payload(first, usual))
            out["sent"] += 1 if sent else 0
            out["failed"] += 0 if sent else 1
            if sent:
                db.execute("UPDATE users SET reminder_last=? WHERE id=?", (today, u["id"]))
                db.commit()
    return out


@app.route("/internal/send-reminders", methods=["POST"])
def internal_send_reminders():
    """Called each morning by Cloud Scheduler with the shared secret. ?dry=1 only counts; ?force=1 ignores the clock."""
    got = request.headers.get("X-Reminder-Token", "")
    if not REMINDER_TOKEN:
        abort(404)                              # not switched on (no secret configured)
    if not secrets.compare_digest(got.encode(), REMINDER_TOKEN.encode()):
        abort(403)
    res = run_reminders(force=request.args.get("force") == "1", dry=request.args.get("dry") == "1")
    print(f"[prego] reminders: {res['sent']} sent, {res['failed']} failed, {res['eligible']} eligible"
          + (f" ({res['skipped']})" if res["skipped"] else ""), flush=True)
    return res


# ---------------------------------------------------------------------------
# "Still waiting" re-alerts. A staff phone that is asleep or has a quiet notification can miss the first alert, so while
# an order is still pending the phones are alerted again after 2 and after 5 minutes (then it stops), and it stops at once
# when the order is marked done. Google Cloud Scheduler calls /internal/repeat-alerts every minute during opening hours
# (a timer inside the app would freeze whenever Cloud Run has no request to serve).
# ---------------------------------------------------------------------------
REPEAT_ALERT_MINUTES = (2, 5)         # how long after the order was placed each re-alert is due
REPEAT_ALERT_GIVE_UP_MIN = 30         # an order older than this is left alone (for example one forgotten overnight)


def run_repeat_alerts(db, now=None, dry=False):
    """Send the re-alerts that are due. Returns {"due": n, "sent": n}. Each order is counted before it is sent, so a
    slow or failed push can never make the same re-alert go out twice."""
    now = now or datetime.now(timezone.utc)
    rows = db.execute("SELECT o.id, o.items, o.created_at, o.pickup_at, o.repeat_alerts, u.name FROM orders o JOIN users u ON u.id = o.user_id "
                      "WHERE o.status = 'new' AND o.repeat_alerts < ?", (len(REPEAT_ALERT_MINUTES),)).fetchall()
    due = []
    for r in rows:
        # a booked order counts from its start-by time (shortly before pickup), so it does not nag staff hours early
        age = (now - datetime.strptime(order_start_utc(r["created_at"], r["pickup_at"]), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)).total_seconds() / 60
        if age <= REPEAT_ALERT_GIVE_UP_MIN and age >= REPEAT_ALERT_MINUTES[r["repeat_alerts"]]:
            due.append((r, int(age)))
    sent = 0
    if not dry:
        for r, age in due:
            # claim this re-alert: only the call that moves the counter from the value it read may send it, so two calls
            # that overlap (a retry, a slow minute) can never both send the same one
            claimed = db.execute("UPDATE orders SET repeat_alerts = repeat_alerts + 1 "
                                 "WHERE id = ? AND status = 'new' AND repeat_alerts = ?", (r["id"], r["repeat_alerts"])).rowcount
            db.commit()
            if not claimed:
                continue
            body = (f"For {fmt_local(r['pickup_at'], with_date=False)}. " if r["pickup_at"] else "") + f"{r['name']}: {r['items']}"[:150] + f" (waiting {age} min)"
            sent += 1
            _notify_admins(f"Order #{r['id']} is still waiting", body, f"order-{r['id']}")
    return {"due": len(due), "sent": 0 if dry else sent}


@app.route("/internal/repeat-alerts", methods=["POST"])
def internal_repeat_alerts():
    """Called every minute by Cloud Scheduler (same shared secret as the morning reminders). ?dry=1 only counts."""
    got = request.headers.get("X-Reminder-Token", "")
    if not REMINDER_TOKEN:
        abort(404)                              # not switched on (no secret configured)
    if not secrets.compare_digest(got.encode(), REMINDER_TOKEN.encode()):
        abort(403)
    res = run_repeat_alerts(get_db(), dry=request.args.get("dry") == "1")
    if res["due"]:
        print(f"[prego] repeat alerts: {res['sent']} sent", flush=True)
    return res


SUGGESTION_MAX = 200         # characters allowed in one suggestion
SUGGESTION_PER_DAY = 5       # per customer, in any 24 hours; stops one customer flooding the box


@app.route("/suggestions")
@login_required
def suggestions():
    return render_template("suggestions.html", active="suggestions", max_len=SUGGESTION_MAX)


@app.route("/api/suggestions")
@login_required
def api_suggestions_list():
    """Admins see every suggestion; customers see only their own (with whether it has been implemented)."""
    db = get_db()
    admin = bool(g.user["is_admin"])
    sql = ("SELECT s.*, u.name AS author, u.username FROM suggestions s JOIN users u ON u.id = s.user_id "
           + ("" if admin else "WHERE s.user_id = ? ") + "ORDER BY s.created_at DESC, s.id DESC")
    rows = db.execute(sql, () if admin else (g.user["id"],)).fetchall()
    return {"admin": admin, "max": SUGGESTION_MAX,
            "suggestions": [{"id": r["id"], "text": r["text"], "status": r["status"],
                             "when": fmt_local(r["created_at"]),
                             "author": (r["author"] or r["username"]) if admin else None} for r in rows]}


@app.route("/api/suggestions", methods=["POST"])
@login_required
def api_suggestions_create():
    data = request.get_json(silent=True) or {}
    text = " ".join(str(data.get("text") or "").split())
    if not text:
        return {"error": "Please type your suggestion."}, 400
    if len(text) > SUGGESTION_MAX:
        return {"error": f"Please keep it to {SUGGESTION_MAX} characters or fewer."}, 400
    db = get_db()
    recent = db.execute("SELECT COUNT(*) FROM suggestions WHERE user_id=? AND created_at >= datetime('now','-1 day')",
                        (g.user["id"],)).fetchone()[0]
    if recent >= SUGGESTION_PER_DAY:
        return {"error": f"Thanks! You can send up to {SUGGESTION_PER_DAY} suggestions a day. Please try again tomorrow."}, 429
    sid = db.execute("INSERT INTO suggestions (user_id, text) VALUES (?,?)", (g.user["id"], text)).lastrowid
    db.commit()
    return {"id": sid}, 201


@app.route("/admin/api/suggestions/<int:sid>/status", methods=["POST"])
@admin_required
def api_suggestion_status(sid):
    """Admins mark a suggestion implemented or rejected (or put it back to pending)."""
    status = (request.get_json(silent=True) or {}).get("status")
    if status not in ("pending", "implemented", "rejected"):
        return {"error": "Unknown status."}, 400
    db = get_db()
    before = db.execute("SELECT status FROM suggestions WHERE id=?", (sid,)).fetchone()
    n = db.execute("UPDATE suggestions SET status=?, decided_at=CASE WHEN ?='pending' THEN NULL ELSE CURRENT_TIMESTAMP END "
                   "WHERE id=?", (status, status, sid)).rowcount
    db.commit()
    if n and before and before["status"] == "pending" and status in ("implemented", "rejected"):
        notify_suggestion_decision_async(sid, status)      # only the first decision tells the customer, never a change of mind
    return {"status": status} if n else ({"error": "Suggestion not found."}, 404)


def suggestion_payload(sid, text, status):
    """The phone notification telling the author what happened to their suggestion."""
    t = " ".join((text or "").split())
    t = t if len(t) <= 60 else t[:59].rstrip() + "\u2026"
    if status == "implemented":
        body = f"Your suggestion \u201c{t}\u201d has been added. Thank you for helping us improve!"
    else:
        body = (f"Thanks for your suggestion \u201c{t}\u201d. We considered it, but decided it isn\u2019t something "
                "we\u2019ll do at this stage.")
    return {"title": SHOP_SETTINGS["name"], "body": body[:180], "url": "/suggestions",
            "tag": f"suggestion-{sid}", "icon": push_icon()}


def _notify_suggestion_decision(sid, status):
    try:
        with closing(sqlite3.connect(DB_PATH)) as db:
            db.row_factory = sqlite3.Row
            r = db.execute("SELECT s.user_id, s.text, u.ready_push_on FROM suggestions s JOIN users u ON u.id = s.user_id "
                           "WHERE s.id=?", (sid,)).fetchone()
            # only the person who wrote it, and only if they switched phone notifications on
            if not r or not r["ready_push_on"]:
                return
            subs = db.execute("SELECT * FROM push_subscriptions WHERE user_id=?", (r["user_id"],)).fetchall()
            if subs:
                sent, failed, err = send_push(db, subs, suggestion_payload(sid, r["text"], status))
                if failed:
                    print(f"[prego] suggestion push: {sent} sent, {failed} failed ({err})", flush=True)
    except Exception as e:
        print(f"[prego] suggestion push error: {e}", flush=True)


def notify_suggestion_decision_async(sid, status):
    threading.Thread(target=_notify_suggestion_decision, args=(sid, status), daemon=True).start()


ADMIN_DONE_PER_PAGE = 20   # Completed tab shows this many orders per page


@app.route("/admin/api/orders")
@admin_required
def api_admin_orders():
    """Pending ('new') or completed ('done') orders for the Admin page."""
    db = get_db()
    status = "done" if request.args.get("status") == "done" else "new"
    done_total = db.execute("SELECT COUNT(*) FROM orders WHERE status='done'").fetchone()[0]
    # Completed-tab search: a customer's name (any part, any capitals) or an order number such as #254
    q = " ".join((request.args.get("q") or "").split())[:60] if status == "done" else ""
    where, wparams = "o.status = ?", [status]
    no_match = False
    if q:
        term = q.casefold()
        # Work out the matching customers first (a few hundred people at most), so the database can
        # then fetch just their orders through the index instead of testing every order ever placed.
        user_ids = [r["id"] for r in db.execute("SELECT id, name FROM users") if term in (r["name"] or "").casefold()]
        clauses, cparams = [], []
        if user_ids:
            clauses.append("o.user_id IN (%s)" % ",".join("?" * len(user_ids))); cparams += user_ids
        m = re.fullmatch(r"#?\s*(\d{1,9})", q)
        if m:
            clauses.append("o.id = ?"); cparams.append(int(m.group(1)))
        if len(term) >= 3 and term in "deleted user":      # orders whose customer has since been deleted
            clauses.append("NOT EXISTS (SELECT 1 FROM users u2 WHERE u2.id = o.user_id)")
        if clauses:
            where += " AND (" + " OR ".join(clauses) + ")"; wparams += cparams
        else:
            no_match = True                                  # nobody matches: no need to ask the database
    matches = done_total
    if status == "done" and q:
        matches = 0 if no_match else db.execute("SELECT COUNT(*) FROM orders o WHERE " + where, wparams).fetchone()[0]
    pages = max(1, -(-matches // ADMIN_DONE_PER_PAGE))
    page = 1
    if status == "done":   # Completed tab: newest first, one page at a time
        page = min(max(request.args.get("page", 1, type=int) or 1, 1), pages)
        tail, params = "ORDER BY o.completed_at DESC, o.id DESC LIMIT ? OFFSET ?", \
                       wparams + [ADMIN_DONE_PER_PAGE, (page - 1) * ADMIN_DONE_PER_PAGE]
    else:                  # Pending tab: everything still to make, oldest first
        tail, params = "ORDER BY " + start_sql("o") + " ASC, o.id ASC", wparams
    rows = [] if no_match else db.execute(
        "SELECT o.*, COALESCE(u.name, 'Deleted user') AS customer, "
        "COALESCE(u.mobile, 'no longer registered') AS mobile, COALESCE(u.is_admin, 0) AS u_admin, c.name AS completed_by_name "
        "FROM orders o LEFT JOIN users u ON u.id=o.user_id "
        "LEFT JOIN users c ON c.id=o.completed_by "
        "WHERE " + where + " " + tail, params).fetchall()
    today = datetime.now(LOCAL_TZ).date()
    # Group by the day that matters on each tab: when it was completed (Completed) or placed (Pending)
    is_today = lambda r: to_local(r["completed_at"] if status == "done" and r["completed_at"] else r["created_at"]).date() == today
    orders = [{
        "id": r["id"], "customer": r["customer"], "mobile": show_mobile(r["mobile"], r["u_admin"]),
        "today": is_today(r),
        "placed_at": fmt_local(r["created_at"], with_date=to_local(r["created_at"]).date() != today),
        "placed_utc": r["created_at"].replace(" ", "T") + "Z",
        "completed_at": fmt_local(r["completed_at"], with_date=False) if r["completed_at"] else None,
        "completed_by": r["completed_by_name"],
        "comments": r["comments"],
        **pickup_fields(r),
        **items_and_total(db, r),
    } for r in rows]
    # "Completed today" = completed since midnight, the shop's time
    start = datetime.now(LOCAL_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    utc = lambda d: d.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    done_today = db.execute("SELECT COUNT(*) FROM orders WHERE status='done' AND completed_at >= ? AND completed_at < ?",
                            (utc(start), utc(start + timedelta(days=1)))).fetchone()[0]
    pending = db.execute("SELECT COUNT(*) FROM orders WHERE status='new'").fetchone()[0]
    day = (utc(start), utc(start + timedelta(days=1)))      # today so far, the shop's time
    orders_today = db.execute("SELECT COUNT(*) FROM orders WHERE created_at >= ? AND created_at < ?", day).fetchone()[0]
    drinks_today = db.execute("SELECT COALESCE(SUM(oi.quantity), 0) FROM order_items oi JOIN orders o ON o.id = oi.order_id "
                              "WHERE oi.food_id IS NULL AND o.created_at >= ? AND o.created_at < ?", day).fetchone()[0]
    new_customers_today = db.execute("SELECT COUNT(*) FROM users WHERE created_at >= ? AND created_at < ?", day).fetchone()[0]
    return {"orders": orders, "page": page, "pages": pages if status == "done" else 1,
            "total": matches if status == "done" else pending, "per_page": ADMIN_DONE_PER_PAGE, "q": q,
            "counts": {"pending": pending, "done_today": done_today, "done_total": done_total},
            "today": {"orders": orders_today, "drinks": drinks_today, "new_customers": new_customers_today},
            "now": fmt_local(datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), with_date=False)}


MY_ORDERS_PER_PAGE = 20    # View Orders shows this many per page (Previous / Next for the rest)
READY_NOTICE_HOURS = 3     # a "your order is ready" notice is only given for orders completed this recently


@app.route("/api/home-status")
@login_required
def api_home_status():
    """For the Home page: orders being made, orders ready to collect, and the last finished order (for "Order again")."""
    db = get_db()
    me = g.user["id"]
    pending = []
    for r in db.execute("SELECT * FROM orders WHERE user_id=? AND status='new' ORDER BY id LIMIT 3", (me,)).fetchall():
        pending.append({"id": r["id"], "ahead": orders_ahead(db, r), **pickup_fields(r), **items_and_total(db, r)})
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=READY_NOTICE_HOURS)).strftime("%Y-%m-%d %H:%M:%S")
    ready = [{"id": r["id"], "completed_at": fmt_local(r["completed_at"], with_date=False), **items_and_total(db, r)}
             for r in db.execute(
                 "SELECT * FROM orders WHERE user_id=? AND status='done' AND customer_seen=0 AND completed_at >= ? "
                 "AND (completed_by IS NULL OR completed_by != ?) ORDER BY completed_at DESC LIMIT 3",
                 (me, cutoff, me)).fetchall()]
    last = None
    r = db.execute("SELECT * FROM orders WHERE user_id=? AND status='done' ORDER BY created_at DESC, id DESC LIMIT 1", (me,)).fetchone()
    if r:
        items = [{"product_id": it["product_id"], "size_id": it["size_id"], "food_id": it["food_id"], "quantity": it["quantity"]}
                 for it in db.execute("SELECT * FROM order_items WHERE order_id=?", (r["id"],))]
        days = (datetime.now(LOCAL_TZ).date() - to_local(r["created_at"]).date()).days
        when = "today" if days <= 0 else "yesterday" if days == 1 else f"{days} days ago"
        last = {"id": r["id"], "when": when, **items_and_total(db, r),
                "can_reorder": bool(items) and all(i["food_id"] or (i["product_id"] and i["size_id"]) for i in items)}
    return {"pending": pending, "ready": ready, "last": last, "estimate_min": estimated_wait_min(db) if pending else None}


@app.route("/api/my-orders")
@login_required
def api_my_orders():
    """The signed-in customer's own orders, newest first, one page (20) at a time.
    Today's are flagged for grouping. ?page=N (1 = newest); an out-of-range page is clamped."""
    db = get_db()
    total = db.execute("SELECT COUNT(*) FROM orders WHERE user_id=?", (g.user["id"],)).fetchone()[0]
    pages = max(1, -(-total // MY_ORDERS_PER_PAGE))
    page = min(max(request.args.get("page", 1, type=int) or 1, 1), pages)
    rows = db.execute(
        "SELECT * FROM orders WHERE user_id=? ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
        (g.user["id"], MY_ORDERS_PER_PAGE, (page - 1) * MY_ORDERS_PER_PAGE)).fetchall()
    today = datetime.now(LOCAL_TZ).date()
    # Pending orders are made oldest first, so "ahead of you" = pending orders with a lower number (anyone's)
    ahead = lambda r: orders_ahead(db, r) if r["status"] == "new" else None
    orders = [{
        "id": r["id"],
        "ahead": ahead(r),
        "today": to_local(r["created_at"]).date() == today,
        "done": r["status"] == "done",
        "placed_at": fmt_local(r["created_at"]),
        "placed_utc": r["created_at"].replace(" ", "T") + "Z",
        "completed_at": fmt_local(r["completed_at"], with_date=False) if r["completed_at"] else None,
        "comments": r["comments"],
        **pickup_fields(r),
        **items_and_total(db, r),
    } for r in rows]
    return {"orders": orders, "page": page, "pages": pages, "total": total, "per_page": MY_ORDERS_PER_PAGE,
            "estimate_min": estimated_wait_min(db) if any(o["ahead"] is not None for o in orders) else None,
            "now": fmt_local(datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), with_date=False)}


@app.route("/api/my-updates")
@login_required
def api_my_updates():
    """For the in-app "your order is ready" notice: this customer's recently completed orders they have
    not been told about yet, plus how many are still pending (the page only keeps checking while > 0)."""
    db = get_db()
    me = g.user["id"]
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=READY_NOTICE_HOURS)).strftime("%Y-%m-%d %H:%M:%S")
    rows = db.execute(
        "SELECT * FROM orders WHERE user_id=? AND status='done' AND customer_seen=0 AND completed_at >= ? "
        "AND (completed_by IS NULL OR completed_by != ?) ORDER BY completed_at DESC LIMIT 5",
        (me, cutoff, me)).fetchall()      # not for orders the customer completed themselves (admins ordering for themselves)
    pending = db.execute("SELECT COUNT(*) FROM orders WHERE user_id=? AND status='new'", (me,)).fetchone()[0]
    return {"pending": pending, "ready": [{
        "id": r["id"], "completed_at": fmt_local(r["completed_at"], with_date=False),
        **items_and_total(db, r)} for r in rows]}


@app.route("/api/my-updates/seen", methods=["POST"])
@login_required
def api_my_updates_seen():
    """The customer tapped "Got it": don't tell them about these orders again."""
    ids = (request.get_json(silent=True) or {}).get("ids")
    if not isinstance(ids, list) or len(ids) > 20 or not all(type(i) is int for i in ids):
        return {"error": "Invalid request."}, 400
    db = get_db()
    for i in ids:    # own orders only
        db.execute("UPDATE orders SET customer_seen=1 WHERE id=? AND user_id=?", (i, g.user["id"]))
    db.commit()
    return {"ok": True}


@app.route("/admin/api/orders/<int:order_id>/status", methods=["POST"])
@admin_required
def api_set_order_status(order_id):
    status = (request.get_json(silent=True) or {}).get("status")
    if status not in ("new", "done"):
        return {"error": "Invalid status."}, 400
    db = get_db()
    test = db.execute("SELECT is_test FROM orders WHERE id=?", (order_id,)).fetchone()
    if status == "done" and test and test["is_test"]:          # the owner's test order: remove it, count nothing, tell nobody
        remove_order(db, order_id)
        mark_setup(db, "test")
        log_activity("test order done", g.user["username"], f"order=#{order_id}")
        return {"ok": True, "test": True}, 200
    was = db.execute("SELECT status, completed_at FROM orders WHERE id=?", (order_id,)).fetchone()
    if status == "new" and was and was["status"] == "done" and was["completed_at"]:
        # moving back to Pending is only for orders completed today (the shop's time)
        if to_local(was["completed_at"]).date() != datetime.now(LOCAL_TZ).date():
            return {"error": "Only orders completed today can be moved back to Pending."}, 400
    if status == "done":
        n = db.execute("UPDATE orders SET status='done', completed_at=CURRENT_TIMESTAMP, completed_by=?, "
                       "customer_seen=0 WHERE id=?", (g.user["id"], order_id)).rowcount
    else:
        n = db.execute("UPDATE orders SET status='new', completed_at=NULL, completed_by=NULL, customer_seen=0 "
                       "WHERE id=?", (order_id,)).rowcount
    db.commit()
    if n:
        log_activity("order marked " + ("done" if status == "done" else "pending"), g.user["username"], f"order=#{order_id}")
    if n and status == "done" and was and was["status"] == "new":    # tell the customer once, when it first becomes ready
        notify_customer_ready_async(order_id)
    return ({"ok": True}, 200) if n else ({"error": "Order not found."}, 404)


@app.route("/analytics")
@login_required
def analytics():
    return render_template("analytics.html", active="analytics")


WAIT_MAX_MINUTES = 120      # an order "ready" after more than 2 hours was most likely forgotten, so it is left out of the wait figures


def hour_label(h):
    return f"{h % 12 or 12}{'am' if h < 12 else 'pm'}"


def split_top(tally, keep=5):
    """A tally as slices for a donut chart: the biggest few, the rest joined as "Other". Counts are cups."""
    total = sum(tally.values())
    if not total:
        return {"total": 0, "slices": []}
    ranked = sorted(tally.items(), key=lambda x: (-x[1], x[0]))
    head, rest = ranked[:keep], sum(c for _, c in ranked[keep:])
    if rest:
        head.append(("Other", rest))
    return {"total": total, "slices": [{"name": n, "count": c, "pct": round(c * 100 / total)} for n, c in head]}


def analytics_extra(db, only_me, me, year, month, own_only):
    """The busiest-hours chart, the day-and-hour grid, the wait times and new-versus-returning customers.
    Uses the same scope as the rest of the page: a customer's numbers come only from their own orders, and the two
    staff-only pieces (the grid, the customers split) are not even computed for a customer."""
    rows = db.execute("SELECT o.user_id, o.created_at, o.completed_at, o.pickup_at FROM orders o WHERE o.status = 'done'" + only_me, me).fetchall()
    def in_period(d):
        return d.year == year and (month == 0 or d.month == month)
    hours = [0] * 24
    grid = [[0] * 24 for _ in range(7)]
    waits, skipped, users = [], 0, set()
    for r in rows:
        d = to_local(r["created_at"])
        if not in_period(d):
            continue
        hours[d.hour] += 1
        grid[d.weekday()][d.hour] += 1
        users.add(r["user_id"])
        if r["completed_at"] and not r["pickup_at"]:      # a booked order waits on purpose, so it says nothing about speed
            m = (datetime.strptime(r["completed_at"], "%Y-%m-%d %H:%M:%S") - datetime.strptime(r["created_at"], "%Y-%m-%d %H:%M:%S")).total_seconds() / 60
            if 0 <= m <= WAIT_MAX_MINUTES:
                waits.append(m)
            else:
                skipped += 1
    peak = max(range(24), key=lambda h: (hours[h], -h)) if any(hours) else None
    by_hour = [{"label": hour_label(h), "tip": f"{hour_label(h)} to {hour_label((h + 1) % 24)}", "count": hours[h],
                "current": h == peak, "future": False} for h in range(24)]
    wait = None
    if waits:
        waits.sort()
        mid = len(waits) // 2
        median = waits[mid] if len(waits) % 2 else (waits[mid - 1] + waits[mid]) / 2
        wait = {"avg": round(sum(waits) / len(waits), 1), "median": round(median, 1), "n": len(waits), "skipped": skipped}
    heat, customers = None, None
    if not own_only:
        heat = {"days": [calendar.day_abbr[i] for i in range(7)], "rows": grid, "max": max(max(r) for r in grid)}
        first = {r["user_id"]: to_local(r["first"]) for r in db.execute(
            "SELECT user_id, MIN(created_at) AS first FROM orders WHERE status = 'done' GROUP BY user_id")}
        new = sum(1 for u in users if in_period(first[u]))
        customers = {"new": new, "returning": len(users) - new}
    return {"by_hour": by_hour, "heat": heat, "wait": wait, "customers": customers}


@app.route("/api/analytics")
@login_required
def api_analytics():
    """Completed-order counts per month (whole year) or per day (one month), in the shop's time.
    Admins see everyone's orders; any other customer sees ONLY their own. The scope comes from who is
    signed in - nothing in the request can widen it."""
    now = datetime.now(LOCAL_TZ)
    own_only = not g.user["is_admin"]      # customers see only their own orders (a distinct name: `mine` is used again below)
    only_me, me = (" AND o.user_id = ?", (g.user["id"],)) if own_only else ("", ())
    rows = get_db().execute(
        "SELECT o.created_at, COALESCE(SUM(CASE WHEN oi.food_id IS NULL THEN oi.quantity END), 0) AS drinks FROM orders o "
        "LEFT JOIN order_items oi ON oi.order_id = o.id WHERE o.status = 'done'" + only_me + " GROUP BY o.id",
        me).fetchall()
    placed = [(to_local(r["created_at"]), r["drinks"]) for r in rows]

    # Years with data, plus this year and the next two so future years can be browsed.
    years = sorted({d.year for d, _ in placed} | {now.year + i for i in range(3)})
    year = request.args.get("year", now.year, type=int)
    month = request.args.get("month", 0, type=int)
    if year not in years:
        year = now.year
    if not 0 <= month <= 12:
        month = 0

    mine = [(d, n) for d, n in placed if d.year == year and (month == 0 or d.month == month)]
    def make_series(y, m):
        """Bars for year y: 12 months when m == 0, otherwise the days of month m."""
        if m == 0:
            keys = list(range(1, 13))
            labels = [calendar.month_abbr[k] for k in keys]
            tips = [f"{calendar.month_name[k]} {y}" for k in keys]
            bucket = lambda d: d.month
            cur = now.month if y == now.year else None
            future = lambda k: y > now.year or (y == now.year and k > now.month)
        else:
            keys = list(range(1, calendar.monthrange(y, m)[1] + 1))
            labels = [str(k) for k in keys]
            tips = [f"{calendar.day_name[calendar.weekday(y, m, k)]} {k} {calendar.month_name[m]} {y}"
                    for k in keys]
            bucket = lambda d: d.day
            cur = now.day if (y == now.year and m == now.month) else None
            future = lambda k: ((y, m) > (now.year, now.month)
                                or ((y, m) == (now.year, now.month) and k > now.day))
        counts = {k: 0 for k in keys}
        for d, _ in placed:
            if d.year == y and (m == 0 or d.month == m):
                counts[bucket(d)] += 1
        return [{"label": labels[i], "tip": tips[i], "count": counts[k], "current": k == cur,
                 "future": future(k)} for i, k in enumerate(keys)]

    monthly = make_series(year, 0)
    # Daily chart: the chosen month; with "All months" use the current month (or the
    # latest month with orders, for a past year).
    if month:
        daily_month = month
    elif year == now.year:
        daily_month = now.month
    elif year > now.year:
        daily_month = 1
    else:
        with_orders = [d.month for d, _ in placed if d.year == year]
        daily_month = max(with_orders) if with_orders else 12
    daily = make_series(year, daily_month)
    series = monthly if month == 0 else daily   # the period the tiles describe

    # days in the period that have happened so far (for the daily average)
    if month == 0:
        start, end = datetime(year, 1, 1), datetime(year, 12, 31)
    else:
        start, end = datetime(year, month, 1), datetime(year, month, calendar.monthrange(year, month)[1])
    today = datetime(now.year, now.month, now.day)
    elapsed = 0 if today < start else ((min(end, today) - start).days + 1)
    total = len(mine)
    # Like-for-like comparison with the previous year / month (same number of days).
    if month == 0:
        pstart = date(year - 1, 1, 1)
        plen = 366 if calendar.isleap(year - 1) else 365
        prev_label = "same days last year"
    else:
        py, pm = (year, month - 1) if month > 1 else (year - 1, 12)
        pstart, plen = date(py, pm, 1), calendar.monthrange(py, pm)[1]
        prev_label = "same days last month"
    pdays = min(elapsed, plen)
    pend = pstart + timedelta(days=max(pdays, 1) - 1)
    prev = sum(1 for d, _ in placed if pstart <= d.date() <= pend) if pdays else 0
    top = max(series, key=lambda x: x["count"])
    # Most popular drinks and food in the selected period (completed orders, counted by quantity).
    drink_rows = get_db().execute(
        "SELECT o.created_at, oi.product_name, oi.quantity, oi.food_id, oi.milk_type_name, oi.size_name FROM order_items oi "
        "JOIN orders o ON o.id = oi.order_id WHERE o.status = 'done'" + only_me, me).fetchall()
    tally, food_tally = {}, {}
    milk_tally, size_tally, temp_tally = {}, {}, {"Hot": 0, "Iced": 0}
    for r in drink_rows:
        d = to_local(r["created_at"])
        if d.year == year and (month == 0 or d.month == month):
            t = food_tally if r["food_id"] else tally
            t[r["product_name"]] = t.get(r["product_name"], 0) + r["quantity"]
            if not r["food_id"]:      # drinks only: which milk, which size, hot or iced (iced = a drink whose name starts "Iced")
                if r["milk_type_name"]:
                    milk_tally[r["milk_type_name"]] = milk_tally.get(r["milk_type_name"], 0) + r["quantity"]
                if r["size_name"]:
                    size_tally[r["size_name"]] = size_tally.get(r["size_name"], 0) + r["quantity"]
                temp_tally["Iced" if r["product_name"].lower().startswith("iced") else "Hot"] += r["quantity"]

    def top_ten(t):
        total = sum(t.values())
        return [{"name": n, "count": c, "pct": round(c * 100 / total)}
                for n, c in sorted(t.items(), key=lambda x: (-x[1], x[0]))[:10]], total
    popular, drinks_total = top_ten(tally)
    popular_food, food_total = top_ten(food_tally)
    by_year = [{"label": str(y), "tip": str(y), "count": sum(1 for d, _ in placed if d.year == y),
                "current": y == now.year, "future": y > now.year} for y in sorted(years)]
    extra = analytics_extra(get_db(), only_me, me, year, month, own_only)
    return {
        "years": years, "year": year, "month": month,
        "month_names": list(calendar.month_name)[1:],
        "monthly": {"title": f"{'Your orders' if own_only else 'Orders'} per month in {year}", "series": monthly},
        "mine": own_only,
        "daily": {"title": f"{'Your orders' if own_only else 'Orders'} per day in {calendar.month_name[daily_month]} {year}",
                  "month": daily_month, "series": daily},
        "by_year": by_year,
        "popular": popular, "popular_total": drinks_total, "popular_kinds": len(tally),
        "popular_food": popular_food, "popular_food_total": food_total, "popular_food_kinds": len(food_tally),
        "by_hour": extra["by_hour"], "heat": extra["heat"], "wait": extra["wait"], "customers": extra["customers"],
        "milk": split_top(milk_tally), "sizes": split_top(size_tally),
        "temp": split_top(temp_tally) if temp_tally["Iced"] and temp_tally["Hot"] else None,
        "totals": {
            "orders": total, "drinks": sum(n for _, n in mine),
            "avg_per_day": round(total / elapsed, 2) if elapsed else 0,
            "busiest": top["tip"] if top["count"] else None, "busiest_count": top["count"],
            "prev": prev, "prev_label": prev_label,
        },
        "updated": fmt_local(datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), with_date=False),
    }


@app.errorhandler(403)
def forbidden(_e):
    return render_template("error.html", message="Admins only."), 403


def bootstrap_admin():
    """Cloud first start: if ADMIN_PASSWORD is set and there is no 'admin' account yet,
    create it (same account scripts/create-admin.sh makes locally). Never changes an existing one."""
    password = os.environ.get("ADMIN_PASSWORD")
    if not password:
        return
    with sqlite3.connect(DB_PATH) as db:
        if not db.execute("SELECT 1 FROM users WHERE username = 'admin'").fetchone():
            db.execute("INSERT INTO users (username, password_hash, name, mobile, is_admin, alerts_enabled)"
                       " VALUES ('admin', ?, 'admin', '', 1, 1)",
                       (generate_password_hash(password, method="pbkdf2:sha256:600000"),))


def announce_database():
    """Say which database this app is using, so a wrong one is obvious in the terminal / Cloud Run logs."""
    with sqlite3.connect(DB_PATH) as db:
        users = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        orders = db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    print(f"[prego] shop: {SHOP} | database: {DB_PATH} ({users} users, {orders} orders)", flush=True)
    # /app/data is where the live container keeps its database; the default is this folder's data/.
    # Anything else (usually a leftover PREGO_DATA_DIR from testing) means this is NOT your real data.
    # (scripts/start.sh <shop> keeps another shop's local data in data/<shop>/, which is also expected.)
    if DATA_DIR not in (os.path.join(BASE_DIR, "data"), os.path.join(BASE_DIR, "data", SHOP), "/app/data"):
        bar = "!" * 70
        print(f"{bar}\n[prego] WARNING: using a NON-STANDARD data folder: {DATA_DIR}\n"
              f"[prego] This is not your real database. If that is not on purpose, stop and run: unset PREGO_DATA_DIR\n{bar}",
              flush=True)


init_db()
bootstrap_admin()
announce_database()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8006)), debug=True)
