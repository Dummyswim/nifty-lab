"""Trading cost in premium and NIFTY points, measured from recorded quotes (plan S3).

cost_premium = median spread + statutory charges + slippage - drift (premium change at flat spot over the hold)
cost_nifty   = cost_premium / delta (both measured per strike bucket and hold, nearest weekly, non-expiry days)

Charges schedule: Zerodha-style F&O rates in force Dec 2026 (brokerage per order, STT on sell premium,
NSE transaction charge, SEBI fee, stamp duty on buy, GST). Lot size comes from the instruments table.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from lab import data

SLIPPAGE = 0.25           # premium points per round trip, plan S3 (0.25-0.30)
BROKERAGE = 20.0          # rupees per executed order
RATES = {"stt_opt_sell": 0.001, "txn_opt": 0.0003503, "stt_fut_sell": 0.0002, "txn_fut": 0.0000173,
         "sebi": 10 / 1e7, "stamp_opt_buy": 0.00003, "stamp_fut_buy": 0.00002, "gst": 0.18}
BUCKETS = [-1e9, -300, -150, -75, -25, 25, 75, 150, 300, 1e9]
LABELS = ["OTM>300", "OTM150-300", "OTM75-150", "OTM25-75", "ATM", "ITM25-75", "ITM75-150", "ITM150-300", "ITM>300"]


def lot_size(instruments: pd.DataFrame, asof: pd.Timestamp | None = None) -> int:
    """Lot size of the nearest-expiry NIFTY options in the instruments table."""
    o = instruments[instruments.instrument_type.isin(["CE", "PE"])].copy()
    o["expiry"] = pd.to_datetime(o.expiry)
    if asof is not None:
        o = o[o.expiry >= asof]
    lots = o[o.expiry == o.expiry.min()].lot_size.unique()
    if len(lots) != 1:
        raise ValueError(f"ambiguous lot size {lots}")
    return int(lots[0])


def option_charges(premium: float, lot: int, lots: int = 1) -> float:
    """Round-trip statutory + brokerage, premium points per unit."""
    t = premium * lot * lots
    r = RATES
    brok = 2 * BROKERAGE
    txn = r["txn_opt"] * 2 * t
    sebi = r["sebi"] * 2 * t
    total = brok + r["stt_opt_sell"] * t + txn + sebi + r["stamp_opt_buy"] * t + r["gst"] * (brok + txn + sebi)
    return total / (lot * lots)


def futures_charges(price: float, lot: int, lots: int = 1) -> float:
    """Round-trip charges for NIFTY futures, index points per unit (no spread or slippage)."""
    t = price * lot * lots
    r = RATES
    brok = 2 * BROKERAGE
    txn = r["txn_fut"] * 2 * t
    sebi = r["sebi"] * 2 * t
    total = brok + r["stt_fut_sell"] * t + txn + sebi + r["stamp_fut_buy"] * t + r["gst"] * (brok + txn + sebi)
    return total / (lot * lots)


def option_quotes(snap: Path | str | None = None) -> pd.DataFrame:
    """Per-minute option quotes, nearest expiry, with spot, moneyness bucket and expiry-day flag."""
    q = data.load("quotes_1m", snap)
    ins = data.load("instruments", snap)
    spot = data.load("nifty", snap, forward=True)[["ts", "close"]].rename(columns={"close": "spot"})
    q = q.merge(ins[ins.instrument_type.isin(["CE", "PE"])], on="instrument_id").merge(spot, on="ts")
    m = q.ts.dt.hour * 60 + q.ts.dt.minute
    q = q[(m >= 9 * 60 + 20) & (m <= 15 * 60 + 25)].copy()
    q["expiry"] = pd.to_datetime(q.expiry)
    q["day"] = q.ts.dt.normalize()
    q = q[q.groupby("day").expiry.transform("min") == q.expiry]
    q["expday"] = q.expiry == q.day
    q["mny"] = np.where(q.option_type == "CE", q.spot - q.strike, q.strike - q.spot)
    q["bucket"] = pd.cut(q.mny, BUCKETS, labels=LABELS).astype(str)
    return q.sort_values(["instrument_id", "ts"]).reset_index(drop=True)


def response(q: pd.DataFrame, k: int) -> pd.DataFrame:
    """Premium change over k minutes vs favourable spot change: dmid = drift + delta*x + g*x^2, per bucket."""
    g = q.groupby("instrument_id")
    dmid = g.mid.shift(-k) - q.mid
    dsp = (g.spot.shift(-k) - q.spot) * np.where(q.option_type == "CE", 1, -1)
    dt = (g.ts.shift(-k) - q.ts).dt.total_seconds() / 60
    t = pd.DataFrame({"bucket": q.bucket, "expday": q.expday, "x": dsp, "y": dmid})[(dt == k) & dmid.notna()]
    rows = []
    for (b, e), s in t.groupby(["bucket", "expday"]):
        if len(s) < 200:
            continue
        beta = np.linalg.lstsq(np.c_[np.ones(len(s)), s.x, s.x ** 2], s.y, rcond=None)[0]
        on20 = s[s.x.between(18, 22)].y
        rows.append({"k": k, "bucket": b, "expday": e, "n": len(s), "drift": beta[0], "delta": beta[1],
                     "gamma2": beta[2], "prem_on_20": on20.median() if len(on20) > 20 else np.nan})
    return pd.DataFrame(rows)


def spreads(q: pd.DataFrame) -> pd.DataFrame:
    return q.groupby(["bucket", "expday"]).agg(n=("spread_med", "size"), spread=("spread_med", "median"),
                                               spread_p90=("spread_med", lambda x: x.quantile(.9)),
                                               premium=("mid", "median")).reset_index()


def planning_costs(snap: Path | str | None = None, holds=(15, 30), lots: int = 1,
                   buckets=("ATM", "ITM75-150", "ITM150-300"), slippage: float = SLIPPAGE) -> pd.DataFrame:
    """Cost per round trip by bucket and hold, non-expiry days, in premium and NIFTY points."""
    q = option_quotes(snap)
    lot = lot_size(data.load("instruments", snap), q.day.min())
    sp = spreads(q)
    sp = sp[~sp.expday].set_index("bucket")
    rows = []
    for k in holds:
        r = response(q, k)
        r = r[~r.expday].set_index("bucket")
        for b in buckets:
            prem = float(sp.loc[b, "premium"])
            friction = float(sp.loc[b, "spread"]) + option_charges(prem, lot, lots) + slippage
            decay = -float(r.loc[b, "drift"])
            cp = friction + decay
            rows.append({"bucket": b, "hold": k, "lots": lots, "lot": lot, "premium": prem,
                         "spread": float(sp.loc[b, "spread"]), "charges": option_charges(prem, lot, lots),
                         "decay": decay, "delta": float(r.loc[b, "delta"]), "cost_premium": cp,
                         "cost_nifty": cp / float(r.loc[b, "delta"])})
    return pd.DataFrame(rows)
