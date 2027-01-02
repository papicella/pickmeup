"""Menu prices: the rules behind the admin Prices tab.

* Prices are a Plus feature and are OFF by default. They show to anyone only when BOTH the shop has the
  Plus plan AND the owner has switched them on (settings key 'prices_enabled' = '1').
* The switch cannot be turned on until every price is set. A price of 0 counts as set (e.g. regular
  milk is free); "not set" is NULL.
* Editing the lists (milks, flavours, extras) and the drinks (add, remove, rename, reorder) is for every cafe.
  Only the PRICES are Plus.

Prices are whole cents, GST-inclusive. All checks live here and in the routes; the page is only a view.
"""

import menu
import trial

MAX_CENTS = 100_000            # $1,000: far above any drink, so a typo like 40000 for $4 is refused
NAME_MAX = 40
FOOD_DESC_MAX = 200
SECTION_NAME_MAX = 20          # a pill has to fit on a phone beside the others
MAX_SECTIONS = 6               # extra pills the owner can have showing at once (Food and Espresso & Coffee are on top of this)
RESERVED_SECTION_NAMES = {"food", "espresso & coffee", "espresso and coffee", "coffee", "drinks"}

# URL word -> (table, singular label). Only these three lists can be edited from the Prices tab.
KINDS = {"milks": ("milk_types", "milk"), "flavours": ("flavour_options", "flavour"), "extras": ("extras", "extra")}


def plan_is_plus(shop_settings):
    return str(shop_settings.get("plan", "standard")).lower() == "plus" or trial.has_plus_features(shop_settings)   # a free trial has every Plus feature


def switch_is_on(db):
    row = db.execute("SELECT value FROM settings WHERE key='prices_enabled'").fetchone()
    return bool(row) and row["value"] == "1"


def prices_visible(db, shop_settings):
    """True only when the cafe is on Plus AND has switched prices on. The one gate for showing a price."""
    return plan_is_plus(shop_settings) and switch_is_on(db)


def clean_price(value):
    """A price in cents, or None (= clear it). Raises ValueError with a message the owner can read."""
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("A price must be a whole number of cents.")
    if value < 0 or value > MAX_CENTS:
        raise ValueError("That price is not allowed. Use $0.00 to $1,000.00.")
    return value


# ---- what the tab shows and what is still missing -------------------------------------------------------
def _drink_rows(db):
    return db.execute(
        "SELECT p.id AS product_id, p.name AS product, s.id AS size_id, s.name AS size, s.code AS code, ps.price_cents "
        "FROM products p JOIN categories c ON c.id=p.category_id AND c.active=1 "
        "JOIN product_sizes ps ON ps.product_id=p.id JOIN sizes s ON s.id=ps.size_id "
        "WHERE p.active=1 ORDER BY c.sort_order, p.sort_order, s.sort_order").fetchall()


def _option_rows(db, table):
    default = "0 AS is_default" if table == "extras" else "is_default"      # extras have no default
    return db.execute(f"SELECT id, name, add_on_cents, {default}, sort_order, active FROM {table} "
                      "ORDER BY active DESC, sort_order, id").fetchall()


def missing_prices(db):
    """Readable names of every price not set yet. Empty list = all set = the switch may be turned on."""
    rows = _drink_rows(db)
    sizes_of = {}
    for r in rows:
        sizes_of[r["product_id"]] = sizes_of.get(r["product_id"], 0) + 1
    # a drink with one size is just "Macchiato", not "Macchiato (Regular)"
    out = [r["product"] if sizes_of[r["product_id"]] == 1 else f"{r['product']} ({r['size']})"
           for r in rows if r["price_cents"] is None]
    out += [f"{r['name']} (milk)" for r in _option_rows(db, "milk_types") if r["active"] and r["add_on_cents"] is None]
    # the default flavour ("None") means no flavour, so it never has a price
    out += [f"{r['name']} (flavour)" for r in _option_rows(db, "flavour_options")
            if r["active"] and not r["is_default"] and r["add_on_cents"] is None]
    out += [f"{r['name']} (extra)" for r in _option_rows(db, "extras") if r["active"] and r["add_on_cents"] is None]
    out += [f"{r['name']} ({r['section'].lower() if r['section'] else 'food'})" for r in db.execute(
        "SELECT f.name, s.name AS section FROM food_items f LEFT JOIN menu_sections s ON s.id=f.section_id "
        "WHERE f.active=1 AND f.price_cents IS NULL AND (f.section_id IS NULL OR s.active=1) "
        "ORDER BY f.section_id IS NOT NULL, s.sort_order, f.sort_order, f.id")]
    return out


