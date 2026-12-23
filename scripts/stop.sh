#!/usr/bin/env bash
# Stop a shop started by start.sh.   scripts/stop.sh [shop]   (no name = Prego Cafe)
cd "$(dirname "$0")/.."
. scripts/shop-local.sh
local_shop "${1:-}" || exit 1

if [ ! -f "$PIDFILE" ]; then
  echo "$SHOP is not running (no pid file)."
  exit 0
fi
PID=$(cat "$PIDFILE")
if kill -0 "$PID" 2>/dev/null; then
  # Flask debug mode runs a reloader child; stop it along with the parent.
  pkill -P "$PID" 2>/dev/null
  kill "$PID"
  echo "$SHOP stopped (pid $PID)."
else
  echo "Process $PID not running; cleaning up."
fi
rm -f "$PIDFILE"
