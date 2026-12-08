"""`lab watch`: every minute during the session, the 30-min movement forecast and a SKIP/OK verdict.
The first readout of a session is at 09:45: the forecast needs 30 one-minute bars of history.

Reads finalized 1m bars of NIFTY and INDIA VIX from nifty_dev (read-only). Quintiles are against the
forecasts of the last 20 complete sessions (plan 10.2). Every row is appended to data/shadow/<date>.jsonl
for the nightly scorer. No orders, no writes to the database.
"""
from __future__ import annotations

import datetime as dt
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from lab import data, features, volfc

MODEL = data.ROOT / "models" / "volfc.json"
REF_SESSIONS = 20
ITM_TARGET = 112.5  # middle of the default ITM 75-150 bucket (plan 6)

_QUOTE = """
select distinct on (t.instrument_id) i.tradingsymbol, i.option_type, i.strike, i.expiry,
       t.ts_exchange at time zone 'Asia/Kolkata' ts, t.bid, t.ask, t.ltp
from ticks t join instruments i using (instrument_id)
where i.underlying = 'NIFTY' and i.instrument_type in ('CE', 'PE')
  and i.expiry = (select min(expiry) from instruments where underlying = 'NIFTY'
                  and instrument_type in ('CE', 'PE') and expiry >= %(day)s)
  and ((i.option_type = 'CE' and %(spot)s - i.strike between 75 and 150)
    or (i.option_type = 'PE' and i.strike - %(spot)s between 75 and 150))
  and t.ts_exchange > coalesce(%(at)s::timestamptz, now()) - interval '3 minutes'
  and t.ts_exchange <= coalesce(%(at)s::timestamptz, now()) and t.bid > 0 and t.ask >= t.bid
order by t.instrument_id, t.ts_exchange desc
"""


def itm_quotes(conn, day: str, spot: float, at: str | None = None) -> dict:
    """Latest bid/ask of the ITM 75-150 CE and PE nearest 112.5 points in the money, nearest weekly."""
    with conn.cursor() as cur:
        cur.execute(_QUOTE, {"day": day, "spot": spot, "at": at})
        cols = [d.name for d in cur.description]
        q = pd.DataFrame(cur.fetchall(), columns=cols)
    out = {}
    for k, side in (("CE", "long"), ("PE", "short")):
        x = q[q.option_type == k]
        if x.empty:
            continue
        x = x.assign(d=(np.where(k == "CE", spot - x.strike.astype(float), x.strike.astype(float) - spot) - ITM_TARGET).__abs__())
        r = x.sort_values("d").iloc[0]
        out[side] = {"symbol": r.tradingsymbol, "bid": float(r.bid), "ask": float(r.ask), "ts": str(r.ts)[11:19]}
    return out


def no_trade_reason(row: dict) -> str:
    if not row["in_window"]:
        return "outside 09:30-14:44"
    if row["verdict"] == "SKIP":
        return "movement filter SKIP"
    if "ev_long" in row and max(row["ev_long"], row["ev_short"]) <= row["cost"]:
        return "EV below cost"
    return "none (shadow only: the price-only model has no proven edge)"


def edges_from_history(model: volfc.Model, f: pd.DataFrame, today: pd.Timestamp) -> tuple[np.ndarray, list]:
    past = f[(f.day < today) & f.mins.between(15, 345) & (f.pv > 0)]
    days = sorted(past.day.unique())[-REF_SESSIONS:]
    ref = past[past.day.isin(days)]
    return volfc.quintile_edges(model.predict(ref)), [str(d.date()) for d in days]


def readout(model: volfc.Model, f: pd.DataFrame, edges: np.ndarray) -> dict | None:
    """Row for the last finalized bar of today, or None when it has no 30-min history yet."""
    today = f.day.max()
    t = f[(f.day == today) & (f.pv > 0)]
    if t.empty:
        return None
    last = t.iloc[[-1]]
    pred = float(model.predict(last)[0])
    rd = model.read(pred).iloc[0]
    q, v_rel = volfc.verdict(pred, edges)
    v = volfc.verdict_abs(float(rd.p_ge_40))
    r = last.iloc[0]
    return {"ts": str(r.ts), "spot": float(r.close), "vix": float(r.vix), "pred_logvar": pred,
            "sd30": float(np.sqrt(np.exp(pred))), "range_med": float(rd.range_med),
            "p_ge_20": float(rd.p_ge_20), "p_ge_30": float(rd.p_ge_30), "p_ge_40": float(rd.p_ge_40),
            "quintile": q, "verdict": v, "verdict_rel": v_rel, "in_window": bool(15 <= r.mins <= 329)}


