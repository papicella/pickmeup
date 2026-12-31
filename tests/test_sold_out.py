"""Sold out today: only admins can mark a drink or food item sold out; customers can't order it until midnight (Melbourne)."""
from datetime import datetime, timedelta

import app as appmod
from conftest import drink, place


def pid(menu, name="Latte"):
    return next(p["id"] for c in menu["categories"] for p in c["products"] if p["name"] == name)


def mark(boss, kind, item_id, sold=True):
    return boss.post("/admin/api/sold-out", json={"kind": kind, "id": item_id, "sold_out": sold})


def add_food(boss, monkeypatch, name="Muffin"):
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "plan", "plus")
    return boss.post("/admin/api/food", json={"name": name, "price_cents": 450}).get_json()["food"][-1]["id"]


def test_nothing_is_sold_out_to_begin_with(admin, customer):
    menu = customer[0].get("/api/menu").get_json()
    assert not any(p.get("sold_out") for c in menu["categories"] for p in c["products"])
    assert place(customer[0], menu).status_code == 201


def test_admin_marks_a_drink_sold_out_and_customers_cannot_order_it(admin, customer):
    boss, sam = admin[0], customer[0]
    menu = sam.get("/api/menu").get_json()
    assert mark(boss, "drink", pid(menu)).status_code == 200
    again = sam.get("/api/menu").get_json()
    latte = next(p for c in again["categories"] for p in c["products"] if p["name"] == "Latte")
    assert latte["sold_out"] is True                                   # the page greys it out
    others = [p for c in again["categories"] for p in c["products"] if p["name"] != "Latte"]
    assert not any(p.get("sold_out") for p in others)                  # nothing else is flagged
    r = place(sam, menu)
    assert r.status_code == 400 and "Latte is sold out today" in r.get_json()["error"]
    assert place(sam, menu, "Flat White").status_code == 201           # everything else still works


def test_putting_it_back_lets_customers_order_again(admin, customer):
    boss, sam = admin[0], customer[0]
    menu = sam.get("/api/menu").get_json()
    mark(boss, "drink", pid(menu))
    assert place(sam, menu).status_code == 400
    assert mark(boss, "drink", pid(menu), False).status_code == 200
    assert place(sam, menu).status_code == 201


def test_food_can_be_sold_out_too(admin, customer, monkeypatch):
    boss, sam = admin[0], customer[0]
    fid = add_food(boss, monkeypatch)
    assert mark(boss, "food", fid).status_code == 200
    menu = sam.get("/api/menu").get_json()
    assert next(f for f in menu["food"] if f["id"] == fid)["sold_out"] is True
    r = sam.post("/api/orders", json={"items": [{"food_id": fid, "quantity": 1}], "comments": ""})
    assert r.status_code == 400 and "Muffin is sold out today" in r.get_json()["error"]
    mark(boss, "food", fid, False)
    assert sam.post("/api/orders", json={"items": [{"food_id": fid, "quantity": 1}], "comments": ""}).status_code == 201


def test_it_resets_at_midnight(admin, customer, db):
    boss, sam = admin[0], customer[0]
    menu = sam.get("/api/menu").get_json()
    mark(boss, "drink", pid(menu))
    yesterday = (datetime.now(appmod.LOCAL_TZ) - timedelta(days=1)).strftime("%Y-%m-%d")
    db.execute("UPDATE sold_out SET day=?", (yesterday,)); db.commit()   # as if it was marked yesterday
    assert place(sam, menu).status_code == 201
    latte = next(p for c in sam.get("/api/menu").get_json()["categories"] for p in c["products"] if p["name"] == "Latte")
    assert not latte.get("sold_out")


def test_only_admins_can_set_it(admin, customer, anon):
    menu = customer[0].get("/api/menu").get_json()
    assert mark(customer[0], "drink", pid(menu)).status_code in (302, 401, 403)
    assert mark(anon, "drink", pid(menu)).status_code in (302, 401, 403)
    assert place(customer[0], menu).status_code == 201                  # and nothing was marked


def test_bad_requests_are_refused(admin):
    boss = admin[0]
    assert mark(boss, "drink", 99999).status_code == 404
    assert mark(boss, "pizza", 1).status_code == 400
    assert boss.post("/admin/api/sold-out", json={"kind": "drink", "id": "x", "sold_out": True}).status_code == 400
    assert boss.post("/admin/api/sold-out", json={"kind": "drink", "id": 1, "sold_out": "yes"}).status_code == 400


def test_the_menu_page_data_shows_what_is_sold_out_and_can_clear_all(admin, customer):
    boss = admin[0]
    menu = customer[0].get("/api/menu").get_json()
    mark(boss, "drink", pid(menu)); mark(boss, "drink", pid(menu, "Flat White"))
    snap = boss.get("/admin/api/prices").get_json()
    assert sorted(d["name"] for d in snap["drinks"] if d["sold_out"]) == ["Flat White", "Latte"]
    assert snap["sold_out_count"] == 2
    cleared = boss.post("/admin/api/sold-out", json={"clear": True}).get_json()
    assert cleared["sold_out_count"] == 0 and not any(d["sold_out"] for d in cleared["drinks"])
    assert place(customer[0], menu).status_code == 201


def test_a_usual_with_a_sold_out_drink_is_refused_with_a_clear_message(admin, customer):
    boss, sam = admin[0], customer[0]
    menu = sam.get("/api/menu").get_json()
    mark(boss, "drink", pid(menu))
    r = sam.post("/api/orders", json={"items": [drink(menu)], "comments": ""})
    assert r.status_code == 400 and "sold out today" in r.get_json()["error"]
