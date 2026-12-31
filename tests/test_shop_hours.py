"""Settings > Shop Hours: admins set weekday, Saturday and Sunday hours themselves. They win over the shop's settings file,
customers are blocked outside them, staff never are, and a shop that never opens the page behaves exactly as before."""
from datetime import datetime

import pytest

import app as appmod
from conftest import REAL_SHOP_CLOSED

TZ = appmod.LOCAL_TZ
FILE_HOURS = {"open_min": 4 * 60 + 30, "close_min": 16 * 60 + 30, "weekdays": [0, 1, 2, 3, 4]}     # as in the shop's file: Mon-Fri 4:30 to 4:30


@pytest.fixture(autouse=True)
def real_clock(monkeypatch):
    monkeypatch.setattr(appmod, "shop_closed", REAL_SHOP_CLOSED)
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "hours", FILE_HOURS)


def at(d, hh, mm=0):      # 2026-12-21 is a Monday, so the 26th is a Saturday and the 27th a Sunday
    return datetime(2026, 12, d, hh, mm, tzinfo=TZ)


def save(client, **body):
    return client.post("/admin/api/hours", json=body)


WEEK = dict(on=True, weekdays={"open": "07:00", "close": "15:00"}, sat={"open": "08:00", "close": "12:00"}, sun=None)


def test_with_nothing_saved_the_shops_file_still_decides(admin):
    assert appmod.shop_closed(at(21, 9)) is False and appmod.shop_closed(at(21, 17)) is True
    assert appmod.shop_closed(at(26, 9)) is True            # Saturday: not in the file
    form = admin[0].get("/admin/api/hours").get_json()["form"]
    assert form["on"] is True and form["weekdays"] == {"open": "04:30", "close": "16:30"} and form["sat"] is None and form["sun"] is None


def test_saved_hours_beat_the_file_and_each_day_group_has_its_own(admin):
    r = save(admin[0], **WEEK)
    assert r.status_code == 200 and r.get_json()["text"] == "Mon to Fri 7:00 am to 3:00 pm, Sat 8:00 am to 12:00 pm, Sun closed"
    assert appmod.shop_closed(at(21, 6)) is True and appmod.shop_closed(at(21, 9)) is False and appmod.shop_closed(at(21, 15)) is True
    assert appmod.shop_closed(at(26, 7, 59)) is True and appmod.shop_closed(at(26, 8)) is False and appmod.shop_closed(at(26, 12)) is True
    assert appmod.shop_closed(at(27, 10)) is True              # Sunday closed all day


def test_what_customers_are_told_follows_the_saved_hours(admin):
    save(admin[0], **WEEK)
    assert appmod.hours_note(at(21, 9)) == "Open today 7:00 am to 3:00 pm"
    assert appmod.hours_note(at(26, 9)) == "Open today 8:00 am to 12:00 pm"
    assert appmod.hours_note(at(27, 9)).startswith("Closed today. We open tomorrow at 7:00 am")
    assert appmod.hours_note(at(21, 16)) is None                  # after closing the banner says it instead
    assert appmod.next_open_phrase(at(26, 13)) == "on Monday at 7:00 am"      # Saturday afternoon: Sunday is closed
    assert appmod.next_open_phrase(at(21, 6)) == "today at 7:00 am"


def test_saved_hours_survive_in_the_shop_database(admin, db):
    save(admin[0], **WEEK)
    assert db.execute("SELECT value FROM settings WHERE key='shop_hours'").fetchone() is not None
    assert appmod.hours_schedule()[5] == (480, 720)


def test_switching_hours_off_means_always_open(admin):
    save(admin[0], **WEEK)
    assert save(admin[0], on=False).status_code == 200
    assert appmod.shop_closed(at(27, 3)) is False and appmod.hours_note(at(27, 3)) is None and appmod.next_open_phrase(at(27, 3)) is None
    assert admin[0].get("/admin/api/hours").get_json()["text"] is None
    page = admin[0].get("/settings/hours").get_data(as_text=True)
    assert "Taking orders at any time" in page


