#!/usr/bin/env python3
"""Estimate what the Prego Cafe app costs to run per month, for THIS app only.

How it works (read-only, changes nothing):
  * Usage    - Cloud Monitoring: the CPU and memory seconds the prego-cafe Cloud Run service has used this month
  * Prices   - Cloud Billing Catalog API: Google's current list prices, in AUD, for the region we deploy to
  * Storage  - sizes of the data bucket (all saved versions) and of the container-image repository
It is an ESTIMATE from list prices: free tiers, discounts and credits are ignored (so it errs high), and a
month is counted in UTC (Google bills in Pacific time). The real bill is only available through the Billing
export to BigQuery, or the Billing page in the Cloud Console.

Run:   python3 scripts/PregoCafe/monthly_cost.py
Needs: the gcloud CLI, logged in as the account that owns the project (set ACCOUNT below or export PREGO_GCP_ACCOUNT).
"""
import calendar, json, os, subprocess, sys, urllib.parse, urllib.request
from datetime import datetime, timezone

PROJECT = os.environ.get("PREGO_PROJECT", "my-project-for-pas")
REGION = os.environ.get("PREGO_REGION", "australia-southeast2")
SERVICE = os.environ.get("PREGO_SERVICE", "prego-cafe")
BUCKET = os.environ.get("PREGO_BUCKET", f"{PROJECT}-prego-data")
ACCOUNT = os.environ.get("PREGO_GCP_ACCOUNT", "pas.apicella@gmail.com")
SECRETS = ["prego-secret-key", "prego-admin-password"]          # the secrets this app uses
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


def used(metric, start, end):
    """Total of a Cloud Run usage metric for this service between start and end."""
    d = api(f"https://monitoring.googleapis.com/v3/projects/{PROJECT}/timeSeries", {
        "filter": f'metric.type="run.googleapis.com/container/{metric}" AND resource.labels.service_name="{SERVICE}"',
        "interval.startTime": start.strftime("%Y-%m-%dT%H:%M:%SZ"), "interval.endTime": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "aggregation.alignmentPeriod": f"{int((end - start).total_seconds())}s",
        "aggregation.perSeriesAligner": "ALIGN_SUM", "aggregation.crossSeriesReducer": "REDUCE_SUM"})
    return sum(p["value"].get("doubleValue", 0) for s in d.get("timeSeries", []) for p in s["points"])


def aud(x):
    return f"A${x:,.2f}"


now = datetime.now(timezone.utc)
start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
days_in_month = calendar.monthrange(now.year, now.month)[1]
elapsed_days = (now - start).total_seconds() / 86400

# ---- what is deployed ----
svc = json.loads(gcloud("run", "services", "describe", SERVICE, "--region", REGION, "--format=json"))
tmpl = svc["spec"]["template"]
limits = tmpl["spec"]["containers"][0]["resources"]["limits"]
vcpu = float(limits["cpu"])
mem_gib = float(limits["memory"].rstrip("Mi")) / 1024 if limits["memory"].endswith("Mi") else float(limits["memory"].rstrip("Gi"))
instance_based = tmpl["metadata"]["annotations"].get("run.googleapis.com/cpu-throttling") == "false"
min_inst = int(tmpl["metadata"]["annotations"].get("autoscaling.knative.dev/minScale", 0))

# ---- prices ----
run_p = prices(RUN)
kind = "Instance-based billing" if instance_based else "Request-based billing"
if instance_based:
    cpu_price = run_p[f"Services CPU (Instance-based billing) in {REGION}"]
    mem_price = run_p[f"Services Memory (Instance-based billing) in {REGION}"]
else:
    sys.exit("This service is not set to 'CPU always allocated' - this script only prices instance-based billing, as deployed by deploy.sh.")
gcs_price = prices(GCS)["Standard Storage Melbourne"]          # per GiB-month (region australia-southeast2)
ar_price = prices(AR)["Artifact Registry Storage"]
secret_price = prices(SECRET)["Secret version replica storage"]

# ---- usage so far this month ----
cpu_s = used("cpu/allocation_time", start, now)
mem_gibs = used("memory/allocation_time", start, now)
run_mtd = cpu_s * cpu_price + mem_gibs * mem_price
awake_h = cpu_s / vcpu / 3600

# ---- storage ----
bucket_gib = int(gcloud("storage", "du", "-s", "--all-versions", f"gs://{BUCKET}").split()[0]) / GIB
repos = json.loads(gcloud("artifacts", "repositories", "list", "--format=json"))
ar_bytes = sum(int(r.get("sizeBytes", 0)) for r in repos if f"/locations/{REGION}/" in r["name"])
ar_gib = ar_bytes / GIB
storage_month = bucket_gib * gcs_price + ar_gib * ar_price
secrets_month = len(SECRETS) * secret_price

# ---- scenarios: the instance is awake H hours per day ----
per_hour = (vcpu * cpu_price + mem_gib * mem_price) * 3600
fixed = storage_month + secrets_month
projected_run = run_mtd / elapsed_days * days_in_month if elapsed_days >= 0.5 else run_mtd

print(f"Prego Cafe - cost estimate for {now:%B %Y}   (prices: Google list, AUD, region {REGION})")
print(f"Cloud Run service '{SERVICE}': {vcpu:g} vCPU, {mem_gib:g} GiB, {kind}, min instances {min_inst}\n")
print(f"SO FAR THIS MONTH (day {elapsed_days:.1f} of {days_in_month})")
print(f"  Cloud Run   {awake_h:6.1f} hours awake  ({cpu_s:,.0f} vCPU-s, {mem_gibs:,.0f} GiB-s)      {aud(run_mtd):>10}")
print(f"  Bucket      {bucket_gib * 1024:6.2f} MiB incl. saved versions (backup)                   {aud(bucket_gib * gcs_price):>10}  per month")
print(f"  Images      {ar_gib * 1024:6.0f} MiB of app images in Artifact Registry                 {aud(ar_gib * ar_price):>10}  per month")
print(f"  Secrets     {len(SECRETS)} secret versions (Secret Manager)                            {aud(secrets_month):>10}  per month")
print("  Cloud Build, logging, monitoring: inside Google's free allowances at this size - counted as nil\n")
print("WHAT A FULL MONTH WOULD COST   (Cloud Run only changes with how long the instance is awake)")
for label, hours in [("quiet   - awake 4 h a day", 4 * days_in_month), ("typical - awake 10 h a day", 10 * days_in_month),
                     ("busy    - awake 16 h a day", 16 * days_in_month), ("worst   - never sleeps (24/7)", 24 * days_in_month)]:
    print(f"  {label:<32} Cloud Run {aud(hours * per_hour):>8}   + other {aud(fixed):>6}   = {aud(hours * per_hour + fixed):>8} a month")
print(f"\n  If the rest of the month looks like the days so far: about {aud(projected_run + fixed)} a month")
print("\nNotes: staff or customer pages left open keep the instance awake (they check for updates every 20 s), so a")
print("       phone left on the admin page all day behaves like 'awake all day'. Free tiers are ignored, so the real")
print("       bill is usually a bit lower. Storage operations (backup uploads) are small and not included.")
