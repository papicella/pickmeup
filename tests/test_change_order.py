"""'Change and order': a past order comes back as cart lines the Place Order page can load and edit."""
from conftest import drink, place


def finish(boss, oid):
    assert boss.post(f"/admin/api/orders/{oid}/status", json={"status": "done"}).status_code == 200


def test_a_finished_order_comes_back_as_cart_lines(customer, admin, menu):
    sam, _ = customer
    oid = place(sam, menu, "Latte", comments="no sugar please", quantity=6).get_json()["order_id"]
    finish(admin[0], oid)
    d = sam.get(f"/api/orders/{oid}/cart").get_json()
    assert d["skipped"] == 0 and d["comments"] == "no sugar please"
    line = d["lines"][0]
    assert line["name"] == "Latte" and line["qty"] == 6 and line["productId"] and line["sizeId"]
    assert isinstance(line["extras"], list)


def test_the_cart_lines_can_be_sent_straight_back_as_an_order(customer, admin, menu):
    sam, _ = customer
    oid = place(sam, menu, quantity=3).get_json()["order_id"]
    finish(admin[0], oid)
    line = sam.get(f"/api/orders/{oid}/cart").get_json()["lines"][0]
    payload = {"product_id": line["productId"], "size_id": line["sizeId"], "milk_type_id": line["milkId"],
               "milk_amount_id": line["amountId"], "sugar_id": line["sugarId"], "flavour_id": line["flavourId"],
               "extra_ids": [e["id"] for e in line["extras"]], "quantity": 15}      # changed from 3 to 15
    r = sam.post("/api/orders", json={"items": [payload]})
    assert r.status_code == 201


def test_only_completed_orders_can_be_loaded(customer, menu):
    sam, _ = customer
    oid = place(sam, menu).get_json()["order_id"]                  # still waiting
    assert sam.get(f"/api/orders/{oid}/cart").status_code == 400


def test_nobody_can_load_someone_elses_order(customer, admin, menu):
    sam, _ = customer
    oid = place(sam, menu).get_json()["order_id"]
    finish(admin[0], oid)
    assert admin[0].get(f"/api/orders/{oid}/cart").status_code == 404      # not the admin's own order


def test_a_retired_item_is_left_out_and_counted(customer, admin, menu, db):
    sam, _ = customer
    r = sam.post("/api/orders", json={"items": [drink(menu, "Latte"), drink(menu, "Flat White")]})
    oid = r.get_json()["order_id"]
    finish(admin[0], oid)
    db.execute("UPDATE products SET active=0 WHERE name='Flat White'")
    db.commit()
    d = sam.get(f"/api/orders/{oid}/cart").get_json()
    assert d["skipped"] == 1 and [l["name"] for l in d["lines"]] == ["Latte"]