def fmt(row: dict) -> str:
    s = (f"{row['ts'][11:16]}  NIFTY {row['spot']:9.2f}  VIX {row['vix']:5.2f}  "
         f"30m range ~{row['range_med']:5.1f}  P(>=20/30/40) {row['p_ge_20']:.0%}/{row['p_ge_30']:.0%}/"
         f"{row['p_ge_40']:.0%}  Q{row['quintile']} {row['verdict']:4s}")
    if "p_long" in row:
        s += (f"  | P(floor) L {row['p_long']:.0%} S {row['p_short']:.0%}  EV L {row['ev_long']:+.1f} "
              f"S {row['ev_short']:+.1f} vs cost {row['cost']:.1f}")
    for side in ("long", "short"):
        q = row.get(f"q_{side}")
        if q:
            s += f"  | {q['symbol']} {q['bid']:.2f}/{q['ask']:.2f}"
    return s + f"  | no-trade: {row['no_trade']}"


def run(once: bool = False, out_dir: Path | None = None) -> None:
    import psycopg

    model = volfc.Model.load(MODEL)
    try:
        from lab.validate import LiveDirection
        direction = LiveDirection()
    except FileNotFoundError:
        direction = None
    out_dir = Path(out_dir or data.DATA / "shadow")
    out_dir.mkdir(parents=True, exist_ok=True)
    edges = ref_days = None
    edges_day = None
    last_ts = None
    print(f"lab watch: movement model {model.trained_on}; SKIP = forecast P(30-min range >= 40) < "
          f"{volfc.SKIP_P40:.0%} (Q = quintile vs the last {REF_SESSIONS} sessions, for reference). P(floor)/EV: frozen price-only baseline (direction AUC 0.51), shown for "
          f"scoring only. No orders are placed.")
    with psycopg.connect(data.db_url(), autocommit=True) as conn:
        conn.read_only = True
        while True:
            n = data.live_bars(conn, data.NIFTY)
            v = data.live_bars(conn, data.VIX)
            f = volfc.frame(n, v, targets=False, full_only=False) if len(n) and len(v) else pd.DataFrame()
            if len(f):
                today = f.day.max()
                if edges_day != today:
                    edges, ref_days = edges_from_history(model, f, today)
                    edges_day = today
                row = readout(model, f, edges)
                if row and row["ts"][:10] != str(data.ist_today()):
                    row = None  # before today's first readout: nothing to log
                if row and row["ts"] != last_ts:
                    if direction is not None:
                        fe = features.build(n)
                        fe = fe[fe.ts == pd.Timestamp(row["ts"])]
                        if len(fe):
                            row.update(direction.predict(fe))
                        row["cost"] = float(direction.meta["cost"])
                    for side, q in itm_quotes(conn, row["ts"][:10], row["spot"]).items():
                        row[f"q_{side}"] = q
                    row["no_trade"] = no_trade_reason(row)
                    row.update({"logged_at": data.ist_now().isoformat(timespec="seconds"),
                                "edges": [float(x) for x in edges], "ref_first": ref_days[0],
                                "ref_last": ref_days[-1], "model": model.trained_on})
                    with open(out_dir / f"{row['ts'][:10]}.jsonl", "a") as fh:
                        fh.write(json.dumps(row) + "\n")
                    print(fmt(row), flush=True)
                    last_ts = row["ts"]
            if once:
                if last_ts is None:
                    print("no readout for today yet (first one at 09:45 IST)")
                return
            now = data.ist_now()
            if now.time() > dt.time(15, 31):
                print("session over")
                return
            time.sleep(max(5, 62 - now.second))  # a few seconds after each minute closes
