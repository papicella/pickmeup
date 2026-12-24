#!/usr/bin/env bash
# The shop-visit demo: the full app (prices, food, loyalty card, Counter screen) with sample data,
# on http://localhost:8010. It has its OWN database in data/demo/, so Prego's data is never touched.
#
#   scripts/demo.sh            start it (the first time it fills itself with sample data)
#   scripts/demo.sh stop       stop it
#   scripts/demo.sh reset      stop it, throw the demo data away and start again from fresh sample data
#
# Open two tabs: http://localhost:8010 as a customer, and http://localhost:8010/admin as the admin.
set -e
cd "$(dirname "$0")/.."
DIR="$PWD/data/demo"; PIDFILE="$DIR/app.pid"; LOG="$DIR/app.log"; PORT=8010

running() { [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; }
stop() { if running; then kill "$(cat "$PIDFILE")" && echo "Demo stopped."; else echo "Demo is not running."; fi; rm -f "$PIDFILE"; }

case "${1:-start}" in
  stop) stop; exit 0 ;;
  reset) stop; rm -rf "$DIR"; echo "Demo data cleared." ;;
  start) ;;
  *) echo "Use: scripts/demo.sh [start|stop|reset]"; exit 1 ;;
esac
if running; then echo "Demo already running on http://localhost:$PORT"; exit 0; fi
[ -d .venv ] || { echo "Run scripts/start.sh once first: it sets up the Python environment."; exit 1; }
mkdir -p "$DIR"
# These settings are for the demo process only; nothing here changes your shell or Prego's data.
unset ADMIN_PASSWORD
export PREGO_DATA_DIR="$DIR" PORT
.venv/bin/python scripts/demo_app.py seed >"$LOG" 2>&1 || { echo "Could not set up the demo data; see $LOG"; exit 1; }
nohup .venv/bin/python scripts/demo_app.py run >>"$LOG" 2>&1 &
echo $! >"$PIDFILE"
sleep 3
if running; then
  echo "Demo running on http://localhost:$PORT   (Prego's real data is not used)"
  echo "  Customer tab: username sam   password Coffee-Time-77"
  echo "  Admin tab:    username admin password Demo-Admin-2026!   (http://localhost:$PORT/admin, or /counter)"
else
  echo "Failed to start; see $LOG"; rm -f "$PIDFILE"; exit 1
fi
