<p align="center"><img src="pick-me-up.jpeg" alt="Pick Me Up" width="200"></p>

# pickmeup

Order-taking web app for a coffee shop.
Customers register at the store, build their drinks on their phone and place orders; staff see
orders arrive, get alerted, and mark them done.

Mobile-first, installable to the phone's Home Screen.

<p align="center">
  <img src="docs/manual-images/04-home-first-visit.png" alt="Home page" width="200">
  <img src="docs/manual-images/07-build-drink.png" alt="Build a drink" width="200">
  <img src="docs/manual-images/23-orders-pending.png" alt="Staff orders screen" width="200">
</p>
<p align="center"><em>Home page, building a drink, and the staff orders screen (demo data).</em></p>

User guides: [Customer Guide](docs/pickmeup-customers.md) and [Staff Guide](docs/pickmeup-staff.md).

## What it does

**Customers**
- Register by scanning the QR code at the shop, and sign in; change their own password. The sign-in page has no
  Register link, but the `/register` address itself is open (a lock-down was considered and deliberately left out).
  Every password box has a Show / Hide button.
- **Settings** (a tab for everyone): **Text size**, Standard or Larger (about 20% bigger page text and buttons; each
  choice shows a real sample; saved on that device only, and it also applies on the sign-in page), and **Delete my
  account** (asks for the password, refused while an order is still pending). Deleting removes the name, mobile,
  login, favourites, suggestions and saved phones; past orders stay, without the customer's details. Old
  backup copies can hold the details for a few days afterwards.
- Build a drink (size, milk, sugar, flavour, extras), place an order, re-order past orders.
- Favourites, including one marked "my usual" with a one-tap order button on the welcome page.
- See their orders and get an "your order is ready" notice.
- Home page: the opening hours, an optional **message from the shop**, an **order status** card ("being made", with how
  many orders are ahead, then "ready to collect" with a Got it button), **Your last order - Order again** (for customers
  without a usual), a short **first-order guide** for customers who have never ordered, and a **Get directions**
  link in the footer.
- Place Order shows a bar at the bottom listing the drinks in the order, with a Review order button.
- Suggestion Box (200 characters, 5 a day); staff mark each Implemented or Rejected.
- Opening hours: outside the hours set in the shop's settings file, customers cannot order (a "We are closed"
  banner shows, saying when the shop next opens, and the server refuses orders); staff can still order. The current shop: 4:30 am to 4:30 pm.
- Optional morning reminder (**off until the customer turns it on**, on the Alerts page): a phone notification at
  the shop's reminder time to order their usual. Only sent to customers who opted in, have a usual set and have
  not ordered today; never more than one a day, and none while ordering is paused. iPhones need the Home Screen
  app first (the page explains how).
- Optional "your order is ready" phone notification (also **off by default**, same Alerts page), sent once when
  staff mark the order done.
- A public Privacy page (linked from the footer and the register page): what is kept (no payment details, email or home
  address), who sees it, how to delete it.
- An "Add to Home Screen" button in the header (also on the sign-in and register pages) with steps for
  iPhone and Android; it hides itself once the site is opened from the Home Screen.
- No online payment: the home and Place Order pages say "Pay at pick up only".

**Staff (admin accounts)**
- Live order list with mark-as-done, an on-screen pop-up, and **phone push
  notifications** (work when the phone is locked; Android, and iPhone or iPad from the Home Screen icon). A new
  order chimes three times (once per order per browser tab, not again when moving between pages); the pop-up and the
  flashing tab title stay until **Got it**. Push notifications vibrate and stay on screen.
  If notifications are blocked in the browser, the Alerts page explains how to allow them on that device
  (iPhone, Android or computer); private / Incognito windows never allow them.
- Orders page: today so far (orders, drinks, new customers), two read-only status pills (alerts on/off on this
  device, ordering open / paused / closed), and each pending order shows how long it has waited (amber after 5
  minutes, red after 10), a big **Mark as done** button, and the customer's note highlighted. The same pills sit
  under the Admin badge on the admin's Home page.
- **Settings** (admins also get these cards): order alerts on/off for this device, **pause ordering** (with a message
  customers see), and a **message for customers** (up to 140 characters) shown on their Home page until cleared.
- Customers page (newest first, with joined and last-order dates): tap a name to see their usual, most-ordered
  drink and last 15 orders; temporary-password reset; delete.
- Analytics and a QR-code poster for the shop.

