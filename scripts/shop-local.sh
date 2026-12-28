# Sourced by start.sh, stop.sh and create-admin.sh (not run on its own).
#
#   local_shop [shop]    picks which shop to run on THIS computer. No name = Prego, exactly as before.
#
# Prego keeps using data/ and port 8006. Any other shop gets its OWN folder, data/<shop>/, so its database, session
# key, log and pid file never mix with Prego's, and its own port (8100-8199, worked out from the name, so it is the
# same every time). That means two shops can run side by side.
local_shop() {
  SHOP="${1:-pregocafe}"
  [[ "$SHOP" =~ ^[a-z0-9][a-z0-9_-]*$ ]] || { echo "'$SHOP' is not a valid shop name (lower-case letters, numbers, - and _)." >&2; return 1; }
  [ -f "shops/$SHOP.json" ] || { echo "There is no shops/$SHOP.json, so '$SHOP' is not a shop here." >&2
    echo "Shops: $(cd shops && ls *.json 2>/dev/null | grep -v '\.menu\.json$' | grep -v '\.load-menu\.json$' | sed 's/\.json$//' | tr '\n' ' ')" >&2; return 1; }
  if [ "$SHOP" = "pregocafe" ]; then
    SHOP_DATA="data"; DEFAULT_PORT=8006
  else
    SHOP_DATA="data/$SHOP"; DEFAULT_PORT=$((8100 + $(printf %s "$SHOP" | cksum | cut -d' ' -f1) % 100))
  fi
  PORT="${PORT:-$DEFAULT_PORT}"
  PIDFILE="$SHOP_DATA/app.pid"
  LOG="$SHOP_DATA/app.log"
}
