"""Extra menu sections: the owner adds a pill of their own (e.g. "Cakes") and puts items in it.
The pill shows on the customer's Place Order page, greyed out while it has no items."""
import app as appmod
from conftest import drink, place


def snap(boss):
    return boss.get("/admin/api/prices").get_json()


def add_section(boss, name="Cakes"):
    return boss.post("/admin/api/sections", json={"name": name})


def add_item(boss, section_id, **over):
    body = {"name": "Carrot cake", "description": "With cream cheese icing", "section_id": section_id}
    body.update(over)
    return boss.post("/admin/api/food", json=body)


def test_a_new_cafe_has_no_sections(admin, customer):
    boss, _ = admin
    assert snap(boss)["sections"] == [] and snap(boss)["removed_sections"] == []
    assert customer[0].get("/api/menu").get_json()["sections"] == []


def test_the_owner_adds_a_section_and_gets_its_id(admin):
    boss, _ = admin
    r = add_section(boss)
    assert r.status_code == 201
    s = r.get_json()
    assert [x["name"] for x in s["sections"]] == ["Cakes"] and s["new_section_id"] == s["sections"][0]["id"]
    assert s["sections"][0]["items"] == []


def test_an_empty_section_reaches_customers_so_the_pill_can_be_greyed_out(admin, customer):
    boss, _ = admin
    add_section(boss)
    secs = customer[0].get("/api/menu").get_json()["sections"]
    assert [x["name"] for x in secs] == ["Cakes"] and secs[0]["items"] == []


def test_items_go_in_the_section_and_not_in_the_food_pill(admin, customer):
    boss, _ = admin
    sid = add_section(boss).get_json()["new_section_id"]
    r = add_item(boss, sid)
    assert r.status_code == 201
    s = r.get_json()
    assert s["food"] == [] and [i["name"] for i in s["sections"][0]["items"]] == ["Carrot cake"]
    menu = customer[0].get("/api/menu").get_json()
    assert menu["food"] == [] and [i["name"] for i in menu["sections"][0]["items"]] == ["Carrot cake"]
    assert menu["sections"][0]["items"][0]["description"] == "With cream cheese icing"


def test_a_section_item_can_be_ordered_with_a_drink(admin, customer):
    boss, _ = admin
    sam, _ = customer
    sid = add_section(boss).get_json()["new_section_id"]
    add_item(boss, sid)
    menu = sam.get("/api/menu").get_json()
    r = sam.post("/api/orders", json={"items": [drink(menu), {"food_id": menu["sections"][0]["items"][0]["id"], "quantity": 2}]})
    assert r.status_code == 201 and r.get_json()["summary"].endswith("2 x Carrot cake")


def test_a_removed_section_hides_its_items_from_customers_and_ordering(admin, customer):
    boss, _ = admin
    sam, _ = customer
    sid = add_section(boss).get_json()["new_section_id"]
    add_item(boss, sid)
    item = sam.get("/api/menu").get_json()["sections"][0]["items"][0]["id"]
    s = boss.post(f"/admin/api/sections/{sid}", json={"active": False}).get_json()
    assert s["sections"] == [] and [x["name"] for x in s["removed_sections"]] == ["Cakes"]
    assert sam.get("/api/menu").get_json()["sections"] == []
    menu = sam.get("/api/menu").get_json()
    r = sam.post("/api/orders", json={"items": [{"food_id": item, "quantity": 1}]})
    assert r.status_code == 400 and "no longer available" in r.get_json()["error"]
    s = boss.post(f"/admin/api/sections/{sid}", json={"active": True}).get_json()          # bring it back with its items
    assert [i["name"] for i in s["sections"][0]["items"]] == ["Carrot cake"]


def test_a_section_can_be_renamed(admin):
    boss, _ = admin
    sid = add_section(boss).get_json()["new_section_id"]
    s = boss.post(f"/admin/api/sections/{sid}", json={"name": "  Sweet   treats "}).get_json()
    assert s["sections"][0]["name"] == "Sweet treats"


