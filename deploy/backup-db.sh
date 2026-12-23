#!/usr/bin/env bash
# Back up the LIVE Prego Cafe database. Run this before every deploy:
#
#   deploy/backup-db.sh <shop>      (deploy.sh already runs it for you)
#
# It copies the live database copy (the Litestream replica in the Cloud Storage bucket) to ONE
# backup folder in the same bucket:  gs://<bucket>/backups/latest/   (each run replaces the last).
# The new copy is built and checked first; the old backup is only replaced once the new one is
# complete. The live site is not touched - it only reads the live copy.
# Run it BEFORE a deploy, not after something has gone wrong (it would replace the good backup).
# To bring a backup back, ask Claude (or see "litestream restore" in deploy/container-start.sh).
set -Eeuo pipefail
trap 'echo "!! backup FAILED at line $LINENO - do NOT deploy until this works." >&2' ERR

cd "$(dirname "$0")/.."
. deploy/shop-env.sh
load_shop_env "${1:-}" || exit 1          # PROJECT_ID and BUCKET come from shops/<shop>.deploy.env
SRC="gs://${BUCKET}/prego"
DEST="gs://${BUCKET}/backups/latest"
NEW="gs://${BUCKET}/backups/incoming"

command -v gcloud >/dev/null || { echo "gcloud is not installed."; exit 1; }
[ -n "$(gcloud auth list --filter=status:ACTIVE --format='value(account)' 2>/dev/null)" ] \
  || { echo "Not logged in to Google Cloud. Run:  gcloud auth login"; exit 1; }

# Refuse to "back up" nothing: the live copy must exist and have files in it.
SRC_COUNT="$(gcloud storage ls -r "$SRC/" --project "$PROJECT_ID" 2>/dev/null | grep -c '\.lz4$' || true)"
[ "$SRC_COUNT" -gt 0 ] || { echo "No live database copy found at $SRC - nothing to back up."; false; }

echo "Backing up $SRC_COUNT files from $SRC"
gcloud storage rm -r "$NEW" --project "$PROJECT_ID" --quiet >/dev/null 2>&1 || true     # leftover from a failed run
gcloud storage cp -r "$SRC" "$NEW" --project "$PROJECT_ID" --quiet --no-user-output-enabled

# Check the new copy is complete before it replaces the old backup.
NEW_COUNT="$(gcloud storage ls -r "$NEW/" --project "$PROJECT_ID" 2>/dev/null | grep -c '\.lz4$' || true)"
[ "$NEW_COUNT" -eq "$SRC_COUNT" ] || { echo "Copy incomplete ($NEW_COUNT of $SRC_COUNT files). The previous backup was kept."; false; }

gcloud storage rm -r "$DEST" --project "$PROJECT_ID" --quiet >/dev/null 2>&1 || true   # none yet on the first run
gcloud storage cp -r "$NEW" "$DEST" --project "$PROJECT_ID" --quiet --no-user-output-enabled
gcloud storage rm -r "$NEW" --project "$PROJECT_ID" --quiet >/dev/null 2>&1
FINAL="$(gcloud storage ls -r "$DEST/" --project "$PROJECT_ID" 2>/dev/null | grep -c '\.lz4$' || true)"
[ "$FINAL" -eq "$SRC_COUNT" ] || { echo "Final check failed ($FINAL of $SRC_COUNT files) - run it again before deploying."; false; }

echo "Backup OK: $DEST ($FINAL files, taken $(date '+%Y-%m-%d %H:%M'))"
