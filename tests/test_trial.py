"""Free trial: Plus features until the last free day, two weeks of grace, then customers are paused (staff are not)."""
from datetime import date, timedelta

import pytest

import app as appmod
import trial
from conftest import drink, place


def set_trial(monkeypatch, days_from_today):
    d = trial.datetime.now(trial.ZoneInfo("Australia/Melbourne")).date() + timedelta(days=days_from_today)
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "trial_ends", d.isoformat())


def test_no_trial_means_nothing_changes(customer, admin, menu):
    assert trial.status(appmod.SHOP_SETTINGS) is None
    assert not trial.has_plus_features(appmod.SHOP_SETTINGS)
    assert place(customer[0], menu).status_code == 201
    assert b"free trial" not in admin[0].get("/admin").data


@pytest.mark.parametrize("offset,state", [(30, "active"), (0, "active"), (-1, "grace"), (-14, "grace"), (-15, "over")])
def test_states(monkeypatch, offset, state):
    set_trial(monkeypatch, offset)
    assert trial.status(appmod.SHOP_SETTINGS)["state"] == state


def test_trial_gives_plus_features_on_a_standard_plan(monkeypatch):
    import loyalty, prices
    s = appmod.SHOP_SETTINGS
    assert not prices.plan_is_plus(s) and not loyalty.plan_is_plus(s)
    set_trial(monkeypatch, 10)
    assert prices.plan_is_plus(s) and loyalty.plan_is_plus(s)
    set_trial(monkeypatch, -3)                     # grace: still has them
    assert prices.plan_is_plus(s)
    set_trial(monkeypatch, -15)                     # over: back to the real plan
    assert not prices.plan_is_plus(s) and not loyalty.plan_is_plus(s)


def test_ordering_works_during_trial_and_grace(customer, admin, menu, monkeypatch, db):
    for off in (10, 0, -1, -14):
        set_trial(monkeypatch, off)
        db.execute("UPDATE orders SET status='done'"); db.commit()      # keep clear of the 3-waiting limit
        assert place(customer[0], menu).status_code == 201


def test_customers_are_paused_after_grace_but_staff_can_order(customer, admin, menu, monkeypatch):
    set_trial(monkeypatch, -15)
    r = place(customer[0], menu)
    assert r.status_code == 503 and r.get_json()["message"] == trial.OVER_MESSAGE
    assert customer[0].get("/api/ordering-status").get_json()["blocked"] is True
    assert place(admin[0], menu).status_code == 201
    st = admin[0].get("/api/ordering-status").get_json()
    assert st["blocked"] is False and st["paused"] is False      # staff's own pause switch is untouched


def test_staff_countdown_banner(admin, monkeypatch):
    set_trial(monkeypatch, 20)
    assert b"free trial" not in admin[0].get("/admin").data       # too early to nag
    set_trial(monkeypatch, 3)
    assert b"Your free trial ends in 3 days" in admin[0].get("/admin").data
    set_trial(monkeypatch, 0)
    assert b"Your free trial ends today" in admin[0].get("/admin").data
    set_trial(monkeypatch, -2)
    assert b"Your free trial has ended" in admin[0].get("/admin").data
    set_trial(monkeypatch, -16)
    assert b"Ordering is paused for customers" in admin[0].get("/admin").data


def test_customers_never_see_the_staff_banner(customer, monkeypatch):
    set_trial(monkeypatch, 2)
    assert b"free trial" not in customer[0].get("/home").data


def test_parse():
    assert trial.parse("2027-02-12") == "2027-02-12"
    assert trial.parse("") is None and trial.parse(None) is None
    for bad in ("12/02/2027", "2027-13-01", "soon"):
        with pytest.raises(SystemExit):
            trial.parse(bad)


def test_trial_ends_from_the_environment_wins(monkeypatch):
    monkeypatch.setenv("TRIAL_ENDS", "2027-02-12")
    assert appmod.load_shop("pregocafe")["trial_ends"] == "2027-02-12"
    monkeypatch.delenv("TRIAL_ENDS")
    assert appmod.load_shop("pregocafe")["trial_ends"] is None
