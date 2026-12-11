#!/usr/bin/env sh

set -eu

APP_POSTGRES_DATABASES="${APP_POSTGRES_DATABASES:-}"
APP_POSTGRES_OWNER="${APP_POSTGRES_OWNER:-${POSTGRES_USER:-llm_user}}"

if [ -z "$APP_POSTGRES_DATABASES" ]; then
  echo "No app databases requested."
  exit 0
fi

case "$APP_POSTGRES_OWNER" in
  ""|*[!A-Za-z0-9_]*)
    echo "Invalid APP_POSTGRES_OWNER: $APP_POSTGRES_OWNER" >&2
    exit 1
    ;;
esac

echo "$APP_POSTGRES_DATABASES" | tr ',' '\n' | while IFS= read -r database_name; do
  database_name="$(echo "$database_name" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')"
  case "$database_name" in
    ""|*[!A-Za-z0-9_]*)
      echo "Invalid app database name: $database_name" >&2
      exit 1
      ;;
  esac

  psql -h postgres -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 \
    -v db="$database_name" \
    -v owner="$APP_POSTGRES_OWNER" <<'SQL'
SELECT format('CREATE DATABASE %I OWNER %I', :'db', :'owner')
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'db')\gexec
SQL

  psql -h postgres -U "$POSTGRES_USER" -d "$database_name" -v ON_ERROR_STOP=1 <<'SQL'
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE SCHEMA IF NOT EXISTS chat;
CREATE SCHEMA IF NOT EXISTS rag;
CREATE SCHEMA IF NOT EXISTS ingest;
SQL
done
