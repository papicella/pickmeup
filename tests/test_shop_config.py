"""shops/<name>.json is checked at start-up so the app never runs as the wrong shop."""
import json

import pytest

import app as appmod


def test_the_real_shop_file_loads():
    s = appmod.load_shop("pregocafe")
    assert s["key"] == "pregocafe"
    assert s["welcome"]["title"] and s["footer"]["phone_tel"].startswith("+")
    assert s["logo_file"].endswith(s["logo"])


@pytest.mark.parametrize("bad", ["../etc", "Has Space", "UPPER", "", "x" * 41])
def test_bad_shop_names_are_refused(bad):
    with pytest.raises(SystemExit):
        appmod.load_shop(bad)


def test_unknown_shop_is_refused():
    with pytest.raises(SystemExit, match="No settings file"):
        appmod.load_shop("no-such-shop")


def test_hours_parsing():
    h = appmod.load_hours_settings("x.json", {"open": "04:30", "close": "16:30", "days": ["Mon", "Tue"]})
    assert h["open_min"] == 270 and h["close_min"] == 990 and h["weekdays"] == [0, 1]
    assert "Mondays" in h["text"]


@pytest.mark.parametrize("bad", [
    {"open": "4:30", "close": "16:30"},
    {"open": "17:00", "close": "16:30"},
    {"open": "04:30", "close": "16:30", "days": ["Funday"]},
    "not a dict",
])
def test_bad_hours_are_refused(bad):
    with pytest.raises(SystemExit):
        appmod.load_hours_settings("x.json", bad)


def test_no_hours_block_is_allowed():
    assert appmod.load_hours_settings("x.json", None) is None


def test_shop_file_is_valid_json_with_required_keys():
    with open("shops/pregocafe.json", encoding="utf-8") as f:
        s = json.load(f)
    for key in ("name", "short_name", "full_name", "description", "static_dir", "logo", "welcome", "footer"):
        assert key in s
