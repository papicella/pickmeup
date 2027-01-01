#!/usr/bin/env python3
"""Estimate what the Prego Cafe app costs to run per month. Prego only: other shops in the same project are ignored.

How it works (read-only, changes nothing):
  * Names    - shops/pregocafe.deploy.env gives Prego's Cloud Run service, data bucket and secrets
  * Usage    - Cloud Monitoring: the CPU and memory seconds the Prego Cloud Run service has used this month
  * Prices   - Cloud Billing Catalog API: Google's current list prices, in AUD, for the region we deploy to
  * Storage  - sizes of Prego's data bucket (all saved versions) and Prego's share of the container-image repository
It is an ESTIMATE from list prices: free tiers, discounts and credits are ignored (so it errs high), and a
month is counted in UTC (Google bills in Pacific time). The real bill is only available through the Billing
export to BigQuery, or the Billing page in the Cloud Console.

Run:   python3 scripts/PregoCafe/monthly_cost.py            (this month so far)
       PREGO_MONTH=2026-12 python3 scripts/PregoCafe/monthly_cost.py   (a finished month, 1st to the end of that month in UTC)
Needs: the gcloud CLI, logged in as the account that owns the project (set ACCOUNT below or export PREGO_GCP_ACCOUNT).
"""
import calendar, json, os, subprocess, sys, urllib.parse, urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ACCOUNT = os.environ.get("PREGO_GCP_ACCOUNT", "pas.apicella@gmail.com")


def read_env(path):
    """KEY=value lines of a shops/<shop>.deploy.env file (comments after # are ignored)."""
    out = {}
    for line in open(path):
        line = line.split("#", 1)[0].strip()
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


SHOP = os.environ.get("PREGO_SHOP", "pregocafe")      # only this shop is priced
_envfile = os.path.join(ROOT, "shops", f"{SHOP}.deploy.env")
if not os.path.exists(_envfile):
    sys.exit(f"No {_envfile} found.")
SHOPS = {SHOP: read_env(_envfile)}
_first = next(iter(SHOPS.values()))
PROJECT = os.environ.get("PREGO_PROJECT", _first["PROJECT_ID"])
REGION = os.environ.get("PREGO_REGION", _first["REGION"])
RUN, GCS, AR, SECRET = "152E-C115-5142", "95FF-2EF5-5EA1", "149C-F9EC-3994", "EE82-7A5E-871C"   # catalog service ids
GIB = 1024 ** 3


def gcloud(*args):
    cmd = ["gcloud", *args, f"--account={ACCOUNT}", f"--project={PROJECT}"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"gcloud {' '.join(args[:3])} failed: {r.stderr.strip()[:300]}")
    return r.stdout


TOKEN = subprocess.run(["gcloud", "auth", "print-access-token", f"--account={ACCOUNT}"],
                       capture_output=True, text=True).stdout.strip()
if not TOKEN:
    sys.exit(f"Could not get a Google login token. Run:  gcloud auth login --account={ACCOUNT}")


def api(url, params=None):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + TOKEN, "x-goog-user-project": PROJECT})
    try:
        return json.load(urllib.request.urlopen(req, timeout=60))
    except urllib.error.HTTPError as e:
        sys.exit(f"Google API error {e.code} for {url.split('?')[0]}: {e.read().decode()[:300]}")


def money(p):
    return int(p.get("units", 0) or 0) + p.get("nanos", 0) / 1e9


def prices(service_id):
    """description -> price of the highest-volume tier (AUD per unit) for every SKU of a catalog service."""
    out, token = {}, None
    while True:
        d = api(f"https://cloudbilling.googleapis.com/v1/services/{service_id}/skus",
                {"pageSize": 5000, "currencyCode": "AUD", **({"pageToken": token} if token else {})})
        for s in d.get("skus", []):
            rates = s["pricingInfo"][0]["pricingExpression"]["tieredRates"]
            out.setdefault(s["description"], money(rates[-1]["unitPrice"]))
        token = d.get("nextPageToken")
        if not token:
            return out


