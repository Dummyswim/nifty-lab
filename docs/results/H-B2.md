# H-B2 — VIX level/change adds direction

Registered 2026-12-07; pass: Direction AUC >= baseline + 0.02. Snapshot `2026-12-07`, commit `6aab090`, run 2026-12-08 IST. **Variants: 2** (LightGBM, logistic). Rows: sessions with VIX (187); test months 2026-03 → 2026-08 (123 sessions), expanding from 2025-11-27; baseline = same model on the 37 features, same rows. Label floor-lock-trail 20/10/10/60; cost 5.5.

| Model | Direction AUC (+VIX) | Baseline (same rows) | Δ | 95 % CI (day-blocked) |
|---|---|---|---|---|
| LightGBM | 0.519 | 0.515 | +0.004 | -0.004 … +0.012 |
| Logistic | 0.526 | 0.525 | +0.001 | -0.011 … +0.013 |

Gate B trade rule on the +VIX model (informative; the registered pass is the AUC lift):

**LightGBM**: trades 61, hit 36.1 %, net/trade -4.60, months + 17 %, matched random -5.16 (p 0.37); top-decile predicted 44.8 % vs realised 34.3 % (error 10.5 pts)

- fail: net > 0
- fail: >= 100 trades
- fail: >= 60 % months +
- fail: beats random p < 0.05
- fail: top-decile calibration < 3 pts
- not run: positive on the sealed holdout (opened only if every check above passes)

**Logistic**: trades 122, hit 32.0 %, net/trade -5.78, months + 17 %, matched random -4.07 (p 0.87); top-decile predicted 50.8 % vs realised 35.9 % (error 14.9 pts)

- fail: net > 0
- PASS: >= 100 trades
- fail: >= 60 % months +
- fail: beats random p < 0.05
- fail: top-decile calibration < 3 pts
- not run: positive on the sealed holdout (opened only if every check above passes)

## Verdict: **FAIL**

Direction AUC lift must be ≥ +0.02 over the same-rows baseline.
