# Audit of the Auditor's Report (auditor.md) against indicator-audit-2026-12-07.md

Audience: software developers. Scope: validate the auditor's analysis, correct it, and give an executable plan for finding repeated +15 to +20 point NIFTY moves tradable with options.
Hardware budget: Linux, i7, RTX 4050 6 GB, 32 GB RAM. Data: Kite (ticks via websocket, historical candles).

## 0. Verdict

The auditor's **diagnosis is correct** (indicators describe state, not forward outcome; correlated inputs; costs; index != option premium; no regime layer). The auditor's **prescription is too large and too generic** (about 40 new files, six layers, six phases) and it **never measures anything**. It leaves the user's one concrete requirement (+15 to +20 points, multiple trades per day) as an open question. Fix: do ONE measurement first (base rate of +15/-10 outcomes on your 1 year of 1m bars), then use the existing engines as candidate generators and let a small model decide take/skip.

## 1. Where the auditor is correct (and why)

| # | Auditor point | Why it is valid (evidence from the audit file) |
|---|---|---|
| 1 | Indicators show existing conditions, not future profit | The 7 Dec audit states "None of these rules has a tested edge"; "Triggered" means fired, not good. NVS 5m BUY at 09:35 was stopped in its entry bar (-1.28R). |
| 2 | Correlated indicators give false confirmation | NVS needs close>VWAP, EMA9>EMA21, RSI>=60, VWAP-gap growth, green candle: all are functions of the same price path. Balu regime is also price-vs-VWAP. |
| 3 | Late entries | NVS 5m BUY and ORB BUY both came at the top of the opening range, before an 80-120 pt drop. ORB fired with only 1.8 pts margin. |
| 4 | Regime classification needed | The day was a range (about 120 pts, 09:45-14:40). Every trend rule fired badly or did not fire. |
| 5 | Costs decide edge | The audit's own cost filter is 2.5 bps (about 6.4 pts) and blocks 1m setups. |
| 6 | Index move != option premium move | Correct. Premium depends on delta, theta, IV, spread. |
| 7 | NO TRADE is a valid output | Balu v3 already does this. |
| 8 | Walk-forward, purging, calibration, label-first | Standard and correct. Overlapping 15-min labels from consecutive minutes are highly dependent. |
| 9 | Keep existing indicators as features | Correct, avoids a rewrite of data collection and UI. |
| 10 | Start with logistic regression, then GBM | Correct ordering. |

## 2. Where the auditor is wrong, weak or missing

| # | Issue | Why it matters | Fix |
|---|---|---|---|
| C1 | **Inconsistent cost.** Auditor's example uses 3 pts; the system's own filter uses about 6.4 pts. | Break-even win rate changes a lot (see table 3). | Use one cost model, from `transaction_costs.py`, in points, per product (index vs option). |
| C2 | **Never computes the base rate.** No count of how often +15 before -10 happens in the 1-year data. | Without it, every later step is guesswork. This is the answer to "can we find multiple +15 to +20 moves". | Step 1 below. About 94k 1m bars; runs in seconds. |
| C3 | **Leaves the key requirement as a question.** Asks if +15 is index or premium. | Blocks work. | Decide now: define the target on the **underlying** (+15/+20 pts), and convert to premium in the option layer. ATM delta about 0.5 means about 7-10 premium pts before theta and spread. Verify live with the chain. |
| C4 | **Over-engineered.** Six layers, about 40 files, six phases, dashboards, before any evidence of edge. | Months of work with no go/no-go gate. | Gate: build only labeler + baseline + walk-forward. Proceed only if out-of-sample net EV > 0. |
| C5 | **Throws away the existing engines' role.** Says "make them features" but does not give a way to evaluate what they already do. | Quickest honest test is meta-labeling (section 5). | Log every raw engine signal (including near misses in audit section 4) and label it. |
| C6 | **Ignores a defect found in the audit.** The 50-day trend filter (A2) compared a 25,699 close with a 23,950 average. In a year-long uptrend this is almost always "with trend", so it filters nothing. | A filter that is always true is not a filter. | Replace with intraday-relevant regime (VWAP slope, efficiency ratio, OR position) and measure its pass rate. |
| C7 | **Ignores timeframe-dependent thresholds.** NVS cost filter is fixed points but ATR scales with timeframe; 5m ATR is about 30 pts, above the 15-20 pt target. | On 5m a +15 pt target is inside one ATR, so a stop at 0.7 ATR already exceeds the target. Rules and target are mismatched. | Parameterize in points and in time horizon, not bars. Use 1m decision points with a 10-30 min horizon. |
| C8 | **Same-bar ambiguity handled vaguely** ("lower-timeframe data where available"). | Kite does not give historical ticks. | Conservative rule: stop first if both touched. For future data, record live ticks from now (section 4). |
| C9 | **No multiple-testing control.** Many rules x many params x 3 timeframes on one year of data. | Some will look profitable by chance. | Fix hypotheses before testing, report number of variants tried, hold out the last 2-3 months untouched. |
| C10 | **Option data assumptions are optimistic.** Phase 4 assumes historical bid/ask and option chains. | Kite historical API gives candles (OHLC, volume, OI) for live contracts, no historical bid/ask; expired contracts are not generally retrievable (verify in your Kite plan). | Start recording option ticks with depth now. Until then, estimate option P&L with a delta/theta model plus a conservative spread assumption, and label results "modelled". |
| C11 | **Dashboard example shows 68%/24%.** Even labelled illustrative, a probability readout invites trust before calibration. | Misleading. | Show "UNCALIBRATED" until the reliability curve passes. |
| C12 | **Timeouts, ignored by 2-outcome EV, are noted but not sized.** | With 15-min horizon many outcomes are timeouts. | Report timeout rate and mean timeout P&L explicitly. |
| C13 | **Effective sample size not discussed.** | 94k rows are not 94k independent samples. | Report effective N (distinct days, non-overlapping events). Use day-blocked CV. |

