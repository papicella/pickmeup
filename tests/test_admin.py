"""Staff: pending and completed orders, marking done, undo, alerts, customers, suggestions, analytics."""
from datetime import datetime, timedelta, timezone

import app as appmod
from conftest import drink, make_user, place, sign_in


def setup_order(customer, menu):
    c, _ = customer
    return place(c, menu).get_json()["order_id"]


def test_pending_orders_appear_for_staff(customer, admin, menu):
    oid = setup_order(customer, menu)
    data = admin[0].get("/admin/api/orders?status=new").get_json()
    assert data["counts"]["pending"] == 1
    assert data["orders"][0]["id"] == oid and data["orders"][0]["customer"] == "Sam"


def test_mark_done_then_it_moves_tabs(customer, admin, menu):
    oid = setup_order(customer, menu)
    boss, boss_id = admin
    assert boss.post(f"/admin/api/orders/{oid}/status", json={"status": "done"}).status_code == 200
    assert boss.get("/admin/api/orders?status=new").get_json()["orders"] == []
    done = boss.get("/admin/api/orders?status=done").get_json()
    assert [o["id"] for o in done["orders"]] == [oid]
    assert done["orders"][0]["completed_by"] == "Boss"


def test_undo_moves_a_todays_order_back_to_pending(customer, admin, menu):
    oid = setup_order(customer, menu)
    boss, _ = admin
    boss.post(f"/admin/api/orders/{oid}/status", json={"status": "done"})
    assert boss.post(f"/admin/api/orders/{oid}/status", json={"status": "new"}).status_code == 200
    assert boss.get("/admin/api/orders?status=new").get_json()["counts"]["pending"] == 1


def test_cannot_move_back_an_order_completed_on_an_earlier_day(customer, admin, menu, db):
    oid = setup_order(customer, menu)
    boss, _ = admin
    boss.post(f"/admin/api/orders/{oid}/status", json={"status": "done"})
    two_days_ago = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")
    db.execute("UPDATE orders SET completed_at=? WHERE id=?", (two_days_ago, oid))
    db.commit()
    r = boss.post(f"/admin/api/orders/{oid}/status", json={"status": "new"})
    assert r.status_code == 400
    assert db.execute("SELECT status FROM orders WHERE id=?", (oid,)).fetchone()[0] == "done"


def test_status_must_be_new_or_done_and_order_must_exist(admin):
    boss, _ = admin
    assert boss.post("/admin/api/orders/1/status", json={"status": "banana"}).status_code == 400
    assert boss.post("/admin/api/orders/999/status", json={"status": "done"}).status_code == 404


def test_customer_is_told_once_when_done_and_can_dismiss(customer, admin, menu):
    c, _ = customer
    oid = setup_order(customer, menu)
    assert c.get("/api/my-updates").get_json()["ready"] == []
    admin[0].post(f"/admin/api/orders/{oid}/status", json={"status": "done"})
    ready = c.get("/api/my-updates").get_json()["ready"]
    assert [r["id"] for r in ready] == [oid]
    c.post("/api/my-updates/seen", json={"ids": [oid]})
    assert c.get("/api/my-updates").get_json()["ready"] == []


def test_ready_push_is_triggered_when_done(customer, admin, menu, monkeypatch):
    sent = []
    monkeypatch.setattr(appmod, "notify_customer_ready_async", lambda oid: sent.append(oid))
    oid = setup_order(customer, menu)
    admin[0].post(f"/admin/api/orders/{oid}/status", json={"status": "done"})
    assert sent == [oid]


def test_home_status_shows_orders_ahead(customer, menu, db):
    c, _ = customer
    other = make_user(db, "alex")
    db.execute("INSERT INTO orders (user_id, items) VALUES (?, 'earlier order')", (other,))
    db.commit()
    place(c, menu)
    pending = c.get("/api/home-status").get_json()["pending"]
    assert len(pending) == 1 and pending[0]["ahead"] == 1


