"""Load a new shop's own menu from a file, once, before go-live.

  python scripts/load_menu.py <menu.json> --data-dir <folder> [--check] [--dry-run]

  --check     only check the file and say what is wrong (touches no database)
  --dry-run   do everything, report what would happen, then undo it
  --data-dir  the folder that holds the shop's prego.db. Required, so this can never hit Prego's data by accident.

It refuses a shop that has orders or saved favourites. For a live shop the menu is edited in Menu & Prices instead.
The format is described at the top of menu_loader.py. Put the shop's file at shops/<shop>.load-menu.json and the first
start of a brand-new shop loads it by itself.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("menu_file")
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    import menu_loader
    with open(a.menu_file, encoding="utf-8") as fh:
        spec = json.load(fh)
    problems = menu_loader.check_spec(spec)
    if problems:
        print("The menu file has problems:\n  - " + "\n  - ".join(problems))
        return 1
    if a.check:
        print("The menu file is fine.")
        return 0
    data_dir = os.path.abspath(a.data_dir)
    if data_dir == os.path.join(os.path.dirname(HERE), "data"):
        print("That is Prego's own local data folder. Use a different --data-dir.")
        return 1
    os.environ["PREGO_DATA_DIR"] = data_dir
    os.environ.pop("ADMIN_PASSWORD", None)
    import app                                   # creates the database (default menu) if it is not there yet
    app.init_db()
    import sqlite3
    db = sqlite3.connect(app.DB_PATH)
    try:
        report = menu_loader.load_menu(db, spec, dry_run=a.dry_run)
    except menu_loader.MenuLoadError as e:
        print("Not loaded:\n  - " + "\n  - ".join(e.problems))
        return 1
    finally:
        db.close()
    print(("DRY RUN (nothing was saved): " if a.dry_run else "Loaded: ")
          + f"{report['drinks']} drinks, {report['sections']} sections, {report['section_and_food_items']} section/food items")
    return 0


if __name__ == "__main__":
    sys.exit(main())