def snapshot(db, shop_settings):
    """Everything the Prices tab needs in one go."""
    drinks = {}
    for r in _drink_rows(db):
        d = drinks.setdefault(r["product_id"], {"id": r["product_id"], "name": r["product"], "sizes": []})
        d["sizes"].append({"size_id": r["size_id"], "name": r["size"], "code": r["code"], "price_cents": r["price_cents"]})
    for pid, d in drinks.items():             # the settings the Edit form starts from
        p = db.execute("SELECT milk_mode, allow_flavour, allow_sugar FROM products WHERE id=?", (pid,)).fetchone()
        d["milk"], d["flavour"], d["sugar"] = p["milk_mode"], bool(p["allow_flavour"]), bool(p["allow_sugar"])
        d["extra_ids"] = [r["extra_id"] for r in db.execute("SELECT extra_id FROM product_extras WHERE product_id=?", (pid,))]
    lists = {}
    for kind, (table, _label) in KINDS.items():
        lists[kind] = [dict(r) for r in _option_rows(db, table)]
    removed = [dict(r) for r in db.execute(
        "SELECT p.id, p.name FROM products p JOIN categories c ON c.id=p.category_id AND c.active=1 "
        "WHERE p.active=0 ORDER BY p.name COLLATE NOCASE")]
    size_choices = [dict(r) for r in db.execute("SELECT id, code, name FROM sizes ORDER BY sort_order")]
    extra_choices = [dict(r) for r in db.execute("SELECT id, name FROM extras WHERE active=1 ORDER BY sort_order, id")]
    food = [dict(r) for r in db.execute(
        "SELECT id, name, description, price_cents FROM food_items WHERE active=1 AND section_id IS NULL ORDER BY sort_order, id")]
    removed_food = [dict(r) for r in db.execute(
        "SELECT id, name, description, price_cents FROM food_items WHERE active=0 AND section_id IS NULL ORDER BY name COLLATE NOCASE")]
    sections = []
    for sec in db.execute("SELECT id, name FROM menu_sections WHERE active=1 ORDER BY sort_order, id").fetchall():
        sec = dict(sec)
        sec["items"] = [dict(r) for r in db.execute(
            "SELECT id, name, description, price_cents FROM food_items WHERE active=1 AND section_id=? ORDER BY sort_order, id", (sec["id"],))]
        sec["removed_items"] = [dict(r) for r in db.execute(
            "SELECT id, name, description, price_cents FROM food_items WHERE active=0 AND section_id=? ORDER BY name COLLATE NOCASE", (sec["id"],))]
        sections.append(sec)
    removed_sections = [dict(r) for r in db.execute("SELECT id, name FROM menu_sections WHERE active=0 ORDER BY name COLLATE NOCASE")]
    return {"plus": plan_is_plus(shop_settings), "enabled": prices_visible(db, shop_settings),
            "food": food, "removed_food": removed_food, "sections": sections, "removed_sections": removed_sections,
            "pills": [{"key": k, "name": {"coffee": "Espresso & Coffee", "food": "Food"}.get(k) or
                       next((s["name"] for s in sections if f"s{s['id']}" == k), k)} for k in menu.pill_order(db)],
            "max_sections": MAX_SECTIONS,
            "missing": missing_prices(db), "drinks": list(drinks.values()), "removed_drinks": removed,
            "size_choices": size_choices, "extra_choices": extra_choices, **lists}


