"""Placing an order: the server re-checks everything the browser sends."""
import app as appmod
from conftest import drink, make_user, place


def test_menu_has_drinks_and_options(customer):
    c, _ = customer
    m = c.get("/api/menu").get_json()
    names = [p["name"] for cat in m["categories"] for p in cat["products"]]
    assert "Latte" in names and "Flat White" in names
    assert m["milk_types"] and m["sugars"] and m["flavours"]


def test_place_a_valid_order(customer, menu, db):
    c, uid = customer
    r = place(c, menu, "Latte", comments="  extra   hot please ")
    assert r.status_code == 201
    body = r.get_json()
    assert body["comments"] == "extra hot please"               # whitespace tidied
    assert "Latte" in body["summary"]
    order = db.execute("SELECT * FROM orders WHERE id=?", (body["order_id"],)).fetchone()
    assert order["user_id"] == uid and order["status"] == "new"
    item = db.execute("SELECT * FROM order_items WHERE order_id=?", (order["id"],)).fetchone()
    assert item["product_name"] == "Latte" and item["quantity"] == 1       # names are copied onto the order


def test_extras_are_saved_with_the_order(customer, menu, db):
    c, _ = customer
    p = next(p for cat in menu["categories"] for p in cat["products"] if p["name"] == "Latte")
    extra = p["extras"][0]
    r = place(c, menu, "Latte", extra_ids=[extra["id"]])
    assert r.status_code == 201
    saved = db.execute("SELECT extra_name FROM order_item_extras").fetchall()
    assert [x["extra_name"] for x in saved] == [extra["name"]]


def test_empty_or_oversized_cart_is_refused(customer, menu):
    c, _ = customer
    assert c.post("/api/orders", json={"items": []}).status_code == 400
    assert c.post("/api/orders", json={}).status_code == 400
    assert c.post("/api/orders", json={"items": [drink(menu)] * 31}).status_code == 400


def test_bad_items_are_refused(customer, menu):
    c, _ = customer
    good = drink(menu)
    assert c.post("/api/orders", json={"items": [{**good, "product_id": 999999}]}).status_code == 400
    assert c.post("/api/orders", json={"items": [{**good, "size_id": 999999}]}).status_code == 400
    assert c.post("/api/orders", json={"items": [{**good, "quantity": 0}]}).status_code == 400
    assert c.post("/api/orders", json={"items": [{**good, "quantity": 21}]}).status_code == 400
    assert c.post("/api/orders", json={"items": [{**good, "extra_ids": [999999]}]}).status_code == 400
    assert c.post("/api/orders", json={"items": [{**good, "milk_type_id": 999999}]}).status_code == 400
    assert c.post("/api/orders", json={"items": ["not an object"]}).status_code == 400


def test_milk_is_required_for_a_milk_drink(customer, menu):
    c, _ = customer
    line = drink(menu, "Latte")
    del line["milk_type_id"]
    r = c.post("/api/orders", json={"items": [line]})
    assert r.status_code == 400 and "milk" in r.get_json()["error"].lower()


def test_no_milk_drink_ignores_a_milk_choice(customer, menu, db):
    c, _ = customer
    r = place(c, menu, "Short black", milk_type_id=menu["milk_types"][0]["id"])
    assert r.status_code == 201
    assert db.execute("SELECT milk_type_id FROM order_items").fetchone()[0] is None


def test_comment_length_is_limited(customer, menu):
    c, _ = customer
    assert place(c, menu, comments="x" * (appmod.COMMENT_MAX + 1)).status_code == 400
    assert place(c, menu, comments="x" * appmod.COMMENT_MAX).status_code == 201


def test_ordering_is_blocked_while_paused(customer, admin, menu):
    boss, _ = admin
    boss.post("/admin/api/ordering", json={"paused": True, "message": "Back soon"})
    c, _ = customer
    r = place(c, menu)
    assert r.status_code == 503 and r.get_json()["paused"] is True and r.get_json()["message"] == "Back soon"
    boss.post("/admin/api/ordering", json={"paused": False})
    assert place(c, menu).status_code == 201


def test_staff_can_still_order_while_paused(admin, menu):
    boss, _ = admin
    boss.post("/admin/api/ordering", json={"paused": True})
    assert place(boss, menu).status_code == 201


def test_ordering_is_blocked_outside_opening_hours(customer, menu, monkeypatch):
    monkeypatch.setattr(appmod, "shop_closed", lambda *a, **k: True)
    c, _ = customer
    r = place(c, menu)
    assert r.status_code == 503 and r.get_json()["closed"] is True


def test_customer_limit_of_orders_waiting(customer, menu):
    c, _ = customer
    for _ in range(appmod.ORDER_MAX_WAITING):
        assert place(c, menu).status_code == 201
    assert place(c, menu).status_code == 429


def test_staff_are_not_limited(admin, menu):
    boss, _ = admin
    for _ in range(appmod.ORDER_MAX_WAITING + 2):
        assert place(boss, menu).status_code == 201


def test_my_orders_only_shows_my_own(customer, menu, db):
    c, _ = customer
    other = appmod.app.test_client()
    from conftest import sign_in
    sign_in(other, make_user(db, "alex"))
    place(c, menu, "Latte")
    place(other, menu, "Cappuccino")
    mine = c.get("/api/my-orders").get_json()
    assert mine["total"] == 1
    assert mine["orders"][0]["items"][0]["name"] == "Latte"


def test_my_orders_pages_in_twenties(customer, db):
    c, uid = customer
    for _ in range(25):
        db.execute("INSERT INTO orders (user_id, items, status) VALUES (?, 'x', 'done')", (uid,))
    db.commit()
    p1 = c.get("/api/my-orders?page=1").get_json()
    p2 = c.get("/api/my-orders?page=2").get_json()
    assert (len(p1["orders"]), len(p2["orders"]), p1["pages"]) == (20, 5, 2)
    assert c.get("/api/my-orders?page=99").get_json()["page"] == 2     # out-of-range pages are clamped


def test_reorder_only_for_completed_orders(customer, menu, db):
    c, _ = customer
    oid = place(c, menu).get_json()["order_id"]
    assert c.post(f"/api/orders/{oid}/reorder").status_code == 400          # still pending
    db.execute("UPDATE orders SET status='done'")
    db.commit()
    r = c.post(f"/api/orders/{oid}/reorder")
    assert r.status_code == 201 and r.get_json()["order_id"] != oid


def test_cannot_reorder_someone_elses_order(customer, menu, db):
    c, _ = customer
    other_id = make_user(db, "alex")
    db.execute("INSERT INTO orders (user_id, items, status) VALUES (?, 'x', 'done')", (other_id,))
    db.commit()
    assert c.post("/api/orders/1/reorder").status_code == 404


def test_new_order_is_announced_to_admin_phones(customer, menu, monkeypatch):
    sent = []
    monkeypatch.setattr(appmod, "notify_admins_async", lambda title, body, tag=None: sent.append((title, body, tag)))
    c, _ = customer
    oid = place(c, menu).get_json()["order_id"]
    assert sent and sent[0][0] == f"New order #{oid}" and "Latte" in sent[0][1]