def test_search_completed_orders_by_customer_name_and_number(customer, admin, menu):
    oid = setup_order(customer, menu)
    boss, _ = admin
    boss.post(f"/admin/api/orders/{oid}/status", json={"status": "done"})
    by_name = boss.get("/admin/api/orders?status=done&q=sam").get_json()
    by_number = boss.get(f"/admin/api/orders?status=done&q=%23{oid}").get_json()
    miss = boss.get("/admin/api/orders?status=done&q=nobody").get_json()
    assert [o["id"] for o in by_name["orders"]] == [oid]
    assert [o["id"] for o in by_number["orders"]] == [oid]
    assert miss["orders"] == []


def test_pending_alerts_list_and_alert_switch(customer, admin, menu):
    oid = setup_order(customer, menu)
    boss, _ = admin
    data = boss.get("/admin/api/pending-alerts").get_json()
    assert [o["id"] for o in data["orders"]] == [oid] and data["enabled"] is True
    assert boss.post("/admin/api/alerts-setting", json={"enabled": False}).get_json()["enabled"] is False
    assert boss.get("/admin/api/pending-alerts").get_json()["enabled"] is False
    assert boss.post("/admin/api/alerts-setting", json={"enabled": "yes"}).status_code == 400


def test_customer_list_shows_order_counts_and_never_the_password_hash(customer, admin, menu):
    setup_order(customer, menu)
    data = admin[0].get("/admin/api/users").get_json()
    sam = next(u for u in data["users"] if u["username"] == "sam")
    assert sam["orders_total"] == 1 and sam["pending"] == 1 and sam["is_admin"] is False
    assert data["admins"] == 1 and data["total"] == 2
    assert "password_hash" not in str(data) and "pbkdf2" not in str(data)


def test_admin_can_delete_a_customer_without_pending_orders(admin, db):
    boss, _ = admin
    uid = make_user(db, "leaver")
    assert boss.delete(f"/admin/api/users/{uid}").status_code == 200
    assert db.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone() is None


def test_admin_cannot_delete_a_customer_with_a_pending_order(customer, admin, menu, db):
    _, uid = customer
    setup_order(customer, menu)
    assert admin[0].delete(f"/admin/api/users/{uid}").status_code == 409
    assert db.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone()


def test_suggestions_customer_sees_own_admin_sees_all(customer, admin, db):
    c, _ = customer
    assert c.post("/api/suggestions", json={"text": "More oat milk please"}).status_code == 201
    other = appmod.app.test_client()
    sign_in(other, make_user(db, "alex"))
    other.post("/api/suggestions", json={"text": "Open earlier"})
    assert len(c.get("/api/suggestions").get_json()["suggestions"]) == 1
    assert len(admin[0].get("/api/suggestions").get_json()["suggestions"]) == 2


def test_suggestion_rules(customer):
    c, _ = customer
    assert c.post("/api/suggestions", json={"text": ""}).status_code == 400
    assert c.post("/api/suggestions", json={"text": "x" * (appmod.SUGGESTION_MAX + 1)}).status_code == 400
    for _ in range(appmod.SUGGESTION_PER_DAY):
        assert c.post("/api/suggestions", json={"text": "idea"}).status_code == 201
    assert c.post("/api/suggestions", json={"text": "idea"}).status_code == 429


def test_only_admins_can_decide_suggestions(customer, admin):
    c, _ = customer
    sid = c.post("/api/suggestions", json={"text": "idea"}).get_json()["id"]
    assert c.post(f"/admin/api/suggestions/{sid}/status", json={"status": "implemented"}).status_code == 403
    assert admin[0].post(f"/admin/api/suggestions/{sid}/status", json={"status": "implemented"}).status_code == 200


