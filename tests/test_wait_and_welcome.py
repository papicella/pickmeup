"""Estimated wait ("usually ready in about N min") and the friendlier Home welcome for customers."""
from datetime import datetime, timedelta, timezone

import app as appmod
from conftest import place

TZ = appmod.LOCAL_TZ


def utc(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def done_order(db, client, menu, minutes, placed):
    """Place an order, then make it finished `minutes` after it was placed at the aware time `placed`."""
    oid = place(client, menu).get_json()["order_id"]
    db.execute("UPDATE orders SET status='done', created_at=?, completed_at=? WHERE id=?",
               (utc(placed), utc(placed + timedelta(minutes=minutes)), oid))
    db.commit()
    return oid


NOW = datetime(2026, 12, 21, 9, 0, tzinfo=TZ)        # a Monday, 9:00 in Melbourne


def fill(db, client, menu, waits, hours_ago=1):
    for i, w in enumerate(waits):
        done_order(db, client, menu, w, NOW - timedelta(days=1 + i // 3, hours=hours_ago))


def test_no_estimate_without_enough_history(customer, menu, db):
    assert appmod.estimated_wait_min(db, NOW) is None
    fill(db, customer[0], menu, [4, 5, 6, 5])           # four orders is not enough
    assert appmod.estimated_wait_min(db, NOW) is None


def test_the_estimate_is_the_middle_wait_in_whole_minutes(customer, menu, db):
    fill(db, customer[0], menu, [3, 4, 5, 6, 7])
    assert appmod.estimated_wait_min(db, NOW) == 5
    fill(db, customer[0], menu, [20])                  # one slow order barely moves a median
    assert appmod.estimated_wait_min(db, NOW) in (5, 6)


def test_forgotten_orders_and_old_orders_are_ignored(customer, menu, db):
    fill(db, customer[0], menu, [4, 4, 4, 4, 4])
    for _ in range(4):
        done_order(db, customer[0], menu, 300, NOW - timedelta(days=2))             # five hours: forgotten, not a wait
    for _ in range(6):
        done_order(db, customer[0], menu, 30, NOW - timedelta(days=60))             # two months old
    assert appmod.estimated_wait_min(db, NOW) == 4


def test_orders_at_this_time_of_day_count_more_when_there_are_enough(customer, menu, db):
    fill(db, customer[0], menu, [10] * 5, hours_ago=0)        # placed around 9:00: the rush
    for i in range(6):
        done_order(db, customer[0], menu, 3, NOW - timedelta(days=1 + i, hours=5))      # quiet afternoon orders
    assert appmod.estimated_wait_min(db, NOW) == 10                                   # the 9am figure, not the all-day one
    assert appmod.estimated_wait_min(db, NOW.replace(hour=14)) == 3


def test_a_shaky_long_wait_is_not_shown(customer, menu, db):
    fill(db, customer[0], menu, [50] * 6)
    assert appmod.estimated_wait_min(db, NOW) is None


def test_the_menu_and_status_apis_carry_the_estimate(customer, menu, db):
    c, _ = customer
    assert c.get("/api/menu").get_json()["estimate_min"] is None
    fill(db, c, menu, [6] * 6)
    assert c.get("/api/menu").get_json()["estimate_min"] == 6
    pending = place(c, menu).get_json()["order_id"]
    assert pending
    assert c.get("/api/home-status").get_json()["estimate_min"] == 6
    assert c.get("/api/my-orders").get_json()["estimate_min"] == 6


def test_no_estimate_is_sent_when_nothing_is_waiting(customer, menu, db):
    fill(db, customer[0], menu, [6] * 6)
    assert customer[0].get("/api/home-status").get_json()["estimate_min"] is None
    assert customer[0].get("/api/my-orders").get_json()["estimate_min"] is None


def test_a_customer_only_sees_the_shops_number_not_other_peoples_orders(customer, admin, menu, db):
    fill(db, admin[0], menu, [7] * 6)
    assert customer[0].get("/api/menu").get_json()["estimate_min"] == 7       # the shop's usual wait, whoever's orders made it


# ---------- the Home welcome ----------
def test_greeting_follows_melbourne_time_of_day():
    at = lambda h: datetime(2026, 12, 21, h, 0, tzinfo=TZ)
    assert appmod.friendly_greeting("Sam", at(9)) == "Good morning, Sam"
    assert appmod.friendly_greeting("Sam", at(12)) == "Good afternoon, Sam"
    assert appmod.friendly_greeting("Sam", at(16)) == "Good afternoon, Sam"
    assert appmod.friendly_greeting("Sam", at(18)) == "Good evening, Sam"
    assert appmod.friendly_greeting("Sam", at(23)) == "Hi, Sam"
    assert appmod.friendly_greeting("Sam", at(3)) == "Hi, Sam"


def test_customers_get_the_friendly_welcome(customer):
    page = customer[0].get("/home").get_data(as_text=True)
    assert 'class="hi"' in page and ("Good morning, Sam" in page or "Good afternoon, Sam" in page
                                     or "Good evening, Sam" in page or "Hi, Sam" in page)
    assert "welcome to" not in page
    assert 'class="ask"' in page and "What are we having today?" in page


def test_a_customer_without_a_usual_gets_the_tip_and_one_with_a_usual_does_not(customer, menu):
    c, _ = customer
    assert "Set as my usual" in c.get("/home").get_data(as_text=True)
    fav = c.post("/api/favorites", json={"name": "Mine", "items": [
        {"product_id": menu["categories"][0]["products"][0]["id"],
         "size_id": menu["categories"][0]["products"][0]["sizes"][0]["id"], "quantity": 1,
         **({"milk_type_id": menu["milk_types"][0]["id"]} if menu["categories"][0]["products"][0]["milk_mode"] != "none" else {})}]})
    assert fav.status_code == 201
    assert c.post(f"/api/favorites/{fav.get_json()['id']}/usual").status_code == 200
    page = c.get("/home").get_data(as_text=True)
    assert "Set as my usual" not in page and "orderUsual" in page


def test_the_admins_home_keeps_its_own_greeting(admin):
    page = admin[0].get("/home").get_data(as_text=True)
    assert "Hi Boss, welcome to" in page
    assert 'class="ask"' not in page and "Set as my usual" not in page


def test_a_shop_with_its_own_greeting_keeps_it_for_customers(customer, monkeypatch):
    monkeypatch.setitem(appmod.SHOP_SETTINGS["welcome"], "greeting", "G'day {first_name}, welcome to")
    assert "G&#39;day Sam, welcome to" in customer[0].get("/home").get_data(as_text=True) \
        or "G'day Sam, welcome to" in customer[0].get("/home").get_data(as_text=True)
