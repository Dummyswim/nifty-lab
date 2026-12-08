import numpy as np, pandas as pd

import os
D = os.environ.get("LAB_DATA", os.path.join(os.path.dirname(__file__), "data"))
SEAL = pd.Timestamp("2026-09-01")  # research preview uses data before this; Sep-Dec 2026 stays sealed


def load_nifty(sealed=True):
    df = pd.read_parquet(f"{D}/nifty.parquet")
    df["ts"] = pd.to_datetime(df.ts)
    if sealed:
        df = df[df.ts < SEAL]
    df["day"] = df.ts.dt.normalize()
    df["mins"] = (df.ts.dt.hour * 60 + df.ts.dt.minute) - (9 * 60 + 15)  # 0 = 09:15 bar
    return df.reset_index(drop=True)


def days(df):
    """yield (day, frame) with full sessions only (>= 360 bars)."""
    for d, g in df.groupby("day", sort=True):
        if len(g) >= 360:
            yield d, g.reset_index(drop=True)


def triple_barrier(o, h, l, c, i_dec, side, T, S, H):
    """Decision at close of bar i_dec, entry at open of i_dec+1. side +1 long / -1 short.
    Returns (outcome, pnl_pts, bars_held, mfe, mae). outcome 1 target, -1 stop, 0 timeout.
    Same-bar both touched -> stop (conservative). Truncated at session end."""
    e = i_dec + 1
    n = len(o)
    if e >= n:
        return None
    entry = o[e]
    last = min(n - 1, e + H - 1)
    mfe = mae = 0.0
    for j in range(e, last + 1):
        fav = (h[j] - entry) if side > 0 else (entry - l[j])
        adv = (entry - l[j]) if side > 0 else (h[j] - entry)
        mfe = max(mfe, fav); mae = max(mae, adv)
        if adv >= S:
            return -1, -S, j - e + 1, mfe, mae
        if fav >= T:
            return 1, T, j - e + 1, mfe, mae
    pnl = (c[last] - entry) * side
    return 0, pnl, last - e + 1, mfe, mae
