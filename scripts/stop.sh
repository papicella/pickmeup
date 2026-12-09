#!/usr/bin/env bash
# Stop Prego Cafe (started by start.sh).
cd "$(dirname "$0")/.."
PIDFILE=data/app.pid

if [ ! -f "$PIDFILE" ]; then
  echo "Prego Cafe is not running (no pid file)."
  exit 0
fi
PID=$(cat "$PIDFILE")
if kill -0 "$PID" 2>/dev/null; then
  # Flask debug mode runs a reloader child; stop it along with the parent.
  pkill -P "$PID" 2>/dev/null
  kill "$PID"
  echo "Prego Cafe stopped (pid $PID)."
else
  echo "Process $PID not running; cleaning up."
fi
rm -f "$PIDFILE"
