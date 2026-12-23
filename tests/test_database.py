"""The database set-up: safe to run repeatedly, upgrades older databases, keeps what orders need."""
import sqlite3

import app as appmod


def test_init_db_can_run_again_without_harm(db):
    before = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    appmod.init_db()
    appmod.init_db()
    assert db.execute("SELECT COUNT(*) FROM products").fetchone()[0] == before


def test_expected_tables_and_columns_exist(db):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for t in ("users", "orders", "order_items", "order_item_extras", "favorites", "suggestions", "settings",
              "push_subscriptions", "login_failures", "products", "sizes", "product_sizes", "extras", "menu_migrations"):
        assert t in tables
    cols = {r[1] for r in db.execute("PRAGMA table_info(users)")}
    assert {"alerts_enabled", "must_change_password", "pw_version", "reminder_on", "ready_push_on"} <= cols
    ocols = {r[1] for r in db.execute("PRAGMA table_info(orders)")}
    assert {"completed_at", "completed_by", "customer_seen", "comments"} <= ocols


def test_an_older_database_is_upgraded_on_start(tmp_path, monkeypatch):
    """A database made before newer columns existed gets them added, and keeps its rows."""
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript("""
        CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL, name TEXT NOT NULL, mobile TEXT NOT NULL, is_admin INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE orders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, items TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'new', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        INSERT INTO users (username, password_hash, name, mobile) VALUES ('legacy', 'x', 'Legacy', '0412 345 678');
        INSERT INTO orders (user_id, items, status) VALUES (1, '1 x Latte', 'done');
    """)
    old.commit()
    old.close()
    monkeypatch.setattr(appmod, "DB_PATH", str(path))
    appmod.init_db()
    new = sqlite3.connect(path)
    cols = {r[1] for r in new.execute("PRAGMA table_info(users)")}
    assert {"alerts_enabled", "pw_version", "must_change_password"} <= cols
    assert new.execute("SELECT username FROM users").fetchone()[0] == "legacy"
    assert new.execute("SELECT customer_seen FROM orders").fetchone()[0] == 1     # old completed orders are not re-announced
    new.close()


def test_order_keeps_names_even_if_the_menu_changes(customer, menu, db):
    from conftest import place
    c, _ = customer
    oid = place(c, menu, "Latte").get_json()["order_id"]
    db.execute("UPDATE products SET name='Renamed latte' WHERE name='Latte'")
    db.commit()
    try:
        rows = c.get("/api/my-orders").get_json()["orders"]
        assert rows[0]["id"] == oid and rows[0]["items"][0]["name"] == "Latte"
    finally:
        db.execute("UPDATE products SET name='Latte' WHERE name='Renamed latte'")
        db.commit()


def test_sql_uses_the_throwaway_database():
    assert "prego-tests-" in appmod.DB_PATH


def test_build_order_lines_defaults(customer, menu, db):
    from conftest import drink
    lines, err = appmod.build_order_lines(db, [drink(menu, "Latte")])
    assert err is None and len(lines) == 1
    l = lines[0]
    assert l["p"]["name"] == "Latte" and l["qty"] == 1
    assert l["sugar"]["is_default"] and l["flavour"]["is_default"]       # nothing chosen = the defaults
    assert appmod.describe_line(l).startswith("1 x Latte (")


def test_menu_json_matches_what_the_order_check_accepts(customer, menu, db):
    """Every drink offered on the menu can actually be ordered with its default choices."""
    from conftest import drink
    for cat in menu["categories"]:
        for p in cat["products"]:
            lines, err = appmod.build_order_lines(db, [drink(menu, p["name"])])
            assert err is None, f"{p['name']}: {err}"


