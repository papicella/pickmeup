#!/usr/bin/env bash
# Database check for a deploy. deploy/deploy.sh runs it twice:
#
#   deploy/check-db.sh <shop> before    BEFORE the new version goes out: note how many users and orders the live site
#                                has (read from the line the app prints every time it starts) and which
#                                revision is serving now. Never stops the deploy.
#   deploy/check-db.sh <shop> after     AFTER it goes out: wake the new version, wait for it to report what it loaded, and
#                                compare. FAILS (exit 1) if orders went down, every user vanished, or the new version
#                                never reported in. The message says how to roll back and where the backup is.
#
# Both read only the logs and one public page. They change nothing. Users CAN legitimately go down (a customer
# deleting their own account), so a smaller user count is a warning, not a failure; orders never go down.
set -Eeuo pipefail

cd "$(dirname "$0")/.."
. deploy/shop-env.sh
load_shop_env "${1:-}" || exit 1          # PROJECT_ID, REGION, SERVICE and BUCKET come from shops/<shop>.deploy.env
MODE="${2:-}"
STATE="${CHECK_DB_STATE:-${TMPDIR:-/tmp}/prego-db-before-${SHOP}.txt}"
WAIT_TRIES="${CHECK_DB_TRIES:-15}"        # x 10 seconds = how long the "after" check waits for the new version to report

[ "$MODE" = "before" ] || [ "$MODE" = "after" ] || { echo "usage: deploy/check-db.sh <shop> before|after" >&2; exit 2; }
command -v gcloud >/dev/null || { echo "gcloud is not installed."; exit 1; }
g() { gcloud "$@" --project "$PROJECT_ID"; }

# "[prego] shop: pregocafe | database: /app/data/prego.db (15 users, 19 orders)" -> "15 19"
parse_counts() { sed -nE 's/.*\(([0-9]+) users, ([0-9]+) orders\).*/\1 \2/p' | head -1; }

# newest start-up line (optionally only from one revision); prints "<time> <users> <orders>" or nothing
last_start_line() {
  local since="$1" rev="${2:-}" filter line
  filter="resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"$SERVICE\" AND textPayload:\"[prego] shop:\" AND timestamp>=\"$since\""
  [ -n "$rev" ] && filter="$filter AND resource.labels.revision_name=\"$rev\""
  line="$(g logging read "$filter" --limit 1 --order desc --format='value(timestamp,textPayload)' 2>/dev/null || true)"
  [ -n "$line" ] || return 0
  local counts; counts="$(printf '%s\n' "$line" | parse_counts)"
  [ -n "$counts" ] && echo "$(printf '%s' "$line" | cut -f1) $counts"
}

serving_revision() { g run services describe "$SERVICE" --region "$REGION" --format='value(status.latestReadyRevisionName)' 2>/dev/null || true; }

if [ "$MODE" = "before" ]; then
  month_ago="$(date -u -v-30d +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u -d '30 days ago' +%Y-%m-%dT%H:%M:%SZ)"
  prev="$(serving_revision)"
  found="$(last_start_line "$month_ago")"
  if [ -n "$found" ]; then
    read -r when users orders <<<"$found"
    printf 'users=%s\norders=%s\nprev_rev=%s\n' "$users" "$orders" "$prev" > "$STATE"
    echo "    Live database before this deploy: $users users, $orders orders (as loaded at the last start, $when)"
    echo "    Serving revision now: ${prev:-unknown}"
  else
    printf 'users=\norders=\nprev_rev=%s\n' "$prev" > "$STATE"
    echo "    (no start-up record found in the last 30 days, so the after-deploy check can only confirm the new version loads a database)"
  fi
  exit 0
fi

# ---- after ----
[ -f "$STATE" ] || { echo "No 'before' record ($STATE). Run: deploy/check-db.sh $SHOP before" >&2; exit 1; }
before_users="$(sed -n 's/^users=//p' "$STATE")"; before_orders="$(sed -n 's/^orders=//p' "$STATE")"; prev_rev="$(sed -n 's/^prev_rev=//p' "$STATE")"
URL="$(g run services describe "$SERVICE" --region "$REGION" --format='value(status.url)')"
NEW_REV="$(serving_revision)"
rollback_help() {
  echo "   The data is safe in the bucket, and the pre-deploy backup is at gs://${BUCKET}/backups/latest." >&2
  if [ -n "$prev_rev" ] && [ "$prev_rev" != "$NEW_REV" ]; then
    echo "   To go back to the previous version right now:" >&2
    echo "     gcloud run services update-traffic $SERVICE --to-revisions=${prev_rev}=100 --region $REGION --project $PROJECT_ID" >&2
  fi
}
fail() { echo >&2; echo "!! DATABASE CHECK FAILED: $1" >&2; rollback_help; exit 1; }

echo "    New revision: ${NEW_REV:-unknown}. Waking it and waiting for it to report its database..."
since="$(date -u -v-20M +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u -d '20 minutes ago' +%Y-%m-%dT%H:%M:%SZ)"
found=""
for _ in $(seq 1 "$WAIT_TRIES"); do
  curl -s -o /dev/null --max-time 20 "$URL/login" || true           # a visit makes Cloud Run start the new version
  found="$(last_start_line "$since" "$NEW_REV")"
  [ -n "$found" ] && break
  sleep 10
done
[ -n "$found" ] || fail "the new version (${NEW_REV:-?}) did not report a database in $((WAIT_TRIES * 10)) seconds. It may not have started."
read -r when users orders <<<"$found"

code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 "$URL/login" || true)"
[ "$code" = "200" ] || fail "the sign-in page answered $code instead of 200."

if [ -n "$before_orders" ]; then
  [ "$orders" -ge "$before_orders" ] || fail "orders went DOWN: $before_orders before, $orders now."
  if [ "$users" -eq 0 ] && [ "$before_users" -gt 0 ]; then fail "the new version has no users but there were $before_users before."; fi
  if [ "$users" -lt "$before_users" ]; then
    echo "    WARNING: users went from $before_users to $users. That is normal only if customers deleted their own accounts."
  fi
  echo "    Database check OK: $users users, $orders orders (before: $before_users users, $before_orders orders). Sign-in page: 200."
else
  [ "$users" -gt 0 ] || fail "the new version loaded a database with no users."
  echo "    Database check OK: $users users, $orders orders. Sign-in page: 200. (No earlier count to compare with.)"
fi