**Notifications on a staff phone or tablet**
- Pushes are sent with high urgency, but an Android phone in deep sleep (Doze) may still show them only when it wakes
  or is unlocked, and no website can force it. What helps most: keep the phone **plugged in**; set **Chrome's battery
  use to Unrestricted** (Settings, Apps, Chrome, Battery; and the installed web app if it is listed); make sure it is
  not on the maker's sleeping-apps list (Samsung, Xiaomi, OnePlus); set the site's notification channel in Chrome
  (Site settings, Notifications) to **Urgent / Pop on screen**; turn on "Wake screen for notifications". A tablet or
  iPad that stays on and charging at the counter is the most reliable.
- The Alerts page has a test button and a "send a test in 20 seconds (then lock the phone)" button. Each admin
  order push writes a log line (`[prego] push order-N: ... accepted by the push service`); "accepted" means Google
  took it, not that the phone has shown it.

**Safety**
- Passwords are hashed (PBKDF2), minimum 8 characters, common passwords refused.
- Too many wrong passwords from one address blocks it for 15 minutes.
- One customer can have 3 orders waiting and 10 an hour (staff are exempt).
- Browser safety headers, HTTPS-only cookies, admin pages require an admin (Settings is open to everyone, but the
  admin cards on it and their data calls are admin-only).

## How it is built

- Python / Flask, a single SQLite database, plain JavaScript (no build step).
- Runs on Google Cloud Run (one instance, scales to zero). Litestream copies the database to a
  Cloud Storage bucket continuously and restores it on start-up, so orders and users survive
  restarts and deploys.
  If the bucket holds a backup but nothing could be restored, the container refuses to start instead of opening
  a blank database (`deploy/container-start.sh`); a brand-new shop with an empty bucket starts normally.
- Phone notifications use Web Push (free, no SMS service). The signing key is created on first use
  and stored in the database's `settings` table.
- The drink menu is seeded once from `menu.py`; later changes are one-time migrations there (iced drinks, Extra shot,
  Weak, Majic renamed Magic, Piccolo), recorded in the `menu_migrations` table so a drink edited or removed later is
  never put back. A new drink therefore needs a migration, because the live database already has a menu.

## Run it on your computer

```
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py          # http://localhost:8006
```

The database and session key live in `data/` (not in git). To get a first admin account, start the app
once with `ADMIN_PASSWORD=<something>` set; it creates the user `admin` if there is none yet.

Helper scripts in `scripts/`: `start.sh` / `stop.sh` run the app in the background on port 8006 (use these,
they also make sure the real database is used), `create-admin.sh` creates or resets the `admin` account with a
random password, `make_admin.sh <user>` grants or removes admin (all of these take an optional shop, see
"Running another shop on this computer" below), `backup-db.sh` runs the backup, and
`PregoCafe/monthly_cost.py` estimates the month's Google Cloud cost. (`deploy/trim-generations.sh`, which tidies old
database copies in the bucket, is described under Deploy.)

Do not leave `PREGO_DATA_DIR` set in your shell. It points the app at a different database. On start-up
the app prints which shop and database it is using (`[prego] shop: ... | database: ... (N users, N orders)`) and warns loudly
if the folder is not the standard one.

### Running another shop on this computer

```
scripts/start.sh               # Prego Cafe, http://localhost:8006, database data/prego.db (as always)
scripts/start.sh coffeeco      # the shop in shops/coffeeco.json: its OWN database in data/coffeeco/ and its own port
scripts/stop.sh coffeeco       # stop it (scripts/stop.sh alone stops Prego)
scripts/create-admin.sh coffeeco --reset         # a new admin password for that shop
scripts/make_admin.sh --shop coffeeco <username> # grant admin in that shop
```

A shop other than Prego never touches Prego's local data, so both can run at once. Its port (8100-8199) is worked out
from the name, so it is the same every time, and `start.sh` prints it. On a shop's first start it creates the `admin`
account with a random password and prints it once. A new local shop starts with Prego's current menu. The start-up line
(`[prego] shop: ... | database: ...`) in `data/<shop>/app.log` shows which shop and database it is using.

## Deploy

```
deploy/deploy.sh pregocafe
```

The **shop name is required** (`pregocafe` for Prego). Nothing in `deploy/` runs without one. All shops share one
Google project, and each shop's Google Cloud names (project, region, Cloud Run service, bucket, service account and
the three secrets) are in `shops/<shop>.deploy.env`; the scripts read them from there and **ignore** any
`PROJECT_ID`, `SERVICE` or `BUCKET` left in your shell. Before it changes anything the script lists the shop,
project, service, bucket and secrets it will use and asks for a yes (`--yes` skips the question). It also refuses to
go on if a Cloud Run service with that name is already running a different shop, and refuses to load a shop whose
names match another shop's in the same project (a copied file with forgotten edits). Prego's file keeps the names
Prego has always had, so deploying Prego is unchanged apart from the shop name on the command line.

