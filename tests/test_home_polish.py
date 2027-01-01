"""Small polish: the shop photo tops the sign-in and register pages, the Home page has one live status line, and pages fade into each other."""
import re
from datetime import datetime, timedelta, timezone

import app as appmod
from conftest import place
from test_home_photo import fake_jpeg, put

TZ = appmod.LOCAL_TZ


def utc(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


# ---------- the photo on the sign-in and register pages ----------
def test_no_photo_means_the_sign_in_and_register_pages_are_as_before(anon):
    for url in ("/login", "/register"):
        page = anon.get(url).get_data(as_text=True)
        assert "auth-photo" not in page and "--hero-img" not in page and 'class="card auth"' in page


def test_the_photo_tops_sign_in_and_register_once_an_admin_adds_it(admin, anon):
    r = put(admin[0], fake_jpeg())
    assert r.status_code == 200
    for url in ("/login", "/register"):
        page = anon.get(url).get_data(as_text=True)
        assert 'class="auth-photo"' in page and "/home-photo?v=" in page and 'aria-hidden="true"' in page
    assert anon.get(r.get_json()["photo"]).status_code == 200            # a signed-out visitor can load it
    put(admin[0], b"not a picture")                                        # a refused upload changes nothing
    assert 'class="auth-photo"' in anon.get("/login").get_data(as_text=True)


def test_removing_the_photo_removes_it_from_those_pages(admin, anon):
    put(admin[0], fake_jpeg())
    assert admin[0].delete("/admin/api/home-photo").status_code == 200
    assert "auth-photo" not in anon.get("/login").get_data(as_text=True)


def test_the_photo_is_not_added_to_the_pages_signed_in_people_use(admin, customer):
    put(admin[0], fake_jpeg())
    r = customer[0].get("/change-password")
    assert r.status_code == 200 and "auth-photo" not in r.get_data(as_text=True)


# ---------- the Home status line ----------
def test_open_with_no_queue_and_no_history(customer, db):
    r = customer[0].get("/api/shop-status")
    assert r.status_code == 200 and r.get_json() == {"state": "open", "text": "Open now \u00b7 No queue right now"}


def test_it_counts_orders_being_made_and_leaves_out_booked_later_ones(customer, menu, db):
    place(customer[0], menu); place(customer[0], menu)
    assert customer[0].get("/api/shop-status").get_json()["text"] == "Open now \u00b7 2 orders being made"
    db.execute("UPDATE orders SET pickup_at=? WHERE id=(SELECT MAX(id) FROM orders)", (utc(datetime.now(TZ) + timedelta(hours=2)),))   # one is booked for later
    db.commit()
    assert customer[0].get("/api/shop-status").get_json()["text"] == "Open now \u00b7 1 order being made"


def test_it_includes_the_usual_wait_once_there_is_history(customer, menu, db):
    for i in range(5):
        oid = place(customer[0], menu).get_json()["order_id"]
        t = datetime.now(TZ) - timedelta(days=1, minutes=i)
        db.execute("UPDATE orders SET status='done', created_at=?, completed_at=? WHERE id=?", (utc(t), utc(t + timedelta(minutes=6)), oid))
        db.commit()                                  # finish each one before the next (a customer can only have a few waiting at once)
    assert customer[0].get("/api/shop-status").get_json()["text"] == "Open now \u00b7 No queue right now \u00b7 usually ready in about 6 min"


def test_closed_and_paused_are_said_plainly(customer, db, monkeypatch):
    monkeypatch.setattr(appmod, "shop_closed", lambda now=None: True)
    monkeypatch.setattr(appmod, "next_open_phrase", lambda now=None: "tomorrow at 4:30 am")
    d = customer[0].get("/api/shop-status").get_json()
    assert d == {"state": "closed", "text": "Closed right now \u00b7 we open tomorrow at 4:30 am"}
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('ordering_paused', '1')")
    db.commit()
    assert customer[0].get("/api/shop-status").get_json() == {"state": "paused", "text": "Ordering is paused right now"}


def test_customers_see_the_line_on_home_and_admins_do_not(customer, admin):
    home = customer[0].get("/home").get_data(as_text=True)
    assert 'id="shopPulse"' in home and 'data-state="open"' in home and "Open now" in home and "shop_pulse.js" in home
    assert 'id="shopPulse"' not in admin[0].get("/home").get_data(as_text=True)


def test_the_status_line_needs_a_signed_in_user_and_shows_no_names(anon, customer, menu):
    assert anon.get("/api/shop-status").status_code in (302, 401, 403)
    place(customer[0], menu)
    body = customer[0].get("/api/shop-status").get_data(as_text=True)
    assert "sam" not in body.lower() and re.search(r"\d+ orders? being made", body)


def test_the_page_never_polls_for_it(customer):
    js = open("static/shop_pulse.js").read()
    assert "setInterval" not in js and "setTimeout" not in js              # no timer: leaving the page open must never keep the service awake


# ---------- page transitions ----------
def test_pages_do_not_fade_between_each_other():
    # Tried and dropped (2027-01-01): the fade felt slower than a plain page change.
    assert "@view-transition" not in open("static/style.css").read()
