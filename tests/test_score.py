"""score.py: a replayed pre-seal day scores to the same outcomes as the research code; holdout refused."""
import numpy as np
import pandas as pd
import pytest

from lab import data, labels, score, volfc

SNAP = data.DATA / "snapshots" / "2026-12-07"


def test_refuses_holdout_day():
    with pytest.raises(ValueError):
        score.run("2026-12-07")


def test_beta_binomial():
    m, lo, hi = score.beta_binomial(30, 100)
    assert m == pytest.approx(31 / 102) and lo < 0.3 < hi


@pytest.fixture(scope="module")
def replay():
    if not (SNAP / "manifest.json").exists():
        pytest.skip("snapshot 2026-12-07 not exported")
    n = data.with_session_cols(data.load("nifty", SNAP))
    v = data.load("vix", SNAP)
    day = n.day.max()  # 2026-08-31, last pre-seal session
    m = volfc.Model.load(data.ROOT / "models" / "volfc.json")
    f = volfc.frame(n, v, targets=False, full_only=False)
    t = f[(f.day == day) & (f.pv > 0)].copy()
    t["pred_logvar"] = m.predict(t)
    rd = m.read(t.pred_logvar.to_numpy())
    rows = pd.concat([t[["ts", "mins"]].reset_index(drop=True), rd], axis=1)
    rows["in_window"] = rows.mins.between(15, 329)
    edges = np.quantile(rows.pred_logvar if "pred_logvar" in rows else t.pred_logvar, [.2, .4, .6, .8])
    rows["verdict"] = np.where(np.searchsorted(edges, t.pred_logvar.to_numpy(), side="right") < 2, "SKIP", "OK")
    rows["ts"] = rows.ts.astype(str)
    return n, v, day, score.score_day(rows.drop(columns="mins"), score.outcomes(n, v, day))


def test_replayed_outcomes_match_research_labels(replay):
    n, v, day, s = replay
    lab = labels.floor_lock_trail(n[n.day == day], A=20, S=10, D=10, H=60)
    for side, k in ((1, "long"), (-1, "short")):
        x = s.merge(lab[lab.side == side][["ts", "reached", "pnl"]], on="ts")
        assert len(x) == 300  # 09:45-14:44: the forecast needs 30 bars of history (as in S4)
        assert (x[f"hit_{k}"] == x.reached).all() and np.allclose(x[f"pnl_{k}"], x.pnl)
    tg = volfc.frame(n, v)
    tg = tg[tg.day == day][["ts", "frange"]].rename(columns={"frange": "ref"})
    y = s.merge(tg, on="ts").dropna(subset=["ref"])
    assert len(y) > 300 and np.allclose(y.frange, y.ref)


def test_scorecard_renders(replay):
    *_, s = replay
    text = "\n".join(score.scorecard(s))
    assert "Movement filter" in text and "| SKIP |" in text and "| OK |" in text
