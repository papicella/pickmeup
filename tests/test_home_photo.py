"""The Home page photo: only an admin can set or remove it, only a real JPEG of a sensible size is kept, and with
no photo the Home page is exactly as before."""
import app as appmod
from conftest import make_user, sign_in


def fake_jpeg(w=1200, h=600, pad=2000):
    """Just enough of a JPEG (start marker, a 'start of frame' header with the size, end marker) for the server's header check."""
    sof = b"\xff\xc0" + (17).to_bytes(2, "big") + b"\x08" + h.to_bytes(2, "big") + w.to_bytes(2, "big") + b"\x03" + b"\x01\x22\x00\x02\x11\x01\x03\x11\x01"
    return b"\xff\xd8" + b"\xff\xe0" + (16).to_bytes(2, "big") + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + sof + b"\x00" * pad + b"\xff\xd9"


def put(client, data, ctype="image/jpeg"):
    return client.post("/admin/api/home-photo", data=data, content_type=ctype)


def test_no_photo_means_no_photo_anywhere(admin, customer, anon):
    assert anon.get("/home-photo").status_code == 404
    home = customer[0].get("/home").get_data(as_text=True)
    assert "has-photo" not in home and "--hero-img" not in home
    settings = admin[0].get("/settings").get_data(as_text=True)
    assert 'id="homePhoto"' in settings and 'data-has="0"' in settings


def test_admin_can_upload_then_customers_see_it_on_home(admin, customer):
    r = put(admin[0], fake_jpeg())
    assert r.status_code == 200 and r.get_json()["photo"].startswith("/home-photo?v=")
    home = customer[0].get("/home").get_data(as_text=True)
    assert "has-photo" in home and "/home-photo?v=" in home
    pic = customer[0].get(r.get_json()["photo"])
    assert pic.status_code == 200 and pic.mimetype == "image/jpeg" and pic.data == fake_jpeg()
    assert "immutable" in pic.headers["Cache-Control"] and "no-store" not in pic.headers["Cache-Control"]


def test_the_photo_is_stored_in_the_shop_database(admin, db):
    put(admin[0], fake_jpeg())
    row = db.execute("SELECT mime, length(data) AS n FROM shop_images WHERE name='home'").fetchone()
    assert row["mime"] == "image/jpeg" and row["n"] == len(fake_jpeg())


def test_a_new_upload_replaces_the_old_one_and_changes_its_address(admin):
    a = put(admin[0], fake_jpeg(pad=100)).get_json()["photo"]
    b = put(admin[0], fake_jpeg(pad=300)).get_json()["photo"]
    assert a != b
    assert len(admin[0].get(b).data) == len(fake_jpeg(pad=300))


def test_remove_puts_the_plain_home_page_back(admin, customer):
    put(admin[0], fake_jpeg())
    assert admin[0].delete("/admin/api/home-photo").status_code == 200
    assert customer[0].get("/home-photo").status_code == 404
    assert "has-photo" not in customer[0].get("/home").get_data(as_text=True)


def test_customers_and_signed_out_visitors_cannot_change_it(admin, customer, anon):
    put(admin[0], fake_jpeg())
    assert put(customer[0], fake_jpeg(pad=10)).status_code == 403
    assert customer[0].delete("/admin/api/home-photo").status_code == 403
    assert put(anon, fake_jpeg()).status_code in (302, 401, 403)
    assert anon.delete("/admin/api/home-photo").status_code in (302, 401, 403)
    assert len(admin[0].get("/home-photo").data) == len(fake_jpeg())      # still the admin's photo


def test_customers_do_not_get_the_upload_card(customer):
    assert 'id="homePhoto"' not in customer[0].get("/settings").get_data(as_text=True)


def test_things_that_are_not_a_usable_jpeg_are_refused(admin):
    for bad in (b"", b"hello", b"\x89PNG\r\n\x1a\n" + b"\x00" * 500, b"<svg onload=alert(1)>", fake_jpeg()[:6]):
        r = put(admin[0], bad)
        assert r.status_code == 400 and r.get_json()["error"], bad[:12]
    assert admin[0].get("/home-photo").status_code == 404


def test_tiny_or_enormous_pictures_are_refused(admin):
    assert put(admin[0], fake_jpeg(w=300, h=200)).status_code == 400
    assert put(admin[0], fake_jpeg(w=9000, h=6000)).status_code == 400


def test_a_huge_upload_is_refused(admin):
    r = put(admin[0], fake_jpeg(pad=appmod.HOME_PHOTO_MAX_BYTES + 10))
    assert r.status_code == 413
    assert admin[0].get("/home-photo").status_code == 404


def test_activity_is_logged_without_the_picture(admin, capsys):
    put(admin[0], fake_jpeg())
    out = capsys.readouterr().out
    assert "home photo set user=boss" in out and "1200x600" in out
