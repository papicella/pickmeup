"""Photos on menu items: Plus shops only, admins only, a small real JPEG only, at most 100 per shop. An item without a photo (or any
item on a shop that is not on Plus) is exactly as before: the built-in icon."""
import app as appmod
from conftest import make_user, sign_in
from test_home_photo import fake_jpeg


def go_plus(monkeypatch):
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "plan", "plus")


def square(side=400, pad=1500):
    return fake_jpeg(w=side, h=side, pad=pad)


def first_drink(db):
    return db.execute("SELECT id, name FROM products WHERE active=1 ORDER BY id").fetchone()


def first_food(admin, db):
    admin[0].post("/admin/api/food", json={"name": "Banana bread"})
    return db.execute("SELECT id FROM food_items WHERE name='Banana bread'").fetchone()["id"]


def put(client, kind, item_id, data):
    return client.post(f"/admin/api/item-photo/{kind}/{item_id}", data=data, content_type="image/jpeg")


def test_without_photos_nothing_changes(admin, customer, monkeypatch):
    go_plus(monkeypatch)
    menu = customer[0].get("/api/menu").get_json()
    every = [p for c in menu["categories"] for p in c["products"]] + menu["food"]
    assert every and not any("photo" in i for i in every)
    assert "photo" not in str(admin[0].get("/admin/api/prices").get_json()["drinks"])


def test_a_plus_admin_can_put_a_photo_on_a_drink_and_customers_get_it(admin, customer, db, monkeypatch):
    go_plus(monkeypatch)
    d = first_drink(db)
    r = put(admin[0], "drink", d["id"], square())
    assert r.status_code == 200
    snap = r.get_json()
    assert next(x for x in snap["drinks"] if x["id"] == d["id"])["photo"] and snap["photo_count"] == 1 and snap["photo_limit"] == 100
    menu = customer[0].get("/api/menu").get_json()
    mine = next(p for c in menu["categories"] for p in c["products"] if p["id"] == d["id"])
    assert mine["photo"]
    pic = customer[0].get(f"/item-photo/drink/{d['id']}?v={mine['photo']}")
    assert pic.status_code == 200 and pic.mimetype == "image/jpeg" and pic.data == square()
    assert "immutable" in pic.headers["Cache-Control"] and "no-store" not in pic.headers["Cache-Control"]


def test_food_and_section_items_can_have_photos_too(admin, customer, db, monkeypatch):
    go_plus(monkeypatch)
    fid = first_food(admin, db)
    sec = admin[0].post("/admin/api/sections", json={"name": "Cakes"}).get_json()
    sid = db.execute("SELECT id FROM menu_sections WHERE name='Cakes'").fetchone()["id"]
    admin[0].post("/admin/api/food", json={"name": "Lemon slice", "section_id": sid})
    cid = db.execute("SELECT id FROM food_items WHERE name='Lemon slice'").fetchone()["id"]
    assert put(admin[0], "food", fid, square()).status_code == 200
    assert put(admin[0], "food", cid, square()).status_code == 200
    menu = customer[0].get("/api/menu").get_json()
    assert menu["food"][0]["photo"] and menu["sections"][0]["items"][0]["photo"]


def test_the_photo_is_kept_in_the_shop_database_under_its_own_name(admin, db, monkeypatch):
    go_plus(monkeypatch)
    d = first_drink(db)
    put(admin[0], "drink", d["id"], square())
    row = db.execute("SELECT mime, length(data) AS n FROM shop_images WHERE name=?", (f"item-drink-{d['id']}",)).fetchone()
    assert row["mime"] == "image/jpeg" and row["n"] == len(square())
    assert db.execute("SELECT COUNT(*) FROM shop_images WHERE name='home'").fetchone()[0] == 0     # the Home photo is a different thing


def test_a_new_photo_replaces_the_old_and_changes_its_address(admin, db, monkeypatch):
    go_plus(monkeypatch)
    d = first_drink(db)
    a = put(admin[0], "drink", d["id"], square(pad=100)).get_json()["drinks"][0]["photo"]
    b = put(admin[0], "drink", d["id"], square(pad=300)).get_json()["drinks"][0]["photo"]
    assert a != b
    assert db.execute("SELECT COUNT(*) FROM shop_images WHERE name LIKE 'item-%'").fetchone()[0] == 1


def test_remove_puts_the_icon_back(admin, customer, db, monkeypatch):
    go_plus(monkeypatch)
    d = first_drink(db)
    put(admin[0], "drink", d["id"], square())
    r = admin[0].delete(f"/admin/api/item-photo/drink/{d['id']}")
    assert r.status_code == 200 and r.get_json()["photo_count"] == 0
    assert customer[0].get(f"/item-photo/drink/{d['id']}").status_code == 404
    menu = customer[0].get("/api/menu").get_json()
    assert not any("photo" in p for c in menu["categories"] for p in c["products"])


