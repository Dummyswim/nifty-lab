# H-P1 — Balu high-imbalance bars at a supply zone continue up (meta-audit fix 2)

Registered 2026-12-07; pass: Gate B trade rule. Snapshot `2026-12-07`, commit `6522003`, run 2026-12-08 IST. **Variants: 1** (long after the event). Events: frozen `pine.balu_zone` v1 on 5m, unchanged except `fp_at_zone_only=False`; event = press_buy (effort ≥ 1.3× its 20-bar average, imbalance ≥ 0.50) on a bar located at a supply zone. Pre-seal sessions; decisions 09:30–14:44; default exit floor 20 / stop 10 / trail 10 / 60 min; cost 5.5.

Events in the decision window: **178** on 153 sessions (255 in all hours). Trades after one-at-a-time: **166**.

| | Floor reached | Avg gross pts |
|---|---|---|
| All long decisions (base) | 32.4 % | +0.41 |
| Event decisions | 34.8 % | +0.85 |
| Trades | 35.5 % | +1.14 |
| Time-of-day-matched random (same 30-min slot, random day) — registered | 32.2 % (p 0.22) | +0.33 (p 0.26) |
| Same-day, same-slot random (biased: includes the run-up that triggers the event) | 47.0 % (p 1.00) | +7.95 (p 1.00) |

## Gate B trade rule

Trades 166, net/trade -4.36, months + 27 %, total without the best 3 days -838.

- fail: net > 0
- PASS: >= 100 trades
- fail: >= 60 % months +
- fail: beats time-of-day-matched random p < 0.05
- n/a: top-decile calibration (a rule, no probabilities)
- not run: positive on the sealed holdout

## Verdict: **FAIL**

_Note: Rerun on 2026-12-08 of the same single variant: the first run compared against same-day random minutes, which include the run-up that triggers the event; the registered comparison is time-of-day-matched (same slot, random day). Both are shown. Verdict unchanged (net and months checks fail either way). Ledger: 0 new variants._
