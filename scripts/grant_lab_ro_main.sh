#!/usr/bin/env bash
# Give the existing read-only role `lab_ro` SELECT on the data tables of the main platform DB `nifty`
# (the same table list as create_lab_ro.sh: no kite_tokens, prefs or other app tables).
# Run it yourself: psql asks for the admin password. Nothing is written to .env; lab_ro keeps its password
# and default_transaction_read_only (roles are cluster-wide).
#
#   bash scripts/grant_lab_ro_main.sh                # admin role 'nifty' over TCP 127.0.0.1:5432
#   ADMIN=postgres bash scripts/grant_lab_ro_main.sh # other admin role
#   SUDO=1 bash scripts/grant_lab_ro_main.sh         # system superuser via `sudo -u postgres`
set -euo pipefail

DB=nifty
ADMIN=${ADMIN:-nifty}
HOST=${HOST:-127.0.0.1}
PORT=${PORT:-5432}
TABLES="bars, instruments, instrument_masters, session_closes, calendar_days, ticks, tick_depth, collector_status"

if [ "${SUDO:-0}" = 1 ]; then
  PSQL=(sudo -u postgres psql -d "$DB" -v ON_ERROR_STOP=1 -q)
else
  echo "Connecting to $DB on $HOST:$PORT as $ADMIN (psql will ask for its password)..."
  PSQL=(psql -h "$HOST" -p "$PORT" -U "$ADMIN" -d "$DB" -v ON_ERROR_STOP=1 -q)
fi

# tick_depth may not exist on $DB yet; grant only the tables that do.
"${PSQL[@]}" <<SQL
GRANT CONNECT ON DATABASE $DB TO lab_ro;
GRANT USAGE ON SCHEMA public TO lab_ro;
DO \$\$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY string_to_array(replace('$TABLES', ' ', ''), ',') LOOP
    IF to_regclass('public.' || t) IS NOT NULL THEN
      EXECUTE format('GRANT SELECT ON public.%I TO lab_ro', t);
    ELSE
      RAISE NOTICE 'skipped (not on $DB): %', t;
    END IF;
  END LOOP;
END \$\$;
SQL
echo "Done: lab_ro may SELECT the data tables of $DB (read-only role)."
