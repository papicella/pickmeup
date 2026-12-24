"""The shop-visit demo: Prego's menu and look, but its OWN throwaway database in data/demo/.

  python scripts/demo_app.py seed   fill an empty demo database with sample data
  python scripts/demo_app.py run    start the app on port 8010 (opening hours off, so it is always open)

Run through scripts/demo.sh, which sets PREGO_DATA_DIR for this process only. Nothing here can touch Prego's data.
Sample data: an admin and a customer, a few foods, prices on, the loyalty card on (a free drink after 5), three
drinks already earned for the customer, and two orders waiting on the Counter screen.
"""
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
if "demo" not in os.environ.get("PREGO_DATA_DIR", ""):
    sys.exit("Run this through scripts/demo.sh: it points the app at the demo folder first.")
os.environ["SHOP"] = "pregocafe"
os.environ.pop("ADMIN_PASSWORD", None)

import app as a                                         # noqa: E402
from werkzeug.security import generate_password_hash   # noqa: E402

a.SHOP_SETTINGS["hours"] = None                          # always open, whatever the time
PORT = int(os.environ.get("PORT", "8010"))

ADMIN = ("admin", "Demo-Admin-2026!", "Cafe Owner")
CUSTOMER = ("sam", "Coffee-Time-77", "Sam Taylor", "0412 345 678")


def user(db, username, password, name, mobile, admin):
    db.execute("INSERT INTO users (username, password_hash, name, mobile, is_admin) VALUES (?,?,?,?,?)",
               (username, generate_password_hash(password, method="pbkdf2:sha256:600000"), name, "" if admin else mobile, int(admin)))
    db.commit()
    return db.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()[0]


def client_for(uid):
    c = a.app.test_client()
    with c.session_transaction() as s:
        s["user_id"] = uid
        s["pwv"] = 0
    return c


def line(menu, name, size=None, milk=None):
    p = next(p for c in menu["categories"] for p in c["products"] if p["name"] == name)
    sz = next((s for s in p["sizes"] if size and s["name"] == size), None) or next((s for s in p["sizes"] if s["is_default"]), p["sizes"][0])
    it = {"product_id": p["id"], "size_id": sz["id"], "quantity": 1}
    if p["milk_mode"] != "none":
        m = next((m for m in menu["milk_types"] if milk and m["name"].startswith(milk)), menu["milk_types"][0])
        it["milk_type_id"] = m["id"]
    return it


def seed():
    a.notify_admins_async = lambda *args, **kw: None     # no push or SMS from sample orders
    with sqlite3.connect(a.DB_PATH) as db:
        if db.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
            print("The demo database already has data. Run scripts/demo.sh reset to start again.")
            return
        admin_id = user(db, ADMIN[0], ADMIN[1], ADMIN[2], "", True)
        sam_id = user(db, *CUSTOMER[:2], CUSTOMER[2], CUSTOMER[3], False)
        others = [user(db, u, "Coffee-Time-77", n, m, False) for u, n, m in
                  (("alex", "Alex Morgan", "0412 111 222"), ("priya", "Priya Nair", "0412 333 444"))]
    boss, sam = client_for(admin_id), client_for(sam_id)
    for name, cents, desc in (("Ham & cheese toastie", 850, "On sourdough"), ("Banana bread", 550, "Toasted, with butter"),
                              ("Almond croissant", 600, "Baked this morning")):
        assert boss.post("/admin/api/food", json={"name": name, "price_cents": cents, "description": desc}).status_code == 201
    snap = boss.get("/admin/api/prices").get_json()
    by_size = {"Small": 450, "Regular": 450, "Medium": 500, "Large": 550}
    payload = {"sizes": [{"product_id": d["id"], "size_id": s["size_id"], "price_cents": by_size.get(s["name"], 500)}
                         for d in snap["drinks"] for s in d["sizes"]],
               "milks": [{"id": m["id"], "price_cents": 0 if m["is_default"] else 80} for m in snap["milks"]],
               "flavours": [{"id": f["id"], "price_cents": 60} for f in snap["flavours"] if not f["is_default"]],
               "extras": [{"id": e["id"], "price_cents": 100} for e in snap["extras"]]}
    assert boss.post("/admin/api/prices", json=payload).status_code == 200
    assert boss.post("/admin/api/prices/enabled", json={"enabled": True}).status_code == 200
    assert boss.post("/admin/api/loyalty", json={"enabled": True, "target": 5}).status_code == 200
    menu = sam.get("/api/menu").get_json()
    for drink in ("Latte", "Flat White", "Cappuccino"):       # three drinks already earned: 3 of 5 on Sam's card
        oid = sam.post("/api/orders", json={"items": [line(menu, drink)]}).get_json()["order_id"]
        assert boss.post(f"/admin/api/orders/{oid}/status", json={"status": "done"}).status_code == 200
    for who, items in ((others[0], [line(menu, "Flat White", "Large", "Oat")]),
                       (others[1], [line(menu, "Cappuccino", None, "Soy"), line(menu, "Latte")])):
        assert client_for(who).post("/api/orders", json={"items": items}).status_code == 201
    print("Demo data ready.")


if __name__ == "__main__":
    if sys.argv[1:] == ["seed"]:
        seed()
    elif sys.argv[1:] == ["run"]:
        a.app.run(host="127.0.0.1", port=PORT)
    else:
        sys.exit(__doc__)
