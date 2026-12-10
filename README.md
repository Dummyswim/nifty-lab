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
| D1 | venv, `lab_ro` role, snapshot + seal guard, `hypotheses.yml` + ledger, labels | done 7 Dec (section 1, S1, S9 reproduced) |
| D2 | costs; movement forecast + terminal readout (`lab watch`) | done 7 Dec (S3, S4 reproduced) |
| D3 | features, walk-forward | done 7 Dec (S2 reproduced) |
| D4 | frozen baseline; readout adds model probabilities and cost; nightly scorer | done 7 Dec (`docs/results/baseline.md`) |
| D5 | registered price-only tests H-B1, H-B2, H-P1; Gate B verdict | done 8 Dec: all FAIL, 5 of 20 variants (`docs/results/gate-B.md`) |
| — | first live session of `lab watch`; first nightly score; depth size | 8 Dec |
| — | futures merged from `nifty_dev` + main `nifty` (26–27 Nov from main: 10 sessions); Gate C interim look at 30 sessions registered (O'Brien–Fleming, α 0.0052 / 0.048) | 9 Dec |

## Setup

```
python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev]'
bash scripts/create_lab_ro.sh      # once; asks for the nifty_dev admin password, writes .env
.venv/bin/lab snapshot --asof 2026-12-07
.venv/bin/lab fit-volfc                       # movement model -> models/volfc.json
.venv/bin/lab validate --baseline             # frozen price-only baseline (~6 min) -> docs/results/
.venv/bin/lab validate --fit-live             # baseline refit on all pre-seal rows for the readout
.venv/bin/pytest -q                           # LAB_SLOW=1 adds the full S2 rerun (~2.5 min)
```

## Every session

```
.venv/bin/lab watch                 # 09:15-15:31, one line per minute (first readout 09:45), logs data/shadow/
.venv/bin/lab view                  # second terminal: the same readout as a page, http://127.0.0.1:8765
.venv/bin/lab score --date YYYY-MM-DD   # after the close -> data/reports/<date>.md
```