# ---- changing prices (Plus only; the route checks the plan) ---------------------------------------------
def set_prices(db, payload):
    """payload: {"sizes": [{product_id, size_id, price_cents}], "milks": [{id, price_cents}],
    "flavours": [...], "extras": [...]}. All-or-nothing: one bad value changes nothing. Returns an error text or None."""
    try:
        sizes = [(clean_price(x.get("price_cents")), x.get("product_id"), x.get("size_id")) for x in payload.get("sizes") or []]
        lists = {kind: [(clean_price(x.get("price_cents")), x.get("id")) for x in payload.get(kind) or []]
                 for kind in KINDS}
    except (ValueError, AttributeError) as e:
        return str(e) or "That price is not valid."
    for price, pid, sid in sizes:
        if not db.execute("SELECT 1 FROM product_sizes WHERE product_id=? AND size_id=?", (pid, sid)).fetchone():
            return "One of the drinks was not found."
    for kind, items in lists.items():
        table = KINDS[kind][0]
        for price, oid in items:
            if not db.execute(f"SELECT 1 FROM {table} WHERE id=?", (oid,)).fetchone():
                return "One of the items was not found."
    for price, pid, sid in sizes:
        db.execute("UPDATE product_sizes SET price_cents=? WHERE product_id=? AND size_id=?", (price, pid, sid))
    for kind, items in lists.items():
        for price, oid in items:
            db.execute(f"UPDATE {KINDS[kind][0]} SET add_on_cents=? WHERE id=?", (price, oid))
    if switch_is_on(db) and missing_prices(db):          # a price was cleared while prices are showing
        db.execute("UPDATE settings SET value='0' WHERE key='prices_enabled'")
    db.commit()
    return None


def set_switch(db, shop_settings, enabled):
    """Returns (ok, error, missing). Turning ON needs Plus and every price set; turning OFF is always allowed."""
    if not enabled:
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('prices_enabled', '0')")
        db.commit()
        return True, None, []
    if not plan_is_plus(shop_settings):
        return False, "Prices are available on Plus. Contact us to upgrade.", []
    gaps = missing_prices(db)
    if gaps:
        return False, f"Set every price first ({len(gaps)} still to set).", gaps
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('prices_enabled', '1')")
    db.commit()
    return True, None, []


# ---- editing the lists (every cafe) ----------------------------------------------------------------------
def _clean_name(raw):
    name = " ".join(str(raw or "").split())
    if not name:
        return None, "Give it a name."
    if len(name) > NAME_MAX:
        return None, f"Keep the name to {NAME_MAX} characters or fewer."
    if any(not ch.isprintable() for ch in name):
        return None, "That name has characters that are not allowed."
    return name, None


def _name_taken(db, table, name, except_id=None):
    row = db.execute(f"SELECT id FROM {table} WHERE name=? COLLATE NOCASE", (name,)).fetchone()
    return bool(row) and row["id"] != except_id


def add_option(db, shop_settings, kind, raw_name, raw_price):
    """Add a milk / flavour / extra. While prices are showing it must come with a price. Returns (id, error)."""
    table, label = KINDS[kind]
    name, err = _clean_name(raw_name)
    if err:
        return None, err
    try:
        price = clean_price(raw_price)
    except ValueError as e:
        return None, str(e)
    if _name_taken(db, table, name):
        return None, f"There is already a {label} called {name}."
    if switch_is_on(db) and price is None:
        return None, f"Prices are showing, so give the new {label} a price (0.00 if it is free)."
    order = db.execute(f"SELECT COALESCE(MAX(sort_order), 0) + 1 FROM {table}").fetchone()[0]
    new_id = db.execute(f"INSERT INTO {table} (name, add_on_cents, sort_order) VALUES (?,?,?)",
                        (name, price, order)).lastrowid
    if kind == "extras":        # a new extra is offered on every drink; drinks can't pick extras one by one yet
        db.execute("INSERT OR IGNORE INTO product_extras (product_id, extra_id) SELECT id, ? FROM products", (new_id,))
    db.commit()
    return new_id, None


