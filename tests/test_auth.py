"""Registering, signing in and out, roles and password rules."""
import app as appmod
from conftest import PASSWORD, make_user, sign_in

GOOD = {"username": "newperson", "password": "Latte-Lover-2026!", "name": "New Person", "mobile": "0412 345 678"}


def test_register_creates_a_customer_not_an_admin(anon, db):
    r = anon.post("/register", data=GOOD)
    assert r.status_code == 302 and r.headers["Location"].endswith("/home")     # signed straight in, no second sign-in
    u = db.execute("SELECT * FROM users WHERE username='newperson'").fetchone()
    assert u["is_admin"] == 0 and u["mobile"] == "0412 345 678"
    assert u["password_hash"] != GOOD["password"]
    assert anon.get("/home").status_code == 200            # and the session really is signed in


def test_failed_registration_does_not_sign_anyone_in(anon, db):
    anon.post("/register", data={**GOOD, "password": "abc"})
    assert anon.get("/home").status_code == 302


def test_register_rejects_bad_input(anon, db):
    for bad in ({"username": "ab"}, {"password": "short"}, {"name": ""}, {"mobile": "123"}):
        r = anon.post("/register", data={**GOOD, **bad})
        assert r.status_code == 200          # the form is shown again with a message
    assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0


def test_register_rejects_a_taken_username_any_case(anon, db):
    make_user(db, "Taken")
    anon.post("/register", data={**GOOD, "username": "taken"})
    assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1


def test_username_available_api(anon, db):
    make_user(db, "someone")
    assert anon.get("/api/username-available?username=someone").get_json()["available"] is False
    assert anon.get("/api/username-available?username=fresh.name").get_json()["available"] is True


def test_login_success_then_logout(anon, db):
    make_user(db, "sam")
    r = anon.post("/login", data={"username": "sam", "password": PASSWORD})
    assert r.status_code == 302 and r.headers["Location"].endswith("/home")
    assert anon.get("/home").status_code == 200
    assert anon.post("/logout").status_code == 302
    assert anon.get("/home").status_code == 302          # back to the sign-in page


def test_admin_lands_on_the_admin_page(anon, db, admin):
    make_user(db, "chief", admin=True)
    r = anon.post("/login", data={"username": "chief", "password": PASSWORD})
    assert r.status_code == 302 and r.headers["Location"].endswith("/admin")
    assert anon.get("/").headers["Location"].endswith("/admin")
    assert anon.get("/login").headers["Location"].endswith("/admin")
    assert anon.get("/home").status_code == 200          # Home is still one tap away


def test_customer_still_lands_on_home(anon, db):
    make_user(db, "sam")
    anon.post("/login", data={"username": "sam", "password": PASSWORD})
    assert anon.get("/").headers["Location"].endswith("/home")


def test_login_is_case_insensitive_on_username(anon, db):
    make_user(db, "Sam")
    r = anon.post("/login", data={"username": "sAM", "password": PASSWORD})
    assert r.status_code == 302 and r.headers["Location"].endswith("/home")


def test_login_wrong_password_and_unknown_user_give_the_same_message(anon, db):
    make_user(db, "sam")
    a = anon.post("/login", data={"username": "sam", "password": "wrong-password-1"})
    b = anon.post("/login", data={"username": "nobody", "password": "wrong-password-1"})
    assert a.status_code == b.status_code == 200
    assert b"Invalid username or password" in a.data and b"Invalid username or password" in b.data


def test_login_is_throttled_after_repeated_failures(anon, db):
    make_user(db, "sam")
    for _ in range(appmod.THROTTLE_LIMITS["login"]):
        anon.post("/login", data={"username": "sam", "password": "wrong-password-1"})
    r = anon.post("/login", data={"username": "sam", "password": PASSWORD})   # even the right password is refused now
    assert r.status_code == 429


def test_pages_need_sign_in(anon):
    assert anon.get("/home").status_code == 302
    assert anon.get("/place-order").status_code == 302


def test_api_without_sign_in_returns_json_401(anon):
    r = anon.get("/api/menu")
    assert r.status_code == 401 and r.get_json()["signed_out"] is True


def test_customers_cannot_use_admin_routes(customer):
    c, _ = customer
    assert c.get("/admin").status_code == 403
    assert c.get("/customers").status_code == 403
    assert c.get("/admin/api/orders").status_code == 403
    assert c.post("/admin/api/ordering", json={"paused": True}).status_code == 403


def test_admin_can_use_admin_routes(admin):
    c, _ = admin
    assert c.get("/admin").status_code == 200
    assert c.get("/admin/api/orders").status_code == 200


