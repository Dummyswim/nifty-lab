# nifty-lab: complete project brief

**Written:** 2026-12-09 (IST) · **Repo state:** `main` @ `e53f050`, test suite 56 passed / 1 skipped (the skipped
one is the slow full S2 rerun, enabled with `LAB_SLOW=1`). Commit `19a9dca` (Gate C: futures merged from both DBs, an interim
look at 30 sessions registered) landed after this brief was written and is not covered here: read it and
`hypotheses.yml` for Gate C.

This brief is for an agent that cannot see the code. It covers the whole programme, the three repositories, the
objective, the evidence, every calculation and threshold, the modules, the registered hypotheses, the results so
far, the live shadow, the gates and the calendar. §7.4 traces the data path stage by stage (snapshot → seal →
labels → features → walk-forward → ledger → Gate B; live read → forecast → quote → log → nightly score), with every
check that can pass or fail and why. Since 9 Dec the prod DB `nifty` is a second read-only source (data tables only,
`scripts/grant_lab_ro_main.sh`); it fills futures days that `nifty_dev` lacks, and the seal applies to it too. A sibling brief for the data platform is in
`../nifty-platform/PROJECT_BRIEF.md` and `../nifty-platform-dev/PROJECT_BRIEF.md`.

Numbers come from the repo's committed files (`docs/plan/master-report-2026-12-07.md`, `docs/results/*`,
`hypotheses.yml`, `models/*`) and the local `data/` folder (shadow logs and nightly reports, not committed). Where
two sources disagree, the brief says so.

---

## 0. Status at a glance (9 Dec 2026)

| Item | State |
|---|---|
| Objective | Find out whether a NIFTY options buyer can repeatedly make ≥ +10 option points per trade, net of costs, from information available at decision time. Measure first, never trade first |
| Verdict so far | **No edge found.** Gate A (unconditional) failed. Gate B (price history picks trades) **failed on 8 Dec**: 5 of 20 budgeted variants used, 0 passes |
| What works | A **movement forecast** (how much NIFTY moves in the next 30 min) with out-of-sample R² 0.40. It predicts *size*, not *direction*. Used live as a SKIP/OK filter |
| What is being collected | Futures and option ticks with bid/ask/OI (since 26 Nov 2026) and 5-level market depth (since 8 Dec 2026), recorded by the platform collector into `nifty_dev` |
| Next real test | **Gate C ≈ 19 Feb 2027**: do flow / OI / IV / depth add direction? Needs ~60 recorded sessions |
| Live now | `lab watch` prints and logs a readout every minute (09:45–15:30 IST); `scripts/nightly.sh` scores it after the close. Two scored sessions so far (8 and 9 Dec) |
| Money | **None.** No orders are ever placed. Live trading is gated behind Gates B–E and an explicit user decision (Gate F) |

---

## 1. The programme: three repositories, one question

All three live under `~/projects/sunrise/` on one Linux laptop (i7, 32 GB RAM, RTX 4050; nothing here uses the GPU).

| Directory | What it is | Branch / state | Database |
|---|---|---|---|
| `nifty-platform` | The "production" instance of a self-hosted TradingView-like NIFTY research web app (charts, Pine-script ports, backtests, options chain, market-context panel) and its **live Kite data collector** | `main` (= `main2` + one collector crash fix + a storage TODO + the depth change). Web :8080, API :8000, Redis :6379 | `nifty` |
| `nifty-platform-dev` | A second checkout of the **same GitHub repo** on branch `main2`, run as the dev instance. **Its collector is the source of all forward data for the lab** | `main2`, **frozen** at tag `main2-freeze-2026-12-07` (= `c382519`); one allowed data-capture commit on top: `c58b456` (5-level depth). Web :8081, API :8001, Redis :6380 | `nifty_dev` |
| `nifty-lab` (this repo) | The measurement lab: snapshots, labels, costs, features, walk-forward validation, pre-registration ledger, live shadow logger and nightly scorer | `main`, pushed to a private GitHub `origin` | reads `nifty_dev` through a read-only role `lab_ro` |

Data flow:

```
Zerodha Kite (read-only REST + WebSocket)
   └─► platform collector (frozen app) ─► Postgres/TimescaleDB `nifty_dev`
                                              │ read-only role lab_ro
              ┌───────────────────────────────┴──────────────────────────────┐
              ▼                                                              ▼
 offline: lab snapshot → Parquet → labels → features            live: every minute, finalized 1m bars
 → walk-forward → gates → docs/results/ + ledger                 → movement forecast → SKIP/OK + shadow
              └──────────────────────► nightly scorer ◄──────────────────────┘ (data/shadow → data/reports)
```

Why the split: the platform (built 23 Nov – 7 Dec 2026, 184 commits) produced many indicator rules, and **none of
300+ tested rule variants had an edge**. On 7 Dec the user froze it, kept only its collector alive, and started
this lab, whose first job is *measurement, not signals*.

---

## 2. The objective and the user's own constraints

The user trades NIFTY 50 index options (CE/PE, weekly expiries) as a buyer. The original wish (stated in the audit
inputs) was "multiple trades per day of +15 to +20 points". The lab turned that into measurable questions:

1. How often does NIFTY offer such moves at all? (Base rates.)
2. What does a round trip really cost, in premium and in index points? (Measured from recorded quotes.)
3. Can anything known at minute *t* tell **which way** the next move goes? (Walk-forward models, pre-registered.)
4. If so, does it survive real bid/ask, live conditions, and then a 1-lot money test?

**User decisions (binding, recorded in the plan section 10 and in `AGENTS.md`):**

- **Exit (7 Dec): never less than +10 option points, no upper cap.** In NIFTY points this is a **floor of +20 with an
  ATM option** or **+15 with ITM 75–150** (via measured deltas ≈ 0.52 and ≈ 0.65). Implemented as
  *floor-lock-trail*: initial stop −10 NIFTY points; when the favourable excursion reaches the floor the stop jumps
  to the floor; after that it trails 10 points behind the best price; maximum hold 60 minutes.
- **(7 Dec) Measure until Feb 2027, and use the movement forecast now as a NO-TRADE filter on the user's own trades.**
- **(8 Dec) SKIP rule revised** from "forecast in quintiles 1–2 of the last 20 sessions" to an absolute rule:
  **SKIP when forecast P(30-minute range ≥ 40 points) < 35 %** (details in §9.2).
- **(8 Dec) H-B1, H-B2, H-P1 earliest test date moved from 11 Dec to 8 Dec**, before any of them ran.

---

## 3. How the project got here (history)

| Date (2026) | Event |
|---|---|
| 23 Nov – 6 Dec | Platform built chunk by chunk (C00–C23): data core, Kite client and live collector, Pine ports (NVS scalper, Balu zones), backtests, options chain, research pipeline, market-context panel, futures VWAP, flow candles, IV via put-call parity, price-first market state. Every strategy test (NVS, Balu, Balu v3, ladder zones, classic setups, GTI confluence; 300+ versions) failed its pass rule |
| 26 Nov | Option ticks (bid/ask/OI) start being recorded (first forward session) |
| 30 Nov | NIFTY futures 1m bars with volume start in `nifty_dev` |
| 5 Dec | Dev DB backfilled from Kite: NIFTY 50 1m back to 2023-12-04 (739 sessions then) |
| 7 Dec (Mon) | **Indicator audit** replays every rule on the day's data (`docs/inputs/indicator-audit-2026-12-07.md`). An external **auditor** proposes a 6-layer ML system (`auditor.md`); an **audit of the auditor** (`auditor_audit_report.md`) and a **meta-audit** (`meta_audit_architectural_blueprint_for_nifty_options_system.md`) critique it. The **master report** (`docs/plan/master-report-2026-12-07.md`) checks every checkable claim against the data, freezes `main2`, defines this lab, its gates and hypotheses. Depth capture added to the platform (`c58b456`, migration 0011). Lab days D1–D4 built and reproduced the plan's numbers the same day |
| 8 Dec | First live `lab watch` session; first depth session; SKIP rule revised; H-B1, H-B2, H-P1 run: all FAIL → **Gate B FAIL**. Early-session movement forecast evaluated: OOS R² −0.05, not switched on |
| 9 Dec | Second live session; `scripts/nightly.sh` added (score + storage measurement) |

### 3.1 What the four input documents said, and the verdict on each claim

The master report did not take any document at its word. Verdicts: **A** accept, **M** accept with changes,
**R** reject, **T** turn into a test.

