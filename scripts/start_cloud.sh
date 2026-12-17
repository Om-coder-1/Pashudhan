#!/usr/bin/env bash
set -euo pipefail
python manage.py migrate --noinput
if [[ -n "${PASHUDHAN_ADMIN_EMAIL:-}" && -n "${PASHUDHAN_ADMIN_PASSWORD:-}" ]]; then
  python manage.py bootstrap_admin
fi
exec gunicorn --workers 2 --threads 2 --bind "0.0.0.0:${PORT:-10000}" --timeout 90 config.wsgi:application
