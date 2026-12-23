#!/usr/bin/env bash
# Usage: scripts/make_admin.sh [--shop <shop>] <username>            (grant admin)
#        scripts/make_admin.sh [--shop <shop>] <username> --revoke   (remove admin)
# No --shop = Prego Cafe (data/prego.db). With --shop, that shop's own database in data/<shop>/.
cd "$(dirname "$0")/.."
. scripts/shop-local.sh
SHOP_ARG=""
if [ "$1" = "--shop" ]; then SHOP_ARG="$2"; shift 2; fi
local_shop "$SHOP_ARG" || exit 1
[ -z "$1" ] && { echo "Usage: $0 [--shop <shop>] <username> [--revoke]"; exit 1; }
VAL=1; [ "$2" = "--revoke" ] && VAL=0
.venv/bin/python - "$1" "$VAL" "$SHOP_DATA/prego.db" <<'PY'
import sqlite3, sys
user, val, path = sys.argv[1], int(sys.argv[2]), sys.argv[3]
db = sqlite3.connect(path)
n = db.execute("UPDATE users SET is_admin=?, alerts_enabled=CASE WHEN ?=1 THEN 1 ELSE alerts_enabled END WHERE username=?", (val, val, user)).rowcount
db.commit()
print(f"{user}: admin={'yes' if val else 'no'}" if n else f"No such user: {user}")
PY
