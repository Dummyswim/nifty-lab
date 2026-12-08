# Baseline: price-only walk-forward (the number to beat)

Snapshot `2026-12-07`, commit `b97284a`, run 2026-12-07. Pre-seal sessions only; test months 2024-09 → 2026-08, monthly expanding window. 37 features (`features.FEATS`). Ledger: none — a reproduction of plan S2, 0 new variants. Gate C measures incremental **direction AUC** over these rows.

## T20S10H30 (fixed triple barrier, S2 comparison)

| Model | AUC (hit) | Brier skill | Top-decile hit | Base hit | Direction AUC | Magnitude AUC | corr P(L),P(S) |
|---|---|---|---|---|---|---|---|
| LightGBM | 0.536 | +0.3 % | 34.1 % | 31.5 % | 0.513 | 0.572 | 0.14 |
| Logistic | 0.539 | +0.4 % | 34.5 % | 31.5 % | 0.509 | 0.574 | 0.29 |

Trades (one at a time, enter when EV − cost > 0, blocks 30 min), cost 5.5 NIFTY pts:

| Model | Trades | Hit | Net/trade | Months + | Matched-random net | p |
|---|---|---|---|---|---|---|
| LightGBM | 3 | 0.0 % | -15.50 | 0 % | -5.86 | 1.00 |
| Logistic | 32 | 28.1 % | -7.06 | 0 % | -5.11 | 0.82 |

LightGBM calibration by decile:

| Decile | n | Predicted | Realised | Avg gross pts |
|---|---|---|---|---|
| 1 | 30996 | 21.4 % | 23.4 % | -0.47 |
| 2 | 30996 | 26.6 % | 28.7 % | -0.01 |
| 3 | 30996 | 28.8 % | 30.9 % | +0.13 |
| 4 | 30996 | 30.3 % | 31.6 % | +0.09 |
| 5 | 30996 | 31.5 % | 32.4 % | +0.17 |
| 6 | 30996 | 32.5 % | 32.7 % | +0.20 |
| 7 | 30996 | 33.5 % | 33.2 % | +0.28 |
| 8 | 30996 | 34.6 % | 33.4 % | +0.28 |
| 9 | 30996 | 36.0 % | 34.2 % | +0.47 |
| 10 | 30996 | 38.8 % | 34.1 % | +0.44 |

## FLT20S10H60 (floor-lock-trail, default exit)

| Model | AUC (hit) | Brier skill | Top-decile hit | Base hit | Direction AUC | Magnitude AUC | corr P(L),P(S) |
|---|---|---|---|---|---|---|---|
| LightGBM | 0.512 | -0.3 % | 34.7 % | 33.4 % | 0.511 | 0.521 | -0.62 |
| Logistic | 0.516 | -0.1 % | 34.7 % | 33.4 % | 0.512 | 0.522 | -0.61 |

Trades (one at a time, enter when EV − cost > 0, blocks 60 min), cost 5.5 NIFTY pts:

| Model | Trades | Hit | Net/trade | Months + | Matched-random net | p |
|---|---|---|---|---|---|---|
| LightGBM | 31 | 29.0 % | -6.58 | 17 % | -5.94 | 0.60 |
| Logistic | 26 | 30.8 % | -3.77 | 25 % | -3.11 | 0.53 |

LightGBM calibration by decile:

| Decile | n | Predicted | Realised | Avg gross pts |
|---|---|---|---|---|
| 1 | 30996 | 26.1 % | 30.4 % | -0.07 |
| 2 | 30996 | 29.7 % | 32.4 % | +0.48 |
| 3 | 30996 | 31.2 % | 34.1 % | +0.86 |
| 4 | 30996 | 32.2 % | 33.9 % | +0.83 |
| 5 | 30996 | 33.1 % | 33.5 % | +0.70 |
| 6 | 30996 | 34.0 % | 33.2 % | +0.60 |
| 7 | 30996 | 34.9 % | 33.7 % | +0.76 |
| 8 | 30996 | 35.8 % | 34.6 % | +1.07 |
| 9 | 30996 | 37.2 % | 33.9 % | +0.81 |
| 10 | 30996 | 40.3 % | 34.7 % | +1.06 |
