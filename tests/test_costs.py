"""costs.py: charges schedule (pure) and plan S3 tables on snapshot 2026-12-07."""
import pytest

from lab import costs, data

SNAP = data.DATA / "snapshots" / "2026-12-07"
needs_snap = pytest.mark.skipif(not (SNAP / "manifest.json").exists(), reason="snapshot 2026-12-07 not exported")


@pytest.mark.parametrize("prem,lots,pts", [(100, 1, 0.91), (250, 1, 1.19), (100, 5, 0.33), (250, 5, 0.61)])
def test_option_charges_s3(prem, lots, pts):
    assert round(costs.option_charges(prem, 65, lots), 2) == pts


def test_futures_charges_s3():
    assert round(costs.futures_charges(25800, 65), 1) == 7.5
    assert round(costs.futures_charges(25800, 65, 5), 1) == 6.9


@pytest.fixture(scope="module")
def plan():
    if not (SNAP / "manifest.json").exists():
        pytest.skip("snapshot 2026-12-07 not exported")
    return costs.planning_costs(SNAP).set_index(["bucket", "hold"])


@needs_snap
def test_lot_size_from_data():
    assert costs.lot_size(data.load("instruments", SNAP), data.FORWARD) == 65


@pytest.mark.parametrize("bucket,spread,delta,decay", [("ATM", 0.35, 0.52, 0.92), ("ITM75-150", 0.50, 0.65, 0.97),
                                                       ("ITM150-300", 0.70, 0.74, 1.16)])
def test_s3_spread_delta_decay(plan, bucket, spread, delta, decay):
    r = plan.loc[(bucket, 15)]
    assert round(r.spread, 2) == spread and round(r.delta, 2) == delta and round(r.decay, 2) == decay


def test_s3_planning_cost_ranges(plan):
    # plan 7.3 done-line: 4.3-4.9 (15 min) and 5.5-6.6 (30 min); per-bucket values from the S3 table
    c15 = plan.xs(15, level="hold").cost_nifty
    c30 = plan.xs(30, level="hold").cost_nifty
    assert c15.between(4.3, 4.95).all() and c30.between(5.5, 6.65).all()
    assert c15.to_dict() == pytest.approx({"ATM": 4.9, "ITM75-150": 4.3, "ITM150-300": 4.5}, abs=0.1)
    assert c30.to_dict() == pytest.approx({"ATM": 6.6, "ITM75-150": 5.5, "ITM150-300": 5.6}, abs=0.1)
