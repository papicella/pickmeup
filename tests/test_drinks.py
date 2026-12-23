"""Add, remove, rename and reorder drinks from the Menu & Prices tab: every cafe can; only prices are Plus."""
import app as appmod


def go_plus(monkeypatch):
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "plan", "plus")


def snap(boss):
    return boss.get("/admin/api/prices").get_json()


def names(boss):
    return [d["name"] for d in snap(boss)["drinks"]]


def size_id(boss, code):
    return next(s["id"] for s in snap(boss)["size_choices"] if s["code"] == code)


def new_drink(boss, **over):
    body = {"name": "Mocha", "sizes": [size_id(boss, c) for c in "SML"], "milk": "required"}
    body.update(over)
    return boss.post("/admin/api/drinks", json=body)


def fill_all(boss, cents=450):
    s = snap(boss)
    return boss.post("/admin/api/prices", json={
        "sizes": [{"product_id": d["id"], "size_id": z["size_id"], "price_cents": cents} for d in s["drinks"] for z in d["sizes"]],
        "milks": [{"id": m["id"], "price_cents": 0} for m in s["milks"]],
        "flavours": [{"id": f["id"], "price_cents": 60} for f in s["flavours"] if not f["is_default"]],
        "extras": [{"id": e["id"], "price_cents": 100} for e in s["extras"]]})


def test_a_starter_cafe_can_add_a_drink_and_customers_see_it(admin, customer):
    boss, _ = admin
    r = new_drink(boss)
    assert r.status_code == 201 and "Mocha" in names(boss)
    sam, _ = customer
    menu_names = [p["name"] for c in sam.get("/api/menu").get_json()["categories"] for p in c["products"]]
    assert "Mocha" in menu_names


def test_a_new_drink_has_the_chosen_sizes_milk_and_extras(admin, db):
    boss, _ = admin
    shot = next(e["id"] for e in snap(boss)["extra_choices"] if e["name"] == "Extra shot")
    new_drink(boss, name="Mocha", sizes=[size_id(boss, "M"), size_id(boss, "L")], milk="optional",
              flavour=False, sugar=False, extra_ids=[shot])
    p = db.execute("SELECT * FROM products WHERE name='Mocha'").fetchone()
    assert (p["milk_mode"], p["allow_flavour"], p["allow_sugar"], p["allow_milk_amount"]) == ("optional", 0, 0, 1)
    sizes = db.execute("SELECT s.code, ps.is_default, ps.price_cents FROM product_sizes ps JOIN sizes s ON s.id=ps.size_id "
                       "WHERE ps.product_id=? ORDER BY s.sort_order", (p["id"],)).fetchall()
    assert [(s["code"], s["is_default"], s["price_cents"]) for s in sizes] == [("M", 1, None), ("L", 0, None)]
    assert [r[0] for r in db.execute("SELECT extra_id FROM product_extras WHERE product_id=?", (p["id"],))] == [shot]


def test_a_new_drink_goes_to_the_end_of_the_menu(admin):
    boss, _ = admin
    new_drink(boss)
    assert names(boss)[-1] == "Mocha"


def test_a_customer_cannot_edit_the_drinks(customer):
    sam, _ = customer
    assert sam.post("/admin/api/drinks", json={"name": "X", "sizes": [1]}).status_code in (302, 401, 403)


def test_drink_names_are_checked(admin):
    boss, _ = admin
    assert new_drink(boss, name="").status_code == 400
    assert new_drink(boss, name="x" * 41).status_code == 400
    assert new_drink(boss, name="latte").status_code == 400          # same as Latte, ignoring capitals
    assert new_drink(boss, sizes=[]).status_code == 400
    assert new_drink(boss, sizes=[99999]).status_code == 400
    assert new_drink(boss, milk="lots").status_code == 400
    assert new_drink(boss, extra_ids=[99999]).status_code == 400


def test_a_one_size_drink_cannot_also_have_s_m_l(admin):
    boss, _ = admin
    r = new_drink(boss, sizes=[size_id(boss, "R"), size_id(boss, "M")])
    assert r.status_code == 400
    assert new_drink(boss, sizes=[size_id(boss, "R")]).status_code == 201


