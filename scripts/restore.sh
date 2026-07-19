#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
  echo "Usage: $0 backups/file.sql.gz" >&2
  exit 1
fi

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"
FILE=$1

if [ ! -f "$FILE" ] || [ ! -f .env ]; then
  echo "Backup file or .env not found." >&2
  exit 1
fi

set -a
. ./.env
set +a

echo "This will replace database $POSTGRES_DB. Type RESTORE to continue:"
read answer
[ "$answer" = "RESTORE" ] || { echo "Cancelled."; exit 1; }

docker compose exec -T db dropdb -U "$POSTGRES_USER" --if-exists "$POSTGRES_DB"
docker compose exec -T db createdb -U "$POSTGRES_USER" "$POSTGRES_DB"
gzip -dc "$FILE" | docker compose exec -T db psql -U "$POSTGRES_USER" "$POSTGRES_DB"
echo "Restore completed."
