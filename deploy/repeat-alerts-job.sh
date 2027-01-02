#!/usr/bin/env bash
# Create or update the Cloud Scheduler job that re-alerts the ADMIN phones while an order is still waiting (run AFTER deploy/deploy.sh).
# It calls the app every minute during the shop's opening hours; the app sends a "still waiting" alert to the staff
# phones 2 and 5 minutes after an order arrives, only while the order is still pending. Customers never get these.
#
#   deploy/repeat-alerts-job.sh <shop>            create/update the job from the shop's opening hours (shops/<shop>.json "hours")
#   deploy/repeat-alerts-job.sh <shop> --pause    stop the re-alerts
#   deploy/repeat-alerts-job.sh <shop> --resume   start them again
#   deploy/repeat-alerts-job.sh <shop> --delete   remove the job
#
# The shop name is required; the project, region, service and secret names come from shops/<shop>.deploy.env.
# It uses the same shared secret as the morning reminders (REMINDER_SECRET), so there is nothing new to set up.
# Cost: Cloud Scheduler gives 3 free jobs per billing account, then $0.10 a job a month. Calling the app once a minute
# during opening hours is a few thousand requests a month, far inside Cloud Run's free allowance.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
. deploy/shop-env.sh
load_shop_env "${1:-}" || exit 1
shift
JOB="${SERVICE}-repeat-alerts"
g() { gcloud "$@" --project "$PROJECT_ID"; }

case "${1:-}" in
  --pause)  g scheduler jobs pause  "$JOB" --location "$SCHED_REGION"; exit 0 ;;
  --resume) g scheduler jobs resume "$JOB" --location "$SCHED_REGION"; exit 0 ;;
  --delete) g scheduler jobs delete "$JOB" --location "$SCHED_REGION" --quiet; exit 0 ;;
  "") ;;
  *) echo "Unknown option $1"; exit 1 ;;
esac

# every minute, from the hour the shop opens to the hour it closes, on the days it is open (no "hours" = every minute, all day)
# the shop's own time zone ("timezone" in its settings file; Melbourne if missing): the schedule below is in that zone
SHOP_TZ="$(python3 -c 'import json,sys; print(json.load(open(f"shops/{sys.argv[1]}.json")).get("timezone") or "Australia/Melbourne")' "$SHOP")"
CRON="$(python3 - "$SHOP" <<'PY'
import json, sys
h = json.load(open(f"shops/{sys.argv[1]}.json")).get("hours")
names = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
if not h:
    print("* * * * *")
else:
    days = h.get("days", names)
    print(f"* {int(h['open'][:2])}-{int(h['close'][:2])} * * " + ",".join(str(names.index(d)) for d in days))
PY
)"

echo "About to set up the 'order still waiting' re-alert job (admin phones only)"
echo "  Project   : $PROJECT_ID"
echo "  Service   : $SERVICE"
echo "  Job       : $JOB  ($SCHED_REGION)"
echo "  Schedule  : $CRON  ($SHOP_TZ), from the opening hours in shops/$SHOP.json"
if [ "${2:-}" != "--yes" ]; then read -r -p "Continue? [y/N] " a; [ "$a" = "y" ] || [ "$a" = "Y" ] || { echo "Cancelled."; exit 0; }; fi

echo "==> Turning on Cloud Scheduler"
g services enable cloudscheduler.googleapis.com
URL="$(g run services describe "$SERVICE" --region "$REGION" --format='value(status.url)')"
TOKEN="$(g secrets versions access latest --secret="$REMINDER_SECRET")"
[ -n "$URL" ] && [ -n "$TOKEN" ] || { echo "Could not read the service address or the shared secret. Run deploy/deploy.sh first." >&2; exit 1; }

ARGS=(--location "$SCHED_REGION" --schedule "$CRON" --time-zone "$SHOP_TZ"
      --uri "$URL/internal/repeat-alerts" --http-method POST --headers "X-Reminder-Token=$TOKEN"
      --attempt-deadline 60s --max-retry-attempts 0)
if g scheduler jobs describe "$JOB" --location "$SCHED_REGION" >/dev/null 2>&1; then
  echo "==> Updating the job"; g scheduler jobs update http "$JOB" "${ARGS[@]}" >/dev/null
else
  echo "==> Creating the job"; g scheduler jobs create http "$JOB" "${ARGS[@]}" >/dev/null
fi
echo "(The job details are not printed because they include the secret token.)"
echo "Done. While an order is still waiting, the admin phones are alerted again after 2 and 5 minutes."
echo "To run it now (it only sends for orders that are due):  gcloud scheduler jobs run $JOB --location $SCHED_REGION --project $PROJECT_ID"
