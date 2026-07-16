#!/bin/sh
set -eu

echo "Applying database migrations..."
alembic upgrade head
echo "Database migrations are current. Starting API..."

exec uvicorn app.api.main:app --host 0.0.0.0 --port 8000 --workers 1
