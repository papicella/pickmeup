"""Menu prices (a Plus feature): OFF by default, all-or-nothing switch, server-enforced, list editing for everyone."""
import json
import sqlite3

import app as appmod
import menu

PRICE_KEYS = {"price_cents", "add_on_cents", "surcharge_cents"}


def find_price_keys(data, found=None):
    """Every price-looking key anywhere in a JSON-able structure."""
    found = set() if found is None else found
    if isinstance(data, dict):
        for k, v in data.items():
            if k in PRICE_KEYS:
                found.add(k)
            find_price_keys(v, found)
    elif isinstance(data, list):
        for v in data:
            find_price_keys(v, found)
    return found


def go_plus(monkeypatch):
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "plan", "plus")


def fill_all(boss, cents=450):
    """Give every drink size, milk, flavour and extra a price."""
    snap = boss.get("/admin/api/prices").get_json()
    payload = {
        "sizes": [{"product_id": d["id"], "size_id": s["size_id"], "price_cents": cents}
                  for d in snap["drinks"] for s in d["sizes"]],
        "milks": [{"id": m["id"], "price_cents": 0 if m["is_default"] else 80} for m in snap["milks"]],
        "flavours": [{"id": f["id"], "price_cents": 60} for f in snap["flavours"] if not f["is_default"]],
        "extras": [{"id": e["id"], "price_cents": 100} for e in snap["extras"]],
    }
    return boss.post("/admin/api/prices", json=payload)


# ---------- OFF by default (the important one) ----------
def test_prices_are_off_by_default_for_a_new_shop(admin, customer):
    boss, _ = admin
    snap = boss.get("/admin/api/prices").get_json()
    assert snap["enabled"] is False and snap["plus"] is False
    sam, _ = customer
    for client in (sam, boss):                       # customers AND staff see no prices
        menu_json = client.get("/api/menu").get_json()
        assert menu_json["prices_on"] is False
        assert find_price_keys(menu_json) == set()


def test_prices_stay_off_for_an_existing_database_after_the_upgrade():
    """The live Prego database predates prices: after the migration nothing is set and nothing shows."""
    old = sqlite3.connect(":memory:")
    old.row_factory = sqlite3.Row
    old.executescript(menu.MENU_SCHEMA)
    for table in ("milk_types", "flavour_options", "extras"):      # how the table looked before this feature
        old.execute(f"ALTER TABLE {table} DROP COLUMN add_on_cents")
    menu.seed_menu(old)
    menu.migrate_menu(old)
    for table in ("milk_types", "flavour_options", "extras"):
        assert old.execute(f"SELECT COUNT(*) FROM {table} WHERE add_on_cents IS NOT NULL").fetchone()[0] == 0
    assert old.execute("SELECT COUNT(*) FROM product_sizes WHERE price_cents IS NOT NULL").fetchone()[0] == 0
    assert find_price_keys(menu.get_menu(old)) == set()
    menu.migrate_menu(old)                                           # safe to run again on every start


def test_the_switch_alone_is_not_enough_without_plus(admin, db):
    """Even if the setting says on (say, the plan was downgraded) a standard shop shows no prices."""
    boss, _ = admin
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('prices_enabled', '1')")
    db.commit()
    assert find_price_keys(boss.get("/api/menu").get_json()) == set()
    assert boss.get("/admin/api/prices").get_json()["enabled"] is False


def test_plus_but_switched_off_shows_no_prices(admin, monkeypatch):
    go_plus(monkeypatch)
    boss, _ = admin
    assert fill_all(boss).status_code == 200                         # all prices set, but not switched on
    assert find_price_keys(boss.get("/api/menu").get_json()) == set()


# ---------- Plus gate ----------
def test_a_standard_shop_cannot_set_prices_or_switch_them_on(admin):
    boss, _ = admin
    r = boss.post("/admin/api/prices", json={"sizes": []})
    assert r.status_code == 403 and r.get_json()["upgrade"] is True
    r = boss.post("/admin/api/prices/enabled", json={"enabled": True})
    assert r.status_code == 403 and "Plus" in r.get_json()["error"]
    assert boss.post("/admin/api/prices/enabled", json={"enabled": False}).status_code == 200   # off is always fine


