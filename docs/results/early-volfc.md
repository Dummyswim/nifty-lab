# Early-session movement forecast (09:20–09:44) — not switched on (8 Dec 2026)

Why: the main forecast needs 30 one-minute bars, so `lab watch` reads from 09:45; the decision window opens 09:30.
Model (`volfc.Model(kind="early")`): log next-30-min realised variance on today's variance so far scaled to 30
bars, the previous session's last-30-minute variance, |opening gap|, VIX-implied variance, time of day.
Acceptance fixed before fitting: OOS R² ≥ 0.30 on the S4 split (fit first 2/3 of the 187 pre-seal VIX sessions,
test last 1/3). Snapshot `2026-12-07`.

| | Value |
|---|---|
| Rows (sessions) | 4,650 (186) |
| OOS R² | **−0.047** (needs ≥ 0.30) → **off** |
| Correlation forecast vs realised (test) | 0.65 |
| Mean test residual (log variance) | −0.40: over-predicts the level in the test months |
| P(range ≥ 40) by test quintile of the forecast | 34 % / 59 % / 82 % / 88 % / 92 % |

Reading: the ranking is informative, the level is not stable across periods (opening volatility fell in the test
third). Because the live verdict is an absolute probability (SKIP if P(range ≥ 40) < 35 %), a level-biased model
would overstate it. Not used; the readout stays at 09:45. A level-free version (rank within recent sessions) would
be a new pre-declared check, not a re-fit of this one.
