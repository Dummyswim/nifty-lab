"""H-P1 event extraction. Run with the PLATFORM venv (frozen engine code, imported read-only):

    ../nifty-platform-dev/.venv/bin/python research/hp1/balu_events.py <bars_1m.csv> <out.csv>

Input: sealed NIFTY 1m bars exported by the lab (through the seal guard). The frozen `pine.balu_zone`
engine runs unchanged on 5m with one parameter override, fp_at_zone_only=False, so buy pressure is
reported at any location; H-P1's event is press_buy on a bar whose location is a supply zone
(loc_idx == 2). The DB (read-only lab_ro, from LAB_DB_URL) is used only to look up the instrument.
Nothing is written to the database.
"""
import os
import sys
from datetime import UTC

import pandas as pd
from sqlalchemy import create_engine

from nifty.contracts.market import Bar
from nifty.db.instruments import find_instrument
from nifty.engines.base import load_builtin_engines
from nifty.engines.runner import run_batch
from nifty.marketdata.validation import validate_bars
from nifty.timeutil import Calendar
from nifty.underlyings import of_instrument

src, out = sys.argv[1], sys.argv[2]
url = os.environ["LAB_DB_URL"].replace("postgresql://", "postgresql+psycopg://", 1)
eng = create_engine(url, connect_args={"options": "-c default_transaction_read_only=on"})
with eng.connect() as conn:
    ins = find_instrument(conn, "NIFTY 50")
assert ins is not None and ins.instrument_id == "kite:NSE:NIFTY 50", ins

df = pd.read_csv(src)
ts = pd.to_datetime(df.ts).dt.tz_localize("Asia/Kolkata").dt.tz_convert(UTC)
bars = [Bar(instrument_id=ins.instrument_id, provider="kite", timeframe="1m", bar_start_utc=t.to_pydatetime(),
            bar_end_utc=(t + pd.Timedelta(minutes=1)).to_pydatetime(), open=o, high=h, low=l, close=c,
            volume=0.0, volume_kind="absent", finalized=True, received_at_utc=(t + pd.Timedelta(minutes=1)).to_pydatetime())
        for t, o, h, l, c in zip(ts, df.open, df.high, df.low, df.close)]
cal = Calendar.load()
ok, rep = validate_bars(bars, cal)
load_builtin_engines()
ov = {**of_instrument(ins).engine_overrides.get("pine.balu_zone", {}), "fp_at_zone_only": False}
res = run_batch("pine.balu_zone", ov, ok, "5m", instrument=ins, calendar=cal)
rows = [{"bar_start_utc": t, "press_buy": p.get("press_buy"), "press_sell": p.get("press_sell"),
         "loc_idx": p.get("loc_idx"), "fp_imb": p.get("fp_imb"), "fp_valid": p.get("fp_valid")}
        for t, p in res.plots]
o = pd.DataFrame(rows)
o["bar_start"] = pd.to_datetime(o.bar_start_utc, utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
o.drop(columns="bar_start_utc").to_csv(out, index=False)
print(f"1m in {len(bars)}, accepted {len(ok)}; 5m bars {len(o)}; press_buy {int((o.press_buy == 1).sum())}; "
      f"press_buy at supply {int(((o.press_buy == 1) & (o.loc_idx == 2)).sum())}; engine {res.engine_id} v{res.engine_version}")
