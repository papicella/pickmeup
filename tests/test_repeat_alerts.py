"""'Still waiting' re-alerts to the ADMIN phones: while an order is pending they are alerted again after 2 and 5 minutes,
and it stops the moment the order is done. (Customers never get these.)"""
from datetime import datetime, timedelta, timezone

import app as appmod
from conftest import drink

T0 = datetime(2026, 12, 28, 1, 0, 0, tzinfo=timezone.utc)


def stamp(minutes_ago, now=T0):
    return (now - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%d %H:%M:%S")


def make_order(db, uid, minutes_ago, status="new"):
    cur = db.execute("INSERT INTO orders (user_id, items, status, created_at) VALUES (?,?,?,?)",
                     (uid, "1 x Latte", status, stamp(minutes_ago)))
    db.commit()
    return cur.lastrowid


def capture(monkeypatch):
    sent = []
    monkeypatch.setattr(appmod, "_notify_admins", lambda title, body, tag: sent.append((title, body, tag)))
    return sent


def test_nothing_is_sent_before_two_minutes(db, customer, monkeypatch):
    sent = capture(monkeypatch)
    make_order(db, customer[1], 1)
    assert appmod.run_repeat_alerts(db, now=T0) == {"due": 0, "sent": 0} and sent == []


def test_first_repeat_at_two_minutes_and_second_at_five(db, customer, monkeypatch):
    sent = capture(monkeypatch)
    oid = make_order(db, customer[1], 2)
    assert appmod.run_repeat_alerts(db, now=T0)["sent"] == 1
    assert sent[0][0] == f"Order #{oid} is still waiting" and sent[0][2] == f"order-{oid}"      # same tag, so it replaces and re-alerts
    assert appmod.run_repeat_alerts(db, now=T0 + timedelta(minutes=1))["sent"] == 0              # not due again yet
    assert appmod.run_repeat_alerts(db, now=T0 + timedelta(minutes=3))["sent"] == 1              # now 5 minutes old
    assert len(sent) == 2


def test_it_stops_after_two_repeats(db, customer, monkeypatch):
    sent = capture(monkeypatch)
    make_order(db, customer[1], 6)
    appmod.run_repeat_alerts(db, now=T0)
    appmod.run_repeat_alerts(db, now=T0 + timedelta(minutes=1))
    assert appmod.run_repeat_alerts(db, now=T0 + timedelta(minutes=10))["sent"] == 0
    assert len(sent) == 2


def test_a_done_order_is_never_repeated(db, customer, monkeypatch):
    sent = capture(monkeypatch)
    make_order(db, customer[1], 4, status="done")
    assert appmod.run_repeat_alerts(db, now=T0)["sent"] == 0 and sent == []


def test_an_old_forgotten_order_is_left_alone(db, customer, monkeypatch):
    sent = capture(monkeypatch)
    make_order(db, customer[1], 120)
    assert appmod.run_repeat_alerts(db, now=T0)["sent"] == 0 and sent == []


def test_each_repeat_is_counted_even_if_the_push_fails(db, customer, monkeypatch):
    def boom(title, body, tag):
        raise RuntimeError("push service down")
    monkeypatch.setattr(appmod, "_notify_admins", boom)
    oid = make_order(db, customer[1], 3)
    try:
        appmod.run_repeat_alerts(db, now=T0)
    except RuntimeError:
        pass
    assert db.execute("SELECT repeat_alerts FROM orders WHERE id=?", (oid,)).fetchone()[0] == 1   # so it can never go out twice


def test_dry_run_only_counts(db, customer, monkeypatch):
    sent = capture(monkeypatch)
    oid = make_order(db, customer[1], 3)
    assert appmod.run_repeat_alerts(db, now=T0, dry=True) == {"due": 1, "sent": 0}
    assert sent == [] and db.execute("SELECT repeat_alerts FROM orders WHERE id=?", (oid,)).fetchone()[0] == 0


def test_the_scheduler_endpoint_needs_the_secret(anon, db, customer, monkeypatch):
    capture(monkeypatch)
    monkeypatch.setattr(appmod, "REMINDER_TOKEN", "s3cret")
    assert anon.post("/internal/repeat-alerts").status_code == 403
    assert anon.post("/internal/repeat-alerts", headers={"X-Reminder-Token": "wrong"}).status_code == 403
    r = anon.post("/internal/repeat-alerts", headers={"X-Reminder-Token": "s3cret"})
    assert r.status_code == 200 and r.get_json()["due"] == 0
    monkeypatch.setattr(appmod, "REMINDER_TOKEN", "")
    assert anon.post("/internal/repeat-alerts").status_code == 404


def test_two_overlapping_runs_never_send_the_same_alert_twice(db, customer, monkeypatch):
    """Run A reads the order as due; before it can count the alert, run B (on its own connection) has already counted
    and sent it. A must then send nothing."""
    import sqlite3
    sent = capture(monkeypatch)
    oid = make_order(db, customer[1], 3)
    rival = sqlite3.connect(appmod.DB_PATH)

    class RunA:
        """The connection run A uses: just before its claim, run B's claim lands."""
        def execute(self, sql, *args):
            if sql.startswith("UPDATE orders SET repeat_alerts"):
                rival.execute("UPDATE orders SET repeat_alerts = repeat_alerts + 1 WHERE id = ?", (oid,))
                rival.commit()
            return db.execute(sql, *args)

        def commit(self):
            db.commit()

    assert appmod.run_repeat_alerts(RunA(), now=T0)["sent"] == 0
    assert sent == []
    assert db.execute("SELECT repeat_alerts FROM orders WHERE id=?", (oid,)).fetchone()[0] == 1   # counted once, not twice
    rival.close()
