# Gate B — can price history pick trades? Verdict: **FAIL** (8 Dec 2026)

Pass rule (plan 7.4): walk-forward ≥ 24 months; net EV/trade > 0 at c30 = 5.5; ≥ 100 trades; ≥ 60 % months
positive; beats matched random (p < 0.05); top-decile calibration error < 3 points; positive on the sealed holdout.
Default exit for every test: floor-lock-trail 20 / 10 / 10 / 60 min. Snapshot `2026-12-07`.

| Test | Variants | Direction AUC (vs baseline) | Best net/trade | Trades | Verdict |
|---|---|---|---|---|---|
| Baseline (`baseline.md`, S2 features) | 0 (reproduction) | 0.511 / 0.512 | −3.77 | 26–31 | reference |
| H-B1 multi-timeframe features | 2 | 0.514 / 0.514 (+0.004 / +0.002) | −2.79 | 30–33 | FAIL |
| H-B2 VIX features | 2 | 0.519 / 0.526 (+0.004 / +0.001, CI includes 0) | −4.60 | 61–122 | FAIL |
| H-P1 Balu buy pressure at supply | 1 | — (a rule) | −4.36 | 166 | FAIL |

**Tests run: 5 variants of the 20-variant price-only budget. Expected passes by luck at 5 %: 0.25. Passes: 0.**
The sealed holdout (2026-09-01 → 2026-12-07) was not opened for any of them: no candidate passed the
pre-holdout checks. (One unplanned look at movement on sealed days is logged in `data/seal_log.jsonl`;
it touched no direction model.)

What the numbers say, consistent with plan S2/S7: price features move direction AUC by at most +0.004 over a
baseline of 0.511, a tenth of what Gate C will require from new data (+0.03). No price-only model or rule has
net EV above cost; the best top-decile floor rate is ~35 % against the ~49 % the default exit needs after cost.

**Recommendation:** stop spending the price-only budget (15 variants left unused). The remaining direction
question goes to Gate C on recorded flow / OI / IV / depth data (first look ≈ 19 Feb 2027, plan 9). The frozen
baseline (`baseline.md`, `baseline.json`) is the number Gate C must beat.