def test_bad_section_names_are_refused(admin):
    boss, _ = admin
    for bad in ("", "   ", "x" * 21, "Food", "food", "Espresso & Coffee", "Drinks", "Bad\x07name"):
        assert add_section(boss, bad).status_code == 400, bad
    assert snap(boss)["sections"] == []
    add_section(boss, "Cakes")
    assert add_section(boss, "cakes").status_code == 400                      # same name in another case
    boss.post("/admin/api/sections/1", json={"active": False})
    r = add_section(boss, "Cakes")
    assert r.status_code == 400 and "Removed sections" in r.get_json()["error"]


def test_there_is_a_limit_on_the_number_of_extra_sections(admin):
    boss, _ = admin
    for i in range(6):
        assert add_section(boss, f"Section {i}").status_code == 201
    r = add_section(boss, "One too many")
    assert r.status_code == 400 and "up to 6" in r.get_json()["error"]


def test_an_item_cannot_go_in_a_section_that_does_not_exist_or_is_removed(admin):
    boss, _ = admin
    assert add_item(boss, 999).status_code == 400
    sid = add_section(boss).get_json()["new_section_id"]
    boss.post(f"/admin/api/sections/{sid}", json={"active": False})
    assert add_item(boss, sid).status_code == 400
    assert add_item(boss, "1; DROP TABLE x").status_code == 400


def test_the_same_item_name_cannot_be_used_in_two_places(admin):
    boss, _ = admin
    sid = add_section(boss).get_json()["new_section_id"]
    add_item(boss, sid)
    assert boss.post("/admin/api/food", json={"name": "carrot cake"}).status_code == 400
    assert add_item(boss, sid).status_code == 400


def test_section_items_without_a_price_hold_back_the_prices_switch(admin, monkeypatch):
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "plan", "plus")
    boss, _ = admin
    sid = add_section(boss).get_json()["new_section_id"]
    add_item(boss, sid)
    assert "Carrot cake (cakes)" in snap(boss)["missing"]
    boss.post("/admin/api/sections/%d" % sid, json={"active": False})
    assert "Carrot cake (cakes)" not in snap(boss)["missing"]                  # a removed section holds nothing back


def test_a_starter_cafe_has_sections_but_no_prices(admin, customer):
    boss, _ = admin
    sid = add_section(boss).get_json()["new_section_id"]
    r = add_item(boss, sid, price_cents=500)
    assert r.status_code == 403
    assert add_item(boss, sid).status_code == 201


def test_customers_cannot_use_the_section_routes(customer):
    sam, _ = customer
    assert sam.post("/admin/api/sections", json={"name": "Cakes"}).status_code in (302, 401, 403)
    assert sam.post("/admin/api/sections/1", json={"active": False}).status_code in (302, 401, 403)


def test_the_prices_page_and_order_page_still_load(admin, customer):
    boss, _ = admin
    add_section(boss)
    html = boss.get("/prices").get_data(as_text=True)
    assert 'id="pxSecTools"' in html and 'id="pxSecTab"' in html
    assert 'id="tabFood"' in customer[0].get("/place-order").get_data(as_text=True)


def test_an_empty_section_can_be_deleted_for_good(admin, customer):
    boss, _ = admin
    sid = add_section(boss).get_json()["new_section_id"]
    s = boss.post(f"/admin/api/sections/{sid}/delete").get_json()
    assert s["sections"] == [] and s["removed_sections"] == []
    assert customer[0].get("/api/menu").get_json()["sections"] == []
    assert add_section(boss).status_code == 201                       # the name is free to use again


def test_a_section_with_items_cannot_be_deleted(admin):
    boss, _ = admin
    sid = add_section(boss).get_json()["new_section_id"]
    item = add_item(boss, sid).get_json()["sections"][0]["items"][0]["id"]
    assert boss.post(f"/admin/api/sections/{sid}/delete").status_code == 400
    boss.post(f"/admin/api/food/{item}", json={"active": False})       # even with the item removed, it is kept
    assert boss.post(f"/admin/api/sections/{sid}/delete").status_code == 400
    assert [x["name"] for x in snap(boss)["sections"]] == ["Cakes"]


def test_deleting_a_missing_section_is_a_clean_error_and_customers_cannot(admin, customer):
    boss, _ = admin
    assert boss.post("/admin/api/sections/999/delete").status_code == 400
    assert customer[0].post("/admin/api/sections/1/delete").status_code in (302, 401, 403)
