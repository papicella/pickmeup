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


def test_a_plus_cafe_can_add_food_with_no_price_until_prices_are_on(admin, monkeypatch):
    boss, _ = admin
    go_plus(monkeypatch)
    assert add(boss, name="Free cookie", price_cents=0).status_code == 201          # $0.00 is a price
    r = add(boss, name="Muffin", price_cents=None)
    assert r.status_code == 201
    prices = {f["name"]: f["price_cents"] for f in r.get_json()["food"]}
    assert prices == {"Free cookie": 0, "Muffin": None}
    assert "Muffin (food)" in snap(boss)["missing"] and "Free cookie (food)" not in snap(boss)["missing"]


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


def test_a_starter_cafe_can_add_food_but_not_a_price(admin):
    boss, _ = admin
    r = add(boss, price_cents=None)
    assert r.status_code == 201 and r.get_json()["food"][0]["price_cents"] is None
    r = add(boss, name="Pie", price_cents=500)
    assert r.status_code == 403 and r.get_json()["upgrade"] is True
    assert [f["name"] for f in snap(boss)["food"]] == ["Ham & cheese toastie"]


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


# ---- food for every cafe: the price is optional, and Plus sets prices when it turns them on ----
def test_a_starter_cafe_customers_see_and_order_food_with_no_prices(admin, customer):
    boss, _ = admin
    sam, _ = customer
    add(boss, price_cents=None)
    menu = sam.get("/api/menu").get_json()
    assert [f["name"] for f in menu["food"]] == ["Ham & cheese toastie"] and "price_cents" not in menu["food"][0]
    r = sam.post("/api/orders", json={"items": [drink(menu), food_line(menu, 2)]})
    assert r.status_code == 201 and "total" not in r.get_json()


def test_food_without_a_price_holds_the_prices_switch_back_until_it_has_one(admin, monkeypatch):
    from test_drinks import fill_all
    boss, _ = admin
    go_plus(monkeypatch)
    fid = add(boss, price_cents=None).get_json()["food"][0]["id"]
    assert fill_all(boss).status_code == 200
    r = boss.post("/admin/api/prices/enabled", json={"enabled": True})
    assert r.status_code == 400 and r.get_json()["missing"] == ["Ham & cheese toastie (food)"]
    assert boss.post(f"/admin/api/food/{fid}", json={"edit": {"name": "Ham & cheese toastie", "price_cents": 850}}).status_code == 200
    assert boss.post("/admin/api/prices/enabled", json={"enabled": True}).status_code == 200


def test_while_prices_show_new_food_needs_a_price_and_a_price_cannot_be_cleared(admin, monkeypatch):
    from test_drinks import fill_all
    boss, _ = admin
    go_plus(monkeypatch)
    fid = add(boss).get_json()["food"][0]["id"]
    fill_all(boss)
    assert boss.post("/admin/api/prices/enabled", json={"enabled": True}).status_code == 200
    assert add(boss, name="Scone", price_cents=None).status_code == 400
    assert boss.post(f"/admin/api/food/{fid}", json={"edit": {"name": "Toastie", "price_cents": None}}).status_code == 400
    assert add(boss, name="Scone", price_cents=400).status_code == 201
    boss.post("/admin/api/prices/enabled", json={"enabled": False})


# ---- editing food ----
def edit_food(boss, fid, **fields):
    body = {"name": "Ham & cheese toastie", "description": "On sourdough", "price_cents": 850}
    body.update(fields)
    return boss.post(f"/admin/api/food/{fid}", json={"edit": body})


def test_edit_food_changes_name_description_and_price(admin, monkeypatch):
    boss, _ = admin
    go_plus(monkeypatch)
    fid = add(boss).get_json()["food"][0]["id"]
    r = edit_food(boss, fid, name="Cheese toastie", description="", price_cents=900)
    assert r.status_code == 200
    item = r.get_json()["food"][0]
    assert (item["name"], item["description"], item["price_cents"]) == ("Cheese toastie", "", 900)


def test_edit_food_keeps_the_same_name_and_refuses_another_items_name(admin, monkeypatch):
    boss, _ = admin
    go_plus(monkeypatch)
    a = add(boss).get_json()["food"][0]["id"]
    add(boss, name="Muffin", price_cents=450)
    assert edit_food(boss, a, description="New").status_code == 200                  # its own name is fine
    assert edit_food(boss, a, name="muffin").status_code == 400                      # another item's name is not
    assert [f["name"] for f in snap(boss)["food"]] == ["Ham & cheese toastie", "Muffin"]


def test_a_bad_edit_changes_nothing(admin, monkeypatch):
    boss, _ = admin
    go_plus(monkeypatch)
    fid = add(boss).get_json()["food"][0]["id"]
    for bad in ({"name": "  "}, {"name": "x" * 41}, {"price_cents": -5}, {"price_cents": "9"}, {"description": "d" * 201}):
        assert edit_food(boss, fid, **bad).status_code == 400, bad
    item = snap(boss)["food"][0]
    assert (item["name"], item["description"], item["price_cents"]) == ("Ham & cheese toastie", "On sourdough", 850)
    assert boss.post("/admin/api/food/9999", json={"edit": {"name": "x"}}).status_code == 400


