"""Food on the Menu & Prices tab: a name, a price and an optional description. Needs Plus (the price is required)."""
import app as appmod


def go_plus(monkeypatch):
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "plan", "plus")


def snap(boss):
    return boss.get("/admin/api/prices").get_json()


def add(boss, **over):
    body = {"name": "Ham & cheese toastie", "price_cents": 850, "description": "On sourdough"}
    body.update(over)
    return boss.post("/admin/api/food", json=body)


def test_food_starts_empty(admin):
    boss, _ = admin
    s = snap(boss)
    assert s["food"] == [] and s["removed_food"] == []


def test_a_plus_cafe_can_add_food_with_a_description(admin, monkeypatch):
    boss, _ = admin
    go_plus(monkeypatch)
    r = add(boss)
    assert r.status_code == 201
    item = r.get_json()["food"][0]
    assert (item["name"], item["price_cents"], item["description"]) == ("Ham & cheese toastie", 850, "On sourdough")


def test_the_description_is_optional(admin, monkeypatch):
    boss, _ = admin
    go_plus(monkeypatch)
    r = add(boss, description="")
    assert r.status_code == 201 and r.get_json()["food"][0]["description"] == ""
    r = boss.post("/admin/api/food", json={"name": "Muffin", "price_cents": 450})
    assert r.status_code == 201


def test_a_zero_price_is_allowed_but_no_price_is_not(admin, monkeypatch):
    boss, _ = admin
    go_plus(monkeypatch)
    assert add(boss, name="Free cookie", price_cents=0).status_code == 201
    assert add(boss, name="Mystery", price_cents=None).status_code == 400
    assert boss.post("/admin/api/food", json={"name": "Mystery two"}).status_code == 400
    assert [f["name"] for f in snap(boss)["food"]] == ["Free cookie"]


def test_bad_food_is_refused_and_nothing_is_saved(admin, monkeypatch):
    boss, _ = admin
    go_plus(monkeypatch)
    assert add(boss, name="  ").status_code == 400
    assert add(boss, name="x" * 41).status_code == 400
    assert add(boss, price_cents=-1).status_code == 400
    assert add(boss, price_cents=10_000_000).status_code == 400
    assert add(boss, price_cents="8.50").status_code == 400
    assert add(boss, description="d" * 201).status_code == 400
    assert snap(boss)["food"] == []


def test_a_starter_cafe_cannot_add_food(admin):
    boss, _ = admin
    r = add(boss)
    assert r.status_code == 403 and r.get_json()["upgrade"] is True
    assert snap(boss)["food"] == []


def test_the_same_food_name_twice_is_refused_even_in_other_case(admin, monkeypatch):
    boss, _ = admin
    go_plus(monkeypatch)
    assert add(boss).status_code == 201
    assert add(boss, name="HAM & CHEESE TOASTIE").status_code == 400


def test_remove_and_bring_back(admin, monkeypatch):
    boss, _ = admin
    go_plus(monkeypatch)
    fid = add(boss).get_json()["food"][0]["id"]
    s = boss.post(f"/admin/api/food/{fid}", json={"active": False}).get_json()
    assert s["food"] == [] and [f["name"] for f in s["removed_food"]] == ["Ham & cheese toastie"]
    assert add(boss).status_code == 400                      # its name is in the Removed list
    s = boss.post(f"/admin/api/food/{fid}", json={"active": True}).get_json()
    assert len(s["food"]) == 1 and s["removed_food"] == []


def test_an_unknown_food_item_is_a_clean_error(admin):
    boss, _ = admin
    assert boss.post("/admin/api/food/9999", json={"active": False}).status_code == 400


def test_customers_cannot_use_the_food_routes(customer, monkeypatch):
    sam, _ = customer
    go_plus(monkeypatch)
    assert sam.post("/admin/api/food", json={"name": "Pie", "price_cents": 500}).status_code in (302, 401, 403)


def test_food_does_not_change_the_drinks_menu_or_the_prices_switch(admin, customer, monkeypatch):
    boss, _ = admin
    sam, _ = customer
    go_plus(monkeypatch)
    before = sam.get("/api/menu").get_json()["categories"]
    missing = snap(boss)["missing"]
    add(boss)
    assert sam.get("/api/menu").get_json()["categories"] == before
    assert snap(boss)["missing"] == missing


def test_the_prices_page_has_the_two_tabs(admin):
    boss, _ = admin
    html = boss.get("/prices").get_data(as_text=True)
    assert 'data-tab="coffee"' in html and 'data-tab="food"' in html