def update_option(db, kind, option_id, changes):
    """changes may hold name, active (bool) and move ('up'/'down'). Returns an error text or None."""
    table, label = KINDS[kind]
    row = db.execute(f"SELECT * FROM {table} WHERE id=?", (option_id,)).fetchone()
    if not row:
        return f"That {label} was not found."
    if "name" in changes:
        name, err = _clean_name(changes["name"])
        if err:
            return err
        if _name_taken(db, table, name, option_id):
            return f"There is already a {label} called {name}."
        db.execute(f"UPDATE {table} SET name=? WHERE id=?", (name, option_id))
    if "active" in changes:
        if bool(changes["active"]):
            if switch_is_on(db) and row["add_on_cents"] is None and not (kind == "flavours" and row["is_default"]):
                return f"Prices are showing, so set a price for this {label} before bringing it back."
            db.execute(f"UPDATE {table} SET active=1 WHERE id=?", (option_id,))
        else:
            if kind == "flavours" and row["is_default"]:
                return "The 'no flavour' choice can't be removed."
            if kind in ("milks", "flavours"):
                others = db.execute(f"SELECT COUNT(*) FROM {table} WHERE active=1 AND id<>?", (option_id,)).fetchone()[0]
                if row["active"] and not others:
                    return f"Keep at least one {label}."
            db.execute(f"UPDATE {table} SET active=0 WHERE id=?", (option_id,))
            if kind == "milks" and row["is_default"]:     # hand the default to the next one in the list
                db.execute(f"UPDATE {table} SET is_default=0 WHERE id=?", (option_id,))
                nxt = db.execute(f"SELECT id FROM {table} WHERE active=1 ORDER BY sort_order, id LIMIT 1").fetchone()
                if nxt:
                    db.execute(f"UPDATE {table} SET is_default=1 WHERE id=?", (nxt["id"],))
    if changes.get("move") in ("up", "down"):
        ordered = [r["id"] for r in db.execute(f"SELECT id FROM {table} WHERE active=1 ORDER BY sort_order, id")]
        if option_id in ordered:
            i = ordered.index(option_id)
            j = i - 1 if changes["move"] == "up" else i + 1
            if 0 <= j < len(ordered):
                ordered[i], ordered[j] = ordered[j], ordered[i]
                for pos, oid in enumerate(ordered, 1):
                    db.execute(f"UPDATE {table} SET sort_order=? WHERE id=?", (pos, oid))
    db.commit()
    return None


# ---- editing the drinks (every cafe; only the prices are Plus) --------------------------------------------
MILK_MODES = ("none", "optional", "required")


def _drink_category(db):
    """New drinks go in the first active category (a cafe has one today: 'Espresso & Coffee')."""
    row = db.execute("SELECT id FROM categories WHERE active=1 ORDER BY sort_order, id LIMIT 1").fetchone()
    return row["id"] if row else None


def _drink_name_taken(db, category_id, name, except_id=None):
    row = db.execute("SELECT id, active FROM products WHERE category_id=? AND name=? COLLATE NOCASE",
                     (category_id, name)).fetchone()
    return row if row and row["id"] != except_id else None


def _read_drink_fields(db, data):
    """Check the fields shared by Add and Edit: sizes, milk, extras and any prices. Returns (fields, error)."""
    try:
        size_ids = list(dict.fromkeys(int(x) for x in data.get("sizes") or []))
    except (TypeError, ValueError):
        return None, "Pick the sizes."
    sizes = [db.execute("SELECT id, code FROM sizes WHERE id=?", (sid,)).fetchone() for sid in size_ids]
    if not sizes or any(x is None for x in sizes):
        return None, "Pick at least one size."
    if any(x["code"] == "R" for x in sizes) and len(sizes) > 1:
        return None, "A one-size drink can't also have Small, Medium or Large."
    milk = data.get("milk", "required")
    if milk not in MILK_MODES:
        return None, "Say whether the drink comes with milk."
    try:
        extra_ids = list(dict.fromkeys(int(x) for x in data.get("extra_ids") or []))
    except (TypeError, ValueError):
        return None, "One of the extras was not found."
    for eid in extra_ids:
        if not db.execute("SELECT 1 FROM extras WHERE id=? AND active=1", (eid,)).fetchone():
            return None, "One of the extras was not found."
    raw_prices = data.get("prices") or {}
    if not isinstance(raw_prices, dict):
        return None, "That price is not valid."
    price_of = {}
    try:
        for sid in size_ids:
            price_of[sid] = clean_price(raw_prices.get(str(sid), raw_prices.get(sid)))
    except ValueError as e:
        return None, str(e)
    return {"size_ids": size_ids, "milk": milk, "extra_ids": extra_ids, "price_of": price_of,
            "flavour": data.get("flavour", True) is not False, "sugar": data.get("sugar", True) is not False}, None


