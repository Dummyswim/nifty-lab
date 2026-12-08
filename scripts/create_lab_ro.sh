#!/usr/bin/env bash
# Create the read-only Postgres role `lab_ro` on nifty_dev and write LAB_DB_URL to .env.
# Run it yourself: psql asks for the admin password. The generated lab_ro password goes only
# into .env (mode 600); it is never printed.
#
#   bash scripts/create_lab_ro.sh                # admin role 'nifty' over TCP 127.0.0.1:5432
#   ADMIN=postgres bash scripts/create_lab_ro.sh # other admin role
#   SUDO=1 bash scripts/create_lab_ro.sh         # system superuser via `sudo -u postgres` (asks your Linux password)
set -euo pipefail
cd "$(dirname "$0")/.."

DB=${DB:-nifty_dev}
ADMIN=${ADMIN:-nifty}
HOST=${HOST:-127.0.0.1}
PORT=${PORT:-5432}

if [ -f .env ] && grep -q '^LAB_DB_URL=' .env; then
  echo ".env already has LAB_DB_URL. Remove that line first to rotate the password." >&2
  exit 1
fi

PW=$(python3 -c 'import secrets; print(secrets.token_hex(24))')

# Data tables only: no kite_tokens, prefs or other app tables.
TABLES="bars, instruments, instrument_masters, session_closes, calendar_days, ticks, tick_depth, collector_status"

if [ "${SUDO:-0}" = 1 ]; then
  echo "Connecting to $DB as system user postgres (sudo will ask for your Linux password)..."
  PSQL=(sudo -u postgres psql -d "$DB" -v ON_ERROR_STOP=1 -q)
else
  echo "Connecting to $DB on $HOST:$PORT as $ADMIN (psql will ask for its password)..."
  PSQL=(psql -h "$HOST" -p "$PORT" -U "$ADMIN" -d "$DB" -v ON_ERROR_STOP=1 -q)
fi
"${PSQL[@]}" <<SQL
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lab_ro') THEN CREATE ROLE lab_ro; END IF;
END \$\$;
ALTER ROLE lab_ro WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD '$PW';
ALTER ROLE lab_ro SET default_transaction_read_only = on;
ALTER ROLE lab_ro SET statement_timeout = '15min';
GRANT CONNECT ON DATABASE $DB TO lab_ro;
GRANT USAGE ON SCHEMA public TO lab_ro;
GRANT SELECT ON $TABLES TO lab_ro;
SQL

umask 077
touch .env
echo "LAB_DB_URL=postgresql://lab_ro:$PW@$HOST:$PORT/$DB" >> .env
chmod 600 .env
echo "Done: role lab_ro (read-only, SELECT on: $TABLES); LAB_DB_URL written to .env"
