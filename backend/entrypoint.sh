#!/bin/sh
set -eu

attempt=0
until flask --app wsgi init-db; do
  attempt=$((attempt + 1))
  if [ "$attempt" -ge 30 ]; then
    echo "Database initialization failed after 30 attempts." >&2
    exit 1
  fi
  sleep 2
done

if [ "${AUTO_SEED:-true}" = "true" ]; then
  if [ "${SEED_DEMO:-true}" = "true" ]; then
    flask --app wsgi seed --demo
  else
    flask --app wsgi seed --no-demo
  fi
fi

exec gunicorn \
  --workers "${GUNICORN_WORKERS:-2}" \
  --bind 0.0.0.0:5000 \
  --timeout "${GUNICORN_TIMEOUT:-60}" \
  --access-logfile - \
  --error-logfile - \
  wsgi:app
