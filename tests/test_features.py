"""features.py: 37 S2 features; truncation test (no lookahead)."""
import numpy as np
import pandas as pd
import pytest

from lab import data, features

SNAP = data.DATA / "snapshots" / "2026-12-07"


@pytest.fixture(scope="module")
def nifty():
    if not (SNAP / "manifest.json").exists():
        pytest.skip("snapshot 2026-12-07 not exported")
    return data.with_session_cols(data.load("nifty", SNAP))


def test_37_features():
    assert len(features.FEATS) == 37 and len(set(features.FEATS)) == 37


@pytest.mark.parametrize("day_idx,mins", [(30, 15), (200, 16), (400, 120), (600, 329), (-1, 200)])
def test_truncation(nifty, day_idx, mins):
    """Features at minute t are identical when computed on data cut at t."""
    days = sorted(nifty.day.unique())
    t = nifty[(nifty.day == days[day_idx]) & (nifty.mins == mins)].ts.iloc[0]
    full = features.build(nifty)
    cut = features.build(nifty[nifty.ts <= t])
    a = full.loc[full.ts == t, features.FEATS].iloc[0].astype(float)
    b = cut.loc[cut.ts == t, features.FEATS].iloc[0].astype(float)
    pd.testing.assert_series_equal(a, b, check_names=False, rtol=1e-9)


@pytest.mark.parametrize("day_idx,mins", [(300, 15), (500, 200), (-1, 329)])
def test_truncation_mtf_and_vix(nifty, day_idx, mins):
    v = data.load("vix", SNAP)
    days = sorted(nifty.day.unique())
    t = nifty[(nifty.day == days[day_idx]) & (nifty.mins == mins)].ts.iloc[0]
    if t not in set(v.ts):
        t = v[v.ts.dt.normalize() == days[-1]].ts.iloc[200]
    full = features.add_vix(features.add_mtf(features.build(nifty)), v)
    cn, cv = nifty[nifty.ts <= t], v[v.ts <= t]
    cut = features.add_vix(features.add_mtf(features.build(cn)), cv)
    cols = features.MTF + features.VIXF
    a = full.loc[full.ts == t, cols].iloc[0].astype(float)
    b = cut.loc[cut.ts == t, cols].iloc[0].astype(float)
    pd.testing.assert_series_equal(a, b, check_names=False, rtol=1e-9)
