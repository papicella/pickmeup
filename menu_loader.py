"""Load a new shop's own menu from a file, once, before it goes live.

Why: a new shop starts with Prego's drinks (menu.seed_menu). When the shop's menu is different, a menu file written
from its list (a POS export, a spreadsheet, a photo of the counter menu) replaces those drinks completely.

Safety rules (enforced here, not by hand):
  * it only runs on a shop that has NO orders and NO saved favourites, so a live menu can never be overwritten;
  * the file is checked in full first; any problem and nothing is changed;
  * everything happens in one transaction, so a failure part-way leaves the old menu exactly as it was;
  * prices are stored, but the "show prices" switch is never touched (an owner turns it on, and only on Plus).

File format (JSON). Only "categories" is required:

  {
    "milk_types": {"Cow's Milk (Full)": 0, "Oat milk": 100},         optional: replaces the milk list; value = add-on cents or null
    "flavours":   {"None": 0, "Vanilla": 50},                          optional: replaces the flavour list ("None" is added first if missing)
    "extras":     {"Extra shot": 50},                                  optional: replaces the extras list
    "categories": [{"name": "Espresso & Coffee", "products": [
        {"name": "Latte", "description": "", "milk": "required",     "none" | "optional" | "required"
         "milk_amount": false, "sugar": false, "flavour": true,       all default to false
         "sizes": ["S", "L"], "default_size": "S",                     size codes: S M L R (Regular)
         "price_cents": {"S": 750, "L": 850},                          optional; leave a size out for "no price yet"
         "extras": ["Extra shot"]}]}],                                 optional; names must be in "extras" (or already exist)
    "sections": [{"name": "Kids", "items": [{"name": "Babyccino", "description": "", "price_cents": 150}]}],
    "food":     [{"name": "Banana bread", "price_cents": 450}]        optional: items for the built-in Food pill
  }

Drinks go in the one drinks pill ("Espresso & Coffee"). Use sections for simple items with no options.
"""
import json
import os

import prices

MILK_MODES = ("none", "optional", "required")
SIZE_CODES = ("S", "M", "L", "R")
DRINKS_PILL = "Espresso & Coffee"


class MenuLoadError(Exception):
    """The file or the shop is not fit for a load. `problems` lists everything wrong, in plain words."""

    def __init__(self, problems):
        self.problems = problems if isinstance(problems, list) else [problems]
        super().__init__("; ".join(self.problems))


def _cents_ok(v):
    return v is None or (type(v) is int and v >= 0)


