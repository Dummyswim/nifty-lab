"""volfc.py / watch.py: S4 numbers on the snapshot, verdict rule, no lookahead in the live readout."""
import numpy as np
import pandas as pd
import pytest

from lab import data, volfc, watch

SNAP = data.DATA / "snapshots" / "2026-12-07"


def test_verdict_abs_35pct():
    assert volfc.verdict_abs(0.34) == "SKIP" and volfc.verdict_abs(0.35) == "OK"


def test_verdict_skip_in_quintiles_1_2():
    edges = np.array([1.0, 2.0, 3.0, 4.0])
    assert volfc.verdict(0.5, edges) == (1, "SKIP")
    assert volfc.verdict(1.5, edges) == (2, "SKIP")
    assert volfc.verdict(2.5, edges) == (3, "OK")
    assert volfc.verdict(9.0, edges) == (5, "OK")


@pytest.fixture(scope="module")
def s4():
    if not (SNAP / "manifest.json").exists():
        pytest.skip("snapshot 2026-12-07 not exported")
    n = data.with_session_cols(data.load("nifty", SNAP))
    d = volfc.rows(volfc.frame(n, data.load("vix", SNAP)))
    tr, te = volfc.split(d)
    return d, volfc.fit(tr), te


def test_s4_sessions_and_r2(s4):
    d, m, te = s4
    assert d.day.nunique() == 187
    assert volfc.r2(m, te) == pytest.approx(0.401, abs=0.005)
    assert volfc.r2(m, te) >= 0.35


def test_s4_quintiles(s4):
    _, m, te = s4
    t = volfc.quintile_table(m, te)
    assert t.loc[1, "range_med"] == pytest.approx(27.5, abs=0.1)
    assert t.loc[5, "range_med"] == pytest.approx(55.2, abs=0.1)
    assert t.loc[1, "p_ge_40"] == pytest.approx(0.19, abs=0.005)
    assert t.loc[5, "p_ge_40"] == pytest.approx(0.76, abs=0.005)


def test_readout_has_no_lookahead_and_keeps_session_in_progress(s4):
    """At 11:15 (mins 120) the live readout equals the one computed on data cut at 11:15."""
    d, m, _ = s4
    n = data.with_session_cols(data.load("nifty", SNAP))
    v = data.load("vix", SNAP)
    day = d.day.max()
    t = n[(n.day == day) & (n.mins == 120)].ts.iloc[0]
    full = volfc.frame(n, v, targets=False, full_only=False)
    cut = volfc.frame(n[n.ts <= t], v[v.ts <= t], targets=False, full_only=False)
    assert cut.day.max() == day  # the partial session is kept
    a = full[full.ts == t]
    b = cut[cut.ts == t]
    assert float(m.predict(a)[0]) == float(m.predict(b)[0])
    edges = np.array([-9e9, -8e9, 8e9, 9e9])
    row = watch.readout(m, cut, edges)
    assert row["ts"] == str(t)


def test_watch_readout_row(s4):
    d, m, _ = s4
    f = d[d.day == d.day.max()]
    edges = volfc.quintile_edges(m.predict(d[d.day < d.day.max()].tail(5000)))
    row = watch.readout(m, f, edges)
    assert row["verdict"] in {"SKIP", "OK"} and 1 <= row["quintile"] <= 5
    assert 0 <= row["p_ge_40"] <= row["p_ge_30"] <= row["p_ge_20"] <= 1
