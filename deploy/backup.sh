#!/usr/bin/env bash
# Nightly backup: a PostgreSQL custom-format dump and a tarball of MEDIA_ROOT,
# kept for BACKUP_KEEP_DAYS days (deploy.md §17 (Backup and restore)). Run as root
# (the microworld-backup timer does). Writes the stamp of the last complete
# backup to $BACKUP_DIR/latest. Copy the directory off the host, encrypted: a
# backup on the same disk does not survive the disk.
set -euo pipefail

DB_NAME="${DB_NAME:-microworld}"
MEDIA_ROOT="${MEDIA_ROOT:-/var/lib/microworld/media}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/microworld}"
BACKUP_KEEP_DAYS="${BACKUP_KEEP_DAYS:-14}"

stamp="$(date -u +%Y%m%dT%H%M%SZ)"
umask 077
mkdir -p "$BACKUP_DIR"
# A failed run leaves nothing half-written behind.
trap 'rm -f "$BACKUP_DIR"/*.partial' EXIT

runuser -u postgres -- pg_dump --format=custom --no-owner "$DB_NAME" > "$BACKUP_DIR/db-$stamp.dump.partial"
mv "$BACKUP_DIR/db-$stamp.dump.partial" "$BACKUP_DIR/db-$stamp.dump"

tar --create --gzip --file "$BACKUP_DIR/media-$stamp.tar.gz.partial" --directory "$MEDIA_ROOT" .
mv "$BACKUP_DIR/media-$stamp.tar.gz.partial" "$BACKUP_DIR/media-$stamp.tar.gz"

printf '%s\n' "$stamp" > "$BACKUP_DIR/latest"

# -mtime +N matches files at least N+1 days old, so N = days kept - 1.
find "$BACKUP_DIR" -maxdepth 1 -type f \( -name 'db-*.dump' -o -name 'media-*.tar.gz' \) \
  -mtime +"$((BACKUP_KEEP_DAYS - 1))" -delete
echo "backup $stamp complete: $BACKUP_DIR"