def test_analytics_customers_only_see_their_own_orders(customer, admin, menu, db):
    c, _ = customer
    other = appmod.app.test_client()
    sign_in(other, make_user(db, "alex"))
    place(c, menu)
    place(other, menu)
    place(other, menu)
    db.execute("UPDATE orders SET status='done', completed_at=CURRENT_TIMESTAMP")
    db.commit()
    year = datetime.now(appmod.LOCAL_TZ).year

    def year_total(client):
        series = client.get(f"/api/analytics?year={year}").get_json()["monthly"]["series"]
        return sum(m["count"] for m in series)
    assert year_total(c) == 1                # a customer sees only their own order
    assert year_total(admin[0]) == 3         # staff see everyone's


def test_pause_message_is_trimmed_and_limited(admin):
    boss, _ = admin
    r = boss.post("/admin/api/ordering", json={"paused": True, "message": "  " + "x" * 500})
    assert len(r.get_json()["message"]) <= appmod.PAUSE_MSG_MAX


def test_poster_reassures_customers_there_is_no_app_and_no_card(admin):
    page = admin[0].get("/poster").get_data(as_text=True)
    html = page[page.index('id="poster"'):page.index('id="printPageStyle"')]   # just the printed poster, not the admin page around it
    assert "No app to download" in html
    assert "No card details" in html
    assert "Delete any time" in html
    assert "Home Screen" not in html             # the old 'save it to your phone' step sounded like installing an app


def _side_menu(html):
    """The link labels in the left-hand menu, in order."""
    import re
    nav = html.split('id="sidenav"', 1)[1].split("</nav>", 1)[0]
    return re.findall(r"<span>([^<]+)</span>", nav)


def test_side_menu_is_short_and_the_rest_live_in_settings(admin, customer):
    boss, _ = admin
    menu = _side_menu(boss.get("/settings").get_data(as_text=True))
    assert menu == ["Home", "Place Order", "Favourites", "View Orders", "Admin", "Analytics",
                    "Customers", "Menu &amp; Prices", "Settings", "Suggestion Box"]
    for gone in ("Alerts", "QR Poster", "Change Passwd"):
        assert gone not in menu
    sam, _ = customer
    assert _side_menu(sam.get("/settings").get_data(as_text=True)) == [
        "Home", "Place Order", "Favourites", "View Orders", "Analytics", "Settings", "Suggestion Box"]


def test_every_settings_section_shows_the_tabs_and_lights_up_settings(admin, customer):
    boss, _ = admin
    for path, label in (("/settings", "General"), ("/alerts", "Alerts"), ("/poster", "QR Poster"),
                        ("/change-password", "Password")):
        html = boss.get(path).get_data(as_text=True)
        assert 'class="stabs"' in html, path
        assert f'class="stab current" href="{path}" aria-current="page">{label}<' in html, path
        assert 'class="active"' in html.split('id="sidenav"')[1].split("</nav>")[0], path
    sam, _ = customer
    html = sam.get("/alerts").get_data(as_text=True)
    assert ">Reminders<" in html and ">QR Poster<" not in html
    assert sam.get("/poster").status_code == 403          # still staff only
    # Suggestion Box is its own menu item, not a Settings tab
    sug = boss.get("/suggestions").get_data(as_text=True)
    assert 'class="stabs"' not in sug
    nav = sug.split('id="sidenav"')[1].split("</nav>")[0]
    assert nav.count('class="active"') == 1 and "Suggestion Box" in nav.split('class="active"')[1].split("</a>")[0]


def test_order_alerts_switch_lives_on_alerts_only(admin):
    boss, _ = admin
    assert 'id="alertsToggle"' in boss.get("/alerts").get_data(as_text=True)
    assert 'id="alertsToggle"' not in boss.get("/settings").get_data(as_text=True)
    assert 'id="pauseToggle"' in boss.get("/settings").get_data(as_text=True)


def test_poster_tabs_are_not_printed(admin):
    html = admin[0].get("/poster").get_data(as_text=True)
    assert html.index('class="no-print"') < html.index('class="stabs"') < html.index('id="poster"')


