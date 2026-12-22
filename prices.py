"""Menu prices: the rules behind the admin Prices tab.

* Prices are a Plus feature and are OFF by default. They show to anyone only when BOTH the shop has the
  Plus plan AND the owner has switched them on (settings key 'prices_enabled' = '1').
* The switch cannot be turned on until every price is set. A price of 0 counts as set (e.g. regular
  milk is free); "not set" is NULL.
* Editing the lists (milks, flavours, extras) is for every cafe. Only the PRICES are Plus.

Prices are whole cents, GST-inclusive. All checks live here and in the routes; the page is only a view.
"""

MAX_CENTS = 100_000            # $1,000: far above any drink, so a typo like 40000 for $4 is refused
NAME_MAX = 40

# URL word -> (table, singular label). Only these three lists can be edited from the Prices tab.
KINDS = {"milks": ("milk_types", "milk"), "flavours": ("flavour_options", "flavour"), "extras": ("extras", "extra")}


def plan_is_plus(shop_settings):
    return str(shop_settings.get("plan", "standard")).lower() == "plus"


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
        "SELECT p.id AS product_id, p.name AS product, s.id AS size_id, s.name AS size, ps.price_cents "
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
    return out


def snapshot(db, shop_settings):
    """Everything the Prices tab needs in one go."""
    drinks = {}
    for r in _drink_rows(db):
        d = drinks.setdefault(r["product_id"], {"id": r["product_id"], "name": r["product"], "sizes": []})
        d["sizes"].append({"size_id": r["size_id"], "name": r["size"], "price_cents": r["price_cents"]})
    lists = {}
    for kind, (table, _label) in KINDS.items():
        lists[kind] = [dict(r) for r in _option_rows(db, table)]
    return {"plus": plan_is_plus(shop_settings), "enabled": prices_visible(db, shop_settings),
            "missing": missing_prices(db), "drinks": list(drinks.values()), **lists}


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
    extra_ids = [r["extra_id"] for r in db.execute("SELECT extra_id FROM order_item_extras WHERE order_item_id=?", (item["id"],))]
    if any(e is None for e in extra_ids):
        return None
    return line_price(db, item["product_id"], item["size_id"], item["milk_type_id"], item["flavour_id"], extra_ids, item["quantity"])
