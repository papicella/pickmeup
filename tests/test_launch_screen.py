"""The launch screen: what an iPhone or iPad shows while the app opens from the Home Screen."""
import io
import re

from PIL import Image

import app as appmod


def client():
    appmod.app.config["TESTING"] = True
    return appmod.app.test_client()


def test_every_page_lists_a_launch_image_for_each_screen_size():
    page = client().get("/login").get_data(as_text=True)
    links = re.findall(r'<link rel="apple-touch-startup-image" media="([^"]+)" href="(/splash/\d+x\d+\.png)"', page)
    assert len(links) == len(appmod.SPLASH_SCREENS) == 30
    assert len({h for _, h in links}) == 30            # one image per screen, none repeated
    assert ("(device-width:430px) and (device-height:932px) and (-webkit-device-pixel-ratio:3) and (orientation:portrait)",
            "/splash/1290x2796.png") in links


def test_ipads_also_get_a_landscape_image_and_phones_do_not():
    page = client().get("/login").get_data(as_text=True)
    assert "device-width:820px) and (device-height:1180px) and (-webkit-device-pixel-ratio:2) and (orientation:landscape)" in page
    assert "/splash/2360x1640.png" in page
    assert "device-width:430px) and (device-height:932px) and (-webkit-device-pixel-ratio:3) and (orientation:landscape)" not in page


def test_the_image_is_the_right_size_and_needs_no_sign_in():
    r = client().get("/splash/1170x2532.png")
    assert r.status_code == 200 and r.mimetype == "image/png"
    assert "max-age" in r.headers["Cache-Control"] and "no-store" not in r.headers["Cache-Control"]
    im = Image.open(io.BytesIO(r.data))
    assert im.size == (1170, 2532)


def test_the_screen_is_the_icon_on_its_own_background_colour():
    icon = Image.open(f"static/{appmod.SHOP_SETTINGS['icons_dir']}/icon-512.png").convert("RGB")
    im = Image.open(io.BytesIO(client().get("/splash/1170x2532.png").data)).convert("RGB")
    assert im.getpixel((5, 5)) == icon.getpixel((0, 0))                 # plain edge, same colour as the icon's corner
    assert im.getpixel((1170 - 6, 2532 - 6)) == icon.getpixel((0, 0))
    centre = im.crop((385, 1101, 785, 1431)).getcolors(maxcolors=200000)
    assert len(centre) > 20                                              # the logo is drawn in the middle


def test_only_real_screen_sizes_are_drawn():
    c = client()
    for bad in ("/splash/1170x2531.png", "/splash/9000x9000.png", "/splash/1x1.png", "/splash/0x0.png"):
        assert c.get(bad).status_code == 404
    assert c.get("/splash/abc.png").status_code == 404


def test_a_signed_in_customer_still_gets_the_image_cached(tmp_path):
    c = client()
    c.post("/register", data={"username": "splashy", "password": "sunny-latte-42", "name": "Splash"}, follow_redirects=True)
    r = c.get("/splash/1290x2796.png")
    assert r.status_code == 200 and "no-store" not in r.headers["Cache-Control"]


def test_pillow_is_a_declared_dependency():
    assert re.search(r"^Pillow", open("requirements.txt").read(), re.M)
