# H-B1 — Multi-timeframe price features (5m/15m returns, structure) add direction

Registered 2026-12-07; pass: Direction AUC >= 0.54 and Gate B trade rule. Snapshot `2026-12-07`, commit `6aab090`, run 2026-12-08 IST. **Variants: 2** (LightGBM, logistic); price-only budget 20 → see ledger. Label: floor-lock-trail 20/10/10/60 min; cost 5.5; walk-forward 2024-09 → 2026-08 (492 sessions). Expected passes by luck at 5 %: 0.1.

| Model | Direction AUC | Baseline | Δ | 95 % CI (day-blocked) | AUC (hit) | Magnitude AUC |
|---|---|---|---|---|---|---|
| LightGBM | 0.514 | 0.511 | +0.004 | +0.000 … +0.007 | 0.514 | 0.520 |
| Logistic | 0.514 | 0.512 | +0.002 | -0.003 … +0.007 | 0.517 | 0.521 |

## Gate B trade rule

**LightGBM**: trades 30, hit 30.0 %, net/trade -6.75, months + 8 %, matched random -6.03 (p 0.59); top-decile predicted 40.3 % vs realised 35.0 % (error 5.3 pts)

- fail: net > 0
- fail: >= 100 trades
- fail: >= 60 % months +
- fail: beats random p < 0.05
- fail: top-decile calibration < 3 pts
- not run: positive on the sealed holdout (opened only if every check above passes)

**Logistic**: trades 33, hit 33.3 %, net/trade -2.79, months + 38 %, matched random -3.81 (p 0.36); top-decile predicted 39.8 % vs realised 34.4 % (error 5.4 pts)

- fail: net > 0
- fail: >= 100 trades
- fail: >= 60 % months +
- fail: beats random p < 0.05
- fail: top-decile calibration < 3 pts
- not run: positive on the sealed holdout (opened only if every check above passes)

## Verdict: **FAIL**

Direction AUC must reach 0.54 and every Gate B check must pass.
