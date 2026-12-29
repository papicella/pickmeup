"""Loyalty card: "buy 10 drinks, the next one is free". A Plus feature, OFF by default.

* It is on only when the shop has the Plus plan AND the owner has switched it on (settings key 'loyalty_enabled' = '1').
* A stamp is one DRINK (one cup) in a COMPLETED order: an order of three coffees earns three stamps. Food, orders still
  waiting and the free cup itself earn nothing. Stamps are counted from the orders themselves, so there is no separate
  counter that could drift. Only orders completed after the owner first switched it on count.
* A free drink is used by placing an order with orders.free_drink = 1. Its first drink (one cup of it) is the free one;
  any other cups in that order still earn stamps. Redeeming counts straight away, so a customer cannot use the same
  reward twice before the first order is made.
"""

import trial

TARGET_CHOICES = (5, 8, 10, 15)        # the only numbers an owner can pick
TARGET_DEFAULT = 10
PLUS_NOTE = "The loyalty card is available on Plus. Contact us to upgrade."


def plan_is_plus(shop_settings):
    return str(shop_settings.get("plan", "standard")).lower() == "plus" or trial.has_plus_features(shop_settings)   # a free trial has every Plus feature


def _get(db, key):
    row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else None


def switch_is_on(db):
    return _get(db, "loyalty_enabled") == "1"


def enabled(db, shop_settings):
    """The one gate: Plus AND switched on."""
    return plan_is_plus(shop_settings) and switch_is_on(db)


def target(db):
    try:
        n = int(_get(db, "loyalty_target") or TARGET_DEFAULT)
    except ValueError:
        n = TARGET_DEFAULT
    return n if n in TARGET_CHOICES else TARGET_DEFAULT


def set_options(db, shop_settings, on, new_target=None):
    """Returns (ok, error). Turning on needs Plus; turning off is always allowed."""
    if on and not plan_is_plus(shop_settings):
        return False, PLUS_NOTE
    if new_target is not None:
        if type(new_target) is not int or new_target not in TARGET_CHOICES:
            return False, "Choose " + ", ".join(str(n) for n in TARGET_CHOICES[:-1]) + " or " + str(TARGET_CHOICES[-1]) + "."
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('loyalty_target', ?)", (str(new_target),))
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('loyalty_enabled', ?)", ("1" if on else "0",))
    if on and _get(db, "loyalty_since") is None:       # the first time it goes on: earlier orders earn nothing
        db.execute("INSERT INTO settings (key, value) VALUES ('loyalty_since', strftime('%Y-%m-%d %H:%M:%S','now'))")
    db.commit()
    return True, None


def status(db, shop_settings, user_id):
    """What a customer's card shows, or None when the feature is off.
    {"target": 10, "stamps": 4 (towards the next free drink), "available": 0 (free drinks ready to use), "to_go": 6}"""
    if not enabled(db, shop_settings):
        return None
    n = target(db)
    since = _get(db, "loyalty_since") or "1970-01-01 00:00:00"
    earned = db.execute(
        "SELECT COALESCE(SUM(MAX(cups - free_drink, 0)), 0) FROM ("
        " SELECT o.free_drink AS free_drink,"
        "  (SELECT COALESCE(SUM(i.quantity), 0) FROM order_items i WHERE i.order_id=o.id AND i.food_id IS NULL) AS cups"
        " FROM orders o WHERE o.user_id=? AND o.status='done' AND o.completed_at >= ?)",
        (user_id, since)).fetchone()[0]
    used = db.execute("SELECT COUNT(*) FROM orders WHERE user_id=? AND free_drink=1", (user_id,)).fetchone()[0]
    left = max(0, earned - used * n)
    available = left // n
    stamps = 0 if available else left % n
    return {"target": n, "stamps": stamps, "available": available, "to_go": n - stamps if not available else 0,
            "fresh": earned == 0 and used == 0}      # fresh = no counted drink yet: the Home card then explains the offer


def promo_target(db, shop_settings):
    """The 'every Nth coffee is free' number for the sign-in and register pages, or None when the card is off."""
    return target(db) if enabled(db, shop_settings) else None


def redeem_error(db, shop_settings, user_id, lines):
    """None when this customer may use a free drink on these cart lines, else a message they can read."""
    st = status(db, shop_settings, user_id)
    if st is None:
        return "The loyalty card is not switched on."
    if not st["available"]:
        return "You do not have a free drink to use yet."
    if not any(not l.get("food") for l in lines):
        return "Add a drink to use your free drink."
    return None
