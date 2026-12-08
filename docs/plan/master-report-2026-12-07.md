# Master report: from indicator rules to a measured NIFTY options edge

**Date:** 2026-12-07 · **Inputs:** `indicator-audit-2026-12-07.md` (the Dec 7 replay), `auditor.md` (auditor),
`auditor_audit_report.md` (audit of the auditor), `meta_audit_architectural_blueprint_for_nifty_options_system.md`
(meta-audit) · **Code/data base:** `nifty-platform-dev`, branch `main2` @ `c382519`, database `nifty_dev`.

This report does not take any of the four documents at their word. Every claim that could be checked against the
data in `nifty_dev` was checked, with scripts in `research/preview/` (section 11). Where the data cannot
answer a question yet, the report says so and gives the date it can.

---

## 0. The answer in one page

1. **The +15/+20-point moves are there; predicting their direction is the problem.** A median NIFTY session has
   **34 swings of 20+ points and 17 swings of 30+ points** (674 sessions). On 7 Dec there were 36 and 14. Nothing
   is missing in the market; the rules simply cannot tell which swing comes next.
2. **Price history predicts how much NIFTY will move, not which way.** Walk-forward models on 37 point-in-time
   price features, 24 out-of-sample months: *which side wins* is predicted with AUC **0.513** (0.5 = coin flip);
   *whether a big move happens at all* with AUC **0.662**; next-30-minute realised volatility with out-of-sample
   R² **0.40**. Every directional gain we found is a disguised volatility forecast.
3. **The real cost sits between the auditors' guesses (3, 2.5 option pts, 6.4), and it is mostly time, not spread.** Measured on
   8 recorded sessions: ATM spread **0.35** premium points (the meta-audit assumed 1–1.5), statutory charges
   **≈1.0** point per unit at 1 lot, but time decay/IV drift **≈0.9 points per 15 minutes** at ATM. In NIFTY points
   (premium ÷ delta) a 15-minute option trade costs **≈4.5** and a 30-minute one **≈5.5–6.5** index points.
   Futures are worse: **≈7.5** index points round trip (STT on futures turnover).
4. **The gap is large.** A +20/−10 trade over 30 minutes hits target first **31 %** of the time (a random walk
   gives 33 %). After a 5.5-point cost it needs **≈52 %**. The best 10 % of model picks reach **34 %**. Price-only
   information closes about **3 of the 21 points** needed. This matches the 300+ rule variants already tested in
   this repo (`docs/research/*`), none of which passed.
5. **Your rule — at least +10 option points, no upper cap — is the better exit, but it does not create an edge.**
   Reach +10 premium (≈ +20 NIFTY ATM, ≈ +15 ITM), lock it, then trail: **+0.5 to +0.6 NIFTY pts per trade better**
   than a fixed target, in every year 2023–2026, not driven by a few days (S9). It is the default exit from now on.
   It is still ~10× smaller than the cost per trade, so direction remains the missing piece. Separately,
   +15–20 premium per *average* trade is not realistic: buying the right ATM leg
   with hindsight and holding 30 minutes averaged **+15.9** premium points over the 8 recorded sessions. A plan
   whose *average* trade needs +15–20 premium points is a plan that needs a crystal ball. A +20-point *NIFTY*
   target maps to **≈10 ATM / ≈13–15 ITM** premium points.
6. **Therefore:** freeze `main2`; start a small research lab (`nifty-lab`) whose first job is **measurement, not
   signals**; stop hunting for directional rules in 1m price history (that well is dry, and it is the most
   searched data in the repo); put the effort into (a) a **movement forecast** that is already real and useful as
   a NO-TRADE gate, (b) **recording the data that can carry direction** (futures flow, option OI/IV, 5-level depth —
   the collector already receives depth and throws 4 of 5 levels away), and (c) **pre-registered tests** on that
   data on fixed dates (first: ~60 recorded sessions ≈ **19 Feb 2027**; a trade-level proof needs ~110 sessions,
   ≈ Jun 2027).
7. **What gets built in the next week, 7–14 Dec** (section 8): a reproducible lab with one cost model, one labeller, one
   walk-forward harness with a sealed holdout and a test ledger; a live **shadow logger** that records the
   movement forecast and model probabilities every minute and scores them nightly; and the depth-recording change.
   No order placement. No new indicators.

---

## 1. What data exists (this bounds every proposal)

| Data in `nifty_dev` | From → to | Sessions | Usable for |
|---|---|---|---|
| NIFTY 50 1m OHLC (no volume: it is an index) | 2023-12-04 → 2026-12-07 | 740 | labels, price features, all historical tests |
| INDIA VIX 1m | 2025-11-27 → 2026-12-07 | 252 | implied-vol feature, movement forecast |
| SENSEX 1m | 2026-05-25 → | 134 | little (moves with NIFTY) |
| Official closes (`session_closes`) | 2025-10-29 → | 274 | gap / previous close |
| NIFTY futures 1m with volume | 2026-11-30 → | 6 | forward only |
| NIFTY options 1m (89 CE + 89 PE contracts) | 2026-11-26 → | 8 | forward only |
| Ticks with bid/ask/OI (options, futures) | 2026-11-26 → | 8 (≈20 M option ticks) | spreads, costs, premium response |
| 5-level market depth | — | 0 | received in full mode, **only level 1 stored** (`collector/packets.py:92`) |

