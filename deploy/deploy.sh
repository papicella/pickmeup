#!/usr/bin/env bash
# Deploy Prego Cafe to Google Cloud Run.
#
#   deploy/deploy.sh          ask for confirmation, then deploy
#   deploy/deploy.sh --yes    deploy without asking
#
# Safe to run again: it updates the existing service and keeps all data.
# Settings can be overridden, e.g.  REGION=australia-southeast1 deploy/deploy.sh
set -Eeuo pipefail
# If anything fails, say where instead of stopping silently.
trap 'rc=$?; echo; echo "!! deploy.sh stopped at line $LINENO (exit code $rc). Nothing after that line ran." >&2; echo "   Fix the problem above and run it again - it is safe to re-run." >&2' ERR

PROJECT_ID="${PROJECT_ID:-my-project-for-pas}"
REGION="${REGION:-australia-southeast2}"            # Melbourne
SERVICE="${SERVICE:-prego-cafe}"
SHOP="${SHOP:-pregocafe}"                            # which shops/<name>.json settings file to use (name, logo, welcome, footer)
BUCKET="${BUCKET:-${PROJECT_ID}-prego-data}"        # holds the database copy (Litestream)
SA_NAME="prego-cafe-run"
SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
KEY_SECRET="prego-secret-key"                       # session signing key
ADMIN_SECRET="prego-admin-password"                 # password for the 'admin' account
REMINDER_SECRET="prego-reminder-token"              # shared secret between Cloud Scheduler and the morning-reminder address

cd "$(dirname "$0")/.."
command -v gcloud >/dev/null || { echo "gcloud is not installed. See https://cloud.google.com/sdk/docs/install"; exit 1; }
ACCOUNT="$(gcloud auth list --filter=status:ACTIVE --format='value(account)' 2>/dev/null || true)"
[ -n "$ACCOUNT" ] || { echo "Not logged in to Google Cloud. Run:  gcloud auth login"; exit 1; }

echo "About to deploy Prego Cafe"
echo "  Google project : $PROJECT_ID"
echo "  Region         : $REGION"
echo "  Service name   : $SERVICE"
echo "  Shop settings  : shops/${SHOP}.json"
echo "  Data bucket    : gs://$BUCKET"
echo "  Signed in as   : $ACCOUNT"
if [ "${1:-}" != "--yes" ]; then
  read -r -p "Continue? [y/N] " ans
  [[ "$ans" =~ ^[Yy]$ ]] || { echo "Cancelled."; exit 0; }
fi

g() { gcloud "$@" --project "$PROJECT_ID"; }

echo "==> Turning on the Google Cloud services needed"
g services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com storage.googleapis.com iam.googleapis.com

PROJECT_NUMBER="$(g projects describe "$PROJECT_ID" --format='value(projectNumber)')"
BUILD_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
echo "==> Letting Cloud Build build the app (needed on newer projects)"
for role in roles/cloudbuild.builds.builder roles/artifactregistry.writer roles/storage.objectViewer; do
  g projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$BUILD_SA" --role "$role" \
    --condition=None --quiet >/dev/null || true
done

echo "==> Service account for the app"
if ! g iam service-accounts describe "$SA_EMAIL" >/dev/null 2>&1; then
  g iam service-accounts create "$SA_NAME" --display-name "Prego Cafe (Cloud Run)"
  echo "    waiting for the new account to be ready..."; sleep 20
fi

echo "==> Storage bucket for the database copy"
if ! g storage buckets describe "gs://$BUCKET" >/dev/null 2>&1; then
  g storage buckets create "gs://$BUCKET" --location "$REGION" \
    --uniform-bucket-level-access --public-access-prevention
fi
g storage buckets add-iam-policy-binding "gs://$BUCKET" \
  --member "serviceAccount:$SA_EMAIL" --role roles/storage.objectAdmin >/dev/null

echo "==> Protecting the data (object versioning on, old versions cleared after 14 days)"
# Versioning keeps earlier copies of every file, so an accidental delete or overwrite can be undone.
# The rule stops old versions piling up (the database copy is rewritten constantly).
LIFECYCLE="$(mktemp)"
cat > "$LIFECYCLE" <<'JSON'
{"rule": [{"action": {"type": "Delete"}, "condition": {"isLive": false, "daysSinceNoncurrentTime": 14}}]}
JSON
g storage buckets update "gs://$BUCKET" --versioning --lifecycle-file="$LIFECYCLE"
rm -f "$LIFECYCLE"

echo "==> Secrets"
random_hex() { od -An -N32 -tx1 /dev/urandom | tr -d ' \n'; }
# 8 readable characters (no 0/O or 1/l/I). Reads a fixed amount of random data, so nothing is
# cut off mid-stream (cutting a pipe short is what made the first version stop silently).
random_password() {
  local pw=""
  while [ "${#pw}" -lt 8 ]; do
    pw="$(head -c 512 /dev/urandom | LC_ALL=C tr -dc 'abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789')"
  done
  printf %s "${pw:0:8}"
}
if ! g secrets describe "$KEY_SECRET" >/dev/null 2>&1; then
  random_hex | g secrets create "$KEY_SECRET" --replication-policy=automatic --data-file=-
