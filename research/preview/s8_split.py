"""Split OOS skill into direction (which side wins, given one does) and magnitude (either side wins)."""
import sys, pandas as pd, numpy as np
from sklearn.metrics import roc_auc_score
from common import D
for tag in sys.argv[1:]:
    P = pd.read_parquet(f"{D}/s2_preds_{tag}.parquet")
    for k in ("g", "l"):
        w = P.pivot_table(index=["day", "i"], columns="side", values=[f"p_hit_{k}", "out"])
        one = w[(w[("out", 1)] == 1) ^ (w[("out", -1)] == 1)]
        d = roc_auc_score((one[("out", 1)] == 1).astype(int), one[(f"p_hit_{k}", 1)] - one[(f"p_hit_{k}", -1)])
        anyh = ((w[("out", 1)] == 1) | (w[("out", -1)] == 1)).astype(int)
        m = roc_auc_score(anyh, w[(f"p_hit_{k}", 1)] + w[(f"p_hit_{k}", -1)])
        c = np.corrcoef(w[(f"p_hit_{k}", 1)], w[(f"p_hit_{k}", -1)])[0, 1]
        print(f"{tag} [{k}] direction AUC {d:.3f}  magnitude AUC {m:.3f}  corr(pL,pS) {c:.2f}  n_one {len(one)}")
