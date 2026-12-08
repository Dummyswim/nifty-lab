"""Point-in-time price features on NIFTY 1m bars (plan S2: 37 features, OHLC only; the index has no volume).

Every feature at bar t uses bars <= t: within-day windows look back only, daily context is shifted one
session, and the opening range (09:15-09:29) is used only at decisions from 09:30 on.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

def ema(x, n):
    return x.ewm(span=n, adjust=False).mean()


def rsi(c, n=14):
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def build(df: pd.DataFrame) -> pd.DataFrame:
    """Add the S2 feature columns to a frame with ts, open, high, low, close, day, mins."""
    df = df.copy()
    # daily table (prior-day context, shifted so it is known at the open)
    dd = df.groupby("day").agg(o=("open", "first"), h=("high", "max"), l=("low", "min"), c=("close", "last"), n=("close", "size"))
    dd["rng"] = dd.h - dd.l
    dd["adr20"] = dd.rng.rolling(20, min_periods=5).mean().shift(1)
    dd["pdh"] = dd.h.shift(1); dd["pdl"] = dd.l.shift(1); dd["pdc"] = dd.c.shift(1)
    dd["pd_rng_rel"] = (dd.rng / dd.adr20).shift(1)
    dd["pd_ret"] = (dd.c - dd.o).shift(1)
    dd["gap"] = dd.o - dd.pdc
    dd["trend5d"] = (dd.c.shift(1) - dd.c.shift(6))
    df = df.join(dd[["adr20", "pdh", "pdl", "pdc", "pd_rng_rel", "pd_ret", "gap", "trend5d", "o"]], on="day")
    G = lambda: df.groupby("day", sort=False)
    g = G()
    c = df.close
    hlc3 = (df.high + df.low + df.close) / 3
    df["twap"] = hlc3.groupby(df.day).cumsum() / (g.cumcount() + 1)
    dif = g.close.diff()
    for k in (1, 3, 5, 15, 30, 60):
        df[f"r{k}"] = (c - g.close.shift(k)).fillna(c - df.o)
    df["vol15"] = dif.groupby(df.day).rolling(15, min_periods=5).std().reset_index(level=0, drop=True)
    df["vol60"] = dif.groupby(df.day).rolling(60, min_periods=10).std().reset_index(level=0, drop=True)
    rng = df.high - df.low
    df["rng5"] = rng.groupby(df.day).rolling(5, min_periods=1).mean().reset_index(level=0, drop=True)
    df["vol_ratio"] = df.vol15 / df.vol60
    # same-minute volatility vs prior 20 sessions
    piv = df.pivot_table(index="day", columns="mins", values="vol15")
    base = piv.rolling(20, min_periods=5).median().shift(1)
    df["tod_vol_rel"] = df.vol15 / base.stack().reindex(pd.MultiIndex.from_arrays([df.day, df.mins])).to_numpy()
    df["dist_twap"] = c - df.twap
    df["dist_twap_v"] = df.dist_twap / (df.vol15 * np.sqrt(15))
    df["twap_slope15"] = df.twap - G().twap.shift(15)
    df["ema_gap"] = g.close.transform(lambda s: ema(s, 9) - ema(s, 21))  # within-day EMAs (warm from 09:15)
    df["ema_gap_slope"] = df.ema_gap - G().ema_gap.shift(3)
    df["rsi14"] = g.close.transform(rsi)
    path = dif.abs().groupby(df.day).rolling(30, min_periods=10).sum().reset_index(level=0, drop=True)
    df["er30"] = (c - g.close.shift(30)).abs() / path
    side = np.sign(c - df.twap)
    df["cross20"] = (side != side.groupby(df.day).shift(1)).astype(float).groupby(df.day).rolling(20, min_periods=1).sum().reset_index(level=0, drop=True)
    orb = df[df.mins < 15].groupby("day").agg(orh=("high", "max"), orl=("low", "min"))
    df = df.join(orb, on="day")
    g = G()
    df["or_w"] = (df.orh - df.orl) / df.adr20
    df["or_pos"] = (c - df.orl) / (df.orh - df.orl)
    df["dhi"] = g.high.cummax(); df["dlo"] = g.low.cummin()
    df["d_to_hi"] = df.dhi - c; df["d_to_lo"] = c - df.dlo
    df["range_used"] = (df.dhi - df.dlo) / df.adr20
    df["d_pdh"] = c - df.pdh; df["d_pdl"] = c - df.pdl; df["d_pdc"] = c - df.pdc
    df["bar_pos"] = (c - df.low) / rng.replace(0, np.nan)
    df["dow"] = df.day.dt.day_of_week
    exp_dow = np.where(df.day < pd.Timestamp("2025-09-01"), 3, 1)  # weekly expiry Thu -> Tue (approx; ignores holiday shifts)
    df["expiry_day"] = (df.dow == exp_dow).astype(int)
    df["day_move"] = c - df.o
    return df


FEATS = ["mins", "r1", "r3", "r5", "r15", "r30", "r60", "vol15", "vol60", "rng5", "vol_ratio", "tod_vol_rel",
         "dist_twap", "dist_twap_v", "twap_slope15", "ema_gap", "ema_gap_slope", "rsi14", "er30", "cross20",
         "or_w", "or_pos", "d_to_hi", "d_to_lo", "range_used", "d_pdh", "d_pdl", "d_pdc", "bar_pos", "dow",
         "expiry_day", "gap", "pd_rng_rel", "pd_ret", "trend5d", "adr20", "day_move"]
