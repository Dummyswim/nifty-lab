"""Read-only extract from nifty_dev into parquet files for the master-report research."""
import sys, os, pandas as pd, psycopg

url = sys.argv[1]
out = sys.argv[2]
os.makedirs(out, exist_ok=True)

BARS = """
select distinct on (bar_start_utc) (bar_start_utc at time zone 'Asia/Kolkata') ts, open, high, low, close, volume
from bars where instrument_id = %s and timeframe = '1m'
order by bar_start_utc, revision desc
"""

with psycopg.connect(url) as c:
    for name, iid in [("nifty", "kite:NSE:NIFTY 50"), ("vix", "kite:NSE:INDIA VIX"),
                      ("fut_dec", "kite:NFO:NIFTY26DECFUT"), ("fut_jan", "kite:NFO:NIFTY27JANFUT")]:
        df = pd.read_sql(BARS, c, params=(iid,))
        df.to_parquet(f"{out}/{name}.parquet")
        print(name, len(df), df.ts.min(), df.ts.max())

    df = pd.read_sql("select instrument_id, session_date, close from session_closes", c)
    df.to_parquet(f"{out}/closes.parquet"); print("closes", len(df))

    df = pd.read_sql("""select instrument_id, tradingsymbol, expiry, strike, option_type, lot_size
                        from instruments where underlying='NIFTY' and instrument_type in ('CE','PE','FUT')""", c)
    df.to_parquet(f"{out}/nifty_instruments.parquet"); print("instruments", len(df), df.lot_size.unique())

    df = pd.read_sql("""
      select distinct on (b.instrument_id, bar_start_utc) b.instrument_id, (bar_start_utc at time zone 'Asia/Kolkata') ts,
             open, high, low, close, volume
      from bars b join instruments i using(instrument_id)
      where i.underlying='NIFTY' and i.instrument_type in ('CE','PE') and timeframe='1m'
      order by b.instrument_id, bar_start_utc, revision desc""", c)
    df.to_parquet(f"{out}/opt_bars.parquet"); print("opt_bars", len(df))

    # per-instrument per-minute quote stats from ticks (spread at the touch)
    df = pd.read_sql("""
      select t.instrument_id, date_trunc('minute', ts_exchange at time zone 'Asia/Kolkata') ts,
             count(*) n, avg(ask-bid) spread_avg, percentile_cont(0.5) within group (order by ask-bid) spread_med,
             avg((ask+bid)/2) mid, avg(ltp) ltp, avg(bid_qty) bid_qty, avg(ask_qty) ask_qty
      from ticks t join instruments i using(instrument_id)
      where i.underlying='NIFTY' and i.instrument_type in ('CE','PE') and bid > 0 and ask > 0 and ask >= bid
      group by 1, 2""", c)
    df.to_parquet(f"{out}/opt_quotes_1m.parquet"); print("opt_quotes_1m", len(df))
