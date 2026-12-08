"""labels.py: bar-order rules on synthetic bars; S1 and S9 tables on snapshot 2026-12-07."""
import numpy as np
import pandas as pd
import pytest

from lab import data, labels

SNAP = data.DATA / "snapshots" / "2026-12-07"


def bars(path):
    """Session with decision bar at mins 15 (09:30); `path` = list of (o,h,l,c) from the entry bar on."""
    flat = [(100.0, 100.0, 100.0, 100.0)] * 16
    rows = flat + list(path) + [(path[-1][3],) * 4] * 5
    g = pd.DataFrame(rows, columns=["open", "high", "low", "close"])
    g["mins"] = np.arange(len(g))
    return g


def first(df):
    return df.iloc[0]


def test_stop_checked_first_on_a_bar_touching_both():
    g = bars([(100, 125, 85, 100)])
    r = first(labels.triple_barrier_day(g, T=20, S=10, H=30, side=1))
    assert (r.out, r.pnl, r.held) == (-1, -10, 1)


def test_bar_opening_through_stop_fills_at_open():
    g = bars([(100, 101, 99, 100), (80, 82, 78, 81)])
    r = first(labels.triple_barrier_day(g, T=20, S=10, H=30, side=1))
    assert (r.out, r.pnl) == (-1, -20)


def test_short_side_target():
    g = bars([(100, 101, 95, 96), (96, 97, 79, 80)])
    r = first(labels.triple_barrier_day(g, T=20, S=10, H=30, side=-1))
    assert (r.out, r.pnl, r.held) == (1, 20, 2)


def test_lock_books_floor_after_reversal():
    g = bars([(100, 121, 100, 120), (120, 124, 95, 96)])
    r = first(labels.floor_lock_trail_day(g, A=20, S=10, D=10, H=60, side=1, mode="lock"))
    assert r.reached and r.pnl == 20


def test_lock_trails_10_behind_best():
    g = bars([(100, 121, 100, 120), (120, 150, 125, 149), (149, 149, 130, 131)])
    r = first(labels.floor_lock_trail_day(g, A=20, S=10, D=10, H=60, side=1, mode="lock"))
    assert r.pnl == 40 and r.held == 3


def test_new_stop_applies_from_next_bar():
    # floor reached on bar 1 whose low (100) is below +20: no exit on that same bar
    g = bars([(100, 121, 100, 121), (121, 122, 119, 120)])
    r = first(labels.floor_lock_trail_day(g, A=20, S=10, D=10, H=60, side=1, mode="lock"))
    assert r.held == 2 and r.pnl == 20


def test_timeout_exits_at_close():
    g = bars([(100, 105, 95, 103)] * 3)
    r = first(labels.triple_barrier_day(g, T=20, S=10, H=3, side=1))
    assert (r.out, r.pnl, r.held) == (0, 3, 3)


@pytest.fixture(scope="module")
def nifty():
    if not (SNAP / "manifest.json").exists():
        pytest.skip("snapshot 2026-12-07 not exported")
    return data.with_session_cols(data.load("nifty", SNAP))


def test_s1_base_rate_20_10_30(nifty):
    r = labels.triple_barrier(nifty, T=20, S=10, H=30)
    assert r.day.nunique() == 674
    shares = r.out.value_counts(normalize=True)
    assert round(shares[1] * 100, 1) == 31.2
    assert round(shares[-1] * 100, 1) == 63.5
    assert round(shares[0] * 100, 1) == 5.3


@pytest.mark.parametrize("A,mode,reached,avg", [(20, "lock", 33.3, 0.67), (15, "lock", 40.1, 0.67)])
def test_s9_floor_lock_trail(nifty, A, mode, reached, avg):
    r = labels.floor_lock_trail(nifty, A=A, S=10, D=10, H=60, mode=mode)
    assert round(r.reached.mean() * 100, 1) == reached
    assert round(r.pnl.mean(), 2) == avg


def test_s9_fixed_20(nifty):
    # the S9 table's "floor reached" for fixed rows is the share of trades closing > 0 (34.0 %);
    # the share hitting the +20 target is 33.3 %
    r = labels.floor_lock_trail(nifty, A=20, S=10, D=10, H=60, mode="fixed")
    assert round((r.pnl > 0).mean() * 100, 1) == 34.0
    assert round(r.reached.mean() * 100, 1) == 33.3
    assert round(r.pnl.mean(), 2) == 0.12 and round(r.held.mean(), 1) == 9.2
