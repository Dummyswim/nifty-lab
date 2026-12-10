"""data.py: seal guard (synthetic) and plan section 1 row counts (needs snapshot 2026-12-07)."""
import json
from pathlib import Path

import pandas as pd
import pytest

from lab import data

SNAP = data.DATA / "snapshots" / "2026-12-07"


@pytest.fixture
def snap(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "DATA", tmp_path)
    s = tmp_path / "snapshots" / "x"
    s.mkdir(parents=True)
    ts = pd.to_datetime(["2026-08-31 15:29", "2026-09-01 09:15", "2026-12-07 10:00"])
    pd.DataFrame({"ts": ts, "close": [1.0, 2.0, 3.0]}).to_parquet(s / "nifty.parquet")
    pd.DataFrame({"ts": ts, "close": [1.0, 2.0, 3.0]}).to_parquet(s / "fut.parquet")
    return s


def test_seal_guard_drops_sealed_sessions(snap):
    df = data.load("nifty", snap)
    assert df.ts.max() < data.SEAL and len(df) == 1


def test_seal_guard_final_needs_reason_and_logs(snap, tmp_path):
    with pytest.raises(ValueError):
        data.load("nifty", snap, final=True)
    assert len(data.load("nifty", snap, final=True, why="Gate B final")) == 3
    log = [json.loads(x) for x in (tmp_path / "seal_log.jsonl").read_text().splitlines()]
    assert log[0]["why"] == "Gate B final" and log[0]["table"] == "nifty"


def test_forward_tables_not_sealed(snap):
    assert len(data.load("fut", snap)) == 3


@pytest.mark.skipif(not (SNAP / "manifest.json").exists(), reason="snapshot 2026-12-07 not exported")
def test_section1_row_counts():
    m = json.loads((SNAP / "manifest.json").read_text())["tables"]
    assert (m["nifty"]["sessions"], m["nifty"]["first"], m["nifty"]["last"]) == (740, "2023-12-04", "2026-12-07")
    assert (m["vix"]["sessions"], m["vix"]["first"]) == (252, "2025-11-27")
    assert (m["closes"]["sessions"], m["closes"]["first"]) == (274, "2025-10-29")
    assert (m["fut"]["sessions"], m["fut"]["first"]) == (6, "2026-11-30")
    assert (m["opt_bars"]["sessions"], m["opt_bars"]["first"]) == (8, "2026-11-26")


@pytest.mark.skipif(not (SNAP / "manifest.json").exists(), reason="snapshot 2026-12-07 not exported")
def test_pre_seal_full_sessions_674():
    nifty = data.with_session_cols(data.load("nifty", SNAP))
    assert sum(1 for _ in data.sessions(nifty)) == 674  # full sessions (>= 360 bars); 675 calendar days


def test_forward_window_excludes_holdout(snap):
    df = data.load("nifty", snap, forward=True)
    assert df.ts.min() >= data.FORWARD and len(df) == 1


def test_fill_days_takes_main_only_on_days_dev_lacks():
    dev = pd.DataFrame({"ts": pd.to_datetime(["2026-11-30 09:15", "2026-12-01 09:15"]), "x": [1, 2]})
    main = pd.DataFrame({"ts": pd.to_datetime(["2026-11-27 09:15", "2026-11-30 09:16", "2026-12-01 09:15"]),
                         "x": [9, 9, 9]})
    m = data.fill_days(dev, main)
    assert list(m.x) == [9, 1, 2]  # main's 30 Nov / 1 Dec rows are dropped: dev recorded those days
    assert data.day_sources(m) == {"nifty": ["2026-11-27"], "nifty_dev": ["2026-11-30", "2026-12-01"]}


SNAP9 = data.DATA / "snapshots" / "2026-12-09"


@pytest.mark.skipif(not (SNAP9 / "manifest.json").exists(), reason="snapshot 2026-12-09 not exported")
def test_futures_merged_from_both_dbs_10_sessions():
    m = json.loads((SNAP9 / "manifest.json").read_text())
    for t in ("fut", "fut_ticks"):
        assert m["sources"][t]["nifty"] == ["2026-11-26", "2026-11-27"]
        assert len(m["sources"][t]["nifty_dev"]) == 8 and m["sources"][t]["nifty_dev"][0] == "2026-11-30"
        assert (m["tables"][t]["sessions"], m["tables"][t]["first"]) == (10, "2026-11-26")
