#!/bin/sh
set -e

if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
  python manage.py migrate --noinput
  if [ "${SEED_DEMO:-false}" = "true" ]; then
    python manage.py seed_demo --if-empty
  fi
fi

exec "$@"
