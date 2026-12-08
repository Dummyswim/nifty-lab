"""Study 2: can point-in-time OHLC features predict triple-barrier outcomes out of sample?
Walk-forward by month (expanding train, test next month), pre-seal data only (< 2026-09-01).
Models: per side, 3-class (target / stop / timeout) LightGBM (shallow) and multinomial logistic regression.
Trade sim: one position at a time per day, enter when predicted net EV > 0."""
import sys, numpy as np, pandas as pd, lightgbm as lgb, warnings
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import roc_auc_score
from common import load_nifty, D
from features import build, FEATS

warnings.filterwarnings("ignore")
T, S, H = (int(x) for x in (sys.argv[1:4] if len(sys.argv) > 3 else (20, 10, 30)))
COSTS = [0, 2, 4, 6]

df = build(load_nifty())
lab = pd.read_parquet(f"{D}/s1_labels.parquet")
lab = lab[(lab["T"] == T) & (lab.S == S) & (lab.H == H)]
df["i"] = df.groupby("day").cumcount()
X = df[df.mins.between(15, 329)][["day", "i", "ts"] + FEATS]
sides = {}
for sd in (1, -1):
    l = lab[lab.side == sd][["day", "i", "out", "pnl"]]
    sides[sd] = X.merge(l, on=["day", "i"])
print(f"T{T} S{S} H{H}: rows/side", len(sides[1]), "days", sides[1].day.nunique())

months = sorted(sides[1].day.dt.to_period("M").unique())
test_months = [m for m in months if m >= pd.Period("2024-09", "M")]
preds = []
for m in test_months:
    for sd, d in sides.items():
        per = d.day.dt.to_period("M")
        tr, te = d[per < m], d[per == m]
        tr = tr.iloc[::2]  # thin overlapping minutes (adjacent labels share most of their path)
        y = tr.out.map({-1: 0, 0: 1, 1: 2})
        gbm = lgb.LGBMClassifier(n_estimators=200, learning_rate=0.03, max_depth=3, num_leaves=7,
                                 min_child_samples=500, subsample=0.7, subsample_freq=1, colsample_bytree=0.7,
                                 reg_lambda=5, verbose=-1)
        gbm.fit(tr[FEATS], y)
        pg = gbm.predict_proba(te[FEATS])
        sc = StandardScaler().fit(tr[FEATS].fillna(0))
        lr = LogisticRegression(max_iter=300, C=0.05).fit(sc.transform(tr[FEATS].fillna(0)), y)
        pl = lr.predict_proba(sc.transform(te[FEATS].fillna(0)))
        tmo_mean = tr[tr.out == 0].pnl.mean()
        base = y.value_counts(normalize=True).sort_index().to_numpy()
        o = te[["day", "i", "ts", "mins", "out", "pnl"]].copy()
        o["side"] = sd
        o["p_hit_g"], o["p_stop_g"], o["p_tmo_g"] = pg[:, 2], pg[:, 0], pg[:, 1]
        o["p_hit_l"], o["p_stop_l"] = pl[:, 2], pl[:, 0]
        o["ev_g"] = pg[:, 2] * T - pg[:, 0] * S + pg[:, 1] * tmo_mean
        o["ev_l"] = pl[:, 2] * T - pl[:, 0] * S + pl[:, 1] * tmo_mean
        o["base_hit"] = base[2]
        preds.append(o)
    print(m, end=" ", flush=True)
print()
P = pd.concat(preds)
P.to_parquet(f"{D}/s2_preds_T{T}S{S}H{H}.parquet")

y = (P.out == 1).astype(int)
for k in ("g", "l"):
    auc = roc_auc_score(y, P[f"p_hit_{k}"])
    bs = ((P[f"p_hit_{k}"] - y) ** 2).mean(); bs0 = ((P.base_hit - y) ** 2).mean()
    print(f"[{k}] OOS AUC(hit) {auc:.3f}  Brier {bs:.4f} vs base {bs0:.4f}  skill {1 - bs / bs0:+.4f}")
    P["dec"] = pd.qcut(P[f"p_hit_{k}"], 10, labels=False, duplicates="drop")
    t = P.groupby("dec").agg(n=("out", "size"), p_pred=(f"p_hit_{k}", "mean"), hit=("out", lambda x: (x == 1).mean()),
                             stop=("out", lambda x: (x == -1).mean()), pnl=("pnl", "mean"))
    print(t.round(3).to_string())

# sequential trade simulation: per day, at each minute take best side if ev - cost > 0; hold until exit
def simulate(P, col, cost, margin=0.0):
    trades = []
    for d, g in P.groupby("day"):
        g = g.sort_values(["i", "side"])
        piv = g.pivot_table(index="i", columns="side", values=[col, "pnl", "out"])
        busy_until = -1
        for i in piv.index:
            if i <= busy_until: continue
            ev_l, ev_s = piv.loc[i, (col, 1)], piv.loc[i, (col, -1)]
            sd = 1 if ev_l >= ev_s else -1
            ev = max(ev_l, ev_s)
            if ev - cost > margin:
                pnl, out = piv.loc[i, ("pnl", sd)], piv.loc[i, ("out", sd)]
                trades.append((d, i, sd, out, pnl - cost))
                busy_until = i + H  # conservative: block the full horizon
    return pd.DataFrame(trades, columns=["day", "i", "side", "out", "net"])

nd = P.day.nunique()
for k in ("g", "l"):
    for cost in COSTS:
        tr = simulate(P, f"ev_{k}", cost)
        if len(tr) == 0:
            print(f"[{k}] cost {cost}: no trades"); continue
        mon = tr.groupby(tr.day.dt.to_period("M")).net.sum()
        print(f"[{k}] cost {cost}: trades {len(tr)} ({len(tr)/nd:.2f}/day) hit {(tr.out==1).mean():.3f} "
              f"avg net {tr.net.mean():+.2f} total {tr.net.sum():+.0f} months+ {(mon>0).mean():.2f} "
              f"long share {(tr.side==1).mean():.2f}")