Needs the `gcloud` command-line tool, signed in. It is safe to run again: it updates the existing service
and keeps the data. It first takes a backup of the live database copy by running
`deploy/backup-db.sh pregocafe` (one copy, kept in the bucket as `backups/latest`) and refuses to deploy if that
script is missing or fails. You can also run the backup by itself any time before a risky change.

Right after a good backup it runs `deploy/trim-generations.sh pregocafe --yes`. Litestream starts a new "generation" folder
each time the app restarts, and hundreds of them made the backup slow; the script keeps the **newest 3** and removes
the rest (it refuses to delete unless a backup exists, never touches the newest 3, and a failure there does not stop
the deploy). Run `deploy/trim-generations.sh pregocafe` by itself for a dry run that shows what it would remove.

Two more checks wrap the deploy (`deploy/check-db.sh pregocafe before|after`, read-only). **Before** the build it notes how many users and
orders the live site holds (from the app's last start-up log line) and which revision is serving. **After** the
deploy it wakes the new revision, waits for it to report what it loaded, and compares: it **fails** if orders went
down, if every user vanished, if the new version never reports in, or if the sign-in page is not 200, and it then prints
the exact command to roll back to the previous revision plus where the backup is. A smaller user count is only a
warning (customers can delete their own accounts). The app itself also refuses to start with an empty database when a
backup exists (`deploy/container-start.sh`).

`deploy/undeploy.sh pregocafe` removes the service (it has a safety lock).

### Plans: Starter and Plus

Every shop is on a **plan**. It decides which paid features the shop has. There are two:

| Plan (file value) | Shown to admins as | What it includes |
|---|---|---|
| `standard` (the default) | **Starter plan** | Everything except menu prices. The Menu & Prices tab is there, the price boxes and the on/off switch are greyed out with "Available on Plus. Contact us to upgrade.", and the server refuses to save or show prices. Editing the milk, flavour and extra lists still works. |
| `plus` | **Plus plan** | Menu prices: set a price for every drink size, milk, flavour and extra, then switch them on. |

Admins see the plan as a small badge under "Get directions" on the Home page (customers never see it).

**To put a shop on Plus (the normal way):**

1. Open `shops/<shop>.json` and add one line, for example next to `description`:
   `"plan": "plus",`  (use `"standard"` to go back; leave the line out and the shop is Starter).
2. Commit and push, then deploy as usual: `deploy/deploy.sh pregocafe`.
3. Sign in as an admin and check the Home page badge says **Plus plan** and the price boxes on Menu & Prices are no
   longer greyed out.

Turning Plus on does **not** turn prices on. Prices stay hidden from customers and staff until the shop has set every
price and switched them on in Menu & Prices (the switch stays locked until nothing is missing).

**One-off override.** `PLAN=plus deploy/deploy.sh pregocafe` sets the plan for that deploy without editing the file. It is not
remembered: the next deploy without `PLAN=...` goes back to the shop file. For a permanent change edit the file.
To try Plus on your own computer: `PLAN=plus ./scripts/start.sh` (this never touches the live site).

**Going back to Starter** hides prices at once everywhere (menu, orders, favourites). The prices and the on/off
choice are kept, so putting the shop back on Plus shows prices again straight away if the switch was on. Turn the
switch off in Menu & Prices first if that is not what you want. A plan that is not `standard` or `plus` stops the
app from starting, with a clear message, so a typo cannot silently change what a shop gets.

### Morning reminders (one-off setup after a deploy)

Reminders are sent by a Google Cloud Scheduler job that calls a protected address on the app each morning
(`/internal/send-reminders`, which needs the secret `prego-reminder-token` that `deploy.sh` creates). The job lives
in Sydney (`australia-southeast1`, because Cloud Scheduler is not offered in Melbourne) and calls the Melbourne app.
Until the job exists, nobody is sent a reminder. Customers only get one if they switched it on themselves.

**Set up, change the time, pause, resume, remove** (run from the project folder):

```
deploy/reminder-job.sh pregocafe            # create the job, or update it after changing shops/<shop>.json (time/days)
deploy/reminder-job.sh pregocafe --pause    # stop sending reminders (customers' settings are kept)
deploy/reminder-job.sh pregocafe --resume   # start sending again
deploy/reminder-job.sh pregocafe --delete   # remove the job completely (run it without options to create it again)

# 'Order still waiting' re-alerts to the ADMIN phones (2 and 5 minutes after an order, while it is pending). One-off after deploy:
deploy/repeat-alerts-job.sh pregocafe            # create/update the job (every minute during opening hours)
deploy/repeat-alerts-job.sh pregocafe --pause    # stop the re-alerts
deploy/repeat-alerts-job.sh pregocafe --resume
deploy/repeat-alerts-job.sh pregocafe --delete
```

Check it or run it now (a run only sends inside the reminder window after the set time, and nobody gets
more than one a day):

```
gcloud scheduler jobs describe prego-cafe-morning-reminders --location australia-southeast1 --project my-project-for-pas
gcloud scheduler jobs run      prego-cafe-morning-reminders --location australia-southeast1 --project my-project-for-pas
gcloud run services logs read prego-cafe --region australia-southeast2 --project my-project-for-pas | grep "reminders:"
```

The log line reads `[prego] reminders: N sent, N failed, N eligible`. A paused job still counts as one of the 3 free
jobs. Cost: Cloud Scheduler gives 3 free jobs per billing account, then about $0.10 a job a month.
To stop reminders for one customer, they switch it off on their Alerts page. To stop them for everyone
straight away, use `--pause`.

## Adding another shop

Everything that is specific to one shop and is not code lives in a settings file and an image folder:

- `shops/<shop>.json` - the shop's name, the welcome text on the home page, and the footer (address and phone).
  Copy `shops/pregocafe.json` and change the values.
- `static/<static_dir>/` - the shop's images. The settings file names the folder (`static_dir`) and the
  logo file (`logo`). The Home Screen and notification icons go in `static/<static_dir>/icons/` as
  `icon-192.png`, `icon-512.png` and `apple-touch-icon.png`.

Choose the shop on the command line: `deploy/deploy.sh <shop>` (there is no default). The app checks the
settings file when it starts and refuses to run, with a clear message, if it is missing or incomplete. The start-up
line shows which shop it is running (`[prego] shop: ...`).

Optional: `plan` (`"standard"` or `"plus"`, default `"standard"`) decides which paid features the shop has. See
"Plans: Starter and Plus" under Deploy.

Optional: `hours` (`open` and `close` such as `"04:30"` and `"16:30"`, Melbourne time, same day; optional `days`)
stops customers ordering outside those hours. Leave it out and the shop is always open.

Optional: `reminders` (`time` such as `"08:00"` and `days` such as `["Mon", "Tue", "Wed", "Thu", "Fri"]`,
Melbourne time; defaults to 8:00 on weekdays) sets when the morning reminder goes out.

Optional lines: `welcome.note` (the short note under the welcome buttons and on Place Order, e.g.
"Pay at pick up only") and `footer.powered_by` (`true` shows the small "Powered by Pick Me Up" logo
in the footer).

The settings file also sets the page titles, the Home Screen app name (`name`, `short_name`, `description`) and
the icons. Not yet in it (still written into the code): the colours (`theme_color` / `background_color`), the
drink menu (still seeded from `menu.py`; `shops/pregocafe.menu.json` is a reference copy of the current shop's menu
for the future, not read by the app yet), and the Melbourne time zone.
A new shop also needs `shops/<shop>.deploy.env`: copy `shops/new-shop.deploy.env.example` and replace `<shop>` on every
line. All shops share one Google project, so the service, bucket, service account and secret names must all be
different from every other shop's; the scripts refuse a clash. Then `deploy/deploy.sh <shop>`.
The full plan and checklist are in `docs/new-shop-plan.md`.

## Tests

Run the tests after every code change. They use a throwaway database (never `data/prego.db`) and take about 2 seconds.

```bash
.venv/bin/python -m pip install -r requirements-dev.txt   # once (a plain pip install fails on Homebrew Python)
./run-tests.sh                                            # or: .venv/bin/python -m pytest
```

Each test prints PASSED or FAILED, followed by an overall PASS/FAIL line.

## Notes

- Database timestamps are UTC; everything shown to people is Melbourne time.
- Cloud Run logs are in UTC (Melbourne is UTC+11 in summer).
- Single writer: the service is limited to one instance because SQLite has one writer.
- The site answers `/favicon.ico`, `/apple-touch-icon.png` and `/.well-known/assetlinks.json` (an empty list) at its root,
  because browsers and Android ask for them.