def test_a_standard_shop_can_still_edit_the_lists(admin):
    boss, _ = admin
    r = boss.post("/admin/api/options/flavours", json={"name": "Salted caramel"})
    assert r.status_code == 201
    assert "Salted caramel" in [f["name"] for f in boss.get("/api/menu").get_json()["flavours"]]
    r = boss.post("/admin/api/options/flavours", json={"name": "Mocha syrup", "price_cents": 50})
    assert r.status_code == 403                                      # but a price on it is Plus


# ---------- the switch needs every price ----------
def test_switch_is_refused_until_every_price_is_set(admin, monkeypatch):
    go_plus(monkeypatch)
    boss, _ = admin
    r = boss.post("/admin/api/prices/enabled", json={"enabled": True})
    assert r.status_code == 400 and r.get_json()["missing"]
    assert "still to set" in r.get_json()["error"]
    assert boss.get("/admin/api/prices").get_json()["enabled"] is False
    snap = boss.get("/admin/api/prices").get_json()
    assert len(snap["missing"]) > 20                                 # every drink size, milk, flavour and extra


def test_switch_works_once_everything_is_set_and_prices_then_show(admin, customer, monkeypatch):
    go_plus(monkeypatch)
    boss, _ = admin
    assert fill_all(boss).status_code == 200
    assert boss.get("/admin/api/prices").get_json()["missing"] == []
    r = boss.post("/admin/api/prices/enabled", json={"enabled": True})
    assert r.status_code == 200 and r.get_json()["enabled"] is True
    sam, _ = customer
    m = sam.get("/api/menu").get_json()
    assert m["prices_on"] is True
    latte = next(p for c in m["categories"] for p in c["products"] if p["name"] == "Latte")
    assert all(s["price_cents"] == 450 for s in latte["sizes"])
    assert {"price_cents", "add_on_cents"} <= find_price_keys(m)
    # and off again hides them at once, from everyone
    boss.post("/admin/api/prices/enabled", json={"enabled": False})
    assert find_price_keys(sam.get("/api/menu").get_json()) == set()


def test_zero_counts_as_set_but_blank_does_not(admin, monkeypatch):
    go_plus(monkeypatch)
    boss, _ = admin
    fill_all(boss, cents=0)                                          # everything free: $0.00 is a real price
    assert boss.get("/admin/api/prices").get_json()["missing"] == []
    snap = boss.get("/admin/api/prices").get_json()
    d, s = snap["drinks"][0], snap["drinks"][0]["sizes"][0]
    boss.post("/admin/api/prices", json={"sizes": [{"product_id": d["id"], "size_id": s["size_id"], "price_cents": None}]})
    gaps = boss.get("/admin/api/prices").get_json()["missing"]
    assert gaps == [f"{d['name']} ({s['name']})"]


def test_clearing_a_price_while_prices_show_switches_them_off(admin, monkeypatch):
    go_plus(monkeypatch)
    boss, _ = admin
    fill_all(boss)
    boss.post("/admin/api/prices/enabled", json={"enabled": True})
    d, s = boss.get("/admin/api/prices").get_json()["drinks"][0], None
    s = d["sizes"][0]
    r = boss.post("/admin/api/prices", json={"sizes": [{"product_id": d["id"], "size_id": s["size_id"], "price_cents": None}]})
    assert r.status_code == 200 and r.get_json()["enabled"] is False
    assert find_price_keys(boss.get("/api/menu").get_json()) == set()


def test_bad_prices_are_refused_and_change_nothing(admin, monkeypatch):
    go_plus(monkeypatch)
    boss, _ = admin
    d = boss.get("/admin/api/prices").get_json()["drinks"][0]
    s0, s1 = d["sizes"][0]["size_id"], d["sizes"][-1]["size_id"]
    for bad in (-1, 100001, 4.5, "4", True, [4]):
        r = boss.post("/admin/api/prices", json={"sizes": [
            {"product_id": d["id"], "size_id": s0, "price_cents": 400},
            {"product_id": d["id"], "size_id": s1, "price_cents": bad}]})
        assert r.status_code == 400, bad
    after = boss.get("/admin/api/prices").get_json()["drinks"][0]
    assert all(s["price_cents"] is None for s in after["sizes"])     # the valid one was not saved either
    r = boss.post("/admin/api/prices", json={"sizes": [{"product_id": 99999, "size_id": 1, "price_cents": 100}]})
    assert r.status_code == 400


