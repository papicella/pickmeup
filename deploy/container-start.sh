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
  # Run the app while streaming every change to Cloud Storage; Litestream also does a final sync on shutdown
  exec litestream replicate -exec "$APP" "$DB" "$REPLICA_URL"
else
  exec $APP    # no bucket configured (local container test): plain app, temporary data
fi