def used(service, metric, start, end):
    """Total of a Cloud Run usage metric for one service between start and end."""
    d = api(f"https://monitoring.googleapis.com/v3/projects/{PROJECT}/timeSeries", {
        "filter": f'metric.type="run.googleapis.com/container/{metric}" AND resource.labels.service_name="{service}"',
        "interval.startTime": start.strftime("%Y-%m-%dT%H:%M:%SZ"), "interval.endTime": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "aggregation.alignmentPeriod": f"{int((end - start).total_seconds())}s",
        "aggregation.perSeriesAligner": "ALIGN_SUM", "aggregation.crossSeriesReducer": "REDUCE_SUM"})
    return sum(p["value"].get("doubleValue", 0) for s in d.get("timeSeries", []) for p in s["points"])


def aud(x):
    return f"A${x:,.2f}"


now = datetime.now(timezone.utc)
start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
_month = os.environ.get("PREGO_MONTH")          # optional: a finished month to price, for example PREGO_MONTH=2026-12
if _month:
    _y, _m = (int(x) for x in _month.split("-"))
    start = datetime(_y, _m, 1, tzinfo=timezone.utc)
    _end = datetime(_y + (_m == 12), _m % 12 + 1, 1, tzinfo=timezone.utc)
    now = min(now, _end)                        # a month still in progress is priced up to now, as before
days_in_month = calendar.monthrange(now.year, now.month)[1]
elapsed_days = (now - start).total_seconds() / 86400

# ---- prices (the same for every shop in the region) ----
run_p = prices(RUN)
cpu_price = run_p[f"Services CPU (Instance-based billing) in {REGION}"]
mem_price = run_p[f"Services Memory (Instance-based billing) in {REGION}"]
gcs_price = prices(GCS)["Standard Storage Melbourne"]          # per GiB-month (region australia-southeast2)
ar_price = prices(AR)["Artifact Registry Storage"]
secret_price = prices(SECRET)["Secret version replica storage"]

# ---- what is deployed, shop by shop ----
deployed_services = {s["metadata"]["name"]: s for s in json.loads(gcloud("run", "services", "list", "--region", REGION, "--format=json"))}
rows, skipped = [], []
for shop, env in SHOPS.items():
    svc = deployed_services.get(env["SERVICE"])
    if not svc:
        skipped.append(shop)            # has a deploy file but is not deployed (new, or undeployed)
        continue
    tmpl = svc["spec"]["template"]
    limits = tmpl["spec"]["containers"][0]["resources"]["limits"]
    vcpu = float(limits["cpu"])
    mem_gib = float(limits["memory"].rstrip("Mi")) / 1024 if limits["memory"].endswith("Mi") else float(limits["memory"].rstrip("Gi"))
    if tmpl["metadata"]["annotations"].get("run.googleapis.com/cpu-throttling") != "false":
        sys.exit(f"{shop}: not set to 'CPU always allocated' - this script only prices instance-based billing, as deployed by deploy.sh.")
    cpu_s = used(env["SERVICE"], "cpu/allocation_time", start, now)
    mem_gibs = used(env["SERVICE"], "memory/allocation_time", start, now)
    bucket_gib = int(gcloud("storage", "du", "-s", "--all-versions", f"gs://{env['BUCKET']}").split()[0]) / GIB
    secrets = [env[k] for k in ("KEY_SECRET", "ADMIN_SECRET", "REMINDER_SECRET") if env.get(k)]
    rows.append({"shop": shop, "service": env["SERVICE"], "vcpu": vcpu, "mem_gib": mem_gib, "cpu_s": cpu_s, "mem_gibs": mem_gibs,
                 "run_mtd": cpu_s * cpu_price + mem_gibs * mem_price, "awake_h": cpu_s / vcpu / 3600,
                 "bucket_gib": bucket_gib, "bucket_cost": bucket_gib * gcs_price, "secrets": len(secrets),
                 "secret_cost": len(secrets) * secret_price, "per_hour": (vcpu * cpu_price + mem_gib * mem_price) * 3600})
