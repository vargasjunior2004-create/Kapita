#!/bin/sh
set -e

startup_mode="$(python -c 'from app.core.config import settings; settings.validate_production(); print("production" if settings.is_production else "development")')"

if [ "$startup_mode" = "production" ]; then
    echo "Production: migrations and seed must be run separately." >&2
else
    alembic upgrade head
    python -m app.db.seed
fi

exec "$@"
