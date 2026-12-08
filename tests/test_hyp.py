"""hyp.py: the day-blocked bootstrap of a direction-AUC difference."""
import numpy as np
import pandas as pd
import pytest

from lab import hyp


def pair(signal, noise_seed):
    rng = np.random.default_rng(0)            # outcomes: identical in every frame
    noise = np.random.default_rng(noise_seed)  # predictions: differ by noise_seed
    rows = []
    for d in pd.bdate_range("2025-01-01", periods=60):
        for i in range(15, 330, 7):
            win = rng.choice([1, -1])
            for side in (1, -1):
                p = 0.3 + signal * (win == side) + noise.normal(0, 0.05)
                rows.append((d, i, side, 1 if win == side else -1, p))
    return pd.DataFrame(rows, columns=["day", "i", "side", "out", "p_hit_g"])


def test_direction_diff_ci_detects_lift_and_null():
    base, strong = pair(0.0, 1), pair(0.1, 1)
    r = hyp.direction_diff_ci(strong, base, "g", B=200)
    assert r["diff"] > 0.3 and r["ci_lo"] > 0
    r0 = hyp.direction_diff_ci(pair(0.0, 2), base, "g", B=200)
    assert r0["ci_lo"] < 0 < r0["ci_hi"]
