#!/usr/bin/env bash
# Tidy the live database copy in the Cloud Storage bucket by removing OLD Litestream "generations".
#
#   deploy/trim-generations.sh <shop>          # dry run: shows what it WOULD delete, deletes nothing
#   deploy/trim-generations.sh <shop> --yes    # really delete
#
# Why: every time the app wakes up Litestream can start a new generation folder (with its own snapshot),
# so the bucket slowly fills with hundreds of folders nobody needs. They make deploy/backup-db.sh slow,
# because it copies every file. A restore only ever uses the NEWEST generation.
#
# Safety:
#  - The newest KEEP generations (default 3, judged by when files were last written) are never touched,
#    so the one the running site is writing to is always safe.
#  - It refuses to delete unless a backup exists (backups/latest). deploy.sh runs the backup first.
#  - It never deletes if there are KEEP or fewer generations.
#  - Customers' orders live in the database, not in these old folders: the newest generation holds the
#    whole current database (snapshot + changes), and so does the backup.
set -Eeuo pipefail
trap 'echo "!! trim FAILED at line $LINENO - nothing more was deleted." >&2' ERR

cd "$(dirname "$0")/.."
. deploy/shop-env.sh
load_shop_env "${1:-}" || exit 1          # PROJECT_ID and BUCKET come from shops/<shop>.deploy.env
shift
SRC="${SRC:-gs://${BUCKET}/prego/generations}"       # SRC and NEED_BACKUP are overridden only by tests
KEEP="${KEEP:-3}"
NEED_BACKUP="${NEED_BACKUP:-1}"
DO_DELETE=0
[ "${1:-}" = "--yes" ] && DO_DELETE=1

command -v gcloud >/dev/null || { echo "gcloud is not installed."; exit 1; }
case "$KEEP" in ''|*[!0-9]*) echo "KEEP must be a number."; exit 1;; esac
[ "$KEEP" -ge 2 ] || { echo "KEEP must be at least 2."; exit 1; }

if [ "$NEED_BACKUP" = "1" ]; then
  HAVE="$(gcloud storage ls -r "gs://${BUCKET}/backups/latest/" --project "$PROJECT_ID" 2>/dev/null | grep -c '\.lz4$' || true)"
  [ "$HAVE" -gt 0 ] || { echo "No backup found at gs://${BUCKET}/backups/latest - run deploy/backup-db.sh $SHOP first. Nothing deleted."; exit 1; }
fi

# "size time url" for every file, then: newest write time per generation, newest generation first
LIST="$(gcloud storage ls -l -r "$SRC/" --project "$PROJECT_ID" 2>/dev/null | grep 'gs://' | grep -v ':$' || true)"
[ -n "$LIST" ] || { echo "Nothing found under $SRC - nothing to trim."; exit 0; }
GENS="$(printf '%s\n' "$LIST" | awk -v src="$SRC/" '
  { if ($2 !~ /^20[0-9][0-9]-/) next            # columns are: size, time, url
    url=$3; sub("^" src, "", url); split(url, p, "/"); g=p[1]
    if ($2 > t[g]) t[g]=$2; n[g]++ }
  END { for (g in t) print t[g], g, n[g] }' | sort -r)"
TOTAL="$(printf '%s\n' "$GENS" | wc -l | tr -d ' ')"
FILES="$(printf '%s\n' "$LIST" | wc -l | tr -d ' ')"
echo "Found $TOTAL generation folders ($FILES files) under $SRC"

if [ "$TOTAL" -le "$KEEP" ]; then echo "Only $TOTAL - nothing to trim (keeping the newest $KEEP)."; exit 0; fi

echo "Keeping the newest $KEEP:"
printf '%s\n' "$GENS" | head -n "$KEEP" | awk '{print "   keep  " $2 "  last written " $1 "  (" $3 " files)"}'
OLD="$(printf '%s\n' "$GENS" | tail -n +"$((KEEP + 1))" | awk '{print $2}')"
OLD_N="$(printf '%s\n' "$OLD" | wc -l | tr -d ' ')"
echo "Older generations to remove: $OLD_N"

if [ "$DO_DELETE" -ne 1 ]; then
  echo "Dry run - nothing deleted. Run again with --yes to delete them."
  exit 0
fi

# delete in batches so it is one request per batch, not one per folder
printf '%s\n' "$OLD" | awk -v src="$SRC/" '{print src $1}' | xargs -n 40 gcloud storage rm -r --project "$PROJECT_ID" --quiet >/dev/null
LEFT="$(gcloud storage ls "$SRC/" --project "$PROJECT_ID" 2>/dev/null | grep -c . || true)"
echo "Trim OK: $LEFT generation folders left (was $TOTAL)."
