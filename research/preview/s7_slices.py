"""Study 7: is the small OOS skill concentrated in high-volatility windows or times of day? (uses s2 OOS preds)."""
import sys, numpy as np, pandas as pd
from sklearn.metrics import roc_auc_score
from common import load_nifty, D
from features import build

tag = sys.argv[1] if len(sys.argv) > 1 else "T20S10H30"
P = pd.read_parquet(f"{D}/s2_preds_{tag}.parquet")
f = build(load_nifty()); f["i"] = f.groupby("day").cumcount()
P = P.merge(f[["day", "i", "tod_vol_rel", "vol15"]], on=["day", "i"])
P["y"] = (P.out == 1).astype(int)
P["volq"] = P.groupby(P.day.dt.to_period("M")).vol15.transform(lambda s: pd.qcut(s, 5, labels=False, duplicates="drop"))
P["slot"] = pd.cut(P.mins, [14, 75, 165, 255, 330], labels=["09:30-10:30", "10:30-12:00", "12:00-13:30", "13:30-14:45"])
for col in ("volq", "slot"):
    rows = []
    for k, g in P.groupby(col, observed=True):
        top = g[g.p_hit_g >= g.p_hit_g.quantile(0.9)]
        rows.append(dict(bucket=k, n=len(g), base_hit=g.y.mean(), auc=roc_auc_score(g.y, g.p_hit_g),
                         top10_hit=top.y.mean(), top10_gross=top.pnl.mean()))
    print(pd.DataFrame(rows).round(3).to_string(index=False))
# best case: top 2% of predictions anywhere
for qq in (0.98, 0.995):
    t = P[P.p_hit_g >= P.p_hit_g.quantile(qq)]
    print(f"top {100*(1-qq):.1f}%: n {len(t)} days {t.day.nunique()} hit {t.y.mean():.3f} gross {t.pnl.mean():+.2f} "
          f"pred {t.p_hit_g.mean():.3f}")
