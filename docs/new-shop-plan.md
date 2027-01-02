# Plan: adding a new shop

Decision (2026-12-09): stay with one codebase and a separate deployment per shop (own Google Cloud project,
own Cloud Run service, own SQLite database replicated by Litestream to its own bucket). Not multi-tenant.
Prego keeps its current project and names and must keep working unchanged.

## Checklist for when a shop signs up (added 2026-12-23)

Do not start before a shop agrees. Free first month is offered in the leave-behind (`docs/leave-behind/`); when the
month starts (set-up day or first order) is not decided yet.

**1. What to collect from each new shop** (the user provides this; Claude then builds the shop)

*Must have*
- Shop name as customers know it, and the longer full name if different (for example "Prego Espresso Bar").
- Address: street, suburb, state, postcode (footer, "Get directions", QR poster).
- Phone number (footer).
- Logo, highest quality, ideally a PNG with a transparent background: a wide version that reads on the dark brown
  header bar (light or coloured), and a square version (at least 512 x 512) for the Home Screen icon. If they have only
  one, Claude makes the three icons from it.
- Time zone: which state are they in? Victoria, NSW, ACT and Tasmania keep the default or use `Australia/Sydney` / `Australia/Hobart`. Queensland is `Australia/Brisbane`, South Australia `Australia/Adelaide`, Northern Territory `Australia/Darwin`, Western Australia `Australia/Perth`. Put it in the shop file as `"timezone"` before the first deploy, then run both scheduler job scripts so they pick it up.
- Opening hours: open and close times and days (customers can't order outside them, staff can).
  - Ask whether the weekday, Saturday and Sunday hours differ. Put the standard `04:30` to `16:30` in the shop's `hours` block and leave `days` out (so it covers all seven days). The owner then sets their real hours in Settings > Shop Hours (separate weekday, Saturday and Sunday times). The "order still waiting" re-alert job runs every minute from 4:00 am to 4:59 pm on every day, so any hours inside that window get re-alerts. Hours outside it (before 4 am or after 5 pm) would need the job changed. Until the owner saves hours in Shop Hours, the file's hours apply.
- Admin contact: who runs the admin login, and an email or phone number.

*Menu*
- Which of Prego's drinks they do NOT sell, any they sell that Prego doesn't, their milks, flavours and extras, and
  any extra charge (oat milk, extra shot).
- Prices, if they want Plus: every drink and size, plus the milk, flavour and extra add-ons (they can also enter
  these themselves in Menu & Prices).

*Nice to have*
- Welcome wording ("What are we having today?") and the short note under it ("Pay at pick up only").
- Morning reminder: yes or no, the time, the days.
- Colours (note only: every shop gets Prego's brown and orange until the colours move into the shop file).

*Claude decides / the user decides*
- Short name for the Home Screen (up to about 12 characters).
- The plan (Starter or Plus) they continue on after the trial. Price is TBC until a full month of Prego data is in.
- The free trial (see "Free trial" below): the clock starts at go-live (QR poster up and the counter screen running), not at deploy.

*Menu for a new shop (the easy way, agreed 2026-12-28):* the owner or you send **two or three clear screenshots or photos of the menu** (one per section; straight on, good light, prices in the same shot). I read them, write `shops/<shop>.load-menu.json`, and show you a draft table plus my guesses to check with the owner (see the menu notes under "The two things that had to be done first"). Then I load it, using the loader that is already built and tested. If a photo is cut off or blurry I'll say which part is missing. Nothing else is needed from the shop for the menu.

*Ask on the visit:* which POS they use (only matters if they ask for POS), and whether their customers would sign up. Also:
1. Which POS and plan do they use?
2. Do they run their own back office, or does someone else manage it?
3. **Can they send us their item list when we set them up?** A POS export, an Excel or Google sheet they keep, a PDF or a photo of the menu all work. We load it once into the starting menu (names, categories, prices). Milks, flavours, sizes and extras are set up in Menu & Prices, because a list doesn't carry how a drink is built.
4. Would they be happy to authorise a limited connection to the POS later? (Only matters if they ask for POS integration; it needs the POS to accept an unpaid order, see the POS notes.)
5. Do they run prepaid tabs for regular customers (a customer hands over cash, the cafe keeps a running balance on paper)? Not built. Prego asked for it, but their prices are off. If a few shops with prices on say yes, we build it as a Plus feature (see the saved plan). Just note who says yes.
*Demoing at a cafe visit:* use **Demo Cafe** (`shops/democafe.json`, deployed 2026-12-30 as its own Cloud Run service `democafe`; iPad as the counter, phone as the customer; details in `docs/outreach/visit-script.md`). It borrows a prospect's menu, so its `shops/democafe.load-menu.json` is git-ignored (uploaded by a deploy, never committed). *Demoing a prospect's own menu before they sign up:* build them as a local-only demo shop. Name the files `shops/demo-<name>.json`, `shops/demo-<name>.load-menu.json` and `static/demo-<name>/`. Anything starting `demo-` is ignored by git, by `.gcloudignore` and by `.dockerignore`, so it is never committed to the public repo or uploaded with a deploy, and it has no `deploy.env` so it cannot be deployed. Start it with `scripts/start.sh demo-<name>` (own port and database, runs beside Prego). If they sign up, rename the files without `demo-`, add a `deploy.env` and follow the real steps.
Tip: one WhatsApp message with the logo attached and answers to the must-haves, then drinks and prices on a second visit.

**2. The two things that had to be done first: both DONE 2026-12-23**
- **Menu: DECIDED 2026-12-23, nothing to build.** Every new shop starts with Prego's current menu (a new database is
  seeded from `menu.py` and the later menu migrations bring it up to today's list: iced drinks in Medium and Large,
  Extra shot, Weak, Piccolo). The owner then adds, removes, renames and reorders drinks, and edits the milks,
  flavours, extras and prices, on the **Menu & Prices** page (built 2026-12-23). `shops/pregocafe.menu.json` stays a
  reference only. If a shop's menu is very different, remove drinks they don't have on that page after the deploy.
- **Menu from the shop's own list: BUILT 2026-12-28 (`menu_loader.py`, `scripts/load_menu.py`, tested on a scratch shop).** How to use it: write `shops/<shop>.load-menu.json` (format at the top of `menu_loader.py`), run `.venv/bin/python scripts/load_menu.py shops/<shop>.load-menu.json --data-dir <scratch folder> --check` and then `--dry-run` to see it, and deploy: the shop's first start loads the file by itself (once, only while it has no orders or favourites; a log line says `menu loaded from ...`). Details of the plan:
  Instead of starting from Prego's drinks, a new shop can send its list (POS export, CSV or JSON, a spreadsheet, a
  PDF or a phone photo of the counter menu). I turn it into `shops/<shop>.menu.json` and check the draft with the owner.
  A one-time loader then reads it at setup, before go-live:
  - It **replaces** the default drinks. No menu file means the default is used, so a shop is never empty.
  - It runs once on a brand-new shop and **refuses if the shop already has orders**, so a live menu is never overwritten.
  - **Simple items** (cakes, sandwiches, snacks, bottled drinks, anything with no options) become **menu sections
    (pills)**, one per category in the list, up to the limit of 6, each filled with its items.
  - **Drinks with options** (sizes, milk, flavour, extras) go in the one **Espresso & Coffee** pill (the Hot and Iced
    buttons split it). Several drink pills, each with the full drink builder, are NOT supported today (Place Order and
    Favourites show only the first category). Plan that feature only if a real shop needs it (tea house, juice bar).
  - A list does not carry how a drink is built, so I set each drink's sizes and allowed options myself. Milks, flavours,
    sugars and extras keep the defaults unless the file gives its own, and the owner edits them in Menu & Prices.
  - **Sizes: ask the owner.** A menu often says only "Regular" and "Large". Check with the owner whether Regular is their
    smallest size or whether they also sell a Small, and what Regular means for iced drinks. The loader lists sizes
    Small, Regular, Medium, Large (built 2026-12-28), so Regular shows before Large.
  - Prices only show if the shop is on Plus and switches them on.