def test_every_python_module_the_app_imports_is_copied_into_the_container():
    """A new module that the Dockerfile does not copy would crash the deployed app on start."""
    import os
    import re
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    source = open(os.path.join(root, "app.py"), encoding="utf-8").read()
    local = {m for m in re.findall(r"^import (\w+)$", source, re.M) if os.path.isfile(os.path.join(root, m + ".py"))}
    local.add("app")
    copied = set()
    for line in open(os.path.join(root, "Dockerfile"), encoding="utf-8"):
        if line.startswith("COPY ") and ".py" in line:
            copied |= {w[:-3] for w in line.split()[1:-1] if w.endswith(".py")}
    assert local <= copied, f"not copied by the Dockerfile: {sorted(local - copied)}"


def test_deploy_script_checks_the_database_before_and_after():
    """deploy.sh must note the live counts before the build and verify them after it, and the check script must be valid."""
    import os
    import subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    deploy = open(os.path.join(root, "deploy", "deploy.sh"), encoding="utf-8").read()
    assert deploy.index('check-db.sh "$SHOP" before') < deploy.index("g run deploy")
    assert deploy.index('g run deploy') < deploy.index('check-db.sh "$SHOP" after')
    assert deploy.index('deploy/backup-db.sh "$SHOP"') < deploy.index('check-db.sh "$SHOP" before')        # backup first, then note the counts
    check = os.path.join(root, "deploy", "check-db.sh")
    assert os.access(check, os.X_OK)
    assert subprocess.run(["bash", "-n", check]).returncode == 0
    assert subprocess.run(["bash", check, "pregocafe", "nonsense"], capture_output=True).returncode == 2   # refuses unknown modes


def test_deploy_script_can_pass_the_plan_and_the_readme_explains_it():
    import os
    import subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    deploy = open(os.path.join(root, "deploy", "deploy.sh"), encoding="utf-8").read()
    assert 'ENV_VARS="${ENV_VARS},PLAN=${PLAN}"' in deploy and '--set-env-vars "$ENV_VARS"' in deploy
    assert subprocess.run(["bash", "-n", os.path.join(root, "deploy", "deploy.sh")]).returncode == 0
    readme = open(os.path.join(root, "README.md"), encoding="utf-8").read()
    assert "Plans: Starter and Plus" in readme and '"plan": "plus"' in readme and "PLAN=plus deploy/deploy.sh" in readme


def test_staff_guide_explains_prices_and_the_new_settings_tabs():
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    guide = open(os.path.join(root, "docs", "pickmeup-staff.md"), encoding="utf-8").read()
    for needed in ("## 8. Menu & Prices", "Plus plan", "Quick fill", "Fill empty", "Save prices", "still to set",
                   "Show prices to customers", "pay at pick up", "off by default"):
        assert needed in guide, needed
    # the pages that moved into Settings tabs are described where they now live
    assert "Open **Poster** from the menu" not in guide
    assert "open **Alerts** from the menu" not in guide


def _sizes(db, name):
    return [(r["code"], r["is_default"]) for r in db.execute(
        "SELECT s.code, ps.is_default FROM product_sizes ps JOIN sizes s ON s.id=ps.size_id "
        "JOIN products p ON p.id=ps.product_id WHERE p.name=? ORDER BY s.sort_order", (name,))]


def test_iced_drinks_are_medium_and_large_only_with_medium_preselected(db):
    names = [r[0] for r in db.execute("SELECT name FROM products WHERE name LIKE 'Iced %'")]
    assert len(names) == 7
    for n in names:
        assert _sizes(db, n) == [("M", 1), ("L", 0)], n


def test_other_drinks_keep_their_sizes(db):
    assert [c for c, _ in _sizes(db, "Latte")] == ["S", "M", "L"]
    assert dict(_sizes(db, "Latte"))["S"] == 1


def test_putting_small_back_on_an_iced_drink_is_not_undone_at_next_start(db):
    pid = db.execute("SELECT id FROM products WHERE name='Iced Coffee'").fetchone()[0]
    small = db.execute("SELECT id FROM sizes WHERE code='S'").fetchone()[0]
    db.execute("INSERT INTO product_sizes (product_id, size_id, is_default) VALUES (?,?,0)", (pid, small))
    db.commit()
    appmod.init_db()
    assert [c for c, _ in _sizes(db, "Iced Coffee")] == ["S", "M", "L"]
