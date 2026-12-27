"""How long people stay signed in: staff keep a shop phone signed in for a week, customers for 2 hours."""
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime


def hours_left(resp):
    """Hours until the session cookie from this response expires (read from its Expires attribute)."""
    for h in resp.headers.getlist("Set-Cookie"):
        if h.startswith("session=") and "Expires=" in h:
            exp = parsedate_to_datetime(h.split("Expires=")[1].split(";")[0])
            return (exp - datetime.now(timezone.utc)).total_seconds() / 3600
    return None


def keep_signed_in(client):
    """The test sign-in is a plain session; a real sign-in marks it permanent, which is what sets the expiry."""
    with client.session_transaction() as s:
        s.permanent = True


def test_a_staff_session_lasts_a_week(admin):
    boss, _ = admin
    keep_signed_in(boss)
    h = hours_left(boss.get("/admin"))
    assert h is not None and 7 * 24 - 1 < h <= 7 * 24


def test_a_customer_session_lasts_two_hours(customer):
    sam, _ = customer
    keep_signed_in(sam)
    h = hours_left(sam.get("/place-order"))
    assert h is not None and 1.9 < h <= 2


def test_a_customer_idle_for_over_two_hours_is_signed_out_even_if_the_cookie_is_replayed(customer):
    sam, _ = customer
    assert sam.get("/place-order").status_code == 200
    with sam.session_transaction() as s:
        s["ts"] = int(time.time()) - 3 * 3600
    r = sam.get("/place-order")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_staff_idle_for_a_few_days_stay_signed_in(admin):
    boss, _ = admin
    assert boss.get("/admin").status_code == 200
    with boss.session_transaction() as s:
        s["ts"] = int(time.time()) - 3 * 24 * 3600
    assert boss.get("/admin").status_code == 200


def test_a_real_staff_sign_in_gets_the_week_straight_away(db, anon):
    from conftest import make_user, PASSWORD
    make_user(db, "boss2", admin=True)
    r = anon.post("/login", data={"username": "boss2", "password": PASSWORD})
    assert r.status_code == 302
    h = hours_left(r)
    assert h is not None and 7 * 24 - 1 < h <= 7 * 24


def test_a_real_customer_sign_in_gets_two_hours(db, anon):
    from conftest import make_user, PASSWORD
    make_user(db, "cust2")
    r = anon.post("/login", data={"username": "cust2", "password": PASSWORD})
    assert r.status_code == 302
    h = hours_left(r)
    assert h is not None and 1.9 < h <= 2
