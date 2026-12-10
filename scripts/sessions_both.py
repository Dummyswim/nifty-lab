"""Per-session coverage of nifty_dev and nifty (main): tick counts by kind, read-only, counts only (no prices).

    .venv/bin/python scripts/sessions_both.py [--since 2026-11-26]
"""
from __future__ import annotations

import argparse

import pandas as pd
import psycopg
from psycopg.conninfo import make_conninfo

from lab.data import db_url

Q = """
select (ts_exchange at time zone 'Asia/Kolkata')::date as day,
       case when instrument_id ~ '^kite:NFO:NIFTY.*(CE|PE)$' then 'opt' when instrument_id ~ '^kite:NFO:NIFTY.*FUT$' then 'fut'
            when instrument_id = 'kite:NSE:NIFTY 50' then 'nifty' else 'other' end as kind,
       count(*) as n
from ticks
where ts_exchange >= (%(since)s::date::timestamp at time zone 'Asia/Kolkata')
group by 1, 2
"""
QD = """select (ts_exchange at time zone 'Asia/Kolkata')::date as day, count(*) as n from tick_depth
where ts_exchange >= (%(since)s::date::timestamp at time zone 'Asia/Kolkata') group by 1"""


def counts(dbname: str, since: str) -> pd.DataFrame:
    with psycopg.connect(make_conninfo(db_url(), dbname=dbname)) as c:
        c.read_only = True
        with c.cursor() as cur:
            cur.execute(Q, {"since": since})
            t = pd.DataFrame(cur.fetchall(), columns=["day", "kind", "n"])
            out = t.pivot_table(index="day", columns="kind", values="n", aggfunc="sum", fill_value=0)
            if cur.execute("select to_regclass('public.tick_depth')").fetchone()[0]:
                cur.execute(QD, {"since": since})
                out = out.join(pd.DataFrame(cur.fetchall(), columns=["day", "depth"]).set_index("day"), how="outer")
    return out.reindex(columns=["nifty", "fut", "opt", "depth"]).fillna(0).astype(int).add_prefix(f"{dbname}:")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2026-11-26")
    a = ap.parse_args()
    df = counts("nifty_dev", a.since).join(counts("nifty", a.since), how="outer").fillna(0).astype(int)
    df = df[[pd.Timestamp(d).weekday() < 5 for d in df.index]]
    pd.set_option("display.width", 200)
    print((df // 1000).to_string(), "\n(thousands of ticks per IST day)")
    for k in ("fut", "opt"):
        a_, b_ = df[f"nifty_dev:{k}"] > 0, df[f"nifty:{k}"] > 0
        print(f"{k}: dev {a_.sum()}, main {b_.sum()}, either {(a_ | b_).sum()}, both {(a_ & b_).sum()}, "
              f"main only {sorted(str(d) for d in df.index[b_ & ~a_])}, dev only {sorted(str(d) for d in df.index[a_ & ~b_])}")


if __name__ == "__main__":
    main()
