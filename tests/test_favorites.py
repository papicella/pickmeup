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
