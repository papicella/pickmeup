"""Each shop runs on its own clock ("timezone" in shops/<shop>.json; Melbourne when missing), so a shop in Queensland,
South Australia or Western Australia sees its own local times, and the scheduler jobs follow the same zone."""
import json
import os
from zoneinfo import ZoneInfo

import pytest

import app as appmod
import trial

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def shop_with(tz, name="zz-timezone-test"):
    """Load a copy of the real shop file with this timezone (the file exists only while the test runs)."""
    with open(os.path.join(ROOT, "shops", "pregocafe.json"), encoding="utf-8") as f:
        data = json.load(f)
    if tz is None:
        data.pop("timezone", None)
    else:
        data["timezone"] = tz
    path = os.path.join(ROOT, "shops", f"{name}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    try:
        return appmod.load_shop(name)
    finally:
        os.remove(path)


def test_a_shop_with_no_timezone_runs_on_melbourne_time():
    assert shop_with(None)["timezone"] == "Australia/Melbourne"
    assert appmod.load_shop("pregocafe")["timezone"] == "Australia/Melbourne"
    assert appmod.LOCAL_TZ == ZoneInfo("Australia/Melbourne")


@pytest.mark.parametrize("tz", ["Australia/Brisbane", "Australia/Adelaide", "Australia/Perth", "Australia/Darwin", "Australia/Hobart"])
def test_any_australian_zone_is_accepted(tz):
    assert shop_with(tz)["timezone"] == tz


@pytest.mark.parametrize("bad", ["Mars/Olympus", "Brisbane", "../etc/passwd", "UTC+10"])
def test_a_bad_timezone_stops_the_app_at_start(bad):
    with pytest.raises(SystemExit, match="timezone must be"):
        shop_with(bad)


def test_stored_utc_times_show_on_the_shops_own_clock(monkeypatch):
    utc = "2027-01-02 00:30:00"                                     # summer: Melbourne is UTC+11, Brisbane is UTC+10
    assert (appmod.to_local(utc).hour, appmod.to_local(utc).minute) == (11, 30)
    monkeypatch.setattr(appmod, "LOCAL_TZ", ZoneInfo("Australia/Brisbane"))
    assert (appmod.to_local(utc).hour, appmod.to_local(utc).minute) == (10, 30)
    monkeypatch.setattr(appmod, "LOCAL_TZ", ZoneInfo("Australia/Perth"))
    assert appmod.to_local(utc).hour == 8
    assert "8:30" in appmod.fmt_local(utc)


def test_the_trial_day_follows_the_shops_zone():
    base = {"trial_ends": "2099-01-10"}
    east = trial.status({**base, "timezone": "Pacific/Kiritimati"})["days_left"]      # UTC+14: already tomorrow
    west = trial.status({**base, "timezone": "Pacific/Pago_Pago"})["days_left"]       # UTC-11: still yesterday
    assert west - east in (1, 2)                                                       # a different calendar day, so the count differs
    assert trial.status(base)["days_left"] == trial.status({**base, "timezone": "Australia/Melbourne"})["days_left"]


@pytest.mark.parametrize("script", ["deploy/repeat-alerts-job.sh", "deploy/reminder-job.sh"])
def test_scheduler_jobs_use_the_shops_zone_not_a_fixed_one(script):
    text = open(os.path.join(ROOT, script), encoding="utf-8").read()
    assert '--time-zone "$SHOP_TZ"' in text and '--time-zone "Australia/Melbourne"' not in text
    assert '.get("timezone") or "Australia/Melbourne"' in text                             # a shop with none stays on Melbourne
