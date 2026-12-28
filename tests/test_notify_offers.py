"""One-tap notification offers for customers: the reminder slot on Home, and who gets the script."""
from conftest import drink, place


def make_usual(client, menu):
    r = client.post("/api/favorites", json={"name": "My latte", "items": [drink(menu)]})
    assert r.status_code == 201
    assert client.post(f"/api/favorites/{r.get_json()['id']}/usual").get_json()["usual"] is True


def finish(boss, order_id):
    assert boss.post(f"/admin/api/orders/{order_id}/status", json={"status": "done"}).status_code == 200


def test_no_reminder_offer_before_a_usual_and_a_finished_order(customer, admin, menu):
    sam, _ = customer
    assert b'id="remAsk"' not in sam.get("/home").data
    make_usual(sam, menu)
    assert b'id="remAsk"' not in sam.get("/home").data            # a usual but no finished order yet
    oid = place(sam, menu).get_json()["order_id"]
    assert b'id="remAsk"' not in sam.get("/home").data            # ordered but not collected


def test_reminder_offer_appears_once_they_have_a_usual_and_a_finished_order(customer, admin, menu):
    sam, _ = customer
    make_usual(sam, menu)
    finish(admin[0], place(sam, menu).get_json()["order_id"])
    page = sam.get("/home").get_data(as_text=True)
    assert 'id="remAsk"' in page and 'data-when="at ' in page


def test_no_usual_means_no_reminder_offer(customer, admin, menu):
    sam, _ = customer
    finish(admin[0], place(sam, menu).get_json()["order_id"])
    assert b'id="remAsk"' not in sam.get("/home").data


def test_the_offers_script_loads_for_customers_and_never_for_staff(customer, admin):
    assert b"notify_ask.js" in customer[0].get("/home").data
    assert b"notify_ask.js" not in admin[0].get("/home").data


def test_customers_get_the_two_alert_badges_and_staff_do_not(customer, admin):
    page = customer[0].get("/home").get_data(as_text=True)
    assert 'id="pillReady"' in page and 'id="pillRem"' in page and "/alerts" in page
    assert 'id="pillReady"' not in admin[0].get("/home").get_data(as_text=True)