# ---------- editing the lists (everyone) ----------
def test_added_flavour_appears_for_customers_and_names_are_checked(admin, customer):
    boss, _ = admin
    assert boss.post("/admin/api/options/flavours", json={"name": "  Gingerbread  "}).status_code == 201
    names = [f["name"] for f in customer[0].get("/api/menu").get_json()["flavours"]]
    assert "Gingerbread" in names
    for bad in ("", "   ", "x" * 41, "gingerbread", "bad\x00name"):
        assert boss.post("/admin/api/options/flavours", json={"name": bad}).status_code == 400, bad
    assert boss.post("/admin/api/options/nonsense", json={"name": "A"}).status_code == 404


def test_a_new_extra_is_offered_on_every_drink(admin, customer):
    boss, _ = admin
    boss.post("/admin/api/options/extras", json={"name": "Whipped cream"})
    m = customer[0].get("/api/menu").get_json()
    products = [p for c in m["categories"] for p in c["products"]]
    assert products and all("Whipped cream" in [e["name"] for e in p["extras"]] for p in products)


def test_new_items_need_a_price_while_prices_show(admin, monkeypatch):
    go_plus(monkeypatch)
    boss, _ = admin
    fill_all(boss)
    boss.post("/admin/api/prices/enabled", json={"enabled": True})
    r = boss.post("/admin/api/options/flavours", json={"name": "Pumpkin spice"})
    assert r.status_code == 400 and "price" in r.get_json()["error"]
    r = boss.post("/admin/api/options/flavours", json={"name": "Pumpkin spice", "price_cents": 0})
    assert r.status_code == 201 and r.get_json()["enabled"] is True   # a free one is fine, prices stay on


def test_removing_and_renaming_options(admin, customer):
    boss, _ = admin
    snap = boss.get("/admin/api/prices").get_json()
    oat = next(m for m in snap["milks"] if m["name"] == "Oat milk")
    boss.post(f"/admin/api/options/milks/{oat['id']}", json={"active": False})
    assert "Oat milk" not in [m["name"] for m in customer[0].get("/api/menu").get_json()["milk_types"]]
    boss.post(f"/admin/api/options/milks/{oat['id']}", json={"name": "Oat (barista)", "active": True})
    assert "Oat (barista)" in [m["name"] for m in customer[0].get("/api/menu").get_json()["milk_types"]]
    r = boss.post(f"/admin/api/options/milks/{oat['id']}", json={"name": "Almond milk"})
    assert r.status_code == 400                                      # name already used


def test_cannot_remove_the_last_milk_or_the_no_flavour_choice(admin, db):
    boss, _ = admin
    snap = boss.get("/admin/api/prices").get_json()
    none_flavour = next(f for f in snap["flavours"] if f["is_default"])
    assert boss.post(f"/admin/api/options/flavours/{none_flavour['id']}", json={"active": False}).status_code == 400
    ids = [m["id"] for m in snap["milks"] if m["active"]]
    for mid in ids[:-1]:
        assert boss.post(f"/admin/api/options/milks/{mid}", json={"active": False}).status_code == 200
    assert boss.post(f"/admin/api/options/milks/{ids[-1]}", json={"active": False}).status_code == 400
    assert db.execute("SELECT COUNT(*) FROM milk_types WHERE active=1 AND is_default=1").fetchone()[0] == 1


def test_removing_the_default_milk_hands_the_default_on(admin, db):
    boss, _ = admin
    default = db.execute("SELECT id FROM milk_types WHERE is_default=1").fetchone()["id"]
    assert boss.post(f"/admin/api/options/milks/{default}", json={"active": False}).status_code == 200
    row = db.execute("SELECT id, active FROM milk_types WHERE is_default=1").fetchone()
    assert row["id"] != default and row["active"] == 1


def test_reordering_a_list(admin, customer):
    boss, _ = admin
    before = [f["name"] for f in customer[0].get("/api/menu").get_json()["flavours"]]
    second = next(f for f in boss.get("/admin/api/prices").get_json()["flavours"] if f["name"] == before[1])
    boss.post(f"/admin/api/options/flavours/{second['id']}", json={"move": "up"})
    after = [f["name"] for f in customer[0].get("/api/menu").get_json()["flavours"]]
    assert after[0] == before[1] and after[1] == before[0]


