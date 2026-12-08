# nifty-lab

Measurement lab for NIFTY options: is there an edge, how big, how sure. It reads market data recorded by
`nifty-platform` (database `nifty_dev`, read-only) and **never places orders**.

- Plan: [`docs/plan/master-report-2026-12-07.md`](docs/plan/master-report-2026-12-07.md) (evidence, gates, work plan)
- Inputs the plan was built from: `docs/inputs/`
- The scripts behind every number in the plan: `research/preview/` (named `master-report-scripts/` in the plan)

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

| Week | Item | State |
|---|---|---|
| W0 | Freeze tag, repo, plan and scripts | done |
| W1 | Depth capture in the platform | done (`main2` c58b456) |
| W1 | Movement forecast + terminal readout (`lab watch`) | next |
| W1 | venv, read-only DB role, snapshot + seal guard, labels, costs | next |
