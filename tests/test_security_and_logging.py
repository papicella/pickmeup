"""Response headers, push cleanup, the internal reminder endpoint and the activity log lines."""
import app as appmod
from conftest import PASSWORD, make_user, place


def test_security_headers_are_present(anon):
    r = anon.get("/login")
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]


def test_signed_in_pages_are_not_cached(customer):
    c, _ = customer
    assert c.get("/home").headers["Cache-Control"] == "no-store"


def test_reminder_endpoint_is_off_without_a_token(anon, monkeypatch):
    monkeypatch.setattr(appmod, "REMINDER_TOKEN", "")
    assert anon.post("/internal/send-reminders").status_code == 404


def test_reminder_endpoint_needs_the_right_token(anon, monkeypatch):
    monkeypatch.setattr(appmod, "REMINDER_TOKEN", "s3cret")
    assert anon.post("/internal/send-reminders").status_code == 403
    assert anon.post("/internal/send-reminders", headers={"X-Reminder-Token": "wrong"}).status_code == 403
    r = anon.post("/internal/send-reminders?dry=1&force=1", headers={"X-Reminder-Token": "s3cret"})
    assert r.status_code == 200 and r.get_json()["sent"] == 0


def test_dead_push_subscription_is_forgotten(db, monkeypatch):
    uid = make_user(db, "boss", admin=True)
    db.execute("INSERT INTO push_subscriptions (user_id, endpoint, p256dh, auth) VALUES (?,?,?,?)",
               (uid, "https://push.example/abc", "k", "a"))
    db.commit()

    class Resp:
        status_code, text = 410, "gone"

    def boom(*a, **k):
        raise appmod.WebPushException("gone", response=Resp())
    monkeypatch.setattr(appmod, "webpush", boom)
    subs = db.execute("SELECT * FROM push_subscriptions").fetchall()
    sent, failed, _ = appmod.send_push(db, subs, {"title": "t"})
    assert (sent, failed) == (0, 1)
    assert db.execute("SELECT COUNT(*) FROM push_subscriptions").fetchone()[0] == 0


def test_push_subscribe_and_unsubscribe(customer, db):
    c, _ = customer
    sub = {"endpoint": "https://push.example/xyz", "keys": {"p256dh": "k", "auth": "a"}}
    assert c.post("/api/push/subscribe", json=sub).status_code in (200, 201)
    assert db.execute("SELECT COUNT(*) FROM push_subscriptions").fetchone()[0] == 1
    c.post("/api/push/unsubscribe", json={"endpoint": sub["endpoint"]})
    assert db.execute("SELECT COUNT(*) FROM push_subscriptions").fetchone()[0] == 0


def test_activity_lines_are_logged_for_real_actions(anon, db, capsys):
    make_user(db, "sam")
    anon.post("/login", data={"username": "sam", "password": "wrong-password-1"})
    anon.post("/login", data={"username": "nobody-here", "password": "wrong-password-1"})
    anon.post("/login", data={"username": "sam", "password": PASSWORD})
    anon.get("/home")
    anon.post("/logout")
    out = capsys.readouterr().out
    assert "[prego] activity: login failed user=sam" in out
    assert "[prego] activity: login failed user=(unknown)" in out      # an unknown name is never echoed
    assert "nobody-here" not in out
    assert "[prego] activity: login user=sam" in out
    assert "[prego] activity: logout user=sam" in out


def test_order_activity_lines(customer, admin, menu, capsys):
    oid = place(customer[0], menu).get_json()["order_id"]
    admin[0].post(f"/admin/api/orders/{oid}/status", json={"status": "done"})
    out = capsys.readouterr().out
    assert f"activity: order placed user=sam order=#{oid}" in out
    assert f"activity: order marked done user=boss order=#{oid}" in out


def test_register_activity_line_has_no_password(anon, capsys):
    anon.post("/register", data={"username": "newperson", "password": "Latte-Lover-2026!",
                                 "name": "New Person", "mobile": "0412 345 678"})
    out = capsys.readouterr().out
    assert "activity: registered user=newperson" in out
    assert "Latte-Lover-2026!" not in out


def test_log_activity_strips_unprintable_characters(capsys):
    appmod.log_activity("login", "bad\nname\x00" + "x" * 100)
    line = capsys.readouterr().out
    assert line.count("\n") == 1 and "\x00" not in line