## 3. Break-even maths (use as the acceptance gate)

Break-even win probability p = (stop + cost) / (target + stop), ignoring timeouts.

| Target / Stop | Cost 3 pts | Cost 6.4 pts |
|---|---|---|
| 15 / 10 | 52.0% | 65.6% |
| 20 / 10 | 43.3% | 54.7% |
| 20 / 8 | 39.3% | 51.4% |
| 15 / 8 | 47.8% | 62.6% |

Takeaway: with the system's real cost (about 6.4 pts) a 15/10 setup needs about 66% hit rate, which is unrealistic. Prefer 20 target with 8-10 stop, and cut cost (trade options at liquid strikes, use limit orders, fewer but better trades). Note the cost figure is a pending decision: confirm whether 6.4 pts is index-equivalent round trip for options.

## 4. Action plan (precise, ordered, with gates)

### Step 1. Base-rate study (1 day of work, CPU only)
- Input: 1y of NIFTY 1m bars from the dev DB.
- For every 1m bar 09:30-14:45, label long and short with a **triple barrier**: target T in {15, 20}, stop S in {8, 10, 12}, horizon H in {10, 15, 30} min. Entry at next bar open. Both-touched-in-one-bar = stop first.
- Output CSV: date, time, side, T, S, H, outcome (TARGET/STOP/TIMEOUT), MFE, MAE, minutes_to_exit.
- Report per (T,S,H): hit rate, timeout rate, EV gross, EV net at cost 3 and 6.4, count of distinct days with at least one hit, hits per day distribution.
- **Gate A:** unconditional hit rate must be close to the break-even in section 3 at some setting. If not, edge must come from conditioning; continue to step 2. If hit rate is far below, stop and re-define target/stop.

### Step 2. Candidate-event log from existing engines
- Run all engines (NVS, ORB, Balu pressure, v3, research variants, plus near misses from audit section 4) over 1y and store every event with all gate values (not just pass/fail) and the step 1 labels.
- Do not change engine logic. Add only a logger.

### Step 3. Meta-labeling model (take/skip)
- Features known at decision time: distance to VWAP (pts and ATR), VWAP slope, EMA gap and slope, RSI, ATR (1m and 15m), efficiency ratio (net move / path length, 30 bars), VWAP crossings, position in OR, distance to previous day high/low, time of day, relative volume vs same time-of-day, futures volume delta, day-of-week and expiry-day flag, overnight gap.
- Model: logistic regression (baseline), then LightGBM with shallow trees (max_depth 3-4, min_child_samples large). CPU is enough; 32 GB RAM is plenty.
- Validation: day-blocked walk-forward (train 6 months, test next month, roll). Purge 30 min around boundaries. Last 2-3 months fully untouched until the end.
- Calibrate (isotonic, on a separate fold). Report Brier, reliability curve, effective N.
- **Gate B:** out-of-sample net EV > 0 at cost 6.4 pts, positive in at least 60% of test months, not dependent on top 3 days, beats a random-entry baseline with the same time-of-day distribution.

### Step 4. Start recording what you cannot buy later (do this immediately, in parallel)
- Subscribe via Kite websocket in full/depth mode to: NIFTY futures (current month), NIFTY spot, ATM +/- 5 strikes CE/PE of the nearest weekly expiry. Re-subscribe at strike roll.
- Store raw ticks to Parquet (zstd), partitioned by date, using a separate writer process with a bounded queue. Typical volume is a few GB per month; fits easily on a laptop SSD. Use DuckDB for queries.
- Capture: timestamp, last price, volume, OI, 5-level bid/ask, so spread, depth imbalance and tick delta can be computed later.
- Check Kite's subscription limits and your plan's data terms.