def add_drink(db, shop_settings, data):
    """Add a drink. data: name, sizes [size ids], milk ('none'|'optional'|'required'), flavour, sugar (bools),
    extra_ids [..], prices {size_id: cents} (Plus only; required for every size while prices are showing).
    Returns (new product id, error text)."""
    name, err = _clean_name(data.get("name"))
    if err:
        return None, err
    cat = _drink_category(db)
    if cat is None:
        return None, "There is no menu section to add the drink to."
    clash = _drink_name_taken(db, cat, name)
    if clash:
        return None, (f"{name} is in your Removed list. Bring it back instead." if not clash["active"]
                      else f"There is already a drink called {name}.")
    f, err = _read_drink_fields(db, data)
    if err:
        return None, err
    size_ids, milk, extra_ids, price_of = f["size_ids"], f["milk"], f["extra_ids"], f["price_of"]
    if switch_is_on(db) and any(v is None for v in price_of.values()):
        return None, "Prices are showing, so give the new drink a price for every size (0.00 if it is free)."
    order = db.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM products WHERE category_id=?", (cat,)).fetchone()[0]
    pid = db.execute(
        "INSERT INTO products (category_id, name, milk_mode, allow_milk_amount, allow_sugar, allow_flavour, sort_order)"
        " VALUES (?,?,?,?,?,?,?)",
        (cat, name, milk, int(milk != "none"), int(f["sugar"]), int(f["flavour"]), order)).lastrowid
    ordered = [r["id"] for r in db.execute(
        f"SELECT id FROM sizes WHERE id IN ({','.join('?' * len(size_ids))}) ORDER BY sort_order", size_ids)]
    for i, sid in enumerate(ordered):
        db.execute("INSERT INTO product_sizes (product_id, size_id, price_cents, is_default) VALUES (?,?,?,?)",
                   (pid, sid, price_of[sid], int(i == 0)))
    for eid in extra_ids:
        db.execute("INSERT INTO product_extras (product_id, extra_id) VALUES (?,?)", (pid, eid))
    db.commit()
    return pid, None


def _edit_drink(db, product_id, data):
    """Change an existing drink's sizes, milk, flavours, sugar and extras. Prices of sizes it already has are left
    alone (they are changed with Save prices); a size added now takes the price given in data['prices'], and while
    prices are showing it must have one. Returns an error text or None (the caller commits)."""
    f, err = _read_drink_fields(db, data)
    if err:
        return err
    have = {r["size_id"] for r in db.execute("SELECT size_id FROM product_sizes WHERE product_id=?", (product_id,))}
    added = [sid for sid in f["size_ids"] if sid not in have]
    if switch_is_on(db) and any(f["price_of"][sid] is None for sid in added):
        return "Prices are showing, so give each new size a price (0.00 if it is free)."
    for sid in have - set(f["size_ids"]):
        db.execute("DELETE FROM product_sizes WHERE product_id=? AND size_id=?", (product_id, sid))
    for sid in added:
        db.execute("INSERT INTO product_sizes (product_id, size_id, price_cents, is_default) VALUES (?,?,?,0)",
                   (product_id, sid, f["price_of"][sid]))
    ordered = [r["size_id"] for r in db.execute(
        "SELECT ps.size_id FROM product_sizes ps JOIN sizes s ON s.id=ps.size_id WHERE ps.product_id=? ORDER BY s.sort_order",
        (product_id,))]
    keep = db.execute("SELECT size_id FROM product_sizes WHERE product_id=? AND is_default=1", (product_id,)).fetchone()
    default = keep["size_id"] if keep and keep["size_id"] in ordered else ordered[0]      # the first size if the old default is gone
    db.execute("UPDATE product_sizes SET is_default=(size_id=?) WHERE product_id=?", (default, product_id))
    db.execute("UPDATE products SET milk_mode=?, allow_milk_amount=?, allow_sugar=?, allow_flavour=? WHERE id=?",
               (f["milk"], int(f["milk"] != "none"), int(f["sugar"]), int(f["flavour"]), product_id))
    db.execute("DELETE FROM product_extras WHERE product_id=?", (product_id,))
    for eid in f["extra_ids"]:
        db.execute("INSERT INTO product_extras (product_id, extra_id) VALUES (?,?)", (product_id, eid))
    return None


