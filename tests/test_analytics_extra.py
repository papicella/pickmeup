"""Analytics extras: busiest hours, the day-and-hour grid, wait times, milk / size / hot-iced splits and new-versus-returning
customers. All of it follows the page's one rule: a customer only ever sees their own orders."""
from datetime import datetime

import app as appmod
from conftest import make_user, place, sign_in

YEAR = datetime.now(appmod.LOCAL_TZ).year


def finish(db, oid, created, completed=None):
    """Make an order completed, with chosen UTC timestamps ('YYYY-MM-DD HH:MM:SS')."""
    db.execute("UPDATE orders SET status='done', created_at=?, completed_at=? WHERE id=?", (created, completed, oid))
    db.commit()


def api(client, month=0):
    return client.get(f"/api/analytics?year={YEAR}&month={month}").get_json()


def test_busiest_hours_use_the_melbourne_hour_and_flag_the_peak(customer, admin, menu, db):
    c, _ = customer
    stamps = [f"{YEAR}-03-10 21:05:00", f"{YEAR}-03-11 21:40:00", f"{YEAR}-03-12 23:30:00"]    # two at one hour, one later
    for s in stamps:
        finish(db, place(c, menu).get_json()["order_id"], s)
    want = [0] * 24
    for s in stamps:
        want[appmod.to_local(s).hour] += 1
    d = api(admin[0])
    assert [h["count"] for h in d["by_hour"]] == want
    assert len(d["by_hour"]) == 24
    peak = [h for h in d["by_hour"] if h["current"]]
    assert len(peak) == 1 and peak[0]["count"] == max(want)


def test_grid_is_seven_days_by_twenty_four_hours(customer, admin, menu, db):
    c, _ = customer
    s = f"{YEAR}-03-10 21:05:00"
    finish(db, place(c, menu).get_json()["order_id"], s)
    heat = api(admin[0])["heat"]
    local = appmod.to_local(s)
    assert len(heat["rows"]) == 7 and all(len(r) == 24 for r in heat["rows"])
    assert heat["rows"][local.weekday()][local.hour] == 1 and heat["max"] == 1
    assert heat["days"][0] == "Mon"


def test_wait_ignores_orders_left_ready_for_hours(customer, admin, menu, db):
    c, _ = customer
    base = f"{YEAR}-03-10 "
    for start, end in (("21:00:00", "21:02:00"), ("21:10:00", "21:14:00"), ("21:20:00", "21:26:00")):
        finish(db, place(c, menu).get_json()["order_id"], base + start, base + end)
    finish(db, place(c, menu).get_json()["order_id"], base + "10:00:00", base + "15:00:00")      # five hours: forgotten
    w = api(admin[0])["wait"]
    assert w == {"avg": 4.0, "median": 4.0, "n": 3, "skipped": 1}


def test_no_wait_figure_without_completed_times(customer, admin, menu, db):
    c, _ = customer
    finish(db, place(c, menu).get_json()["order_id"], f"{YEAR}-03-10 21:00:00", None)
    assert api(admin[0])["wait"] is None


def test_milk_and_size_splits_count_cups_and_skip_no_milk(customer, admin, menu, db):
    c, _ = customer
    for oid_milk_size in (("Oat milk", "Small"), ("Oat milk", "Large"), ("Soy milk", "Small"), ("", "Small")):
        oid = place(c, menu).get_json()["order_id"]
        finish(db, oid, f"{YEAR}-03-10 21:00:00", f"{YEAR}-03-10 21:05:00")
        db.execute("UPDATE order_items SET milk_type_name=?, size_name=? WHERE order_id=?", (oid_milk_size[0], oid_milk_size[1], oid))
        db.commit()
    d = api(admin[0])
    milk = {s["name"]: s["count"] for s in d["milk"]["slices"]}
    assert milk == {"Oat milk": 2, "Soy milk": 1} and d["milk"]["total"] == 3      # the drink with no milk is not counted
    sizes = {s["name"]: s["count"] for s in d["sizes"]["slices"]}
    assert sizes == {"Small": 3, "Large": 1}


def test_small_slices_are_joined_as_other():
    out = appmod.split_top({"a": 10, "b": 9, "c": 8, "d": 7, "e": 6, "f": 2, "g": 1}, keep=5)
    assert [s["name"] for s in out["slices"]] == ["a", "b", "c", "d", "e", "Other"]
    assert out["slices"][-1]["count"] == 3 and out["total"] == 43
    assert appmod.split_top({}) == {"total": 0, "slices": []}


def test_hot_and_iced_split_only_appears_when_both_exist(customer, admin, menu, db):
    c, _ = customer
    a = place(c, menu).get_json()["order_id"]
    b = place(c, menu).get_json()["order_id"]
    for oid in (a, b):
        finish(db, oid, f"{YEAR}-03-10 21:00:00", f"{YEAR}-03-10 21:05:00")
    assert api(admin[0])["temp"] is None                                  # only hot drinks so far
    db.execute("UPDATE order_items SET product_name='Iced Latte' WHERE order_id=?", (b,))
    db.commit()
    temp = {s["name"]: s["count"] for s in api(admin[0])["temp"]["slices"]}
    assert temp == {"Hot": 1, "Iced": 1}


def test_customers_see_only_their_own_numbers_and_no_staff_pieces(customer, admin, menu, db):
    c, _ = customer
    other = appmod.app.test_client()
    sign_in(other, make_user(db, "alex"))
    mine = place(c, menu).get_json()["order_id"]
    finish(db, mine, f"{YEAR}-03-10 21:00:00", f"{YEAR}-03-10 21:03:00")
    for _ in range(2):
        finish(db, place(other, menu).get_json()["order_id"], f"{YEAR}-03-10 21:00:00", f"{YEAR}-03-10 21:09:00")
    d = api(c)
    assert sum(h["count"] for h in d["by_hour"]) == 1
    assert d["wait"]["n"] == 1 and d["wait"]["avg"] == 3.0                # not polluted by the other customer's 9 minute waits
    assert d["heat"] is None and d["customers"] is None                   # staff-only pieces are not sent to customers at all
    assert sum(h["count"] for h in api(admin[0])["by_hour"]) == 3


def test_new_versus_returning_customers(customer, admin, menu, db):
    c, _ = customer
    other = appmod.app.test_client()
    sign_in(other, make_user(db, "alex"))
    finish(db, place(c, menu).get_json()["order_id"], f"{YEAR - 1}-06-10 21:00:00", f"{YEAR - 1}-06-10 21:05:00")    # Sam ordered last year
    finish(db, place(c, menu).get_json()["order_id"], f"{YEAR}-03-10 21:00:00", f"{YEAR}-03-10 21:05:00")            # and again this year
    finish(db, place(other, menu).get_json()["order_id"], f"{YEAR}-03-11 21:00:00", f"{YEAR}-03-11 21:05:00")        # Alex is new this year
    assert api(admin[0])["customers"] == {"new": 1, "returning": 1}


def test_a_period_with_no_orders_has_safe_empty_shapes(admin):
    d = api(admin[0])
    assert d["wait"] is None and d["temp"] is None and d["customers"] == {"new": 0, "returning": 0}
    assert d["milk"] == {"total": 0, "slices": []} and d["sizes"] == {"total": 0, "slices": []}
    assert not any(h["current"] for h in d["by_hour"]) and d["heat"]["max"] == 0
