#!/usr/bin/env sh
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PROJECT_DIR=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
BACKUP_DIR=${BACKUP_DIR:-"$PROJECT_DIR/backups"}
BACKUP_RETENTION_DAYS=${BACKUP_RETENTION_DAYS:-14}

case "$BACKUP_DIR" in
  ""|"/"|"$HOME")
    printf 'Unsafe BACKUP_DIR: %s\n' "$BACKUP_DIR" >&2
    exit 2
    ;;
esac

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
LOCK_DIR="$BACKUP_DIR/.backup.lock"
if ! mkdir "$LOCK_DIR" 2>/dev/null; then
  printf 'Another backup is already running.\n' >&2
  exit 3
fi
trap 'rmdir "$LOCK_DIR" 2>/dev/null || true' EXIT INT TERM

timestamp=$(date -u +%Y%m%dT%H%M%SZ)
temporary="$BACKUP_DIR/.ai_news-$timestamp.dump.tmp"
destination="$BACKUP_DIR/ai_news-$timestamp.dump"

cd "$PROJECT_DIR"
docker compose exec -T postgres pg_dump -U ai_news -d ai_news -Fc > "$temporary"
docker compose exec -T postgres pg_restore --list < "$temporary" >/dev/null
chmod 600 "$temporary"
mv "$temporary" "$destination"
sha256sum "$destination" > "$destination.sha256"
chmod 600 "$destination.sha256"

find "$BACKUP_DIR" -maxdepth 1 -type f \( -name 'ai_news-*.dump' -o -name 'ai_news-*.dump.sha256' \) \
  -mtime "+$BACKUP_RETENTION_DAYS" -delete

printf 'Backup created: %s\n' "$destination"
