"""Walk-forward harness (plan 7.3): monthly expanding window, day-blocked, purge = horizon.

Train on every month before the test month (every 2nd minute, since adjacent labels share most of their
path), test on the month. Labels end inside their own session, so a day-blocked monthly split has no
overlap between train and test; the purge is the session boundary (>= horizon).

Reports: AUC (hit), Brier skill, decile calibration, direction-vs-magnitude AUC split, sequential trade
simulation, a time-of-day-matched random baseline, monthly P&L and top-3-day dependence.
`run_baseline()` freezes the S2 price-only model as the number to beat (docs/results/baseline.md).
"""
from __future__ import annotations

import warnings

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler

from lab import data, features, labels

TEST_START = pd.Period("2024-09", "M")
GBM = dict(n_estimators=200, learning_rate=0.03, max_depth=3, num_leaves=7, min_child_samples=500,
           subsample=0.7, subsample_freq=1, colsample_bytree=0.7, reg_lambda=5, verbose=-1)


def dataset(feat: pd.DataFrame, lab: pd.DataFrame, cols: list[str]) -> dict[int, pd.DataFrame]:
    """Per side: decision rows (09:30-14:44) with features and label (out 1/0/-1, pnl)."""
    feat = feat.assign(i=feat.groupby("day").cumcount())
    X = feat[feat.mins.between(labels.DEC_FIRST, labels.DEC_LAST)][["day", "i", "ts"] + list(dict.fromkeys(["mins"] + cols))]
    return {sd: X.merge(lab[lab.side == sd][["day", "i", "out", "pnl"]], on=["day", "i"]) for sd in (1, -1)}


def walk_forward(sides: dict[int, pd.DataFrame], cols: list[str], T: float, S: float,
                 start: pd.Period = TEST_START, end: pd.Period | None = None, models=("g", "l"),
                 ev: str = "barrier") -> pd.DataFrame:
    """ev='barrier': EV = p_hit*T - p_stop*S + p_tmo*mean timeout pnl (S2). ev='means': each class's mean
    training pnl (for floor-lock-trail labels, whose winners are not a fixed T)."""
    warnings.filterwarnings("ignore")
    months = sorted(sides[1].day.dt.to_period("M").unique())
    out = []
    for m in [x for x in months if x >= start and (end is None or x <= end)]:
        for sd, d in sides.items():
            per = d.day.dt.to_period("M")
            tr, te = d[per < m].iloc[::2], d[per == m]
            y = tr.out.map({-1: 0, 0: 1, 1: 2})
            tmo = tr[tr.out == 0].pnl.mean()
            vh, vs = (T, -S) if ev == "barrier" else (tr[tr.out == 1].pnl.mean(), tr[tr.out == -1].pnl.mean())
            o = te[["day", "i", "ts", "mins", "out", "pnl"]].copy()
            o["side"] = sd
            o["base_hit"] = (tr.out == 1).mean()
            if "g" in models:
                pg = lgb.LGBMClassifier(**GBM).fit(tr[cols], y).predict_proba(te[cols])
                o["p_hit_g"], o["p_stop_g"] = pg[:, 2], pg[:, 0]
                o["ev_g"] = pg[:, 2] * vh + pg[:, 0] * vs + pg[:, 1] * tmo
            if "l" in models:
                sc = StandardScaler().fit(tr[cols].fillna(0))
                lr = LogisticRegression(max_iter=300, C=0.05).fit(sc.transform(tr[cols].fillna(0)), y)
                pl = lr.predict_proba(sc.transform(te[cols].fillna(0)))
                o["p_hit_l"], o["p_stop_l"] = pl[:, 2], pl[:, 0]
                o["ev_l"] = pl[:, 2] * vh + pl[:, 0] * vs + pl[:, 1] * tmo
            out.append(o)
    return pd.concat(out, ignore_index=True)


def skill(P: pd.DataFrame, k: str) -> dict:
    y = (P.out == 1).astype(int)
    p = P[f"p_hit_{k}"]
    bs, bs0 = ((p - y) ** 2).mean(), ((P.base_hit - y) ** 2).mean()
    top = P[p >= p.quantile(0.9)]
    return {"auc": roc_auc_score(y, p), "brier_skill": 1 - bs / bs0, "top_decile_hit": (top.out == 1).mean(),
            "top_decile_pred": top[f"p_hit_{k}"].mean(), "base_hit": y.mean()}


def deciles(P: pd.DataFrame, k: str) -> pd.DataFrame:
    dec = pd.qcut(P[f"p_hit_{k}"], 10, labels=False, duplicates="drop")
    return P.groupby(dec).agg(n=("out", "size"), pred=(f"p_hit_{k}", "mean"),
                              hit=("out", lambda x: (x == 1).mean()), pnl=("pnl", "mean"))


