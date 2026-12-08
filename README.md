# nifty-lab

Measurement lab for NIFTY options: is there an edge, how big, how sure. It reads market data recorded by
`nifty-platform` (database `nifty_dev`, read-only) and **never places orders**.

- Plan: [`docs/plan/master-report-2026-12-07.md`](docs/plan/master-report-2026-12-07.md) (evidence, gates, work plan)
- Inputs the plan was built from: `docs/inputs/`
- The scripts behind every number in the plan: `research/preview/`

## How it fits

```
Kite ─► nifty-platform collector (frozen app, tag main2-freeze-2026-12-07) ─► nifty_dev
                                                                               │ read-only
                          ┌────────────────────────────────────────────────────┤
                          ▼                                                    ▼
             offline: snapshot → labels → features            live: every minute → movement forecast
             → walk-forward → gates → docs/results/            → SKIP / OK in the terminal → log
                          └──────────────► nightly scorer ◄────────────────────┘
```

## Status

1-week build, 7–14 Dec 2026 (plan section 8).

| Day | Item | State |
|---|---|---|
| W0 | Freeze tag, repo, plan and scripts; depth capture (`main2` c58b456) | done |
| D1 | venv, `lab_ro` role, snapshot + seal guard, `hypotheses.yml` + ledger, labels | in progress |
| D2 | costs; movement forecast + terminal readout (`lab watch`) | |
| D3 | features, walk-forward | |
| D4 | frozen baseline; readout adds model probabilities and cost; nightly scorer | |
| D5 | registered price-only tests; Gate B verdict | |

## Setup

```
python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev]'
bash scripts/create_lab_ro.sh      # once; asks for the nifty_dev admin password, writes .env
.venv/bin/lab snapshot --asof 2026-12-07
.venv/bin/pytest -q
```
