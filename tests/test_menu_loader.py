"""Loading a new shop's own menu from a file: checks, safety rules, and what customers then see."""
import copy
import json
import os
import subprocess
import sys

import pytest

import app as appmod
import menu_loader
from conftest import place


def spec():
    return {
        "milk_types": {"Cow's Milk (Full)": 0, "Oat milk": 100},
        "flavours": {"Vanilla": 50},                                    # "None" is added for us
        "extras": {"Extra shot": 50},
        "categories": [{"name": "Espresso & Coffee", "products": [
            {"name": "Flat White", "milk": "required", "flavour": True, "sizes": ["R"], "price_cents": {"R": 550}, "extras": ["Extra shot"]},
            {"name": "Black", "milk": "none", "sizes": ["R"], "price_cents": {"R": 500}},
            {"name": "Lavender Latte", "description": "Calm", "milk": "required", "sizes": ["S", "L"], "default_size": "S",
             "price_cents": {"S": 750, "L": 850}}]}],
        "sections": [{"name": "Kids", "items": [{"name": "Babyccino", "price_cents": 150}, {"name": "OJ (8 oz)", "price_cents": None}]}],
    }


def names(db, table, col="name"):
    return [r[0] for r in db.execute(f"SELECT {col} FROM {table} ORDER BY id")]


# ---------- the checks ----------
def test_a_good_file_has_no_problems():
    assert menu_loader.check_spec(spec()) == []


@pytest.mark.parametrize("change, fragment", [
    (lambda s: s.update(categories=[]), "categories"),
    (lambda s: s["categories"][0]["products"][0].update(milk="lots"), "milk must be"),
    (lambda s: s["categories"][0]["products"][0].update(sizes=["XL"]), "sizes must be"),
    (lambda s: s["categories"][0]["products"][0].update(sizes=["S", "S"]), "sizes must be"),
    (lambda s: s["categories"][0]["products"][0].update(default_size="L"), "default_size"),
    (lambda s: s["categories"][0]["products"][0].update(price_cents={"L": 5}), "price_cents"),
    (lambda s: s["categories"][0]["products"][0].update(price_cents={"R": -1}), "price_cents"),
    (lambda s: s["categories"][0]["products"][0].update(price_cents={"R": 5.5}), "price_cents"),
    (lambda s: s["categories"][0]["products"][0].update(extras=["Extra hot"]), "not in the"),
    (lambda s: s["categories"][0]["products"].append(dict(s["categories"][0]["products"][1], name="black")), "used twice"),
    (lambda s: s["sections"][0]["items"].append({"name": "flat white"}), "used twice"),
    (lambda s: s["sections"].append({"name": "Food", "items": []}), "built-in pill"),
    (lambda s: s["sections"].append({"name": "kids", "items": []}), "twice"),
    (lambda s: s["sections"].append({"name": "A name that is far too long", "items": []}), "longer than"),
    (lambda s: s.update(sections=[{"name": f"S{i}", "items": []} for i in range(7)]), "up to 6"),
    (lambda s: s["sections"][0]["items"].append({"name": "Bad", "price_cents": "5"}), "whole cents"),
])
def test_each_kind_of_mistake_is_reported(change, fragment):
    s = spec()
    change(s)
    assert any(fragment in p for p in menu_loader.check_spec(s))


def test_every_problem_is_listed_not_just_the_first():
    s = spec()
    s["categories"][0]["products"][0]["milk"] = "lots"
    s["sections"].append({"name": "Food", "items": []})
    assert len(menu_loader.check_spec(s)) >= 2


# ---------- loading ----------
def test_the_file_replaces_the_default_drinks_completely(db):
    assert "Latte" in names(db, "products")                         # Prego's starting menu is there to begin with
    report = menu_loader.load_menu(db, spec())
    assert names(db, "products") == ["Flat White", "Black", "Lavender Latte"]
    assert report["drinks"] == 3 and report["sections"] == 1
    assert names(db, "milk_types") == ["Cow's Milk (Full)", "Oat milk"]
    assert names(db, "flavour_options") == ["None", "Vanilla"]       # "None" added first, and is the default
    assert db.execute("SELECT is_default FROM flavour_options WHERE name='None'").fetchone()[0] == 1
    assert names(db, "extras") == ["Extra shot"]


