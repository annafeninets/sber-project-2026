#!/usr/bin/env sh
set -eu

if [ "$#" -ne 1 ]; then
  printf 'Usage: %s /path/to/ai_news-TIMESTAMP.dump\n' "$0" >&2
  exit 2
fi

backup=$1
test -s "$backup"
test -s "$backup.sha256"
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PROJECT_DIR=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
cd "$PROJECT_DIR"
sha256sum --check "$backup.sha256"
docker compose exec -T postgres pg_restore --list < "$backup" >/dev/null
printf 'Backup is readable and checksum is valid: %s\n' "$backup"
