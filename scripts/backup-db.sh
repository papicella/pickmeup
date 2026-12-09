#!/usr/bin/env bash
# Kept so the old command still works. The real script lives in deploy/ (it is in git).
exec "$(cd "$(dirname "$0")/.." && pwd)/deploy/backup-db.sh" "$@"