def test_customers_get_the_food_on_the_menu_without_prices_while_prices_are_off(admin, customer, monkeypatch):
    boss, _ = admin
    sam, _ = customer
    go_plus(monkeypatch)
    assert sam.get("/api/menu").get_json()["food"] == []              # nothing yet: the pill stays greyed out
    add(boss)
    food = sam.get("/api/menu").get_json()["food"]
    assert [f["name"] for f in food] == ["Ham & cheese toastie"] and food[0]["description"] == "On sourdough"
    assert "price_cents" not in food[0]                                # prices are off, so no price leaves the server


def test_food_prices_reach_customers_only_when_prices_are_showing(admin, customer, monkeypatch):
    from test_drinks import fill_all
    boss, _ = admin
    sam, _ = customer
    go_plus(monkeypatch)
    add(boss)
    assert fill_all(boss).status_code == 200
    assert boss.post("/admin/api/prices/enabled", json={"enabled": True}).status_code == 200
    assert sam.get("/api/menu").get_json()["food"][0]["price_cents"] == 850
    boss.post("/admin/api/prices/enabled", json={"enabled": False})
    assert "price_cents" not in sam.get("/api/menu").get_json()["food"][0]


def test_removed_food_disappears_from_the_customer_menu(admin, customer, monkeypatch):
    boss, _ = admin
    sam, _ = customer
    go_plus(monkeypatch)
    fid = add(boss).get_json()["food"][0]["id"]
    boss.post(f"/admin/api/food/{fid}", json={"active": False})
    assert sam.get("/api/menu").get_json()["food"] == []


# ---- ordering food: one order can hold drinks and food ----
from conftest import drink, place


def food_menu(boss, customer, monkeypatch, **over):
    go_plus(monkeypatch)
    add(boss, **over)
    return customer[0].get("/api/menu").get_json()


def food_line(menu, qty=1):
    return {"food_id": menu["food"][0]["id"], "quantity": qty}


def test_a_drink_and_food_go_in_one_order(admin, customer, monkeypatch, db):
    boss, _ = admin
    sam, _ = customer
    menu = food_menu(boss, customer, monkeypatch)
    r = sam.post("/api/orders", json={"items": [drink(menu), food_line(menu, 2)]})
    assert r.status_code == 201
    assert r.get_json()["summary"].endswith("2 x Ham & cheese toastie")           # no empty brackets after a food line
    rows = db.execute("SELECT product_name, quantity, food_id, product_id, size_id FROM order_items "
                      "WHERE order_id=? ORDER BY id", (r.get_json()["order_id"],)).fetchall()
    assert [(x["product_name"], x["quantity"]) for x in rows] == [("Latte", 1), ("Ham & cheese toastie", 2)]
    assert rows[0]["food_id"] is None and rows[1]["food_id"] is not None and rows[1]["product_id"] is None


def test_the_staff_see_food_lines_in_the_order(admin, customer, monkeypatch):
    boss, _ = admin
    sam, _ = customer
    menu = food_menu(boss, customer, monkeypatch)
    sam.post("/api/orders", json={"items": [drink(menu), food_line(menu, 2)]})
    order = boss.get("/admin/api/orders?status=new").get_json()["orders"][0]
    lines = [(l["qty"], l["name"]) for l in order["items"]]
    assert lines == [(1, "Latte"), (2, "Ham & cheese toastie")]
    assert order["items"][1]["options"] == []                       # a food line has no size, milk or extras


def test_food_alone_makes_an_order(admin, customer, monkeypatch):
    boss, _ = admin
    menu = food_menu(boss, customer, monkeypatch)
    assert customer[0].post("/api/orders", json={"items": [food_line(menu)]}).status_code == 201


def test_bad_food_lines_are_refused(admin, customer, monkeypatch):
    boss, _ = admin
    sam, _ = customer
    menu = food_menu(boss, customer, monkeypatch)
    fid = menu["food"][0]["id"]
    for bad in ({"food_id": fid, "quantity": 0}, {"food_id": fid, "quantity": 21}, {"food_id": fid, "quantity": "x"},
                {"food_id": 9999, "quantity": 1}, {"food_id": "abc", "quantity": 1}):
        assert sam.post("/api/orders", json={"items": [bad]}).status_code == 400, bad


def test_removed_food_cannot_be_ordered(admin, customer, monkeypatch):
    boss, _ = admin
    sam, _ = customer
    menu = food_menu(boss, customer, monkeypatch)
    boss.post(f"/admin/api/food/{menu['food'][0]['id']}", json={"active": False})
    r = sam.post("/api/orders", json={"items": [food_line(menu)]})
    assert r.status_code == 400 and "no longer available" in r.get_json()["error"]


