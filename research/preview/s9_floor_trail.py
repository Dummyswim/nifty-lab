"""Study 9: 'at least +10 option points, no cap' exits on NIFTY 1m (pre-seal).
Floor A in NIFTY points (ATM: 20 ~ +10 premium; ITM 75-150: 15 ~ +10). Initial stop S. Max hold H.
Variants after the floor is reached:
  fixed : exit at +A (the old fixed target)
  lock  : stop jumps to +A, then trails at MFE - D (never below +A)  -> every floor-hit trade books >= A
  trail : stop trails at MFE - D only (may give back below A)
Bar order (conservative): stop checked on the bar's adverse extreme first, then favourable extreme updates MFE;
a new stop level applies from the next bar. Entry = next bar open. Exit at stop level, or close of last bar."""
import numpy as np, pandas as pd
from common import load_nifty, days

df = load_nifty()
import sys
CONF = [(20, 10, 10, 60), (15, 10, 10, 60), (30, 15, 15, 60)]
res = {}
DAYROWS = []
for d, g in days(df):
    o, h, l, c, m = (g[k].to_numpy(float) for k in ("open", "high", "low", "close", "mins"))
    n = len(o)
    dec = np.where((m >= 15) & (m <= 329))[0]; dec = dec[dec + 1 < n]
    e = dec + 1; entry = o[e]
    for (A, S, D, H) in CONF:
        for side in (1, -1):
            for var in ("fixed", "lock", "trail"):
                stop = -S * np.ones(len(e)); mfe = np.zeros(len(e)); act = np.zeros(len(e), bool)
                done = np.zeros(len(e), bool); pnl = np.zeros(len(e)); held = np.zeros(len(e))
                for k in range(H):
                    j = e + k
                    alive = (~done) & (j < n)
                    if not alive.any(): break
                    jj = np.minimum(j, n - 1)
                    fav = (h[jj] - entry) * side if side > 0 else (entry - l[jj])
                    adv = (l[jj] - entry) if side > 0 else (entry - h[jj])  # signed (negative = against)
                    hit_stop = alive & (adv <= stop)
                    opn = (o[jj] - entry) * side  # a bar opening through the stop fills at the open
                    pnl[hit_stop] = np.minimum(stop, opn)[hit_stop]; held[hit_stop] = k + 1; done |= hit_stop
                    alive &= ~hit_stop
                    if var == "fixed":
                        tg = alive & (fav >= A)
                        pnl[tg] = A; held[tg] = k + 1; done |= tg; alive &= ~tg
                    mfe = np.where(alive, np.maximum(mfe, fav), mfe)
                    act |= alive & (mfe >= A)
                    if var == "lock":
                        stop = np.where(act, np.maximum(A, mfe - D), stop)
                    elif var == "trail":
                        stop = np.where(act, np.maximum(stop, mfe - D), stop)
                    # time exit at the last bar of the horizon or session end
                    last = alive & ((k == H - 1) | (j == n - 1))
                    pnl[last] = ((c[jj] - entry) * side)[last]; held[last] = k + 1; done |= last
                key = (A, S, D, H, var)
                r = res.setdefault(key, [[], [], []])
                r[0].append(pnl); r[1].append(act); r[2].append(held); DAYROWS.append((d, A, S, D, H, var, side, pnl.mean()))

rows = []
for (A, S, D, H, var), (p, a, hd) in res.items():
    p = np.concatenate(p); a = np.concatenate(a); hd = np.concatenate(hd)
    w = p[p > 0]
    rows.append(dict(floor=A, stop=S, trail=D, hold=H, exit=var, floor_reached=a.mean(), win=(p > 0).mean(),
                     avg_win=w.mean(), p90_win=np.quantile(w, .9), max_win=w.max(), avg_gross=p.mean(), sd=p.std(),
                     avg_mins=hd.mean(), share_ge_2A=(p >= 2 * A).mean()))
pd.set_option("display.width", 220)
print(pd.DataFrame(rows).round(3).to_string(index=False))

dr = pd.DataFrame(DAYROWS, columns=["day", "A", "S", "D", "H", "var", "side", "mean"])
dr = dr.groupby(["day", "A", "S", "D", "H", "var"])["mean"].mean().unstack("var").reset_index()
for (A, S_, D, H), g in dr.groupby(["A", "S", "D", "H"]):
    for v in ("lock", "trail"):
        x = g[v] - g["fixed"]
        t = x.mean() / x.std() * np.sqrt(len(x))
        yr = g.assign(x=x).groupby(g.day.dt.year).x.mean().round(2).to_dict()
        top = x.sort_values(ascending=False)
        print(f"floor {A} stop {S_} trail {D} hold {H}: {v} - fixed = {x.mean():+.2f} pts/trade, day-level t {t:.1f}, "
              f"days better {(x>0).mean():.2f}, by year {yr}, mean without top 10 days {top.iloc[10:].mean():+.2f}")
