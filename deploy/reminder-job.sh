#!/usr/bin/env bash
# Create or update the Cloud Scheduler job that sends the morning order reminders (run AFTER deploy/deploy.sh).
#
#   deploy/reminder-job.sh <shop>            create/update the job from shops/<shop>.json ("reminders" time and days)
#   deploy/reminder-job.sh <shop> --pause    stop the reminders (the job still counts towards the free three)
#   deploy/reminder-job.sh <shop> --resume   start them again
#   deploy/reminder-job.sh <shop> --delete   remove the job
#
# The shop name is required; the project, region, service and secret names come from shops/<shop>.deploy.env.
# SCHED_REGION (in that file) is where the job itself lives (Sydney, because Cloud Scheduler is not offered in
# Melbourne; it still calls the Melbourne app). Cost: Cloud Scheduler gives 3 free jobs per billing account, then $0.10 a job a month.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
. deploy/shop-env.sh
load_shop_env "${1:-}" || exit 1
shift
JOB="${SERVICE}-morning-reminders"
g() { gcloud "$@" --project "$PROJECT_ID"; }

case "${1:-}" in
  --pause)  g scheduler jobs pause  "$JOB" --location "$SCHED_REGION"; exit 0 ;;
  --resume) g scheduler jobs resume "$JOB" --location "$SCHED_REGION"; exit 0 ;;
  --delete) g scheduler jobs delete "$JOB" --location "$SCHED_REGION" --quiet; exit 0 ;;
  "") ;;
  *) echo "Unknown option $1"; exit 1 ;;
esac

# the time and days come from the shop settings file, so there is one place to change them
# the shop's own time zone ("timezone" in its settings file; Melbourne if missing): the schedule below is in that zone
SHOP_TZ="$(python3 -c 'import json,sys; print(json.load(open(f"shops/{sys.argv[1]}.json")).get("timezone") or "Australia/Melbourne")' "$SHOP")"
CRON="$(python3 - "$SHOP" <<'PY'
import json, sys
r = json.load(open(f"shops/{sys.argv[1]}.json")).get("reminders", {})
t = r.get("time", "08:00"); days = r.get("days", ["Mon", "Tue", "Wed", "Thu", "Fri"])
names = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
print(f"{int(t[3:])} {int(t[:2])} * * " + ",".join(str(names.index(d)) for d in days))
PY
)"

echo "About to set up the morning reminder job"
echo "  Project   : $PROJECT_ID"
echo "  Service   : $SERVICE"
echo "  Job       : $JOB  ($SCHED_REGION)"
echo "  Schedule  : $CRON  ($SHOP_TZ), from shops/$SHOP.json"
if [ "${2:-}" != "--yes" ]; then read -r -p "Continue? [y/N] " a; [ "$a" = "y" ] || [ "$a" = "Y" ] || { echo "Cancelled."; exit 0; }; fi

echo "==> Turning on Cloud Scheduler"
g services enable cloudscheduler.googleapis.com
URL="$(g run services describe "$SERVICE" --region "$REGION" --format='value(status.url)')"
TOKEN="$(g secrets versions access latest --secret="$REMINDER_SECRET")"
[ -n "$URL" ] && [ -n "$TOKEN" ] || { echo "Could not read the service address or the reminder secret. Run deploy/deploy.sh first." >&2; exit 1; }

ARGS=(--location "$SCHED_REGION" --schedule "$CRON" --time-zone "$SHOP_TZ"
      --uri "$URL/internal/send-reminders" --http-method POST --headers "X-Reminder-Token=$TOKEN"
      --attempt-deadline 180s --max-retry-attempts 0)
if g scheduler jobs describe "$JOB" --location "$SCHED_REGION" >/dev/null 2>&1; then
  echo "==> Updating the job"; g scheduler jobs update http "$JOB" "${ARGS[@]}" >/dev/null
else
  echo "==> Creating the job"; g scheduler jobs create http "$JOB" "${ARGS[@]}" >/dev/null
fi
echo "(The job details are not printed because they include the secret token.)"
echo "Done. Reminders go out at the time in shops/$SHOP.json. To run the job now (it only sends inside the reminder window):"
echo "  gcloud scheduler jobs run $JOB --location $SCHED_REGION --project $PROJECT_ID"