def check_spec(spec):
    """Every problem in the file, as a list of plain sentences (empty = good). Touches no database."""
    bad = []
    if not isinstance(spec, dict):
        return ["The menu file must be a JSON object."]
    cats = spec.get("categories")
    if not isinstance(cats, list) or not cats:
        bad.append('The file needs a "categories" list with at least one drink.')
        cats = []
    names = {}                                                       # every item name in the shop, lower case: they must be unique

    def take(name, where):
        if not isinstance(name, str) or not name.strip():
            bad.append(f"{where}: an item has no name.")
            return
        key = " ".join(name.split()).lower()
        if key in names:
            bad.append(f'"{name}" is used twice ({names[key]} and {where}). Names must be unique.')
        names[key] = where

    for entry in ("milk_types", "flavours", "extras"):
        v = spec.get(entry)
        if v is None:
            continue
        if not isinstance(v, dict) or not v:
            bad.append(f'"{entry}" must be a list of names with a price each, for example {{"Oat milk": 100}}.')
        else:
            for n, c in v.items():
                if not _cents_ok(c):
                    bad.append(f'"{entry}": the price for "{n}" must be whole cents or null.')
    extras_allowed = set(spec.get("extras") or {})
    for c in cats:
        if not isinstance(c, dict) or not isinstance(c.get("products"), list):
            bad.append("Each category needs a name and a list of products.")
            continue
        for p in c["products"]:
            if not isinstance(p, dict):
                bad.append("A product must be an object.")
                continue
            name = p.get("name")
            take(name, "the drinks")
            if p.get("milk", "none") not in MILK_MODES:
                bad.append(f'"{name}": milk must be none, optional or required.')
            sizes = p.get("sizes")
            if not isinstance(sizes, list) or not sizes or any(s not in SIZE_CODES for s in sizes) or len(set(sizes)) != len(sizes):
                bad.append(f'"{name}": sizes must be a list of {", ".join(SIZE_CODES)} (each once).')
                sizes = []
            if p.get("default_size", sizes[0] if sizes else None) not in sizes:
                bad.append(f'"{name}": default_size must be one of its sizes.')
            pc = p.get("price_cents", {})
            if not isinstance(pc, dict) or any(k not in sizes or not _cents_ok(v) for k, v in pc.items()):
                bad.append(f'"{name}": price_cents must give whole cents for its own sizes, for example {{"S": 750}}.')
            if not isinstance(p.get("extras", []), list):
                bad.append(f'"{name}": extras must be a list.')
            elif spec.get("extras") is not None:
                for e in p.get("extras", []):
                    if e not in extras_allowed:
                        bad.append(f'"{name}": the extra "{e}" is not in the "extras" list.')
    secs = spec.get("sections", [])
    if not isinstance(secs, list):
        bad.append('"sections" must be a list.')
        secs = []
    if len(secs) > prices.MAX_SECTIONS:
        bad.append(f"A shop can have up to {prices.MAX_SECTIONS} sections; the file has {len(secs)}.")
    seen_sec = set()
    for s in secs:
        sname = s.get("name") if isinstance(s, dict) else None
        if not isinstance(sname, str) or not sname.strip():
            bad.append("A section has no name.")
            continue
        sname = " ".join(sname.split())
        if len(sname) > prices.SECTION_NAME_MAX:
            bad.append(f'The section "{sname}" is longer than {prices.SECTION_NAME_MAX} characters.')
        if sname.lower() in prices.RESERVED_SECTION_NAMES:
            bad.append(f'"{sname}" is a name already used by a built-in pill. Choose another.')
        if sname.lower() in seen_sec:
            bad.append(f'The section "{sname}" appears twice.')
        seen_sec.add(sname.lower())
        for it in s.get("items", []):
            take(it.get("name") if isinstance(it, dict) else None, f'section "{sname}"')
            if isinstance(it, dict) and not _cents_ok(it.get("price_cents")):
                bad.append(f'"{it.get("name")}": the price must be whole cents or null.')
    for f in spec.get("food", []) or []:
        take(f.get("name") if isinstance(f, dict) else None, "Food")
        if isinstance(f, dict) and not _cents_ok(f.get("price_cents")):
            bad.append(f'"{f.get("name")}": the price must be whole cents or null.')
    return bad


def shop_problems(db):
    """Why this shop may not have its menu replaced (empty list = fine)."""
    out = []
    n = db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    if n:
        out.append(f"This shop already has {n} order(s), so its menu cannot be replaced from a file.")
    f = db.execute("SELECT COUNT(*) FROM favorites").fetchone()[0]
    if f:
        out.append(f"Customers have saved {f} favourite(s) that point at the current drinks, so the menu cannot be replaced.")
    return out


def load_menu(db, spec, dry_run=False):
    """Replace the shop's drinks, sections and (if the file gives them) milks, flavours and extras. Returns a report
    dict. Raises MenuLoadError with every problem if the file or the shop is not fit; nothing is changed then, and
    nothing is kept if dry_run is True."""
    problems = check_spec(spec) + shop_problems(db)
    if problems:
        raise MenuLoadError(problems)
    if db.in_transaction:                                             # python's sqlite3 may have a transaction open already
        db.commit()
    try:
        db.execute("BEGIN")
        report = _replace(db, spec)
    except Exception:
        db.rollback()
        raise
    if dry_run:
        db.rollback()
        report["dry_run"] = True
    else:
        db.commit()
    return report