| # | Claim (source) | Verdict | Evidence |
|---|---|---|---|
| 1 | Indicators describe the present, not the forward outcome (auditor) | A | Direction AUC 0.513 from 37 price features |
| 2 | Correlated indicators give false confirmation | A | NVS/Balu/regime are all functions of the same 1m close; the model had their ingredients and found no direction |
| 3 | Build a 1m probability engine on price features first (auditor) | R as a trading engine; A as the baseline to beat | Top decile 34 % vs 52 % needed |
| 4 | Base rate first (audit of auditor) | A, done | Gate A: unconditional EV ≈ 0 for every target/stop/hold |
| 5 | Cost 3 pts (auditor) / 6.4 (platform NVS filter) / 2.5 option pts (meta) | M | Measured 4.5–6.5 index pts (friction 1.6–2.2 premium + decay 0.9 per 15 min) |
| 6 | Option spread 1.0–1.5 pts (meta) | R | Median 0.35 ATM, 0.50–0.70 ITM |
| 7 | ITM Δ 0.65–0.78 turns a 22-pt move into +16–19 (meta) | M | 20-pt move in 15 min: ATM +10.0, ITM75–150 +13.3, ITM150–300 +15.1 premium |
| 8 | A primary trigger fires 15–20×/day at ~45 % for +18/−9 (meta) | R | Unconditional +20/−8 hits 27.6 %; nothing tested reached 45 % |
| 9 | Trade when meta-model P ≥ 0.62 (meta) | R | Highest OOS predictions average 0.44 and realise 0.33 |
| 10 | Tick bars, VPIN, 5-level book imbalance (meta) | T | No history; depth recording started; H-F2 |
| 11 | GPU, Numba, sub-millisecond (meta) | R | Decisions are per minute; a full walk-forward runs in ~4 min on CPU |
| 12 | Six layers, ~40 files, six phases (auditor) | R | Lab is ~10 modules |
| 13 | Walk-forward, purging, calibration, NO TRADE as output (auditor) | A | Built into the harness |
| 14 | Isotonic needs thousands of trades → Beta-Binomial (meta) | M | Both: isotonic offline, Beta-Binomial for live monitoring |
| 15 | The 50-day trend filter is "always true" (audit of auditor) | R | Bullish on 56 % of sessions; its value is untested |
| 16 | Volatility compression → expansion breakout | R (tested) | 1,546 events: hit 31.6 % vs 31 % base; fade no better |
| 17 | Time-of-day edge map | M | No slot has direction; movement is U-shaped (useful for *when*) |
| 18 | Expected-move gate | A, strongest finding | Next-30-min movement R² 0.40 |
| 19 | VWAP pullback, ORB retest as new entries | R (already tested) | Platform C19: 0/108 pass on 739 sessions |
| 20 | Balu pressure at a supply zone = breakout continuation (meta) | T | Pre-registered as H-P1 (it failed) |
| 21 | Intraday drift is negative | R | −6 pts/session, t = −0.98 |
| 22 | Decide index vs premium target | A | Label in index points, report premium via measured Δ |
| 23 | Kite has no historical bid/ask; record now | A | Recording since 26 Nov; extended to depth |
| 24 | Show "UNCALIBRATED" until reliability passes | A | Shadow scorer reports calibration per bucket |
| 25 | 4-week roadmap ending in live 1-lot trading (meta) | R | No candidate exists; live gated behind B–E |

### 3.2 How the plan changed under criticism

| Version | Plan | What broke it | Change |
|---|---|---|---|
| v0 | Auditor: six-layer probability engine on 1m features | Core input has direction AUC 0.513 | Measure before building |
| v1 | Base rate → meta-label existing engines → LightGBM | A meta-labeller cannot exceed the information in its features; the full-feature model is its upper bound and reaches 34 % vs 52 % needed | Keep one model as the **baseline to beat**; no meta-labelling on price-only engines |
| v2 | Use the movement forecast as the edge (buy options when big moves are forecast) | Option prices already include expected movement; ATM straddle lost −2.2 premium pts per 30 min; break-even 46-pt move | Forecast becomes a **NO-TRADE gate** and a feature; "buy movement" becomes H-V1 |
| v3 | Wait idle for flow data | Wastes 3 months; a test at 60 sessions without a fixed list will be p-hacked | Build now; **pre-register** hypotheses, pass rules and dates; cap the test budget |
| v4 | Target +15–20 premium per trade | Perfect hindsight ATM averages +15.9 in 30 min; a 20-pt NIFTY move ≈ 10 ATM premium | Label in **NIFTY points**; prefer ITM 75–300 for directional tests |
| v5 | Cost 6.4 or 2.5 | Spread is small but decay dominates and scales with time | One `costs.py`: friction + decay, ÷ Δ, refreshed monthly |
| v6 | Lab + gates + forward data + shadow | Risk of becoming another indicator factory | Ledger caps variants; every result records its test count; holdout used once |
| v7 | Fixed +20/+30 targets | User asked for a +10-premium minimum, no cap. First floor-lock-trail run showed +1.2 pts/trade, but stops filled at their level even when a bar opened through them; corrected to +0.55–0.61 | Floor-lock-trail is the default exit; it improves exits but cannot replace direction |

---

## 4. The data (this bounds every proposal)

All from `nifty_dev`. Snapshot `data/snapshots/2026-12-07/manifest.json` row counts:

| Series | From → to | Sessions | Rows | Usable for |
|---|---|---|---|---|
| NIFTY 50 index 1m OHLC (`kite:NSE:NIFTY 50`; **no volume**, it is an index) | 2023-12-04 → 2026-12-07 | 740 | 277,177 | labels, price features, all historical tests |
| INDIA VIX 1m (`kite:NSE:INDIA VIX`) | 2025-11-27 → 2026-12-07 | 252 | 94,500 | implied-vol feature, movement forecast |
| SENSEX 1m | 2026-05-25 → | 134 | — | little (moves with NIFTY) |
| Official closes (`session_closes`) | 2025-10-29 → | 274 | 822 | gap / previous close |
| NIFTY futures 1m with volume | 2026-11-30 → | 6 | 3,000 | forward only |
| NIFTY options 1m (89 CE + 89 PE contracts traded) | 2026-11-26 → | 8 | 185,267 | forward only |
| Per-minute option/futures quote stats from ticks (`quotes_1m`) | 2026-11-26 → | 8 | 192,951 | spreads, costs, premium response |
| 5-level market depth (`tick_depth`) | 2026-12-08 → | 0 in the snapshot; ~3.3 M rows/session since | — | H-F2 |

Facts that shape everything:

- **No historical volume, order flow, OI, IV or bid/ask before 26 Nov 2026.** Every historical test can only use
  NIFTY price (+ VIX for one year). Flow ideas are *forward* studies whose first honest test date is set by how many
  sessions have been recorded.
- **Kite does not serve minute history for expired contracts.** The option sample only grows by recording.
- **Sealed holdout:** sessions **from 2026-09-01 onwards** are not used by any price-only model until the final
  Gate B test. Pre-seal: **674 full sessions** (≥ 360 bars). Sep–Dec 2026 ≈ 66 sessions sealed.
- Weekly expiry weekday is approximated as Thursday before 1 Sep 2025 and Tuesday after, without holiday shifts.
- Lot size comes from the instruments table: **65** for NIFTY in Dec 2026.
- The DB session time zone is US Pacific; every lab query casts to `Asia/Kolkata` explicitly. The lab runs on IST
  everywhere (`data.ist_now()`), whatever the machine clock says.

---

## 5. Conventions and calculations (exact)

### 5.1 Decision clock and fills (no lookahead)

- Decisions at the **close of 1m bar t**, for bars starting **09:30 … 14:44 IST** (`mins` 15…329, where `mins` =
  minutes after 09:15). Entry at the **open of bar t+1**.
- Features at minute t use bars ≤ t only. Daily context is shifted one session. The opening range (09:15–09:29) is
  used only from 09:30.
