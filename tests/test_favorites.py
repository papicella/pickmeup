"""Favourites, "my usual" and ordering from a favourite."""
import app as appmod
from conftest import drink, make_user, sign_in


def fav(c, menu, name="Morning coffee", dname="Latte"):
    return c.post("/api/favorites", json={"name": name, "items": [drink(menu, dname)]})


def test_create_and_list(customer, menu):
    c, _ = customer
    r = fav(c, menu)
    assert r.status_code == 201 and r.get_json()["has_usual"] is False
    listed = c.get("/api/favorites").get_json()
    assert [f["name"] for f in listed["favorites"]] == ["Morning coffee"]


def test_name_is_required_and_unique_and_limited(customer, menu):
    c, _ = customer
    assert fav(c, menu, name="").status_code == 400
    assert fav(c, menu, name="x" * (appmod.FAV_NAME_MAX + 1)).status_code == 400
    assert fav(c, menu, name="Same").status_code == 201
    assert fav(c, menu, name="same").status_code == 400            # names are not case sensitive


def test_favourites_are_capped(customer, menu):
    c, _ = customer
    for i in range(appmod.FAV_MAX):
        assert fav(c, menu, name=f"Fav {i}").status_code == 201
    assert fav(c, menu, name="One too many").status_code == 400


def test_invalid_items_cannot_be_saved(customer, menu):
    c, _ = customer
    bad = {**drink(menu), "product_id": 999999}
    assert c.post("/api/favorites", json={"name": "Bad", "items": [bad]}).status_code == 400


def test_only_one_usual_and_toggle_off(customer, menu):
    c, _ = customer
    a = fav(c, menu, "A").get_json()["id"]
    b = fav(c, menu, "B", "Cappuccino").get_json()["id"]
    assert c.post(f"/api/favorites/{a}/usual").get_json()["usual"] is True
    assert c.post(f"/api/favorites/{b}/usual").get_json()["usual"] is True
    usual = [f["name"] for f in c.get("/api/favorites").get_json()["favorites"] if f["usual"]]
    assert usual == ["B"]                                          # setting B cleared A
    assert c.post(f"/api/favorites/{b}/usual").get_json()["usual"] is False


def test_usual_shows_on_home(customer, menu):
    c, _ = customer
    fid = fav(c, menu, "Morning coffee").get_json()["id"]
    assert b"Order my usual" not in c.get("/home").data
    c.post(f"/api/favorites/{fid}/usual")
    page = c.get("/home").data
    assert b"Order my usual" in page and b"Morning coffee" in page


def test_second_favourite_reports_existing_usual(customer, menu):
    c, _ = customer
    fid = fav(c, menu, "A").get_json()["id"]
    c.post(f"/api/favorites/{fid}/usual")
    assert fav(c, menu, "B").get_json()["has_usual"] is True


def test_order_from_a_favourite(customer, menu, db):
    c, uid = customer
    fid = fav(c, menu).get_json()["id"]
    r = c.post(f"/api/favorites/{fid}/order")
    assert r.status_code == 201
    assert db.execute("SELECT user_id FROM orders WHERE id=?", (r.get_json()["order_id"],)).fetchone()[0] == uid


def test_favourite_order_respects_pause(customer, admin, menu):
    c, _ = customer
    fid = fav(c, menu).get_json()["id"]
    admin[0].post("/admin/api/ordering", json={"paused": True})
    assert c.post(f"/api/favorites/{fid}/order").status_code == 503


def test_favourite_with_a_removed_drink_cannot_be_ordered(customer, menu, db):
    c, _ = customer
    fid = fav(c, menu).get_json()["id"]
    db.execute("UPDATE products SET active=0 WHERE name='Latte'")
    db.commit()
    try:
        assert c.post(f"/api/favorites/{fid}/order").status_code == 400
    finally:
        db.execute("UPDATE products SET active=1 WHERE name='Latte'")
        db.commit()


def test_delete_my_favourite_but_not_someone_elses(customer, menu, db):
    c, _ = customer
    mine = fav(c, menu, "Mine").get_json()["id"]
    other = appmod.app.test_client()
    sign_in(other, make_user(db, "alex"))
    theirs = fav(other, menu, "Theirs").get_json()["id"]
    assert c.delete(f"/api/favorites/{theirs}").status_code == 404
    assert c.post(f"/api/favorites/{theirs}/usual").status_code == 404
    assert c.post(f"/api/favorites/{theirs}/order").status_code == 404
    assert c.delete(f"/api/favorites/{mine}").status_code == 200


# ---- editing a favourite ----

def test_edit_view_lists_the_saved_items_ready_to_save_again(customer, menu):
    c, _ = customer
    fid = fav(c, menu, "Mine").get_json()["id"]
    d = c.get(f"/api/favorites/{fid}/edit").get_json()
    assert d["name"] == "Mine" and d["dropped"] == 0 and d["usual"] is False
    assert [i["name"] for i in d["items"]] == ["Latte"]
    assert d["items"][0]["payload"]["product_id"] == drink(menu)["product_id"]      # the same ids that were saved


def test_edit_changes_name_and_items_and_keeps_my_usual(customer, menu):
    c, _ = customer
    fid = fav(c, menu, "Mine").get_json()["id"]
    c.post(f"/api/favorites/{fid}/usual")
    r = c.put(f"/api/favorites/{fid}", json={"name": "Big morning", "items": [drink(menu, "Latte", quantity=2), drink(menu, "Flat White")]})
    assert r.status_code == 200 and r.get_json()["name"] == "Big morning" and r.get_json()["usual"] is True
    f = c.get("/api/favorites").get_json()["favorites"][0]
    assert f["name"] == "Big morning" and f["usual"] is True
    assert [(i["qty"], i["name"]) for i in f["items"]] == [(2, "Latte"), (1, "Flat White")]


