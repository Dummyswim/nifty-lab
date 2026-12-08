"""Nightly scorer for `lab watch` rows (plan 7.3, 10.2).

For every logged minute: the realised 30-min range and move (movement filter), and the realised
floor-lock-trail outcome for both sides (shadow probabilities). Writes data/reports/<date>.md with the
day's numbers and the running scorecard over all scored sessions.

Only sessions after the sealed holdout (> HOLDOUT_END) are scored: the watch log starts after it.
Realised outcomes come from the same code the research uses (volfc.frame targets, labels.floor_lock_trail).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from lab import data, labels, volfc

HOLDOUT_END = pd.Timestamp("2026-12-07")


def outcomes(bars: pd.DataFrame, vix: pd.DataFrame, day: pd.Timestamp) -> pd.DataFrame:
    """Realised targets for every minute of `day`: frange, fmove (30 min) and FLT outcome per side."""
    f = volfc.frame(bars, vix, targets=True, full_only=False)
    f = f[f.day == day][["ts", "mins", "frange", "fmove"]]
    g = bars[bars.day == day].reset_index(drop=True)
    for side, k in ((1, "long"), (-1, "short")):
        r = labels.floor_lock_trail_day(g, A=20, S=10, D=10, H=60, side=side)
        r["ts"] = g.ts.to_numpy()[r.i.to_numpy()]
        f = f.merge(r[["ts", "reached", "pnl"]].rename(columns={"reached": f"hit_{k}", "pnl": f"pnl_{k}"}),
                    on="ts", how="left")
    return f


def score_day(rows: pd.DataFrame, out: pd.DataFrame) -> pd.DataFrame:
    rows = rows.assign(ts=pd.to_datetime(rows.ts))
    return rows.merge(out, on="ts", how="left")


def beta_binomial(k: int, n: int, a: float = 1, b: float = 1) -> tuple[float, float, float]:
    """Posterior mean and 95 % interval of a hit rate with a Beta(a, b) prior."""
    d = stats.beta(a + k, b + n - k)
    return d.mean(), d.ppf(0.025), d.ppf(0.975)


def scorecard(s: pd.DataFrame) -> list[str]:
    s = s[s.frange.notna()]
    lines = []
    if s.empty:
        return ["No scorable rows yet."]
    w = s[s.in_window]
    lines += [f"Rows: {len(s)} ({len(w)} in 09:30-14:44), sessions {s.ts.dt.normalize().nunique()}", "",
              "**Movement filter** (pass after 20 sessions: P(range ≥ 40) in OK ≥ 2× SKIP, plan 10.2)", "",
              "| Verdict | Minutes | P(range ≥ 40) | 95 % interval | Median 30-min range |", "|---|---|---|---|---|"]
    for v in ("SKIP", "OK"):
        x = w[w.verdict == v]
        if len(x):
            m, lo, hi = beta_binomial(int((x.frange >= 40).sum()), len(x))
            lines.append(f"| {v} | {len(x)} | {m:.0%} | {lo:.0%}–{hi:.0%} | {x.frange.median():.1f} |")
    sk, ok = w[w.verdict == "SKIP"], w[w.verdict == "OK"]
    if len(sk) and len(ok):
        r = (ok.frange >= 40).mean() / max((sk.frange >= 40).mean(), 1e-9)
        lines.append(f"\nRatio OK/SKIP: **{r:.2f}×** (needs ≥ 2.0)")
    lines += ["", "Calibration of the forecast P(range ≥ X), all rows:", "", "| X | Predicted | Realised |", "|---|---|---|"]
    for x in volfc.THRESH:
        lines.append(f"| {x} | {s[f'p_ge_{x}'].mean():.0%} | {(s.frange >= x).mean():.0%} |")
    if "p_long" in s.columns and s.p_long.notna().any():
        lines += ["", "**Shadow direction model** (frozen baseline; not traded):", "",
                  "| Side | Minutes | Mean P(floor) | Realised floor rate | 95 % interval |", "|---|---|---|---|---|"]
        for k in ("long", "short"):
            x = w[w[f"p_{k}"].notna() & w[f"hit_{k}"].notna()]
            if len(x):
                m, lo, hi = beta_binomial(int(x[f"hit_{k}"].sum()), len(x))
                lines.append(f"| {k} | {len(x)} | {x[f'p_{k}'].mean():.0%} | {m:.0%} | {lo:.0%}–{hi:.0%} |")
        x = w[w.p_long.notna() & w.hit_long.notna()]
        if len(x) >= 20:
            dec = pd.qcut(x[["p_long", "p_short"]].max(axis=1), 5, labels=False, duplicates="drop")
            lines += ["", "By predicted P(floor) of the better side (quintiles):", "",
                      "| Quintile | Minutes | Predicted | Realised (better side) |", "|---|---|---|---|"]
            best_long = x.p_long >= x.p_short
            real = np.where(best_long, x.hit_long, x.hit_short).astype(float)
            pred = np.where(best_long, x.p_long, x.p_short)
            for q in sorted(dec.unique()):
                mk = (dec == q).to_numpy()
                lines.append(f"| {q+1} | {mk.sum()} | {pred[mk].mean():.0%} | {real[mk].mean():.0%} |")
    return lines


def run(day: str, conn=None) -> Path:
    import psycopg

    d = pd.Timestamp(day)
    if d <= HOLDOUT_END:
        raise ValueError(f"{day} is inside the sealed holdout (<= {HOLDOUT_END.date()}): not scored")
    shadow = data.DATA / "shadow"
    rows = pd.DataFrame([json.loads(x) for x in (shadow / f"{day}.jsonl").read_text().splitlines() if x.strip()])
    own = conn is None
    conn = conn or psycopg.connect(data.db_url())
    try:
        conn.read_only = True
        n = data.live_bars(conn, data.NIFTY, days=45)
        v = data.live_bars(conn, data.VIX, days=45)
    finally:
        if own:
            conn.close()
    scored = score_day(rows, outcomes(n, v, d))
    sdir = data.DATA / "scored"
    sdir.mkdir(parents=True, exist_ok=True)
    scored.drop(columns=[c for c in scored.columns if c.startswith("q_") or c == "edges"]).to_parquet(sdir / f"{day}.parquet")
    allx = pd.concat([pd.read_parquet(p) for p in sorted(sdir.glob("*.parquet"))], ignore_index=True)
    lines = [f"# Shadow report {day}", "", "## This session", ""] + scorecard(scored) + \
            ["", "## All scored sessions", ""] + scorecard(allx)
    rdir = data.DATA / "reports"
    rdir.mkdir(parents=True, exist_ok=True)
    path = rdir / f"{day}.md"
    path.write_text("\n".join(lines) + "\n")
    return path
