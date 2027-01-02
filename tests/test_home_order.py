"""Home page order: the shop's own message sits straight under the welcome (above the loyalty card and the offers), and the
welcome links have no separator dot that can be left dangling when they wrap on a narrow phone."""
import pytest

import app as appmod


@pytest.fixture
def plus(monkeypatch):
    monkeypatch.setitem(appmod.SHOP_SETTINGS, "plan", "plus")


def home(client):
    return client.get("/home").get_data(as_text=True)


def test_the_shop_message_comes_before_the_loyalty_card(plus, admin, customer):
    boss, _ = admin
    boss.post("/admin/api/loyalty", json={"enabled": True, "target": 5})
    boss.post("/admin/api/shop-message", json={"message": "Banana bread fresh today"})
    page = home(customer[0])
    assert "Banana bread fresh today" in page and 'id="loyaltyCard"' in page
    assert page.index("Banana bread fresh today") < page.index('id="loyaltyCard"')


def test_the_shop_message_still_shows_with_no_loyalty_card(admin, customer):
    boss, _ = admin
    boss.post("/admin/api/shop-message", json={"message": "Closing early at 2pm Friday"})
    assert "Closing early at 2pm Friday" in home(customer[0])


def test_the_welcome_links_have_no_dangling_separator_dot(admin, customer):
    for client in (customer[0], admin[0]):
        block = home(client).split('class="home-links"')[1].split("</p>")[0]
        assert "&middot;" not in block and "·" not in block
