#!/usr/bin/env bash
# Render and install the nginx site for this release
# (deploy.md §8 (Reverse proxy contract)).
# Usage, as root from the checkout: deploy/install-nginx.sh <API_HOST>
#
# Regenerated on every deploy, upgrade and rollback, so never edit the
# installed site file. Site-specific rules (an /admin/ allow-list, real-IP
# settings for a load balancer in front) go in
# /etc/nginx/snippets/microworld-local.conf, which this creates empty once and
# never overwrites. On a host without IPv6 the [::] listen lines are dropped.
set -euo pipefail

API_HOST="${1:?usage: $0 <API_HOST>}"
SRC="$(cd "$(dirname "$0")/nginx" && pwd)"
SITE=/etc/nginx/sites-available/microworld-api
LOCAL=/etc/nginx/snippets/microworld-local.conf

install -d -m 755 /etc/nginx/snippets
install -m 644 "$SRC/microworld-proxy.conf" /etc/nginx/snippets/microworld-proxy.conf
[ -f "$LOCAL" ] || printf '# Site-specific nginx rules for the Microworld API (deploy.md §8 (Reverse proxy contract)). Never overwritten.\n' > "$LOCAL"

tmp="$(mktemp)"
sed "s/api\.example\.com/$API_HOST/g" "$SRC/microworld-api.conf" > "$tmp"
[ -e /proc/net/if_inet6 ] || sed -i '/listen \[::\]/d' "$tmp"
install -m 644 "$tmp" "$SITE"
rm -f "$tmp"
ln -sf "$SITE" /etc/nginx/sites-enabled/microworld-api
rm -f /etc/nginx/sites-enabled/default

nginx -t
systemctl reload nginx
echo "nginx site installed for $API_HOST"
