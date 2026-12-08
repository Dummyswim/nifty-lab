"""Study 3: option friction (spread, charges) and empirical premium response to index moves (8 recorded days)."""
import numpy as np, pandas as pd
from common import D

pd.set_option("display.width", 220); pd.set_option("display.max_rows", 300)
q = pd.read_parquet(f"{D}/opt_quotes_1m.parquet")
ins = pd.read_parquet(f"{D}/nifty_instruments.parquet")
nf = pd.read_parquet(f"{D}/nifty.parquet")[["ts", "close"]].rename(columns={"close": "spot"})
q["ts"] = pd.to_datetime(q.ts); nf["ts"] = pd.to_datetime(nf.ts)
q = q.merge(ins, on="instrument_id").merge(nf, on="ts")
q = q[(q.ts.dt.hour * 60 + q.ts.dt.minute).between(9 * 60 + 20, 15 * 60 + 25)]
q["expiry"] = pd.to_datetime(q.expiry)
q["dte"] = (q.expiry - q.ts.dt.normalize()).dt.days
# nearest expiry only
q["near"] = q.groupby(q.ts.dt.normalize()).expiry.transform("min") == q.expiry
q = q[q.near]
q["mny"] = np.where(q.option_type == "CE", q.spot - q.strike, q.strike - q.spot)  # +ve = ITM
q["bucket"] = pd.cut(q.mny, [-1e9, -300, -150, -75, -25, 25, 75, 150, 300, 1e9],
                     labels=["OTM>300", "OTM150-300", "OTM75-150", "OTM25-75", "ATM±25", "ITM25-75", "ITM75-150", "ITM150-300", "ITM>300"])
q["expday"] = q.dte == 0
print("days", q.ts.dt.normalize().nunique(), sorted(q.ts.dt.normalize().dt.date.unique()))
print("expiries", sorted(q.expiry.dt.date.unique()))
s = q.groupby(["bucket", "expday"], observed=True).agg(n=("spread_med", "size"), spread_med=("spread_med", "median"),
                                                      spread_p90=("spread_med", lambda x: x.quantile(.9)),
                                                      mid=("mid", "median"), spread_pct=("spread_med", lambda x: np.nan)).reset_index()
s["spread_pct"] = (s.spread_med / s.mid * 100).round(2)
print(s.round(2).to_string(index=False))
q["tod"] = (q.ts.dt.hour * 60 + q.ts.dt.minute) // 30 * 30
atm = q[q.bucket.isin(["ATM±25"])]
print(atm.groupby("tod").spread_med.median().rename(lambda m: f"{m//60:02d}:{m%60:02d}").round(2).to_string())

# statutory charges per round trip for 1 lot (Zerodha-style schedule, FY26): rupees -> premium points per unit
LOT = 65
def opt_charges(prem, lots=1):
    t = prem * LOT * lots
    brok = 40.0
    stt = 0.001 * t            # sell side, options on premium
    txn = 0.0003503 * 2 * t    # NSE options, both sides
    sebi = 10 / 1e7 * 2 * t
    stamp = 0.00003 * t        # buy side
    gst = 0.18 * (brok + txn + sebi)
    return (brok + stt + txn + sebi + stamp + gst) / (LOT * lots)
def fut_charges(px, lots=1):
    t = px * LOT * lots
    brok = 40.0; stt = 0.0002 * t; txn = 0.0000173 * 2 * t; sebi = 10 / 1e7 * 2 * t; stamp = 0.00002 * t
    gst = 0.18 * (brok + txn + sebi)
    return (brok + stt + txn + sebi + stamp + gst) / (LOT * lots)
for p in (50, 100, 150, 250, 400):
    print(f"option prem {p}: charges/unit 1 lot {opt_charges(p):.2f} pts, 5 lots {opt_charges(p,5):.2f}")
print(f"future @25800: charges/unit 1 lot {fut_charges(25800):.2f} pts, 5 lots {fut_charges(25800,5):.2f}")

# empirical premium response: change in mid over k minutes vs change in spot, by moneyness bucket
out = []
q = q.sort_values(["instrument_id", "ts"])
for k in (5, 15, 30):
    g = q.groupby("instrument_id")
    dmid = g.mid.shift(-k) - q.mid
    dsp = g.spot.shift(-k) - q.spot
    dt = (g.ts.shift(-k) - q.ts).dt.total_seconds() / 60
    sgn = np.where(q.option_type == "CE", 1, -1)
    m = (dt == k) & dmid.notna()
    tmp = pd.DataFrame({"bucket": q.bucket, "expday": q.expday, "x": dsp * sgn, "y": dmid})[m]
    for (b, e), t in tmp.groupby(["bucket", "expday"], observed=True):
        if len(t) < 200: continue
        X = np.c_[np.ones(len(t)), t.x, t.x ** 2]
        beta = np.linalg.lstsq(X, t.y, rcond=None)[0]
        # premium change conditional on a favourable index move of 18-22 pts
        sel = t[(t.x >= 18) & (t.x <= 22)]
        sel2 = t[(t.x >= 28) & (t.x <= 32)]
        out.append(dict(k=k, bucket=b, expday=e, n=len(t), delta=beta[1], theta_per_k=beta[0], gamma2=beta[2],
                        prem_on_20=sel.y.median() if len(sel) > 20 else np.nan, n20=len(sel),
                        prem_on_30=sel2.y.median() if len(sel2) > 20 else np.nan))
print(pd.DataFrame(out).round(3).to_string(index=False))