def test_a_shop_not_on_plus_cannot_add_photos_and_never_shows_old_ones(admin, customer, db, monkeypatch):
    d = first_drink(db)
    r = put(admin[0], "drink", d["id"], square())
    assert r.status_code == 403 and "Plus" in r.get_json()["error"]
    go_plus(monkeypatch)                                   # a photo added while on Plus ...
    put(admin[0], "drink", d["id"], square())
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "plan", "standard")     # ... is hidden if the shop later drops back to standard
    menu = customer[0].get("/api/menu").get_json()
    assert not any("photo" in p for c in menu["categories"] for p in c["products"])
    assert customer[0].get(f"/item-photo/drink/{d['id']}").status_code == 404
    assert "photo" not in str(admin[0].get("/admin/api/prices").get_json()["drinks"])


def test_only_admins_can_change_photos_and_visitors_must_sign_in_to_see_them(admin, customer, anon, db, monkeypatch):
    go_plus(monkeypatch)
    d = first_drink(db)
    assert put(customer[0], "drink", d["id"], square()).status_code == 403
    assert customer[0].delete(f"/admin/api/item-photo/drink/{d['id']}").status_code == 403
    assert put(anon, "drink", d["id"], square()).status_code in (302, 401, 403)
    put(admin[0], "drink", d["id"], square())
    assert anon.get(f"/item-photo/drink/{d['id']}").status_code in (302, 401, 403)


def test_bad_uploads_are_refused(admin, db, monkeypatch):
    go_plus(monkeypatch)
    d = first_drink(db)
    assert put(admin[0], "drink", d["id"], b"not a picture at all").status_code == 400
    assert put(admin[0], "drink", d["id"], square(side=100)).status_code == 400          # too small
    assert put(admin[0], "drink", d["id"], square(side=3000)).status_code == 400         # too large
    assert put(admin[0], "drink", d["id"], square(pad=130 * 1024)).status_code == 413    # too many bytes
    assert put(admin[0], "drink", 99999, square()).status_code == 404                    # no such item
    assert put(admin[0], "sandwich", d["id"], square()).status_code == 404               # no such kind
    assert db.execute("SELECT COUNT(*) FROM shop_images WHERE name LIKE 'item-%'").fetchone()[0] == 0


def test_a_shop_holds_at_most_100_photos_but_can_still_replace_one(admin, db, monkeypatch):
    go_plus(monkeypatch)
    d = first_drink(db)
    for i in range(1, 101):                                  # fill the limit (fake item numbers are fine for storage)
        db.execute("INSERT INTO shop_images (name, mime, data) VALUES (?, 'image/jpeg', ?)", (f"item-food-{1000 + i}", b"x"))
    db.commit()
    r = put(admin[0], "drink", d["id"], square())
    assert r.status_code == 400 and "limit" in r.get_json()["error"]
    db.execute("INSERT INTO shop_images (name, mime, data) VALUES (?, 'image/jpeg', ?)", (f"item-drink-{d['id']}", b"x"))
    db.execute("DELETE FROM shop_images WHERE name='item-food-1001'")
    db.commit()
    assert put(admin[0], "drink", d["id"], square()).status_code == 200                  # replacing your own is always fine


# ---- Favourites: the small photo on each line, with the same rules ----------------------------------------------------------

def make_fav(c, menu, name="Morning coffee", dname="Latte"):
    from conftest import drink
    return c.post("/api/favorites", json={"name": name, "items": [drink(menu, dname)]})


def test_favourite_lines_carry_the_photo_address_only_for_items_that_have_one(admin, customer, db, monkeypatch):
    go_plus(monkeypatch)
    c, _ = customer
    menu = c.get("/api/menu").get_json()
    latte = next(p for cat in menu["categories"] for p in cat["products"] if p["name"] == "Latte")
    make_fav(c, menu)
    make_fav(c, menu, name="Plain", dname="Flat White")
    put(admin[0], "drink", latte["id"], square())
    favs = {f["name"]: f for f in c.get("/api/favorites").get_json()["favorites"]}
    line = favs["Morning coffee"]["items"][0]
    assert line["photo"].startswith(f"/item-photo/drink/{latte['id']}?v=")
    assert c.get(line["photo"]).status_code == 200                       # the address works
    assert favs["Plain"]["items"][0]["photo"] is None                    # no photo: the icon stays


def test_the_favourite_edit_list_carries_photos_too(admin, customer, monkeypatch):
    go_plus(monkeypatch)
    c, _ = customer
    menu = c.get("/api/menu").get_json()
    latte = next(p for cat in menu["categories"] for p in cat["products"] if p["name"] == "Latte")
    fid = make_fav(c, menu).get_json()["id"]
    put(admin[0], "drink", latte["id"], square())
    item = c.get(f"/api/favorites/{fid}/edit").get_json()["items"][0]
    assert item["photo"].startswith(f"/item-photo/drink/{latte['id']}?v=")


def test_favourites_show_no_photos_on_a_shop_that_is_not_on_plus(admin, customer, monkeypatch):
    go_plus(monkeypatch)
    c, _ = customer
    menu = c.get("/api/menu").get_json()
    latte = next(p for cat in menu["categories"] for p in cat["products"] if p["name"] == "Latte")
    fid = make_fav(c, menu).get_json()["id"]
    put(admin[0], "drink", latte["id"], square())
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "plan", "standard")
    assert c.get("/api/favorites").get_json()["favorites"][0]["items"][0]["photo"] is None
    assert c.get(f"/api/favorites/{fid}/edit").get_json()["items"][0]["photo"] is None
