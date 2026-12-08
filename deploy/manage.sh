#!/usr/bin/env bash
# Run a Django management command as the service user, with production settings
# (deploy.md §11 (Deploy sequence)). Usage, as root or as the microworld user:
#   /srv/microworld/deploy/manage.sh migrate --noinput
#   /srv/microworld/deploy/manage.sh bootstrap_superadmin --username owner --email owner@example.com
set -euo pipefail

APP_DIR="${APP_DIR:-/srv/microworld}"
SERVICE_USER="${SERVICE_USER:-microworld}"

if [[ $# -eq 0 ]]; then
  echo "usage: $0 <management command> [arguments...]" >&2
  exit 64
fi

cd "$APP_DIR/backend"
if [[ "$(id -un)" == "$SERVICE_USER" ]]; then
  exec env ENVIRONMENT=production "$APP_DIR/.venv/bin/python" manage.py "$@"
fi
exec runuser -u "$SERVICE_USER" -- env ENVIRONMENT=production "$APP_DIR/.venv/bin/python" manage.py "$@"
