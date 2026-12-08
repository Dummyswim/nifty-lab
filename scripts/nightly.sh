#!/usr/bin/env bash
# After the close: score today's (IST) lab watch log and measure storage. No orders, read-only DB.
# Log: data/reports/nightly-<date>.log
set -uo pipefail
cd "$(dirname "$0")/.."
D=${1:-$(TZ=Asia/Kolkata date +%F)}
mkdir -p data/reports
LOG=data/reports/nightly-$D.log
{
  echo "== nightly $D at $(TZ=Asia/Kolkata date '+%F %T IST')"
  .venv/bin/lab score --date "$D"
  .venv/bin/python - "$D" <<'PY'
import sys, psycopg
from lab.data import db_url
d = sys.argv[1]
with psycopg.connect(db_url()) as c:
    c.read_only = True
    cur = c.cursor()
    for t in ("ticks", "tick_depth"):
        cur.execute("select pg_size_pretty(hypertable_size(%s::regclass))", (t,))
        size = cur.fetchone()[0]
        cur.execute(f"select count(*) from {t} where ts_exchange >= (%s::timestamp at time zone 'Asia/Kolkata') "
                    f"and ts_exchange < (%s::timestamp at time zone 'Asia/Kolkata') + interval '1 day'", (d, d))
        print(f"{t}: total {size}; rows on {d}: {cur.fetchone()[0]}")
    cur.execute("select pg_size_pretty(pg_database_size('nifty_dev'))")
    print("nifty_dev size", cur.fetchone()[0])
PY
  df -h / | tail -1
  echo "== done"
} >> "$LOG" 2>&1
