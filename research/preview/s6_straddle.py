"""Study 6: what does buying movement cost? ATM straddle (nearest expiry) bought at ask, sold at bid 30 min later,
from recorded quotes (8 sessions). Also a 'perfect-direction' single leg to bound the best case."""
import numpy as np, pandas as pd
from common import D

pd.set_option("display.width", 200)
q = pd.read_parquet(f"{D}/opt_quotes_1m.parquet")
ins = pd.read_parquet(f"{D}/nifty_instruments.parquet")
nf = pd.read_parquet(f"{D}/nifty.parquet")[["ts", "close"]].rename(columns={"close": "spot"})
q["ts"] = pd.to_datetime(q.ts); nf["ts"] = pd.to_datetime(nf.ts)
q = q.merge(ins, on="instrument_id").merge(nf, on="ts")
q["expiry"] = pd.to_datetime(q.expiry); q["day"] = q.ts.dt.normalize()
q = q[q.expiry == q.groupby("day").expiry.transform("min")]
q["bid"] = q.mid - q.spread_med / 2; q["ask"] = q.mid + q.spread_med / 2
key = q.set_index(["ts", "strike", "option_type"])[["bid", "ask", "mid"]]
K = 30
rows = []
for ts, g in q.groupby("ts"):
    m = ts.hour * 60 + ts.minute
    if m < 9 * 60 + 20 or m > 15 * 60 - K: continue
    spot = g.spot.iloc[0]
    k = round(spot / 50) * 50
    t2 = ts + pd.Timedelta(minutes=K)
    try:
        ce0, pe0 = key.loc[(ts, k, "CE")], key.loc[(ts, k, "PE")]
        ce1, pe1 = key.loc[(t2, k, "CE")], key.loc[(t2, k, "PE")]
    except KeyError:
        continue
    sp2 = nf.loc[nf.ts == t2, "spot"]
    if sp2.empty: continue
    move = sp2.iloc[0] - spot
    strad = (ce1.bid + pe1.bid) - (ce0.ask + pe0.ask)
    best = (ce1.bid - ce0.ask) if move > 0 else (pe1.bid - pe0.ask)
    rows.append(dict(ts=ts, day=ts.normalize(), slot=f"{m//60:02d}:{m%60//30*30:02d}", expday=(g.expiry.iloc[0] == ts.normalize()),
                     strad_cost=ce0.ask + pe0.ask, strad_pnl=strad, abs_move=abs(move), best_leg=best))
r = pd.DataFrame(rows)
print("observations", len(r), "days", r.day.nunique()); nn = r[(~r.expday) & (r.ts.dt.minute % 30 == 0)]; print("non-overlap non-expiry windows", len(nn), "straddle pnl sd", round(nn.strad_pnl.std(),2), "best-leg sd", round(nn.best_leg.std(),2))
print(r.groupby("expday")[["strad_cost", "strad_pnl", "abs_move", "best_leg"]].mean().round(2))
print(r[~r.expday].groupby("slot")[["strad_pnl", "abs_move", "best_leg"]].mean().round(2))
print("by day\n", r.groupby(r.day.dt.date)[["strad_pnl", "abs_move", "best_leg"]].mean().round(2))
# break-even 30-min move for a non-expiry ATM straddle
ne = r[~r.expday]
b = np.polyfit(ne.abs_move, ne.strad_pnl, 1)
print(f"non-expiry: straddle 30m pnl ~= {b[1]:.2f} + {b[0]:.3f} x |move| -> break-even |move| {-b[1]/b[0]:.1f} pts; "
      f"share of 30m windows that reach it {(ne.abs_move > -b[1]/b[0]).mean():.2f}")