# ---------- who may use it ----------
def test_customers_and_visitors_cannot_use_the_prices_tools(customer, anon):
    sam, _ = customer
    for client, code in ((sam, 403), (anon, 401)):
        assert client.get("/admin/api/prices").status_code == code
        assert client.post("/admin/api/prices", json={}).status_code == code
        assert client.post("/admin/api/prices/enabled", json={"enabled": True}).status_code == code
        assert client.post("/admin/api/options/flavours", json={"name": "Sneaky"}).status_code == code
    assert sam.get("/prices").status_code == 403


def test_plan_setting_is_checked_and_can_be_overridden(monkeypatch):
    monkeypatch.setenv("PLAN", "standard")
    assert appmod.load_shop("pregocafe")["plan"] == "standard"
    monkeypatch.setenv("PLAN", "gold")
    try:
        appmod.load_shop("pregocafe")
        assert False, "an unknown plan must stop the app"
    except SystemExit as e:
        assert "plan must be" in str(e)


def test_prego_has_plus_but_prices_are_still_off_until_the_owner_switches_them_on(db, monkeypatch):
    """Plus only UNLOCKS the feature. A fresh or just-upgraded Prego database shows no prices."""
    monkeypatch.delenv("PLAN", raising=False)
    prego = appmod.load_shop("pregocafe")
    assert prego["plan"] == "plus"
    import prices
    assert prices.plan_is_plus(prego) is True
    assert prices.prices_visible(db, prego) is False
    assert find_price_keys(menu.get_menu(db, prices=prices.prices_visible(db, prego))) == set()


def test_prices_page_is_admin_only_and_in_the_menu(admin, customer):
    boss, _ = admin
    r = boss.get("/prices")
    assert r.status_code == 200 and "Menu &amp; Prices" in r.get_data(as_text=True)
    assert "Menu &amp; Prices" in boss.get("/settings").get_data(as_text=True)          # side menu item
    assert "Menu &amp; Prices" not in customer[0].get("/settings").get_data(as_text=True)
    assert customer[0].get("/prices").status_code == 403


# ---------- orders show prices (including ones placed before prices were on) ----------
from conftest import place   # noqa: E402


def pick(menu_json, kind, name):
    return next(x for x in menu_json[kind] if x["name"] == name)


def big_order(client):
    """2 x Latte with oat milk, vanilla and an extra shot."""
    m = client.get("/api/menu").get_json()
    latte = next(p for c in m["categories"] for p in c["products"] if p["name"] == "Latte")
    shot = next(e for e in latte["extras"] if e["name"] == "Extra shot")
    return place(client, m, "Latte", quantity=2, milk_type_id=pick(m, "milk_types", "Oat milk")["id"],
                 flavour_id=pick(m, "flavours", "Vanilla")["id"], extra_ids=[shot["id"]])


def order_keys(client):
    """Price-looking keys on every order shown to a customer (the page-level "total" is a count, so it is skipped)."""
    out = set()
    home = client.get("/api/home-status").get_json()
    orders = client.get("/api/my-orders").get_json()["orders"] + home["pending"] + home["ready"] + ([home["last"]] if home["last"] else [])
    for o in orders:
        out |= {k for k in ("total",) if k in o}
        out |= {k for line in o["items"] for k in ("price", "cents") if k in line}
        out |= find_price_keys(o)
    return out


def test_an_order_placed_before_prices_were_on_shows_its_price_once_they_are(admin, customer, monkeypatch):
    go_plus(monkeypatch)
    boss, _ = admin
    sam, _ = customer
    assert big_order(sam).status_code == 201                # placed while prices were off
    first = sam.get("/api/my-orders").get_json()["orders"][0]
    assert "total" not in first and "price" not in first["items"][0]
    fill_all(boss)
    boss.post("/admin/api/prices/enabled", json={"enabled": True})
    first = sam.get("/api/my-orders").get_json()["orders"][0]
    assert first["items"][0]["price"] == "$13.80" and first["total"] == "$13.80"     # (450+80+60+100) x 2
    staff = boss.get("/admin/api/orders?status=new").get_json()["orders"][0]
    assert staff["total"] == "$13.80"
    boss.post("/admin/api/orders/%d/status" % staff["id"], json={"status": "done"})
    assert boss.get("/admin/api/orders?status=done").get_json()["orders"][0]["total"] == "$13.80"
    assert sam.get("/api/home-status").get_json()["last"]["total"] == "$13.80"


