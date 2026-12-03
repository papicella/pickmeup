"""Menu data model: products, sizes, milk options, extras, and order lines.

Design (everything the Place Order page needs is data, not code):

  categories ──< products ──< product_sizes >── sizes          (S / M / L / Regular)
                    │  milk_mode: none | optional | required
                    │  allow_milk_amount: show the milk amount dropdown
                    └──< product_extras >── extras             (toggles, e.g. Extra hot)
  milk_types    all active milks, offered on any product with milk_mode != 'none'
  milk_amounts  Standard / 1/2 / 3/4 / Full cup of milk

  orders ──< order_items ──< order_item_extras
  Order lines store both ids and a snapshot of the names, so an old order
  still reads correctly if the menu is edited later.

Prices are nullable cents (no payment at this stage) so they can be added later.
"""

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
    sort_order INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    UNIQUE (category_id, name)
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
CREATE TABLE IF NOT EXISTS extras (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    surcharge_cents INTEGER NOT NULL DEFAULT 0,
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
    ("Majic",            "required", 0, REG, EXTRAS),
    ("Long macchiato",   "optional", 0, REG, EXTRAS),
    ("Short macchiato",  "optional", 0, REG, EXTRAS),
]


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
                       (pid, size_id[code], int(j == (1 if len(sizes) == 3 else 0))))  # Medium default
        for e in extras:
            db.execute("INSERT INTO product_extras (product_id, extra_id) VALUES (?,?)", (pid, extra_id[e]))


def get_menu(db):
    """Everything the Place Order page needs, as plain JSON-able data."""
    rows = lambda q, *a: [dict(r) for r in db.execute(q, a).fetchall()]
    menu = {
        "milk_types": rows("SELECT id, name, surcharge_cents, is_default FROM milk_types "
                           "WHERE active=1 ORDER BY sort_order"),
        "milk_amounts": rows("SELECT id, name, is_default FROM milk_amounts "
                             "WHERE active=1 ORDER BY sort_order"),
        "categories": [],
    }
    for c in rows("SELECT id, name FROM categories WHERE active=1 ORDER BY sort_order"):
        c["products"] = rows("SELECT id, name, description, milk_mode, allow_milk_amount "
                             "FROM products WHERE category_id=? AND active=1 ORDER BY sort_order", c["id"])
        for p in c["products"]:
            p["sizes"] = rows("SELECT s.id, s.code, s.name, ps.price_cents, ps.is_default "
                              "FROM product_sizes ps JOIN sizes s ON s.id=ps.size_id "
                              "WHERE ps.product_id=? ORDER BY s.sort_order", p["id"])
            p["extras"] = rows("SELECT e.id, e.name, e.surcharge_cents FROM product_extras pe "
                               "JOIN extras e ON e.id=pe.extra_id WHERE pe.product_id=? AND e.active=1 "
                               "ORDER BY e.sort_order", p["id"])
        menu["categories"].append(c)
    return menu