def test_removing_a_drink_hides_it_but_keeps_past_orders(admin, customer, db):
    boss, _ = admin
    latte = next(d for d in snap(boss)["drinks"] if d["name"] == "Latte")
    assert boss.post(f"/admin/api/drinks/{latte['id']}", json={"active": False}).status_code == 200
    s = snap(boss)
    assert "Latte" not in names(boss) and "Latte" in [d["name"] for d in s["removed_drinks"]]
    sam, _ = customer
    assert "Latte" not in [p["name"] for c in sam.get("/api/menu").get_json()["categories"] for p in c["products"]]
    assert db.execute("SELECT COUNT(*) FROM products WHERE name='Latte'").fetchone()[0] == 1       # row kept


def test_a_removed_drink_can_be_brought_back(admin):
    boss, _ = admin
    flat = next(d for d in snap(boss)["drinks"] if d["name"] == "Flat White")
    boss.post(f"/admin/api/drinks/{flat['id']}", json={"active": False})
    assert boss.post(f"/admin/api/drinks/{flat['id']}", json={"active": True}).status_code == 200
    assert "Flat White" in names(boss)


def test_adding_a_name_from_the_removed_list_says_to_bring_it_back(admin):
    boss, _ = admin
    flat = next(d for d in snap(boss)["drinks"] if d["name"] == "Flat White")
    boss.post(f"/admin/api/drinks/{flat['id']}", json={"active": False})
    r = new_drink(boss, name="Flat White")
    assert r.status_code == 400 and "Removed" in r.get_json()["error"]


def test_the_last_drink_cannot_be_removed(admin):
    boss, _ = admin
    for d in snap(boss)["drinks"][:-1]:
        assert boss.post(f"/admin/api/drinks/{d['id']}", json={"active": False}).status_code == 200
    last = snap(boss)["drinks"][0]
    r = boss.post(f"/admin/api/drinks/{last['id']}", json={"active": False})
    assert r.status_code == 400 and "at least one" in r.get_json()["error"]


def test_a_drink_can_be_renamed_and_moved(admin):
    boss, _ = admin
    before = names(boss)
    first = snap(boss)["drinks"][0]
    assert boss.post(f"/admin/api/drinks/{first['id']}", json={"move": "down"}).status_code == 200
    assert names(boss)[1] == before[0]
    assert boss.post(f"/admin/api/drinks/{first['id']}", json={"name": "House Latte"}).status_code == 200
    assert "House Latte" in names(boss) and before[0] not in names(boss)
    assert boss.post(f"/admin/api/drinks/{first['id']}", json={"name": "Cappuccino"}).status_code == 400


def test_an_unknown_drink_is_not_found(admin):
    boss, _ = admin
    assert boss.post("/admin/api/drinks/99999", json={"active": False}).status_code == 400


# ---- prices: Plus only, and never a drink without a price while prices are showing ----
def test_a_starter_cafe_cannot_set_a_price_when_adding_a_drink(admin):
    boss, _ = admin
    r = new_drink(boss, prices={str(size_id(boss, "M")): 450})
    assert r.status_code == 403 and r.get_json()["upgrade"] is True
    assert "Mocha" not in names(boss)


def test_a_plus_cafe_can_add_a_drink_with_prices(admin, monkeypatch):
    boss, _ = admin
    go_plus(monkeypatch)
    sizes = {c: size_id(boss, c) for c in "SML"}
    r = new_drink(boss, sizes=list(sizes.values()), prices={str(sizes["S"]): 400, str(sizes["M"]): 500, str(sizes["L"]): 600})
    assert r.status_code == 201
    mocha = next(d for d in r.get_json()["drinks"] if d["name"] == "Mocha")
    assert [s["price_cents"] for s in mocha["sizes"]] == [400, 500, 600]


def test_while_prices_are_showing_a_new_drink_needs_every_price(admin, monkeypatch):
    boss, _ = admin
    go_plus(monkeypatch)
    assert fill_all(boss).status_code == 200
    assert boss.post("/admin/api/prices/enabled", json={"enabled": True}).status_code == 200
    sizes = {c: size_id(boss, c) for c in "SML"}
    r = new_drink(boss, sizes=list(sizes.values()), prices={str(sizes["S"]): 400})
    assert r.status_code == 400 and "price for every size" in r.get_json()["error"]
    assert "Mocha" not in names(boss)
    r = new_drink(boss, sizes=list(sizes.values()), prices={str(v): 450 for v in sizes.values()})
    assert r.status_code == 201 and snap(boss)["enabled"] is True and snap(boss)["missing"] == []