- **Deploy guard: DONE 2026-12-23** (see step 4). Each shop's service account, secrets, bucket and reminder job name
  are now set per shop in `shops/<shop>.deploy.env`.

**3. Repo work for the shop**
- `shops/<shop>.json` (name, welcome text, footer, hours, `plan` as `standard` or `plus`, and `theme`, which is required: the look, one of `lightcoffee` (the original), `sage`, `midnight`, `teal` or `gunmetal`. A new look is a colour file in `static/themes/`, see the note at the top of `static/themes/lightcoffee.css`).
- `static/<shop>/` with the logo and `icons/` (`icon-192.png`, `icon-512.png`, `apple-touch-icon.png`, made from the logo).
- Colours now come from the shop's `theme` (a file in `static/themes/`). The Melbourne time zone is still in code.
- Test locally with `scripts/start.sh <shop>` (its own database in `data/<shop>/` and its own port, printed; never
  touches Prego's local data; stop with `scripts/stop.sh <shop>`) and check the `[prego] shop: ...` start-up line.
  Never export `PREGO_DATA_DIR` in a shared shell.

**4. Deploy** (the user runs deploys)
- **Decision (2026-12-23): all shops share ONE Google project** (`my-project-for-pas`), with strict per-shop names.
  Each shop gets its own Cloud Run service, its own bucket, its own three secrets, its own service account and its
  own reminder job, all named from the shop. Not Prego's names. A shop can be moved to its own project later if it
  wants to own its hosting or there are more than about 5 to 10 shops.
- **Safety guard: BUILT 2026-12-23.** Every `deploy/*.sh` script takes the shop name as its first argument and reads
  the shop's Google Cloud names from `shops/<shop>.deploy.env` (loader: `deploy/shop-env.sh`). No defaults: no shop
  name, an unknown shop, a missing name in the file, or a name that clashes with another shop's file in the same
  project all stop the script before it does anything. Stray `PROJECT_ID`/`SERVICE`/`BUCKET` in your shell are
  ignored. `deploy.sh` prints the shop, project, service, bucket and secrets and asks for a yes, and refuses if the
  existing Cloud Run service is running a different shop. Prego's file keeps its existing names. Tests:
  `tests/test_deploy_guard.py`.
- Prego: `deploy/deploy.sh pregocafe`. A new shop: copy `shops/new-shop.deploy.env.example` to
  `shops/<shop>.deploy.env`, replace `<shop>` on every line, then `deploy/deploy.sh <shop>`.
- The script prints the admin password. The owner must change it.
- Costs are mixed in one bill: split them by service name and bucket (or add labels), and extend
  `scripts/PregoCafe/monthly_cost.py` to take a service.

**5. After the deploy**
- Check login, place an order, push alerts on the owner's phone, Add to Home Screen.
- **Staff phone alerts check (do this AT the cafe, before go-live).** Sign in as admin on the staff phone, turn alerts on, then
  make sure the phone can ring when it is locked: **Do Not Disturb must allow Chrome** (or the installed app; this was the
  cause of silent alerts at Prego: Chrome was in the list set to off), the site's notification category is **Alerting /
  Urgent** with sound, vibration, pop on screen and "override Do Not Disturb", Chrome's battery is **Unrestricted** and not
  in any sleeping-apps list, and the notification volume is up. Then lock the phone for a few minutes, place a test order
  from another phone, and check it rings, buzzes and wakes the screen. Full steps: Staff Guide section 6
  (`docs/pickmeup-staff.md`, "Make sure alerts can ring when the phone is locked").
- Create the "order still waiting" re-alert job for the shop (admin phones are alerted again 2 and 5 minutes after an order
  that is still pending): `deploy/repeat-alerts-job.sh <shop>` (run once after the deploy; the morning-reminder job is
  separate: `deploy/reminder-job.sh <shop>`).
- Print the QR poster.
- Add the project to the monthly cost check (`scripts/PregoCafe/monthly_cost.py`).
- Review the logs after the first week, and do a Litestream restore test once real orders exist.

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
2. **Colours**: done, each shop names a `theme` (see `static/themes/`).
3. **Time zone**: done (2027-01-02). `timezone` in the shop file (default `Australia/Melbourne`); the two scheduler job scripts follow it.
4. **deploy.sh names and a safety guard** (agreed 2026-12-09: fix this when the second shop starts, not before).
   Today `deploy/deploy.sh` defaults to Prego for project, service, bucket and `SHOP`, and the service account and secret
   names are fixed. Risk: running it for a new shop and forgetting `PROJECT_ID`/`SERVICE` would replace Prego's live site.
   Fix: per-shop deploy settings in `shops/<shop>.deploy.env` (project, service, bucket), run as `deploy/deploy.sh <shop>`,
   refuse to run without a shop name, and derive the service account and secret names from the shop.
   Keep `deploy/deploy.sh pregocafe` behaving exactly as today. Test against the new project before relying on it.

## Steps when the new shop starts
1. Shop owner supplies: shop name, logo, address, phone, menu (drinks, flavours, milks, sizes), opening details, and what else they sell for take away (they can add pills such as Food, Cakes or Sandwiches themselves under Menu & Prices; custom sections are on both plans).
2. Create a new Google Cloud project for the shop (billing linked), enable the same APIs as Prego.
3. In the repo: add `shops/<shop>.json`, `shops/<shop>.menu.json`, and `static/<shop>/` with logo and icons.
4. Test locally: `SHOP=<shop>` with a throwaway data folder (never export `PREGO_DATA_DIR` in a shared shell);
   check the `[prego] shop: ...` start-up line, the menu, and the Home Screen name/icons.
5. First deploy: `SHOP=<shop> PROJECT_ID=<project> SERVICE=<service> deploy/deploy.sh`. Note the admin password
   from the script output and make the admin change it.
6. Check the live site: login, place an order, admin push alerts on the owner's phone (do the **staff phone alerts check** in section 5 above: Do Not Disturb, notification category, battery), Add to Home Screen.
7. Print the QR poster for the shop.
   Go-live is also when the free month starts: set `TRIAL_ENDS` (see below) to go-live plus one month and redeploy.
8. Add the shop to the routine checks: cost (`scripts/PregoCafe/monthly_cost.py` needs the project/service),
   log review after the first week, Litestream restore test once real orders exist.

## Free trial (built 2026-12-26)
Every new cafe gets a free first month with every Plus feature. It is a date, not a plan: `trial_ends` (last free day, `YYYY-MM-DD`).
- Set it in `shops/<shop>.json` (`"trial_ends": "2027-02-12"`) or at deploy with `TRIAL_ENDS=2027-02-12 deploy/deploy.sh <shop>` (the deploy value wins). The shop's real `plan` (Starter or Plus) is what applies after the trial.
- Start it at go-live, not at deploy. Last free day = go-live + one month. Write the date in your diary.
- **7 days before the end:** staff see "Your free trial ends in N days" at the top of their screens (customers see nothing). Contact the cafe yourself then, and confirm the monthly price in writing.
- **After the last free day:** staff see "Your free trial has ended". Ordering keeps working for a 14-day grace period.
- **After the grace period:** customers see "Ordering is paused for now"; staff can still sign in and order. Menu, users and orders are kept.
- **Cafe carries on:** change the plan if needed, remove `trial_ends` (or set it far ahead) and redeploy. **Extend:** change the date and redeploy.
- **Never set it on Prego.** No date = not a trial shop, nothing changes. The start-up log shows `[prego] free trial: <date> is the last free day (active|grace|over)`.
- Code: `trial.py`; tests: `tests/test_trial.py`. Payment is by hand until the ABN exists (no invoices before it).

## Cost and limits
- Roughly A$15-40 a month per shop (instance awake time is what costs). Fine for a handful to a few dozen shops.
- Every code fix is a redeploy per shop. At hundreds or thousands of shops this stops working; that is the point
  to build a multi-tenant version (shared database such as Postgres, `shop_id` on every table, shop chosen by
  web address).
