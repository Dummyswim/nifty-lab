"""Study 4: realized vs implied (INDIA VIX) intraday variance, by time of day; and how predictable next-30m movement is."""
import numpy as np, pandas as pd
from common import load_nifty, D, SEAL

pd.set_option("display.width", 200)
n = load_nifty()
v = pd.read_parquet(f"{D}/vix.parquet")[["ts", "close"]].rename(columns={"close": "vix"})
v["ts"] = pd.to_datetime(v.ts); v = v[v.ts < SEAL]
df = n.merge(v, on="ts", how="inner")
df = df[df.groupby("day").close.transform("size") >= 360].reset_index(drop=True)
print("sessions with VIX", df.day.nunique(), df.day.min().date(), df.day.max().date())
g = df.groupby("day")
df["r"] = g.close.diff()
K = 30
# forward realized variance over next K minutes (sum of squared 1m changes), and |move|, and range
df["fv"] = g.r.transform(lambda s: (s ** 2)[::-1].rolling(K, min_periods=K).sum()[::-1].shift(-1))
df["fmove"] = g.close.shift(-K) - df.close
hi = g.high.transform(lambda s: s[::-1].rolling(K, min_periods=K).max()[::-1].shift(-1))
lo = g.low.transform(lambda s: s[::-1].rolling(K, min_periods=K).min()[::-1].shift(-1))
df["frange"] = hi - lo
df["pv"] = df.r.pow(2).groupby(df.day).transform(lambda s: s.rolling(K, min_periods=K).sum())  # past K realized var
# implied per-minute variance: two conventions
TRADING_MIN = 252 * 375
df["iv_var_min_a"] = (df.close * df.vix / 100) ** 2 / TRADING_MIN          # all annual variance inside trading hours
df["iv_var_min_b"] = (df.close * df.vix / 100) ** 2 / (252 * 24 * 60)       # calendar-time spread (overnight carries some)
d = df[df.mins.between(15, 345) & df.fv.notna()].copy()
d["iv_a"] = d.iv_var_min_a * K; d["iv_b"] = d.iv_var_min_b * K
d["exp_abs_move_a"] = np.sqrt(d.iv_a) * np.sqrt(2 / np.pi)
d["bucket"] = (d.mins + 9 * 60 + 15) // 30 * 30
t = d.groupby("bucket").agg(n=("fv", "size"), real_var=("fv", "mean"), iv_a=("iv_a", "mean"),
                            real_abs_move=("fmove", lambda x: x.abs().mean()), exp_abs_move=("exp_abs_move_a", "mean"),
                            med_range=("frange", "median"))
t["ratio_a"] = t.real_var / t.iv_a
t.index = [f"{m//60:02d}:{m%60:02d}" for m in t.index]
print(t.round(2).to_string())
print("overall realized/implied var (a: all variance in trading hours):", round(d.fv.mean() / d.iv_a.mean(), 3))

# predictability of next-30m realized vol: log fv ~ log pv + tod + log iv, fit on first 2/3, test last 1/3
d = d[(d.pv > 0) & (d.fv > 0)]
d["lfv"] = np.log(d.fv); d["lpv"] = np.log(d.pv); d["liv"] = np.log(d.iv_a)
days = sorted(d.day.unique()); cut = days[int(len(days) * 2 / 3)]
tr, te = d[d.day < cut], d[d.day >= cut]
tod_tr = tr.groupby("bucket").lfv.mean()
def X(x): return np.c_[np.ones(len(x)), x.lpv, x.liv, x.bucket.map(tod_tr).fillna(tod_tr.mean())]
b = np.linalg.lstsq(X(tr), tr.lfv, rcond=None)[0]
pred = X(te) @ b
r2 = 1 - ((te.lfv - pred) ** 2).sum() / ((te.lfv - te.lfv.mean()) ** 2).sum()
print(f"next-30m log realized variance: OOS R^2 {r2:.3f}  (coef pv {b[1]:.2f}, iv {b[2]:.2f}, tod {b[3]:.2f})")
te = te.assign(pred=pred)
te["q"] = pd.qcut(te.pred, 5, labels=False)
print(te.groupby("q").agg(pred_sd=("pred", lambda x: np.sqrt(np.exp(x)).mean()), real_range=("frange", "median"),
                          real_abs=("fmove", lambda x: x.abs().mean()), p_range_ge_40=("frange", lambda x: (x >= 40).mean()),
                          ratio=("fv", "mean")).round(2).to_string())