def update_drink(db, product_id, changes):
    """changes may hold name, active (bool), move ('up'/'down') and edit (a dict, see _edit_drink). Returns an error text or None."""
    row = db.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
    if not row:
        return "That drink was not found."
    if "name" in changes:
        name, err = _clean_name(changes["name"])
        if err:
            return err
        if _drink_name_taken(db, row["category_id"], name, product_id):
            return f"There is already a drink called {name}."
        db.execute("UPDATE products SET name=? WHERE id=?", (name, product_id))
    if isinstance(changes.get("edit"), dict):
        err = _edit_drink(db, product_id, changes["edit"])
        if err:
            db.rollback()
            return err
    if "active" in changes:
        if bool(changes["active"]):
            if switch_is_on(db) and db.execute(
                    "SELECT 1 FROM product_sizes WHERE product_id=? AND price_cents IS NULL", (product_id,)).fetchone():
                return "Prices are showing, so set a price for every size of this drink before bringing it back."
            db.execute("UPDATE products SET active=1 WHERE id=?", (product_id,))
        else:
            others = db.execute("SELECT COUNT(*) FROM products WHERE active=1 AND id<>?", (product_id,)).fetchone()[0]
            if row["active"] and not others:
                return "Keep at least one drink on the menu."
            db.execute("UPDATE products SET active=0 WHERE id=?", (product_id,))
    if changes.get("move") in ("up", "down"):
        ordered = [r["id"] for r in db.execute(
            "SELECT id FROM products WHERE active=1 AND category_id=? ORDER BY sort_order, id", (row["category_id"],))]
        if product_id in ordered:
            i = ordered.index(product_id)
            j = i - 1 if changes["move"] == "up" else i + 1
            if 0 <= j < len(ordered):
                ordered[i], ordered[j] = ordered[j], ordered[i]
                for pos, pid in enumerate(ordered, 1):
                    db.execute("UPDATE products SET sort_order=? WHERE id=?", (pos, pid))
    db.commit()
    return None


# ---- what an order costs --------------------------------------------------------------------------------
def cents_text(c):
    """450 -> '$4.50'."""
    return "$%d.%02d" % divmod(c, 100)


def line_price(db, product_id, size_id, milk_id, flavour_id, extra_ids, qty):
    """Price of one order line from the CURRENT price list, or None if any part has no price (so we never show
    a total that is too low). Size + milk + flavour + extras, times the quantity. The 'no flavour' default is free."""
    if not product_id or not size_id:
        return None
    row = db.execute("SELECT price_cents FROM product_sizes WHERE product_id=? AND size_id=?", (product_id, size_id)).fetchone()
    if not row or row["price_cents"] is None:
        return None
    total = row["price_cents"]
    if milk_id:
        m = db.execute("SELECT add_on_cents FROM milk_types WHERE id=?", (milk_id,)).fetchone()
        if not m or m["add_on_cents"] is None:
            return None
        total += m["add_on_cents"]
    if flavour_id:
        f = db.execute("SELECT add_on_cents, is_default FROM flavour_options WHERE id=?", (flavour_id,)).fetchone()
        if not f:
            return None
        if not f["is_default"]:
            if f["add_on_cents"] is None:
                return None
            total += f["add_on_cents"]
    for eid in extra_ids:
        e = db.execute("SELECT add_on_cents FROM extras WHERE id=?", (eid,)).fetchone()
        if not e or e["add_on_cents"] is None:
            return None
        total += e["add_on_cents"]
    return total * qty