def direction_split(P: pd.DataFrame, k: str) -> dict:
    """Direction AUC: which side wins, given exactly one does. Magnitude AUC: whether either side wins."""
    w = P.pivot_table(index=["day", "i"], columns="side", values=[f"p_hit_{k}", "out"])
    hl, hs = w[("out", 1)] == 1, w[("out", -1)] == 1
    pl, ps = w[(f"p_hit_{k}", 1)], w[(f"p_hit_{k}", -1)]
    one = hl ^ hs
    return {"direction_auc": roc_auc_score(hl[one].astype(int), (pl - ps)[one]),
            "magnitude_auc": roc_auc_score((hl | hs).astype(int), pl + ps),
            "corr_long_short": float(np.corrcoef(pl, ps)[0, 1]), "n_one_side": int(one.sum())}


def simulate(P: pd.DataFrame, col: str, cost: float, H: int, margin: float = 0.0) -> pd.DataFrame:
    """One position at a time per day: at each minute take the better side if EV - cost > margin; the
    position blocks the full horizon (conservative)."""
    trades = []
    for d, g in P.groupby("day"):
        piv = g.pivot_table(index="i", columns="side", values=[col, "pnl", "out", "mins"])
        busy = -1
        for i in piv.index:
            if i <= busy:
                continue
            el, es = piv.loc[i, (col, 1)], piv.loc[i, (col, -1)]
            sd = 1 if el >= es else -1
            if max(el, es) - cost > margin:
                trades.append((d, i, piv.loc[i, ("mins", sd)], sd, piv.loc[i, ("out", sd)],
                               piv.loc[i, ("pnl", sd)] - cost))
                busy = i + H
    return pd.DataFrame(trades, columns=["day", "i", "mins", "side", "out", "net"])


def trade_report(tr: pd.DataFrame) -> dict:
    if tr.empty:
        return {"trades": 0}
    mon = tr.groupby(tr.day.dt.to_period("M")).net.sum()
    daily = tr.groupby("day").net.sum().sort_values(ascending=False)
    return {"trades": len(tr), "hit": (tr.out == 1).mean(), "net_per_trade": tr.net.mean(),
            "total": tr.net.sum(), "months_positive": (mon > 0).mean(), "long_share": (tr.side == 1).mean(),
            "total_without_top3_days": daily.iloc[3:].sum()}


