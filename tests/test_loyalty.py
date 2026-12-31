"""Loyalty card: off by default, Plus only, one stamp per coffee in a completed order, free drink redeemed on an order."""
import pytest

import app as appmod
from conftest import drink, place


@pytest.fixture
def plus(monkeypatch):
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "plan", "plus")


def switch(boss, on=True, target=5):
    return boss.post("/admin/api/loyalty", json={"enabled": on, "target": target})


def complete(boss, order_id):
    assert boss.post(f"/admin/api/orders/{order_id}/status", json={"status": "done"}).status_code == 200


def earn(boss, sam, menu, n):
    for _ in range(n):
        complete(boss, place(sam, menu).get_json()["order_id"])


def card(sam):
    return sam.get("/api/loyalty").get_json()


# ---------- the switch ----------
def test_off_by_default_even_on_plus(plus, customer, admin):
    sam, _ = customer
    assert card(sam) == {"enabled": False}
    assert admin[0].get("/admin/api/loyalty").get_json()["enabled"] is False
    assert b"loyaltyCard" not in sam.get("/home").data


def test_a_standard_shop_cannot_switch_it_on(customer, admin):
    boss, _ = admin
    r = switch(boss)
    assert r.status_code == 403 and "Plus" in r.get_json()["error"] and r.get_json()["upgrade"] is True
    assert card(customer[0]) == {"enabled": False}
    assert switch(boss, on=False).status_code == 200            # off is always fine


def test_a_standard_shop_stays_off_even_if_the_setting_says_on(customer, db):
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('loyalty_enabled', '1')")
    db.commit()
    assert card(customer[0]) == {"enabled": False}


def test_only_admins_can_change_it(plus, customer):
    sam, _ = customer
    assert sam.post("/admin/api/loyalty", json={"enabled": True}).status_code in (302, 401, 403)
    assert sam.get("/admin/api/loyalty").status_code in (302, 401, 403)


def test_the_target_must_be_a_sensible_number(plus, admin):
    boss, _ = admin
    for bad in (0, 3, 9, 10.0, 20, "ten", True):
        assert switch(boss, target=bad).status_code == 400
    for good in (5, 8, 10, 15):
        assert switch(boss, target=good).get_json()["target"] == good


def test_works_with_prices_off_and_prices_on(plus, admin, customer, menu, db):
    boss, _ = admin
    sam, _ = customer
    switch(boss)
    assert card(sam)["enabled"] is True                         # prices are off here
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('prices_enabled', '1')")
    db.commit()
    assert card(sam)["enabled"] is True


# ---------- stamps ----------
def test_a_stamp_needs_a_completed_drink_order(plus, admin, customer, menu):
    boss, _ = admin
    sam, _ = customer
    switch(boss)
    oid = place(sam, menu).get_json()["order_id"]
    assert card(sam)["stamps"] == 0                              # still waiting: no stamp yet
    complete(boss, oid)
    c = card(sam)
    assert (c["stamps"], c["target"], c["to_go"], c["available"]) == (1, 5, 4, 0)
    assert "1 of 5" in sam.get("/home").get_data(as_text=True)


def test_food_only_orders_earn_nothing(plus, admin, customer, menu):
    boss, _ = admin
    sam, _ = customer
    switch(boss)
    boss.post("/admin/api/food", json={"name": "Muffin", "price_cents": 450})
    food = sam.get("/api/menu").get_json()["food"][0]
    r = sam.post("/api/orders", json={"items": [{"food_id": food["id"], "quantity": 1}]})
    complete(boss, r.get_json()["order_id"])
    assert card(sam)["stamps"] == 0


def test_orders_from_before_it_was_switched_on_do_not_count(plus, admin, customer, menu, db):
    boss, _ = admin
    sam, _ = customer
    oid = place(sam, menu).get_json()["order_id"]
    complete(boss, oid)
    db.execute("UPDATE orders SET completed_at='2020-01-01 00:00:00'")
    db.commit()
    switch(boss)
    assert card(sam)["stamps"] == 0


def test_the_card_fills_then_a_free_drink_is_ready(plus, admin, customer, menu):
    boss, _ = admin
    sam, _ = customer
    switch(boss)
    earn(boss, sam, menu, 5)
    c = card(sam)
    assert c["available"] == 1 and c["stamps"] == 0
    html = sam.get("/home").get_data(as_text=True)
    assert "Your next drink is free" in html


