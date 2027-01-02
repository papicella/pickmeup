"""Menu data model: products, sizes, milk options, extras, and order lines.

Design (everything the Place Order page needs is data, not code):

  categories ──< products ──< product_sizes >── sizes          (S / M / L / Regular)
                    │  milk_mode: none | optional | required
                    │  allow_milk_amount: show the milk amount dropdown
                    └──< product_extras >── extras             (toggles, e.g. Extra hot)
  milk_types    all active milks, offered on any product with milk_mode != 'none'
  milk_amounts  Standard / 1/2 / 3/4 / Full cup of milk
  flavour_options None (default) / Vanilla / Hazelnut / Caramel; products.allow_flavour per drink
  sugar_options No sugar (default) / 1/2 / 1 / 2 ... 6 sugars; products.allow_sugar turns it on per drink

  orders ──< order_items ──< order_item_extras
  Order lines store both ids and a snapshot of the names, so an old order
  still reads correctly if the menu is edited later.

Prices are nullable cents (no payment at this stage) so they can be added later.
"""

import json
import sqlite3

MENU_SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    sort_order INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    milk_mode TEXT NOT NULL DEFAULT 'none'
        CHECK (milk_mode IN ('none', 'optional', 'required')),
    allow_milk_amount INTEGER NOT NULL DEFAULT 0,
    allow_sugar INTEGER NOT NULL DEFAULT 1,
    allow_flavour INTEGER NOT NULL DEFAULT 1,
    sort_order INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    UNIQUE (category_id, name)
);
CREATE TABLE IF NOT EXISTS food_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    price_cents INTEGER,                  -- NULL = not set (every cafe can add food; only Plus sets prices); 0 = free
    sort_order INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    section_id INTEGER REFERENCES menu_sections(id)   -- NULL = the built-in Food pill
);
-- Extra menu sections the owner adds (a pill of their own beside Food, e.g. "Cakes"). Their items live in food_items
-- with section_id set; NULL section_id is the built-in Food pill. Remove = active 0.
CREATE TABLE IF NOT EXISTS menu_sections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS sizes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS product_sizes (
    product_id INTEGER NOT NULL REFERENCES products(id),
    size_id INTEGER NOT NULL REFERENCES sizes(id),
    price_cents INTEGER,
    is_default INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (product_id, size_id)
);
CREATE TABLE IF NOT EXISTS milk_types (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    surcharge_cents INTEGER NOT NULL DEFAULT 0,
    add_on_cents INTEGER,                 -- the price this adds (NULL = not set yet; 0 = free)
    is_default INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS milk_amounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    is_default INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS sugar_options (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    is_default INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS flavour_options (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    add_on_cents INTEGER,                 -- the price this adds (NULL = not set yet; 0 = free)
    is_default INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS menu_migrations (
    name TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS extras (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    surcharge_cents INTEGER NOT NULL DEFAULT 0,
    add_on_cents INTEGER,                 -- the price this adds (NULL = not set yet; 0 = free)
    sort_order INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS product_extras (
    product_id INTEGER NOT NULL REFERENCES products(id),
    extra_id INTEGER NOT NULL REFERENCES extras(id),
    PRIMARY KEY (product_id, extra_id)
);
CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER REFERENCES products(id),
    product_name TEXT NOT NULL,
    size_id INTEGER REFERENCES sizes(id),
    size_name TEXT,
    milk_type_id INTEGER REFERENCES milk_types(id),
    milk_type_name TEXT,
    milk_amount_id INTEGER REFERENCES milk_amounts(id),
    milk_amount_name TEXT,
    sugar_id INTEGER REFERENCES sugar_options(id),
    sugar_name TEXT,
    flavour_id INTEGER REFERENCES flavour_options(id),
    flavour_name TEXT,
    quantity INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS order_item_extras (
    order_item_id INTEGER NOT NULL REFERENCES order_items(id),
    extra_id INTEGER REFERENCES extras(id),
    extra_name TEXT NOT NULL
);
"""

SIZES = [("S", "Small"), ("M", "Medium"), ("L", "Large"), ("R", "Regular")]
MILK_TYPES = ["Cow's Milk (Full)", "Cow's Milk (Low Fat)", "Almond milk",
              "Soy milk", "Oat milk", "Lactose free milk"]
MILK_AMOUNTS = ["Standard", "1/2 milk", "3/4 milk", "Full cup of milk"]
EXTRAS = ["Extra hot"]
FLAVOURS = ["None", "Vanilla", "Hazelnut", "Caramel"]
SUGARS = ["No sugar", "1/2 sugar", "1 sugar", "2 sugars", "3 sugars", "4 sugars", "5 sugars", "6 sugars"]

# name, milk_mode, allow_milk_amount, size codes, extras
# Sizes/milk rules below are starting assumptions: edit here (or the tables).
SML, REG = ["S", "M", "L"], ["R"]
PRODUCTS = [
    ("Latte",            "required", 1, SML, EXTRAS),
    ("Cappuccino",       "required", 1, SML, EXTRAS),
    ("Flat White",       "required", 1, SML, EXTRAS),
    ("Iced Mocha",       "required", 1, SML, []),
    ("Macchiato",        "optional", 0, REG, EXTRAS),
    ("Hot Chocolate",    "required", 1, SML, EXTRAS),
    ("Chai Latte",       "required", 1, SML, EXTRAS),
    ("Short black",      "none",     0, REG, EXTRAS),
    ("Long black",       "none",     0, SML, EXTRAS),
    ("Double espresso",  "none",     0, REG, EXTRAS),
    ("Magic",            "required", 0, REG, EXTRAS),
    ("Long macchiato",   "optional", 0, REG, EXTRAS),
    ("Short macchiato",  "optional", 0, REG, EXTRAS),
]


def migrate_menu(db):
    """Bring an existing database up to date (safe to run every start)."""
    def cols(table):
        return {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
    if "allow_sugar" not in cols("products"):       # every existing drink offers sugar
        db.execute("ALTER TABLE products ADD COLUMN allow_sugar INTEGER NOT NULL DEFAULT 1")
    if "sugar_id" not in cols("order_items"):
        db.execute("ALTER TABLE order_items ADD COLUMN sugar_id INTEGER REFERENCES sugar_options(id)")
    if "sugar_name" not in cols("order_items"):
        db.execute("ALTER TABLE order_items ADD COLUMN sugar_name TEXT")
    if "allow_flavour" not in cols("products"):     # every existing drink offers flavours
        db.execute("ALTER TABLE products ADD COLUMN allow_flavour INTEGER NOT NULL DEFAULT 1")
    if "flavour_id" not in cols("order_items"):
        db.execute("ALTER TABLE order_items ADD COLUMN flavour_id INTEGER REFERENCES flavour_options(id)")
    if "flavour_name" not in cols("order_items"):
        db.execute("ALTER TABLE order_items ADD COLUMN flavour_name TEXT")
    for table in ("milk_types", "flavour_options", "extras"):     # add-on prices; NULL = not set (so prices stay OFF)
        if "add_on_cents" not in cols(table):
            db.execute(f"ALTER TABLE {table} ADD COLUMN add_on_cents INTEGER")
    if not db.execute("SELECT COUNT(*) FROM flavour_options").fetchone()[0]:
        for i, name in enumerate(FLAVOURS, 1):
            db.execute("INSERT INTO flavour_options (name, is_default, sort_order) VALUES (?,?,?)",
                       (name, int(i == 1), i))
    if not db.execute("SELECT COUNT(*) FROM sugar_options").fetchone()[0]:
        for i, name in enumerate(SUGARS, 1):
            db.execute("INSERT INTO sugar_options (name, is_default, sort_order) VALUES (?,?,?)",
                       (name, int(i == 1), i))


def food_price_optional(db):
    """Food prices are optional (a Starter cafe has none). The first version of the table said NOT NULL, so rebuild it
    without that. SQLite can't drop a NOT NULL in place; foreign keys are off here, so order lines keep pointing at it."""
    col = next((r for r in db.execute("PRAGMA table_info(food_items)") if r[1] == "price_cents"), None)
    if col is None or not col[3]:                       # already optional
        return
    db.executescript("""
        CREATE TABLE food_items_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            price_cents INTEGER,
            sort_order INTEGER NOT NULL DEFAULT 0,
            active INTEGER NOT NULL DEFAULT 1
        );
        INSERT INTO food_items_new (id, name, description, price_cents, sort_order, active)
            SELECT id, name, description, price_cents, sort_order, active FROM food_items;
        DROP TABLE food_items;
        ALTER TABLE food_items_new RENAME TO food_items;
    """)


def add_sections(db):
    """Older databases: give food_items a section_id (NULL = the built-in Food pill). Safe to run every start."""
    if "section_id" not in {r[1] for r in db.execute("PRAGMA table_info(food_items)")}:
        db.execute("ALTER TABLE food_items ADD COLUMN section_id INTEGER REFERENCES menu_sections(id)")


def seed_menu(db):
    """Load the starting menu once; later edits to the tables are never overwritten."""
    if db.execute("SELECT COUNT(*) FROM products").fetchone()[0]:
        return
    db.execute("INSERT OR IGNORE INTO categories (name, sort_order) VALUES ('Espresso & Coffee', 1)")
    cat = db.execute("SELECT id FROM categories WHERE name='Espresso & Coffee'").fetchone()[0]
    for i, (code, name) in enumerate(SIZES, 1):
        db.execute("INSERT OR IGNORE INTO sizes (code, name, sort_order) VALUES (?,?,?)", (code, name, i))
    for i, name in enumerate(MILK_TYPES, 1):
        db.execute("INSERT OR IGNORE INTO milk_types (name, is_default, sort_order) VALUES (?,?,?)",
                   (name, int(i == 1), i))
    for i, name in enumerate(MILK_AMOUNTS, 1):
        db.execute("INSERT OR IGNORE INTO milk_amounts (name, is_default, sort_order) VALUES (?,?,?)",
                   (name, int(i == 1), i))
    for i, name in enumerate(EXTRAS, 1):
        db.execute("INSERT OR IGNORE INTO extras (name, sort_order) VALUES (?,?)", (name, i))
    size_id = {c: r[0] for c, r in ((c, db.execute("SELECT id FROM sizes WHERE code=?", (c,)).fetchone())
                                    for c, _ in SIZES)}
    extra_id = {n: db.execute("SELECT id FROM extras WHERE name=?", (n,)).fetchone()[0] for n in EXTRAS}
    for i, (name, mode, amt, sizes, extras) in enumerate(PRODUCTS, 1):
        pid = db.execute(
            "INSERT INTO products (category_id, name, milk_mode, allow_milk_amount, sort_order)"
            " VALUES (?,?,?,?,?)", (cat, name, mode, amt, i)).lastrowid
        for j, code in enumerate(sizes):
            db.execute("INSERT INTO product_sizes (product_id, size_id, is_default) VALUES (?,?,?)",
                       (pid, size_id[code], int(j == 0)))  # first size (Small) is the default
        for e in extras:
            db.execute("INSERT INTO product_extras (product_id, extra_id) VALUES (?,?)", (pid, extra_id[e]))


# Iced drinks added after launch: name, milk_mode, allow_milk_amount, allow_flavour.
# Set up like Iced Mocha: S/M/L, milk required, no "Extra hot". "Iced Mocha" already exists.
ICED_DRINKS = [
    ("Iced Coffee",       "required", 1, 1),
    ("Iced Chocolate",    "required", 1, 1),
    ("Iced Chai",         "required", 1, 1),
    ("Iced Chai Vanilla", "required", 1, 0),   # vanilla is part of the drink
    ("Iced Dirty Chai",   "required", 1, 1),
    ("Iced Matcha",       "required", 1, 1),
]


def add_iced_drinks(db):
    """Add the iced drinks once. Recorded in menu_migrations, so if a drink is later
    removed or renamed it is not added back on the next start."""
    if db.execute("SELECT 1 FROM menu_migrations WHERE name='iced-drinks-v1'").fetchone():
        return
    cat = db.execute("SELECT id FROM categories WHERE name='Espresso & Coffee'").fetchone()
    if not cat:
        return
    cat = cat[0]
    sizes = {c: db.execute("SELECT id FROM sizes WHERE code=?", (c,)).fetchone()[0] for c in ("S", "M", "L")}
    order = db.execute("SELECT COALESCE(MAX(sort_order), 0) FROM products WHERE category_id=?", (cat,)).fetchone()[0]
    for name, mode, amt, flavour in ICED_DRINKS:
        if db.execute("SELECT 1 FROM products WHERE category_id=? AND name=? COLLATE NOCASE", (cat, name)).fetchone():
            continue
        order += 1
        pid = db.execute(
            "INSERT INTO products (category_id, name, milk_mode, allow_milk_amount, allow_flavour, sort_order)"
            " VALUES (?,?,?,?,?,?)", (cat, name, mode, amt, flavour, order)).lastrowid
        for code in ("S", "M", "L"):
            db.execute("INSERT INTO product_sizes (product_id, size_id, is_default) VALUES (?,?,?)",
                       (pid, sizes[code], int(code == "S")))
    db.execute("INSERT INTO menu_migrations (name) VALUES ('iced-drinks-v1')")


# "Extra shot" toggle (off by default) for every drink that has espresso in it.
# Left off: Hot Chocolate, Chai Latte, Iced Chocolate, Iced Chai, Iced Chai Vanilla, Iced Matcha.
EXTRA_SHOT_DRINKS = [
    "Latte", "Cappuccino", "Flat White", "Iced Mocha", "Macchiato", "Short black", "Long black",
    "Double espresso", "Magic", "Long macchiato", "Short macchiato", "Iced Coffee", "Iced Dirty Chai",
]


def add_extra_shot(db):
    """Add the Extra shot extra once. Recorded in menu_migrations, so removing it from a
    drink later is not undone on the next start."""
    if db.execute("SELECT 1 FROM menu_migrations WHERE name='extra-shot-v1'").fetchone():
        return
    order = db.execute("SELECT COALESCE(MAX(sort_order), 0) FROM extras").fetchone()[0]
    db.execute("INSERT OR IGNORE INTO extras (name, sort_order) VALUES ('Extra shot', ?)", (order + 1,))
    extra = db.execute("SELECT id FROM extras WHERE name='Extra shot'").fetchone()[0]
    for name in EXTRA_SHOT_DRINKS:
        row = db.execute("SELECT id FROM products WHERE name=? COLLATE NOCASE", (name,)).fetchone()
        if row:
            db.execute("INSERT OR IGNORE INTO product_extras (product_id, extra_id) VALUES (?,?)", (row[0], extra))
    db.execute("INSERT INTO menu_migrations (name) VALUES ('extra-shot-v1')")


# "Weak" toggle (off by default), shown under Extra hot and Extra shot, on the coffee drinks.
WEAK_DRINKS = EXTRA_SHOT_DRINKS


def add_weak(db):
    """Add the Weak extra once. Applies itself to any database (local, or the live one restored
    from the bucket) the first time the new version starts, and is recorded in menu_migrations so
    it is never repeated and a later removal from a drink is not undone."""
    if db.execute("SELECT 1 FROM menu_migrations WHERE name='weak-v1'").fetchone():
        return
    order = db.execute("SELECT COALESCE(MAX(sort_order), 0) FROM extras").fetchone()[0]
    db.execute("INSERT OR IGNORE INTO extras (name, sort_order) VALUES ('Weak', ?)", (order + 1,))
    extra = db.execute("SELECT id FROM extras WHERE name='Weak'").fetchone()[0]
    for name in WEAK_DRINKS:
        row = db.execute("SELECT id FROM products WHERE name=? COLLATE NOCASE", (name,)).fetchone()
        if row:
            db.execute("INSERT OR IGNORE INTO product_extras (product_id, extra_id) VALUES (?,?)", (row[0], extra))
    db.execute("INSERT INTO menu_migrations (name) VALUES ('weak-v1')")


def set_default_size_small(db):
    """Small is the preselected size on every S/M/L drink (it used to be Medium).
    Applied once, so a different default chosen later is not overwritten."""
    if db.execute("SELECT 1 FROM menu_migrations WHERE name='default-size-small-v1'").fetchone():
        return
    for (pid,) in db.execute("SELECT product_id FROM product_sizes GROUP BY product_id HAVING COUNT(*) = 3").fetchall():
        db.execute("UPDATE product_sizes SET is_default = (size_id = (SELECT id FROM sizes WHERE code='S')) "
                   "WHERE product_id=?", (pid,))
    db.execute("INSERT INTO menu_migrations (name) VALUES ('default-size-small-v1')")


def fix_magic_spelling(db):
    """The drink was seeded as "Majic"; rename it to "Magic" (menu and past orders). Applied once."""
    if db.execute("SELECT 1 FROM menu_migrations WHERE name='magic-spelling-v1'").fetchone():
        return
    if not db.execute("SELECT 1 FROM products WHERE name='Magic'").fetchone():
        db.execute("UPDATE products SET name='Magic' WHERE name='Majic'")
    db.execute("UPDATE order_items SET product_name='Magic' WHERE product_name='Majic'")
    db.execute("INSERT INTO menu_migrations (name) VALUES ('magic-spelling-v1')")


def add_piccolo(db):
    """Add the Piccolo once (a small milk coffee, Regular size only, set up like Magic: milk required,
    no milk amount, with Extra hot / Extra shot / Weak). Recorded in menu_migrations, so if it is
    later removed or edited in the tables it is not added back or reset on the next start."""
    if db.execute("SELECT 1 FROM menu_migrations WHERE name='piccolo-v1'").fetchone():
        return
    cat = db.execute("SELECT id FROM categories WHERE name='Espresso & Coffee'").fetchone()
    if not cat:
        return
    cat = cat[0]
    if not db.execute("SELECT 1 FROM products WHERE category_id=? AND name='Piccolo' COLLATE NOCASE", (cat,)).fetchone():
        order = db.execute("SELECT COALESCE(MAX(sort_order), 0) FROM products WHERE category_id=?", (cat,)).fetchone()[0]
        pid = db.execute(
            "INSERT INTO products (category_id, name, milk_mode, allow_milk_amount, sort_order)"
            " VALUES (?,?,?,?,?)", (cat, "Piccolo", "required", 0, order + 1)).lastrowid
        size = db.execute("SELECT id FROM sizes WHERE code='R'").fetchone()[0]
        db.execute("INSERT INTO product_sizes (product_id, size_id, is_default) VALUES (?,?,1)", (pid, size))
        for name in ("Extra hot", "Extra shot", "Weak"):
            e = db.execute("SELECT id FROM extras WHERE name=?", (name,)).fetchone()
            if e:
                db.execute("INSERT OR IGNORE INTO product_extras (product_id, extra_id) VALUES (?,?)", (pid, e[0]))
    db.execute("INSERT INTO menu_migrations (name) VALUES ('piccolo-v1')")


def iced_medium_large_only(db):
    """Iced drinks come in Medium and Large only (no Small); Medium is the preselected size.
    Applied once, so a size added back later from the tables is not removed again. Past orders keep
    their size name; a saved favourite that used Small can no longer be re-ordered."""
    if db.execute("SELECT 1 FROM menu_migrations WHERE name='iced-medium-large-v1'").fetchone():
        return
    small = db.execute("SELECT id FROM sizes WHERE code='S'").fetchone()
    medium = db.execute("SELECT id FROM sizes WHERE code='M'").fetchone()
    if small and medium:
        for (pid,) in db.execute("SELECT id FROM products WHERE name LIKE 'Iced %'").fetchall():
            if not db.execute("SELECT 1 FROM product_sizes WHERE product_id=? AND size_id=?", (pid, medium[0])).fetchone():
                continue                      # no Medium to fall back on: leave this drink alone
            db.execute("DELETE FROM product_sizes WHERE product_id=? AND size_id=?", (pid, small[0]))
            db.execute("UPDATE product_sizes SET is_default = (size_id=?) WHERE product_id=?", (medium[0], pid))
    db.execute("INSERT INTO menu_migrations (name) VALUES ('iced-medium-large-v1')")


def pill_order(db):
    """The order of the pills on the order page, as keys: 'coffee', 'food' and 's<id>' for each of the owner's active
    sections. It starts as coffee, food, then the sections; the owner's saved order is applied on top, and anything
    new (or missing from the saved list) goes to the end, so a pill can never disappear."""
    base = ["coffee", "food"] + [f"s{r['id']}" for r in
                                 db.execute("SELECT id FROM menu_sections WHERE active=1 ORDER BY sort_order, id")]
    try:
        row = db.execute("SELECT value FROM settings WHERE key='pill_order'").fetchone()
        saved = json.loads(row["value"]) if row else []
    except (TypeError, ValueError, sqlite3.OperationalError):       # damaged value, or a database with no settings table yet
        saved = []
    if not isinstance(saved, list):
        saved = []
    out = []
    for k in saved:
        if k in base and k not in out:
            out.append(k)
    return out + [k for k in base if k not in out]


def move_pill(db, key, direction):
    """Swap one pill with its neighbour ('left' or 'right'). Returns an error text or None."""
    order = pill_order(db)
    if key not in order:
        return "That button was not found."
    if direction not in ("left", "right"):
        return "Choose left or right."
    i = order.index(key)
    j = i - 1 if direction == "left" else i + 1
    if 0 <= j < len(order):
        order[i], order[j] = order[j], order[i]
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('pill_order', ?)", (json.dumps(order),))
        db.commit()
    return None


def get_menu(db, prices=False, sold_out=frozenset(), photos=None):
    """Everything the Place Order page needs, as plain JSON-able data.
    Prices are left OUT unless prices=True (the shop switched them on AND has the Plus plan), so with
    prices off nothing price-related ever reaches a customer's phone.
    photos is {("drink"|"food", id): version} for items the owner has put a picture on (Plus only; the caller passes
    nothing otherwise). Such an item carries a "photo" version; the picture itself is fetched separately."""
    rows = lambda q, *a: [dict(r) for r in db.execute(q, a).fetchall()]
    add_on = ", add_on_cents" if prices else ""
    menu = {
        "milk_types": rows(f"SELECT id, name, is_default{add_on} FROM milk_types "
                           "WHERE active=1 ORDER BY sort_order"),
        "milk_amounts": rows("SELECT id, name, is_default FROM milk_amounts "
                             "WHERE active=1 ORDER BY sort_order"),
        "sugars": rows("SELECT id, name, is_default FROM sugar_options WHERE active=1 ORDER BY sort_order"),
        "flavours": rows(f"SELECT id, name, is_default{add_on} FROM flavour_options WHERE active=1 ORDER BY sort_order"),
        "categories": [],
        # food is shown on its own pill; its price is sent only when prices are showing, like every other price
        "food": rows("SELECT id, name, description" + (", price_cents" if prices else "") +
                     " FROM food_items WHERE active=1 AND section_id IS NULL ORDER BY sort_order, id"),
        # the owner's own sections: each is a pill, greyed out on the page while its items list is empty
        "sections": [],
        "prices_on": bool(prices),
        "pill_order": pill_order(db),
    }
    photos = photos or {}
    flag = lambda items, kind: [dict(i, **({"sold_out": True} if (kind, i["id"]) in sold_out else {}),
                                    **({"photo": photos[(kind, i["id"])]} if (kind, i["id"]) in photos else {})) for i in items]   # only sold-out items carry the flag, only items with a picture carry "photo"
    for sec in rows("SELECT id, name FROM menu_sections WHERE active=1 ORDER BY sort_order, id"):
        sec["items"] = rows("SELECT id, name, description" + (", price_cents" if prices else "") +
                            " FROM food_items WHERE active=1 AND section_id=? ORDER BY sort_order, id", sec["id"])
        sec["items"] = flag(sec["items"], "food")
        menu["sections"].append(sec)
    for c in rows("SELECT id, name FROM categories WHERE active=1 ORDER BY sort_order"):
        c["products"] = rows("SELECT id, name, description, milk_mode, allow_milk_amount, allow_sugar, allow_flavour "
                             "FROM products WHERE category_id=? AND active=1 ORDER BY sort_order", c["id"])
        for p in c["products"]:
            p["sizes"] = rows("SELECT s.id, s.code, s.name, ps.is_default" + (", ps.price_cents" if prices else "") + " "
                              "FROM product_sizes ps JOIN sizes s ON s.id=ps.size_id "
                              "WHERE ps.product_id=? ORDER BY s.sort_order", p["id"])
            p["extras"] = rows(f"SELECT e.id, e.name{', e.add_on_cents' if prices else ''} FROM product_extras pe "
                               "JOIN extras e ON e.id=pe.extra_id WHERE pe.product_id=? AND e.active=1 "
                               "ORDER BY e.sort_order", p["id"])
        c["products"] = flag(c["products"], "drink")
        menu["categories"].append(c)
    menu["food"] = flag(menu["food"], "food")
    return menu