def test_every_order_screen_is_price_free_while_prices_are_off(admin, customer, monkeypatch):
    go_plus(monkeypatch)
    boss, _ = admin
    sam, _ = customer
    big_order(sam)
    fill_all(boss)                                           # set but NOT switched on
    assert order_keys(sam) == set()
    staff = boss.get("/admin/api/orders?status=new").get_json()
    for o in staff["orders"]:
        assert "total" not in o and all("price" not in line and "cents" not in line for line in o["items"])


def test_a_price_is_saved_with_an_order_placed_while_prices_show(admin, customer, monkeypatch):
    go_plus(monkeypatch)
    boss, _ = admin
    sam, _ = customer
    fill_all(boss)
    boss.post("/admin/api/prices/enabled", json={"enabled": True})
    assert big_order(sam).status_code == 201
    # the owner later raises every drink price: that order keeps the price the customer saw
    snap = boss.get("/admin/api/prices").get_json()
    boss.post("/admin/api/prices", json={"sizes": [{"product_id": d["id"], "size_id": s["size_id"], "price_cents": 900}
                                                   for d in snap["drinks"] for s in d["sizes"]]})
    assert sam.get("/api/my-orders").get_json()["orders"][0]["total"] == "$13.80"
    # while an order placed before prices follows the current list
    boss.post("/admin/api/prices/enabled", json={"enabled": False})
    big_order(sam)
    boss.post("/admin/api/prices/enabled", json={"enabled": True})
    newest = sam.get("/api/my-orders").get_json()["orders"][0]
    assert newest["total"] == "$%d.%02d" % divmod((900 + 80 + 60 + 100) * 2, 100)


def test_an_order_with_an_unpriced_part_shows_no_total(admin, customer, monkeypatch):
    go_plus(monkeypatch)
    boss, _ = admin
    sam, _ = customer
    big_order(sam)
    fill_all(boss)
    shot = next(e for e in boss.get("/admin/api/prices").get_json()["extras"] if e["name"] == "Extra shot")
    boss.post("/admin/api/prices", json={"extras": [{"id": shot["id"], "price_cents": None}]})
    boss.post("/admin/api/options/extras/%d" % shot["id"], json={"active": False})   # removed: no longer needs a price
    assert boss.post("/admin/api/prices/enabled", json={"enabled": True}).status_code == 200
    order = sam.get("/api/my-orders").get_json()["orders"][0]
    assert order["total"] is None and order["items"][0]["price"] is None


def test_placing_an_order_reports_the_total_only_when_prices_show(admin, customer, monkeypatch):
    go_plus(monkeypatch)
    boss, _ = admin
    sam, _ = customer
    r = big_order(sam)
    assert r.status_code == 201 and "total" not in r.get_json()              # prices off: no money in the reply
    fill_all(boss)
    assert "total" not in big_order(sam).get_json()                          # set but still switched off
    boss.post("/admin/api/prices/enabled", json={"enabled": True})
    r = big_order(sam)
    assert r.get_json()["total"] == "$13.80"
    old = sam.get("/api/my-orders").get_json()["orders"][-1]                 # the very first order, placed with prices off
    done = boss.post("/admin/api/orders/%d/status" % old["id"], json={"status": "done"})
    assert done.status_code == 200
    again = sam.post("/api/orders/%d/reorder" % old["id"])
    assert again.status_code == 201 and again.get_json()["total"] == "$13.80"


def test_the_order_page_data_carries_prices_per_size_and_add_on(admin, customer, monkeypatch):
    go_plus(monkeypatch)
    boss, _ = admin
    fill_all(boss, cents=450)
    boss.post("/admin/api/prices/enabled", json={"enabled": True})
    m = customer[0].get("/api/menu").get_json()
    latte = next(p for c in m["categories"] for p in c["products"] if p["name"] == "Latte")
    assert [s["price_cents"] for s in latte["sizes"]] == [450] * len(latte["sizes"])
    assert pick(m, "milk_types", "Oat milk")["add_on_cents"] == 80
    assert next(e for e in latte["extras"] if e["name"] == "Extra shot")["add_on_cents"] == 100
    assert pick(m, "flavours", "Vanilla")["add_on_cents"] == 60


def test_a_single_size_drink_is_listed_by_its_name_alone(admin, monkeypatch):
    go_plus(monkeypatch)
    gaps = admin[0].get("/admin/api/prices").get_json()["missing"]
    assert "Macchiato" in gaps and "Macchiato (Regular)" not in gaps
    assert "Latte (Small)" in gaps                              # drinks with sizes keep the size