- On every bar the **stop is checked first** (against the bar's adverse extreme). A bar that **opens through the
  stop fills at its open**. Then the favourable extreme updates target / MFE. A new trailing stop applies from the
  next bar. Trades still open at the horizon or the session's last bar exit at that bar's close.
- Full sessions only (≥ 360 one-minute bars).

### 5.2 Labels (`src/lab/labels.py`), in NIFTY index points

- **Triple barrier** `T/S/H` (comparison only): target +T, stop −S, horizon H minutes. Outcome 1 = target first,
  −1 = stop first (pnl = min(−S, open-through)), 0 = timeout (pnl = close-to-entry).
- **Floor-lock-trail** (default exit) `A/S/D/H` = floor / stop / trail / horizon. Modes:
  - `lock` (default): initial stop −S; once MFE ≥ A the stop becomes `max(A, MFE − D)`, i.e. jumps to the floor and
    then trails D behind the best price.
  - `trail`: after reaching A, stop = `max(stop, MFE − D)` (can give back below A).
  - `fixed`: exit at +A.
  - Classification for models: class 1 = floor reached; −1 = not reached and pnl ≤ −S; 0 = other (timeout).
- Default: **FLT 20/10/10/60** (ATM floor). ITM variant: floor 15.
- Both sides are labelled for every decision minute.

### 5.3 Cost model (`src/lab/costs.py`, plan S3)

```
cost_premium = median spread + statutory charges + slippage (0.25) + decay
cost_nifty   = cost_premium / delta
```
- Spread, premium, delta and decay are measured per **moneyness bucket** (OTM>300 … ATM ±25 … ITM>300; bucket
  edges −300, −150, −75, −25, 25, 75, 150, 300 points; moneyness = spot − strike for CE, strike − spot for PE),
  nearest weekly expiry, non-expiry days, minutes 09:20–15:25.
- Premium response over k minutes is fitted per bucket as `Δmid = drift + delta·x + gamma2·x²`, where x is the
  favourable spot change; **decay = −drift** (it includes IV drift in the sample window, so it is an upper bound).
- Charges per round trip (Zerodha-style F&O, Dec 2026): brokerage ₹20 per order (×2), STT 0.1 % of sell premium,
  NSE transaction 0.03503 % both legs, SEBI ₹10 per crore both legs, stamp 0.003 % on buy, GST 18 % on
  (brokerage + transaction + SEBI). Futures: STT 0.02 % sell, transaction 0.00173 %, stamp 0.002 %.
- Measured (8 recorded sessions, nearest weekly, non-expiry days):

| Strike bucket | Median spread | Premium | Δ (15 min) | Premium on a +20-pt move (15 min) | Decay at flat spot / 15 min |
|---|---|---|---|---|---|
| OTM 75–150 | 0.25 | 110 | 0.40 | +7.1 | −0.86 |
| ATM ±25 | 0.35 | 160 | 0.52 | +10.0 | −0.92 |
| ITM 75–150 | 0.50 | 221 | 0.65 | +13.3 | −0.97 |
| ITM 150–300 | 0.70 | 290 | 0.74 | +15.1 | −1.16 |

  Expiry day: ATM premium ~52, spread 0.15, decay −2.5 per 15 min, deltas 0.5–0.98.
- Charges: **0.91–1.19 premium pts per unit at 1 lot** for premiums 100–250; 0.33–0.61 at 5 lots (brokerage is per
  order). NIFTY futures: **7.5 index pts at 1 lot**, 6.9 at 5 lots.
- Planning cost in NIFTY points:

| Hold | ATM | ITM 75–150 | ITM 150–300 |
|---|---|---|---|
| 15 min | 4.9 | 4.3 | 4.5 |
| 30 min | 6.6 | 5.5 | 5.6 |

- **The lab uses c15 = 4.5 and c30 = 5.5 NIFTY points at 1 lot.** All Gate B tests used 5.5. To be refreshed from
  20 recorded sessions (~23 Dec 2026), then monthly.

### 5.4 Features (`src/lab/features.py`)

**Baseline set `FEATS` (37):** `mins, r1, r3, r5, r15, r30, r60` (close minus close k bars back, within the day;
falls back to close − day open), `vol15, vol60` (std of 1m changes), `rng5` (mean bar range, 5 bars),
`vol_ratio` (vol15/vol60), `tod_vol_rel` (vol15 vs the median of the same minute over the prior 20 sessions),
`dist_twap` (close − session TWAP of hlc3), `dist_twap_v` (÷ vol15·√15), `twap_slope15`, `ema_gap` (EMA9 − EMA21,
within-day), `ema_gap_slope` (3 bars), `rsi14`, `er30` (efficiency ratio: |30-bar move| / path length),
`cross20` (TWAP crossings in 20 bars), `or_w` (opening-range width / ADR20), `or_pos` (position in the opening
range), `d_to_hi, d_to_lo` (distance to day high/low), `range_used` (day range / ADR20), `d_pdh, d_pdl, d_pdc`
(distance to previous day high/low/close), `bar_pos` (close position within the bar), `dow`, `expiry_day`, `gap`,
`pd_rng_rel`, `pd_ret`, `trend5d`, `adr20`, `day_move`.

**H-B1 multi-timeframe set `MTF` (10):** `r45, r120`; `ema_gap_5m` (EMA 45 − 105 on the continuous 1m series),
`ema_gap_15m` (EMA 135 − 315); `rsi_5m` (RSI 70), `rsi_15m` (RSI 210); `d_hi15_v`, `d_lo60_v` (distance to rolling
15/60-bar high/low in 15-min-vol units); `pos60` (position in the 60-bar range); `hh_ll_60` (new 15-bar highs minus
new lows over 60 bars).

**H-B2 VIX set `VIXF` (6):** `vix`, `vix_ch5, vix_ch15, vix_ch60`, `vix_ch_day` (since the session's first VIX bar),
`vix_z20` (level z-score vs the prior 20 sessions' closes).

A truncation test pins point-in-time correctness: features at minute t are identical when computed on data cut at t.

### 5.5 Walk-forward harness (`src/lab/validate.py`)

- **Monthly expanding window**, day-blocked: train on every month before the test month, test on the month. Labels
  end inside their own session, so the session boundary is the purge (≥ horizon).
- Training uses **every second minute** (adjacent labels share most of their path).
- Test months for the baseline: **2024-09 → 2026-08** (24 months, ~490 sessions).
- Models, one per side, 3-class (stop / timeout / hit):
  - LightGBM: 200 trees, learning rate 0.03, max depth 3, 7 leaves, ≥ 500 rows per leaf, subsample 0.7,
    colsample 0.7, L2 λ 5.
  - L2 logistic regression, C = 0.05, standardised, NaN → 0.
- EV per side: `barrier` mode `p_hit·T − p_stop·S + p_tmo·mean timeout pnl`; `means` mode (FLT labels) uses each
  class's mean training pnl.
- **Trade simulation:** per day, one position at a time; at each minute take the better side if EV − cost > 0; the
  position blocks the full horizon.
- **Metrics:**
  - AUC (hit); **Brier skill** = 1 − Brier / Brier of the training base rate.
  - Decile calibration (predicted vs realised hit, average gross pnl).
  - **Direction AUC** = AUC of (P_long − P_short) for "long won" among minutes where **exactly one side** reached its
    target/floor. **Magnitude AUC** = AUC of (P_long + P_short) for "either side won". Correlation of P_long and
    P_short. This split is the lab's key diagnostic: high hit-AUC with direction AUC ≈ 0.51 means the model only
    learned "a big move is coming".
  - **Matched random:** same number of trades per (day, 30-min slot), random minute and side from the same pool,
    1,000 draws; p = share of draws with mean net ≥ the real mean.
  - Monthly P&L, months positive, total without the best 3 days.
- **Direction lift CI** (`hyp.direction_diff_ci`): new minus base direction AUC on identical rows, day-blocked
  bootstrap, 1,000 resamples, seed 7, 95 % percentile interval.

### 5.6 Movement forecast (`src/lab/volfc.py`, plan S4)

```
log(RV_next30) = b0 + b1·log(RV_past30) + b2·log(IV30) + b3·tod_mean(30-min bucket)
RV  = sum of squared 1m close changes over 30 bars
IV30 = (close · VIX/100)² / (252·375) · 30        (VIX-implied variance for 30 one-minute bars)
```
- Rows: decisions 09:30–15:00 with positive past and future variance, sessions with VIX.
- S4 check split: fit on the first 2/3 of sessions, test on the last 1/3: **OOS R² 0.401** (acceptance ≥ 0.35).
- Live model `models/volfc.json` fitted on all **187 pre-seal VIX sessions (2025-11-27 … 2026-08-31)**:
  coefficients b0 −5.303, b1 0.514, b2 0.581, b3 0.558; time-of-day means by bucket (e.g. 09:30 → 7.21,
  11:30 → 6.68, 14:30 → 7.33 in log variance).
- The model stores 20 forecast bins (quantile edges of its training predictions) with, per bin, the median realised
  30-min range and P(range ≥ 20 / 30 / 40). A forecast is read through these bins.
- Quintile results on the S4 test third:

| Forecast quintile | Median 30-min range | Mean abs 30-min move | P(range ≥ 40) |
|---|---|---|---|
| 1 (quietest) | 27.5 | 15.2 | 19 % |
| 2 | — | — | 31 % |
| 3 | 36.3 | 19.8 | 40 % |
| 5 (busiest) | 55.2 | 31.1 | 76 % |

---

## 6. Evidence (plan sections S1–S9; all pre-seal, before cost unless stated)

### S1 Base rates (674 sessions, every minute 09:30–14:44, both sides)

| Target / stop / hold | Target first | Stop first | Timeout | Random-walk target-first | Avg gross pts |
|---|---|---|---|---|---|
| +15 / −10 / 15 min | 34.9 % | 54.1 % | 11.0 % | 40.0 % | +0.07 |
| +20 / −10 / 30 min | **31.2 %** | 63.5 % | 5.3 % | 33.3 % | +0.12 |
| +30 / −15 / 30 min | 24.6 % | 56.4 % | 19.1 % | 33.3 % | +0.09 |
| +40 / −20 / 60 min | 25.4 % | 58.0 % | 16.6 % | 33.3 % | −0.05 |

All 120 target/stop/hold combinations are within ±0.4 points of zero before cost: **Gate A fails**. The moves exist:
median per session **53.5 swings ≥ 15 pts, 34 ≥ 20, 17 ≥ 30, 10 ≥ 40** (zig-zag legs on 1m high/low); median session
range 201 pts (10th–90th: 115–372). The problem is knowing which swing comes next.

Break-even arithmetic: a +20/−10 trade with 5.5 cost needs ≈ 52 % hit; the base is 31 %.

### S2 Walk-forward models, price features only (37 features, test Sep 2024 → Aug 2026)

| Label | AUC hit (LGBM / logit) | Brier skill | Top-decile hit | Base | Hit needed after cost | Net per trade at cost 4 |
|---|---|---|---|---|---|---|
| +20/−10/30 | 0.536 / 0.539 | +0.3 % | 34.1–34.5 % | 31.2 % | 51.7 % (c 5.5) | −3.5 (51 trades) |
| +30/−15/30 | 0.602 / 0.605 | +2.4 % | 33.4 % | 24.6 % | 45.6 % (c 5.5) | −4.0 (367 trades) |
| +15/−10/15 | 0.562 / 0.564 | +1.2 % | 40.6 % | 34.9 % | 58.0 % (c 4.5) | −3.5 (38 trades) |

| Label | Direction AUC | Magnitude AUC | corr P(L), P(S) |
|---|---|---|---|
| +20/−10/30 | **0.513** / 0.509 | 0.572 / 0.574 | 0.14 / 0.29 |
| +30/−15/30 | **0.513** / 0.505 | 0.662 / 0.661 | 0.69 / 0.77 |
| +15/−10/15 | **0.510** / 0.509 | 0.643 / 0.643 | 0.60 / 0.71 |

Price history predicts **how much**, not **which way**. Every directional gain found was a disguised volatility forecast.

### S3 Costs — see §5.3.

### S4 Movement is predictable — see §5.6. Also: 30-min median range by time of day: 09:30 → 60 pts, 11:30–12:30 →
42–43, 14:30 → 59 (U-shape). At 10:00 the rest-of-day *range* correlates 0.41 with a morning forecast; rest-of-day
*direction* correlates 0.02. Whether options are cheap relative to realised movement cannot be settled from VIX (the
answer flips with the overnight-variance convention: 0.34 vs ~1.3); it needs recorded option IVs (H-V1).

### S5 Specific audit ideas

| Idea | Result |
|---|---|
| Compression → expansion breakout (≤ 3/day) | 1,546 events / 594 days: hit 31.6 % (base 31 %); up +0.8, down −0.4 gross; fading no better |
| 50-day trend filter (platform pop-up A2) | Bullish on 56 % of sessions: it does filter; its value is untested |
| Intraday drift | −6 pts/session, t −0.98: not significant |
| Best 30-min slot, either side | Max avg gross +0.9 pts (14:00 short); within noise for 22 slot × side cells |

### S6 Buying movement and perfect foresight (8 recorded sessions, ask in / bid out, 30-min hold)

- ATM straddle, non-expiry days: **−2.2 premium pts per 30 min**; break-even needs a **46-pt** move in 30 min,
  reached in 24 % of windows. Expiry day: −0.4. Standard deviation of a non-overlapping 30-min straddle P&L ≈ 8.2.
- **Perfect-direction ATM leg (hindsight)**: **+15.9 premium pts** on average (expiry day +21.3); by slot from +7.0
  (13:30) to +25.8 (14:30). So "+15–20 premium per *average* trade" requires near-perfect foresight.
- Eight sessions in one high-VIX stretch is a cost calibration, not a strategy result; it does not use up any test budget.

### S7 Is there a pocket where it works? (+20/−10/30)

| Slice | AUC (hit) | Top-decile hit | Base |
|---|---|---|---|
| Lowest-vol fifth | 0.558 | 33.0 % | 27.6 % |
| Highest-vol fifth | 0.509 | 34.4 % | 33.6 % |
| 09:30–10:30 | 0.513 | 34.1 % | 33.7 % |
| 13:30–14:45 | 0.540 | 34.6 % | 31.3 % |
| Top 0.5 % of all predictions | — | 33.0 % (predicted 44.3 %) | 31.2 % |

No pocket. The most confident predictions are the worst calibrated.

### S8 Direction vs magnitude split — in S2's second table.

### S9 "At least +10 option points, no cap" exits (674 sessions, both sides, before cost)

| Floor / stop / trail / max hold | Exit | Floor reached | Avg winner | 90th-pct winner | Biggest | Avg gross | Avg minutes |
|---|---|---|---|---|---|---|---|
| 20/10/10/60 | fixed | 34.0 %* | 19.7 | 20 | 20 | +0.12 | 9.2 |
| 20/10/10/60 | **lock** | **33.3 %** | 21.4 | 30.8 | 252 | **+0.67** | 9.7 |
| 20/10/10/60 | trail | 33.3 % | 21.5 | 37.5 | 252 | +0.70 | 10.4 |
| 15/10/10/60 | fixed | 40.3 %* | 15.0 | 15 | 15 | +0.07 | 7.2 |
| 15/10/10/60 | **lock** | 40.1 % | 16.6 | 25.4 | 252 | **+0.67** | 7.9 |
| 30/15/15/60 | fixed | 35.2 %* | 27.3 | 30 | 30 | +0.07 | 17.5 |
| 30/15/15/60 | lock | 30.3 % | 29.0 | 39.4 | 248 | +0.65 | 18.1 |

*For *fixed* rows the column is the share closing above zero; the share reaching floor 20 is 33.3 %.

Lock minus fixed per trading day: **+0.55** (floor 20), **+0.61** (floor 15), **+0.58** (floor 30) NIFTY pts per trade;
better on 74 / 78 / 62 % of days; positive in every year 2023–2026; +0.50 to +0.56 after removing the 10 best days.
A 120-min hold or a 15-pt trail adds nothing. *Lock* is preferred to *trail* because it enforces the minimum.
The improvement is ~10× smaller than the cost per trade, so direction remains the missing piece.

What the default exit needs after cost: ATM floor 20 → winners +21.4, losers ≈ −10, cost ≈ 5.5 → **≈ 49 % of trades
must reach the floor** (base 33 %). ITM floor 15 → winners +16.6, cost ≈ 5 → **≈ 56 %** (base 40 %).

---

## 7. The lab: layout, modules, commands

Python 3.12 (`.venv`), dependencies numpy, pandas, pyarrow, scikit-learn, lightgbm, psycopg[binary], pyyaml,
scipy; pytest for dev. No Docker, no GPU, no message bus. Entry point `lab = lab.cli:main`.

```
nifty-lab/
  AGENTS.md / CLAUDE.md     agent rules (CLAUDE.md just includes AGENTS.md)
  README.md                 setup, status table, daily commands
  hypotheses.yml            pre-registration (budgets + 9 hypotheses)
  pyproject.toml
  docs/plan/master-report-2026-12-07.md   the plan: evidence, verdicts, gates, work plan, hypotheses
  docs/inputs/              the 4 input documents (indicator audit, auditor, audit of auditor, meta-audit)
  docs/results/             baseline.md/.json, H-B1.md, H-B2.md, H-P1.md, gate-B.md, early-volfc.md, ledger.jsonl
  models/                   volfc.json (movement model); dir_FLT20S10H60.json + _long.txt/_short.txt (LightGBM boosters)
  research/preview/         the scripts that produced every plan number (common, extract, features, s1…s9)
  research/hp1/balu_events.py   H-P1 event extraction, run with the PLATFORM venv (imports frozen engine code)
  scripts/create_lab_ro.sh  creates the read-only DB role and writes LAB_DB_URL to .env (user runs it; asks admin pw)
  scripts/nightly.sh        after the close: score today's watch log, measure ticks/tick_depth storage
  src/lab/                  cli, data, labels, features, costs, volfc, validate, hyp, ledger, watch, score
  tests/                    one test file per module, each pinning a plan number
  data/ (gitignored)        snapshots/, shadow/, scored/, reports/, results/, seal_log.jsonl
```

### 7.1 Modules

| Module | Does | Pinned by (tests) |
|---|---|---|
| `data.py` | Snapshot export of `nifty_dev` to Parquet (`nifty`, `vix`, `fut`, `opt_bars`, `quotes_1m`, `closes`, `instruments` + `manifest.json` with git commit and row counts; tick_depth row count). Reads the newest revision per bar (`distinct on … order by revision desc`). **Seal guard** in `load()`: tables `nifty` and `vix` drop rows ≥ 2026-09-01 unless `final=True` with a reason, which appends to `data/seal_log.jsonl`; `forward=True` returns only ≥ 2026-11-26 (option-quote work, never price-only models). `live_bars()` reads finalized bars of the last N days for the live readout only (never snapshotted or used to fit). `db_url()` reads `LAB_DB_URL` from env or `.env` and never prints it. IST helpers | Section-1 row counts; 674 pre-seal full sessions; seal guard drops sealed sessions and logs final reads; forward tables not sealed |
| `labels.py` | Triple barrier and floor-lock-trail labellers (§5.2) | stop-first on a bar touching both; open-through fills at open; short side; lock books the floor after reversal; trails 10; new stop from next bar; timeout at close; S1 31.2 / 63.5 / 5.3 %; S9 table |
| `features.py` | `build()` (37), `add_mtf()` (10), `add_vix()` (6) | 37 features; truncation tests for all groups |
| `costs.py` | Charges, lot size from data, quotes by bucket, premium response fit, planning costs | charges per S3; lot 65; S3 spreads/deltas/decay; planning cost ranges 4.3–4.9 / 5.5–6.6 |
| `volfc.py` | Movement model, bins, quintile edges, `verdict` (relative, 7 Dec) and `verdict_abs` (P40 < 35 %, 8 Dec); an `early` model kind (09:20–09:44) that failed and is off | 187 sessions and R² ≥ 0.35; quintiles; no lookahead; readout row |
| `validate.py` | Walk-forward, skill, deciles, direction split, simulate, trade report, matched random, `run_baseline()`, `fit_live()`, `LiveDirection` (shadow P(long)/P(short)/EV from the frozen baseline) | direction split on perfect/null data; one position at a time; matched random p; S2 reproduction (slow) |
| `hyp.py` | Registered Gate B runs: `run_hb1`, `run_hb2`, `run_hp1`; `gate_b()` checks; writes `docs/results/<id>.md` and a ledger line | direction CI detects lift and null |
| `ledger.py` | `require(id, variants)` refuses unregistered ids, tests before `earliest_test`, and variants past the budget; `record()` appends to `docs/results/ledger.jsonl` | registry has all section-9 ids; refusals; price-only budget 20 across ids |
| `watch.py` | Live readout loop (§9.1) | (via volfc tests) |
| `score.py` | Nightly scorer (§9.3) | refuses holdout day; Beta-Binomial; replayed outcomes equal research labels; scorecard renders |

### 7.2 Commands

```
python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev]'
bash scripts/create_lab_ro.sh            # once (user runs it; asks the nifty_dev admin password; writes .env, mode 600)
.venv/bin/lab snapshot --asof 2026-12-07 # Parquet snapshot of everything up to that IST date
.venv/bin/lab fit-volfc                  # prints the S4 2/3-split R², then fits on all pre-seal VIX sessions -> models/volfc.json
.venv/bin/lab validate --baseline        # frozen price-only baseline (~6 min) -> docs/results/baseline.md/.json, data/results/*.parquet
.venv/bin/lab validate --fit-live        # baseline LightGBM refit on all pre-seal rows -> models/dir_FLT20S10H60.*
.venv/bin/lab watch [--once]             # live readout 09:15–15:31 IST, first line at 09:45; logs data/shadow/<date>.jsonl
.venv/bin/lab score --date YYYY-MM-DD    # after the close -> data/scored/<date>.parquet, data/reports/<date>.md
bash scripts/nightly.sh [YYYY-MM-DD]     # score + storage sizes -> data/reports/nightly-<date>.log
.venv/bin/pytest -q                      # LAB_SLOW=1 adds the full S2 rerun (~2.5 min)
```
Hypothesis runs are not CLI commands; they are called as `lab.hyp.run_hb1()` etc. and always pass through the ledger.

### 7.3 The `lab_ro` role

`LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT`, `default_transaction_read_only = on`,
`statement_timeout = 15min`, `SELECT` only on `bars, instruments, instrument_masters, session_closes, calendar_days,
ticks, tick_depth, collector_status` (no token, prefs or app tables). Connection string in `.env` as `LAB_DB_URL`.

### 7.4 The lab's data path, stage by stage, with every check that can pass or fail

Data enters the lab only from the platform's database, read-only. This subsection traces each stage: what it reads,
what it writes, and the check that stops it.

**Research path (offline, reproducible)**

1. **Recorded upstream.** The platform-dev collector records ticks and depth into `nifty_dev`, and builds and stores
   1m bars there (platform brief §18.1). The lab never connects to Kite.
2. **Snapshot (`lab snapshot --asof YYYY-MM-DD`, `data.snapshot`).** Opens a `read_only` psycopg connection as role
   `lab_ro` and runs these queries:

   | Output | Query |
   |---|---|
   | `nifty`, `vix` | NIFTY 50 and INDIA VIX 1m bars, `distinct on (bar_start_utc) … order by revision desc`, so only the **latest revision** (EOD/morning reconciled) of each minute is kept. The time is cast to IST (`at time zone 'Asia/Kolkata'`) |
   | `fut`, `opt_bars` | The same for NIFTY futures and every CE/PE contract (joined to `instruments`) |
   | `fut_ticks` | Futures ticks |
   | `quotes_1m` | Option and futures ticks grouped per minute: count, mean and median spread, mid, LTP, mean bid/ask qty. Only rows with `bid > 0 and ask > 0 and ask ≥ bid` are kept, so crossed or empty quotes are dropped |
   | `closes` | `session_closes` up to `asof` |
   | `instruments` | NIFTY CE/PE/FUT with expiry, strike, lot size |

   Every query stops before the day after `asof`, in IST. The depth table is only counted.

   Futures fill-in: the futures tables are also read from the prod DB `nifty` (user decision 9 Dec), and `fill_days`
   adds prod rows **only on IST days that `nifty_dev` lacks**. Sources are never mixed within a day, because their
   tick sampling differs. The manifest records which source supplied each day.

   Output: `data/snapshots/<asof>/*.parquet` + `manifest.json` (git commit, rows, sessions, first/last day per table,
   traded CE/PE counts, depth rows). Decimal columns are cast to float.
3. **Load and seal (`data.load`).** Tables `nifty` and `vix` are **sealed**: rows from 2026-09-01 on are cut away.
   - `forward=True` returns only rows from 2026-11-26 on (the first recorded option session). Option-quote work uses
     this; price-only models never do.
   - `final=True` (Gate B only) lifts the seal but **fails without a `why`**, and every use is written to
     `data/seal_log.jsonl`.

   Ad-hoc SQL past the seal is forbidden by `AGENTS.md`.
4. **Session columns (`with_session_cols`).** Adds `day` and `mins` (0 = the 09:15 bar). `sessions()` keeps only full
   days (≥ 360 bars), so half days and holidays with gaps are dropped.
5. **Labels (`labels.py`, §5.2).** For every decision minute (09:30–14:44, both sides) the label simulates entry at
   the **next bar's open** and the floor-lock-trail exit: floor +20, stop −10, lock then trail 10, 60 min. The stop
   is checked first within a bar, and a bar that opens through the stop fills at its open. `reached` / `pnl` per side.
6. **Features (`features.py`, §5.4).** Built only from bars ≤ t, then the walk-forward harness (`validate.py`, §5.5):
   train on the past, test the next month, roll forward. Outputs per-minute probabilities, direction AUC vs
   magnitude AUC, and a simulated trade list after the cost model (§5.3).
7. **Pre-registration gate (`ledger.require`).** Runs before any test and **refuses** (raises `NotRegistered`) when:
   - the id is not in `hypotheses.yml`;
   - it has no `earliest_test` (it runs only once a candidate exists);
   - today is before `earliest_test`;
   - the variants used so far + those asked would exceed the budget. For the `price_only` budget the count covers
     all dates; for the others it covers today.

   `ledger.record` appends the result line (id, date, variants, result file, verdict, snapshot, git) to the ledger.
   The result goes to `docs/results/` with the number of variants tried.
8. **Gate B check (`hyp.gate_b`).** A candidate passes only if **all five** hold on the walk-forward test months:
   1. net per trade > 0 after cost;
   2. ≥ 100 trades;
   3. ≥ 60 % of months positive;
   4. it beats matched random entries with p < 0.05;
   5. top-decile calibration error < 3 points (|predicted − actual hit rate| × 100).

   Direction improvement over the frozen baseline is reported as an AUC difference with a 1,000-sample day-block
   bootstrap CI. H-B1, H-B2 and H-P1 all failed at least one check (§11), so Gate B = FAIL.

**Live shadow path (every minute, read-only, never trades)**

1. **Read (`data.live_bars`).** Finalized NIFTY and VIX 1m bars from the last 40 calendar days, straight from
   `nifty_dev`, latest revision. These rows are for the readout only: never snapshotted, never used to fit or test.
2. **Features (`volfc.frame`).** Inner-join NIFTY with VIX on the minute and compute:
   - past 30-minute realised variance `pv` (sum of squared 1m changes over K = 30);
   - a VIX-implied variance;
   - a 30-minute time-of-day bucket;
   - early-session inputs.

   `full_only=False` keeps today's partial session. The first readout is at 09:45, when 30 changes exist.
3. **Forecast (`watch.readout`).**
   - The frozen model `models/volfc.json` predicts log variance for the last bar. From that it gives the expected
     30-min range and P(range ≥ 20/30/40).
   - Quintile edges come from the previous 20 sessions, for reference only.
   - **Verdict:** `SKIP` if P(range ≥ 40) < 0.35, else `OK`. 0.35 sits between S4 quintile 2 (31 %) and 3 (40 %). It
     replaced the relative-quintile verdict on 8 Dec (§9.2).
   - `in_window` = 15 ≤ mins ≤ 329 (09:30–14:44).
4. **Direction (shown, not used).** The frozen baseline's P(floor) and EV per side, versus the cost. AUC 0.51, so
   there is no edge.
5. **Option quote (`watch.itm_quotes`).** Nearest weekly expiry; the CE/PE 75–150 points in the money nearest 112.5;
   the latest tick in the last 3 minutes with `bid > 0` and `ask ≥ bid`. If no quote passes, the column is left out.
6. **No-trade reason**, first match:
   1. "outside 09:30-14:44";
   2. "movement filter SKIP";
   3. "EV below cost" (max EV ≤ cost);
   4. otherwise "none (shadow only: the price-only model has no proven edge)".
7. **Log.** One JSON line per new minute to `data/shadow/<date>.jsonl`, with the reference edges, the reference days
   and the model id. Then it sleeps until ~2 s after the next minute closes, and stops after 15:31.
8. **Nightly score (`lab score`, `scripts/nightly.sh`).**
   - **Refuses** any day ≤ 2026-12-07 (inside the holdout).
   - Otherwise it rebuilds the realised 30-min range and move and the floor-lock-trail outcome per side for each
     logged minute.
   - **Movement-filter pass rule** (after 20 sessions): P(range ≥ 40) in OK minutes ≥ 2× that in SKIP minutes. Shown
     with beta-binomial intervals.
   - Also measures tick and depth storage.

---

## 8. Gates (nothing moves on without passing)

| Gate | Question | Pass rule | Status |
|---|---|---|---|
| **A** Base rate | Unconditional edge? | Any T/S/H with gross EV > cost | **Failed** (S1): all within ±0.4 pts |
| **B** Price-only conditional | Can price history pick trades? | Walk-forward ≥ 24 months; net EV/trade > 0 at c15/c30; ≥ 100 trades; ≥ 60 % months positive; beats matched random p < 0.05; top-decile calibration error < 3 points; then positive on the sealed holdout (opened only if all others pass) | **Failed 8 Dec**: H-B1, H-B2, H-P1 all fail; 5 of 20 variants; budget not spent further |
| **C** New information | Do flow / OI / IV / depth add direction? | Incremental **direction AUC ≥ +0.03** over the frozen baseline, day-blocked bootstrap 95 % CI excludes 0; then Gate B's trade rule on premium labels | Earliest **≈ 19 Feb 2027** (60 sessions from 26 Nov if every session is recorded). If the CI straddles the bar, extend to ~120 sessions (~Jun 2027); never add variants. Depth: 60 sessions after 8 Dec (registered 2027-04-01) |
| **D** Premium reality | Survives real quotes? | Same trades re-labelled ask-in / bid-out from recorded quotes: net > 0 with t ≥ 2 (≈ 340 trades for a +1.5-pt edge) | After C; ≈ 110 recorded sessions (~Jun 2027) |
| **E** Shadow | Live matches backtest? | ≥ 30 shadow sessions; realised hit rate inside the backtest's 95 % CI; net per trade within 1 SE | After D |
| **F** Money | Trade 1 lot? | The user's decision; daily loss cap = 2 stop-outs and a kill switch | After E |

**Sample-size reasoning.** A 30-min straddle P&L has SD ≈ 8.2 premium pts; showing +1.5 at t = 2 needs
(2 × 8.2 / 1.5)² ≈ 120 windows; the top forecast quintile supplies ≈ 2 per session → ≈ 60 sessions. A directional
+20/−10/30 trade has SD ≈ 13.8 NIFTY pts; a +1.5 net edge needs (2 × 13.8 / 1.5)² ≈ 340 trades ≈ 110 sessions at
3 trades/day. Feature (AUC) tests use every minute and resolve earlier; +0.03 is about the smallest lift 60 sessions
can separate from noise.

---

## 9. Live shadow

### 9.1 `lab watch` (every minute, read-only)

- Loads `models/volfc.json` and, if present, the frozen direction model (`models/dir_FLT20S10H60.*`).
- Every ~minute reads finalized 1m bars of NIFTY and INDIA VIX (last 40 days) from `nifty_dev`, builds the movement
  features, and for the newest bar of today produces: spot, VIX, forecast log variance, `sd30`, median 30-min
  range, P(range ≥ 20 / 30 / 40), quintile against the forecasts of the **last 20 complete sessions**, the live
  verdict (`SKIP` if P40 < 35 %, else `OK`), the old relative verdict for reference, `in_window` (09:30–14:44).
- Adds P(floor) and EV for long and short from the frozen baseline (shown for scoring only; direction AUC 0.51),
  the cost (5.5), and the latest bid/ask of the **ITM 75–150 CE and PE nearest 112.5 points in the money**, nearest
  weekly expiry (ticks from the last 3 minutes).
- NO-TRADE reason, first that applies: `outside 09:30-14:44` → `movement filter SKIP` → `EV below cost` →
  `none (shadow only: the price-only model has no proven edge)`.
- First readout 09:45 (needs 30 bars). Exits after 15:31. Appends JSON rows to `data/shadow/<date>.jsonl` (with
  logging time, quintile edges, reference-window dates, model id). Never writes to the DB, never orders.

Example line format: `09:45  NIFTY  26029.30  VIX 14.42  30m range ~ 93.9  P(>=20/30/40) 100%/100%/100%  Q5 OK  |
P(floor) L 34% S 35%  EV L +0.7 S +1.0 vs cost 5.5  | NIFTY26D1525900CE 312.65/313.00 | NIFTY26D1526150PE 223.20/223.60 |
no-trade: EV below cost`.

### 9.2 The SKIP rule and why it changed

First rule (7 Dec): SKIP in quintiles 1–2 of the last 20 sessions. On 8 Dec it was found (on sealed sessions,
logged) that in the Nov–Dec regime (VIX 15–18) this would skip over half of every session while even its bottom
quintile had P(range ≥ 40) ≈ 70 %. Revised: **SKIP when the forecast P(30-min range ≥ 40) < 35 %**, the boundary
between pre-seal quintiles 2 (31 %) and 3 (40 %), so it keeps the original meaning. The quintile is still logged.
**Pass after 20 live sessions:** realised P(range ≥ 40) in OK minutes ≥ 2× that in SKIP minutes, judged once SKIP
has ≥ 300 minutes; and predicted vs realised P(range ≥ 40) within 5 points.

### 9.3 Nightly scoring (`lab score`, `scripts/nightly.sh`)

For every logged minute: realised 30-min range and move (same code as research), and the realised floor-lock-trail
20/10/10/60 outcome for both sides. Writes `data/scored/<date>.parquet` and `data/reports/<date>.md` with this
session and the running scorecard: movement filter by verdict (minutes, P(range ≥ 40) with Beta(1,1) posterior 95 %
interval, median range, OK/SKIP ratio), calibration of predicted P(range ≥ X), and the shadow direction model
(mean P(floor) vs realised floor rate per side; realised by quintile of the better side's prediction). Refuses
dates ≤ 2026-12-07 (holdout). `nightly.sh` also logs `ticks` / `tick_depth` total size and rows that day, the
`nifty_dev` size and free disk.

### 9.4 Live results so far (two scored sessions, 8–9 Dec)

| | 8 Dec | 9 Dec | Both |
|---|---|---|---|
| Minutes scored (in window) | 315 (300) | 315 (300) | 630 (600) |
| Verdicts | all OK | all OK | 600 OK, **0 SKIP** |
| Realised P(range ≥ 40) in OK | 92 % | 90 % | 92 % (89–94 %) |
| Predicted vs realised P(range ≥ 40) | 84 % vs 93 % | 75 % vs 89 % | 79 % vs 91 % (forecast too low by ~12 pts) |
| Median 30-min range | 58.5 | 53.0 | 56.5 |
| Shadow long: mean P(floor) vs realised | 37 % vs 29 % | 32 % vs 34 % | 35 % vs 31 % |
| Shadow short | 33 % vs 38 % | 35 % vs 36 % | 34 % vs 37 % |
| Top quintile of the better side: predicted vs realised | 39 % vs 28 % | 38 % vs 15 % | 39 % vs 21 % |

Reading: the market has been busy (every minute OK), so the filter has not yet been tested (needs ≥ 300 SKIP
minutes). The forecast's P(range ≥ 40) runs below reality in this regime. The direction model's most confident
minutes are again the worst — consistent with S7. Two sessions are anecdotes, not evidence.

### 9.5 Storage (from the nightly logs)

| | After 8 Dec | After 9 Dec |
|---|---|---|
| `ticks` total | 4,698 MB (3.51 M rows that day) | 4,825 MB (3.22 M rows) |
| `tick_depth` total | 1,644 MB (3.34 M rows) | 3,171 MB (3.05 M rows) |
| `nifty_dev` size | 13 GB | 15 GB |
| Free disk | 238 GB of 334 | 233 GB |

Depth adds ≈ 1.5 GB per session **before** Timescale compression (policy: chunks older than 7 days). The plan's D1
finish line was "depth < 1 GB/session"; uncompressed it is above that. Re-measure after ~16 Dec when the first
chunks compress. Compression is already running (migrations 0007/0011, compress after 7 days, job every 12 h; 0 failures
on 9 Dec, 4 of 10 `ticks` chunks compressed), so the platform's `docs/TODO.md` (on `main`) no longer lists it; the
remaining options are: stop tick recording on the prod DB, clear regenerable chart output, retention on `tick_depth`
after the depth test.

---

## 10. Pre-registration: `hypotheses.yml` and the ledger

Rules: a test runs only if registered before it runs, its earliest date has come, and its budget has room. Do not
edit a registered entry after its first result; add a new id. Every result file reports the number of variants and
"~0.05 × N expected to pass by luck". Budgets: **price_only 20** (total across H-B*, H-P1); **forward_per_date 10**
(per Gate C test date). Common to every test: floor-lock-trail exit, ITM 75–150 nearest weekly, c15 4.5 / c30 5.5.

| Id | Gate | Hypothesis | Data | Measure | Pass | Earliest | Status |
|---|---|---|---|---|---|---|---|
| H-B1 | B | Multi-timeframe price features add direction | NIFTY 1m pre-seal | Direction AUC | ≥ 0.54 and Gate B trade rule | 2026-12-08 | **FAIL** (2 variants) |
| H-B2 | B | VIX level/change adds direction | VIX 1m (187 pre-seal sessions) | Direction AUC lift | ≥ baseline + 0.02 | 2026-12-08 | **FAIL** (2 variants) |
| H-P1 | B | Balu high-imbalance bars at a **supply** zone continue up | Frozen `pine.balu_zone` 5m events | Event hit rate vs base and vs time-of-day-matched random | Gate B trade rule | 2026-12-08 | **FAIL** (1 variant + 1 rerun at 0 variants) |
| H-V1 | C | Option P&L is positive when the movement forecast is top quintile | Recorded quotes + volfc | Mean 30-min straddle P&L (ask/bid), non-overlapping, top quintile | > 0, day-blocked bootstrap CI excludes 0, ≥ 120 windows | 2027-02-19 | pending |
| H-F1 | C | Futures tick-rule signed volume (last 5/15 min) adds direction | ticks `last_qty`, futures | Incremental direction AUC | ≥ +0.03, CI excludes 0 | 2027-02-19 | pending |
| H-F2 | C | 5-level book imbalance on futures adds direction | `tick_depth` (from 2026-12-08) | Incremental direction AUC | ≥ +0.03, CI excludes 0 | 2027-04-01 (recheck vs calendar) | pending |
| H-F3 | C | `total_buy_qty − total_sell_qty` change on futures adds direction | ticks | Incremental direction AUC | ≥ +0.03, CI excludes 0 | 2027-02-19 | pending |
| H-O1 | C | 5-min change in ATM ±3 OI and in CE−PE IV adds direction | option ticks / 1m | Incremental direction AUC | ≥ +0.03, CI excludes 0 | 2027-02-19 | pending |
| H-G1 | with candidate | The movement gate (skip bottom 40 % forecast) raises net per trade by ≥ 1 pt | any candidate passing B or C | Net per trade with vs without | ≥ +1.0, CI excludes 0 | none (runs only with a candidate) | idle |

Ledger (`docs/results/ledger.jsonl`), all on snapshot `2026-12-07`: H-B1 2 variants fail (`6aab090`); H-B2 2 variants
fail (`6aab090`); H-P1 1 variant fail (`6522003`); H-P1 rerun 0 variants fail (`6522003`). Price-only budget used:
**5 of 20**; 15 left unused by recommendation.

---

## 11. Results in detail

### 11.1 Frozen baseline (`docs/results/baseline.md`, `baseline.json`) — "the number to beat"

Snapshot 2026-12-07, commit `b97284a`, pre-seal, test months 2024-09 → 2026-08, 37 features, 0 new variants.

| Label | Model | AUC hit | Brier skill | Top-decile hit | Base | Direction AUC | Magnitude AUC | corr P(L),P(S) |
|---|---|---|---|---|---|---|---|---|
| T20S10H30 | LightGBM | 0.536 | +0.3 % | 34.1 % | 31.5 % | 0.513 | 0.572 | 0.14 |
| T20S10H30 | Logistic | 0.539 | +0.4 % | 34.5 % | 31.5 % | 0.509 | 0.574 | 0.29 |
| **FLT20S10H60** | LightGBM | 0.512 | −0.3 % | 34.7 % | 33.4 % | **0.511** | 0.521 | −0.62 |
| **FLT20S10H60** | Logistic | 0.516 | −0.1 % | 34.7 % | 33.4 % | **0.512** | 0.522 | −0.61 |

Trades at cost 5.5: T20S10H30 LightGBM 3 trades (−15.50/trade), logistic 32 trades, 28.1 % hit, −7.06; FLT LightGBM
31 trades, 29.0 %, −6.58, 17 % months positive (matched random −5.94, p 0.60); FLT logistic 26 trades, 30.8 %,
−3.77, 25 % months (random −3.11, p 0.53). FLT LightGBM deciles: predicted 26.1 → 40.3 %, realised 30.4 → 34.7 %
(flat), average gross −0.07 → +1.06 pts. **Gate C measures incremental direction AUC over these FLT rows.**

### 11.2 H-B1 multi-timeframe (2 variants)

| Model | Direction AUC | Baseline | Δ | 95 % CI | AUC hit | Magnitude AUC |
|---|---|---|---|---|---|---|
| LightGBM | 0.514 | 0.511 | +0.004 | +0.000 … +0.007 | 0.514 | 0.520 |
| Logistic | 0.514 | 0.512 | +0.002 | −0.003 … +0.007 | 0.517 | 0.521 |

Trades: LightGBM 30, 30.0 %, −6.75/trade, 8 % months +, random −6.03 (p 0.59), top decile 40.3 % predicted vs 35.0 %
realised; logistic 33, 33.3 %, −2.79, 38 %, random −3.81 (p 0.36), 39.8 vs 34.4 %. Every Gate B check fails. **FAIL.**

### 11.3 H-B2 VIX (2 variants; 187 VIX sessions; test months 2026-03 → 2026-08, 123 sessions)

| Model | Direction AUC (+VIX) | Same-rows baseline | Δ | 95 % CI |
|---|---|---|---|---|
| LightGBM | 0.519 | 0.515 | +0.004 | −0.004 … +0.012 |
| Logistic | 0.526 | 0.525 | +0.001 | −0.011 … +0.013 |

Trades (informative): LightGBM 61, 36.1 %, −4.60; logistic 122, 32.0 %, −5.78 (passes ≥ 100 trades only); top-decile
calibration errors 10.5 and 14.9 pts. **FAIL** (lift < +0.02).

### 11.4 H-P1 Balu buy pressure at supply (1 variant)

Events from the frozen platform engine `pine.balu_zone` v1 on 5m, unchanged except `fp_at_zone_only=False`;
event = `press_buy` (effort ≥ 1.3× its 20-bar average, imbalance ≥ 0.50) on a bar whose location is a supply zone
(`loc_idx == 2`). Decision at the 5m bar's last minute, entry next 1m open, default exit, cost 5.5.
178 events on 153 pre-seal sessions in the decision window (255 in all hours); 166 trades after one-at-a-time.

| | Floor reached | Avg gross pts |
|---|---|---|
| All long decisions (base) | 32.4 % | +0.41 |
| Event decisions | 34.8 % | +0.85 |
| Trades | 35.5 % | +1.14 |
| Time-of-day-matched random (same slot, random day) — registered | 32.2 % (p 0.22) | +0.33 (p 0.26) |
| Same-day same-slot random (biased: includes the triggering run-up) | 47.0 % | +7.95 |

Net −4.36/trade, 27 % months positive, total without the best 3 days −838. Passes only "≥ 100 trades". **FAIL.**
(The first run compared against same-day random minutes; the rerun used the registered comparison; verdict unchanged.)

### 11.5 Gate B verdict (`docs/results/gate-B.md`)

5 variants of the 20-variant budget; 0.25 passes expected by luck; 0 passes. The sealed holdout was **not opened**.
Price features move direction AUC by at most +0.004 over 0.511 — a tenth of what Gate C requires (+0.03). Best
top-decile floor rate ~35 % vs ~49 % needed. **Recommendation adopted: stop spending the price-only budget.**

### 11.6 Early-session forecast (`docs/results/early-volfc.md`) — not switched on

Goal: a readout from 09:20 instead of 09:45. Model: log next-30-min RV on today's variance so far (scaled to 30 bars),
previous session's last-30-min variance, |opening gap|, VIX-implied variance, time of day. Acceptance fixed before
fitting: OOS R² ≥ 0.30 on the S4 split. Result on 4,650 rows / 186 sessions: **OOS R² −0.047**; correlation 0.65
(ranking informative), mean residual −0.40 (level over-predicted in the test months; P(range ≥ 40) by test quintile
34 / 59 / 82 / 88 / 92 %). Because the live verdict is an absolute probability, a level-biased model would overstate
it, so it stays off. A level-free version would be a new pre-declared check.

### 11.7 Seal log (`data/seal_log.jsonl`) — honesty record

Two reads of `nifty` with `final=True` for option-cost spot (forward data, not a model), and one **logged breach** on
7 Dec: the volfc readout replay scored realised 30-min range by forecast quintile on 2026-11-04 … 12-04 through
`live_bars` (movement only, no direction, nothing fitted or tuned). The 8 Dec SKIP-rule revision drew on that look.
No direction model has touched sealed data.

---

## 12. Calendar and next steps

| Date | Item | Finish line |
|---|---|---|
| Every session | `lab watch` (start before 09:45 IST) and `scripts/nightly.sh` after the close; the platform-dev collector must be running with a fresh Kite login (§13) | One shadow row per minute; report written |
| ≈ 16 Dec 2026 | Re-measure depth storage after the first compressed chunks | Per-session size after compression |
| ≈ 23 Dec 2026 | Cost refresh from 20 recorded option sessions; first H-V1 *descriptive* look (not a test) | `costs.py` constants dated; c15/c30 updated |
| ≈ 7 Jan 2027 | Movement filter after 20 live sessions | OK ≥ 2× SKIP on P(range ≥ 40) once SKIP ≥ 300 min; calibration within 5 pts |
| ≈ 19 Feb 2027 | **Gate C first look**: H-F1, H-F3, H-V1, H-O1 only (≤ 10 variants) | `docs/results/gate-C-1.md`; ledger |
| ~Apr 2027 | Gate C depth: H-F2 | `docs/results/gate-C-2.md` |
| ~Jun 2027 | Gate D (≈ 110 recorded sessions), if anything passes C | — |

Missed recording days push these dates back: Gate C counts recorded sessions, not calendar days.

---

## 13. Operating the system day to day

1. **Platform-dev collector** (data source): after 06:00 IST and before 09:15, in `~/projects/sunrise/nifty-platform-dev`:
   `make start-dev` → open http://127.0.0.1:8081 → Settings → Reconnect Kite (Kite redirects to the prod callback on
   :8000; change 8000 → 8001 in the address bar within a minute, or use `make kite-token-from-main`) → Ctrl+C →
   `make start-dev ARGS=--live`. The log must show the collector started with NIFTY 50, SENSEX, both NIFTY futures,
   INDIA VIX and the option windows.
2. **Lab**: `.venv/bin/lab watch` in `~/projects/sunrise/nifty-lab` (prints from 09:45; stops after 15:31).
3. **After the close**: `bash scripts/nightly.sh` (or `lab score --date <today>`). Read `data/reports/<date>.md`.
4. A daily backup (23:30 IST) copies both platform folders and both databases to pCloud, never any `.env`
   (`~/projects/sunrise/backup-commands.md`).

---

## 14. Hard rules for any agent working in this repo (from `AGENTS.md`)

- **No order placement, ever.** No broker write endpoints, no tool that moves money.
- **Database is read-only** (`nifty_dev` via `lab_ro`). Never write to platform tables. The platform
  (`../nifty-platform-dev`, frozen at `main2-freeze-2026-12-07`) only takes data-capture fixes.
- **Sealed holdout:** sessions from 2026-09-01 are not used by any price-only model until the final Gate B test. Go
  through the seal guard; never read past it with ad-hoc SQL.
- **Pre-register before testing** in `hypotheses.yml` (statement, label, pass rule, earliest date). Results go to
  `docs/results/` with the number of variants tried.
- **No lookahead:** features at t use bars ≤ t; entry at the next bar's open; stop first on a bar; open-through fills at the open.
- Never invent prices, costs, lot sizes or expiries: derive from data or label `proxy`.
- Default exit: minimum +10 option points, no cap — floor +20 NIFTY (ATM) / +15 (ITM 75–150), stop −10, lock then trail 10, max 60 min.
- Secrets live only in `.env` (never read, print or commit). Never commit `data/`.
- Smallest change that meets the item; each item has a test that pins a number from the plan.
- Python 3.12, venv `.venv`, tests `pytest -q`. Commit per item; push to `origin` when green.
- Read sections 6–9 of the master report before any work.

---

## 15. Caveats and known quirks

- S3/S6 rest on 8 sessions in one high-VIX stretch with two weekly expiries; spreads are at the touch for small
  size; decay includes IV drift. Costs are planning numbers until the 20-session refresh.
- Stop-first on a bar touching both sides biases hit rates slightly down; it applies to every row equally.
- Expiry weekday is approximated (Thu before 1 Sep 2025, Tue after), ignoring holiday shifts.
- `score.py` treats ≤ 2026-12-07 as holdout and refuses to score it; the shadow log starts after it.
  `data/shadow/2026-12-07.jsonl` has 3 test rows (not scored).
- Start of tick data, measured on both DBs on 9 Dec (the platform docs were corrected to match): in `nifty_dev`,
  option ticks and option 1m bars from 2026-11-26, futures and index ticks and futures 1m bars from 2026-11-30; in
  the prod DB `nifty`, all of them from 2026-11-26. Older docs said 25 Nov (prod) and 29 Nov (dev); both were wrong.
- `features.expiry_day` and the cost-quote filters assume the nearest listed expiry is the weekly one.
- The direction model shown live is the *failed* baseline; its numbers are for scoring only.

---

## 16. Glossary

| Term | Meaning |
|---|---|
| ATM / ITM 75–150 | Strike within ±25 pts of spot / 75–150 pts in the money (CE: spot − strike; PE: strike − spot) |
| c15 / c30 | Planning cost of a 15 / 30-minute option round trip in NIFTY points (4.5 / 5.5) |
| Direction AUC | AUC of P_long − P_short on minutes where exactly one side won |
| Magnitude AUC | AUC of P_long + P_short for "either side won" |
| FLT 20/10/10/60 | Floor-lock-trail: floor 20, stop 10, trail 10, 60-min max hold |
| Floor reached | The favourable excursion touched +A before the stop |
| Seal / holdout | Sessions ≥ 2026-09-01, kept away from price-only models |
| Forward sample | Recorded option/flow data from 26 Nov 2026 |
| Matched random | Random trades with the same count per (day, 30-min slot) |
| Variant | One model × feature set × label combination counted against a budget |
| RV / IV30 | Realised variance over 30 one-minute bars / VIX-implied variance for the same span |
| SKIP / OK | Live movement verdict: SKIP if forecast P(30-min range ≥ 40) < 35 % |
| NVS, Balu, ORB | Platform indicator rules (NIFTY VWAP Spread scalper, Balu zone scalper, opening-range breakout); see the platform brief |
