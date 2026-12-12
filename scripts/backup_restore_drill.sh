#!/usr/bin/env bash
# Backup/restore drill for Kapita (local Docker Compose stack).
#
#   ./scripts/backup_restore_drill.sh
#
# The drill creates a disposable source database, seeds synthetic data through
# the application services, dumps it with the PostgreSQL 16 tools shipped in the
# database container, restores it into a second disposable database, and then
# verifies schema revision, row counts, financial invariants, row level security
# and authenticated API access against the restored copy.
#
# Both temporary databases are dropped on exit. The development database is
# never touched. Requires the Compose `db` and `backend` services to be running.

set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if ! docker compose ps --status running --services | grep -qx db; then
  echo "The Compose db service must be running." >&2
  exit 1
fi
if ! docker compose ps --status running --services | grep -qx backend; then
  echo "The Compose backend service must be running." >&2
  exit 1
fi

STAMP="$(date -u +%Y%m%d%H%M%S)-$$"
SOURCE_DB="kapita_drill_src_${STAMP}"
RESTORE_DB="kapita_drill_restore_${STAMP}"
DUMP_FILE="$(mktemp "${TMPDIR:-/tmp}/kapita-drill-XXXXXX.dump")"
chmod 600 "$DUMP_FILE"
KEEP_DRILL_DB="${KEEP_DRILL_DB:-0}"
STARTED_AT="$(date +%s)"

drop_db() {
  if ! docker compose exec -T -e DRILL_DB="$1" db \
    sh -c 'psql -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 \
      -c "DROP DATABASE IF EXISTS \"$DRILL_DB\" WITH (FORCE)"' >/dev/null 2>&1; then
    echo "Failed to remove temporary database: $1" >&2
    return 1
  fi
}

cleanup() {
  local exit_status=$?
  local cleanup_failed=0
  trap - EXIT

  if [ "$KEEP_DRILL_DB" = "1" ]; then
    echo "Keeping drill databases: $SOURCE_DB, $RESTORE_DB" >&2
    echo "Keeping dump file: $DUMP_FILE" >&2
    exit "$exit_status"
  fi

  if ! drop_db "$RESTORE_DB"; then
    cleanup_failed=1
  fi
  if ! drop_db "$SOURCE_DB"; then
    cleanup_failed=1
  fi

  if [ "$cleanup_failed" -eq 0 ]; then
    if ! rm -f -- "$DUMP_FILE"; then
      echo "Failed to remove temporary dump: $DUMP_FILE" >&2
      cleanup_failed=1
    fi
  else
    echo "Temporary dump retained for recovery: $DUMP_FILE" >&2
  fi

  if [ "$exit_status" -eq 0 ] && [ "$cleanup_failed" -ne 0 ]; then
    exit_status=1
  fi
  exit "$exit_status"
}
trap cleanup EXIT

create_db() {
  docker compose exec -T -e DRILL_DB="$1" db \
    sh -c 'psql -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 \
      -c "CREATE DATABASE \"$DRILL_DB\""' >/dev/null
}

# Read the configured owner and runtime URLs from the backend container without
# printing them (they contain credentials).
ADMIN_URL="$(docker compose exec -T backend python -c \
  'from app.core.config import settings; print(settings.owner_database_url)')"
RUNTIME_URL="$(docker compose exec -T backend python -c \
  'from app.core.config import settings; print(settings.database_url)')"
ADMIN_BASE="${ADMIN_URL%/*}"
RUNTIME_BASE="${RUNTIME_URL%/*}"
SOURCE_URL="${ADMIN_BASE}/${SOURCE_DB}"
RESTORE_URL="${ADMIN_BASE}/${RESTORE_DB}"
RUNTIME_RESTORE_URL="${RUNTIME_BASE}/${RESTORE_DB}"

echo "== Kapita backup/restore drill =="
echo "Source database:  $SOURCE_DB"
echo "Restore database: $RESTORE_DB"

echo
echo "[1/6] Creating disposable databases"
create_db "$SOURCE_DB"
create_db "$RESTORE_DB"

echo "[2/6] Applying Alembic migrations to the source"
docker compose run --rm --no-deps --entrypoint alembic \
  -v "$ROOT/backend/alembic:/app/alembic:ro" \
  -e DATABASE_URL="$SOURCE_URL" \
  -e MIGRATION_DATABASE_URL="$SOURCE_URL" \
  backend upgrade head

echo "[3/6] Seeding synthetic data through the service layer"
docker compose run --rm --no-deps --entrypoint python \
  -v "$ROOT/backend/scripts:/app/scripts:ro" \
  -e DRILL_DATABASE_URL="$SOURCE_URL" \
  backend scripts/drill_seed.py

echo "[4/6] Dumping the source (custom format, PostgreSQL 16)"
docker compose exec -T -e PGDATABASE="$SOURCE_DB" db \
  sh -c 'pg_dump --format=custom --no-owner -U "$POSTGRES_USER"' >"$DUMP_FILE"
DUMP_BYTES="$(stat -c %s "$DUMP_FILE")"
echo "Dump size: $DUMP_BYTES bytes"

echo "[5/6] Restoring into the isolated database"
docker compose exec -T -e PGDATABASE="$RESTORE_DB" db \
  sh -c 'pg_restore --exit-on-error --no-owner -U "$POSTGRES_USER" -d "$PGDATABASE"' \
  <"$DUMP_FILE"

echo "[6/6] Verifying the restored database"
docker compose run --rm --no-deps --entrypoint python \
  -v "$ROOT/backend/scripts:/app/scripts:ro" \
  -e DRILL_SOURCE_DATABASE_URL="$SOURCE_URL" \
  -e DRILL_RESTORE_DATABASE_URL="$RESTORE_URL" \
  -e DRILL_RUNTIME_DATABASE_URL="$RUNTIME_RESTORE_URL" \
  backend scripts/drill_verify.py

ELAPSED="$(( $(date +%s) - STARTED_AT ))"
echo
echo "Drill completed in ${ELAPSED}s."
