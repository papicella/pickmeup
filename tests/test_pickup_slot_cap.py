"""Pickup slot cap: each pickup time is a 5-minute slot that holds a limited number of booked orders (the owner's number, 30 by
default, settable only while pickup times are on). A full slot is refused for customers and shown as Full; staff can still book it."""
from datetime import datetime, timedelta, timezone

import pytest

import app as appmod
from conftest import drink

NOW = datetime(2026, 12, 31, 8, 0, tzinfo=appmod.LOCAL_TZ)      # a Thursday, 8:00 am


@pytest.fixture(autouse=True)
def no_hours(monkeypatch):
    monkeypatch.setattr(appmod, "hours_schedule", lambda db=None: None)


def turn_on(db):
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('pickup_times', '1')"); db.commit()


def set_cap(db, n):
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('pickup_slot_cap', ?)", (str(n),)); db.commit()


def book_direct(db, hhmm, n=1):
    """n orders already booked for that time today (as the fixed clock sees it)."""
    h, m = int(hhmm[:2]), int(hhmm[3:])
    at = NOW.replace(hour=h, minute=m).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    for _ in range(n):
        db.execute("INSERT INTO orders (user_id, items, pickup_at) VALUES (1, 'x', ?)", (at,))
    db.commit()


# ---------- the number ----------
def test_the_default_is_30(db):
    assert appmod.pickup_slot_cap(db) == 30


def test_bad_stored_numbers_fall_back_to_30(db):
    for bad in ("0", "100", "-3", "abc", ""):
        set_cap(db, bad)
        assert appmod.pickup_slot_cap(db) == 30


def test_only_admins_can_set_it_and_only_while_pickup_is_on(admin, customer, db):
    boss, _ = admin
    sam, _ = customer
    assert boss.post("/admin/api/pickup", json={"cap": 10}).status_code == 400          # pickup times are off: no number
    assert "on first" in boss.post("/admin/api/pickup", json={"cap": 10}).get_json()["error"]
    turn_on(db)
    r = boss.post("/admin/api/pickup", json={"cap": 10})
    assert r.status_code == 200 and r.get_json() == {"enabled": True, "cap": 10}
    assert appmod.pickup_slot_cap(db) == 10
    assert sam.post("/admin/api/pickup", json={"cap": 2}).status_code in (302, 401, 403)
    assert appmod.pickup_slot_cap(db) == 10


@pytest.mark.parametrize("bad", [0, 100, -1, 2.5, "12", None, True, [3]])
def test_bad_numbers_are_refused(admin, db, bad):
    boss, _ = admin
    turn_on(db)
    r = boss.post("/admin/api/pickup", json={"cap": bad})
    assert r.status_code == 400 and "whole number" in r.get_json()["error"]
    assert appmod.pickup_slot_cap(db) == 30


def test_turning_it_on_and_setting_the_number_together(admin, db):
    boss, _ = admin
    r = boss.post("/admin/api/pickup", json={"enabled": True, "cap": 6})
    assert r.status_code == 200 and r.get_json() == {"enabled": True, "cap": 6}
    assert boss.post("/admin/api/pickup", json={}).status_code == 400                   # still needs on or off
    assert boss.get("/admin/api/pickup").get_json() == {"enabled": True, "cap": 6}


def test_the_settings_page_shows_the_box_only_while_it_is_on(admin, db):
    boss, _ = admin
    page = boss.get("/settings/hours").get_data(as_text=True)
    assert 'id="capBox" hidden' in page
    turn_on(db)
    page = boss.get("/settings/hours").get_data(as_text=True)
    assert 'id="capBox"' in page and 'id="capBox" hidden' not in page and 'value="30"' in page


# ---------- the rule ----------
def test_a_slot_with_room_is_accepted(db):
    turn_on(db); set_cap(db, 2)
    book_direct(db, "08:30")
    assert appmod.parse_pickup(db, "08:30", NOW)[1] is None


def test_a_full_slot_is_refused_for_customers(db):
    turn_on(db); set_cap(db, 2)
    book_direct(db, "08:30", 2)
    pickup, err = appmod.parse_pickup(db, "08:30", NOW)
    assert pickup is None and "full" in err


def test_a_slot_is_five_minutes_wide(db):
    turn_on(db); set_cap(db, 2)
    book_direct(db, "08:30"); book_direct(db, "08:34")                                  # both in the 8:30 slot
    assert "full" in appmod.parse_pickup(db, "08:32", NOW)[1]
    assert appmod.parse_pickup(db, "08:35", NOW)[1] is None                             # the next slot is empty
    assert appmod.parse_pickup(db, "08:25", NOW)[1] is None


def test_staff_can_still_book_a_full_slot(db):
    turn_on(db); set_cap(db, 1)
    book_direct(db, "08:30")
    assert "full" in appmod.parse_pickup(db, "08:30", NOW)[1]
    assert appmod.parse_pickup(db, "08:30", NOW, staff=True)[1] is None


def test_as_soon_as_possible_orders_never_count(db):
    turn_on(db); set_cap(db, 1)
    db.execute("INSERT INTO orders (user_id, items) VALUES (1, 'x')"); db.commit()      # no pickup time
    book_direct(db, "08:30", 0)
    assert appmod.slot_booked(db, NOW.replace(minute=30)) == 0
    assert appmod.parse_pickup(db, "asap", NOW) == (None, None)


def test_the_cap_follows_the_owners_number(db):
    turn_on(db)
    book_direct(db, "08:30", 29)
    assert appmod.parse_pickup(db, "08:30", NOW)[1] is None                             # 30 is the default: one place left
    book_direct(db, "08:30")
    assert "full" in appmod.parse_pickup(db, "08:30", NOW)[1]
    set_cap(db, 31)
    assert appmod.parse_pickup(db, "08:30", NOW)[1] is None


# ---------- what the order page is told, and real orders ----------
def test_the_menu_lists_the_full_slots(db):
    turn_on(db); set_cap(db, 2)
    book_direct(db, "08:30", 2); book_direct(db, "09:05", 1)
    cfg = appmod.pickup_menu_config(db, NOW)
    assert cfg["cap"] == 2 and cfg["full"] == [8 * 60 + 30]                             # 9:05 still has room


def test_a_customer_cannot_book_a_full_slot_but_staff_can(admin, customer, db):
    boss, _ = admin
    sam, _ = customer
    turn_on(db); set_cap(db, 1)
    menu = sam.get("/api/menu").get_json()
    t = datetime.now(appmod.LOCAL_TZ) + timedelta(minutes=40)
    if t.date() != datetime.now(appmod.LOCAL_TZ).date():
        pytest.skip("too close to midnight to book a time today")
    at = t.strftime("%H:%M")
    body = {"items": [drink(menu)], "comments": "", "pickup": at}
    assert sam.post("/api/orders", json=body).status_code == 201
    again = sam.post("/api/orders", json=body)
    assert again.status_code == 400 and "full" in again.get_json()["error"]
    assert boss.post("/api/orders", json=body).status_code == 201                       # staff still can
    assert sam.get("/api/menu").get_json()["pickup"]["full"]                            # and the page now marks it
