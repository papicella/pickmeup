# Plan: adding a new shop

Decision (2026-12-09): stay with one codebase and a separate deployment per shop (own Google Cloud project,
own Cloud Run service, own SQLite database replicated by Litestream to its own bucket). Not multi-tenant.
Prego keeps its current project and names and must keep working unchanged.

## Already done (per-shop, no code change)
- `shops/<shop>.json`: name, short name, full name, description, welcome text, footer address/phone, page titles,
  Home Screen name.
- `static/<static_dir>/`: logo and `icons/` (`icon-192.png`, `icon-512.png`, `apple-touch-icon.png`).
- `SHOP=<shop>` chooses the file; the app refuses to start with a clear message if anything is missing.

## Still in code (do these when the second shop actually starts)
1. **Menu (coffees, flavours, milks, sizes).** Today a brand-new database is seeded with Prego's menu from `menu.py`,
   and there is no admin screen to edit the menu. Plan: move the starting menu into `shops/<shop>.menu.json`
   (categories, products, sizes, milk types/amounts, flavours, sugar, prices if any) and have `seed_menu` read the
   file for the chosen `SHOP`. A shop with a different menu then only needs its own menu file. Keep Prego's menu
   as `shops/pregocafe.menu.json` so Prego's behaviour is identical.
     (`shops/pregocafe.menu.json` already exists as a reference snapshot of Prego's menu, not used by the app yet;
     copy it as the template for a new shop.) Seeding only runs on an empty database, so
   it never touches a live menu.
   - Menu changes later on a live shop: edit the tables (or add a small admin screen if it becomes a regular need).
2. **Colours** (`theme_color`, `background_color`, brand colours in `static/style.css`): move into the shop file.
3. **Time zone** (Melbourne): move into the shop file if a shop is outside Victoria.
4. **deploy.sh names and a safety guard** (agreed 2026-12-09: fix this when the second shop starts, not before).
   Today `deploy/deploy.sh` defaults to Prego for project, service, bucket and `SHOP`, and the service account and secret
   names are fixed. Risk: running it for a new shop and forgetting `PROJECT_ID`/`SERVICE` would replace Prego's live site.
   Fix: per-shop deploy settings in `shops/<shop>.deploy.env` (project, service, bucket), run as `deploy/deploy.sh <shop>`,
   refuse to run without a shop name, and derive the service account and secret names from the shop.
   Keep `deploy/deploy.sh pregocafe` behaving exactly as today. Test against the new project before relying on it.

## Steps when the new shop starts
1. Shop owner supplies: shop name, logo, address, phone, menu (drinks, flavours, milks, sizes), opening details.
2. Create a new Google Cloud project for the shop (billing linked), enable the same APIs as Prego.
3. In the repo: add `shops/<shop>.json`, `shops/<shop>.menu.json`, and `static/<shop>/` with logo and icons.
4. Test locally: `SHOP=<shop>` with a throwaway data folder (never export `PREGO_DATA_DIR` in a shared shell);
   check the `[prego] shop: ...` start-up line, the menu, and the Home Screen name/icons.
5. First deploy: `SHOP=<shop> PROJECT_ID=<project> SERVICE=<service> deploy/deploy.sh`. Note the admin password
   from the script output and make the admin change it.
6. Check the live site: login, place an order, admin push alerts on the owner's phone, Add to Home Screen.
7. Print the QR poster for the shop.
8. Add the shop to the routine checks: cost (`scripts/PregoCafe/monthly_cost.py` needs the project/service),
   log review after the first week, Litestream restore test once real orders exist.

## Cost and limits
- Roughly A$15-40 a month per shop (instance awake time is what costs). Fine for a handful to a few dozen shops.
- Every code fix is a redeploy per shop. At hundreds or thousands of shops this stops working; that is the point
  to build a multi-tenant version (shared database such as Postgres, `shop_id` on every table, shop chosen by
  web address).
