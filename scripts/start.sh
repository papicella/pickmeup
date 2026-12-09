#!/usr/bin/env bash
# Start Prego Cafe in the background on port 8006.
set -e
cd "$(dirname "$0")/.."
PORT="${PORT:-8006}"
PIDFILE=data/app.pid
LOG=data/app.log

if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "Prego Cafe already running (pid $(cat "$PIDFILE")) on http://localhost:$PORT"
  exit 0
fi

if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi

mkdir -p data
# A leftover PREGO_DATA_DIR (e.g. from testing) would silently point the app at the wrong database.
# Local runs always use this folder's data/ - the real one.
unset PREGO_DATA_DIR
PORT="$PORT" nohup .venv/bin/python app.py >"$LOG" 2>&1 &
echo $! >"$PIDFILE"
sleep 1
if kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "Prego Cafe started (pid $(cat "$PIDFILE")) on http://localhost:$PORT"
  echo "Logs: $LOG"
  sleep 2; grep -h "\[prego\]" "$LOG" | tail -1
else
  echo "Failed to start; see $LOG"; rm -f "$PIDFILE"; exit 1
fi
