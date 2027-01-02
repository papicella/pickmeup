"""Pickup time: off until an admin switches it on; "make it now" is always the default; a booked order is for later today only,
is started shortly before its pickup time, and does not skew the wait statistics."""
from datetime import datetime, timedelta, timezone

import pytest

import app as appmod
from conftest import place


def turn_on(db):
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('pickup_times', '1')"); db.commit()


@pytest.fixture(autouse=True)
def no_hours(monkeypatch):
    """No set opening hours unless a test says so, so the tests do not depend on the time of day they run."""
    monkeypatch.setattr(appmod, "hours_schedule", lambda db=None: None)


def later(minutes):
    """'HH:MM' that many minutes from now (Melbourne), or skip the test if that is not still today."""
    t = datetime.now(appmod.LOCAL_TZ) + timedelta(minutes=minutes)
    if t.date() != datetime.now(appmod.LOCAL_TZ).date():
        pytest.skip("too close to midnight to book a time today")
    return t.strftime("%H:%M")


def book(client, menu, at, name="Latte"):
    body = {"items": [__import__("conftest").drink(menu, name)], "comments": "", "pickup": at}
    return client.post("/api/orders", json=body)


# ---------- the rules (fixed clock) ----------
NOW = datetime(2026, 12, 31, 8, 0, tzinfo=appmod.LOCAL_TZ)      # a Thursday, 8:00 am


def test_no_pickup_time_means_make_it_now(db):
    for raw in (None, "", "asap", False):
        assert appmod.parse_pickup(db, raw, NOW) == (None, None)


def test_a_pickup_time_is_refused_while_the_feature_is_off(db):
    pk, err = appmod.parse_pickup(db, "08:30", NOW)
    assert pk is None and "isn't taking pickup times" in err


def test_a_valid_time_today_is_stored_as_utc(db):
    turn_on(db)
    pk, err = appmod.parse_pickup(db, "08:30", NOW)
    assert err is None and pk == "2026-12-30 21:30:00"           # 8:30 am Melbourne (UTC+11) is 21:30 UTC the day before


@pytest.mark.parametrize("raw,fragment", [
    ("08:02", "too soon or has passed"), ("07:30", "too soon or has passed"),
    ("11:30", "up to 3 hours ahead"), ("25:00", "isn't valid"), ("8:30", "isn't valid"), ("soon", "isn't valid"), (830, "isn't valid")])
def test_bad_times_are_refused(db, raw, fragment):
    turn_on(db)
    pk, err = appmod.parse_pickup(db, raw, NOW)
    assert pk is None and fragment in err


def test_a_time_after_closing_is_refused(db, monkeypatch):
    turn_on(db)
    monkeypatch.setattr(appmod, "hours_schedule", lambda db=None: [(270, 9 * 60)] * 7)      # open 4:30 am to 9:00 am
    assert appmod.parse_pickup(db, "08:45", NOW)[1] is None
    assert "closed at that time" in appmod.parse_pickup(db, "09:30", NOW)[1]
    monkeypatch.setattr(appmod, "hours_schedule", lambda db=None: [None] * 7)               # closed all day
    assert "closed at that time" in appmod.parse_pickup(db, "08:45", NOW)[1]


def test_the_order_page_is_only_offered_times_when_it_is_on(db, monkeypatch):
    assert appmod.pickup_menu_config(db, NOW) == {"on": False}
    turn_on(db)
    cfg = appmod.pickup_menu_config(db, NOW)
    assert cfg["on"] and cfg["now_min"] == 480 and cfg["close_min"] == 1439 and cfg["step"] == 5
    monkeypatch.setattr(appmod, "hours_schedule", lambda db=None: [(270, 17 * 60)] * 7)
    assert appmod.pickup_menu_config(db, NOW)["close_min"] == 17 * 60
    monkeypatch.setattr(appmod, "hours_schedule", lambda db=None: [None] * 7)
    assert appmod.pickup_menu_config(db, NOW) == {"on": False}


# ---------- placing orders ----------
def test_orders_are_make_it_now_by_default(customer, db):
    turn_on(db)
    menu = customer[0].get("/api/menu").get_json()
    assert menu["pickup"]["on"] is True
    r = place(customer[0], menu)                                     # no pickup sent
    assert r.status_code == 201 and r.get_json()["pickup"] is None
    assert db.execute("SELECT pickup_at FROM orders").fetchone()[0] is None


def test_a_pickup_time_is_refused_when_the_shop_has_not_turned_it_on(customer):
    menu = customer[0].get("/api/menu").get_json()
    assert menu["pickup"] == {"on": False}
    r = book(customer[0], menu, later(30))
    assert r.status_code == 400 and "isn't taking pickup times" in r.get_json()["error"]


def test_a_booked_order_is_saved_with_its_time(customer, db):
    turn_on(db)
    menu = customer[0].get("/api/menu").get_json()
    at = later(30)
    r = book(customer[0], menu, at)
    assert r.status_code == 201 and r.get_json()["pickup"]
    assert db.execute("SELECT pickup_at FROM orders").fetchone()[0] is not None
    assert book(customer[0], menu, later(2)).status_code == 400      # too soon


# ---------- how booked orders sit in the lists ----------
def make_booked(db, user_id, minutes_ahead):
    """A pending order just placed, booked for that many minutes from now."""
    oid = db.execute("INSERT INTO orders (user_id, items) VALUES (?, 'Latte')", (user_id,)).lastrowid
    pk = (datetime.now(timezone.utc) + timedelta(minutes=minutes_ahead)).strftime("%Y-%m-%d %H:%M:%S")
    db.execute("UPDATE orders SET pickup_at=? WHERE id=?", (pk, oid)); db.commit()
    return oid


