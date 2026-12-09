#!/bin/sh
# Container entry point (runs inside Cloud Run, not on your Mac).
set -e
DB="$PREGO_DATA_DIR/prego.db"
# Litestream calls Google Cloud Storage "gcs://", not "gs://" - accept either
case "${REPLICA_URL:-}" in gs://*) REPLICA_URL="gcs://${REPLICA_URL#gs://}" ;; esac
APP="gunicorn --bind 0.0.0.0:${PORT:-8080} --workers 1 --threads 8 --timeout 0 app:app"

if [ -n "$REPLICA_URL" ]; then
  # Bring back the latest copy of the database from Cloud Storage (skipped on the very first start)
  litestream restore -if-db-not-exists -if-replica-exists -o "$DB" "$REPLICA_URL"
  # SAFETY: if the bucket already holds a copy of the database but nothing was restored, do NOT start. Starting
  # would open a blank database (no users, no orders) as if it were the live site. Stopping keeps the data safe in
  # the bucket until someone fixes the cause. A brand-new shop (nothing in the bucket yet) starts normally.
  if [ ! -s "$DB" ]; then
    if ! GENS="$(litestream generations "$REPLICA_URL" 2>&1)"; then
      echo "[prego] STOP: could not check the backup in $REPLICA_URL, so not starting with an empty database." >&2
      echo "$GENS" >&2
      exit 1
    fi
    if [ "$(printf '%s\n' "$GENS" | tail -n +2 | grep -c .)" -gt 0 ]; then
      echo "[prego] STOP: the backup in $REPLICA_URL has data, but it was not restored." >&2
      echo "[prego] Not starting with an empty database. Check the Litestream lines above (permissions? bucket?)." >&2
      echo "[prego] The data is still in the bucket. A manual copy is at backups/latest (see deploy/backup-db.sh)." >&2
      exit 1
    fi
    echo "[prego] no backup found yet - starting a new database"
  fi
  # Run the app while streaming every change to Cloud Storage; Litestream also does a final sync on shutdown
  exec litestream replicate -exec "$APP" "$DB" "$REPLICA_URL"
else
  exec $APP    # no bucket configured (local container test): plain app, temporary data
fi
