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