def test_staff_see_orders_in_start_order_and_booked_ones_are_labelled(admin, customer, db):
    booked = make_booked(db, customer[1], 60)                        # placed first, but wanted in an hour
    asap = db.execute("INSERT INTO orders (user_id, items) VALUES (?, 'Flat White')", (customer[1],)).lastrowid; db.commit()
    got = admin[0].get("/admin/api/orders").get_json()["orders"]
    assert [o["id"] for o in got] == [asap, booked]                  # the make-it-now order is first
    assert got[0]["pickup_at"] is None and got[1]["pickup_at"]
    start = datetime.strptime(got[1]["start_utc"], "%Y-%m-%dT%H:%M:%SZ")
    assert start > datetime.utcnow() + timedelta(minutes=45)         # staff start it about 10 minutes before pickup, not now


def test_a_booked_order_does_not_count_as_ahead_of_a_make_it_now_order(customer, db):
    make_booked(db, customer[1], 60)
    asap = db.execute("INSERT INTO orders (user_id, items) VALUES (?, 'Flat White')", (customer[1],)).lastrowid; db.commit()
    mine = {o["id"]: o for o in customer[0].get("/api/my-orders").get_json()["orders"]}
    assert mine[asap]["ahead"] == 0
    booked = next(o for o in mine.values() if o["pickup_at"])
    assert booked["ahead"] is None                                   # a booked order is told its time, not a queue position
    pend = customer[0].get("/api/home-status").get_json()["pending"]
    assert {p["id"]: p["pickup_at"] for p in pend}[asap] is None


def test_a_booked_order_that_is_due_counts_ahead_of_later_orders(customer, db):
    oid = make_booked(db, customer[1], 5)                            # starts (10 minutes before pickup) already
    asap = db.execute("INSERT INTO orders (user_id, items) VALUES (?, 'Flat White')", (customer[1],)).lastrowid; db.commit()
    mine = {o["id"]: o for o in customer[0].get("/api/my-orders").get_json()["orders"]}
    assert oid < asap and mine[asap]["ahead"] == 1


# ---------- still-waiting alerts, and the wait numbers ----------
def test_still_waiting_alerts_count_from_the_start_time_of_a_booked_order(customer, db):
    oid = make_booked(db, customer[1], 60)
    now = datetime.now(timezone.utc)
    assert appmod.run_repeat_alerts(db, now + timedelta(minutes=10), dry=True)["due"] == 0       # not due for ages
    assert appmod.run_repeat_alerts(db, now + timedelta(minutes=51), dry=True)["due"] == 0       # start-by time is 50 minutes out; under 2 minutes after it
    assert appmod.run_repeat_alerts(db, now + timedelta(minutes=52), dry=True)["due"] == 1       # 2 minutes after the start-by time
    plain = db.execute("INSERT INTO orders (user_id, items) VALUES (?, 'Black')", (customer[1],)).lastrowid; db.commit()
    assert appmod.run_repeat_alerts(db, now + timedelta(minutes=3), dry=True)["due"] == 1         # a normal order still alerts after 2 minutes
    assert oid != plain


def test_booked_orders_are_left_out_of_the_wait_numbers(customer, admin, db):
    base = datetime.now(timezone.utc) - timedelta(hours=1)
    fmt = "%Y-%m-%d %H:%M:%S"
    for i in range(6):                                               # six normal orders that took 5 minutes each
        db.execute("INSERT INTO orders (user_id, items, status, created_at, completed_at) VALUES (?, 'x', 'done', ?, ?)",
                   (customer[1], (base + timedelta(minutes=i)).strftime(fmt), (base + timedelta(minutes=i + 5)).strftime(fmt)))
    for i in range(6):                                               # six booked ones that sat for 40 minutes on purpose
        db.execute("INSERT INTO orders (user_id, items, status, created_at, completed_at, pickup_at) VALUES (?, 'x', 'done', ?, ?, ?)",
                   (customer[1], (base + timedelta(minutes=i)).strftime(fmt), (base + timedelta(minutes=i + 40)).strftime(fmt),
                    (base + timedelta(minutes=i + 40)).strftime(fmt)))
    db.commit()
    assert appmod.estimated_wait_min(db) == 5
    year = (base).astimezone(appmod.LOCAL_TZ).year
    wait = admin[0].get(f"/api/analytics?year={year}&month=0").get_json()["wait"]
    assert wait["n"] == 6 and wait["avg"] == 5.0                     # the six booked orders are not counted


# ---------- the admin switch ----------
def test_only_admins_can_switch_it(admin, customer, anon):
    assert admin[0].get("/admin/api/pickup").get_json() == {"enabled": False, "cap": 30}      # off, and the default slot cap
    assert customer[0].post("/admin/api/pickup", json={"enabled": True}).status_code in (302, 401, 403)
    assert anon.post("/admin/api/pickup", json={"enabled": True}).status_code in (302, 401, 403)
    assert admin[0].post("/admin/api/pickup", json={"enabled": "yes"}).status_code == 400
    assert admin[0].post("/admin/api/pickup", json={"enabled": True}).get_json() == {"enabled": True, "cap": 30}
    assert customer[0].get("/api/menu").get_json()["pickup"]["on"] is True
    assert admin[0].post("/admin/api/pickup", json={"enabled": False}).get_json() == {"enabled": False, "cap": 30}
    assert customer[0].get("/api/menu").get_json()["pickup"] == {"on": False}


def test_the_switch_explains_what_happens_and_what_to_do(admin, customer):
    page = admin[0].get("/settings/hours").data.decode()
    assert 'id="pickupToggle"' in page and "What happens when you turn it on" in page
    assert "What to do so it doesn" in page and "Keep the Counter screen on" in page
    assert "pickupToggle" not in customer[0].get("/home").data.decode()