### Step 5. Option layer (after Gate B)
- Convert underlying signal to a contract: choose the strike with delta about 0.45-0.55 and spread under a threshold (for example under 1 pt or 0.5% of premium; tune from recorded data).
- Model premium P&L = delta*dS + 0.5*gamma*dS^2 - theta*dt +/- vega*dIV, with exits at bid. Replace with measured data once 2-3 months of option ticks exist.
- Gate C: paper-trade 4-8 weeks, compare realized vs modelled.

### Step 6. Paper trading and monitoring
- Log every prediction with time, probability, quote at signal, quote at exit. Monthly calibration check. Kill switch at daily loss limit.

## 5. New ideas to find multiple +15 to +20 pt moves

All fit the hardware: 1m data is small, ticks are streamed and stored, training is CPU.

1. **Meta-labeling on existing engines** (step 3). Engines propose, model disposes. Directly addresses "NVS passed all 9 conditions but was blocked by cost" cases: the model decides whether the setup has enough room instead of hard thresholds.
2. **Expected-move gate.** Take trades only when the expected remaining range is at least 2x the target. Estimate from realized volatility over the last 30-60 min versus the same time-of-day historical average, and from the ATM straddle price (once option ticks exist). It would have said "no" to 7 Dec's 09:45-14:40 chop for trend rules.
3. **Volatility-compression to expansion trigger.** Compression = 15-bar range in the bottom 20% of its 20-day percentile. Trigger on first 1m bar with range over 1.5x median and volume spike, direction by break of the compression box. Low trade count per setup but many per month; label with step 1.
4. **Both-sides (long strangle-like) trigger on breakouts.** On compression, place the plan for either direction with a stop at the opposite side of the box; only enter on the break. This removes the need to predict direction.
5. **Futures order-flow features from ticks.** Tick-rule signed volume, bid/ask depth imbalance, and trade-size bursts in NIFTY futures often move before the index candle does. Needs step 4 recording; then add as features. This is the most plausible source of new information beyond price-derived indicators.
6. **Option-chain flow features.** Change in OI and volume at ATM +/- 3 strikes, put-call volume ratio change over 5 min, IV skew change. Use as features, not signals.
7. **Time-of-day edge map.** Compute hit rate by 15-minute slot and day-of-week. Many intraday edges are concentrated in 2-3 windows (open, post-lunch, last hour). Restrict trading to windows that pass Gate A/B.
8. **Multi-day regime context.** Overnight gap, previous day range vs 20-day average, and distance to previous day high/low as features: on 7 Dec price closed above yesterday's high late in the day, which Balu v3 ignores by design (breakout, not sweep). Add a "previous-high breakout" label to test whether that is a missed class.
9. **Small neural sequence model (optional, last).** A 1D-CNN or GRU on the last 60 1m bars plus the above features runs comfortably on a 6 GB GPU (under 1 GB VRAM). Only try after GBM; keep only if it beats it out-of-sample.
10. **Position sizing for multiple trades.** Cap at N trades per day, 2 consecutive losses stop the day, scale in only after the first trade reaches +50% of target. This keeps multiple-trade frequency without compounding drawdown.

## 6. Developer task list

| ID | Task | Output | Done when |
|---|---|---|---|
| T1 | `label_triple_barrier.py` | CSV/Parquet of labels | Unit test: known synthetic bars give expected TARGET/STOP/TIMEOUT; same-bar = stop |
| T2 | `base_rate_report.py` | Table by T,S,H,cost | Matches section 3 maths on synthetic data |
| T3 | Engine event logger (no logic change) | Parquet of all signals and near misses with gate values | Row count matches the audit script on 7 Dec |
| T4 | `features.py` (point-in-time) | Feature table | Leakage test: recompute with data truncated at t gives identical features at t |
| T5 | Walk-forward + calibration harness | HTML/MD report | Reports effective N, Brier, reliability, monthly net EV |
| T6 | Tick recorder (futures + ATM options, depth) | Parquet by date | Runs a full session with no dropped queue; CPU under 15% of one core |
| T7 | Unified cost model in points | One function used by all engines and research | Same number in audit, research and filters |
| T8 | Replace the A2 50-day filter | New intraday regime filter | Pass rate reported (should not be near 100%) |
| T9 | Option P&L simulator (modelled) | Premium path from underlying + greeks | Within a tolerance of recorded option candles |

## 7. Risks and honest limits

- A +15 to +20 pt target is a goal, not evidence of edge. Gate A/B decide.
- One year of 1m bars is about 245 sessions; effective sample is far smaller than row count.
- The cost value (6.4 pts) and delta assumptions must be confirmed with real broker charges and live option quotes.
- Kite plan limits, historical option availability and data licence terms should be verified before relying on them.
- Nothing here is financial advice; results are research outputs.
