"""Plain functions that check what people type: passwords, usernames, mobile numbers."""
import pytest

import app as appmod


@pytest.mark.parametrize("pw", ["short1", "1234567", ""])
def test_password_too_short(pw):
    assert "at least" in appmod.password_problem(pw)


@pytest.mark.parametrize("pw", ["password", "Password123", "12345678", "aaaaaaaa", "qwerty123"])
def test_password_too_easy(pw):
    assert "too easy" in appmod.password_problem(pw)


def test_password_same_as_username():
    assert "username" in appmod.password_problem("Samantha99", "samantha99")


def test_password_ok():
    assert appmod.password_problem("Latte-Lover-2026!", "sam") is None


@pytest.mark.parametrize("raw,expected", [
    ("0412345678", "0412 345 678"),
    ("0412 345 678", "0412 345 678"),
    ("(04) 1234-5678", "0412 345 678"),
    ("+61 412 345 678", "0412 345 678"),
    ("+61 0412 345 678", "0412 345 678"),
    ("61412345678", "0412 345 678"),
])
def test_mobile_is_cleaned(raw, expected):
    assert appmod.clean_mobile(raw) == (expected, None)


@pytest.mark.parametrize("raw", ["", "   ", "0312345678", "04123", "abcdefghij", "0412 345 6789"])
def test_mobile_rejected(raw):
    mobile, problem = appmod.clean_mobile(raw)
    assert mobile is None and problem


def test_username_rules(db):
    assert appmod.username_problem(db, "") == "Please choose a username."
    assert "3 to 30" in appmod.username_problem(db, "ab")
    assert "3 to 30" in appmod.username_problem(db, "has space")
    assert appmod.username_problem(db, "good.name_1") is None


def test_username_taken_ignores_case(db):
    from conftest import make_user
    make_user(db, "Sam")
    assert appmod.username_problem(db, "sam") == appmod.TAKEN_MSG
    assert appmod.username_problem(db, "SAM") == appmod.TAKEN_MSG


def test_optional_mobile_allows_blank_but_checks_a_typed_number():
    assert appmod.optional_mobile("") == ("", None)
    assert appmod.optional_mobile("   ") == ("", None)
    assert appmod.optional_mobile("0412345678") == ("0412 345 678", None)
    mobile, problem = appmod.optional_mobile("123")
    assert mobile is None and problem


def test_show_mobile_tells_admins_from_customers_without_a_number():
    assert appmod.show_mobile("0412 345 678") == "0412 345 678"
    assert appmod.show_mobile("", True) == "admin"
    assert appmod.show_mobile("", False) == "no number"
