"""'Get your shop ready' checklist and the owner's test order. The test order rings the alerts and lands on the counter screen like
a real one, and is deleted when it is marked Done, so it never reaches reports, loyalty or customer lists."""
import app as appmod


def steps(boss):
    return {s["key"]: s["done"] for s in boss.get("/admin/api/setup").get_json()["steps"]}


def test_a_new_shop_shows_the_checklist_with_nothing_done(admin):
    boss, _ = admin
    d = boss.get("/admin/api/setup").get_json()
    assert d["show"] is True
    assert [s["key"] for s in d["steps"]] == ["alerts", "hours", "menu", "poster", "test"]
    assert not any(s["done"] for s in d["steps"])


def test_opening_a_page_ticks_its_step(admin):
    boss, _ = admin
    boss.get("/settings/hours"); boss.get("/prices"); boss.get("/poster")
    assert steps(boss) == {"alerts": False, "hours": True, "menu": True, "poster": True, "test": False}


def add_subscription(db, uid):
    db.execute("INSERT INTO push_subscriptions (user_id, endpoint, p256dh, auth) VALUES (?, 'https://push.example/1', 'k', 'a')", (uid,)); db.commit()


def test_turning_alerts_on_for_this_phone_ticks_that_step(admin, db):
    boss, uid = admin
    add_subscription(db, uid)
    assert steps(boss)["alerts"] is True


def test_hide_and_all_done_both_hide_the_card(admin, db):
    boss, uid = admin
    boss.post("/admin/api/setup", json={"hide": True})
    assert boss.get("/admin/api/setup").get_json()["show"] is False


def test_the_card_goes_away_when_every_step_is_done(admin, db):
    boss, uid = admin
    add_subscription(db, uid)
    boss.get("/settings/hours"); boss.get("/prices"); boss.get("/poster")
    assert boss.get("/admin/api/setup").get_json()["show"] is True
    boss.post("/admin/api/test-order")
    oid = db.execute("SELECT id FROM orders WHERE is_test=1").fetchone()["id"]
    boss.post(f"/admin/api/orders/{oid}/status", json={"status": "done"})
    assert boss.get("/admin/api/setup").get_json()["show"] is False


def test_only_an_admin_can_use_the_checklist_and_test_order(customer, anon):
    assert customer[0].get("/admin/api/setup").status_code in (302, 401, 403)
    assert customer[0].post("/admin/api/test-order").status_code in (302, 401, 403)
    assert anon.post("/admin/api/test-order").status_code in (302, 401, 403)


def test_a_test_order_lands_in_pending_and_is_labelled(admin, db):
    boss, _ = admin
    r = boss.post("/admin/api/test-order")
    assert r.status_code == 201
    row = db.execute("SELECT * FROM orders WHERE id=?", (r.get_json()["order_id"],)).fetchone()
    assert row["is_test"] == 1 and row["status"] == "new" and "TEST ORDER" in row["comments"]
    pending = boss.get("/admin/api/orders").get_json()
    assert any("TEST ORDER" in (o.get("comments") or "") for o in pending["orders"])


def test_marking_a_test_order_done_deletes_it_and_nothing_is_counted(admin, db):
    boss, _ = admin
    oid = boss.post("/admin/api/test-order").get_json()["order_id"]
    r = boss.post(f"/admin/api/orders/{oid}/status", json={"status": "done"})
    assert r.status_code == 200 and r.get_json()["test"] is True
    assert db.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM order_items").fetchone()[0] == 0
    assert steps(boss)["test"] is True


def test_sending_another_test_replaces_the_old_one(admin, db):
    boss, _ = admin
    boss.post("/admin/api/test-order"); boss.post("/admin/api/test-order")
    assert db.execute("SELECT COUNT(*) FROM orders WHERE is_test=1").fetchone()[0] == 1


def test_a_real_order_is_not_a_test_order(admin, customer, menu, db):
    from conftest import place
    boss, _ = admin
    oid = place(customer[0], menu).get_json()["order_id"]
    assert db.execute("SELECT is_test FROM orders WHERE id=?", (oid,)).fetchone()["is_test"] == 0
    boss.post(f"/admin/api/orders/{oid}/status", json={"status": "done"})
    assert db.execute("SELECT status FROM orders WHERE id=?", (oid,)).fetchone()["status"] == "done"


def test_a_shop_that_has_already_served_customers_never_sees_the_card(admin, customer, menu, db):
    from conftest import place
    boss, _ = admin
    assert boss.get("/admin/api/setup").get_json()["show"] is True              # new shop: shown
    oid = place(customer[0], menu).get_json()["order_id"]
    assert boss.get("/admin/api/setup").get_json()["show"] is True              # an order waiting is not enough
    boss.post(f"/admin/api/orders/{oid}/status", json={"status": "done"})
    assert boss.get("/admin/api/setup").get_json()["show"] is False             # one real completed order: running


def test_a_test_order_does_not_count_as_a_running_shop(admin, db):
    boss, _ = admin
    oid = boss.post("/admin/api/test-order").get_json()["order_id"]
    db.execute("UPDATE orders SET status='done' WHERE id=?", (oid,)); db.commit()       # even if it were left done
    assert boss.get("/admin/api/setup").get_json()["show"] is True
