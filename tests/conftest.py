"""Shared test set-up.

SAFETY: the app opens its database the moment it is imported, so the data folder is pointed at a throwaway
temporary folder BEFORE the import below. The tests can never touch data/prego.db or any real database.
"""
import os
import shutil
import sqlite3
import sys
import tempfile

_TMP = tempfile.mkdtemp(prefix="prego-tests-")
os.environ["PREGO_DATA_DIR"] = _TMP
for var in ("REPLICA_URL", "ADMIN_PASSWORD", "REMINDER_TOKEN", "SECRET_KEY", "COOKIE_SECURE"):
    os.environ.pop(var, None)
os.environ["SHOP"] = "pregocafe"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest                                   # noqa: E402
from werkzeug.security import generate_password_hash   # noqa: E402

import app as appmod                            # noqa: E402

assert appmod.DATA_DIR == _TMP, "tests must run against the temporary database"

REAL_SHOP_CLOSED = appmod.shop_closed        # the genuine opening-hours check, for the tests that need it
PASSWORD = "Test-Pass-2026!"
_FAST_HASH = generate_password_hash(PASSWORD, method="pbkdf2:sha256:1000")   # quick to check; the real app uses 600000 rounds


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_TMP, ignore_errors=True)


# A copy of the freshly built database (menu only). Every test starts from it, so a test that edits the menu
# or its prices can never leak into the next one.
_BASELINE = sqlite3.connect(":memory:")
with sqlite3.connect(appmod.DB_PATH) as _src:
    _src.backup(_BASELINE)


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    """Every test starts with the menu only: no users, orders, favourites, settings or failed sign-ins,
    prices unset and switched off, and the shop on the standard plan."""
    live = sqlite3.connect(appmod.DB_PATH)
    _BASELINE.backup(live)
    live.close()
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "plan", "standard")
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "trial_ends", None)      # not a trial shop unless a test says so
    # the shop is "open" unless a test says otherwise, and no real push is ever attempted
    monkeypatch.setattr(appmod, "shop_closed", lambda *a, **k: False)
    monkeypatch.setattr(appmod, "notify_admins_async", lambda *a, **k: None)
    monkeypatch.setattr(appmod, "notify_customer_ready_async", lambda *a, **k: None)


@pytest.fixture
def db():
    conn = sqlite3.connect(appmod.DB_PATH)
    conn.row_factory = sqlite3.Row
    yield conn
    conn.close()


def make_user(db, username, admin=False, name=None, mobile="0412 345 678"):
    cur = db.execute("INSERT INTO users (username, password_hash, name, mobile, is_admin) VALUES (?,?,?,?,?)",
                     (username, _FAST_HASH, name or username.title(), "" if admin else mobile, int(admin)))
    db.commit()
    return cur.lastrowid


def sign_in(client, user_id):
    """Sign a test client in without going through /login (which is tested separately)."""
    with client.session_transaction() as s:
        s["user_id"] = user_id
        s["pwv"] = 0


@pytest.fixture
def anon():
    return appmod.app.test_client()


@pytest.fixture
def customer(db):
    """(client, user id) for a signed-in customer called 'sam'."""
    uid = make_user(db, "sam")
    c = appmod.app.test_client()
    sign_in(c, uid)
    return c, uid


@pytest.fixture
def admin(db):
    """(client, user id) for a signed-in admin called 'boss'."""
    uid = make_user(db, "boss", admin=True)
    c = appmod.app.test_client()
    sign_in(c, uid)
    return c, uid


@pytest.fixture
def menu(anon, customer):
    return customer[0].get("/api/menu").get_json()


def drink(menu, name="Latte", **over):
    """One cart line for the named drink, built from the real menu (default size, first milk)."""
    p = next(p for c in menu["categories"] for p in c["products"] if p["name"] == name)
    size = next((s for s in p["sizes"] if s["is_default"]), p["sizes"][0])
    line = {"product_id": p["id"], "size_id": size["id"], "quantity": 1}
    if p["milk_mode"] != "none":
        line["milk_type_id"] = menu["milk_types"][0]["id"]
    line.update(over)
    return line


def place(client, menu, name="Latte", comments="", **over):
    return client.post("/api/orders", json={"items": [drink(menu, name, **over)], "comments": comments})


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    """Print one clear overall verdict after the per-test results."""
    s = terminalreporter.stats
    passed, failed = len(s.get("passed", [])), len(s.get("failed", [])) + len(s.get("error", []))
    tr = terminalreporter
    if failed or exitstatus not in (0,):
        tr.write_sep("=", f"OVERALL: FAIL  ({failed} failed, {passed} passed) - do not deploy", red=True, bold=True)
    else:
        tr.write_sep("=", f"OVERALL: PASS  (all {passed} tests passed) - safe to deploy", green=True, bold=True)