def test_prices_sizes_and_defaults_are_stored(db):
    menu_loader.load_menu(db, spec())
    rows = db.execute("SELECT p.name, s.code, ps.price_cents, ps.is_default FROM product_sizes ps "
                      "JOIN products p ON p.id=ps.product_id JOIN sizes s ON s.id=ps.size_id ORDER BY p.id, s.id").fetchall()
    assert [tuple(r) for r in rows] == [("Flat White", "R", 550, 1), ("Black", "R", 500, 1),
                                        ("Lavender Latte", "S", 750, 1), ("Lavender Latte", "L", 850, 0)]
    assert db.execute("SELECT add_on_cents FROM milk_types WHERE name='Oat milk'").fetchone()[0] == 100
    assert db.execute("SELECT add_on_cents FROM extras WHERE name='Extra shot'").fetchone()[0] == 50


def test_loading_never_switches_prices_on(db):
    menu_loader.load_menu(db, spec())
    assert db.execute("SELECT 1 FROM settings WHERE key='prices_enabled' AND value='1'").fetchone() is None


def test_options_default_to_off_unless_the_file_turns_them_on(db):
    menu_loader.load_menu(db, spec())
    flat = db.execute("SELECT allow_sugar, allow_flavour, allow_milk_amount FROM products WHERE name='Flat White'").fetchone()
    black = db.execute("SELECT allow_sugar, allow_flavour, allow_milk_amount FROM products WHERE name='Black'").fetchone()
    assert tuple(flat) == (0, 1, 0) and tuple(black) == (0, 0, 0)


def test_lists_not_in_the_file_are_left_as_they_were(db):
    s = spec()
    for k in ("milk_types", "flavours", "extras"):
        del s[k]
    s["categories"][0]["products"][0]["extras"] = []
    before = (names(db, "milk_types"), names(db, "flavour_options"))
    menu_loader.load_menu(db, s)
    assert (names(db, "milk_types"), names(db, "flavour_options")) == before


def test_sections_and_their_items_are_created(db):
    menu_loader.load_menu(db, spec())
    assert names(db, "menu_sections") == ["Kids"]
    rows = db.execute("SELECT name, price_cents, section_id IS NOT NULL FROM food_items ORDER BY id").fetchall()
    assert [tuple(r) for r in rows] == [("Babyccino", 150, 1), ("OJ (8 oz)", None, 1)]


# ---------- safety ----------
def test_a_shop_with_orders_is_refused_and_left_alone(db, customer, menu):
    assert place(customer[0], menu).status_code == 201
    before = names(db, "products")
    with pytest.raises(menu_loader.MenuLoadError) as e:
        menu_loader.load_menu(db, spec())
    assert "order" in str(e.value) and names(db, "products") == before


def test_a_shop_with_favourites_is_refused(db, customer, menu):
    from conftest import drink
    assert customer[0].post("/api/favorites", json={"name": "Mine", "items": [drink(menu)]}).status_code == 201
    with pytest.raises(menu_loader.MenuLoadError) as e:
        menu_loader.load_menu(db, spec())
    assert "favourite" in str(e.value)


def test_a_bad_file_changes_nothing(db):
    s = spec()
    s["categories"][0]["products"][0]["milk"] = "lots"
    before = names(db, "products")
    with pytest.raises(menu_loader.MenuLoadError):
        menu_loader.load_menu(db, s)
    assert names(db, "products") == before


def test_a_dry_run_changes_nothing_but_reports(db):
    before = names(db, "products")
    report = menu_loader.load_menu(db, spec(), dry_run=True)
    assert report["dry_run"] is True and report["drinks"] == 3
    assert names(db, "products") == before and names(db, "menu_sections") == []


def test_a_failure_part_way_rolls_everything_back(db, monkeypatch):
    real = menu_loader._replace

    def explode(conn, sp):
        real(conn, sp)
        raise RuntimeError("disk full")
    monkeypatch.setattr(menu_loader, "_replace", explode)
    before = names(db, "products")
    with pytest.raises(RuntimeError):
        menu_loader.load_menu(db, spec())
    assert names(db, "products") == before and names(db, "milk_types")[0] == "Cow's Milk (Full)"


