#!/bin/sh
set -e

# Validate production settings before applying migrations or seeds.
python -c 'from app.core.config import settings; settings.validate_production()'
alembic upgrade head
python -m app.db.seed

exec "$@"