def saved_line_price(db, item):
    """One saved order line (order_items row): the price saved when the order was placed, or, for an order placed
    before prices were showing, what it costs on today's price list."""
    if item["line_cents"] is not None:
        return item["line_cents"]
    if item["food_id"]:                                 # food: today's price for the item, times how many
        f = db.execute("SELECT price_cents FROM food_items WHERE id=?", (item["food_id"],)).fetchone()
        return f["price_cents"] * item["quantity"] if f and f["price_cents"] is not None else None
    extra_ids = [r["extra_id"] for r in db.execute("SELECT extra_id FROM order_item_extras WHERE order_item_id=?", (item["id"],))]
    if any(e is None for e in extra_ids):
        return None
    return line_price(db, item["product_id"], item["size_id"], item["milk_type_id"], item["flavour_id"], extra_ids, item["quantity"])


# ---- food (the "Food" section of the menu) ------------------------------------------------------------------
# A food item is a name, a price and an optional description. Food is for every cafe; only the PRICE is Plus.
# The price is optional (stored as NULL = not set), exactly like a drink's: a cafe sets prices when it wants to turn
# them on, and food with no price shows in "still to set" and holds the switch back. Needed at once only while prices show.
# Remove = active 0, with Bring back.
def _food_fields(db, shop_settings, data, except_id=None):
    """Check name, price and description. Returns ((name, price, desc), error text)."""
    name, err = _clean_name(data.get("name"))
    if err:
        return None, err
    try:
        price = clean_price(data.get("price_cents"))
    except ValueError as e:
        return None, str(e)
    if not plan_is_plus(shop_settings):
        price = None                                    # no prices on Starter
    elif price is None and switch_is_on(db):            # a price is only needed once prices are showing
        return None, "Prices are showing, so give the food a price (0.00 if it is free)."
    desc = " ".join(str(data.get("description") or "").split())
    if len(desc) > FOOD_DESC_MAX:
        return None, f"Keep the description to {FOOD_DESC_MAX} characters or fewer."
    if any(not ch.isprintable() for ch in desc):
        return None, "That description has characters that are not allowed."
    clash = db.execute("SELECT id, active FROM food_items WHERE name=? COLLATE NOCASE", (name,)).fetchone()
    if clash and clash["id"] != except_id:
        return None, (f"{name} is in your Removed list. Bring it back instead." if not clash["active"]
                      else f"There is already a food item called {name}.")
    return (name, price, desc), None


def add_food(db, shop_settings, data):
    """data: name, price_cents (Plus only, optional; 0 is allowed), description (optional), section_id (optional: one of
    the owner's own sections; leave it out for the built-in Food pill). Returns (new id, error text)."""
    section_id = data.get("section_id")
    if section_id is not None:
        if isinstance(section_id, bool) or not isinstance(section_id, int) or not db.execute(
                "SELECT 1 FROM menu_sections WHERE id=? AND active=1", (section_id,)).fetchone():
            return None, "That section was not found."
    f, err = _food_fields(db, shop_settings, data)
    if err:
        return None, err
    name, price, desc = f
    order = db.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM food_items").fetchone()[0]
    new_id = db.execute("INSERT INTO food_items (name, description, price_cents, sort_order, section_id) VALUES (?,?,?,?,?)",
                        (name, desc, price, order, section_id)).lastrowid
    db.commit()
    return new_id, None


def update_food(db, shop_settings, food_id, changes):
    """changes: {"active": bool} (Remove / Bring back) and/or {"edit": {name, description, price_cents}}.
    Returns an error text or None. Nothing changes if anything is wrong."""
    row = db.execute("SELECT * FROM food_items WHERE id=?", (food_id,)).fetchone()
    if not row:
        return "That food item was not found."
    if isinstance(changes.get("edit"), dict):
        e = changes["edit"]
        data = {"name": e.get("name"), "description": e.get("description"),
                "price_cents": e["price_cents"] if "price_cents" in e else row["price_cents"]}
        f, err = _food_fields(db, shop_settings, data, except_id=food_id)
        if err:
            return err
        name, price, desc = f
        if not plan_is_plus(shop_settings):
            price = row["price_cents"]                  # a Starter cafe never changes a price
        db.execute("UPDATE food_items SET name=?, description=?, price_cents=? WHERE id=?", (name, desc, price, food_id))
    if "active" in changes:
        if bool(changes["active"]) and switch_is_on(db) and db.execute(
                "SELECT 1 FROM food_items WHERE id=? AND price_cents IS NULL", (food_id,)).fetchone():
            return "Prices are showing, so set a price for this food before bringing it back."
        db.execute("UPDATE food_items SET active=? WHERE id=?", (1 if bool(changes["active"]) else 0, food_id))
    db.commit()
    return None