def test_food_is_priced_into_the_order_total_when_prices_show(admin, customer, monkeypatch):
    from test_drinks import fill_all
    boss, _ = admin
    sam, _ = customer
    menu = food_menu(boss, customer, monkeypatch)
    assert "total" not in sam.post("/api/orders", json={"items": [food_line(menu, 2)]}).get_json()    # prices off: no money
    fill_all(boss)
    boss.post("/admin/api/prices/enabled", json={"enabled": True})
    menu = sam.get("/api/menu").get_json()
    r = sam.post("/api/orders", json={"items": [food_line(menu, 2)]}).get_json()
    assert r["total"] == "$17.00"                                                  # 2 x $8.50
    boss.post("/admin/api/prices/enabled", json={"enabled": False})


def test_a_saved_food_price_does_not_change_when_the_food_price_changes_later(admin, customer, monkeypatch, db):
    from test_drinks import fill_all
    boss, _ = admin
    sam, _ = customer
    menu = food_menu(boss, customer, monkeypatch)
    fill_all(boss)
    boss.post("/admin/api/prices/enabled", json={"enabled": True})
    oid = sam.post("/api/orders", json={"items": [food_line(sam.get("/api/menu").get_json())]}).get_json()["order_id"]
    db.execute("UPDATE food_items SET price_cents=999")
    db.commit()
    assert db.execute("SELECT line_cents FROM order_items WHERE order_id=?", (oid,)).fetchone()["line_cents"] == 850


def test_food_can_be_saved_in_a_favourite_and_ordered_again(admin, customer, monkeypatch):
    boss, _ = admin
    sam, _ = customer
    menu = food_menu(boss, customer, monkeypatch)
    r = sam.post("/api/favorites", json={"name": "Brekkie", "items": [drink(menu), food_line(menu)]})
    assert r.status_code == 201
    fav = sam.get("/api/favorites").get_json()["favorites"][0]
    assert fav["available"] and [i["name"] for i in fav["items"]] == ["Latte", "Ham & cheese toastie"]
    assert sam.post(f"/api/favorites/{fav['id']}/order").status_code == 201
    boss.post(f"/admin/api/food/{menu['food'][0]['id']}", json={"active": False})
    assert sam.get("/api/favorites").get_json()["favorites"][0]["available"] is False       # food gone: the favourite says so


def test_a_completed_order_with_food_can_be_reordered(admin, customer, monkeypatch, db):
    boss, _ = admin
    sam, _ = customer
    menu = food_menu(boss, customer, monkeypatch)
    oid = sam.post("/api/orders", json={"items": [drink(menu), food_line(menu)]}).get_json()["order_id"]
    db.execute("UPDATE orders SET status='done'")
    db.commit()
    r = sam.post(f"/api/orders/{oid}/reorder")
    assert r.status_code == 201 and "Ham & cheese toastie" in r.get_json()["summary"]


def test_food_is_not_counted_as_a_drink(admin, customer, monkeypatch):
    boss, _ = admin
    sam, _ = customer
    menu = food_menu(boss, customer, monkeypatch)
    sam.post("/api/orders", json={"items": [drink(menu), food_line(menu, 3)]})
    assert boss.get("/admin/api/orders?status=new").get_json()["today"]["drinks"] == 1


def test_the_new_favourite_sheet_has_a_greyed_out_food_pill(customer):
    sam, _ = customer
    html = sam.get("/favourites").get_data(as_text=True)
    assert '<li class="soon" id="favTabFood" aria-disabled="true">Food</li>' in html and 'id="favFood"' in html


def test_food_lines_are_flagged_so_the_pages_draw_a_plate_not_a_cup(admin, customer, monkeypatch):
    boss, _ = admin
    sam, _ = customer
    menu = food_menu(boss, customer, monkeypatch)
    sam.post("/api/orders", json={"items": [drink(menu), food_line(menu)]})
    staff = boss.get("/admin/api/orders?status=new").get_json()["orders"][0]["items"]
    assert [bool(l.get("food")) for l in staff] == [False, True]
    mine = sam.get("/api/my-orders").get_json()["orders"][0]["items"]
    assert [bool(l.get("food")) for l in mine] == [False, True]
    sam.post("/api/favorites", json={"name": "Brekkie", "items": [drink(menu), food_line(menu)]})
    fav = sam.get("/api/favorites").get_json()["favorites"][0]["items"]
    assert [bool(l.get("food")) for l in fav] == [False, True]