def test_removing_a_drink_keeps_prices_switched_on(admin, monkeypatch):
    boss, _ = admin
    go_plus(monkeypatch)
    fill_all(boss)
    boss.post("/admin/api/prices/enabled", json={"enabled": True})
    latte = next(d for d in snap(boss)["drinks"] if d["name"] == "Latte")
    boss.post(f"/admin/api/drinks/{latte['id']}", json={"active": False})
    assert snap(boss)["enabled"] is True


def test_a_drink_with_a_missing_price_cannot_be_brought_back_while_prices_show(admin, monkeypatch, db):
    boss, _ = admin
    go_plus(monkeypatch)
    fill_all(boss)
    flat = next(d for d in snap(boss)["drinks"] if d["name"] == "Flat White")
    boss.post(f"/admin/api/drinks/{flat['id']}", json={"active": False})
    db.execute("UPDATE product_sizes SET price_cents=NULL WHERE product_id=?", (flat["id"],))
    db.commit()
    boss.post("/admin/api/prices/enabled", json={"enabled": True})
    r = boss.post(f"/admin/api/drinks/{flat['id']}", json={"active": True})
    assert r.status_code == 400 and "set a price" in r.get_json()["error"]


def test_a_removed_drink_is_not_counted_as_a_missing_price(admin, monkeypatch):
    boss, _ = admin
    go_plus(monkeypatch)
    new_drink(boss, name="Affogato")                          # no prices, so they are missing
    assert any("Affogato" in m for m in snap(boss)["missing"])
    drink = next(d for d in snap(boss)["drinks"] if d["name"] == "Affogato")
    boss.post(f"/admin/api/drinks/{drink['id']}", json={"active": False})
    assert not any("Affogato" in m for m in snap(boss)["missing"])


def test_a_removed_drink_cannot_be_ordered_or_reordered(admin, customer):
    boss, _ = admin
    sam, _ = customer
    menu = sam.get("/api/menu").get_json()
    latte = next(p for c in menu["categories"] for p in c["products"] if p["name"] == "Latte")
    item = {"product_id": latte["id"], "size_id": latte["sizes"][0]["id"], "milk_type_id": menu["milk_types"][0]["id"], "quantity": 1}
    boss.post(f"/admin/api/drinks/{latte['id']}", json={"active": False})
    r = sam.post("/api/orders", json={"items": [item]})
    assert r.status_code == 400 and "no longer available" in r.get_json()["error"]


def test_a_fresh_shop_starts_with_the_full_prego_menu(admin):
    """Every new shop begins with Prego's current list and then edits it on this page."""
    boss, _ = admin
    got = names(boss)
    for n in ("Latte", "Cappuccino", "Flat White", "Piccolo", "Iced Coffee", "Iced Matcha", "Magic", "Short black"):
        assert n in got, n
    assert len(got) >= 20


# ---- editing an existing drink: sizes, milk, flavours, sugar, extras ----
def drink(boss, name):
    return next(d for d in snap(boss)["drinks"] if d["name"] == name)


def edit(boss, name, **fields):
    return boss.post(f"/admin/api/drinks/{drink(boss, name)['id']}", json={"edit": fields})


def codes(boss, name):
    return [s["code"] for s in drink(boss, name)["sizes"]]


def test_a_cafe_can_take_a_size_off_a_drink(admin, customer):
    boss, _ = admin
    assert codes(boss, "Latte") == ["S", "M", "L"] and drink(boss, "Latte")["milk"] == "required"
    r = edit(boss, "Latte", sizes=[size_id(boss, "M"), size_id(boss, "L")], milk="required", flavour=True, sugar=True)
    assert r.status_code == 200 and codes(boss, "Latte") == ["M", "L"]
    sam, _ = customer
    latte = next(p for c in sam.get("/api/menu").get_json()["categories"] for p in c["products"] if p["name"] == "Latte")
    assert [s["code"] for s in latte["sizes"]] == ["M", "L"]
    assert next(s for s in latte["sizes"] if s["is_default"])["code"] == "M"       # Small was the default, so the first size takes over


def test_the_default_size_is_kept_when_it_is_still_offered(admin):
    boss, _ = admin
    edit(boss, "Latte", sizes=[size_id(boss, c) for c in "SM"], milk="required")
    default = [s["code"] for s in drink(boss, "Latte")["sizes"]]
    assert default == ["S", "M"]
    assert sum(1 for s in drink(boss, "Latte")["sizes"]) == 2