def test_changing_password_signs_out_other_devices(db):
    uid = make_user(db, "sam")
    phone, laptop = appmod.app.test_client(), appmod.app.test_client()
    sign_in(phone, uid)
    sign_in(laptop, uid)
    phone.post("/change-password", data={"old_password": PASSWORD, "new_password": "Brand-New-Pass-77",
                                         "confirm_password": "Brand-New-Pass-77"})
    assert phone.get("/home").status_code == 200       # this device stays signed in
    assert laptop.get("/home").status_code == 302      # the other one is signed out


def test_change_password_needs_the_right_old_password(customer, db):
    c, uid = customer
    before = db.execute("SELECT password_hash FROM users WHERE id=?", (uid,)).fetchone()[0]
    c.post("/change-password", data={"old_password": "not-my-password", "new_password": "Brand-New-Pass-77",
                                     "confirm_password": "Brand-New-Pass-77"})
    assert db.execute("SELECT password_hash FROM users WHERE id=?", (uid,)).fetchone()[0] == before


def test_staff_password_reset_forces_a_new_password(admin, db):
    boss, _ = admin
    uid = make_user(db, "sam")
    r = boss.post(f"/admin/api/users/{uid}/reset-password")
    assert r.status_code == 200
    temp = r.get_json()["temp_password"]
    c = appmod.app.test_client()
    c.post("/login", data={"username": "sam", "password": temp})
    assert c.get("/home").status_code == 302           # sent to change the password first
    assert c.get("/api/menu").status_code == 403       # APIs are blocked until they do


def test_account_delete_needs_the_password_and_no_pending_order(customer, menu, db):
    c, uid = customer
    assert c.post("/api/account/delete", json={"password": "wrong"}).status_code == 400
    c.post("/api/orders", json={"items": [__import__("conftest").drink(menu)]})
    assert c.post("/api/account/delete", json={"password": PASSWORD}).status_code == 409
    assert db.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone()


def test_account_delete_removes_the_user_but_keeps_past_orders(customer, menu, db):
    from conftest import drink
    c, uid = customer
    c.post("/api/orders", json={"items": [drink(menu)]})
    db.execute("UPDATE orders SET status='done'")
    db.commit()
    assert c.post("/api/account/delete", json={"password": PASSWORD}).status_code == 200
    assert db.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone() is None
    assert db.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 1


def test_register_page_shows_the_trust_message_up_front(anon):
    html = anon.get("/register").get_data(as_text=True)
    assert "Quick and private" in html
    assert "No card, no email, no address" in html
    assert "never sold or shared for advertising" in html
    assert "/privacy" in html
    assert html.index("Quick and private") < html.index('id="regForm"')   # above the form, not buried below it


def test_a_refused_background_check_logs_why(anon, customer, db, capsys):
    """The 401 log line names the cause, so a burst of them in production can be explained."""
    anon.get("/api/menu")
    assert "signed-out poll: reason=no-cookie path=/api/menu" in capsys.readouterr().out

    c, uid = customer
    db.execute("UPDATE users SET pw_version = 5 WHERE id=?", (uid,))
    db.commit()
    assert c.get("/api/menu").status_code == 401
    assert "reason=password-changed" in capsys.readouterr().out

    ghost = appmod.app.test_client()
    sign_in(ghost, 99999)
    assert ghost.get("/api/menu").status_code == 401
    assert "reason=user-missing" in capsys.readouterr().out


def test_normal_polling_does_not_log_signed_out_lines(customer, capsys):
    c, _ = customer
    assert c.get("/api/menu").status_code == 200
    assert "signed-out poll" not in capsys.readouterr().out


def test_home_has_no_first_order_card_and_a2hs_starts_folded(customer):
    html = customer[0].get("/home").get_data(as_text=True)
    assert "Your first order is easy" not in html
    assert 'id="a2hsBody" hidden' in html and 'id="a2hsShow"' in html


def test_mobile_is_optional_when_registering(anon, db):
    r = anon.post("/register", data={**GOOD, "mobile": ""})
    assert r.status_code == 302
    u = db.execute("SELECT * FROM users WHERE username='newperson'").fetchone()
    assert u["mobile"] == ""                        # saved as blank; the column stays NOT NULL, no table change


def test_a_mobile_that_is_typed_must_still_be_valid(anon, db):
    assert anon.post("/register", data={**GOOD, "mobile": "123"}).status_code == 200
    assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0


def test_register_page_says_mobile_is_optional(anon):
    html = anon.get("/register").get_data(as_text=True)
    assert "(optional)" in html and 'name="mobile"' in html
    assert 'id="regMobile" name="mobile" type="tel" inputmode="tel" value="" autocomplete="tel" placeholder="0412 345 678" maxlength="20" required' not in html
