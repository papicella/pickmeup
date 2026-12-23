#!/usr/bin/env bash
# Create the "admin" account (admin rights, alerts on) with a random 8 character
# password, and print the password. The password is only shown once.
#
# Usage: scripts/create-admin.sh [shop]           create the account (no shop name = Prego)
#        scripts/create-admin.sh [shop] --reset   admin already exists: set a NEW random password
cd "$(dirname "$0")/.." || exit 1
[ -x .venv/bin/python ] || { echo "No .venv found. Run scripts/start.sh once first."; exit 1; }
. scripts/shop-local.sh
case "${1:-}" in -*|"") SHOP_ARG=""; FLAG="${1:-}" ;; *) SHOP_ARG="$1"; FLAG="${2:-}" ;; esac
local_shop "$SHOP_ARG" || exit 1
unset PREGO_DATA_DIR ADMIN_PASSWORD
[ "$SHOP" = "pregocafe" ] || { mkdir -p "$SHOP_DATA"; export PREGO_DATA_DIR="$PWD/$SHOP_DATA"; }
export SHOP

.venv/bin/python - "$FLAG" <<'PY'
import secrets, sqlite3, sys
sys.path.insert(0, ".")
import app                                  # creates/updates the database tables if needed
from werkzeug.security import generate_password_hash

reset = len(sys.argv) > 1 and sys.argv[1] == "--reset"
# 8 characters; skips look-alikes (0/O, 1/l/I) so it is easy to read out and type
alphabet = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
password = "".join(secrets.choice(alphabet) for _ in range(8))
hashed = generate_password_hash(password, method="pbkdf2:sha256:600000")

db = sqlite3.connect(app.DB_PATH)
exists = db.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()
if exists and not reset:
    print("The 'admin' account already exists. Nothing changed.")
    print("To give it a new password run: scripts/create-admin.sh --reset")
    sys.exit(1)
if exists:
    db.execute("UPDATE users SET password_hash=?, is_admin=1, alerts_enabled=1 WHERE username='admin'", (hashed,))
else:
    db.execute("INSERT INTO users (username, password_hash, name, mobile, is_admin, alerts_enabled)"
               " VALUES ('admin', ?, 'admin', '', 1, 1)", (hashed,))
db.commit()
print("Admin account " + ("password reset" if exists else "created") + ".")
print("  Username: admin")
print("  Password: " + password)
print("Save the password now - it cannot be shown again.")
PY