def test_counter_screen_is_for_admins_only(admin, customer, anon):
    html = admin[0].get("/counter").get_data(as_text=True)
    assert 'class="counter-mode"' in html and 'id="ctGrid"' in html and "counter.js" in html
    assert customer[0].get("/counter").status_code == 403
    assert anon.get("/counter").status_code in (302, 401)
    assert "/counter" in admin[0].get("/admin").get_data(as_text=True)            # the way in: a button on the Admin page
    assert "/counter" not in customer[0].get("/home").get_data(as_text=True)


def test_counter_screen_uses_the_same_orders_feed_and_done_button_as_admin(admin):
    js = open("static/counter.js").read()
    assert "/admin/api/orders?status=new" in js and "/admin/api/orders/" in js and "'/status'" in js
    assert "split(' ')[0]" in js            # first name only: customers can see the screen
    assert "mobile" not in js               # and no phone numbers


def test_customer_without_a_mobile_shows_no_number_to_staff(db, admin, menu):
    uid = make_user(db, "nonum", mobile="")
    c = appmod.app.test_client()
    sign_in(c, uid)
    place(c, menu)
    data = admin[0].get("/admin/api/orders?status=new").get_json()
    assert data["orders"][0]["mobile"] == "no number"          # not "admin": that label is for staff accounts
    assert admin[0].get("/admin/api/pending-alerts").get_json()["orders"][0]["mobile"] == "no number"


def test_suggestion_decision_notifies_only_the_author_once(customer, admin, db, monkeypatch):
    c, uid = customer
    sid = c.post("/api/suggestions", json={"text": "Add milkshakes"}).get_json()["id"]
    sent = []
    monkeypatch.setattr(appmod, "notify_suggestion_decision_async", lambda s, st: sent.append((s, st)))
    boss = admin[0]
    boss.post(f"/admin/api/suggestions/{sid}/status", json={"status": "implemented"})
    assert sent == [(sid, "implemented")]
    boss.post(f"/admin/api/suggestions/{sid}/status", json={"status": "rejected"})     # change of mind: no second push
    boss.post(f"/admin/api/suggestions/{sid}/status", json={"status": "pending"})
    assert sent == [(sid, "implemented")]
    boss.post(f"/admin/api/suggestions/{sid}/status", json={"status": "rejected"})     # pending again, then decided
    assert sent[-1] == (sid, "rejected")


def test_suggestion_push_goes_to_the_author_if_notifications_are_on(customer, db, monkeypatch):
    c, uid = customer
    other = make_user(db, "alex")
    sid = db.execute("INSERT INTO suggestions (user_id, text) VALUES (?, 'Add milkshakes')", (uid,)).lastrowid
    for u in (uid, other):
        db.execute("INSERT INTO push_subscriptions (user_id, endpoint, p256dh, auth) VALUES (?, ?, 'k', 'a')", (u, f"https://x/{u}"))
    db.commit()
    calls = []
    monkeypatch.setattr(appmod, "send_push", lambda d, subs, payload: calls.append(([s["user_id"] for s in subs], payload)) or (1, 0, ""))
    appmod._notify_suggestion_decision(sid, "implemented")
    assert calls == []                                              # notifications are off for sam: nothing sent
    db.execute("UPDATE users SET ready_push_on=1 WHERE id=?", (uid,)); db.commit()
    appmod._notify_suggestion_decision(sid, "implemented")
    appmod._notify_suggestion_decision(sid, "rejected")
    assert [c_[0] for c_ in calls] == [[uid], [uid]]                # only the author, never alex
    assert "has been added" in calls[0][1]["body"] and "Add milkshakes" in calls[0][1]["body"]
    assert "decided it isn\u2019t something" in calls[1][1]["body"] and calls[1][1]["url"] == "/suggestions"