fi
if ! g secrets describe "$REMINDER_SECRET" >/dev/null 2>&1; then
  random_hex | g secrets create "$REMINDER_SECRET" --replication-policy=automatic --data-file=-
fi
NEW_ADMIN_PASSWORD=""
if ! g secrets describe "$ADMIN_SECRET" >/dev/null 2>&1; then
  NEW_ADMIN_PASSWORD="$(random_password)"
  printf %s "$NEW_ADMIN_PASSWORD" | g secrets create "$ADMIN_SECRET" --replication-policy=automatic --data-file=-
fi
for s in "$KEY_SECRET" "$ADMIN_SECRET" "$REMINDER_SECRET"; do
  g secrets add-iam-policy-binding "$s" --member "serviceAccount:$SA_EMAIL" \
    --role roles/secretmanager.secretAccessor >/dev/null
done

echo "==> Backing up the live database first"
# Every deploy to an EXISTING site takes a backup first (deploy/backup-db.sh keeps one copy, backups/latest).
# If the backup fails, set -e stops the deploy here, before anything changes. A brand-new site has nothing to back up.
if g run services describe "$SERVICE" --region "$REGION" >/dev/null 2>&1; then
  [ -x deploy/backup-db.sh ] || { echo "deploy/backup-db.sh is missing or not executable, so I will not deploy without a backup." >&2; exit 1; }
  PROJECT_ID="$PROJECT_ID" BUCKET="$BUCKET" deploy/backup-db.sh
  # Tidy old Litestream generations (keeps the newest 3) so the next backup stays quick. It only runs after the
  # backup above succeeded, and a problem here never stops the deploy - it just means the bucket is not tidied this time.
  if [ -x deploy/trim-generations.sh ]; then
    PROJECT_ID="$PROJECT_ID" BUCKET="$BUCKET" deploy/trim-generations.sh --yes \
      || echo "    (could not tidy old database copies this time - the deploy goes on; the backup is safe)"
  fi
else
  echo "    first deploy - no live database yet, nothing to back up"
fi

echo "==> Noting what the live database holds now (checked again after the deploy)"
export CHECK_DB_STATE="$(mktemp)"
PROJECT_ID="$PROJECT_ID" REGION="$REGION" SERVICE="$SERVICE" deploy/check-db.sh before || echo "    (could not read the current counts - the deploy goes on)"

echo "==> Building and deploying (this takes a few minutes)"
# Scales to zero: no instance (and no compute charge) while nobody is using the site; Cloud Run
# starts one on the next visit (a few seconds) and shuts it down after it has been idle for a
# while (Cloud Run decides this - up to ~15 minutes, it cannot be set). Never more than ONE
# instance, because SQLite has a single writer. CPU stays allocated while the instance is up so
# every order is copied to Cloud Storage straight away, and --cpu-boost speeds up the start.
ENV_VARS="COOKIE_SECURE=1,REPLICA_URL=gcs://${BUCKET}/prego,SHOP=${SHOP}"
[ -z "${PLAN:-}" ] || ENV_VARS="${ENV_VARS},PLAN=${PLAN}"      # optional one-off override of the shop file's plan (see README, "Plans")
g run deploy "$SERVICE" --source . --region "$REGION" \
  --service-account "$SA_EMAIL" --allow-unauthenticated \
  --min-instances 0 --max-instances 1 --no-cpu-throttling --cpu-boost \
  --cpu 1 --memory 512Mi --timeout 300 \
  --set-env-vars "$ENV_VARS" \
  --set-secrets "SECRET_KEY=${KEY_SECRET}:latest,ADMIN_PASSWORD=${ADMIN_SECRET}:latest,REMINDER_TOKEN=${REMINDER_SECRET}:latest" \
  --quiet

URL="$(g run services describe "$SERVICE" --region "$REGION" --format='value(status.url)')"
echo
echo "============================================================"
echo " Prego Cafe is live:  $URL"
echo "============================================================"
# Shown on EVERY deploy: the command to read the admin password, and the password itself.
ADMIN_COMMAND="gcloud secrets versions access latest --secret=${ADMIN_SECRET} --project ${PROJECT_ID}"
ADMIN_PASSWORD_NOW="$(g secrets versions access latest --secret="$ADMIN_SECRET" 2>/dev/null || true)"
echo " Admin sign-in"
echo "   Username: admin"
echo "   Password: ${ADMIN_PASSWORD_NOW:-(could not read it - run the command below)}"
if [ -n "$NEW_ADMIN_PASSWORD" ]; then
  echo "   (first deploy: this password was just generated and the admin account is created on first start)"
fi
echo " To show the admin password again at any time, run:"
echo "   $ADMIN_COMMAND"
echo " Scaling: runs ONE instance only while the site is in use, scales to zero when idle."
echo "          (the first visit after a quiet spell takes a few seconds longer to load)"
echo " Logs: gcloud run services logs read $SERVICE --region $REGION --project $PROJECT_ID"

# Last step: prove the new version loaded the live database (and not an empty one). If this fails the script exits with an
# error and prints how to roll back; the backup taken at the start is untouched.
echo
echo "==> Checking the database after the deploy"
PROJECT_ID="$PROJECT_ID" REGION="$REGION" SERVICE="$SERVICE" BUCKET="$BUCKET" deploy/check-db.sh after
