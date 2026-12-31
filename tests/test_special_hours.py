"""Settings > Shop Hours > change hours for one day: an admin sets different hours (or closed all day) for one date. It beats the
weekly hours on that date only, the weekly hours return the next day, customers are told, staff are never blocked, and it can be removed."""
from datetime import datetime, timedelta

import pytest

import app as appmod
from conftest import REAL_SHOP_CLOSED

TZ = appmod.LOCAL_TZ
FILE_HOURS = {"open_min": 4 * 60 + 30, "close_min": 16 * 60 + 30, "weekdays": [0, 1, 2, 3, 4]}     # Mon-Fri 4:30 to 4:30


@pytest.fixture(autouse=True)
def real_clock(monkeypatch):
    monkeypatch.setattr(appmod, "shop_closed", REAL_SHOP_CLOSED)
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "hours", FILE_HOURS)


def today():
    return datetime.now(TZ).date()


def at(d, hh, mm=0):
    return datetime(d.year, d.month, d.day, hh, mm, tzinfo=TZ)


def monday_ahead(weeks=1):
    d = today() + timedelta(days=7 * weeks)
    return d - timedelta(days=d.weekday())               # a Monday, in the future


def special(client, day, **body):
    return client.post("/admin/api/hours/special", json=dict(date=day.isoformat(), **body))


def test_a_one_day_change_beats_the_weekly_hours_on_that_date_only(admin):
    mon, tue = monday_ahead(), monday_ahead() + timedelta(days=1)
    assert appmod.shop_closed(at(mon, 15)) is False and appmod.shop_closed(at(mon, 17)) is True      # the file's hours: 4:30 am to 4:30 pm
    r = special(admin[0], mon, open="08:00", close="13:00")
    assert r.status_code == 200 and r.get_json()["specials"][0]["text"] == "8:00 am to 1:00 pm"
    assert appmod.shop_closed(at(mon, 7, 59)) is True and appmod.shop_closed(at(mon, 8)) is False and appmod.shop_closed(at(mon, 13)) is True
    assert appmod.shop_closed(at(tue, 15)) is False and appmod.shop_closed(at(tue, 5)) is False        # the next day is back to normal


def test_closed_all_day_and_what_customers_are_told(admin):
    mon, tue = monday_ahead(), monday_ahead() + timedelta(days=1)
    assert special(admin[0], mon, closed=True).status_code == 200
    assert appmod.shop_closed(at(mon, 10)) is True
    assert appmod.hours_note(at(mon, 10)).startswith("Closed today. We open tomorrow at 4:30 am")
    assert appmod.next_open_phrase(at(mon, 10)) == "tomorrow at 4:30 am"
    special(admin[0], tue, open="08:00", close="13:00")
    assert appmod.hours_note(at(tue, 9)) == "Open today 8:00 am to 1:00 pm"
    assert appmod.next_open_phrase(at(tue, 6)) == "today at 8:00 am"


def test_next_open_looks_at_a_closed_day_ahead(admin):
    mon, tue = monday_ahead(), monday_ahead() + timedelta(days=1)
    special(admin[0], tue, closed=True)
    assert appmod.next_open_phrase(at(mon, 17)) == "on Wednesday at 4:30 am"       # Tuesday is closed, so it skips to Wednesday


def test_it_works_even_when_the_shop_has_no_weekly_hours(admin, monkeypatch):
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "hours", None)
    mon, tue = monday_ahead(), monday_ahead() + timedelta(days=1)
    assert appmod.shop_closed(at(mon, 3)) is False and appmod.hours_note(at(mon, 3)) is None
    special(admin[0], mon, open="08:00", close="13:00")
    assert appmod.shop_closed(at(mon, 7)) is True and appmod.shop_closed(at(mon, 9)) is False and appmod.shop_closed(at(mon, 14)) is True
    assert appmod.shop_closed(at(tue, 3)) is False                          # any other day: still open any time
    special(admin[0], tue, closed=True)
    assert appmod.next_open_phrase(at(tue, 10)) == "tomorrow"


def test_remove_puts_the_day_back_to_normal(admin):
    mon = monday_ahead()
    special(admin[0], mon, closed=True)
    r = special(admin[0], mon, remove=True)
    assert r.status_code == 200 and r.get_json()["specials"] == []
    assert appmod.shop_closed(at(mon, 10)) is False