# ---------- using it ----------
def free_order(sam, menu, **extra):
    return sam.post("/api/orders", json={"items": [drink(menu), drink(menu, "Cappuccino")], "free_drink": True, **extra})


def test_using_a_free_drink_marks_the_order_and_spends_the_reward(plus, admin, customer, menu):
    boss, _ = admin
    sam, _ = customer
    switch(boss)
    earn(boss, sam, menu, 5)
    r = free_order(sam, menu)
    assert r.status_code == 201 and r.get_json()["free_drink"] is True
    assert card(sam)["available"] == 0                           # spent straight away
    orders = boss.get("/admin/api/orders?status=new").get_json()["orders"]
    o = orders[0]
    assert o["free_drink"] is True
    assert [i.get("free", False) for i in o["items"]] == [True, False]     # the first drink is the free one
    mine = sam.get("/api/my-orders").get_json()["orders"][0]
    assert mine["free_drink"] is True


def test_it_cannot_be_used_twice(plus, admin, customer, menu):
    boss, _ = admin
    sam, _ = customer
    switch(boss)
    earn(boss, sam, menu, 5)
    assert free_order(sam, menu).status_code == 201
    r = free_order(sam, menu)
    assert r.status_code == 400 and "free drink" in r.get_json()["error"]


def test_it_cannot_be_used_before_it_is_earned(plus, admin, customer, menu):
    boss, _ = admin
    sam, _ = customer
    switch(boss)
    earn(boss, sam, menu, 4)
    assert free_order(sam, menu).status_code == 400


def test_the_free_cup_earns_no_stamp_but_the_other_cup_in_that_order_does(plus, admin, customer, menu):
    boss, _ = admin
    sam, _ = customer
    switch(boss)
    earn(boss, sam, menu, 5)
    complete(boss, free_order(sam, menu).get_json()["order_id"])   # a latte (free) plus a cappuccino (earns a stamp)
    assert card(sam)["stamps"] == 1
    earn(boss, sam, menu, 3)
    assert card(sam)["stamps"] == 4


def test_every_coffee_earns_a_stamp_so_three_coffees_are_three_stamps(plus, admin, customer, menu):
    boss, _ = admin
    sam, _ = customer
    switch(boss)
    complete(boss, place(sam, menu, quantity=3).get_json()["order_id"])
    c = card(sam)
    assert (c["stamps"], c["to_go"], c["available"]) == (3, 2, 0)
    assert "3 of 5" in sam.get("/home").get_data(as_text=True)


def test_two_different_drinks_in_one_order_count_one_stamp_each(plus, admin, customer, menu):
    boss, _ = admin
    sam, _ = customer
    switch(boss)
    r = sam.post("/api/orders", json={"items": [drink(menu), drink(menu, "Cappuccino", quantity=2)]})
    complete(boss, r.get_json()["order_id"])
    assert card(sam)["stamps"] == 3


def test_one_big_order_can_earn_a_free_drink_with_stamps_left_over(plus, admin, customer, menu):
    boss, _ = admin
    sam, _ = customer
    switch(boss)                                     # target 5
    complete(boss, place(sam, menu, quantity=7).get_json()["order_id"])
    c = card(sam)
    assert c["available"] == 1 and c["stamps"] == 0  # the free drink is ready; the 2 left over show once it is used
    complete(boss, free_order(sam, menu).get_json()["order_id"])
    assert card(sam)["stamps"] == 3                  # 2 left over + the cappuccino in the free order


def test_it_needs_a_drink_in_the_order(plus, admin, customer, menu):
    boss, _ = admin
    sam, _ = customer
    switch(boss)
    boss.post("/admin/api/food", json={"name": "Muffin", "price_cents": 450})
    earn(boss, sam, menu, 5)
    food = sam.get("/api/menu").get_json()["food"][0]
    r = sam.post("/api/orders", json={"items": [{"food_id": food["id"], "quantity": 1}], "free_drink": True})
    assert r.status_code == 400
    assert card(sam)["available"] == 1                           # nothing was spent


def test_ignoring_the_box_leaves_the_reward_for_later(plus, admin, customer, menu):
    boss, _ = admin
    sam, _ = customer
    switch(boss)
    earn(boss, sam, menu, 5)
    assert place(sam, menu).status_code == 201
    assert card(sam)["available"] == 1