# ---- sections: extra pills the owner adds beside Food (for example "Cakes" or "Lunch") -----------------------
# A section is just a name. Its items are food items with that section_id, so they order, save as favourites and
# show in the reports exactly like food. On the customer's Place Order page the pill is greyed out while it is empty.
# Remove = active 0 (its items stay and come back with it).
def _section_name(db, raw, except_id=None):
    name = " ".join(str(raw or "").split())
    if not name:
        return None, "Give the section a name."
    if len(name) > SECTION_NAME_MAX:
        return None, f"Keep the name to {SECTION_NAME_MAX} characters or fewer."
    if any(not ch.isprintable() for ch in name):
        return None, "That name has characters that are not allowed."
    if name.lower() in RESERVED_SECTION_NAMES:
        return None, f"{name} is already on the menu. Choose another name."
    clash = db.execute("SELECT id, active FROM menu_sections WHERE name=? COLLATE NOCASE", (name,)).fetchone()
    if clash and clash["id"] != except_id:
        return None, (f"{name} is in your Removed sections. Bring it back instead." if not clash["active"]
                      else f"There is already a section called {name}.")
    return name, None


def _active_sections(db):
    return db.execute("SELECT COUNT(*) FROM menu_sections WHERE active=1").fetchone()[0]


def add_section(db, data):
    """data: name. Returns (new id, error text)."""
    name, err = _section_name(db, data.get("name"))
    if err:
        return None, err
    if _active_sections(db) >= MAX_SECTIONS:
        return None, f"You can have up to {MAX_SECTIONS} extra sections. Remove one first."
    order = db.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM menu_sections").fetchone()[0]
    new_id = db.execute("INSERT INTO menu_sections (name, sort_order) VALUES (?,?)", (name, order)).lastrowid
    db.commit()
    return new_id, None


def update_section(db, section_id, changes):
    """changes: {"name": str} (rename) and/or {"active": bool} (Remove / Bring back). Returns an error text or None."""
    row = db.execute("SELECT * FROM menu_sections WHERE id=?", (section_id,)).fetchone()
    if not row:
        return "That section was not found."
    if "name" in changes:
        name, err = _section_name(db, changes["name"], except_id=section_id)
        if err:
            return err
    if "active" in changes and bool(changes["active"]) and not row["active"]:
        if _active_sections(db) >= MAX_SECTIONS:
            return f"You can have up to {MAX_SECTIONS} extra sections. Remove one first."
        if switch_is_on(db) and db.execute("SELECT 1 FROM food_items WHERE section_id=? AND active=1 AND price_cents IS NULL",
                                          (section_id,)).fetchone():
            return "Prices are showing, and some items in this section have no price. Turn prices off, or set them first."
    if "name" in changes:
        db.execute("UPDATE menu_sections SET name=? WHERE id=?", (name, section_id))
    if "active" in changes:
        db.execute("UPDATE menu_sections SET active=? WHERE id=?", (1 if bool(changes["active"]) else 0, section_id))
    db.commit()
    return None


def delete_section(db, section_id):
    """Delete a section for good. Only an empty one (no items, not even removed ones) can go, so nothing an order or a
    favourite points at is ever lost; one with items is removed (hidden) instead. Returns an error text or None."""
    if not db.execute("SELECT 1 FROM menu_sections WHERE id=?", (section_id,)).fetchone():
        return "That section was not found."
    if db.execute("SELECT 1 FROM food_items WHERE section_id=?", (section_id,)).fetchone():
        return "This section still has items. Remove them first, or use Remove section to hide it."
    db.execute("DELETE FROM menu_sections WHERE id=?", (section_id,))
    db.commit()
    return None