# ---------- favourites and "my usual" ----------
def make_favourite(client, name="Morning coffee", usual=False):
    m = client.get("/api/menu").get_json()
    latte = next(p for c in m["categories"] for p in c["products"] if p["name"] == "Latte")
    shot = next(e for e in latte["extras"] if e["name"] == "Extra shot")
    size = next(s for s in latte["sizes"] if s["is_default"])
    line = {"product_id": latte["id"], "size_id": size["id"], "quantity": 2, "milk_type_id": pick(m, "milk_types", "Oat milk")["id"],
            "flavour_id": pick(m, "flavours", "Vanilla")["id"], "extra_ids": [shot["id"]]}
    r = client.post("/api/favorites", json={"name": name, "items": [line]})
    assert r.status_code == 201
    if usual:
        client.post("/api/favorites/%d/usual" % r.get_json()["id"])
    return r.get_json()["id"]


def test_saved_favourites_show_a_price_only_when_prices_are_on(admin, customer, monkeypatch):
    go_plus(monkeypatch)
    boss, _ = admin
    sam, _ = customer
    make_favourite(sam)
    off = sam.get("/api/favorites").get_json()["favorites"][0]
    assert "total" not in off and all("price" not in i for i in off["items"])           # prices off: none
    fill_all(boss)
    boss.post("/admin/api/prices/enabled", json={"enabled": True})
    on = sam.get("/api/favorites").get_json()["favorites"][0]                           # saved BEFORE prices were on
    assert on["total"] == "$13.80" and on["items"][0]["price"] == "$13.80"              # (450+80+60+100) x 2
    boss.post("/admin/api/prices/enabled", json={"enabled": False})
    assert "total" not in sam.get("/api/favorites").get_json()["favorites"][0]


def test_a_favourite_with_an_unpriced_part_shows_no_total(admin, customer, monkeypatch):
    go_plus(monkeypatch)
    boss, _ = admin
    sam, _ = customer
    make_favourite(sam)
    fill_all(boss)
    boss.post("/admin/api/prices/enabled", json={"enabled": True})
    fav = sam.get("/api/favorites").get_json()["favorites"][0]
    shot = next(e for e in boss.get("/admin/api/prices").get_json()["extras"] if e["name"] == "Extra shot")
    boss.post("/admin/api/options/extras/%d" % shot["id"], json={"active": False})   # the favourite's extra is removed
    gone = sam.get("/api/favorites").get_json()["favorites"][0]
    assert gone["available"] is False and "total" not in gone and fav["total"] == "$13.80"


def test_the_usual_button_and_favourite_orders_carry_the_total(admin, customer, monkeypatch):
    go_plus(monkeypatch)
    boss, _ = admin
    sam, _ = customer
    fid = make_favourite(sam, usual=True)
    assert "Total" not in sam.get("/home").get_data(as_text=True).split("u-sub")[1].split("</button>")[0]
    assert "total" not in sam.post("/api/favorites/%d/order" % fid).get_json()
    fill_all(boss)
    boss.post("/admin/api/prices/enabled", json={"enabled": True})
    html = sam.get("/home").get_data(as_text=True)
    assert "Total $13.80" in html.split("u-sub")[1].split("</button>")[0]
    assert sam.post("/api/favorites/%d/order" % fid).get_json()["total"] == "$13.80"


# ---------- plan badge on Home (admins only) ----------
def test_home_shows_the_plan_badge_to_admins_only(admin, customer, monkeypatch):
    boss, _ = admin
    sam, _ = customer
    assert "Starter plan" in boss.get("/home").get_data(as_text=True)              # standard shows as Starter
    go_plus(monkeypatch)
    html = boss.get("/home").get_data(as_text=True)
    assert "Plus plan" in html and "Starter plan" not in html
    for page in ("/home", "/place-order", "/settings"):
        body = sam.get(page).get_data(as_text=True)
        assert "Plus plan" not in body and "Starter plan" not in body and "plan-badge" not in body


def test_place_order_page_shows_a_greyed_out_food_label(customer):
    sam, _ = customer
    html = sam.get("/place-order").get_data(as_text=True)
    assert "Espresso &amp; Coffee" in html
    assert '<li class="soon" id="tabFood" aria-disabled="true">Food</li>' in html     # greyed until the menu has food
