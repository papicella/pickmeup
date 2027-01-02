# App architecture

How the Pick Me Up ordering app works, how the pieces fit together, and how the code is organised.
It is written for a developer picking the project up for the first time. The diagrams use
[Mermaid](https://mermaid.js.org/), which GitHub draws automatically.

The first shop running on it is a coffee shop ("Prego Cafe"), but everything shop-specific lives in a settings
file, so the same code serves any shop (see [Shops and configuration](#6-shops-and-configuration)).

> Companion documents: [`README.md`](README.md) (running it), [`docs/pickmeup-customers.md`](docs/pickmeup-customers.md)
> and [`docs/pickmeup-staff.md`](docs/pickmeup-staff.md) (user guides), [`docs/new-shop-plan.md`](docs/new-shop-plan.md)
> (adding a shop, including the free trial), [`docs/business-plan.md`](docs/business-plan.md).

---

## Contents

1. [What the app does](#1-what-the-app-does)
2. [Technology at a glance](#2-technology-at-a-glance)
3. [Repository layout](#3-repository-layout)
4. [Runtime architecture](#4-runtime-architecture)
5. [Anatomy of a request](#5-anatomy-of-a-request)
6. [Shops and configuration](#6-shops-and-configuration)
7. [The database](#7-the-database)
8. [Authentication, roles and security](#8-authentication-roles-and-security)
9. [Core flows](#9-core-flows)
10. [Notifications and alerts](#10-notifications-and-alerts)
11. [The front end](#11-the-front-end)
12. [HTTP routes](#12-http-routes)
13. [Time and dates](#13-time-and-dates)
14. [Deploying and running](#14-deploying-and-running)
15. [Logging](#15-logging)
16. [Design decisions and trade-offs](#16-design-decisions-and-trade-offs)
17. [Known limitations and where to extend](#17-known-limitations-and-where-to-extend)

---

## 1. What the app does

A mobile-first web app that lets a shop's customers order drinks ahead and lets the staff see and finish those orders.
Customers pay at pick up; **no payment is taken in the app**.

| Role | What they can do |
|---|---|
| **Customer** | Register and sign in (the mobile number is optional), build a drink (size, milk, flavour, sugar, extras, ...) or pick food, place an order, save favourites and mark one as "my usual", re-order, see order status and history, get a "your order is ready" notice, collect loyalty stamps and use a free drink, leave suggestions, delete their account. |
| **Staff / admin** | Everything a customer can, plus: see pending orders arrive with an alert (chime and phone push) on the Orders page or the full-screen **Counter** screen, mark orders done (with undo), see customers, reset passwords, pause ordering, post a shop message, edit the menu (add, rename, remove and reorder drinks and food; edit milks, flavours and extras), set prices, switch the loyalty card on, choose the shop's colour theme, see analytics, print a QR poster. |

It is installed to a phone's Home Screen as a Progressive Web App (PWA), which is also what makes phone
notifications possible.

**Plans.** Each shop has a plan, `standard` ("Starter") or `plus`, set in its settings file. Everything above works on
both except the **Plus features**: menu prices (customers see totals) and the loyalty card. Both are also off until the
owner switches them on. A shop can additionally have a **free trial** (`trial_ends`), which gives it every Plus feature
until that date; see [section 9.10](#910-free-trial).

---

## 2. Technology at a glance

| Layer | Choice | Notes |
|---|---|---|
| Language / framework | Python 3.12, **Flask** | One file of routes (`app.py`) plus small modules: `menu.py`, `prices.py`, `loyalty.py`, `trial.py`. |
| Templates | Jinja2, server-rendered pages | `templates/`. |
| Front end | Plain **JavaScript, no framework, no build step** | One small script per page in `static/`. |
| Database | **SQLite** (a single file) | Raw SQL through Python's `sqlite3`; no ORM. |
| Database durability | **Litestream** | Streams every change to a Google Cloud Storage bucket and restores it on start. |
| Hosting | **Google Cloud Run** (Melbourne, `australia-southeast2`) | Scales to zero. Exactly one instance at a time. |
| App server | **gunicorn**, 1 worker, 8 threads | See [why one worker](#why-one-instance-and-one-worker). |
| Push notifications | **Web Push** (VAPID) through `pywebpush` | Phones, even when locked. |
| Scheduled job | **Cloud Scheduler** | Calls the morning-reminder endpoint. |
| Secrets | **Secret Manager** | Session key, first admin password, reminder token. |
| QR codes | `segno` | The printable QR poster. |

Python dependencies (`requirements.txt`): `Flask`, `gunicorn`, `tzdata`, `segno`, `pywebpush`, `Pillow` (draws the launch screens).

---

## 3. Repository layout

```
.
├── app.py                 Flask app: config, schema + migrations, auth, every route, push, reminders (~2,550 lines)
├── menu.py                Menu tables, one-off menu migrations/seed data, get_menu() (~415 lines)
├── prices.py              Plus feature: menu prices and the rules behind the admin Prices tab (also menu editing helpers)
├── loyalty.py             Plus feature: the loyalty card (stamps counted from orders, free drink)
├── trial.py               Free trial: trial_ends date -> Plus features, 14-day grace, then customers paused
├── requirements.txt
├── Dockerfile             python:3.12-slim + the litestream binary; CMD is deploy/container-start.sh
├── shops/
│   ├── pregocafe.json     Everything shop-specific: name, welcome text, hours, reminders, footer, logo, theme, plan, trial_ends
│   ├── pregocafe.deploy.env  The Google Cloud names for this shop (project, service, bucket, service account, secrets); read by deploy/*.sh
│   ├── new-shop.deploy.env.example  Template for a new shop's .deploy.env
│   └── pregocafe.menu.json  Reference menu for a new shop (not read by the app yet; see section 17)
├── templates/             Jinja pages: base.html (layout + shared scripts) and one file per page
├── static/
│   ├── style.css          All styling; colour variables at the top
│   ├── themes/            One colour file per look (lightcoffee, sage, midnight, teal, gunmetal, plum, ocean, darkroast, royal, ruby, terracotta, forest, charcoal, deepmidnight, black, tangerine)
│   ├── *.js               One script per page, plus shared helpers (see section 11)
│   ├── sw.js              Service worker (push notifications)
│   └── pregocafe/         This shop's logo and Home Screen icons
├── deploy/
│   ├── deploy.sh <shop>   One-command deploy to Cloud Run (also backs up first); every deploy/ script needs a shop name
│   ├── shop-env.sh        Sourced by the others: loads shops/<shop>.deploy.env and refuses a missing or clashing shop
│   ├── container-start.sh Container entry point: restore DB, then run the app under Litestream
│   ├── backup-db.sh, trim-generations.sh, check-db.sh, reminder-job.sh, repeat-alerts-job.sh, undeploy.sh
├── scripts/               Local helpers: start.sh / stop.sh, create-admin.sh, make_admin.sh, demo.sh (a separate demo shop on port 8010), ...
├── tests/                 pytest suite (about 330 tests); run it with ./run-tests.sh
├── docs/                  User guides (customers, staff), business plan, new-shop plan, leave-behind flyer, social images, videos
└── data/                  Local database, secret key, pid and log (git-ignored)
```

`app.py` is deliberately a single module. Sections are marked with `# ----------` comments in the order the
application reads: configuration, database, auth, pages and APIs, notifications, reminders, analytics, start-up.

---

## 4. Runtime architecture

```mermaid
flowchart LR
    subgraph Phones["Customer and staff phones (PWA)"]
        B["Browser / installed app<br/>HTML + vanilla JS"]
        SW["Service worker (sw.js)"]
    end

    subgraph GCP["Google Cloud (project, region australia-southeast2)"]
        subgraph CR["Cloud Run service: one instance, scale to zero"]
            G["gunicorn<br/>1 worker, 8 threads"]
            F["Flask app (app.py)"]
            DB[("SQLite file<br/>/app/data/prego.db")]
            L["Litestream<br/>(wraps gunicorn)"]
        end
        GCS[("Cloud Storage bucket<br/>database copy, versioned")]
        SM["Secret Manager<br/>SECRET_KEY, ADMIN_PASSWORD, REMINDER_TOKEN"]
        CS["Cloud Scheduler<br/>(morning reminders)"]
        CB["Cloud Build<br/>(builds the container on deploy)"]
    end

    PUSH["Browser push services<br/>(Google FCM, Apple, Mozilla)"]

    B -- "HTTPS pages + JSON API" --> G
    G --> F
    F <--> DB
    L -- "streams every change" --> GCS
    GCS -- "restore on start" --> L
    SM -. "env vars at start" .-> F
    CS -- "POST /internal/send-reminders<br/>+ shared token" --> F
    F -- "Web Push (VAPID)" --> PUSH
    PUSH --> SW
    SW -- "shows notification" --> B
    CB -. "image" .-> CR
```

### Why one instance and one worker

SQLite allows only one writer at a time and lives on the container's local disk, which Cloud Run throws away when
the instance stops. The design follows from those two facts:

- `--max-instances 1`, so there is only ever one copy of the database being written.
- gunicorn runs **1 worker with 8 threads**, so there is one process holding the file (threads share it safely;
  each request opens its own short-lived connection).
- **Litestream** runs the app as a child process (`litestream replicate -exec ...`). It copies every change to the
  bucket as it happens, and does a final sync on shutdown.
- `--no-cpu-throttling` keeps CPU allocated while the instance is up so that replication and background push
  threads keep running between requests.
- `--min-instances 0` lets it scale to zero when idle, which keeps running cost close to nothing. The next request
  pays a cold start (a few seconds) while the database is restored from the bucket.

### Start-up sequence

```mermaid
sequenceDiagram
    autonumber
    participant CR as Cloud Run
    participant CS as container-start.sh
    participant LS as Litestream
    participant GCS as Storage bucket
    participant APP as gunicorn + Flask

    CR->>CS: start container
    CS->>LS: litestream restore -if-db-not-exists -if-replica-exists
    LS->>GCS: fetch latest copy
    GCS-->>LS: database snapshot + WAL
    LS-->>CS: /app/data/prego.db
    alt bucket has data but nothing restored
        CS-->>CR: STOP (exit 1): never start with a blank database
    else restored, or brand-new shop with an empty bucket
        CS->>LS: litestream replicate -exec "gunicorn app:app"
        LS->>APP: run app
        APP->>APP: init_db() (create/migrate tables), bootstrap_admin(), announce_database()
        APP-->>CR: listening on $PORT
    end
```

The "STOP" branch is a safety net: starting against an empty database would look like a live site with no
customers or orders, and the next replication would overwrite the good copy in the bucket. Refusing to start keeps
the data safe until someone fixes the cause.

---

## 5. Anatomy of a request

Every request passes through the same Flask hooks, in this order:

```mermaid
flowchart TD
    R["Request"] --> PF["ProxyFix<br/>real client IP, https, host from Cloud Run headers"]
    PF --> BR1["before_request: load_user()<br/>read user id from the signed session cookie,<br/>SELECT the user row, reject if password version changed"]
    BR1 --> BR2["before_request: force_password_change()<br/>if staff reset the password, send to /change-password"]
    BR2 --> V{"Route decorator"}
    V -- "@login_required" --> LR{"signed in?"}
    V -- "@admin_required" --> AR{"signed in and is_admin?"}
    LR -- no --> LRN["/api/*: JSON 401 'signed_out'<br/>pages: redirect to /login"]
    AR -- no --> ARN["403 Admins only"]
    LR -- yes --> H["View function<br/>(reads/writes SQLite through get_db())"]
    AR -- yes --> H
    H --> CP["context processors add shop, theme, today, ordering<br/>and (staff only) the trial notice to the template"]
    CP --> AF["after_request: no_cache()<br/>Cache-Control no-store for signed-in users, security headers"]
    AF --> T["teardown: close_db()<br/>close the per-request connection"]
```

Key points:

- **`g.user`** is the signed-in user's database row (or `None`), set once per request by `load_user()`. Views and
  templates read it directly.
- **`get_db()`** opens a SQLite connection the first time a request needs one, stores it on `g`, and
  `close_db()` closes it when the request ends. There is no connection pool and none is needed.
- **API calls from the page's JavaScript** that arrive after the session ended get a JSON `401` with
  `"signed_out": true`, so the page can stop polling and show a "please sign in" notice instead of silently failing.
- Background threads (push, reminders) **cannot use `g`** because they run outside a request. They open their
  own connection (`sqlite3.connect(DB_PATH)`) and close it when finished.

---

## 6. Shops and configuration

One codebase serves many shops. A shop is defined by **`shops/<name>.json`** and chosen at start-up with the
`SHOP` environment variable (default `pregocafe` when running locally; `deploy/deploy.sh` always needs the shop name). `load_shop()` validates the file at import time and **refuses to
start** with a clear message if anything is missing (wrong logo path, missing icon, bad JSON), so the app never runs
as the wrong shop.

What the settings file holds:

| Key | Purpose |
|---|---|
| `name`, `short_name`, `full_name`, `description` | Names used in headers, titles, the Home Screen label |
| `static_dir`, `logo` | Folder under `static/` holding this shop's logo and `icons/` |
| `welcome` | Greeting, title, question and the "pay at pick up" note on Home |
| `timezone` | The shop's clock, a name such as `Australia/Brisbane` (optional; missing = `Australia/Melbourne`). An unknown name stops the app at start |
| `hours` | Opening days and times (the shop's time) used to close ordering and to say when the shop reopens. Admins can override these in Settings > Shop Hours (weekly, saved as the `shop_hours` setting) and for single dates (`hours_special`: `{"YYYY-MM-DD": [open_min, close_min] or null}`, set with `POST /admin/api/hours/special`). `day_hours()` picks the hours for a date: a one-day change first, then the weekday's hours |
| `reminders` | Time and days for the optional morning reminder |
| `footer` | Address lines and phone number |
| `theme` | **Required.** The default colour look, one of the curated list in `THEMES` (`app.py`) and a file in `static/themes/`. The owner can pick another in Settings; that choice is stored in the `settings` table and wins |
| `plan` | `standard` (default) or `plus`; decides whether the Plus features exist for this shop |
| `trial_ends` | Optional last free day, `YYYY-MM-DD`. See [9.10](#910-free-trial) |

Templates see the validated settings as `shop` (injected by a context processor).

Environment variables read by the app:

| Variable | Used for | Where it comes from |
|---|---|---|
| `SHOP` | Which `shops/<name>.json` to load | `deploy.sh <shop>` |
| `PREGO_DATA_DIR` | Where the database and local key live (`/app/data` in the container) | Dockerfile; override locally for tests |
| `SECRET_KEY` | Signs session cookies | Secret Manager (locally: generated once into `data/secret.key`) |
| `ADMIN_PASSWORD` | Creates the first `admin` account on a brand-new database | Secret Manager |
| `REMINDER_TOKEN` | Shared secret protecting `/internal/send-reminders` and `/internal/repeat-alerts` | Secret Manager |
| `PLAN` | One-off override of the shop file's `plan` | Optional, at deploy |
| `TRIAL_ENDS` | Free-trial last day (`YYYY-MM-DD`); wins over `trial_ends` in the shop file | Optional, at deploy |
| `COOKIE_SECURE` | Mark the session cookie HTTPS-only | `deploy.sh` (`1`) |
| `REPLICA_URL` | Litestream bucket path (`gcs://<bucket>/prego`) | `deploy.sh` |
| `PORT` | Port to listen on | Cloud Run |

A deliberate safety feature: `announce_database()` prints which database file and how many users and orders it
holds at every start, and prints a loud warning if `PREGO_DATA_DIR` points somewhere unusual. A leftover
environment variable from testing is the easiest way to look at the wrong data.

---

## 7. The database

### How the code talks to it

- Plain SQL strings with **`?` placeholders** passed to `sqlite3`. All values are bound parameters; no SQL is built
  by string-joining user input (the one place that builds an `IN (...)` list generates only `?` marks).
- Rows come back as `sqlite3.Row`, so columns are read by name (`row["status"]`).
- Writes are explicit: the code calls `db.commit()` after a change. There is no ORM, no migration framework, and no
  repository layer; each route runs the queries it needs.
- A typical read inside a view:

  ```python
  db = get_db()                                  # per-request connection stored on flask.g
  rows = db.execute(
      "SELECT * FROM orders WHERE user_id=? ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
      (g.user["id"], per_page, offset)).fetchall()
  ```

- Background work (push notifications, morning reminders) opens its own connection with
  `sqlite3.connect(DB_PATH)` inside `with closing(...)`.

### Schema

```mermaid
erDiagram
    users ||--o{ orders : places
    users ||--o{ favorites : saves
    users ||--o{ suggestions : writes
    users ||--o{ push_subscriptions : "has devices"
    orders ||--|{ order_items : contains
    order_items ||--o{ order_item_extras : has
    categories ||--o{ products : groups
    products ||--o{ product_sizes : "offered in"
    sizes ||--o{ product_sizes : "used by"
    products ||--o{ product_extras : allows
    extras ||--o{ product_extras : "used by"
    order_items }o--o| products : "product_id (nullable)"
    order_items }o--o| sizes : "size_id (nullable)"

    users {
        int id PK
        text username "unique, case-insensitive"
        text password_hash
        text name
        text mobile "optional at sign-up: blank is saved as an empty string; admins have none"
        int is_admin
        int alerts_enabled "admin order alerts"
        int must_change_password
        int pw_version "bumped on every password change"
        int reminder_on
        int ready_push_on
        text reminder_last
        text created_at "UTC"
    }
    orders {
        int id PK
        int user_id FK
        text items "text summary, kept for old rows"
        text status "new or done"
        text comments
        int free_drink "1 = this order uses a loyalty free drink"
        text created_at "UTC"
        text completed_at "UTC"
        int completed_by FK
        int customer_seen
    }
    order_items {
        int id PK
        int order_id FK
        int product_id "may be null"
        text product_name "copied at order time"
        text size_name "copied"
        text milk_type_name "copied"
        int quantity
        int line_cents "price saved with the line; null = none (prices off or not set)"
        int food_id "set on a food line"
    }
    favorites {
        int id PK
        int user_id FK
        text name "unique per user"
        text items_json "ids only"
        int is_usual "one per user"
    }
    push_subscriptions {
        int id PK
        int user_id FK
        text endpoint "unique"
        text p256dh
        text auth
    }
```

Other tables: `settings` (key/value switches and secrets), `login_failures` (rate limiting),
`suggestions`, the menu tables (`categories`, `products`, `sizes`, `product_sizes`, `product_extras`, `food_items`, `menu_sections`) and
lookup tables (`milk_types`, `milk_amounts`, `sugar_options`, `flavour_options`, `extras`), `order_item_extras`,
`menu_migrations` (which one-off menu changes have been applied) and `owner_numbers` (created, but not used by the
current code).

Design points worth knowing:

- **Orders snapshot names.** `order_items` copies `product_name`, `size_name`, milk, sugar, flavour and extra
  *names* at the moment the order is placed. History therefore never changes if the menu is edited or a product is
  removed, and `product_id`/`size_id` can be null on old rows. (Re-ordering needs the ids, so an old row without
  them can't be re-ordered.)
- **Favourites store ids, not names**, in `items_json`. They are re-validated against the live menu every time they
  are used, so a drink that has since been removed makes the favourite show as unavailable rather than ordering
  something stale.
- **`settings`** is a small key/value table: `ordering_paused`, `pause_message`, the shop message, `theme`,
  `prices_enabled`, `loyalty_enabled`, `loyalty_target`, `loyalty_since`, `pickup_times` (on/off), `pill_order` (JSON list of pill keys) and `pickup_slot_cap`
  (most booked orders per 5-minute pickup slot, 30 by default, set by an admin only while pickup times are on; the server
  refuses a full slot for customers, staff can still book it, and the check and the save run under `PICKUP_LOCK`), and the
  generated VAPID push key pair (`vapid_private_pem`).
- **Prices are stored but hidden by default.** `product_sizes.price_cents`, `food_items.price_cents` and the add-on
  `add_on_cents` on `milk_types`, `flavour_options` and `extras` hold whole cents (GST-inclusive; `NULL` = not set,
  `0` = free). `menu.get_menu()` includes them only when prices are visible (Plus plan and the owner's switch on), and
  the price of each order line is saved in `order_items.line_cents` when the order is placed. See [9.8](#98-prices-and-totals).
- **Mobile numbers are optional at sign-up.** Blank is stored as `""` (the column stays `NOT NULL`, so no table
  change); `show_mobile()` displays "no number" for a customer and "admin" for staff.

### Creating and migrating the schema

There is no separate migration tool. On every start, **`init_db()`** runs (in `app.py` at import time):

1. `executescript(SCHEMA)` creates any missing tables (`CREATE TABLE IF NOT EXISTS`).
2. `executescript(menu.MENU_SCHEMA)` creates the menu and order-item tables.
3. A series of small, idempotent **menu migrations** in `menu.py` (`seed_menu`, `add_iced_drinks`, `add_extra_shot`,
   `add_weak`, `add_piccolo`, ...). Each checks the `menu_migrations` table and records its name once applied.
4. **Column migrations**: it reads `PRAGMA table_info(<table>)` and runs `ALTER TABLE ... ADD COLUMN` for any column
   that is missing (for example `alerts_enabled`, `must_change_password`, `pw_version`, `completed_by`,
   `customer_seen`, `is_usual`, `free_drink`, `line_cents`, `food_id`, and `add_on_cents` in `menu.py`). Old rows get safe defaults.
5. Indexes are created last, because they may use columns the previous step just added.

This means a deploy that adds a column migrates the live database automatically the first time the new version
starts, and the same code can start against an empty database, an old one, or a current one.

### Concurrency

SQLite serialises writers. The app relies on that, on a single worker process, and on `max-instances 1`.
Requests are short, so contention is negligible at cafe volumes. Counting queries are covered by indexes
(`idx_orders_user`, `idx_orders_status_completed`, `idx_orders_user_status`, `idx_items_order`,
`idx_login_failures`) so list pages stay quick as history grows.

---

## 8. Authentication, roles and security

**Sessions.** Flask's signed cookie session (`SECRET_KEY`), `HttpOnly`, `SameSite=Lax`, `Secure` in the cloud,
lifetime **7 days for staff, 2 hours for customers**, counted from the last visit (`ShopSessions` in `app.py`; the cookie's `adm` and `ts` fields drive it, and `load_user()` also signs out a customer idle over 2 hours even if the old cookie is replayed). The cookie holds the user id, a `pwv` number, and those two fields.

**Signing out other devices.** `users.pw_version` goes up on every password change or staff reset. `load_user()`
compares it with the `pwv` stored in the cookie and clears the session on a mismatch, so a changed password
signs out every other device.

**Roles.** One flag, `users.is_admin`. `@login_required` guards customer routes; `@admin_required` guards staff
routes (everything under `/admin/...`, `/customers`, `/settings` and so on) and returns 403 for non-admins.
Customer APIs always scope data by `g.user["id"]` (for example `WHERE user_id=?`), never by an id from the request,
so one customer cannot read another's orders, favourites or analytics.

**Passwords.** Hashed with PBKDF2-SHA256 (`werkzeug`). `password_problem()` enforces a minimum length (8) and rejects a
list of common passwords, single-character repeats, and a password equal to the username. Staff can reset a customer's password; that sets
`must_change_password`, and `force_password_change()` then blocks every other page until the customer chooses their own.

**Rate limiting.** `login_failures` records failed attempts by scope (`login:<ip>|<username>`, `ip:<ip>`,
`pw:<user id>`). Over the limit (5 per account and IP, 20 per IP, 5 for password checks in 15 minutes), the request is
refused with 429 before the password is even checked. Successful sign-in clears the account's count. Old rows
are purged on each failure. Separately, `order_limit_reply()` caps a customer at 3 orders waiting and 10 per hour
(staff are exempt).

**Response headers.** `after_request` adds `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
`Referrer-Policy: same-origin`, a minimal `Content-Security-Policy` (`frame-ancestors 'none'; base-uri 'self'`) and,
over HTTPS, HSTS. Signed-in pages are sent `Cache-Control: no-store`.

**Staff-only and plan checks.** Plus-only actions (setting prices, switching prices or loyalty on) are refused with 403 on a
Standard shop, on the server, not just hidden in the page (`prices.plan_is_plus()` / `loyalty.plan_is_plus()`).

**Output escaping.** Jinja auto-escapes in templates. The JavaScript builds the page with `textContent` and
`createElement`, never `innerHTML` with server data, so customer-supplied text (names, notes) cannot inject markup.

**Internal endpoint.** `/internal/send-reminders` has no session. It requires the `X-Reminder-Token` header to match
`REMINDER_TOKEN` (constant-time compare) and returns 404 if no token is configured.

**Account deletion.** A customer can delete their own account (password required, blocked while an order is pending).
`erase_user()` deletes the user, favourites, suggestions and push subscriptions; **past orders are kept** because
they hold only drinks, times and notes. Order screens show "Deleted user" for those.

---

## 9. Core flows

### 9.1 Register and sign in

```mermaid
sequenceDiagram
    autonumber
    actor C as Customer
    participant JS as register.js
    participant F as Flask
    participant DB as SQLite

    C->>JS: types a username
    JS->>F: GET /api/username-available?username=...
    F->>DB: SELECT ... WHERE username = ? (case-insensitive)
    F-->>JS: available / taken
    C->>F: POST /register (username, password, name, optional mobile)
    F->>F: username_problem(), password_problem(), optional_mobile()
    F->>DB: INSERT INTO users (is_admin = 0)
    F->>F: log_activity("registered")
    F-->>C: redirect to /login
    C->>F: POST /login
    F->>DB: throttled()? SELECT COUNT(*) FROM login_failures
    F->>DB: SELECT * FROM users WHERE username = ?
    F->>F: check_password_hash()
    alt correct
        F->>DB: clear_failures()
        F->>F: set session (user_id, pwv) and log_activity("login")
        F-->>C: redirect to /home
    else wrong
        F->>DB: INSERT INTO login_failures
        F-->>C: "Invalid username or password"
    end
```

Nobody becomes an admin by registering. Admins are created with `scripts/make_admin.sh` (or by the one-off
`bootstrap_admin()` on a brand-new cloud database).

### 9.2 Place an order (the central flow)

```mermaid
sequenceDiagram
    autonumber
    actor C as Customer
    participant PO as place_order.js
    participant F as Flask
    participant DB as SQLite
    participant T as Background thread
    participant PS as Push service
    actor A as Admin phone

    C->>PO: opens Place Order
    PO->>F: GET /api/menu
    F->>DB: categories, products, sizes, extras, milk, sugar, flavour
    F-->>PO: menu JSON (menu.get_menu)
    C->>PO: builds drinks (cart kept in sessionStorage)
    C->>PO: taps Submit order
    PO->>F: POST /api/orders {items:[ids], comments}
    F->>F: ordering_blocked(): paused? closed? trial over? rate limits?
    F->>F: build_order_lines(): re-validate EVERY id against the DB
    F->>DB: INSERT orders + order_items + order_item_extras, COMMIT
    F->>F: log_activity("order placed")
    F->>T: notify_admins_async() (daemon thread)
    F-->>PO: 201 {order_id, summary}
    T->>DB: SELECT admin push_subscriptions (own connection)
    T->>PS: Web Push to each admin phone
    PS-->>A: "New order" notification
```

The server **never trusts the cart**. The browser sends only ids (product, size, milk, extras ...).
`build_order_lines()` looks every one up in the database, checks it is active and valid for that product (milk
required or not, extras allowed for that product, quantity 1 to 20), fills in defaults, and returns the validated lines or
an error message. Only validated lines are saved, and `save_order()` writes the human-readable names alongside the ids.

`ordering_blocked()` is called first in every endpoint that creates an order (new order, re-order, favourite order).
It returns a friendly 503 when ordering is paused by staff, the shop is outside its opening hours, or the shop's free
trial is over (see [9.10](#910-free-trial)). Staff are never blocked. When prices are on, the lines carry their price and
the reply includes a `total` (`order_total_fields()`); if any line has no price there is no total rather than a wrong one.

### 9.3 Staff receive and finish an order

```mermaid
sequenceDiagram
    autonumber
    actor A as Admin
    participant BASE as base.html alert script
    participant AO as admin_orders.js
    participant F as Flask
    participant DB as SQLite

    loop every 15 s while the page is visible
        BASE->>F: GET /admin/api/pending-alerts
        F->>DB: SELECT pending orders JOIN users
        F-->>BASE: orders + this admin's alerts_enabled
        BASE->>BASE: compare with acknowledged ids in localStorage
        BASE-->>A: pop-up banner + chime for any new order
    end
    loop every 20 s
        AO->>F: GET /admin/api/orders?status=new
        F-->>AO: pending cards (items, note, wait time)
    end
    A->>AO: taps "Mark as done"
    AO->>F: POST /admin/api/orders/ID/status {status: done}
    F->>DB: UPDATE orders SET status='done', completed_at, completed_by, customer_seen=0
    F->>F: notify_customer_ready_async() (if the customer opted in)
    F-->>AO: ok
    AO-->>A: card turns green, 8-second Undo bar
```

"Undo" posts `status: new` back. Moving an order back to Pending after the day it was completed is refused
by the server (checked in Melbourne time), not just hidden in the UI.

### 9.4 Customer sees the order is ready

```mermaid
sequenceDiagram
    autonumber
    actor C as Customer
    participant HS as home_status.js
    participant RA as ready_alerts.js
    participant F as Flask
    participant DB as SQLite

    Note over HS,RA: Both only poll while an order is pending and the page is visible
    HS->>F: GET /api/home-status
    F->>DB: my pending orders + "orders ahead", my ready-and-unseen orders, my last finished order
    F-->>HS: cards: being made / ready / order again
    RA->>F: GET /api/my-updates
    F->>DB: done, customer_seen=0, completed in the last 3 hours, not completed by me
    F-->>RA: ready orders + pending count
    RA-->>C: pop-up, chime, vibration, tab-title flash
    C->>HS: taps Got it
    HS->>F: POST /api/my-updates/seen {ids}
    F->>DB: UPDATE orders SET customer_seen=1 WHERE id=? AND user_id=?
```

Polling stops when no order is pending, so open tabs left in the background make almost no traffic.
`customer_seen` is the "have we told them yet" flag and the 3-hour window (`READY_NOTICE_HOURS`) stops an old
completed order from announcing itself later. If the customer turned on "ready" notifications, a Web Push is also sent
at the moment staff mark the order done (section 10).

### 9.5 Favourites, "my usual" and re-order

- A **favourite** is a saved list of drinks (ids in `items_json`), max 10 per customer, unique names per user.
  `POST /api/favorites` validates the items through the same `build_order_lines()` before saving.
- **My usual** is a favourite with `is_usual = 1` (at most one per customer). `home()` turns it into the one-tap
  "Order my usual" button, with `usual_summary()` producing the drink text.
- **Order a favourite** (`/api/favorites/<id>/order`) and **re-order a finished order** (`/api/orders/<id>/reorder`)
  rebuild an item list and send it through the same `ordering_blocked()` and `build_order_lines()` path as a normal
  order, so a drink removed from the menu is caught.

### 9.6 Morning reminder

```mermaid
sequenceDiagram
    autonumber
    participant CS as Cloud Scheduler
    participant F as Flask
    participant DB as SQLite
    participant PS as Push service
    actor C as Customer phone

    CS->>F: POST /internal/send-reminders (X-Reminder-Token)
    F->>F: token ok? day ok? open? within the time window? ordering not paused?
    F->>DB: users with reminder_on, a device, no order today, not reminded today
    loop each eligible customer with a working usual
        F->>PS: Web Push "Your usual is one tap away"
        PS-->>C: notification
        F->>DB: reminder_last = today (never twice a day)
    end
    F-->>CS: counts only, no names
```

The job is created from the shop's `reminders` settings by `deploy/reminder-job.sh` (Cloud Scheduler lives in Sydney
because it is not offered in Melbourne; it still calls the Melbourne app).

### 9.6a "Still waiting" re-alerts (admin phones only)

A staff phone that is asleep, or whose notification is quiet, can miss the first new-order alert. While an order is still
`new`, the **admin** phones are alerted again **2 and 5 minutes** after it was placed (then it stops; it also stops the
moment the order is marked done, and ignores an order older than 30 minutes). Customers never receive these. `orders.repeat_alerts`
counts how many have gone, and is bumped *before* the push is sent so a failure can never cause a double send. The same
`order-N` tag plus `renotify` in `sw.js` makes each repeat ring and buzz again instead of silently replacing the first.
Cloud Run freezes background timers between requests, so a Cloud Scheduler job (`deploy/repeat-alerts-job.sh`, every minute
during the shop's opening hours, same `X-Reminder-Token` secret) calls `POST /internal/repeat-alerts`. Logic: `run_repeat_alerts()`
in `app.py`; tests: `tests/test_repeat_alerts.py`. After deploying, run `deploy/repeat-alerts-job.sh <shop>` once to create the job.

### 9.7 Deploy

```mermaid
flowchart TD
    D["deploy/deploy.sh"] --> S1["enable Google APIs, service account, bucket (versioned),<br/>secrets (created once)"]
    S1 --> EX{"service already exists?"}
    EX -- yes --> BK["backup-db.sh: copy the live database from the bucket<br/>(a failed backup STOPS the deploy)"]
    BK --> TR["trim-generations.sh: tidy old Litestream copies (never blocks a deploy)"]
    EX -- no --> FD["first deploy: nothing to back up"]
    TR --> CB["check-db.sh before: note live users/orders and the serving revision"]
    FD --> RUN
    CB --> RUN["gcloud run deploy --source .<br/>(Cloud Build builds the Dockerfile)"]
    RUN --> NEW["new revision starts, restores the DB from the bucket, init_db() migrates it"]
    NEW --> OUT["prints the URL and how to read the admin password"]
    OUT --> CA["check-db.sh after: new revision must report the same or more orders, sign-in page 200<br/>(fails with a rollback command if not)"]
```

### 9.8 Prices and totals

Prices are a **Plus** feature and **off by default** (`prices.py`). They show to customers only when the shop is on Plus
(or in a trial) **and** the owner has switched them on. The switch cannot be turned on until every price is set.

- The owner works in the admin **Prices** page (`/prices`, `prices.js`): set a price per drink size, per food item and per
  add-on (milks, flavours, extras). Editing the lists and adding, renaming, removing and reordering drinks and food is
  available on every plan; only the prices are Plus.
- `menu.get_menu()` adds price fields only when `prices_visible()` is true, so a shop with prices off never leaks a number.
- `build_order_lines()` works out each line's cents on the server and `save_order()` stores it in `order_items.line_cents`,
  so history keeps the price paid even if the menu price changes later. The browser's idea of a price is never trusted.

### 9.8a Menu sections (extra pills)

Besides **Espresso & Coffee** and **Food**, the owner can add pills of their own (for example Cakes or Lunch) from the
Menu & Prices page. A section is a row in `menu_sections` (name, order, `active`); its items are ordinary `food_items` rows
with `section_id` set (NULL is the built-in Food pill), so ordering, favourites, re-order and the popular-food report all
work with no extra code. Up to 6 sections, names up to 20 characters, and a name can't be Food or Espresso & Coffee. Remove
hides the section and its items (they return with it). On Place Order and the New favourite sheet each section is a pill that
stays greyed out while it has no items (`foodSwitch` in `drink_builder.js`). Prices follow the food rules (Plus only; needed
once prices show). An item can't be ordered if its section is removed. Logic is in `prices.py`; tests in `tests/test_sections.py`.

**Item photos (Plus).** A drink or food item can carry a photo. It is one row in `shop_images` named `item-drink-<id>` or
`item-food-<id>` (the same table as the Home photo, so Litestream backs it up). The Menu & Prices page crops it square and
shrinks it in the browser (about 400 px, 40 KB); the server keeps only a real JPEG between 200 and 1600 px and under 120 KB,
at most `ITEM_PHOTO_LIMIT` (100) per shop. `POST/DELETE /admin/api/item-photo/<kind>/<id>` (admin, Plus only) answer with the
whole Menu & Prices data. `item_photo_versions(db)` returns `{(kind, id): version}` (empty unless `loyalty.plan_is_plus`, so a
shop that drops to standard never shows old photos); `/api/menu` and the snapshot add a `photo` version to those items, and
`GET /item-photo/<kind>/<id>?v=` serves the picture (signed-in customers, cached for a year because the address changes with
the photo). `pic()` in `drink_builder.js` shows it in place of the icon and falls back to the icon if it fails to load.
Only the order/favourite builders use it; orders, counter and reports keep the icons. Tests: `tests/test_item_photos.py`.

**Pill order.** The order of all the pills (`coffee`, `food` and `s<id>` for each active section) is one JSON list in the
`pill_order` setting. `menu.pill_order(db)` applies it over the default (coffee, food, sections by `sort_order`), drops keys that no
longer exist and puts anything missing at the end, so a pill can't vanish and a damaged value falls back to the default.
`POST /admin/api/pills/move` (`{key, move: left|right}`, admin only) swaps a pill with its neighbour. `/api/menu` carries
`pill_order`; `foodSwitch` moves the tabs into that order and opens on the first one; the Menu & Prices screen shows the same
order (`snapshot().pills`) with Left/Right buttons. Tests: `tests/test_pill_order.py`.

### 9.8c Setup checklist and the test order

`GET /admin/api/setup` returns five steps for the admin Orders page card (`static/admin_setup.js`): alerts (a `push_subscriptions` row for
this admin), hours, menu and poster (ticked when the admin opens that page: `mark_setup`, kept as JSON in the `setup` setting) and test.
`POST /admin/api/setup {hide: true}` hides the card; it also hides itself when every step is ticked, and a shop that has any completed real order (`status='done'`, `is_test=0`) never shows it. `POST /admin/api/test-order`
places a one-drink order for the signed-in admin through `save_order` (so the alerts fire as for a real order) and sets
`orders.is_test=1`. Marking it Done (`api_set_order_status`) deletes it (`remove_order`), ticks the test step and tells no one, so it
never reaches reports, loyalty or the customer list; sending another test removes any earlier one. Tests: `tests/test_setup_checklist.py`.

### 9.8b Loading a new shop's menu from a file

`menu_loader.py` replaces a brand-new shop's starting drinks with its own list (a draft written from a POS export,
spreadsheet or photo of the counter menu). `shops/<shop>.load-menu.json` is loaded once at first start by `init_db`
(`menu_loader.load_shop_file`, remembered by the `menu_file_loaded` setting), or by hand with
`scripts/load_menu.py <file> --data-dir <folder> [--check|--dry-run]`. It checks the whole file first and lists every
problem, runs in one transaction, never switches prices on, and refuses a shop that has orders or saved favourites (a shop
that is already live skips the file quietly). Drinks go in the one Espresso & Coffee pill; simple items become menu
sections (up to 6). The file name ends `.load-menu.json` so it is never mistaken for a shop or for the reference
`<shop>.menu.json`. The module is copied into the container in the Dockerfile. Tests: `tests/test_menu_loader.py`.

### 9.9 Loyalty card

Also Plus and off by default (`loyalty.py`). One **stamp** is one *completed* order containing at least one drink (food-only
orders, orders still waiting and free-drink orders earn nothing), and only orders completed after the owner first switched it
on count (`loyalty_since`). Stamps are counted from the orders themselves, so there is no counter that can drift. The owner
picks the target (5, 8, 10 or 15). A customer who has earned a free drink places an order with `orders.free_drink = 1`; its first
drink is free, and redeeming counts straight away so the same reward cannot be used twice. The customer sees their card on Home
(`/api/loyalty`); the owner configures it in Settings (`loyalty_admin.js`, `/admin/api/loyalty`).
A customer with no counted drink yet (`status()["fresh"]`) sees an explainer card on Home instead of the empty dots: "Every Nth
drink is on us", with the dots filling in one by one (CSS only, off for `prefers-reduced-motion`) and an order button. The sign-in
and register pages show the same offer through `templates/_loyalty_promo.html` (`loy_promo` comes from a context processor that
runs only on those two pages and is `None` when the card is off).

### 9.10 Free trial

`trial.py` turns a single date, `trial_ends` (last free day; from the shop file or the `TRIAL_ENDS` environment variable), into
a state using the **Melbourne** date:

| State | When | Effect |
|---|---|---|
| **active** | up to and including the last free day | Every Plus feature is on, whatever the shop's real `plan` is (`plan_is_plus()` also asks `trial.has_plus_features()`). From 7 days out, staff see "Your free trial ends in N days" at the top of their screens (a context processor, `base.html`); customers see nothing |
| **grace** | the 14 days after it | Still fully working; staff see "Your free trial has ended" and the date ordering keeps working until |
| **over** | after that | `get_ordering()` blocks **customers** (the message is "Ordering is paused for now..."), staff can still sign in and order; Plus features fall back to the real plan. Nothing is deleted |

No `trial_ends` means no trial: every function returns "nothing to do" and the shop behaves as before (Prego has none).
To extend a trial, change the date and redeploy. A line `[prego] free trial: <date> is the last free day (<state>)` is
logged at start-up. Setting it up for a new shop is in [`docs/new-shop-plan.md`](docs/new-shop-plan.md).

### 9.11 Looks (themes)

`THEMES` in `app.py` is the curated list of colour looks (each is a small CSS file in `static/themes/` plus its phone
top-bar colour and swatches). The shop file's `theme` is the default; the owner can change it in Settings (Look), which stores
`settings.theme` (`/admin/api/theme`). `current_theme()` returns the stored choice if it is still on the list, else the file's.
Pages link `themes/<name>.css` after `style.css`, so a theme only overrides the CSS variables.

---

## 10. Notifications and alerts

There are two independent mechanisms, because a phone's screen may be locked or the app closed.

| Mechanism | Works when | Used for |
|---|---|---|
| **In-page polling** (`setInterval` + `fetch`) | The app is open and visible | Admin new-order banner and chime; customer "ready" banner; list refreshes |
| **Web Push** (service worker) | Even if the phone is locked or the app is closed | Admin "New order"; optional customer "Order ready" and morning reminder |

**Web Push plumbing**

1. **Keys.** `push_keys()` creates a VAPID key pair on first use and stores the private key in `settings`
   (`vapid_private_pem`), so it survives restarts and redeploys. The public key is served to the browser.
2. **Subscribing.** `push.js` registers `sw.js` and asks the browser for a subscription. The `endpoint`,
   `p256dh` and `auth` values are POSTed to `/api/push/subscribe` (shared by admins and customers; the older `/admin/api/push/...` addresses are kept as aliases) and stored in
   `push_subscriptions` (one row per device; `endpoint` is unique).
3. **Sending.** `send_push()` calls `pywebpush.webpush()` for each subscription with the VAPID key. If the push
   service answers 404 or 410 the phone has dropped the subscription, so the row is deleted. Other failures are
   counted and logged, and **never raised**, so a notification problem can never break an order.
4. **Off the request path.** `notify_admins_async()` and `notify_customer_ready_async()` start a daemon
   `threading.Thread`, so placing or finishing an order never waits on a push service.
5. **Showing it.** `sw.js` handles the `push` event and always shows a notification (iPhones require this);
   tapping it focuses or opens the app at `/admin`.

**Gating.** Admin pushes go only to admins with `alerts_enabled = 1`. A customer's "ready" push goes only if
`ready_push_on = 1` and the order was not completed by that same customer.

**Why the app has to be on the Home Screen.** Phone browsers only deliver Web Push to an installed PWA on iPhone
and only reliably on Android. That is why the install prompt (`install.js`, the "+" icon in the header) is in the
guides and in the app.

---

## 11. The front end

**Server-rendered pages plus small scripts.** Every page is a Jinja template that extends `base.html`.
Templates render the static shell and the first values; JavaScript then fetches JSON and builds the dynamic parts
(order lists, menu, cards). There is no bundler, framework or transpiler: the files in `static/` are served as written.

**`base.html`** holds the layout, the side menu, the header (install button, admin bell, logout), the order pop-up
for admins with its inline alert script, and the shared scripts loaded on every page:

| Script | Role |
|---|---|
| `signed_out.js` | Wraps `fetch` so a JSON `401 signed_out` shows a "please sign in again" notice and stops polling |
| `ready_alerts.js` | Customer "your order is ready" polling, chime, vibration, pop-up |
| `push.js` | Admin push subscription |
| `change_order.js` | "Change and order": `PregoChangeOrder(id)` loads a past order into `sessionStorage` (`pregoCart`, `pregoNote`) and opens `/place-order?review=1`, where `place_order.js` opens the review sheet; the sheet has a −/+ stepper per line (1 to 20) |
| `notify_ask.js` | Customers only: one-tap offers, never automatic. After an order is placed (`prego:order-placed`) it offers the order-ready alert; on Home (`#remAsk`, only for a customer with a usual and a finished order) it offers the morning reminder. "No thanks" is remembered 30 days in `localStorage`; nothing shows if the phone cannot do notifications or has blocked them; on an iPhone in Safari it points to the Home Screen steps instead |
| `offline.js` | Wraps `fetch` to show a red "No connection" bar when requests cannot reach the server |
| `install.js` | The "+" Add to Home Screen button and instructions |
| `theme_picker.js` | Settings > Look: shows the looks and saves the choice (loaded on Settings) |

**Page scripts**

| Page (template) | Scripts | What they do |
|---|---|---|
| Home (`home.html`) | `home.js`, `home_status.js`, `drink_icons.js` | One-tap usual, order status / ready / "order again" cards |
| Place Order | `drink_builder.js`, `drink_icons.js`, `place_order.js` | Menu, drink builder, cart, review sheet, recent drinks |
| Favourites | `drink_builder.js`, `favorites.js` | Save, list, usual, order |
| My Orders (`view_orders.html`) | `my_orders.js` | Paged history, re-order |
| Admin Orders (`admin.html`) | `admin_orders.js`, `admin_status.js` | Pending / completed tabs, totals, mark done, undo, search |
| Counter (`counter.html`) | `counter.js` | Full-screen, always-on list of waiting orders for a phone or iPad on a stand by the machine; one big "Ready" button per order, with undo; the page keeps the screen awake (the alert script in `base.html`) |
| Prices (`prices.html`) | `prices.js` | Menu and prices editor: drinks, food, milks, flavours, extras; the prices switch |
| Customers | `users.js` | Search, details, reset password, delete |
| Analytics | `analytics.js` | Monthly / daily counts |
| Settings | `admin_pause.js`, `shop_message.js`, `loyalty_admin.js`, `theme_picker.js`, `text_size.js`, `pwtoggle.js`, `account_delete.js` | Ordering pause, shop message, loyalty card, look, larger text, delete account |
| Alerts | `reminders.js` | Notification and reminder switches |
| Sign in / register | `pwtoggle.js`, `register.js` | Show-password toggle, live username check |

**Shared building blocks**

- **`drink_builder.js`** (`window.PregoBuilder`): the expandable drink card (size buttons, milk, extras, quantity)
  used by both Place Order and Favourites, plus `describe(line)` and `toPayload(line)`.
- **`drink_icons.js`** (`window.PregoIcons`): inline SVG drink icons drawn in code and chosen by keywords in the
  drink name (no image files). The menu works without it.
- **DOM helpers.** Each script has a tiny `h(tag, class, text)` helper that creates elements and sets `textContent`.
- **API convention.** `fetch(url, {credentials: 'same-origin'})`, JSON in and out, and a non-2xx JSON body of
  `{"error": "..."}` with a human message that the page shows in a toast.

**Polling intervals** (all stop while the tab is hidden):

| What | Interval |
|---|---|
| Admin new-order alert check | 15 s |
| Admin order list | 20 s |
| Customer "ready" check (only while an order is pending) | 15 s |
| Customer home status (only while an order is on its way) | 20 s |
| Counter screen order list | 20 s |
| Ordering pause check (every signed-in page) | 20 s |
| My Orders | 20 s |

**Cart.** The cart lives in the browser's `sessionStorage` (`pregoCart`), so it survives a page change but not closing
the tab. The order note is kept the same way.

**Styling.** One `style.css`, mobile first, with the colour palette as CSS variables at the top.

---

## 12. HTTP routes

All routes are in `app.py`. "C" = signed-in customer, "A" = admin only, "pub" = no sign-in.

**Pages**

| Route | Who | Purpose |
|---|---|---|
| `/`, `/home` | C | Home |
| `/login`, `/register`, `/logout` | pub | Account |
| `/change-password` | C | Change own password |
| `/place-order` | C | Menu and cart |
| `/orders` | C | My Orders |
| `/favourites` (`/favorites` redirects) | C | Favourites |
| `/suggestions` | C | Suggestion box |
| `/alerts`, `/settings`, `/analytics` | C | Notification switches, settings, analytics |
| `/admin` | A | Staff Orders page |
| `/counter` | A | Full-screen counter display |
| `/prices` | A | Menu and prices editor |
| `/customers` (`/users` redirects) | A | Customer list |
| `/poster` | A | Printable QR poster |
| `/privacy`, `/manifest.webmanifest`, `/sw.js`, `/favicon.ico`, `/apple-touch-icon*.png`, `/.well-known/assetlinks.json` | pub | Static-like pages and PWA files |
| `/splash/<w>x<h>.png` | pub | iPhone and iPad launch screen, drawn with Pillow from the shop's `icon-512.png` (30 real screen sizes only; listed in every page head as `apple-touch-startup-image`) |

**JSON APIs (customer)**

| Route | Purpose |
|---|---|
| `GET /api/menu` | Menu (`menu.get_menu`) |
| `POST /api/orders` | Place an order |
| `POST /api/orders/<id>/reorder` | Repeat a finished order |
| `GET /api/orders/<id>/cart` | A finished order of the customer's own as cart lines (Place Order's shape) plus `skipped` and the note; powers "Change and order". Items that left the menu are skipped one at a time |
| `GET /api/my-orders?page=N` | Order history, 20 per page |
| `GET /api/home-status` | Home cards: pending, ready, last order |
| `GET /api/my-updates`, `POST /api/my-updates/seen` | "Ready" notice |
| `GET/POST /api/favorites`, `DELETE /api/favorites/<id>` | Favourites |
| `POST /api/favorites/<id>/usual`, `/order` | Mark usual, order a favourite |
| `GET/POST /api/reminders`, `/api/ready-push` (+ `/test`) | Reminder and ready-push switches |
| `GET /api/suggestions`, `POST /api/suggestions` | Suggestion box |
| `GET /api/analytics` | Own counts (admins see everyone's) |
| `GET /api/loyalty` | The customer's stamps, target and free-drink status (Plus + switched on) |
| `GET /api/ordering-status` | Is ordering open (also used by pages to disable buttons) |
| `GET /api/push/key`, `POST /api/push/subscribe`, `POST /api/push/unsubscribe` | Phone notification subscription (admins and customers) |
| `GET /api/username-available` | Live check on the register form (no sign-in needed) |
| `POST /api/account/delete` | Delete own account |

**JSON APIs (admin)**

| Route | Purpose |
|---|---|
| `GET /admin/api/orders?status=new|done` | Pending or completed orders (search, paging) |
| `POST /admin/api/orders/<id>/status` | Mark done / move back to pending |
| `GET /admin/api/pending-alerts`, `POST /admin/api/alerts-setting` | New-order alerts |
| `POST /admin/api/ordering` | Pause or resume ordering |
| `GET /admin/api/prices`, `POST /admin/api/prices`, `POST /admin/api/prices/enabled` | Read and set prices; the prices switch (Plus) |
| `POST /admin/api/options/<kind>`, `.../options/<kind>/<id>` | Add / edit / remove milks, flavours and extras (`kind` = `milks`, `flavours`, `extras`) |
| `POST /admin/api/drinks`, `.../drinks/<id>` | Add / edit / remove / reorder drinks |
| `POST /admin/api/food`, `.../food/<id>` | Add / edit / remove food items (an item names its section with `section_id`) |
| `POST /admin/api/sections`, `.../sections/<id>` | Add, rename, remove and bring back the owner's own menu sections |
| `GET/POST /admin/api/loyalty` | Loyalty card settings (Plus) |
| `POST /admin/api/theme` | Choose the shop's look |
| `GET/POST /admin/api/shop-message` | Message shown on Home |
| `GET /admin/api/users`, `.../<id>/detail`, `DELETE .../<id>`, `POST .../<id>/reset-password` | Customer management |
| `POST /admin/api/push/test` | Send a test notification to this admin's phones |
| `POST /admin/api/suggestions/<id>/status` | Mark a suggestion implemented or rejected |

**Internal:** `POST /internal/send-reminders` (token-protected; `?dry=1` only counts, `?force=1` ignores the clock).

---

## 13. Time and dates

- All timestamps are stored in the database as **UTC** text, `YYYY-MM-DD HH:MM:SS` (SQLite `CURRENT_TIMESTAMP`).
- Everything shown to people is converted to the **shop's own time** (`LOCAL_TZ = ZoneInfo(SHOP_SETTINGS["timezone"])`, set by
  `timezone` in the shop file, for example `Australia/Brisbane`; a shop with none stays on `Australia/Melbourne`) by
  `to_local()` / `fmt_local()`. This handles daylight saving automatically (and Queensland, Western Australia and the
  Northern Territory, which have none). The two scheduler job scripts read the same `timezone`, so their schedule follows it.
- Anything defined by the local calendar uses the shop's dates: opening hours, "today's" orders, the rule that an
  order can only be moved back to Pending on the day it was completed, the morning-reminder day, and analytics by day
  and month.
- The browser is given UTC with a `Z` suffix (for example `placed_utc`) where it needs to compute "waiting 7 min".

---

## 14. Deploying and running

**Locally**

```bash
scripts/start.sh     # creates .venv, installs requirements, starts on http://localhost:8006, log in data/app.log
scripts/start.sh <shop>   # another shop: its own data/<shop>/ folder and port (8100-8199); scripts/stop.sh [shop]
scripts/stop.sh
scripts/make_admin.sh <username>   # promote an account to admin
```

The local database is `data/prego.db`. For tests, point `PREGO_DATA_DIR` at a throwaway folder **for one command
only** and check the `[prego] ... database:` line printed at start-up (never export it in a shared shell).

**Cloud**

```bash
deploy/deploy.sh pregocafe  # asks first; --yes to skip (the shop name is required)
deploy/reminder-job.sh pregocafe  # one-off: create the morning-reminder Cloud Scheduler job
deploy/repeat-alerts-job.sh pregocafe  # one-off: create the 'order still waiting' re-alert job (admin phones)
deploy/backup-db.sh pregocafe   # take a manual copy of the live database
TRIAL_ENDS=2027-02-12 deploy/deploy.sh <shop>   # optional: a free trial for a new shop (see 9.10)
```

A separate **demo shop** for showing the app (its own database and port, never Prego's data) runs with `scripts/demo.sh`.

`deploy.sh` is safe to re-run. It backs up the live database first and stops if the backup fails.

**Backups and recovery.** Litestream keeps a continuous copy in a versioned bucket (old versions are cleared after 14 days).
Cloud Run's own disk is temporary, so the bucket copy **is** the database of record. Restore happens automatically
at every start. `deploy/backup-db.sh` makes an extra, separate copy before each deploy.

**Cost model.** Scale to zero with one instance means a small, idle shop costs close to nothing. The trade-off is
a cold start of a few seconds after a quiet period.

---

## 15. Logging

Everything goes to stdout and appears in Cloud Run logs. App lines are prefixed `[prego]`:

| Line | Meaning |
|---|---|
| `[prego] shop: ... database: ... (N users, M orders)` | Printed at start-up: which data the app is using |
| `[prego] activity: login user=NAME` | One line per real action: `login`, `login failed`, `logout`, `registered`, `order placed`, `order marked done/pending` |
| `[prego] push order-N: X admin phone(s), Y accepted, Z failed` | Result of an admin push |
| `[prego] ready push ...`, `[prego] reminders: ...` | Customer push and reminder results |
| `[prego] free trial: <date> is the last free day (active/grace/over)` | Printed at start-up only for a shop with a trial |
| `[prego] signed-out poll: reason=... path=...` | A page polled after its session ended (no-cookie, user-missing, password-changed) |

Activity lines name the user but never passwords, and a failed sign-in logs a username only if that account exists.
Polling is not logged. To read them:

```bash
gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="prego-cafe"' \
  --project <project> --freshness=1d --format='value(timestamp,textPayload)' | grep 'activity:'
```

---

## 16. Design decisions and trade-offs

| Decision | Why | Cost |
|---|---|---|
| **SQLite + Litestream** instead of a database server | Near-zero running cost, no database to manage, simple backups | One writer, so exactly one instance; cold start restores the file |
| **One module, no ORM** | Easy to read top to bottom; SQL is visible where it runs | Larger file; SQL is tied to SQLite syntax (see the Postgres note below) |
| **Server validates everything from ids** | The browser is not trusted; menu changes cannot create invalid orders | A little extra work per order |
| **Orders store names as well as ids** | History is stable when the menu changes | Some duplication |
| **No front-end framework or build step** | Nothing to compile; a small, fast, installable page; easy to change | More manual DOM code |
| **Polling plus Web Push** | Polling is simple and instant when the app is open; push covers locked phones | Polling only runs while the page is visible and only while needed |
| **One deploy per shop, config in JSON** | Strong isolation between shops, trivial to add one | N services to deploy and watch |
| **Plans and trials as config, not code branches** | One codebase; a shop's plan and trial are a line in its settings file, checked in one function each (`plan_is_plus`) | Features are gated in several places, so each needs a test for the Standard case |
| **Background threads for push** | An order never waits on a notification | Threads must use their own DB connection |

**Multi-shop and a shared database.** The chosen model is one deployment (and one SQLite database) per shop.
A shared Postgres was considered and deliberately deferred; the preferred future design would be one Cloud SQL
instance with a separate database per shop (no `shop_id` columns), which keeps the table design as it is. The SQL
would need porting from SQLite syntax (placeholders, auto-increment, date functions), and the Melbourne-time rules
would need re-testing.

---

## 17. Known limitations and where to extend

**Known limitations**

- **No CSRF tokens.** State-changing requests rely on `SameSite=Lax` cookies and, for the JSON APIs, a JSON
  content type. Adding a token is the main hardening item if the threat model widens.
- **Tests are unit-level only.** `tests/` (about 330 pytest tests) covers logic, auth, orders, admin and the database, but not the browser JavaScript or live push delivery. Run it after every change (see below).
- **Single instance.** The app cannot scale out while it uses SQLite; one instance is plenty for a cafe.
- **Polling cadence.** A phone with the app open sees changes within 15 to 20 seconds; instant delivery when
  locked depends on Web Push, which needs the app installed to the Home Screen.
- **`owner_numbers`** (an SMS-to-owner table) exists in the schema but nothing in the current code uses it.
- **`shops/<shop>.menu.json`** is a reference file only; a new shop's menu is currently seeded from `menu.py`.

**Where to extend**

| To add... | Start here |
|---|---|
| A new shop | Copy `shops/pregocafe.json`, add `static/<shop>/` with the logo and icons, add `shops/<name>.deploy.env`, deploy with `deploy/deploy.sh <name>` (see `docs/new-shop-plan.md`) |
| Online payment | Deliberately not built (pay at pick up). Prices and totals already exist (`line_cents`, `order_total_fields()`), so a payment step would go after `build_order_lines()` and before `save_order()` |
| A new Plus feature | A module like `loyalty.py`: gate it with `plan_is_plus()` on the server, add an owner switch in `settings` (off by default), and test the Standard-plan refusal |
| A new colour look | A CSS file in `static/themes/` and a line in `THEMES` in `app.py` |
| A free trial for a shop | Set `trial_ends` (YYYY-MM-DD, last free day) in `shops/<shop>.json` or `TRIAL_ENDS=` when deploying. `trial.py` decides the state (active, grace, over); `plan_is_plus()` in `prices.py`/`loyalty.py` gives Plus features while it is active or in grace; `get_ordering()` pauses customers (not staff) once it is over; `base.html` shows staff the countdown. No date = nothing changes (Prego has none) |
| A new drink or option | `menu.py` (add a small idempotent migration recorded in `menu_migrations`) |
| A new page | A template extending `base.html`, a route in `app.py` with `@login_required`/`@admin_required`, a script in `static/` |
| A new setting switch | A key in the `settings` table, read in `get_ordering()`-style helpers, with an admin route and a toggle on the Settings page |
| A schema change | Add the column in `init_db()` with a `PRAGMA table_info` check and `ALTER TABLE`, so existing databases upgrade themselves on start |
| POS integration | After a successful `save_order()`, hand the order to a background thread (like `notify_admins_async`) that sends it to the POS and retries without ever blocking or losing the order |

## Running the tests

```bash
# use the project's virtualenv (a global pip install fails on Homebrew Python)
.venv/bin/python -m pip install -r requirements-dev.txt   # once
.venv/bin/python -m pytest                                # about 2 seconds
./run-tests.sh                                           # same thing, shorter
```

The tests use a throwaway database (a temp `PREGO_DATA_DIR` is set before `app` is imported), so they never touch
`data/prego.db`. Notifications and opening hours are stubbed. Run them after every code change and before deploying.
