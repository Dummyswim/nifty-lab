"""ledger.py refuses unregistered, early and over-budget tests."""
import datetime as dt

import pytest

from lab import ledger

D = dt.date(2026, 12, 14)


def test_registry_has_all_section9_ids():
    ids = {h["id"] for h in ledger.registry()["hypotheses"]}
    assert ids == {"H-B1", "H-B2", "H-V1", "H-F1", "H-F2", "H-F3", "H-O1", "H-P1", "H-G1"}


def test_refuses_unregistered(tmp_path):
    with pytest.raises(ledger.NotRegistered):
        ledger.require("H-X9", today=D, ledger=tmp_path / "l.jsonl")


def test_refuses_before_earliest_date(tmp_path):
    with pytest.raises(ledger.NotRegistered):
        ledger.require("H-F1", today=D, ledger=tmp_path / "l.jsonl")


def test_price_only_budget_is_20_across_ids(tmp_path):
    lg = tmp_path / "l.jsonl"
    ledger.record("H-B1", 12, "docs/results/x.md", "fail", "2026-12-07", "abc", today=D, ledger=lg)
    ledger.record("H-B2", 8, "docs/results/y.md", "fail", "2026-12-07", "abc", today=D, ledger=lg)
    with pytest.raises(ledger.NotRegistered):
        ledger.require("H-P1", 1, today=D, ledger=lg)
