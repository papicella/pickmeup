"""Pill order: the owner moves the pills of the order page (Espresso & Coffee, Food, and their own sections) one place left
or right. It starts as coffee, food, then the sections; customers see the saved order in /api/menu; it is admin only."""
import menu as menumod


def add_section(boss, name):
    return boss.post("/admin/api/sections", json={"name": name}).get_json()["new_section_id"]


def move(boss, key, direction):
    return boss.post("/admin/api/pills/move", json={"key": key, "move": direction})


def order(client):
    return client.get("/api/menu").get_json()["pill_order"]


def test_the_default_order_is_coffee_food_then_sections(admin, customer):
    boss, _ = admin
    a = add_section(boss, "Cakes"); b = add_section(boss, "Lunch")
    assert order(customer[0]) == ["coffee", "food", f"s{a}", f"s{b}"]


def test_move_a_pill_left_and_right(admin, customer):
    boss, _ = admin
    a = add_section(boss, "Cakes")
    assert move(boss, f"s{a}", "left").status_code == 200
    assert order(customer[0]) == ["coffee", f"s{a}", "food"]
    assert move(boss, "coffee", "right").status_code == 200
    assert order(customer[0]) == [f"s{a}", "coffee", "food"]
    assert move(boss, "coffee", "right").status_code == 200
    assert order(customer[0]) == [f"s{a}", "food", "coffee"]


def test_the_built_in_pills_can_move_too(admin, customer):
    boss, _ = admin
    assert move(boss, "food", "left").status_code == 200
    assert order(customer[0]) == ["food", "coffee"]


def test_moving_past_the_end_changes_nothing(admin, customer):
    boss, _ = admin
    assert move(boss, "coffee", "left").status_code == 200          # already first
    assert move(boss, "food", "right").status_code == 200           # already last
    assert order(customer[0]) == ["coffee", "food"]


def test_a_new_section_goes_to_the_end_of_the_saved_order(admin, customer):
    boss, _ = admin
    move(boss, "food", "left")
    a = add_section(boss, "Cakes")
    assert order(customer[0]) == ["food", "coffee", f"s{a}"]


def test_a_removed_section_leaves_the_order_and_comes_back_at_the_end(admin, customer):
    boss, _ = admin
    a = add_section(boss, "Cakes"); b = add_section(boss, "Lunch")
    move(boss, f"s{b}", "left")                                      # coffee, food, Lunch, Cakes
    boss.post(f"/admin/api/sections/{b}", json={"active": False})
    assert order(customer[0]) == ["coffee", "food", f"s{a}"]
    boss.post(f"/admin/api/sections/{b}", json={"active": True})
    assert order(customer[0]) == ["coffee", "food", f"s{b}", f"s{a}"]   # its saved place is kept


def test_bad_requests_are_refused(admin):
    boss, _ = admin
    assert move(boss, "nope", "left").status_code == 400
    assert move(boss, "coffee", "up").status_code == 400
    assert boss.post("/admin/api/pills/move", json={}).status_code == 400


def test_only_an_admin_can_move_pills(customer, anon):
    assert move(customer[0], "food", "left").status_code in (302, 401, 403)
    assert move(anon, "food", "left").status_code in (302, 401, 403)


def test_a_damaged_saved_order_falls_back_to_the_default(db, admin):
    for bad in ("not json", '"coffee"', "[1, 2]", '["food", "food", "zzz"]'):
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('pill_order', ?)", (bad,)); db.commit()
        got = menumod.pill_order(db)
        assert sorted(got) == ["coffee", "food"]                     # nothing lost, nothing doubled


def test_the_owner_screen_gets_the_pills_with_names(admin):
    boss, _ = admin
    a = add_section(boss, "Cakes")
    move(boss, f"s{a}", "left")
    pills = boss.get("/admin/api/prices").get_json()["pills"]
    assert pills == [{"key": "coffee", "name": "Espresso & Coffee"}, {"key": f"s{a}", "name": "Cakes"},
                     {"key": "food", "name": "Food"}]
