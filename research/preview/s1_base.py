"""Study 1: unconditional triple-barrier base rates + daily opportunity counts (NIFTY 1m, pre-seal)."""
import numpy as np, pandas as pd
from numpy.lib.stride_tricks import sliding_window_view as swv
from common import load_nifty, days, D

df = load_nifty()
TS = [10, 15, 20, 25, 30, 40]
SS = [8, 10, 12, 15, 20]
HS = [10, 15, 30, 60]
BIG = 10**6


def first_idx(mask):
    has = mask.any(axis=1)
    return np.where(has, mask.argmax(axis=1), BIG)


def label_day(g, H, T, S):
    """returns per-decision arrays for long and short: out, pnl, mfe, mae (decision 09:30..14:44)."""
    o, h, l, c, m = (g[k].to_numpy(float) for k in ("open", "high", "low", "close", "mins"))
    n = len(o)
    dec = np.where((m >= 15) & (m <= 329))[0]
    dec = dec[dec + 1 < n]
    e = dec + 1
    pad = H
    hp = np.concatenate([h, np.full(pad, np.nan)]); lp = np.concatenate([l, np.full(pad, np.nan)])
    HW = swv(hp, H)[e]; LW = swv(lp, H)[e]
    last = np.minimum(n - 1, e + H - 1)
    entry = o[e]
    res = {}
    for side in (1, -1):
        fav = (HW - entry[:, None]) if side > 0 else (entry[:, None] - LW)
        adv = (entry[:, None] - LW) if side > 0 else (HW - entry[:, None])
        fav = np.nan_to_num(fav, nan=-1e9); adv = np.nan_to_num(adv, nan=-1e9)
        cf = np.maximum.accumulate(fav, axis=1); ca = np.maximum.accumulate(adv, axis=1)
        tpnl = (c[last] - entry) * side
        res[side] = (cf, ca, tpnl)
    return dec, res


agg = {}
opp = []
nd = 0
keep = []
for d, g in days(df):
    nd += 1
    for H in HS:
        dec, res = label_day(g, H, None, None)
        for side, (cf, ca, tpnl) in res.items():
            for T in TS:
                jt = first_idx(cf >= T)
                for S in SS:
                    js = first_idx(ca >= S)
                    stop = (js <= jt) & (js < BIG)
                    tgt = (~stop) & (jt < BIG)
                    pnl = np.where(stop, -S, np.where(tgt, T, tpnl))
                    k = (H, T, S, side)
                    a = agg.setdefault(k, np.zeros(5))
                    a += [len(pnl), tgt.sum(), stop.sum(), pnl.sum(), (pnl ** 2).sum()]
                    if (H, T, S) in {(30, 20, 10), (15, 15, 10), (30, 30, 15)}:
                        keep.append(pd.DataFrame({"day": d, "i": dec, "H": H, "T": T, "S": S, "side": side,
                                                  "out": np.where(tgt, 1, np.where(stop, -1, 0)), "pnl": pnl,
                                                  "mfe": cf[:, -1], "mae": ca[:, -1]}))
    # opportunity count: zigzag swings >= X points (close-to-close extremes on high/low)
    h, l = g.high.to_numpy(), g.low.to_numpy()
    for X in (15, 20, 30, 40):
        legs, dr, hi, lo = 0, 0, h[0], l[0]
        for j in range(1, len(h)):
            if dr == 0:
                hi, lo = max(hi, h[j]), min(lo, l[j])
                if hi - lo >= X:
                    dr = 1 if h[j] == hi else -1
                    legs = 1
            elif dr == 1:
                if h[j] > hi: hi = h[j]
                elif hi - l[j] >= X: legs += 1; dr = -1; lo = l[j]
            else:
                if l[j] < lo: lo = l[j]
                elif h[j] - lo >= X: legs += 1; dr = 1; hi = h[j]
        opp.append((d, X, legs, h.max() - l.min()))

rows = []
for (H, T, S, side), a in agg.items():
    n, t, s, ps, p2 = a
    mean = ps / n
    rows.append(dict(H=H, T=T, S=S, side="L" if side > 0 else "S", n=int(n), hit=t / n, stop=s / n,
                     tmo=1 - (t + s) / n, ev_gross=mean, sd=np.sqrt(p2 / n - mean ** 2)))
r = pd.DataFrame(rows).sort_values(["H", "T", "S", "side"])
r["rw_hit"] = r.S / (r["T"] + r.S)
pd.concat(keep).to_parquet(f"{D}/s1_labels.parquet")
r.to_csv(f"{D}/s1_grid.csv", index=False)
op = pd.DataFrame(opp, columns=["day", "X", "swings", "range"])
op.to_parquet(f"{D}/s1_opp.parquet")
pd.set_option("display.width", 220); pd.set_option("display.max_rows", 600)
print("sessions", nd)
both = r.groupby(["H", "T", "S"]).agg(n=("n", "sum"), hit=("hit", "mean"), stop=("stop", "mean"), tmo=("tmo", "mean"),
                                     ev=("ev_gross", "mean"), rw=("rw_hit", "first")).reset_index()
print(both.round(3).to_string(index=False))
print(r[(r["T"] == 20) & (r.S == 10)].round(3).to_string(index=False))
print(op.groupby("X").swings.describe(percentiles=[.1, .25, .5, .75, .9]).round(1))
print("daily range", op[op.X == 15]["range"].describe(percentiles=[.1, .25, .5, .75, .9]).round(1))