def test_edited_favourite_orders_the_new_items(customer, menu):
    c, _ = customer
    fid = fav(c, menu, "Mine").get_json()["id"]
    c.put(f"/api/favorites/{fid}", json={"name": "Mine", "items": [drink(menu, "Flat White")]})
    r = c.post(f"/api/favorites/{fid}/order")
    assert r.status_code == 201 and "Flat White" in r.get_json()["summary"] and "Latte" not in r.get_json()["summary"]


def test_edit_keeps_the_same_name_and_refuses_another_of_my_names(customer, menu):
    c, _ = customer
    a = fav(c, menu, "Alpha").get_json()["id"]
    fav(c, menu, "Beta")
    same = c.put(f"/api/favorites/{a}", json={"name": "alpha", "items": [drink(menu)]})      # same name, different case: fine
    assert same.status_code == 200
    clash = c.put(f"/api/favorites/{a}", json={"name": "Beta", "items": [drink(menu)]})
    assert clash.status_code == 400 and "already have" in clash.get_json()["error"]
    assert c.get("/api/favorites").get_json()["favorites"][0]["name"] in ("alpha", "Beta")


def test_edit_refuses_bad_names_and_bad_items(customer, menu):
    c, _ = customer
    fid = fav(c, menu).get_json()["id"]
    assert c.put(f"/api/favorites/{fid}", json={"name": "", "items": [drink(menu)]}).status_code == 400
    assert c.put(f"/api/favorites/{fid}", json={"name": "x" * 41, "items": [drink(menu)]}).status_code == 400
    assert c.put(f"/api/favorites/{fid}", json={"name": "Ok", "items": []}).status_code == 400
    assert c.put(f"/api/favorites/{fid}", json={"name": "Ok", "items": [{"product_id": 99999, "size_id": 1, "quantity": 1}]}).status_code == 400
    assert c.get("/api/favorites").get_json()["favorites"][0]["name"] == "Morning coffee"   # nothing changed


def test_cannot_edit_someone_elses_favourite(customer, menu, db):
    c, _ = customer
    mine = fav(c, menu, "Mine").get_json()["id"]
    other = appmod.app.test_client()
    sign_in(other, make_user(db, "alex"))
    theirs = fav(other, menu, "Theirs").get_json()["id"]
    assert c.get(f"/api/favorites/{theirs}/edit").status_code == 404
    assert c.put(f"/api/favorites/{theirs}", json={"name": "Mine now", "items": [drink(menu)]}).status_code == 404
    assert c.put(f"/api/favorites/{mine}", json={"name": "Mine", "items": [drink(menu)]}).status_code == 200
    assert other.get("/api/favorites").get_json()["favorites"][0]["name"] == "Theirs"


def test_a_favourite_with_a_removed_drink_can_be_mended(customer, menu, db):
    c, _ = customer
    r = c.post("/api/favorites", json={"name": "Two", "items": [drink(menu, "Latte"), drink(menu, "Flat White")]})
    fid = r.get_json()["id"]
    db.execute("UPDATE products SET active=0 WHERE name='Latte'")
    db.commit()
    try:
        assert c.get("/api/favorites").get_json()["favorites"][0]["available"] is False
        d = c.get(f"/api/favorites/{fid}/edit").get_json()
        assert d["dropped"] == 1 and [i["name"] for i in d["items"]] == ["Flat White"]          # the good item is kept
        assert c.put(f"/api/favorites/{fid}", json={"name": "Two", "items": [i["payload"] for i in d["items"]]}).status_code == 200
        assert c.get("/api/favorites").get_json()["favorites"][0]["available"] is True          # and now it can be ordered
        assert c.post(f"/api/favorites/{fid}/order").status_code == 201
    finally:
        db.execute("UPDATE products SET active=1 WHERE name='Latte'")
        db.commit()


def test_a_drink_sold_out_today_stays_in_the_favourite_when_editing(admin, customer, menu):
    boss, _ = admin
    c, _ = customer
    fid = fav(c, menu, "Mine").get_json()["id"]
    lid = next(p["id"] for cat in menu["categories"] for p in cat["products"] if p["name"] == "Latte")
    boss.post("/admin/api/sold-out", json={"kind": "drink", "id": lid, "sold_out": True})
    try:
        d = c.get(f"/api/favorites/{fid}/edit").get_json()
        assert d["dropped"] == 0 and [i["name"] for i in d["items"]] == ["Latte"]               # sold out is temporary: not removed
        assert c.put(f"/api/favorites/{fid}", json={"name": "Mine", "items": [i["payload"] for i in d["items"]]}).status_code == 200
        assert c.post(f"/api/favorites/{fid}/order").status_code == 400                        # ordering still checks it
    finally:
        boss.post("/admin/api/sold-out", json={"kind": "drink", "id": lid, "sold_out": False})


def test_editing_a_food_favourite_round_trips(admin, customer, menu, monkeypatch):
    boss, _ = admin
    c, _ = customer
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "plan", "plus")
    food = boss.post("/admin/api/food", json={"name": "Muffin", "price_cents": 450}).get_json()["food"][-1]["id"]
    fid = c.post("/api/favorites", json={"name": "Snack", "items": [{"food_id": food, "quantity": 2}, drink(menu)]}).get_json()["id"]
    d = c.get(f"/api/favorites/{fid}/edit").get_json()
    assert d["dropped"] == 0 and [i.get("food", False) for i in d["items"]] == [True, False]
    assert d["items"][0]["payload"] == {"food_id": food, "quantity": 2} and d["items"][0]["cents"] is None   # prices are off
    assert c.put(f"/api/favorites/{fid}", json={"name": "Snack", "items": [i["payload"] for i in d["items"]]}).status_code == 200