def test_editing_a_drink_leaves_the_prices_of_the_sizes_it_keeps(admin, monkeypatch):
    boss, _ = admin
    go_plus(monkeypatch)
    fill_all(boss, 450)
    edit(boss, "Latte", sizes=[size_id(boss, "M"), size_id(boss, "L")], milk="required")
    assert [s["price_cents"] for s in drink(boss, "Latte")["sizes"]] == [450, 450]


def test_a_size_added_to_a_drink_takes_the_price_given(admin, monkeypatch):
    boss, _ = admin
    go_plus(monkeypatch)
    sizes = {c: size_id(boss, c) for c in "SML"}
    edit(boss, "Latte", sizes=[sizes["M"], sizes["L"]], milk="required")
    r = edit(boss, "Latte", sizes=list(sizes.values()), milk="required", prices={str(sizes["S"]): 400})
    assert r.status_code == 200
    small = next(s for s in drink(boss, "Latte")["sizes"] if s["code"] == "S")
    assert small["price_cents"] == 400


def test_while_prices_show_a_size_added_to_a_drink_needs_a_price_and_nothing_changes_without_it(admin, monkeypatch):
    boss, _ = admin
    go_plus(monkeypatch)
    sizes = {c: size_id(boss, c) for c in "SML"}
    edit(boss, "Latte", sizes=[sizes["M"], sizes["L"]], milk="required")
    fill_all(boss)
    boss.post("/admin/api/prices/enabled", json={"enabled": True})
    before = drink(boss, "Latte")
    r = edit(boss, "Latte", sizes=list(sizes.values()), milk="none", flavour=False, prices={})
    assert r.status_code == 400 and "give each new size a price" in r.get_json()["error"]
    assert drink(boss, "Latte") == before                      # all or nothing: milk, sizes and extras did not change
    assert snap(boss)["enabled"] is True and snap(boss)["missing"] == []


def test_a_starter_cafe_cannot_set_a_price_while_editing(admin):
    boss, _ = admin
    r = edit(boss, "Latte", sizes=[size_id(boss, "M")], milk="required", prices={str(size_id(boss, "M")): 500})
    assert r.status_code == 403 and r.get_json()["upgrade"] is True


def test_a_cafe_can_change_the_milk_flavours_sugar_and_extras(admin, db):
    boss, _ = admin
    shot = next(e["id"] for e in snap(boss)["extra_choices"] if e["name"] == "Extra shot")
    r = edit(boss, "Latte", sizes=[size_id(boss, c) for c in "SML"], milk="none", flavour=False, sugar=False, extra_ids=[shot])
    assert r.status_code == 200
    d = drink(boss, "Latte")
    assert (d["milk"], d["flavour"], d["sugar"], d["extra_ids"]) == ("none", False, False, [shot])
    p = db.execute("SELECT allow_milk_amount FROM products WHERE name='Latte'").fetchone()
    assert p["allow_milk_amount"] == 0


def test_an_edit_that_is_not_valid_changes_nothing(admin):
    boss, _ = admin
    before = drink(boss, "Latte")
    assert edit(boss, "Latte", sizes=[], milk="required").status_code == 400
    assert edit(boss, "Latte", sizes=[size_id(boss, "R"), size_id(boss, "M")], milk="required").status_code == 400
    assert edit(boss, "Latte", sizes=[size_id(boss, "M")], milk="lots").status_code == 400
    assert edit(boss, "Latte", sizes=[size_id(boss, "M")], milk="required", extra_ids=[99999]).status_code == 400
    assert drink(boss, "Latte") == before


def test_a_drink_can_become_one_size_only(admin):
    boss, _ = admin
    assert edit(boss, "Latte", sizes=[size_id(boss, "R")], milk="required").status_code == 200
    assert codes(boss, "Latte") == ["R"]


def test_an_order_for_a_size_that_was_taken_off_is_refused(admin, customer):
    boss, _ = admin
    sam, _ = customer
    menu = sam.get("/api/menu").get_json()
    latte = next(p for c in menu["categories"] for p in c["products"] if p["name"] == "Latte")
    small = next(s for s in latte["sizes"] if s["code"] == "S")
    item = {"product_id": latte["id"], "size_id": small["id"], "milk_type_id": menu["milk_types"][0]["id"], "quantity": 1}
    edit(boss, "Latte", sizes=[size_id(boss, "M"), size_id(boss, "L")], milk="required")
    r = sam.post("/api/orders", json={"items": [item]})
    assert r.status_code == 400 and "no longer available" in r.get_json()["error"]
