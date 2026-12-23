# Sourced by every deploy/*.sh script (not run on its own).
#
# Every deploy script takes the SHOP NAME as its first argument, and reads that shop's Google Cloud names from
# shops/<shop>.deploy.env. There are NO defaults: with no shop name, or a shop with no .deploy.env file, nothing runs.
# That is what stops a forgotten setting from touching another shop (the shops share one Google project).
#
# What it checks before anything else happens:
#   - the shop name looks right and shops/<shop>.json exists
#   - shops/<shop>.deploy.env exists and sets every name below (ambient PROJECT_ID, SERVICE, BUCKET ... in your
#     shell are ignored and cleared, so a stale export cannot leak in)
#   - no OTHER shop's .deploy.env uses the same service, bucket, service account or secret names in the same
#     Google project (a copied file with forgotten edits would otherwise overwrite that shop)

SHOP_ENV_KEYS="PROJECT_ID REGION SCHED_REGION SERVICE BUCKET SA_NAME KEY_SECRET ADMIN_SECRET REMINDER_SECRET"
SHOP_ENV_UNIQUE="SERVICE BUCKET SA_NAME KEY_SECRET ADMIN_SECRET REMINDER_SECRET"

shop_env_die() { echo "!! $*" >&2; return 1; }

load_shop_env() {
  local shop="${1:-}" root file k other f ov op
  root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  if [ -z "$shop" ] || [[ "$shop" == -* ]]; then
    echo "!! Say which shop, e.g.  $(basename "$0") pregocafe ...   (nothing runs without a shop name)" >&2
    echo "   Shops here: $(cd "$root/shops" && ls *.deploy.env 2>/dev/null | sed 's/\.deploy\.env$//' | tr '\n' ' ')" >&2
    return 1
  fi
  [[ "$shop" =~ ^[a-z0-9][a-z0-9-]*$ ]] || { shop_env_die "'$shop' is not a valid shop name (lower-case letters, numbers and hyphens)."; return 1; }
  [ -f "$root/shops/$shop.json" ] || { shop_env_die "No shops/$shop.json, so '$shop' is not a shop in this project."; return 1; }
  file="$root/shops/$shop.deploy.env"
  [ -f "$file" ] || { shop_env_die "No shops/$shop.deploy.env. Copy shops/new-shop.deploy.env.example to it and fill in every line."; return 1; }

  for k in $SHOP_ENV_KEYS; do unset "$k"; done
  set -a; . "$file"; set +a
  for k in $SHOP_ENV_KEYS; do
    [ -n "${!k:-}" ] || { shop_env_die "shops/$shop.deploy.env does not set $k."; return 1; }
  done
  [[ "$SA_NAME" =~ ^[a-z][a-z0-9-]{4,28}[a-z0-9]$ ]] || { shop_env_die "SA_NAME '$SA_NAME' must be 6-30 characters: lower-case letters, numbers, hyphens."; return 1; }
  [[ "$BUCKET" =~ ^[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]$ ]] || { shop_env_die "BUCKET '$BUCKET' is not a valid bucket name."; return 1; }

  for other in "$root"/shops/*.deploy.env; do
    [ -f "$other" ] || continue
    [ "$other" = "$file" ] && continue
    op="$( set +u; unset PROJECT_ID; . "$other" >/dev/null 2>&1; printf %s "${PROJECT_ID:-}" )"
    [ "$op" = "$PROJECT_ID" ] || continue
    for f in $SHOP_ENV_UNIQUE; do
      ov="$( set +u; unset "$f"; . "$other" >/dev/null 2>&1; printf %s "${!f:-}" )"
      if [ -n "$ov" ] && [ "$ov" = "${!f}" ]; then
        shop_env_die "$f '$ov' is also used by $(basename "$other" .deploy.env) in the same project. Give '$shop' its own $f in shops/$shop.deploy.env."
        return 1
      fi
    done
  done
  SHOP="$shop"; export SHOP $SHOP_ENV_KEYS
}