def test_a_free_drink_cannot_be_asked_for_when_the_card_is_off(plus, customer, menu):
    sam, _ = customer
    r = sam.post("/api/orders", json={"items": [drink(menu)], "free_drink": True})
    assert r.status_code == 400


def test_the_usual_can_be_ordered_free(plus, admin, customer, menu):
    boss, _ = admin
    sam, _ = customer
    switch(boss)
    fav = sam.post("/api/favorites", json={"name": "My usual", "items": [drink(menu)]}).get_json()
    earn(boss, sam, menu, 5)
    r = sam.post(f"/api/favorites/{fav['id']}/order", json={"free_drink": True})
    assert r.status_code == 201 and r.get_json()["free_drink"] is True
    assert card(sam)["available"] == 0


def test_one_customers_stamps_are_not_anothers(plus, admin, customer, menu, db):
    from conftest import make_user, sign_in
    boss, _ = admin
    sam, _ = customer
    switch(boss)
    other = appmod.app.test_client()
    sign_in(other, make_user(db, "kim"))
    earn(boss, sam, menu, 5)
    assert card(other)["stamps"] == 0 and card(other)["available"] == 0


def test_a_free_drink_comes_off_the_total_when_prices_show(plus, admin, customer, menu, db):
    boss, _ = admin
    sam, _ = customer
    switch(boss)
    earn(boss, sam, menu, 5)
    oid = free_order(sam, menu).get_json()["order_id"]
    for row in db.execute("SELECT id FROM order_items WHERE order_id=?", (oid,)).fetchall():
        db.execute("UPDATE order_items SET line_cents=500 WHERE id=?", (row["id"],))
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('prices_enabled', '1')")
    db.commit()
    o = boss.get("/admin/api/orders?status=new").get_json()["orders"][0]
    assert [i["cents"] for i in o["items"]] == [0, 500]
    assert o["total"] == "$5.00"


def test_the_settings_page_shows_the_loyalty_card_for_admins_only(plus, admin, customer):
    assert b"loyaltyAdmin" in admin[0].get("/settings").data
    assert b"loyaltyAdmin" not in customer[0].get("/settings").data


# ---------- explaining the offer to a customer who has no stamp yet ----------
def test_a_new_customer_sees_what_the_card_is_for(plus, admin, customer):
    boss, _ = admin
    sam, _ = customer
    switch(boss, target=10)
    page = sam.get("/home").get_data(as_text=True)
    assert "A free drink every 10 coffees" in page and "loy-demo" in page
    assert "Order and start my card" in page


def test_the_explainer_goes_once_they_have_a_stamp(plus, admin, customer, menu):
    boss, _ = admin
    sam, _ = customer
    switch(boss, target=5)
    earn(boss, sam, menu, 1)
    page = sam.get("/home").get_data(as_text=True)
    assert "loy-demo" not in page and "1 of 5" in page


def test_the_explainer_follows_the_shops_target(plus, admin, customer):
    boss, _ = admin
    switch(boss, target=8)
    assert "A free drink every 8 coffees" in customer[0].get("/home").get_data(as_text=True)


def test_sign_in_and_register_show_the_offer_when_the_card_is_on(plus, admin, anon):
    boss, _ = admin
    switch(boss, target=10)
    for path in ("/register", "/login"):
        assert "A free drink every 10 coffees" in anon.get(path).get_data(as_text=True)


def test_sign_in_and_register_say_nothing_when_the_card_is_off(plus, anon):
    for path in ("/register", "/login"):
        assert "drink is free" not in anon.get(path).get_data(as_text=True)


def test_admin_home_has_no_loyalty_card_but_settings_has_a_preview(plus, admin, customer):
    switch(admin[0], True, 10)
    assert b'id="loyaltyCard"' not in admin[0].get("/home").data     # admins manage it, customers see it
    assert b'id="loyaltyCard"' in customer[0].get("/home").data
    page = admin[0].get("/settings").data
    assert b'id="loyPreview"' in page and b"loyPrevDots" in page


def test_admin_home_leads_with_a_button_to_the_orders_page(admin, customer):
    page = admin[0].get("/home").data
    assert b'id="goOrders"' in page and b'href="/admin"' in page
    assert b'id="goCounter"' in page and b'href="/counter"' in page      # and one to the counter screen
    other = customer[0].get("/home").data
    assert b'id="goOrders"' not in other and b'id="goCounter"' not in other