def _replace(db, spec):
    for t in ("product_extras", "product_sizes", "products", "categories", "food_items", "menu_sections"):
        db.execute(f"DELETE FROM {t}")
    if spec.get("extras") is not None:
        db.execute("DELETE FROM extras")
        for i, (n, c) in enumerate(spec["extras"].items(), 1):
            db.execute("INSERT INTO extras (name, add_on_cents, sort_order) VALUES (?,?,?)", (n, c, i))
    if spec.get("milk_types") is not None:
        db.execute("DELETE FROM milk_types")
        for i, (n, c) in enumerate(spec["milk_types"].items(), 1):
            db.execute("INSERT INTO milk_types (name, add_on_cents, is_default, sort_order) VALUES (?,?,?,?)", (n, c, int(i == 1), i))
    if spec.get("flavours") is not None:
        fl = dict(spec["flavours"])
        if "None" not in fl:                                         # "None" is the no-flavour default and must exist
            fl = {"None": 0, **fl}
        db.execute("DELETE FROM flavour_options")
        for i, (n, c) in enumerate(fl.items(), 1):
            db.execute("INSERT INTO flavour_options (name, add_on_cents, is_default, sort_order) VALUES (?,?,?,?)", (n, c, int(n == "None"), i))
    size_id = {code: db.execute("SELECT id FROM sizes WHERE code=?", (code,)).fetchone()[0] for code in SIZE_CODES}
    for pos, code in enumerate(("S", "R", "M", "L")):      # smallest to largest: Regular sits between Small and Medium
        db.execute("UPDATE sizes SET sort_order=? WHERE code=?", (pos, code))
    extra_id = {r[0]: r[1] for r in db.execute("SELECT name, id FROM extras")}
    n_drinks = 0
    for ci, cat in enumerate(spec["categories"], 1):
        cname = cat.get("name") or DRINKS_PILL
        cid = db.execute("INSERT INTO categories (name, sort_order) VALUES (?,?)", (cname, ci)).lastrowid
        for pi, p in enumerate(cat["products"], 1):
            pid = db.execute(
                "INSERT INTO products (category_id, name, description, milk_mode, allow_milk_amount, allow_sugar,"
                " allow_flavour, sort_order) VALUES (?,?,?,?,?,?,?,?)",
                (cid, p["name"].strip(), p.get("description", ""), p.get("milk", "none"), int(bool(p.get("milk_amount"))),
                 int(bool(p.get("sugar"))), int(bool(p.get("flavour"))), pi)).lastrowid
            default = p.get("default_size", p["sizes"][0])
            for code in p["sizes"]:
                db.execute("INSERT INTO product_sizes (product_id, size_id, price_cents, is_default) VALUES (?,?,?,?)",
                           (pid, size_id[code], p.get("price_cents", {}).get(code), int(code == default)))
            for e in p.get("extras", []):
                if e not in extra_id:                                # the file named an extra the shop didn't have: add it, no price
                    extra_id[e] = db.execute("INSERT INTO extras (name, sort_order) VALUES (?,?)", (e, len(extra_id) + 1)).lastrowid
                db.execute("INSERT INTO product_extras (product_id, extra_id) VALUES (?,?)", (pid, extra_id[e]))
            n_drinks += 1
    order = 0
    n_items = 0
    for f in spec.get("food", []) or []:
        order += 1
        db.execute("INSERT INTO food_items (name, description, price_cents, sort_order) VALUES (?,?,?,?)",
                   (f["name"].strip(), f.get("description", ""), f.get("price_cents"), order))
        n_items += 1
    for si, s in enumerate(spec.get("sections", []) or [], 1):
        sid = db.execute("INSERT INTO menu_sections (name, sort_order) VALUES (?,?)", (" ".join(s["name"].split()), si)).lastrowid
        for it in s.get("items", []):
            order += 1
            db.execute("INSERT INTO food_items (name, description, price_cents, sort_order, section_id) VALUES (?,?,?,?,?)",
                       (it["name"].strip(), it.get("description", ""), it.get("price_cents"), order, sid))
            n_items += 1
    return {"drinks": n_drinks, "sections": len(spec.get("sections", []) or []), "section_and_food_items": n_items,
            "milks_replaced": spec.get("milk_types") is not None, "flavours_replaced": spec.get("flavours") is not None,
            "extras_replaced": spec.get("extras") is not None, "dry_run": False}


def load_shop_file(db, path):
    """Called at start-up. If the shop has a menu file (shops/<shop>.load-menu.json) and it has not been loaded yet, load it
    once and remember that in the settings table. Returns the report, or None when there is nothing to do.
    A shop that already has orders or favourites just skips it (the file may still be in the image after go-live).
    A broken file raises MenuLoadError, so a shop never starts with a half-loaded menu."""
    if not os.path.exists(path):
        return None
    if db.execute("SELECT 1 FROM settings WHERE key='menu_file_loaded'").fetchone():
        return None
    if shop_problems(db):
        return None
    with open(path, encoding="utf-8") as fh:
        spec = json.load(fh)
    report = load_menu(db, spec)
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('menu_file_loaded', strftime('%Y-%m-%d %H:%M:%S','now'))")
    db.commit()
    return report
