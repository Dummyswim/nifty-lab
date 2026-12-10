"""lab view: realised range matches the scorer's definition; tile states."""
import datetime as dt
import json

import numpy as np
import pandas as pd
import pytest

from lab import data, view

IST = data.IST


def test_realised_range_is_bars_t_plus_1_to_t_plus_30():
    ts = pd.date_range("2026-12-09 09:15", periods=40, freq="1min")
    bars = pd.DataFrame({"ts": ts, "high": np.arange(40) + 1.0, "low": np.arange(40) - 1.0})
    rr = view.realised_range(bars)
    assert rr.iloc[0] == (30 + 1.0) - (1 - 1.0)  # bars 1..30: max high 31, min low 0
    assert rr.iloc[9] == (39 + 1.0) - (10 - 1.0)  # bars 10..39
    assert rr.iloc[10:].isna().all()               # fewer than 30 bars left


def test_status_states():
    day = dt.date(2026, 12, 9)
    at = lambda h, m: dt.datetime(2026, 12, 9, h, m, tzinfo=IST)
    row = {"verdict": "SKIP", "logged_at": "2026-12-09T10:00:02+05:30"}
    assert view.status([], at(9, 30), day)["state"] == "WAITING"
    assert view.status([row], at(10, 1), day)["state"] == "SKIP"
    assert view.status([row], at(10, 5), day)["state"] == "STALE"   # watch stopped
    assert view.status([row], at(16, 0), day)["state"] == "CLOSED"


DAY = "2026-12-09"


@pytest.mark.skipif(not (data.DATA / "shadow" / f"{DAY}.jsonl").exists()
                    or not (data.DATA / "snapshots" / DAY / "nifty.parquet").exists(), reason="9 Dec log/snapshot absent")
def test_9_dec_page_matches_nightly_report():
    """9 Dec, 300 in-window minutes: 272 moved >= 40 -- the report's OK row (Beta-Binomial mean 273/302 = 90 %)."""
    rows = [json.loads(x) for x in (data.DATA / "shadow" / f"{DAY}.jsonl").read_text().splitlines()]
    bars = data.load("nifty", data.DATA / "snapshots" / DAY, forward=True)
    p = view.payload(rows, bars, dt.datetime(2026, 12, 9, 18, 0, tzinfo=IST), dt.date(2026, 12, 9), 2)
    assert p["scored"]["minutes"] == 300 and round(p["scored"]["hit40"] * 300) == 272
    assert p["status"]["state"] == "CLOSED"


def test_lean_score_compares_leaned_side_with_other_side():
    df = pd.DataFrame({"p_long": [0.4, 0.4, 0.3, 0.3], "p_short": [0.3, 0.3, 0.4, 0.4],
                       "hit_long": [True, False, True, True], "hit_short": [False, False, False, None]})
    s = view.lean_score(df)  # last row unresolved: dropped
    assert s == {"minutes": 3, "leaned": 1 / 3, "other": 1 / 3}  # rows: lean up hit / lean up miss / lean down, up hit


@pytest.mark.skipif(not (data.DATA / "scored" / f"{DAY}.parquet").exists()
                    or not (data.DATA / "snapshots" / DAY / "nifty.parquet").exists(), reason="9 Dec scored/snapshot absent")
def test_9_dec_direction_score_matches_nightly_scorer():
    rows = [json.loads(x) for x in (data.DATA / "shadow" / f"{DAY}.jsonl").read_text().splitlines()]
    bars = data.load("nifty", data.DATA / "snapshots" / DAY, forward=True)
    p = view.payload(rows, bars, dt.datetime(2026, 12, 9, 18, 0, tzinfo=IST), dt.date(2026, 12, 9), 2)
    sc = pd.read_parquet(data.DATA / "scored" / f"{DAY}.parquet")
    ref = view.lean_score(sc[sc.in_window.astype(bool)])
    assert p["direction"]["today"] == ref and ref["minutes"] == 300
