#!/usr/bin/env bash
# Start a shop on this computer, in the background.
#
#   scripts/start.sh             Prego Cafe on http://localhost:8006 (its database is data/)
#   scripts/start.sh <shop>      another shop, e.g.  scripts/start.sh coffeeco
#                                its OWN database in data/<shop>/ and its own port (printed below), so it
#                                never touches Prego's local data and both can run at once
# Stop with scripts/stop.sh [shop]. The shop must have a shops/<shop>.json file.
set -e
cd "$(dirname "$0")/.."
. scripts/shop-local.sh
local_shop "${1:-}" || exit 1

if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "$SHOP already running (pid $(cat "$PIDFILE")) on http://localhost:$PORT"
  exit 0
fi

if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi

mkdir -p "$SHOP_DATA"
# Settings left in your shell (PREGO_DATA_DIR from testing, SHOP, ADMIN_PASSWORD) must not decide which shop or
# database runs: this script sets them, for the app only, and never changes your shell.
unset PREGO_DATA_DIR ADMIN_PASSWORD
NEW_ADMIN=""
if [ "$SHOP" != "pregocafe" ]; then
  # a shop's first start: make its admin sign-in (username admin) with a random password, shown once below
  if [ ! -f "$SHOP_DATA/prego.db" ]; then
    NEW_ADMIN="$(LC_ALL=C tr -dc 'abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789' </dev/urandom | head -c 8)"
  fi
  export PREGO_DATA_DIR="$PWD/$SHOP_DATA"
fi
[ -z "$NEW_ADMIN" ] || export ADMIN_PASSWORD="$NEW_ADMIN"      # only this script and the app see it, never your shell
export SHOP PORT
nohup .venv/bin/python app.py >"$LOG" 2>&1 &
echo $! >"$PIDFILE"
sleep 1
if kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "$SHOP started (pid $(cat "$PIDFILE")) on http://localhost:$PORT"
  echo "Logs: $LOG"
  [ -z "$NEW_ADMIN" ] || echo "First start for this shop. Admin sign-in:  username admin   password $NEW_ADMIN   (shown once)"
  sleep 2; grep -h "\[prego\]" "$LOG" | tail -1
else
  echo "Failed to start; see $LOG"; rm -f "$PIDFILE"; exit 1
fi
