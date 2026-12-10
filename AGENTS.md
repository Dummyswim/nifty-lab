# nifty-lab — agent rules (always loaded)

Research lab for NIFTY options. Plan and gates: `docs/plan/master-report-2026-12-07.md`. Read its sections 6–9
before any work.

## Hard rules
- **No order placement, ever.** No broker write endpoints, no tools that move money.
- **Database is read-only** (`nifty_dev`, via the lab's read-only role). Never write to platform tables.
  The main platform DB `nifty` is a second read-only source (user decision 9 Dec 2026), data tables only
  (`scripts/grant_lab_ro_main.sh`); the seal guard applies to it the same way.
  The platform (`../nifty-platform-dev`, frozen at tag `main2-freeze-2026-12-07`) only takes data-capture fixes.
- **Sealed holdout:** sessions from 2026-09-01 on are not used by any price-only model until the final Gate B test.
  Code must go through the seal guard; never read past it with ad-hoc SQL.
- **Pre-register before testing:** every test has an entry in `hypotheses.yml` (statement, label, pass rule,
  earliest date) before it runs. Results go to `docs/results/` with the number of variants tried.
- **No lookahead:** features at minute t use bars ≤ t; entry at the next bar's open; stop checked first on a bar;
  a bar that opens through a stop fills at its open.
- Never invent prices, costs, lot sizes or expiries: derive from data or label `proxy`.
- Default exit (user decision): minimum +10 option points, no cap — floor +20 NIFTY (ATM) / +15 (ITM 75–150),
  stop −10, lock at the floor then trail 10, max 60 min.
- Secrets live only in `.env` (never read, print or commit). Never commit `data/`.
- Smallest change that meets the item; each item has a test that pins a number from the plan.

## Working
- Python 3.12, venv in `.venv`. Tests: `pytest -q`.
- Commit per item; push to `origin` (GitHub, private) when an item is green.
