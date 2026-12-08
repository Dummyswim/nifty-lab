"""validate.py: metric definitions on synthetic data; full S2 reproduction with LAB_SLOW=1 (~2 min)."""
import os

import numpy as np
import pandas as pd
import pytest

from lab import data, features, validate

SNAP = data.DATA / "snapshots" / "2026-12-07"


def synth(direction_signal: bool, n_days=40, seed=1):
    rng = np.random.default_rng(seed)
    rows = []
    for d in pd.bdate_range("2025-01-01", periods=n_days):
        for i in range(15, 330, 5):
            win = rng.choice([1, -1, 0], p=[0.4, 0.4, 0.2])  # which side wins (0 = neither)
            for side in (1, -1):
                out = 1 if win == side else -1
                p = 0.33 + (0.2 * (win == side) if direction_signal else rng.normal(0, 0.05))
                rows.append((d, i, i, side, out, 20.0 if out == 1 else -10.0, p, p * 20 - (1 - p) * 10))
    P = pd.DataFrame(rows, columns=["day", "i", "mins", "side", "out", "pnl", "p_hit_g", "ev_g"])
    P["base_hit"] = 0.4
    return P


def test_direction_split_perfect_and_null():
    assert validate.direction_split(synth(True), "g")["direction_auc"] == pytest.approx(1.0)
    assert abs(validate.direction_split(synth(False), "g")["direction_auc"] - 0.5) < 0.05


def test_simulate_one_position_at_a_time():
    tr = validate.simulate(synth(True), "ev_g", cost=0, H=30)
    gaps = tr.groupby("day").i.diff().dropna()
    assert (gaps > 30).all() and (tr.net == 20).all()


def test_matched_random_p_value_small_for_perfect_picks():
    P = synth(True)
    tr = validate.simulate(P, "ev_g", cost=0, H=30)
    assert validate.matched_random(P, tr, cost=0, draws=200)["p_value"] < 0.01


@pytest.mark.skipif(not os.environ.get("LAB_SLOW") or not (SNAP / "manifest.json").exists(),
                    reason="set LAB_SLOW=1 (needs snapshot 2026-12-07, ~2 min)")
def test_s2_reproduced():
    sides = validate.price_only_setup(SNAP)
    P = validate.walk_forward(sides, features.FEATS, 20, 10)
    assert validate.skill(P, "g")["auc"] == pytest.approx(0.536, abs=0.005)
    assert validate.skill(P, "l")["auc"] == pytest.approx(0.539, abs=0.005)
    assert validate.direction_split(P, "g")["direction_auc"] == pytest.approx(0.51, abs=0.01)
    tr = validate.simulate(P, "ev_g", 4, 30)
    assert len(tr) == 51 and tr.net.mean() == pytest.approx(-3.5, abs=0.05)