def matched_random(P: pd.DataFrame, tr: pd.DataFrame, cost: float, draws: int = 1000, seed: int = 0) -> dict:
    """Same number of trades per (day, 30-min slot), random minute and side: p-value of the real net mean."""
    if tr.empty:
        return {"p_value": np.nan}
    rng = np.random.default_rng(seed)
    pool = P[["day", "mins", "side", "pnl"]].assign(slot=P.mins // 30)
    grp = {k: g.pnl.to_numpy() for k, g in pool.groupby(["day", "slot"])}
    need = tr.assign(slot=tr.mins // 30).groupby(["day", "slot"]).size()
    sims = np.zeros(draws)
    for k, n in need.items():
        x = grp[k]
        sims += rng.choice(x, size=(draws, n)).sum(axis=1)
    sims = sims / len(tr) - cost
    return {"random_mean": float(sims.mean()), "p_value": float((sims >= tr.net.mean()).mean())}


def price_only_setup(snap=None, T=20, S=10, H=30, label="triple"):
    """Features + labels for the price-only model on pre-seal data."""
    n = data.with_session_cols(data.load("nifty", snap))
    feat = features.build(n)
    if label == "triple":
        lab = labels.triple_barrier(n, T=T, S=S, H=H)
    else:  # floor-lock-trail: class 1 = floor reached, -1 = not reached and stop/loss, 0 = timeout flat
        lab = labels.floor_lock_trail(n, A=T, S=S, D=10, H=H)
        lab["out"] = np.where(lab.reached, 1, np.where(lab.pnl <= -S + 1e-9, -1, 0))
    return dataset(feat, lab, features.FEATS)


BASELINES = {  # name: (label kind, T or floor, S, H, cost per trade in NIFTY pts, EV mode)
    "T20S10H30": ("triple", 20, 10, 30, 5.5, "barrier"),       # S2 comparison label, c30
    "FLT20S10H60": ("flt", 20, 10, 60, 5.5, "means"),          # default exit (plan 6), ATM floor, c30
}


def run_baseline(snap=None) -> str:
    """Freeze the price-only model: predictions to data/results/, summary to docs/results/baseline.md."""
    import datetime as dt
    import json
    snap = snap or data.latest_snapshot()
    commit = data._git_commit()
    res_dir = data.DATA / "results"
    res_dir.mkdir(parents=True, exist_ok=True)
    lines = ["# Baseline: price-only walk-forward (the number to beat)", "",
             f"Snapshot `{snap.name}`, commit `{commit}`, run {data.ist_today()} IST. Pre-seal sessions only; test months "
             f"{TEST_START} → 2026-08, monthly expanding window. 37 features (`features.FEATS`). Ledger: none — a "
             "reproduction of plan S2, 0 new variants. Gate C measures incremental **direction AUC** over these rows.",
             ""]
    summary = {}
    for name, (kind, T, S, H, cost, evm) in BASELINES.items():
        sides = price_only_setup(snap, T=T, S=S, H=H, label=kind)
        P = walk_forward(sides, features.FEATS, T, S, ev=evm)
        P.to_parquet(res_dir / f"baseline_{name}.parquet")
        lines += [f"## {name} ({'fixed triple barrier, S2 comparison' if kind == 'triple' else 'floor-lock-trail, default exit'})", "",
                  "| Model | AUC (hit) | Brier skill | Top-decile hit | Base hit | Direction AUC | Magnitude AUC | corr P(L),P(S) |",
                  "|---|---|---|---|---|---|---|---|"]
        for k, lab in (("g", "LightGBM"), ("l", "Logistic")):
            sk, ds = skill(P, k), direction_split(P, k)
            summary[f"{name}_{k}"] = {**{a: float(b) for a, b in sk.items()}, **{a: float(b) for a, b in ds.items()}}
            lines.append(f"| {lab} | {sk['auc']:.3f} | {sk['brier_skill']*100:+.1f} % | {sk['top_decile_hit']*100:.1f} % | "
                         f"{sk['base_hit']*100:.1f} % | {ds['direction_auc']:.3f} | {ds['magnitude_auc']:.3f} | "
                         f"{ds['corr_long_short']:.2f} |")
        lines += ["", f"Trades (one at a time, enter when EV − cost > 0, blocks {H} min), cost {cost} NIFTY pts:", "",
                  "| Model | Trades | Hit | Net/trade | Months + | Matched-random net | p |", "|---|---|---|---|---|---|---|"]
        for k, lab in (("g", "LightGBM"), ("l", "Logistic")):
            tr = simulate(P, f"ev_{k}", cost, H)
            r, mr = trade_report(tr), matched_random(P, tr, cost)
            if r["trades"]:
                lines.append(f"| {lab} | {r['trades']} | {r['hit']*100:.1f} % | {r['net_per_trade']:+.2f} | "
                             f"{r['months_positive']*100:.0f} % | {mr['random_mean']:+.2f} | {mr['p_value']:.2f} |")
            else:
                lines.append(f"| {lab} | 0 | — | — | — | — | — |")
        d = deciles(P, "g")
        lines += ["", "LightGBM calibration by decile:", "", "| Decile | n | Predicted | Realised | Avg gross pts |",
                  "|---|---|---|---|---|"]
        lines += [f"| {i+1} | {int(r.n)} | {r.pred*100:.1f} % | {r.hit*100:.1f} % | {r.pnl:+.2f} |" for i, r in d.reset_index(drop=True).iterrows()]
        lines.append("")
    path = data.ROOT / "docs" / "results" / "baseline.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines))
    (data.ROOT / "docs" / "results" / "baseline.json").write_text(json.dumps(
        {"snapshot": snap.name, "commit": commit, "metrics": summary}, indent=1))
    return str(path)


def fit_live(snap=None, name: str = "FLT20S10H60") -> dict:
    """Fit the baseline LightGBM per side on ALL pre-seal rows (for the shadow readout only) and save it
    to models/. Same features, label and settings as the frozen baseline; no tuning."""
    import json
    kind, T, S, H, cost, evm = BASELINES[name]
    snap = snap or data.latest_snapshot()
    sides = price_only_setup(snap, T=T, S=S, H=H, label=kind)
    out = data.ROOT / "models"
    out.mkdir(exist_ok=True)
    meta = {"name": name, "snapshot": snap.name, "commit": data._git_commit(), "features": features.FEATS,
            "T": T, "S": S, "H": H, "cost": cost, "sides": {}}
    warnings.filterwarnings("ignore")
    for sd, d in sides.items():
        tr = d.iloc[::2]
        y = tr.out.map({-1: 0, 0: 1, 1: 2})
        m = lgb.LGBMClassifier(**GBM).fit(tr[features.FEATS], y)
        fn = f"dir_{name}_{'long' if sd == 1 else 'short'}.txt"
        m.booster_.save_model(str(out / fn))
        meta["sides"][str(sd)] = {"model": fn, "v_hit": float(tr[tr.out == 1].pnl.mean()),
                                  "v_stop": float(tr[tr.out == -1].pnl.mean()),
                                  "v_tmo": float(tr[tr.out == 0].pnl.mean()),
                                  "rows": int(len(tr)), "last_day": str(tr.day.max().date())}
    (out / f"dir_{name}.json").write_text(json.dumps(meta, indent=1))
    return meta


class LiveDirection:
    """Shadow-only P(long)/P(short) and EV from the frozen baseline model."""

    def __init__(self, name: str = "FLT20S10H60"):
        import json
        d = data.ROOT / "models"
        self.meta = json.loads((d / f"dir_{name}.json").read_text())
        self.boosters = {int(sd): lgb.Booster(model_file=str(d / m["model"])) for sd, m in self.meta["sides"].items()}

    def predict(self, feat_row: pd.DataFrame) -> dict:
        x = feat_row[self.meta["features"]]
        r = {}
        for sd, b in self.boosters.items():
            p = b.predict(x)[0]  # classes: 0 stop, 1 timeout, 2 hit
            m = self.meta["sides"][str(sd)]
            k = "long" if sd == 1 else "short"
            r[f"p_{k}"] = float(p[2])
            r[f"ev_{k}"] = float(p[2] * m["v_hit"] + p[0] * m["v_stop"] + p[1] * m["v_tmo"])
        return r
