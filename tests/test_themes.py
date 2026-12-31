"""Themes: every shop names its theme in shops/<shop>.json; "lightcoffee" is the original look."""
import json
import os
import re

import pytest

import app as appmod

SHOPS = os.path.join(appmod.BASE_DIR, "shops")
THEME_DIR = os.path.join(appmod.BASE_DIR, "static", "themes")


def test_theme_lightcoffee_is_the_original_look():
    assert appmod.THEMES["lightcoffee"]["browser_color"] == "#3b2a20"     # the same browser colour as before themes existed
    assert appmod.SHOP_SETTINGS["theme"] in appmod.THEMES               # whichever look this shop chose is a real one
    assert appmod.SHOP_SETTINGS["theme_color"] == appmod.THEMES[appmod.SHOP_SETTINGS["theme"]]["browser_color"]


def test_every_registered_theme_has_a_file_with_every_colour():
    base = open(os.path.join(THEME_DIR, "lightcoffee.css")).read()
    wanted = {line.split(":", 1)[0].strip() for line in base.replace(";", "\n").splitlines() if line.strip().startswith("--")}
    assert {"--accent", "--coffee", "--espresso", "--cream", "--hero-1", "--hero-2"} <= wanted
    for name in appmod.THEMES:
        css = open(os.path.join(THEME_DIR, f"{name}.css")).read()
        missing = [v for v in wanted if v + ":" not in css]
        assert not missing, f"theme {name} is missing {missing}"


def test_pages_load_the_theme_before_the_main_stylesheet(anon):
    html = anon.get("/login").get_data(as_text=True)
    theme = appmod.SHOP_SETTINGS["theme"]
    assert html.index(f"themes/{theme}.css") < html.index("style.css")
    assert f'content="{appmod.SHOP_SETTINGS["theme_color"]}"' in html


def test_manifest_uses_the_theme_colour(anon):
    m = anon.get("/manifest.webmanifest").get_json()
    assert m["theme_color"] == m["background_color"] == appmod.SHOP_SETTINGS["theme_color"]


@pytest.fixture
def scratch_shop():
    """A throwaway shops/_theme_test.json (a copy of Prego's) that is removed afterwards."""
    path = os.path.join(SHOPS, "_theme_test.json")
    base = json.load(open(os.path.join(SHOPS, "pregocafe.json")))
    base.pop("theme", None)            # start from "no theme chosen", whatever Prego itself uses

    def make(**extra):
        with open(path, "w") as f:
            json.dump({**base, **extra}, f)
        return appmod.load_shop("_theme_test")
    yield make
    if os.path.exists(path):
        os.remove(path)


def test_a_shop_must_name_its_theme(scratch_shop):
    with pytest.raises(SystemExit) as e:
        scratch_shop()                                  # no "theme" line at all
    assert "theme" in str(e.value)


def test_prego_names_lightcoffee_in_its_settings():
    assert json.load(open(os.path.join(SHOPS, "pregocafe.json")))["theme"] == "lightcoffee"


def test_unknown_theme_stops_the_app_with_a_clear_message(scratch_shop):
    with pytest.raises(SystemExit) as e:
        scratch_shop(theme="neon")
    assert "theme must be one of" in str(e.value) and "lightcoffee" in str(e.value) and "neon" in str(e.value)


def test_a_new_theme_is_just_a_file_and_a_registry_line(scratch_shop, monkeypatch):
    css = os.path.join(THEME_DIR, "zz_test.css")
    open(css, "w").write(":root{--coffee:#123456}")
    try:
        monkeypatch.setitem(appmod.THEMES, "zz_test", {"browser_color": "#123456"})
        s = scratch_shop(theme="zz_test")
        assert s["theme"] == "zz_test" and s["theme_color"] == "#123456"
    finally:
        os.remove(css)


def test_a_registered_theme_without_its_file_is_refused(scratch_shop, monkeypatch):
    monkeypatch.setitem(appmod.THEMES, "nofile", {"browser_color": "#000000"})
    with pytest.raises(SystemExit):
        scratch_shop(theme="nofile")


def test_every_colour_the_stylesheet_uses_is_defined_by_every_theme():
    """A theme that forgets a colour would leave that spot unstyled, so each theme must define everything style.css uses."""
    css = open(os.path.join(appmod.BASE_DIR, "static", "style.css")).read()
    used = set(re.findall(r"var\((--[a-z0-9-]+)", css)) - {"--hdr", "--hero-img"}      # --hdr is the header height (set by script) and --hero-img the Home photo (set on the page), not theme colours
    for name in appmod.THEMES:
        theme = open(os.path.join(THEME_DIR, f"{name}.css")).read()
        assert not used - set(re.findall(r"(--[a-z0-9-]+):", theme)), f"theme {name} is missing colours"


# ---------- the owner's picker (Settings > Look) ----------

def test_every_registered_theme_has_a_file_a_label_and_three_swatches():
    for name, t in appmod.THEMES.items():
        assert os.path.isfile(os.path.join(THEME_DIR, f"{name}.css")), name
        assert t["label"].strip()
        assert len(t["swatches"]) == 3 and all(re.fullmatch(r"#[0-9a-f]{6}", c) for c in t["swatches"]), name
        assert re.fullmatch(r"#[0-9a-f]{6}", t["browser_color"]), name


def test_picker_is_for_admins_only(admin, customer):
    html = admin[0].get("/settings").get_data(as_text=True)
    assert "Look of your ordering app" in html
    for name, t in appmod.THEMES.items():
        assert f'data-theme="{name}"' in html and t["label"] in html          # the picker builds itself from the registry
    assert "Look of your ordering app" not in customer[0].get("/settings").get_data(as_text=True)
    assert customer[0].post("/admin/api/theme", json={"theme": "sage"}).status_code == 403


def test_signed_out_visitors_cannot_change_the_look(anon):
    assert anon.post("/admin/api/theme", json={"theme": "sage"}).status_code in (302, 401)


def test_admin_picks_a_look_and_every_page_uses_it(admin, customer, anon):
    r = admin[0].post("/admin/api/theme", json={"theme": "teal"})
    assert r.status_code == 200 and r.get_json() == {"theme": "teal", "label": "Teal", "color": appmod.THEMES["teal"]["browser_color"]}
    for client in (admin[0], customer[0], anon):                                # customers and visitors see it too
        html = client.get("/settings" if client is not anon else "/login").get_data(as_text=True)
        assert "themes/teal.css" in html and appmod.THEMES["teal"]["browser_color"] in html
    assert anon.get("/manifest.webmanifest").get_json()["theme_color"] == appmod.THEMES["teal"]["browser_color"]
    assert 'aria-checked="true" data-theme="teal"' in admin[0].get("/settings").get_data(as_text=True)


def test_an_unknown_look_is_refused_and_nothing_changes(admin, db):
    for bad in ("neon", "", None, 5, "../style", ["sage"]):
        assert admin[0].post("/admin/api/theme", json={"theme": bad}).status_code == 400
    assert db.execute("SELECT 1 FROM settings WHERE key='theme'").fetchone() is None


def test_a_saved_look_that_no_longer_exists_falls_back_to_the_shop_default(admin, db):
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('theme', 'retired-theme')")
    db.commit()
    assert f"themes/{appmod.SHOP_SETTINGS['theme']}.css" in admin[0].get("/settings").get_data(as_text=True)
