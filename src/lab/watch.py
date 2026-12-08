"""`lab watch`: every minute during the session, the 30-min movement forecast and a SKIP/OK verdict.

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

from lab import data, volfc

MODEL = data.ROOT / "models" / "volfc.json"
REF_SESSIONS = 20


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
    q, v = volfc.verdict(pred, edges)
    r = last.iloc[0]
    return {"ts": str(r.ts), "spot": float(r.close), "vix": float(r.vix), "pred_logvar": pred,
            "sd30": float(np.sqrt(np.exp(pred))), "range_med": float(rd.range_med),
            "p_ge_20": float(rd.p_ge_20), "p_ge_30": float(rd.p_ge_30), "p_ge_40": float(rd.p_ge_40),
            "quintile": q, "verdict": v, "in_window": bool(15 <= r.mins <= 329)}


def fmt(row: dict) -> str:
    flag = "" if row["in_window"] else "  (outside 09:30-14:44)"
    return (f"{row['ts'][11:16]}  NIFTY {row['spot']:9.2f}  VIX {row['vix']:5.2f}  "
            f"30m range ~{row['range_med']:5.1f}  P(>=20/30/40) {row['p_ge_20']:.0%}/{row['p_ge_30']:.0%}/"
            f"{row['p_ge_40']:.0%}  Q{row['quintile']}  {row['verdict']}{flag}")


def run(once: bool = False, out_dir: Path | None = None) -> None:
    import psycopg

    model = volfc.Model.load(MODEL)
    out_dir = Path(out_dir or data.DATA / "shadow")
    out_dir.mkdir(parents=True, exist_ok=True)
    edges = ref_days = None
    edges_day = None
    last_ts = None
    print(f"lab watch: model trained on {model.trained_on}; SKIP = forecast quintiles 1-2 of the last "
          f"{REF_SESSIONS} sessions. No orders are placed.")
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
                if row and row["ts"] != last_ts:
                    row.update({"logged_at": dt.datetime.now().isoformat(timespec="seconds"),
                                "edges": [float(x) for x in edges], "ref_first": ref_days[0],
                                "ref_last": ref_days[-1], "model": model.trained_on})
                    with open(out_dir / f"{row['ts'][:10]}.jsonl", "a") as fh:
                        fh.write(json.dumps(row) + "\n")
                    print(fmt(row), flush=True)
                    last_ts = row["ts"]
            if once:
                return
            now = dt.datetime.now()
            if now.time() > dt.time(15, 31):
                print("session over")
                return
            time.sleep(max(5, 62 - now.second))  # a few seconds after each minute closes
