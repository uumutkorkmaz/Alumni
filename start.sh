#!/bin/sh
# Production start (Dockerfile CMD): bring the database up to date, then serve.
# --proxy-headers: behind the host's proxy (Render, or Traefik on a VPS), so the app sees https and the visitor's address.
# PORT: Render sets it; elsewhere 8000.
# One worker: the mail and geocoding queues are background threads of one process.
set -e
alembic upgrade head
# The first admin from ADMIN_EMAIL / ADMIN_PASSWORD / ADMIN_NAME, if it does not exist yet (never fails the start).
python -m app.cli ensure-admin || true
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --no-access-log --proxy-headers --forwarded-allow-ips="*"