def test_bad_hours_are_refused_and_nothing_changes(admin):
    for body in (dict(on=True, weekdays={"open": "15:00", "close": "07:00"}, sat=None, sun=None),
                 dict(on=True, weekdays={"open": "07:00", "close": "07:00"}, sat=None, sun=None),
                 dict(on=True, weekdays={"open": "7am", "close": "3pm"}, sat=None, sun=None),
                 dict(on=True, weekdays={"open": "07:00"}, sat=None, sun=None),
                 dict(on=True, weekdays="always", sat=None, sun=None),
                 dict(on=True, weekdays=None, sat=None, sun=None)):                     # open on no day at all
        r = save(admin[0], **body)
        assert r.status_code == 400 and r.get_json()["error"], body
    assert appmod.shop_closed(at(21, 9)) is False and appmod.shop_closed(at(26, 9)) is True      # still the file's hours


def test_only_admins_can_see_or_change_hours(admin, customer, anon):
    assert customer[0].get("/settings/hours").status_code == 403
    assert customer[0].get("/admin/api/hours").status_code == 403
    assert save(customer[0], **WEEK).status_code == 403
    assert anon.get("/settings/hours").status_code in (302, 401, 403)
    assert save(anon, **WEEK).status_code in (302, 401, 403)
    assert appmod.shop_closed(at(26, 9)) is True              # nothing was saved


def test_the_tab_is_for_admins_only(admin, customer):
    assert "Shop Hours" in admin[0].get("/settings").get_data(as_text=True)
    assert "Shop Hours" not in customer[0].get("/settings").get_data(as_text=True)


def test_general_settings_shows_the_hours_in_force(admin):
    assert "Mon to Fri 4:30 am to 4:30 pm" in admin[0].get("/settings").get_data(as_text=True)
    save(admin[0], **WEEK)
    page = admin[0].get("/settings").get_data(as_text=True)
    assert "Sat 8:00 am to 12:00 pm" in page and "4:30 am" not in page


def test_a_shop_with_no_hours_anywhere_is_always_open_until_the_owner_sets_some(admin, monkeypatch):
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "hours", None)
    assert appmod.shop_closed(at(27, 3)) is False
    form = admin[0].get("/admin/api/hours").get_json()["form"]
    assert form["on"] is False and form["weekdays"] == {"open": "07:00", "close": "15:00"}       # sensible starting times to edit
    save(admin[0], **WEEK)
    assert appmod.shop_closed(at(27, 3)) is True


def test_customers_cannot_order_when_closed_but_staff_can(admin, customer, monkeypatch, menu):
    from conftest import place
    save(admin[0], on=True, weekdays={"open": "07:00", "close": "15:00"}, sat=None, sun=None)
    monkeypatch.setattr(appmod, "shop_closed", lambda now=None: REAL_SHOP_CLOSED(at(26, 10)))     # a Saturday morning: closed
    assert place(customer[0], menu).status_code == 503
    assert place(admin[0], menu).status_code == 201


def test_a_damaged_saved_value_falls_back_to_the_file(admin, db):
    for junk in ("not json", '{"on": true, "days": "x"}', '{"on": true, "days": [[900, 800]] }', '[]'):
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('shop_hours', ?)", (junk,))
        db.commit()
        assert appmod.shop_closed(at(21, 9)) is False and appmod.shop_closed(at(26, 9)) is True, junk


def test_the_saved_change_is_logged(admin, capsys):
    save(admin[0], **WEEK)
    assert "shop hours user=boss" in capsys.readouterr().out


def test_the_time_choices_are_dropdowns_in_15_minute_steps(admin):
    page = admin[0].get("/settings/hours").get_data(as_text=True)
    assert 'type="time"' not in page and page.count("<select") == 8          # open and close for weekdays, Saturday and Sunday, plus open and close for the one-day card
    assert '<option value="04:30" selected>4:30 am</option>' in page          # the shop's current weekday opening time is the one chosen
    assert '<option value="16:30" selected>4:30 pm</option>' in page
    assert '<option value="07:45">7:45 am</option>' in page and '<option value="23:45">11:45 pm</option>' in page


def test_a_time_that_is_not_on_the_15_minute_steps_is_still_shown_and_kept(admin, monkeypatch):
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "hours", {"open_min": 4 * 60 + 35, "close_min": 16 * 60 + 30, "weekdays": [0, 1, 2, 3, 4]})
    page = admin[0].get("/settings/hours").get_data(as_text=True)
    assert '<option value="04:35" selected>4:35 am</option>' in page