Consequences that the auditors missed or mis-stated:

- **There is no historical volume, order flow, OI, IV or bid/ask before 26 Nov 2026.** Every historical test can
  only use NIFTY price (+ VIX for one year). Any idea that needs flow (meta-audit ideas 2–4, auditor-audit ideas
  5–6) is a *forward* study, and its first honest test date is set by how many sessions have been recorded.
- **Kite does not serve expired contracts' minute history.** The option sample only grows by recording.
- **Sealed holdout.** All model studies below use sessions **before 2026-09-01** (674 sessions). Sep–Dec 2026
  (≈66 sessions) has not been looked at by any model in this report and must stay sealed for the lab's final
  test (section 7).

---

## 2. Verdict on the four documents

**A = accept, M = accept with changes, R = reject, T = turned into a test.** "Evidence" is what this report
measured (sections 3–5) unless marked as a citation.

| # | Claim (source) | Verdict | Evidence |
|---|---|---|---|
| 1 | Indicators describe the present, not the forward outcome (auditor) | **A** | Direction AUC 0.513 from 37 price features (S2) |
| 2 | Correlated indicators give false confirmation (auditor, meta) | **A** | NVS/Balu/regime are all functions of the same 1m close; the model had their ingredients (EMA gap, RSI, VWAP distance and slope, crossings, ATR-scaled moves) and found no direction |
| 3 | Build a 1m probability engine on price features first (auditor §4–5) | **R** as a trading engine, **A** as the baseline to beat | Price-only top decile 34 % vs 52 % needed (S2) |
| 4 | Base rate first (auditor-audit Step 1) | **A — done** | Gate A: unconditional EV ≈ 0 for every T/S/H (S1) |
| 5 | Cost 3 pts (auditor) / 6.4 pts (system) / 2.5 option pts (meta) | **M** | Measured: friction 1.6–2.2 premium pts + decay 0.9/15 min → 4.5–6.5 index pts (S3) |
| 6 | Option spread 1.0–1.5 pts (meta) | **R** | Median 0.35 ATM, 0.50–0.70 ITM, 90th pct 0.50–0.90 (S3) |
| 7 | ITM Δ 0.65–0.78 turns a 22-pt move into +16–19 (meta) | **M** | 20-pt move in 15 min: ATM +10.0, ITM75–150 +13.3, ITM150–300 +15.1; 30-pt: +16.6 / +20.5 / +23.0 (S3) |
| 8 | A primary trigger fires 15–20×/day at ~45 % win for +18/−9 (meta) | **R** | Unconditional +20/−8 is 27.6 %; no tested rule or model reached 45 % (S1, S2) |
| 9 | Trade when meta-model P ≥ 0.62 (meta) | **R** | Highest out-of-sample predictions average 0.44 and realise 0.33 — the top tail is *over*-confident (S7) |
| 10 | Tick bars, VPIN, 5-level book imbalance (meta) | **T** | No history exists. Start recording depth now; test at 60 sessions (H-F2) |
| 11 | GPU, Numba, sub-millisecond, uvloop (meta) | **R** | Decisions are per minute; a full walk-forward ran in under 4 min on CPU |
| 12 | Six layers, ~40 files, six phases (auditor) | **R** | Lab is ~10 modules; most layers have nothing to compute until forward data exists |
| 13 | Walk-forward, purging, calibration, NO TRADE as an output (auditor) | **A** | Built into the lab harness (section 7) |
| 14 | Platt/isotonic calibration "needs thousands of trades" → use Beta-Binomial (meta) | **M** | Use both: isotonic offline (we have 200 k+ labelled minutes), Beta-Binomial for live monitoring |
| 15 | The A2 50-day filter is "almost always true, filters nothing" (auditor-audit C6) | **R** | It says "bullish" on **56 %** of sessions (S5). Whether it *helps* is untested, not "always true" |
| 16 | Volatility compression → expansion breakout (auditor, auditor-audit #3, meta #3) | **R (tested)** | 1,546 events / 594 days: hit 31.6 % vs 31 % base; fading it is no better (S5) |
| 17 | Time-of-day edge map (auditor-audit #7) | **M** | No slot has a directional edge; movement is U-shaped (09:30 and 14:30 move ~2× midday) — useful for *when*, not *which way* (S4, S5) |
| 18 | Expected-move gate (auditor-audit #2) | **A — strongest finding** | Next-30m movement R² 0.40; top vs bottom quintile: P(30-min range ≥ 40) 76 % vs 19 % (S4) |
| 19 | VWAP pullback, ORB retest as new entries (auditor §7) | **R (already tested)** | C19: classic setups incl. ORB15+VWAP and VWAP pullback, 0/108 pass on 739 sessions (cited) |
| 20 | Balu pressure at a supply zone = breakout continuation (meta) | **T** | 4 events on one day is an anecdote; pre-registered as H-P1 with a pass rule |
| 21 | Intraday drift is negative (implied by S1 short-side EV) | **R** | −6 pts/session, t = −0.98: not significant (S5) |
| 22 | Index target vs premium target: decide now (auditor-audit C3) | **A** | Decided in section 6: label in index points, report premium via measured Δ and decay |
| 23 | Kite has no historical bid/ask; record now (both audits) | **A — already recording since 26 Nov** | Extend to 5-level depth (section 8, W0 — done) |
| 24 | Show "UNCALIBRATED" until reliability passes (auditor-audit C11) | **A** | Shadow logger prints calibration status per probability bucket |
| 25 | 4-week roadmap ending in live 1-lot trading (meta) | **R** | No candidate exists to trade; live is gated behind Gates B–E (section 7) |

---

## 3. Evidence: what the market offers and what a trade costs

### S1 — Base rates (674 sessions, every minute 09:30–14:44, entry next bar open, stop first if both touched)

| Target / stop / hold | Target first | Stop first | Timeout | Random-walk target-first | Avg gross pts |
|---|---|---|---|---|---|
| +15 / −10 / 15 min | 34.9 % | 54.1 % | 11.0 % | 40.0 % | +0.07 |
| +20 / −10 / 30 min | 31.2 % | 63.5 % | 5.3 % | 33.3 % | +0.12 |
| +30 / −15 / 30 min | 24.6 % | 56.4 % | 19.1 % | 33.3 % | +0.09 |
| +40 / −20 / 60 min | 25.4 % | 58.0 % | 16.6 % | 33.3 % | −0.05 |

Every one of 120 target/stop/hold combinations is within ±0.4 points of zero before cost. **Gate A fails as
expected**: there is no unconditional edge; any edge has to come from knowing *when* or *which way*.

Swings available (zig-zag legs, alternating direction, on 1m high/low):

| Swing size | Median per session | 10th–90th percentile |
|---|---|---|
| ≥ 15 pts | 53.5 | 31–94 |
| ≥ 20 pts | 34 | 18–65 |
| ≥ 30 pts | 17 | 8–33 |
| ≥ 40 pts | 10 | 5–20 |

Median session range 201 pts (10th–90th: 115–372).

### S3 — What an option trade actually costs (8 recorded sessions, nearest weekly expiry)

| Strike (non-expiry day) | Median spread | Premium | Δ (15 min) | Premium on a +20-pt move (15 min) | Decay at flat spot / 15 min |
|---|---|---|---|---|---|
| OTM 75–150 | 0.25 | 110 | 0.40 | +7.1 | −0.86 |
| ATM ±25 | **0.35** | 160 | 0.52 | **+10.0** | −0.92 |
| ITM 75–150 | 0.50 | 221 | 0.65 | +13.3 | −0.97 |
| ITM 150–300 | 0.70 | 290 | 0.74 | +15.1 | −1.16 |

On expiry day ATM premium is ~52, spread 0.15, decay −2.5 per 15 min and deltas move to 0.5–0.98 (gamma).

Statutory + brokerage per round trip (₹20/order, STT 0.1 % sell premium, NSE 0.03503 %, GST, stamp, SEBI;
lot 65): **0.91–1.19 premium pts per unit at 1 lot** for premiums 100–250, **0.33–0.61 at 5 lots** (brokerage is
per order). NIFTY futures: **7.5 index pts at 1 lot**, 6.9 at 5 lots.

**Planning cost in NIFTY points** (premium cost ÷ Δ; slippage allowance 0.25–0.30; decay includes this
window's IV drift, so it is an upper bound until 60 sessions exist):

| Hold | ATM | ITM 75–150 | ITM 150–300 |
|---|---|---|---|
| 15 min | 4.9 | 4.3 | 4.5 |
| 30 min | 6.6 | 5.5 | 5.6 |

The lab uses **c15 = 4.5** and **c30 = 5.5** NIFTY points at 1 lot, and recomputes them every month from recorded
quotes (section 7, `costs.py`).

### S6 — Buying movement and perfect foresight (8 sessions, ask in / bid out, 30-min hold)

- ATM straddle, non-expiry: **−2.2** premium pts per 30 min on average; break-even needs a **46-pt** move in 30 min,
  reached in **24 %** of windows. Expiry day: −0.4.
- **Perfect-direction ATM leg** (hindsight): **+15.9** premium pts average (expiry day +21.3). By time slot it ranges
  from +7.0 (13:30) to +25.8 (14:30).

8 sessions in one high-VIX stretch is a cost calibration, not a strategy result. These numbers are not a test of
anything and do not use up the forward sample's test budget.

### S9 — "At least +10 option points, no cap" exits (674 sessions, every minute, both sides, before cost)

Floor in NIFTY points (20 ≈ +10 ATM premium; 15 ≈ +10 ITM 75–150). *fixed* = exit at the floor; *lock* = at the floor
the stop jumps to the floor, then trails D behind the best price; *trail* = trail D without the lock. A bar that opens
through a stop fills at its open (an earlier run without this rule overstated *lock* by 2×).

| Floor / stop / trail / max hold | Exit | Floor reached | Avg winner | 90th-pct winner | Biggest | Avg gross | Avg minutes |
|---|---|---|---|---|---|---|---|
| 20 / 10 / 10 / 60 | fixed | 34.0 % | 19.7 | 20 | 20 | +0.12 | 9.2 |
| 20 / 10 / 10 / 60 | **lock** | 33.3 % | 21.4 | 30.8 | 252 | **+0.67** | 9.7 |
| 20 / 10 / 10 / 60 | trail | 33.3 % | 21.5 | 37.5 | 252 | +0.70 | 10.4 |
| 15 / 10 / 10 / 60 | fixed | 40.3 % | 15.0 | 15 | 15 | +0.07 | 7.2 |
| 15 / 10 / 10 / 60 | **lock** | 40.1 % | 16.6 | 25.4 | 252 | **+0.67** | 7.9 |
| 30 / 15 / 15 / 60 | fixed | 35.2 % | 27.3 | 30 | 30 | +0.07 | 17.5 |
| 30 / 15 / 15 / 60 | lock | 30.3 % | 29.0 | 39.4 | 248 | +0.65 | 18.1 |

For *fixed* rows the "Floor reached" column is the share of trades closing above zero; the share reaching the floor
is 33.3 % (floor 20), checked by `tests/test_labels.py` on 7 Dec.

Lock minus fixed, per trading day: **+0.55** (floor 20), **+0.61** (floor 15), **+0.58** (floor 30) NIFTY pts per
trade; better on 74 %, 78 %, 62 % of days; positive in every year 2023–2026; +0.50 to +0.56 after removing the 10
best days. A longer hold (120 min) or wider trail (15) adds nothing. **Adopted as the default exit.** *Lock* is
preferred to *trail* because it enforces your minimum and gives a similar average with less give-back.

---

## 4. Evidence: what can be predicted

### S2 — Walk-forward models (price features only)

Setup: 37 point-in-time features (returns 1–60 min, realised vol 15/60, same-minute vol vs prior 20 sessions,
session-TWAP distance/slope, EMA9–21 gap and slope, RSI14, efficiency ratio, TWAP crossings, opening-range
width/position, distance to day high/low, previous-day high/low/close, gap, range used vs ADR20, day of week,
expiry-day flag, 5-day trend). Labels per side. Monthly expanding walk-forward, test **Sep 2024 → Aug 2026**
(24 months, ~490 sessions), shallow LightGBM (depth 3, ≥500 rows/leaf) and L2 logistic regression; trades taken
one at a time when predicted EV − cost > 0.

| Label | AUC (hit) | Brier skill | Top-decile hit | Base hit | Hit needed after cost | Net per trade at cost 4 |
|---|---|---|---|---|---|---|
| +20/−10/30 | 0.536 / 0.539 | +0.3 % | 34.1–34.5 % | 31.2 % | 51.7 % (c = 5.5) | −3.5 (51 trades) |
| +30/−15/30 | 0.602 / 0.605 | +2.4 % | 33.4 % | 24.6 % | 45.6 % (c = 5.5) | −4.0 (367 trades) |
| +15/−10/15 | 0.562 / 0.564 | +1.2 % | 40.6 % | 34.9 % | 58.0 % (c = 4.5) | −3.5 (38 trades) |

The higher AUCs for the wider labels look better but are **not direction**. Split of the same predictions:

| Label | Which side wins, given one side wins (direction) | Whether either side wins (magnitude) | Corr. P(long) vs P(short) |
|---|---|---|---|
| +20/−10/30 | **0.513** / 0.509 | 0.572 / 0.574 | 0.14 / 0.29 |
| +30/−15/30 | **0.513** / 0.505 | 0.662 / 0.661 | 0.69 / 0.77 |
| +15/−10/15 | **0.510** / 0.509 | 0.643 / 0.643 | 0.60 / 0.71 |

(LightGBM / logistic.) The models mostly learned "a big move is coming"; they cannot say which way.

### S7 — Is there a pocket where it works?

| Slice (+20/−10/30) | AUC (hit) | Top-decile hit | Base |
|---|---|---|---|
| Lowest-vol fifth | 0.558 | 33.0 % | 27.6 % |
| Highest-vol fifth | 0.509 | 34.4 % | 33.6 % |
| 09:30–10:30 | 0.513 | 34.1 % | 33.7 % |
| 13:30–14:45 | 0.540 | 34.6 % | 31.3 % |
| Top 0.5 % of all predictions | — | 33.0 % (predicted 44.3 %) | 31.2 % |

No pocket. The most confident predictions are the worst calibrated.

### S4 — Movement is predictable (187 sessions with VIX, fit on first 2/3, test on last 1/3)

Next-30-min log realised variance from (past 30-min realised variance, VIX, time of day): **OOS R² 0.401**.

| Forecast quintile | Median 30-min range | Mean abs 30-min move | P(range ≥ 40) |
|---|---|---|---|
| 1 (quietest) | 27.5 | 15.2 | 19 % |
| 3 | 36.3 | 19.8 | 40 % |
| 5 (busiest) | 55.2 | 31.1 | 76 % |

Realised movement by time of day (30-min windows): 09:30 → 60-pt median range, 11:30–12:30 → 42–43,
14:30 → 59. Day level (known at 10:00): rest-of-day range correlates 0.41 with a forecast from morning data;
rest-of-day *direction* correlates 0.02.

Whether options are cheap or dear relative to this movement (realised vs implied) cannot be settled from VIX:
the answer flips with the overnight-variance convention (0.34 vs ~1.3). It needs recorded option IVs (H-V1).

### S5 — Specific ideas from the audits

| Idea | Result |
|---|---|
| Compression → expansion breakout (≤3/day) | 1,546 events, hit 31.6 % (base 31 %); up +0.8, down −0.4 gross; fade no better |
| 50-day trend filter (A2) | Bullish on 56 % of sessions — it does filter; its value is untested |
| Intraday drift | −6 pts/session, t −0.98, not significant |
| Best 30-min slot, either side | Max avg gross +0.9 pts (14:00 short), within noise for 22 slot×side cells |

---

## 5. How the plan changed under criticism (iterations)

| Version | Plan | Criticism (with the number that broke it) | Change |
|---|---|---|---|
| v0 | Auditor: build a six-layer probability engine on 1m features, then options, then dashboard | Would spend months building a pipeline whose core input carries direction AUC 0.513 | Measure before building |
| v1 | Auditor-audit: base rate → meta-label existing engines → LightGBM | Base rate done (≈0 EV). A meta-labeller can only be as good as the information in its features; the full-feature model *is* the upper bound for meta-labelling price-based engines, and it reaches 34 % vs 52 % needed. Also 300+ variants already tested in this repo | Don't build meta-labelling on price-only engines; keep one model as the **baseline to beat** |
| v2 | Use the movement forecast as the edge (buy options when big moves are forecast) | Movement is predictable, but the option price already includes expected movement. ATM straddle lost −2.2/30 min on 8 sessions; break-even 46 pts | The forecast is a **NO-TRADE gate** and a feature; "buy movement" becomes hypothesis H-V1, tested on recorded IV |
| v3 | Wait for flow data (~Mar 2027) | Waiting idle wastes 3 months, and a test run at 60 sessions without a fixed hypothesis list will be p-hacked | Build the lab, shadow logger and depth capture **now**; **pre-register** hypotheses, pass rules and dates **today**; cap the test budget |
| v4 | Target +15–20 premium points per trade | Perfect-direction ATM averages +15.9 in 30 min; a 20-pt NIFTY move gives ≈10 ATM premium points | Label in **NIFTY points**; report premium at measured Δ; prefer ITM 75–300 (Δ 0.65–0.74) for directional tests; the premium goal becomes an output, not an input |
| v5 | Cost = 6.4 (system) or 2.5 (meta) | Measured friction is small (spread 0.35) but decay dominates and scales with hold time | One `costs.py`: friction + decay × minutes, ÷ Δ; refreshed monthly from quotes |
| v6 | Lab + gates + forward data + shadow | Risk: the lab becomes another indicator factory | Ledger caps variants; every result goes to `docs/results/` with its test count; sealed holdout used once |
| v7 (this report) | Fixed +20/+30 targets | You asked for a +10-premium minimum with no cap. First run of floor-lock-trail showed +1.2 pts/trade; criticism: stops filled at their level even when a bar opened through them. Corrected: +0.55–0.61, stable every year | Floor-lock-trail is the default exit and label; it improves exits but cannot replace direction |

---

## 6. Decisions this report makes (change any of them before D1, 8 Dec)

| Decision | Choice | Why |
|---|---|---|
| Unit of the target | NIFTY index points, with premium shown via measured Δ | Index history is 740 sessions; premium history is 8 |
| Decision clock | 1-minute closes, 09:30–14:45, entry next minute | Matches data; tick timing adds nothing until flow data exists |
| Exit (your decision, 7 Dec) | **Minimum +10 option points, no cap.** Floor = +20 NIFTY (ATM) or +15 (ITM 75–150); initial stop −10; on reaching the floor the stop jumps to the floor, then trails 10 NIFTY pts behind the best price; max hold 60 min. Classification label = "floor reached before stop" | S9: best of the tested exits; fixed +20/−10/30 and +30/−15/30 labels kept only for comparison with S1/S2 |
| Default option | ITM 75–150 (Δ ≈ 0.65), nearest weekly; never OTM for directional tests | Lowest cost per index point (S3) |
| Planning costs | c15 = 4.5, c30 = 5.5 NIFTY points at 1 lot | S3; recomputed monthly |
| Holdout | 2026-09-01 → 2026-12-07 sealed for price-only models; used once | Fresh data for the final verdict |
| Forward sample | Option/flow data from 2026-11-26 (options) / 2026-11-30 (futures); first test at 60 sessions | Power calculation, section 9 |
| Old system | `main2` frozen at `c382519` (+ merge `4e633fb` on main) | Requested; data collection stays alive |

Section 10 records your two decisions.

---

## 7. The new project: `nifty-lab`

### 7.1 What it is and is not

- **Is:** a measurement lab with a nightly-scored live shadow. It answers "is there an edge, how big, how sure"
  with numbers that can be reproduced from a snapshot id and a git commit.
- **Is not:** a trading app, an indicator library, or a dashboard redesign. It places no orders.

### 7.2 Where it lives and what it reuses

- New git repo `~/projects/sunrise/nifty-lab`, Python 3.12, own venv (numpy, pandas, pyarrow, scikit-learn,
  lightgbm, psycopg). No Docker, no GPU, no message bus.
- **Reads `nifty_dev` read-only** (a `lab_ro` Postgres role) and snapshots to Parquet
  (`data/snapshots/<date>/`). Every result cites its snapshot.
- **Keeps the `nifty-platform` collector running** (it is the only source of forward data). The freeze allows
  exactly one class of change in `nifty-platform`: data-capture fixes (the W0 depth capture is one).
- Does not import `nifty-platform` engine code, with one exception: H-P1 runs the frozen `pine.balu_zone` engine
  through the platform CLI to get its events.

### 7.3 Modules (8, each with a test that pins a number from this report)

Each module is promoted from the script in `research/preview/` that already produced its number (column "From"),
not written from scratch; the test pins that number.

| Module | From | Does | Done when |
|---|---|---|---|
| `data.py` | `extract.py`, `common.py` | Snapshot export (index, VIX, closes, futures, option 1m, per-minute quote stats), trading calendar, expiry table, **seal guard** (refuses rows ≥ 2026-09-01 unless `--final` and logs the call) | Snapshot of today reproduces row counts in section 1 |
| `labels.py` | `common.py`, `s1`, `s9` | Floor-lock-trail exit (default) and fixed triple barrier (comparison), index pts; stop checked first on each bar; a bar opening through the stop fills at its open; truncated at session end; premium labels from quotes (ask in, bid out) | S1 and S9 tables reproduced exactly (e.g. +20/−10/30 → 31.2 % / 63.5 % / 5.3 %; floor 20 lock → floor reached 33.3 %, avg +0.67) |
| `features.py` | `features.py` | Point-in-time feature groups: price, volatility, structure, time, VIX; later flow, chain, depth | Truncation test: features at minute t identical when computed on data cut at t |
| `costs.py` | `s3` | Charges schedule (lot, lots, premium), measured spread by strike bucket, slippage, decay per minute, Δ by bucket → cost in premium and NIFTY points; futures | Returns 4.3–4.9 (15 min) and 5.5–6.6 (30 min) for the S3 snapshot |
| `volfc.py` | `s4` | Next-30-min movement forecast (log realised variance on past RV, VIX, time of day) | OOS R² ≥ 0.35 on the S4 split |
| `validate.py` | `s2`, `s7`, `s8` | Monthly expanding walk-forward, day-blocked, purge = horizon; AUC, Brier skill, decile calibration, direction-vs-magnitude AUC split, sequential trade sim, time-of-day-matched random baseline (1,000 draws), monthly P&L, top-3-day dependence. `--baseline` runs the frozen S2 price-only model, the "number to beat", and stores its AUC and decile table in `docs/results/baseline.md` | S2 numbers for +20/−10/30 within ±0.005 AUC |
| `ledger.py` + `hypotheses.yml` | — | Pre-registration: id, statement, data, label, pass rule, registered date, earliest test date, variant count; appends results; refuses unregistered tests | Every result file has a ledger id |
| `watch.py` (`lab watch`) | `s4` | During market hours, every minute: movement forecast and SKIP/OK verdict (day 3); then P(long), P(short), cost, NO-TRADE reason, best ITM contract's quote (day 6). Logs every row to `data/shadow/<date>.jsonl`: the DB role is read-only, so nothing is written to `nifty_dev` | Runs a full session without gaps |
| `score.py` | `labels.py` | Nightly: fills realised labels and option-quote outcomes for the shadow rows; calibration by bucket; Beta-Binomial running hit rate; writes `reports/<date>.md` | Report for a replayed day matches `validate.py` on the same rows |

### 7.4 Gates (quantified; nothing moves to the next stage without passing)

| Gate | Question | Pass rule | Status / date |
|---|---|---|---|
| **A** Base rate | Is there an unconditional edge? | Any T/S/H with gross EV > cost | **Failed** (S1): all within ±0.4 pts |
| **B** Price-only conditional | Can price history pick trades? | Walk-forward ≥ 24 months; net EV/trade > 0 at c15/c30; ≥ 100 trades; ≥ 60 % months positive; beats matched random (p < 0.05); top-decile calibration error < 3 points; positive on the sealed holdout | **Failed 8 Dec** (`docs/results/gate-B.md`): H-B1, H-B2, H-P1 all fail, 5 of 20 variants used; budget not spent further |
| **C** New information | Do flow / OI / IV / depth add direction? | Incremental **direction** AUC ≥ +0.03 over the frozen baseline (`validate.py --baseline`), day-blocked bootstrap 95 % CI excludes 0; then Gate B's trade rule on premium labels | Earliest **≈19 Feb 2027** (60 sessions from 26 Nov 2026, if every session is recorded); if the CI straddles the bar, extend to ~120 sessions (~Jun 2027), never add variants; depth: 60 sessions after capture starts (≈ early Apr 2027) |
| **D** Premium reality | Does it survive real quotes? | Same trades re-labelled with ask-in/bid-out premium from recorded quotes: net > 0 with t ≥ 2; that needs ≈ 340 trades for a +1.5-pt edge (section 9) | After C; ≈ 110 recorded sessions (~Jun 2027) at 3 trades/day |
| **E** Shadow | Does live match backtest? | ≥ 30 shadow sessions; realised hit rate inside the backtest's 95 % CI; net per trade within 1 SE | After D |
| **F** Money | Trade 1 lot? | Your decision, with daily loss cap = 2 stop-outs and a kill switch | After E |

---

## 8. Work plan: 1 week, 7–14 Dec 2026 (each item has a measurable finish)

The build fits in a week for three reasons. Every module is promoted from a `research/preview/` script that
already produced its number (716 lines in total). `baseline` is a mode of `validate.py`, and the shadow logger is
`lab watch` with more columns, not separate modules. Pre-registration happens on day 1, so the price-only tests
can run on day 5. Items bound by the calendar (20 recorded sessions for costs, 20 live sessions for the filter
scorecard) were never build work; they become dated checkpoints after the build.

| Day | Item | Finish line (measurable) |
|---|---|---|
| **W0** Mon 7 Dec | Freeze tag `main2-freeze-2026-12-07` on `c382519`; depth capture (`main2` `c58b456`, migration 0011); lab repo, plan, preview scripts | Done |
| **D1** Mon 7–Tue 8 | venv; `lab_ro` role (**you run `scripts/create_lab_ro.sh`: it asks for the DB admin password**); `data.py` snapshot + seal guard; `hypotheses.yml` + `ledger.py`; `labels.py`. After the 8 Dec close: first depth session in `tick_depth`, storage measured; `collector_status` shows every session since 26 Nov | Section 1 row counts; seal-guard and ledger tests; S1 and S9 tables reproduced exactly; depth < 1 GB/session |
| **D2** Wed 9 | `costs.py`; `volfc.py` + `lab watch` (forecast, quintile, P(range ≥ 20/30/40), SKIP/OK, logged) | Costs 4.3–4.9 (15 min) / 5.5–6.6 (30 min); OOS R² ≥ 0.35 on the S4 split; runs the 9 Dec session live |
| **D3** Thu 10 | `features.py` (+ truncation test), `validate.py` core walk-forward | Truncation test green; S2 +20/−10/30 AUC 0.536 ± 0.005 |
| **D4** Fri 11 | `validate.py` rest (direction/magnitude split, matched random, monthly P&L, top-3-day), `--baseline` stored; `lab watch` adds P(long)/P(short), cost, NO-TRADE reason, best ITM quote; `score.py` nightly | Direction AUC 0.51 ± 0.01; `docs/results/baseline.md`; replayed day matches `validate.py`; first nightly report |
| **D5** Mon 14 | Registered price-only tests H-B1, H-B2, H-P1 (budget ≤ 20 variants; spend more only if one shows lift); Gate B verdict | Each result in `docs/results/` with its variant count; `docs/results/gate-B.md`; 4 consecutive sessions of watch rows (9–14 Dec), the 5th on 15 Dec |

There is no slack: if `validate.py` does not reproduce S2 by D4, D4–D5 slide into the next week. The live readout
(D2) and pre-registration (D1) do not depend on it.

**Checkpoints after the build** (a script run each, no new modules):

| Date | Item | Finish line |
|---|---|---|
| ≈ 23 Dec 2026 | Cost refresh from 20 recorded option sessions; first H-V1 descriptive (not a test) | `costs.py` constants dated; c15/c30 updated |
| ≈ 7 Jan 2027 | Movement filter: 20 live sessions of SKIP/OK (section 10.2) | Live P(range ≥ 40), top-3 quintiles ≥ 2× bottom-2 |
| ≈ 19 Feb 2027 | Gate C first look: H-F1, H-F3, H-V1, H-O1 (registered list only) | `docs/results/gate-C-1.md`; ledger updated |
| Apr 2027 | Gate C depth: H-F2 | `docs/results/gate-C-2.md` |

---

## 9. Pre-registered hypotheses (registered in `hypotheses.yml` on D1)

Every test uses the floor-lock-trail exit (section 6: floor +20 ATM / +15 ITM, stop −10, trail 10, 60 min), the default ITM 75–150 option, c15/c30
costs, and the pass rule of its gate. Effects are stated as numbers so a fail is unambiguous.

| Id | Hypothesis | Data | Measure | Pass | Earliest test |
|---|---|---|---|---|---|
| H-B1 | Multi-timeframe price features (5m/15m returns, structure) add direction | NIFTY 1m, pre-seal | Direction AUC | ≥ 0.54 and Gate B trade rule | D5 |
| H-B2 | VIX level/change adds direction | VIX 1m (187 pre-seal sessions) | Direction AUC | ≥ +0.02 over baseline | D5 |
| H-V1 | ATM/ITM option P&L is positive when the movement forecast is in its top quintile (buy movement where it is under-priced) | Recorded quotes + `volfc` | Mean 30-min straddle P&L (ask/bid), non-overlapping windows, top quintile | > 0 with day-blocked bootstrap CI excluding 0, ≥ 120 windows | ≈19 Feb 2027 |
| H-F1 | Futures tick-rule signed volume (last 5/15 min) adds direction | Ticks `last_qty`, futures | Incremental direction AUC | ≥ +0.03, CI excludes 0 | ≈19 Feb 2027 |
| H-F2 | 5-level book imbalance on futures adds direction | Depth (from W0) | Incremental direction AUC | ≥ +0.03 | ~Apr 2027 |
| H-F3 | `total_buy_qty − total_sell_qty` change on futures adds direction | Ticks | Incremental direction AUC | ≥ +0.03 | ≈19 Feb 2027 |
| H-O1 | 5-min change in ATM ±3 OI and in CE−PE IV adds direction | Option ticks/1m | Incremental direction AUC | ≥ +0.03 | ≈19 Feb 2027 |
| H-P1 | Balu high-imbalance bars at a **supply** zone continue up (meta-audit fix #2) | Frozen `pine.balu_zone` 5m events, 739 sessions | Event hit rate vs base and vs matched random | Gate B trade rule | D5 |
| H-G1 | The movement gate (skip bottom 40 % forecast) raises net per trade of any candidate by ≥ 1 pt | Applies to any candidate that passes B or C | Net per trade with/without gate | ≥ +1.0 pt, CI excludes 0 | With the candidate |

**Sample sizes (why these dates).** A non-overlapping 30-min ATM straddle P&L has a standard deviation of
≈ 8.2 premium points (S6). Showing a +1.5-point mean at t = 2 needs (2 × 8.2 / 1.5)² ≈ 120 windows; the top
forecast quintile supplies ≈ 2 per session, so ≈ 60 sessions. A directional +20/−10/30 trade has a standard
deviation of ≈ 13.8 NIFTY points (S1); showing a +1.5-point net edge needs (2 × 13.8 / 1.5)² ≈ 340 trades,
≈ 110 sessions at 3 trades per day. Feature tests (AUC) use every minute and resolve earlier, but +0.03 is about the
smallest lift 60 sessions can separate from noise.

Test budget: price-only ≤ 20 variants (H-B*); forward data ≤ 10 variants per test date. The ledger records every
variant; results report "N tested, ~0.05 × N expected to pass by luck".

---

## 10. Your decisions

1. **Exit — decided (7 Dec): never less than +10 option points, no upper cap.** In NIFTY points that is a +20
   floor with ATM or +15 with ITM 75–150 (S3). Implemented as floor-lock-trail (section 6). What it needs to pay
   after cost (S9 averages): ATM floor 20 → winners +21.4, losers ≈ −10, cost ≈ 5.5 → **≈ 49 % of trades must reach
   the floor**; base rate 33 %. ITM floor 15 → winners +16.6, cost ≈ 5 → **≈ 56 %**; base rate 40 %. The gap is
   still ≈ 15 points of hit rate, and only new information (Gate C) can close it.
2. **Decided (7 Dec): measure until Feb 2027, and use the movement forecast now as a NO-TRADE filter on your own
   trades.** So `volfc.py` and a live readout move forward to D2 (section 8). The readout, every minute
   during the session: forecast 30-min range, its quintile against the last 20 sessions, P(range ≥ 20 / ≥ 30 / ≥ 40),
   and a verdict: **SKIP** in quintiles 1–2 (P(30-min range ≥ 40) ≈ 19–31 %), **OK** in 3–5. Every verdict is logged
   and scored nightly, so after 20 sessions you can see whether it held live (pass: live P(range ≥ 40) in the
   top-3 quintiles ≥ 2× that in the bottom-2, matching S4).
   **Revised (8 Dec):** measured against the last 20 sessions, the quintile rule would SKIP over half of each
   session in the Nov–Dec regime (VIX 15–18) while even its bottom quintile had P(range ≥ 40) ≈ 70 % (found on
   sealed sessions; logged in `data/seal_log.jsonl`). The verdict is now absolute: **SKIP when the forecast
   P(30-min range ≥ 40) < 35 %** — the boundary between S4 quintiles 2 (31 %) and 3 (40 %) on pre-seal data, so
   it keeps the original meaning. The quintile is still logged. Pass after 20 sessions: live P(range ≥ 40) in OK
   ≥ 2× SKIP, judged once SKIP has ≥ 300 minutes; and predicted vs realised P(range ≥ 40) within 5 points.

---

## 11. Reproduce

Scripts in `research/preview/`, Python 3.12 + numpy, pandas, pyarrow,
scikit-learn, lightgbm, psycopg:

| Script | Produces |
|---|---|
| `extract.py <db-url> <out>` | Parquet snapshot (read-only queries) |
| `s1_base.py` | S1 base rates, swings |
| `s2_model.py T S H` | S2 walk-forward (≈4 min, 22 cores) |
| `s3_options.py` | S3 spreads, charges, Δ, decay |
| `s4_vol.py` | S4 realised vs implied, movement forecast |
| `s5_hyp.py` | S5 audit ideas |
| `s6_straddle.py` | S6 straddle and perfect-foresight leg |
| `s7_slices.py` | S7 skill by slice |
| `s8_split.py T20S10H30 …` | S2 direction vs magnitude split |
| `s9_floor_trail.py` | S9 floor-lock-trail exits and day-level comparison |

Limits: S3/S6 use 8 sessions from one high-VIX stretch (two weekly expiries); spreads are at the touch for small
size; decay includes IV drift. Stop-first-on-same-bar biases hit rates slightly down; it applies equally to all
rows. Expiry weekday is approximated (Thu before 1 Sep 2025, Tue after) without holiday shifts. Nothing here is
financial advice.
