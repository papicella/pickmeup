#!/usr/bin/env bash
# Take Prego Cafe off Google Cloud Run.
#
#   deploy/undeploy.sh <shop>            remove the running service only. Your data (the bucket),
#                                 secrets and admin password are KEPT, so deploy.sh brings
#                                 everything back exactly as it was.
#   deploy/undeploy.sh <shop> --purge    also PERMANENTLY delete the database copy, secrets and
#                                 service account. Orders and users cannot be recovered.
set -euo pipefail

# ---------------------------------------------------------------------------
# SAFETY LOCK: this script does nothing until you edit it.
# To really undeploy, change the next line to  UNDEPLOY_ENABLED=true  and save.
# (Change it back to false afterwards so it cannot be run by accident again.)
UNDEPLOY_ENABLED=false
# ---------------------------------------------------------------------------
if [ "$UNDEPLOY_ENABLED" != "true" ]; then
  echo "=============================================================="
  echo " ABOUT TO EXIT - undeploy.sh is LOCKED."
  echo " Nothing has been changed or deleted."
  echo
  echo " This is a safety gate in case it was run by accident."
  echo " To really undeploy, edit deploy/undeploy.sh and set"
  echo "   UNDEPLOY_ENABLED=true"
  echo "=============================================================="
  exit 1
fi

cd "$(dirname "$0")/.."
. deploy/shop-env.sh
load_shop_env "${1:-}" || exit 1          # project, service, bucket, service account and secrets: shops/<shop>.deploy.env
SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
PURGE=0; [ "${2:-}" = "--purge" ] && PURGE=1

command -v gcloud >/dev/null || { echo "gcloud is not installed."; exit 1; }
g() { gcloud "$@" --project "$PROJECT_ID"; }

echo "About to remove the shop '$SHOP': the service '$SERVICE' ($REGION) from project $PROJECT_ID."
if [ "$PURGE" = 1 ]; then
  echo
  echo "  --purge will ALSO PERMANENTLY DELETE:"
  echo "    - the bucket gs://$BUCKET  (ALL orders and users, including old saved versions)"
  echo "    - the secrets $KEY_SECRET, $ADMIN_SECRET and $REMINDER_SECRET"
  echo "    - the service account $SA_EMAIL"
  echo "    - this shop's built app images and its morning-reminder job"
  echo
  read -r -p "Type the project id ($PROJECT_ID) to confirm: " ans
  [ "$ans" = "$PROJECT_ID" ] || { echo "Cancelled."; exit 0; }
else
  read -r -p "Continue? Data is kept. [y/N] " ans
  [[ "$ans" =~ ^[Yy]$ ]] || { echo "Cancelled."; exit 0; }
fi

echo "==> Deleting the Cloud Run service"
if g run services describe "$SERVICE" --region "$REGION" >/dev/null 2>&1; then
  g run services delete "$SERVICE" --region "$REGION" --quiet
else
  echo "    (service not found - already removed)"
fi

if [ "$PURGE" = 1 ]; then
  echo "==> Deleting the data bucket"
  g storage rm --recursive --all-versions "gs://$BUCKET" 2>/dev/null || echo "    (bucket not found)"
  echo "==> Deleting secrets"
  for s in "$KEY_SECRET" "$ADMIN_SECRET" "$REMINDER_SECRET"; do
    g secrets delete "$s" --quiet 2>/dev/null || echo "    ($s not found)"
  done
  echo "==> Deleting the service account"
  g iam service-accounts delete "$SA_EMAIL" --quiet 2>/dev/null || echo "    (service account not found)"
  echo "==> Deleting this shop's built images (only this shop's: the image repository is shared by every shop)"
  # Never delete the repository itself: every shop's images live in it, and a running service needs its image.
  g artifacts packages delete "$SERVICE" --repository=cloud-run-source-deploy --location "$REGION" --quiet 2>/dev/null \
    || echo "    (no images found for $SERVICE)"
  echo "==> Deleting the morning-reminder job, if there is one"
  g scheduler jobs delete "${SERVICE}-morning-reminders" --location "$SCHED_REGION" --quiet 2>/dev/null \
    || echo "    (no reminder job)"
  echo "Everything has been removed."
else
  echo "Done. The service is gone; data, secrets and the admin password are kept."
  echo "Run deploy/deploy.sh $SHOP to bring the app back with all its data."
fi
