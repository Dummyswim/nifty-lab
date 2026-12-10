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


def test_obrien_fleming_two_looks_keep_overall_alpha_at_5pct():
    import numpy as np
    from scipy import stats
    a1, a2 = ledger.alpha("H-F1", "interim"), ledger.alpha("H-F1", "final")
    assert (a1, a2) == (0.0052, 0.048)
    z1, z2, r = stats.norm.isf(a1 / 2), stats.norm.isf(a2 / 2), np.sqrt(0.5)
    mvn = stats.multivariate_normal([0, 0], [[1, r], [r, 1]])
    inside = mvn.cdf([z1, z2]) - mvn.cdf([-z1, z2]) - mvn.cdf([z1, -z2]) + mvn.cdf([-z1, -z2])
    assert abs((1 - inside) - 0.05) < 0.0005


def test_interim_look_needs_30_sessions_once(tmp_path):
    lg, day = tmp_path / "l.jsonl", dt.date(2027, 1, 7)
    with pytest.raises(ledger.NotRegistered):
        ledger.require("H-F1", today=day, ledger=lg, look="interim", sessions=29)
    ledger.record("H-F1", 2, "docs/results/x.md", "continue", "s", "abc", today=day, ledger=lg,
                  look="interim", sessions=30)
    with pytest.raises(ledger.NotRegistered):  # once only
        ledger.require("H-F1", today=day, ledger=lg, look="interim", sessions=31)
    with pytest.raises(ledger.NotRegistered):  # final needs 60 sessions and its date
        ledger.require("H-F1", today=dt.date(2027, 2, 19), ledger=lg, sessions=59)
    assert ledger.require("H-F1", today=dt.date(2027, 2, 19), ledger=lg, sessions=60)["id"] == "H-F1"


def test_futility_at_interim_stops_the_final(tmp_path):
    lg = tmp_path / "l.jsonl"
    ledger.record("H-O1", 1, "docs/results/x.md", "futility", "s", "abc", today=dt.date(2027, 1, 7), ledger=lg,
                  look="interim", sessions=30)
    with pytest.raises(ledger.NotRegistered):
        ledger.require("H-O1", today=dt.date(2027, 2, 19), ledger=lg, sessions=60)


def test_no_interim_for_price_only_tests(tmp_path):
    with pytest.raises(ledger.NotRegistered):
        ledger.require("H-B1", today=D, ledger=tmp_path / "l.jsonl", look="interim", sessions=30)