if not rows:
    sys.exit(f"{SHOP} is not deployed in this project and region.")

# ---- images: the repository is shared by every shop, so take only this shop's share of its size ----
repos = [r for r in json.loads(gcloud("artifacts", "repositories", "list", "--format=json")) if f"/locations/{REGION}/" in r["name"]]
ar_gib = repo_gib = 0.0
for repo in repos:
    rname = repo["name"].rsplit("/", 1)[1]
    imgs = json.loads(gcloud("artifacts", "docker", "images", "list", f"{REGION}-docker.pkg.dev/{PROJECT}/{rname}", "--format=json"))
    mine = sum(int(i.get("metadata", {}).get("imageSizeBytes", 0) or 0) for i in imgs if i["package"].rsplit("/", 1)[-1] in {e["SERVICE"] for e in SHOPS.values()})
    total = sum(int(i.get("metadata", {}).get("imageSizeBytes", 0) or 0) for i in imgs)
    repo_gib += int(repo.get("sizeBytes", 0)) / GIB
    if total:
        ar_gib += int(repo.get("sizeBytes", 0)) / GIB * mine / total      # layers are shared, so scale to the real repo size
images_month = ar_gib * ar_price

run_mtd = sum(r["run_mtd"] for r in rows)
fixed = sum(r["bucket_cost"] + r["secret_cost"] for r in rows) + images_month
per_hour_all = sum(r["per_hour"] for r in rows)
projected_run = run_mtd / elapsed_days * days_in_month if elapsed_days >= 0.5 else run_mtd

print(f"Prego Cafe - cost estimate for {start:%B %Y}   (prices: Google list, AUD, region {REGION}, project {PROJECT})")
print()
print(f"SO FAR THIS MONTH (day {elapsed_days:.1f} of {days_in_month})")
for r in rows:
    print(f"  {r['shop']}  ({r['service']}: {r['vcpu']:g} vCPU, {r['mem_gib']:g} GiB)")
    print(f"    Cloud Run   {r['awake_h']:6.1f} hours awake  ({r['cpu_s']:,.0f} vCPU-s, {r['mem_gibs']:,.0f} GiB-s)   {aud(r['run_mtd']):>10}")
    print(f"    Bucket      {r['bucket_gib'] * 1024:6.2f} MiB incl. saved versions (backup)              {aud(r['bucket_cost']):>10}  per month")
    print(f"    Secrets     {r['secrets']} secret versions                                        {aud(r['secret_cost']):>10}  per month")
print(f"  Images      {ar_gib * 1024:,.0f} MiB of Prego's app images (repository total {repo_gib * 1024:,.0f} MiB)   {aud(images_month):>10}  per month")
print("  Cloud Build, logging, monitoring, Scheduler: inside Google's free allowances at this size - counted as nil\n")
print("WHAT A FULL MONTH WOULD COST   (Cloud Run only changes with how long each instance is awake)")
for label, hours in [("quiet   - awake 4 h a day", 4 * days_in_month), ("typical - awake 10 h a day", 10 * days_in_month),
                     ("busy    - awake 16 h a day", 16 * days_in_month), ("worst   - never sleeps (24/7)", 24 * days_in_month)]:
    print(f"  {label:<32} Cloud Run {aud(hours * per_hour_all):>8}   + other {aud(fixed):>6}   = {aud(hours * per_hour_all + fixed):>8} a month")
print(f"\n  If the rest of the month looks like the days so far: about {aud(projected_run + fixed)} a month")
print("\nNotes: staff or customer pages left open keep an instance awake (they check for updates every 20 s), so a")
print("       phone left on the admin page all day behaves like 'awake all day'. Free tiers are ignored, so the real")
print("       bill is usually a bit lower. Storage operations (backup uploads) are small and not included.")
