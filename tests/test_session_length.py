"""How long people stay signed in: staff keep a shop phone signed in for a week; a customer stays signed in for 30 days if they keep
the "Keep me signed in on this phone" box ticked (the default, and what registering does), otherwise for 2 hours."""
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import app as appmod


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


def test_a_real_customer_sign_in_without_the_keep_box_gets_two_hours(db, anon):
    from conftest import make_user, PASSWORD
    make_user(db, "cust2")
    r = anon.post("/login", data={"username": "cust2", "password": PASSWORD})
    assert r.status_code == 302
    h = hours_left(r)
    assert h is not None and 1.9 < h <= 2


DAY = 24 * 3600


def test_a_real_customer_sign_in_with_the_keep_box_gets_30_days(db, anon):
    from conftest import make_user, PASSWORD
    make_user(db, "cust3")
    r = anon.post("/login", data={"username": "cust3", "password": PASSWORD, "keep": "1"})
    assert r.status_code == 302
    h = hours_left(r)
    assert h is not None and 30 * 24 - 1 < h <= 30 * 24


def test_the_sign_in_page_offers_the_keep_box_ticked_by_default(anon):
    page = anon.get("/login").get_data(as_text=True)
    assert 'name="keep"' in page and 'name="keep" value="1" checked' in page


def test_registering_signs_the_customer_in_for_30_days(anon):
    r = anon.post("/register", data={"username": "newcust", "password": "Strong-Pass-2026!", "confirm": "Strong-Pass-2026!",
                                      "name": "New Cust", "mobile": "0412 345 678"})
    assert r.status_code == 302
    h = hours_left(r)
    assert h is not None and 30 * 24 - 1 < h <= 30 * 24


def test_a_kept_customer_is_still_signed_in_after_weeks_and_signed_out_after_a_month(customer):
    sam, _ = customer
    with sam.session_transaction() as s:
        s["keep"] = True
    assert sam.get("/place-order").status_code == 200
    with sam.session_transaction() as s:
        s["ts"] = int(time.time()) - 20 * DAY
    assert sam.get("/place-order").status_code == 200            # 20 days idle: still in
    with sam.session_transaction() as s:
        s["ts"] = int(time.time()) - 31 * DAY
    r = sam.get("/place-order")
    assert r.status_code == 302 and "/login" in r.headers["Location"]       # a replayed cookie after 31 days idle is refused


def test_a_customer_without_the_keep_box_is_still_signed_out_after_two_hours(customer):
    sam, _ = customer
    with sam.session_transaction() as s:
        s["ts"] = int(time.time()) - 3 * 3600
        s["keep"] = False
    r = sam.get("/place-order")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_each_visit_pushes_a_kept_sign_in_out_another_30_days(customer):
    sam, _ = customer
    keep_signed_in(sam)
    with sam.session_transaction() as s:
        s["keep"] = True
    h = hours_left(sam.get("/place-order"))
    assert h is not None and 30 * 24 - 1 < h <= 30 * 24


def test_changing_the_password_signs_a_kept_phone_out_everywhere_else(db, anon):
    from conftest import make_user, PASSWORD
    uid = make_user(db, "cust4")
    phone = appmod.app.test_client()
    assert phone.post("/login", data={"username": "cust4", "password": PASSWORD, "keep": "1"}).status_code == 302
    assert phone.get("/place-order").status_code == 200
    db.execute("UPDATE users SET pw_version = pw_version + 1 WHERE id = ?", (uid,))      # what a password change or a staff reset does
    db.commit()
    r = phone.get("/place-order")
    assert r.status_code == 302 and "/login" in r.headers["Location"]