def test_a_starter_cafe_can_edit_food_but_not_set_a_price(admin):
    boss, _ = admin
    fid = add(boss, price_cents=None).get_json()["food"][0]["id"]
    r = boss.post(f"/admin/api/food/{fid}", json={"edit": {"name": "Toastie", "description": "Hot"}})
    assert r.status_code == 200 and r.get_json()["food"][0]["name"] == "Toastie"
    r = boss.post(f"/admin/api/food/{fid}", json={"edit": {"name": "Toastie", "price_cents": 900}})
    assert r.status_code == 403 and r.get_json()["upgrade"] is True


def test_an_edit_shows_on_the_customer_menu(admin, customer, monkeypatch):
    boss, _ = admin
    sam, _ = customer
    go_plus(monkeypatch)
    fid = add(boss).get_json()["food"][0]["id"]
    edit_food(boss, fid, name="Cheese toastie", description="Melted")
    f = sam.get("/api/menu").get_json()["food"][0]
    assert (f["name"], f["description"]) == ("Cheese toastie", "Melted")


# ---- the table migration: an older database had price NOT NULL ----
def test_the_old_food_table_is_rebuilt_with_an_optional_price_and_keeps_its_rows():
    import sqlite3
    import menu
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE food_items (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                                 price_cents INTEGER NOT NULL, sort_order INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE order_items (id INTEGER PRIMARY KEY, food_id INTEGER REFERENCES food_items(id), product_name TEXT);
        INSERT INTO food_items (name, description, price_cents, sort_order, active) VALUES ('Toastie', 'Hot', 850, 1, 1), ('Old', '', 0, 2, 0);
        INSERT INTO order_items (food_id, product_name) VALUES (1, 'Toastie');
    """)
    menu.food_price_optional(db)
    assert [tuple(r) for r in db.execute("SELECT id, name, description, price_cents, sort_order, active FROM food_items ORDER BY id")] \
        == [(1, "Toastie", "Hot", 850, 1, 1), (2, "Old", "", 0, 2, 0)]
    db.execute("INSERT INTO food_items (name) VALUES ('No price')")                  # a price is now optional
    assert db.execute("SELECT food_id FROM order_items").fetchone()[0] == 1          # the order line still points at it
    menu.food_price_optional(db)                                                     # running it again changes nothing
    assert db.execute("SELECT COUNT(*) FROM food_items").fetchone()[0] == 3


# ---- analytics: a "Most popular food" list after the drinks one ----
def analytics(boss):
    from datetime import datetime
    from app import LOCAL_TZ
    return boss.get(f"/api/analytics?year={datetime.now(LOCAL_TZ).year}").get_json()


def test_analytics_has_an_empty_food_list_when_there_is_no_food(admin, customer, monkeypatch):
    boss, _ = admin
    sam, _ = customer
    menu = sam.get("/api/menu").get_json()
    oid = sam.post("/api/orders", json={"items": [drink(menu)]}).get_json()["order_id"]
    boss.post(f"/admin/api/orders/{oid}/status", json={"status": "done"})
    a = analytics(boss)
    assert a["popular_food"] == [] and a["popular_food_total"] == 0 and a["popular_food_kinds"] == 0
    assert [p["name"] for p in a["popular"]] == ["Latte"]


def test_analytics_counts_food_and_drinks_separately(admin, customer, monkeypatch):
    boss, _ = admin
    sam, _ = customer
    menu = food_menu(boss, customer, monkeypatch)
    add(boss, name="Muffin", price_cents=450)
    menu = sam.get("/api/menu").get_json()
    muffin = next(f["id"] for f in menu["food"] if f["name"] == "Muffin")
    oid = sam.post("/api/orders", json={"items": [drink(menu), food_line(menu, 3), {"food_id": muffin, "quantity": 1}]}).get_json()["order_id"]
    boss.post(f"/admin/api/orders/{oid}/status", json={"status": "done"})
    a = analytics(boss)
    assert [(p["name"], p["count"], p["pct"]) for p in a["popular_food"]] == [("Ham & cheese toastie", 3, 75), ("Muffin", 1, 25)]
    assert a["popular_food_total"] == 4 and a["popular_food_kinds"] == 2
    assert [(p["name"], p["count"]) for p in a["popular"]] == [("Latte", 1)]          # food is not in the drinks list
    assert a["popular_total"] == 1


def test_the_analytics_page_has_a_food_chart_after_the_drinks_chart(admin):
    boss, _ = admin
    html = boss.get("/analytics").get_data(as_text=True)
    assert html.index('id="popular"') < html.index('id="popularFood"') < html.index('id="yearChart"')