def test_the_list_shows_upcoming_days_soonest_first_and_old_ones_are_ignored(admin, db):
    a, b = monday_ahead(2), monday_ahead(1)
    special(admin[0], a, closed=True); special(admin[0], b, open="09:00", close="12:00")
    assert [s["date"] for s in admin[0].get("/admin/api/hours/special").get_json()["specials"]] == [b.isoformat(), a.isoformat()]
    old = (today() - timedelta(days=3)).isoformat()
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('hours_special', ?)", ('{"%s": null, "%s": [480, 720]}' % (old, b.isoformat()),))
    db.commit()
    assert [s["date"] for s in appmod.special_list(db)] == [b.isoformat()]
    special(admin[0], monday_ahead(3), closed=True)                         # saving anything drops the old entries
    assert old not in appmod.hours_special() and b.isoformat() in appmod.hours_special()


def test_bad_input_is_refused_and_nothing_changes(admin):
    mon = monday_ahead()
    cases = [dict(date="soon", closed=True), dict(date=None, closed=True), dict(date=(today() - timedelta(days=1)).isoformat(), closed=True),
             dict(date=(today() + timedelta(days=appmod.SPECIAL_MAX_DAYS_AHEAD + 1)).isoformat(), closed=True),
             dict(date=mon.isoformat(), open="13:00", close="08:00"), dict(date=mon.isoformat(), open="8am", close="1pm"),
             dict(date=mon.isoformat(), open="08:00"), dict(date="2027-02-30", closed=True)]
    for body in cases:
        r = admin[0].post("/admin/api/hours/special", json=body)
        assert r.status_code == 400 and r.get_json()["error"], body
    assert admin[0].get("/admin/api/hours/special").get_json()["specials"] == []


def test_only_admins_can_change_one_day_hours(admin, customer, anon):
    mon = monday_ahead()
    assert special(customer[0], mon, closed=True).status_code == 403
    assert customer[0].get("/admin/api/hours/special").status_code == 403
    assert special(anon, mon, closed=True).status_code in (302, 401, 403)
    assert appmod.shop_closed(at(mon, 10)) is False                          # nothing was saved


def test_staff_can_still_order_on_a_closed_day_but_customers_cannot(admin, customer, menu, monkeypatch):
    now = datetime.now(TZ)
    special(admin[0], now.date(), closed=True)
    monkeypatch.setattr(appmod, "shop_closed", lambda n=None: REAL_SHOP_CLOSED(n))
    from conftest import place
    assert place(customer[0], menu).status_code == 503
    assert place(admin[0], menu).status_code in (200, 201)


def test_the_page_shows_the_card_the_list_and_the_default_date(admin):
    mon = monday_ahead()
    special(admin[0], mon, open="08:00", close="13:00")
    page = admin[0].get("/settings/hours").get_data(as_text=True)
    assert "Change hours for one day" in page and 'id="spDate"' in page and f'value="{today().isoformat()}"' in page
    assert "8:00 am to 1:00 pm" in page and "Back to normal" in page and "special_hours.js" in page


def test_saving_a_one_day_change_logs_without_trouble(admin, db):
    mon = monday_ahead()
    special(admin[0], mon, closed=True)
    assert special(admin[0], mon, closed=True).status_code == 200            # logging must never get in the way of saving


def test_pickup_times_follow_the_one_day_hours(admin, monkeypatch):
    mon = monday_ahead()
    special(admin[0], mon, open="09:00", close="12:00")
    admin[0].post("/admin/api/pickup", json={"enabled": True})
    from contextlib import closing
    import sqlite3
    with closing(sqlite3.connect(appmod.DB_PATH)) as c:
        c.row_factory = sqlite3.Row
        cfg = appmod.pickup_menu_config(c, at(mon, 8, 30))
    assert cfg["on"] is True and cfg["open_min"] == 9 * 60 and cfg["close_min"] == 12 * 60
    special(admin[0], mon, closed=True)
    with closing(sqlite3.connect(appmod.DB_PATH)) as c:
        c.row_factory = sqlite3.Row
        assert appmod.pickup_menu_config(c, at(mon, 8, 30)) == {"on": False}
