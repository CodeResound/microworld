#!/usr/bin/env bash
# Install this release's systemd units and retire any the release no longer
# ships. Used by deploy.md §11 (Deploy sequence), deploy.md §14 (Upgrade
# sequence) and deploy.md §18 (Rollback). Run as root from the checkout. It enables and starts nothing; the calling step does that.
# Local tuning lives in drop-ins (/etc/systemd/system/<unit>.d/), which this
# never touches.
set -euo pipefail

SRC="$(cd "$(dirname "$0")/systemd" && pwd)"
DEST=/etc/systemd/system

install -m 644 "$SRC"/*.service "$SRC"/*.timer "$DEST"/

for unit in "$DEST"/microworld-*.timer "$DEST"/microworld-*.service; do
  [ -e "$unit" ] || continue
  name="$(basename "$unit")"
  if [ ! -f "$SRC/$name" ]; then
    systemctl disable --now "$name" 2>/dev/null || true
    rm -f "$unit"
    echo "retired $name"
  fi
done

systemctl daemon-reload
echo "units installed from $SRC"
