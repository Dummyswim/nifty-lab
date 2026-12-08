"""Study 5: quick, pre-seal checks of specific ideas from the audits, all against T20/S10/H30 labels."""
import numpy as np, pandas as pd
from common import load_nifty, D
from features import build

pd.set_option("display.width", 200)
df = build(load_nifty())
df["i"] = df.groupby("day").cumcount()
lab = pd.read_parquet(f"{D}/s1_labels.parquet")
L = lab[(lab["T"] == 20) & (lab.S == 10) & (lab.H == 30)]
base = L.groupby("side").agg(hit=("out", lambda x: (x == 1).mean()), ev=("pnl", "mean"))
print("base T20/S10/H30\n", base.round(3))

# H1 intraday drift
dd = df.groupby("day").agg(o=("open", "first"), c=("close", "last"), c930=("close", lambda s: s.iloc[14]))
dd["gap"] = dd.o - dd.c.shift(1)
dd["intraday"] = dd.c - dd.o
dd["yr"] = dd.index.year
print("H1 mean overnight gap / intraday (open->close) pts by year\n",
      dd.groupby("yr")[["gap", "intraday"]].agg(["mean", "count"]).round(1))
t = dd.intraday; print(f"intraday mean {t.mean():.1f} pts, t-stat {t.mean()/t.std()*np.sqrt(len(t)):.2f}")

# H4 time-of-day map (30-min slots)
X = df[["day", "i", "mins"]].merge(L, on=["day", "i"])
X["slot"] = ((X.mins + 555) // 30 * 30).map(lambda m: f"{m//60:02d}:{m%60:02d}")
print("H4 hit rate / ev by slot and side\n", X.pivot_table(index="slot", columns="side", values=["out", "pnl"],
      aggfunc={"out": lambda x: (x == 1).mean(), "pnl": "mean"}).round(3))

# H3 volatility compression -> expansion breakout
c = df.copy()
c["box_hi"] = c.groupby("day").high.transform(lambda s: s.rolling(15).max().shift(1))
c["box_lo"] = c.groupby("day").low.transform(lambda s: s.rolling(15).min().shift(1))
c["box_w"] = c.box_hi - c.box_lo
piv = c.pivot_table(index="day", columns="mins", values="box_w")
thr = piv.rolling(20, min_periods=10).quantile(0.2).shift(1).stack()
c["box_thr"] = thr.reindex(pd.MultiIndex.from_arrays([c.day, c.mins])).to_numpy()
c["compressed"] = c.box_w <= c.box_thr
c["rng"] = c.high - c.low
c["med_rng"] = c.groupby("day").rng.transform(lambda s: s.rolling(30, min_periods=10).median().shift(1))
up = c.compressed & (c.close > c.box_hi) & (c.rng >= 1.5 * c.med_rng)
dn = c.compressed & (c.close < c.box_lo) & (c.rng >= 1.5 * c.med_rng)
ev = pd.concat([c[up][["day", "i"]].assign(side=1), c[dn][["day", "i"]].assign(side=-1)])
ev = ev.merge(L, on=["day", "i", "side"])
ev = ev.sort_values(["day", "i"]).groupby("day").head(3)
print(f"H3 compression breakouts: {len(ev)} events on {ev.day.nunique()} days; hit {(ev.out==1).mean():.3f} "
      f"ev {ev.pnl.mean():+.2f} (base hit ~0.31, ev ~+0.1); by side:\n", ev.groupby("side").agg(n=("out", "size"),
      hit=("out", lambda x: (x == 1).mean()), ev=("pnl", "mean")).round(3))
fade = ev.copy(); print("  same events traded the other way (fade): see side flip in labels")
fe = ev[["day", "i", "side"]].assign(side=-ev.side).merge(L, on=["day", "i", "side"])
print(f"  fade hit {(fe.out==1).mean():.3f} ev {fe.pnl.mean():+.2f}")

# H6 A2 50-day trend filter pass rate (prev close vs mean of last 50 closes)
dd["sma50"] = dd.c.rolling(50).mean().shift(1)
dd["above"] = dd.c.shift(1) > dd.sma50
print(f"H6 '50-day trend says bullish' share of sessions: {dd.above.mean():.2f} "
      f"(last 250 sessions {dd.above.iloc[-250:].mean():.2f})")

# H7 day-type predictability from morning info (known at 10:00): rest-of-day range and signed move
m = df[df.mins == 44].set_index("day")  # 09:59 bar close
rest = df[df.mins >= 45].groupby("day").agg(h=("high", "max"), l=("low", "min"), c=("close", "last"))
m = m.join(rest)
m["rest_rng"] = m.h - m.l; m["rest_move"] = m.c - m.close
m = m.dropna(subset=["adr20", "or_w", "gap", "rest_rng"])
days = sorted(m.index); cut = days[len(days) * 2 // 3]
F = ["adr20", "or_w", "gap", "pd_rng_rel", "range_used", "day_move", "er30", "dist_twap"]
def oos(y):
    tr, te = m[m.index < cut], m[m.index >= cut]
    A = lambda x: np.c_[np.ones(len(x)), x[F].fillna(0)]
    b = np.linalg.lstsq(A(tr), tr[y], rcond=None)[0]
    p = A(te) @ b
    return 1 - ((te[y] - p) ** 2).sum() / ((te[y] - te[y].mean()) ** 2).sum(), np.corrcoef(p, te[y])[0, 1]
print("H7 rest-of-day (10:00->close) OOS R^2, corr: range", np.round(oos("rest_rng"), 3), " signed move", np.round(oos("rest_move"), 3))
