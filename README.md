<p align="center"><img src="pick-me-up.jpeg" alt="Pick Me Up" width="200"></p>

# pickmeup

Order-taking web app for **Prego Espresso Bar** (the customer-facing name is *Prego Cafe*).
Customers register at the store, build their drinks on their phone and place orders; staff see
orders arrive, get alerted, and mark them done.

Mobile-first, installable to the phone's Home Screen.

## What it does

**Customers**
- Register and sign in, change their own password.
- Build a drink (size, milk, sugar, flavour, extras), place an order, re-order past orders.
- Favourites, including one marked "my usual" with a one-tap order button on the welcome page.
- See their orders and get an "your order is ready" notice.
- Suggestion Box (200 characters, 5 a day); staff mark each Implemented or Rejected.
- Opening hours: outside the hours set in the shop's settings file, customers cannot order (a "We are closed"
  banner shows and the server refuses orders); staff can still order. Prego: 4:30 am to 4:30 pm.
- Optional morning reminder (**off until the customer turns it on**, on the Alerts page): a phone notification at
  the shop's reminder time to order their usual. Only sent to customers who opted in, have a usual set and have
  not ordered today; never more than one a day, and none while ordering is paused. iPhones need the Home Screen
  app first (the page explains how).
- Optional "your order is ready" phone notification (also **off by default**, same Alerts page), sent once when
  staff mark the order done.
- A public Privacy page (linked from the footer and the register page): what is kept, who sees it, how to delete it.
- An "Add to Home Screen" button in the header (also on the sign-in and register pages) with steps for
  iPhone and Android; it hides itself once the site is opened from the Home Screen.
- No online payment: the home and Place Order pages say "Pay at pick up only".

**Staff (admin accounts)**
- Live order list with mark-as-done, an on-screen pop-up and chime, and **phone push
  notifications** (work when the phone is locked; Android, and iPhone from the Home Screen icon).
  If notifications are blocked in the browser, the Alerts page explains how to allow them on that device
  (iPhone, Android or computer); private / Incognito windows never allow them.
- Today so far on the Admin page: orders, drinks and new customers.
- Pause ordering (with a message customers see), customers list (newest first, with joined and last-order dates)
  with temporary-password reset, analytics, a QR-code poster for the shop.

**Safety**
- Passwords are hashed (PBKDF2), minimum 8 characters, common passwords refused.
- Too many wrong passwords from one address blocks it for 15 minutes.
- One customer can have 3 orders waiting and 10 an hour (staff are exempt).
- Browser safety headers, HTTPS-only cookies, admin pages require an admin.

## How it is built

- Python / Flask, a single SQLite database, plain JavaScript (no build step).
- Runs on Google Cloud Run (one instance, scales to zero). Litestream copies the database to a
  Cloud Storage bucket continuously and restores it on start-up, so orders and users survive
  restarts and deploys.
  If the bucket holds a backup but nothing could be restored, the container refuses to start instead of opening
  a blank database (`deploy/container-start.sh`); a brand-new shop with an empty bucket starts normally.
- Phone notifications use Web Push (free, no SMS service). The signing key is created on first use
  and stored in the database's `settings` table.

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
random password, `make_admin.sh <user>` grants or removes admin, `backup-db.sh` runs the backup, and
`PregoCafe/monthly_cost.py` estimates the month's Google Cloud cost.

Do not leave `PREGO_DATA_DIR` set in your shell. It points the app at a different database. On start-up
the app prints which shop and database it is using (`[prego] shop: ... | database: ... (N users, N orders)`) and warns loudly
if the folder is not the standard one.

## Deploy

```
deploy/deploy.sh
```

Needs the `gcloud` command-line tool, signed in. It is safe to run again: it updates the existing service
and keeps the data. It first takes a backup of the live database copy by running
`deploy/backup-db.sh` (one copy, kept in the bucket as `backups/latest`) and refuses to deploy if that
script is missing or fails. You can also run the backup by itself any time before a risky change.

`deploy/undeploy.sh` removes the service (it has a safety lock).

### Morning reminders (one-off setup after a deploy)

Reminders are sent by a Google Cloud Scheduler job that calls a protected address on the app each morning
(`/internal/send-reminders`, which needs the secret `prego-reminder-token` that `deploy.sh` creates). The job lives
in Sydney (`australia-southeast1`, because Cloud Scheduler is not offered in Melbourne) and calls the Melbourne app.
Until the job exists, nobody is sent a reminder. Customers only get one if they switched it on themselves.

**Set up, change the time, pause, resume, remove** (run from the project folder):

```
deploy/reminder-job.sh            # create the job, or update it after changing shops/<shop>.json (time/days)
deploy/reminder-job.sh --pause    # stop sending reminders (customers' settings are kept)
deploy/reminder-job.sh --resume   # start sending again
deploy/reminder-job.sh --delete   # remove the job completely (run it without options to create it again)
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

Choose the shop with the `SHOP` setting: `SHOP=<shop> deploy/deploy.sh` (default `pregocafe`). The app checks the
settings file when it starts and refuses to run, with a clear message, if it is missing or incomplete. The start-up
line shows which shop it is running (`[prego] shop: ...`).

Optional: `hours` (`open` and `close` such as `"04:30"` and `"16:30"`, Melbourne time, same day; optional `days`)
stops customers ordering outside those hours. Leave it out and the shop is always open.

Optional: `reminders` (`time` such as `"08:00"` and `days` such as `["Mon", "Tue", "Wed", "Thu", "Fri"]`,
Melbourne time; defaults to 8:00 on weekdays) sets when the morning reminder goes out.

Optional lines: `welcome.note` (the short note under the welcome buttons and on Place Order, e.g.
"Pay at pick up only") and `footer.powered_by` (`true` shows the small "Powered by Pick Me Up" logo
in the footer).

The settings file also sets the page titles, the Home Screen app name (`name`, `short_name`, `description`) and
the icons. Not yet in it (still written into the code): the colours (`theme_color` / `background_color`), the
drink menu (still seeded from `menu.py`; `shops/pregocafe.menu.json` is a reference copy of Prego's menu
for the future, not read by the app yet), and the Melbourne time zone.
A new shop also needs its own Google Cloud project (or a different `SERVICE`, `BUCKET` and secret names).
The full plan, including what to change in `deploy.sh` for a second shop, is in `docs/new-shop-plan.md`.

## Notes

- Database timestamps are UTC; everything shown to people is Melbourne time.
- Cloud Run logs are in UTC (Melbourne is UTC+11 in summer).
- Single writer: the service is limited to one instance because SQLite has one writer.