# ---------- what customers see ----------
def test_customers_see_the_new_menu_and_can_order_from_it(db, customer, menu):
    menu_loader.load_menu(db, spec())
    m = customer[0].get("/api/menu").get_json()
    assert [p["name"] for p in m["categories"][0]["products"]] == ["Flat White", "Black", "Lavender Latte"]
    assert [s["name"] for s in m["sections"]] == ["Kids"]
    lav = next(p for p in m["categories"][0]["products"] if p["name"] == "Lavender Latte")
    assert [s["name"] for s in lav["sizes"]] == ["Small", "Large"]
    line = {"product_id": lav["id"], "size_id": lav["sizes"][1]["id"], "milk_type_id": m["milk_types"][0]["id"], "quantity": 2}
    assert customer[0].post("/api/orders", json={"items": [line]}).status_code == 201
    kid = m["sections"][0]["items"][0]
    assert customer[0].post("/api/orders", json={"items": [{"food_id": kid["id"], "quantity": 1}]}).status_code == 201


# ---------- first start of a new shop ----------
def test_the_menu_file_loads_once_at_first_start(db, tmp_path):
    f = tmp_path / "newshop.load-menu.json"
    f.write_text(json.dumps(spec()))
    report = menu_loader.load_shop_file(db, str(f))
    assert report and report["drinks"] == 3
    assert menu_loader.load_shop_file(db, str(f)) is None            # never twice
    assert db.execute("SELECT 1 FROM settings WHERE key='menu_file_loaded'").fetchone()


def test_no_file_means_nothing_happens(db, tmp_path):
    before = names(db, "products")
    assert menu_loader.load_shop_file(db, str(tmp_path / "nope.json")) is None
    assert names(db, "products") == before


def test_a_shop_that_has_gone_live_skips_the_file_quietly(db, customer, menu, tmp_path):
    place(customer[0], menu)
    f = tmp_path / "x.load-menu.json"
    f.write_text(json.dumps(spec()))
    before = names(db, "products")
    assert menu_loader.load_shop_file(db, str(f)) is None            # the file may still be in the image after go-live
    assert names(db, "products") == before


def test_a_broken_file_stops_the_first_start_loudly(db, tmp_path):
    f = tmp_path / "x.load-menu.json"
    s = spec()
    s["categories"] = []
    f.write_text(json.dumps(s))
    with pytest.raises(menu_loader.MenuLoadError):
        menu_loader.load_shop_file(db, str(f))


# ---------- the command-line tool ----------
def run_cli(*args):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = {k: v for k, v in os.environ.items() if k not in ("PREGO_DATA_DIR",)}
    return subprocess.run([sys.executable, os.path.join(root, "scripts", "load_menu.py"), *args],
                          capture_output=True, text=True, env=env)


def test_cli_check_reports_problems_and_touches_nothing(tmp_path):
    good = tmp_path / "g.json"
    good.write_text(json.dumps(spec()))
    r = run_cli(str(good), "--data-dir", str(tmp_path / "d"), "--check")
    assert r.returncode == 0 and "fine" in r.stdout and not (tmp_path / "d").exists()
    bad = tmp_path / "b.json"
    s = spec()
    s["categories"][0]["products"][0]["milk"] = "lots"
    bad.write_text(json.dumps(s))
    r = run_cli(str(bad), "--data-dir", str(tmp_path / "d"), "--check")
    assert r.returncode == 1 and "milk must be" in r.stdout


def test_cli_will_not_touch_prego_local_data_folder(tmp_path):
    good = tmp_path / "g.json"
    good.write_text(json.dumps(spec()))
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = run_cli(str(good), "--data-dir", os.path.join(root, "data"))
    assert r.returncode == 1 and "Prego" in r.stdout


def test_cli_loads_into_a_scratch_folder(tmp_path):
    good = tmp_path / "g.json"
    good.write_text(json.dumps(spec()))
    r = run_cli(str(good), "--data-dir", str(tmp_path / "scratch"))
    assert r.returncode == 0 and "Loaded: 3 drinks, 1 sections" in r.stdout, r.stdout + r.stderr
    again = run_cli(str(good), "--data-dir", str(tmp_path / "scratch"), "--dry-run")
    assert again.returncode == 0 and "DRY RUN" in again.stdout


def test_sizes_are_listed_smallest_to_largest_with_regular_before_large(db):
    sp = spec()
    sp["categories"][0]["products"][0].update(sizes=["L", "R"], price_cents={"R": 500, "L": 600}, default_size="R")
    menu_loader.load_menu(db, sp)
    order = [r[0] for r in db.execute("SELECT code FROM sizes ORDER BY sort_order")]
    assert order.index("S") < order.index("R") < order.index("M") < order.index("L")
