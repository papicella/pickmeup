"""Melbourne time and the shop's opening hours."""
from datetime import datetime

import pytest

import app as appmod
from conftest import REAL_SHOP_CLOSED

TZ = appmod.LOCAL_TZ
# Mon-Fri 04:30 to 16:30
HOURS = {"open_min": 4 * 60 + 30, "close_min": 16 * 60 + 30, "weekdays": [0, 1, 2, 3, 4]}


@pytest.fixture(autouse=True)
def with_hours(monkeypatch):
    # the shared test set-up replaces shop_closed so tests are never blocked; here we want the real one
    monkeypatch.setattr(appmod, "shop_closed", REAL_SHOP_CLOSED)
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "hours", HOURS)


def at(y, m, d, hh, mm):
    return datetime(y, m, d, hh, mm, tzinfo=TZ)


# 2026-12-21 is a Monday, 2026-12-26 a Saturday
def test_open_during_hours():
    assert appmod.shop_closed(at(2026, 12, 21, 9, 0)) is False


def test_closed_before_opening_and_after_closing():
    assert appmod.shop_closed(at(2026, 12, 21, 4, 29)) is True
    assert appmod.shop_closed(at(2026, 12, 21, 16, 30)) is True


def test_open_exactly_at_opening():
    assert appmod.shop_closed(at(2026, 12, 21, 4, 30)) is False


def test_closed_on_a_weekend():
    assert appmod.shop_closed(at(2026, 12, 26, 9, 0)) is True


def test_no_hours_means_always_open(monkeypatch):
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "hours", None)
    assert appmod.shop_closed(at(2026, 12, 26, 3, 0)) is False


def test_next_open_phrases():
    assert appmod.next_open_phrase(at(2026, 12, 21, 3, 0)) == "today at 4:30 am"
    assert appmod.next_open_phrase(at(2026, 12, 21, 17, 0)) == "tomorrow at 4:30 am"
    assert appmod.next_open_phrase(at(2026, 12, 25, 17, 0)) == "on Monday at 4:30 am"


def test_hours_note():
    assert appmod.hours_note(at(2026, 12, 21, 9, 0)) == "Open today 4:30 am to 4:30 pm"
    assert appmod.hours_note(at(2026, 12, 26, 9, 0)).startswith("Closed today. We open on Monday")


def test_clock_text():
    assert appmod.clock_text(0, 5) == "12:05 am"
    assert appmod.clock_text(12, 0) == "12:00 pm"
    assert appmod.clock_text(16, 30) == "4:30 pm"


def test_stored_utc_converts_to_melbourne_summer_and_winter():
    # Melbourne is UTC+11 in December (daylight saving) and UTC+10 in July
    assert appmod.to_local("2026-12-21 00:00:00").hour == 11
    assert appmod.to_local("2026-07-21 00:00:00").hour == 10


def test_ordinal():
    assert [appmod.ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22, 23)] == \
        ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "23rd"]


def test_hours_note_is_quiet_once_the_shop_has_closed_for_the_day():
    # after closing the "We are closed ... open tomorrow" banner says it all, so no "Open today" line that contradicts it
    assert appmod.hours_note(at(2026, 12, 21, 17, 0)) is None
    assert appmod.hours_note(at(2026, 12, 21, 3, 0)) == "Open today 4:30 am to 4:30 pm"     # before opening is still true
