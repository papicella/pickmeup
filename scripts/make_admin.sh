#!/usr/bin/env bash
# Usage: scripts/make_admin.sh <username>          (grant admin)
#        scripts/make_admin.sh <username> --revoke (remove admin)
cd "$(dirname "$0")/.."
[ -z "$1" ] && { echo "Usage: $0 <username> [--revoke]"; exit 1; }
VAL=1; [ "$2" = "--revoke" ] && VAL=0
.venv/bin/python - "$1" "$VAL" <<'PY'
import sqlite3, sys
user, val = sys.argv[1], int(sys.argv[2])
db = sqlite3.connect("data/prego.db")
n = db.execute("UPDATE users SET is_admin=?, alerts_enabled=CASE WHEN ?=1 THEN 1 ELSE alerts_enabled END WHERE username=?", (val, val, user)).rowcount
db.commit()
print(f"{user}: admin={'yes' if val else 'no'}" if n else f"No such user: {user}")
PY
