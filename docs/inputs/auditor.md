NIFTY 50 Statistical Trading System
Strategy Audit, Probability-Based Trading Architecture & Profitability Research

Document: Trading System Redesign
Version: 1.0
Reference branch: main2
Reference commit: c382519
Historical audit: 7 December 2026
Primary objective: Develop a statistically validated system for identifying NIFTY CALL and PUT option opportunities.

1. Executive Summary

The current trading system has several indicators and signal engines:

NVS Scalper
Balu Pressure
Balu v3
Opening Range Breakout
VWAP
EMA
RSI
ATR
Market State
Research Distance Entry Engine

Despite having multiple conditions, these engines have not demonstrated a reliable trading edge.

The fundamental issue is architectural.

The system currently identifies combinations of technical indicator conditions. It does not adequately estimate the probability of a profitable future price movement.

The objective should be to transition from:

Indicator-based signal generation

to:

Statistical probability-based trade selection.

The new system should answer:

What is the current market regime?
What is the probability that NIFTY moves upward?
What is the probability that NIFTY moves downward?
What is the probability of reaching a predefined target before a stop?
How long might the movement take?
What is the expected value after transaction costs?
Is buying a CALL or PUT option statistically justified?
Should the system avoid trading?

The system should produce three possible decisions:

BUY CALL
BUY PUT
NO TRADE

A NO TRADE decision is an important feature, not a failure.

Core principle: A trading opportunity should be selected because its historical conditional probability and expected net profitability are attractive, not because several indicators happen to agree.

2. Problems Identified in the Existing Strategies
2.1 Indicators identify existing conditions, not future profitability

Consider the existing NVS BUY conditions:

Close above VWAP.
EMA9 above EMA21.
RSI greater than or equal to 60.
Fresh RSI threshold crossing.
Price between 0.25 and 1.6 ATR above VWAP.
Increasing VWAP distance.
Green candle.
Close near candle high.

These conditions identify bullish market characteristics.

However, they do not establish whether the market has enough remaining upward potential to reach a profitable target.

A bullish trend does not automatically mean that buying at the current price is profitable.

The system needs to estimate forward outcomes.

For example:

Probability of reaching a target within 10 minutes.
Probability of reaching a stop first.
Probability of neither occurring.

These probabilities must be estimated from historical observations.

2.2 Correlated indicators create false confirmation

Many existing indicators use the same underlying NIFTY OHLCV data.

Indicator	Information represented
EMA9/EMA21	Trend
RSI	Momentum
VWAP	Price relative to traded average
ATR	Volatility
VWAP distance	Price displacement
Balu regime	Price relative to VWAP
Golden line	Price reference
Balu pressure	Candle movement and volume characteristics

These indicators are not independent observations.

For example:

EMA9 above EMA21 indicates bullish momentum.
RSI above 60 indicates bullish momentum.
Price above VWAP indicates bullish positioning.
Balu bullish regime indicates bullish positioning.

All four may be responding to the same underlying price movement.

Adding more correlated indicators does not necessarily increase predictive power.

Recommended solution

Organize features into distinct information categories.

Category	Candidate features
Trend	EMA slopes, VWAP slope
Momentum	RSI, ROC
Volatility	ATR, realized volatility
Market structure	Opening range, previous highs/lows
Volume	Relative volume, futures volume
Location	VWAP distance, zone distance
Regime	Trend, range, expansion, reversal

Measure the incremental predictive value of each feature category.

Do not count indicator agreement as independent statistical confirmation.

2.3 Late entries

The December 7 audit showed that NVS and ORB entries occurred near the opening-range high.

The market subsequently reversed.

The current strategy often waits for several confirmations before entering.

By the time these conditions align, much of the initial price movement may already have occurred.

Test alternative entry models:

A. VWAP pullback
Establish a directional trend.
Wait for a pullback towards VWAP.
Observe whether buyers or sellers return.
Estimate the probability of continuation.
Enter only if expected net value is positive.
B. Opening-range breakout retest
Identify the first 15-minute range.
Wait for a confirmed breakout.
Wait for price to retest the breakout level.
Evaluate whether the level holds.
Estimate the probability of continuation.
C. Volatility expansion
Identify a consolidation.
Measure declining or compressed volatility.
Detect range expansion.
Measure relative volume.
Confirm directional movement.
Estimate the probability of reaching the target.

These are research hypotheses, not proven profitable strategies.

2.4 Lack of market-regime classification

A trend-following system performs differently in trending and sideways markets.

The December 7 session was largely range-bound before an afternoon breakout.

The system needs to identify the market environment before selecting a strategy.

Recommended regimes:

Regime	Characteristics	Strategy preference
Bullish trend	Rising VWAP, higher highs, positive momentum	CALL candidates
Bearish trend	Falling VWAP, lower lows, negative momentum	PUT candidates
Sideways	Flat VWAP, repeated crossings, low directional efficiency	Avoid trend entries
Volatility expansion	Range expansion, increasing relative volume	Wait for directional confirmation

The regime classifier should be a separate module.

2.5 Transaction costs

Short-duration trading is highly sensitive to costs.

A strategy can have positive gross expectancy and negative net expectancy.

For example:

Target = 15 points
Stop = 10 points
Win probability = 55%
Loss probability = 45%

Expected value before costs:

EV = (0.55 × 15) - (0.45 × 10)

EV = 3.75 points

If transaction costs are 3 points:

Net EV = 3.75 - 3

Net EV = +0.75 points

A small increase in slippage can eliminate the remaining edge.

All strategy evaluations must use realistic execution costs.

2.6 Underlying index movement is not option premium movement

This is a critical architectural issue.

NIFTY index movement and option premium movement are different.

Option premium depends on:

Underlying movement.
Delta.
Gamma.
Theta.
Implied volatility.
Bid-ask spread.
Liquidity.
Expiry.
Time to expiry.

A 15-point NIFTY movement does not imply a 15-point option premium movement.

The system needs separate underlying-direction and option-outcome models.

3. Proposed System Architecture

The new architecture should contain six major layers.

text
                 NIFTY 50 MARKET DATA
                         |
                         v
                DATA NORMALIZATION
                         |
                         v
                 FEATURE ENGINE
                         |
        +----------------+----------------+
        |                |                |
        v                v                v
      TREND           MOMENTUM         VOLATILITY
        |                |                |
        +----------------+----------------+
                         |
                         v
                MARKET STRUCTURE
                         |
                         v
                REGIME CLASSIFIER
                         |
                         v
                PROBABILITY ENGINE
                         |
              +----------+----------+
              |          |          |
              v          v          v
            CALL        PUT       NO TRADE
              |          |
              +----------+
                    |
                    v
             OPTION SELECTION
                    |
                    v
            RISK MANAGEMENT
                    |
                    v
             EXECUTION ENGINE
                    |
                    v
              TRADE JOURNAL
                    |
                    v
             PERFORMANCE AUDIT

3.1 Data normalization

Input data:

NIFTY 50 one-minute OHLC.
NIFTY futures OHLC.
Futures volume.
Timestamp.
Session information.
Historical option-chain data, when available.

Requirements:

Consistent IST timestamps.
No duplicate candles.
No future data leakage.
Correct handling of missing bars.
Consistent session boundaries.
Properly aligned index and futures data.
3.2 Feature engine

The feature engine calculates descriptive variables.

It must not directly generate BUY or SELL decisions.

Trend features
EMA9.
EMA21.
EMA50.
EMA slopes.
VWAP slope.
Distance from VWAP.
Directional efficiency.
Higher-high and lower-low structure.
Momentum features
RSI.
Rate of change.
Momentum acceleration.
Consecutive directional bars.
Momentum divergence.
Volatility features
ATR.
Realized volatility.
Candle range.
Range expansion.
Volatility compression.
Volatility percentile.
Volume features
Relative volume.
Futures volume.
Volume acceleration.
Directional candle volume.
Volume relative to historical time-of-day averages.
Market-structure features
Opening-range high.
Opening-range low.
Previous-day high.
Previous-day low.
Distance to resistance.
Distance to support.
VWAP position.
Breakout and retest status.
4. Statistical Probability Engine

This is the most important new component.

The probability engine should estimate future outcomes from historical data.

4.1 Historical observation dataset

Create one observation for every eligible one-minute decision point.

Example schema:

Feature	Example
Timestamp	10:35
NIFTY close	25,750
VWAP distance	+18
VWAP slope	+2.4
EMA9 slope	+1.8
EMA21 slope	+1.1
RSI	63
ATR	12
Relative volume	1.45
Opening-range position	85%
VWAP crossings	2
Market regime	Bullish
Future 5m return	Label
Future 10m return	Label
Future 15m return	Label

The feature values must only use information available at the decision timestamp.

Future observations are permitted only for outcome labels.

4.2 Define target and stop labels

For an underlying-index experiment:

Example:

Target: +15 NIFTY points.
Stop: -10 NIFTY points.
Maximum holding period: 15 minutes.

For each historical observation, determine:

Did the target occur first?
Did the stop occur first?
Did neither occur before the time limit?

Possible labels:

text
TARGET_FIRST
STOP_FIRST
TIMEOUT


For a CALL-direction experiment:

text
CALL_TARGET_FIRST
CALL_STOP_FIRST
CALL_TIMEOUT


For a PUT-direction experiment:

text
PUT_TARGET_FIRST
PUT_STOP_FIRST
PUT_TIMEOUT

Important execution assumption

If the target and stop are both touched inside the same one-minute candle, do not automatically assume the target occurred first.

Use lower-timeframe data where available.

Otherwise use a conservative execution assumption and document it.

4.3 Conditional probability

Calculate probability under different market conditions.

Examples:

Condition	Measurement
Price above rising VWAP	CALL target probability
Price below falling VWAP	PUT target probability
Price above flat VWAP	CALL target probability
Opening-range breakout retest	Continuation probability
High relative volume	Directional success probability
Overextended price	Reversal or continuation probability
Sideways regime	Target probability

The objective is to identify which conditions genuinely improve outcomes.

Do not assume a feature is useful simply because it sounds logical.

4.4 Probability calculation

For a historical sample:

P(Target first) = Target-first observations / Eligible observations

For example:

If 680 out of 1,000 comparable historical observations reached the target first:

P(Target first) = 68%

This is an illustrative example.

The actual probability must come from the historical dataset.

4.5 Three-outcome probability model

The system should estimate:

text
P(TARGET_FIRST)
P(STOP_FIRST)
P(TIMEOUT)


These probabilities should approximately sum to 100%.

The timeout outcome is important because a trade that reaches neither target nor stop still has an execution and opportunity cost.

4.6 Expected value

For a simple two-outcome strategy:

EV = (P(win) × Average win) - (P(loss) × Average loss)

Net EV = Gross EV - Trading costs

For a three-outcome strategy:

EV = P(target) × Average target outcome

P(stop) × Average stop outcome
P(timeout) × Average timeout outcome
Costs

The timeout outcome must be measured from actual exit prices.

A strategy should not be selected only because its probability of winning is high.

It should have positive net expectancy.

4.7 Probability calibration

A probability model must be calibrated.

Suppose the model predicts 70% probability on 100 trades.

Approximately 70 of those trades should succeed over a sufficiently large representative sample.

If only 48 succeed, the model is overconfident.

Measure:

Predicted probability.
Actual observed success rate.
Number of observations.
Confidence interval.
Brier score.
Calibration error.
Performance by market regime.

Never present an indicator score as a statistically established probability.

5. Recommended Statistical Models

Start with simple, interpretable models.

5.1 Logistic regression

Recommended first model.

Advantages:

Interpretable.
Fast.
Easy to validate.
Produces probabilities.
Useful as a baseline.

Use it to estimate the probability of target-first outcomes.

5.2 Decision trees

Use decision trees to identify combinations of features associated with successful and unsuccessful outcomes.

Advantages:

Understandable conditions.
Easy to visualize.
Useful for identifying interactions.

Limit tree depth and validate on unseen data.

5.3 LightGBM or XGBoost

Introduce gradient boosting after establishing a reliable baseline.

Advantages:

Can identify nonlinear relationships.
Can model interactions.
Handles mixed feature types.

Risks:

Overfitting.
Parameter sensitivity.
Poor probability calibration.
Unstable performance across market regimes.

Do not select the most complicated model simply because its training accuracy is higher.

5.4 Probability calibration

Evaluate:

Platt scaling.
Isotonic regression.

Fit calibration using data separate from model training.

Calibration must also be evaluated on subsequent unseen periods.

6. Options-Specific Prediction Engine

The system ultimately needs to trade options, not just predict NIFTY direction.

This requires an additional model.

6.1 Model 1: Underlying direction model

Predict:

Probability of upward movement.
Probability of downward movement.
Expected movement magnitude.
Expected movement duration.
Target-first probability.
Stop-first probability.

Input:

NIFTY and futures historical data.

6.2 Model 2: Option outcome model

Predict whether a selected option's executable premium reaches its target before its stop.

Input:

Historical option OHLC or tick data.
Bid price.
Ask price.
Volume.
Open interest.
Strike.
Expiry.
Delta.
Gamma.
Theta.
Implied volatility.
Underlying price.
Time to expiry.

The model must account for the actual executable premium.

6.3 Option selection

The option-selection module should evaluate candidate contracts.

Consider:

Liquidity.
Bid-ask spread.
Premium.
Delta.
Gamma.
Theta.
Implied volatility.
Expiry.
Transaction costs.

Avoid selecting contracts only because they are ATM or closest to the current index price.

6.4 Premium target

If the objective is a 15-point premium gain:

text
Entry premium: Actual executable ask
Target premium: Entry + 15 points
Stop premium: Entry - configured stop


For a long option, model the exit using executable bid prices, not theoretical midpoint prices.

This is necessary to avoid overstating backtest profitability.

7. Proposed Entry Strategies to Research

Test each independently before combining them.

Strategy A: VWAP Pullback

Hypothesis:

A directional market may continue after a pullback towards VWAP.

Candidate conditions:

Established directional regime.
VWAP slope aligned with direction.
Price pulls back towards VWAP.
Momentum stabilizes.
Relative volume supports resumption.

Measure target-first probability.

Strategy B: Opening-Range Breakout Retest

Hypothesis:

A confirmed breakout followed by a successful retest may have better continuation probability than entering immediately at the breakout.

Candidate conditions:

Opening range established.
Breakout close confirmed.
Retest occurs.
Breakout level holds.
Directional momentum remains positive or negative.

Measure continuation probability and adverse excursion.

Strategy C: Volatility Expansion

Hypothesis:

A consolidation followed by volatility expansion may produce directional movement.

Candidate conditions:

Recent volatility compression.
Range expansion.
Increasing relative volume.
Directional price movement.
Sufficient remaining distance to the next structural level.

Measure target-first probability.

All three are hypotheses. Their profitability must be established empirically.

8. Dashboard Design

The current dashboard should evolve from indicator BUY/SELL badges into a probability and expected-value dashboard.

Recommended display:

text
----------------------------------------
       NIFTY STATISTICAL ENGINE
----------------------------------------

MARKET REGIME
Bullish Trend

CALL TARGET PROBABILITY
68%

PUT TARGET PROBABILITY
24%

TIMEOUT PROBABILITY
8%

----------------------------------------

TRADE EVALUATION

Target:               +15 premium points
Stop:                 -10 premium points
Expected holding:     Estimated
Expected net EV:      Calculated
Historical samples:   420
Probability quality:  Calibrated / Uncertain

----------------------------------------

RECOMMENDATION

BUY CALL CANDIDATE

----------------------------------------

RISK CHECK

Option liquidity:     PASS
Bid-ask spread:       PASS
Expected net EV:      PASS
Sample size:          PASS
Market regime:        PASS

----------------------------------------


All values above are illustrative.

The dashboard must distinguish:

Model probability.
Historical win rate.
Confidence interval.
Sample size.
Expected net value.

These are different statistical concepts.

NO TRADE conditions

Return NO TRADE when:

Insufficient historical observations.
Negative expected net value.
Poor probability calibration.
Excessive option spread.
Insufficient liquidity.
Market regime outside the training distribution.
Conflicting model predictions.
Excessive uncertainty.
Daily risk limit reached.
9. Backtesting and Validation

A major requirement is avoiding data leakage and overfitting.

Do not train and evaluate a model on the same observations and call the result profitability.

9.1 Walk-forward validation

Suggested initial approach:

text
Historical dataset
       |
       v
First 6 months
Training
       |
       v
Next 2 months
Validation
       |
       v
Next 1 month
Out-of-sample testing
       |
       v
Move forward one month
       |
       v
Repeat


The exact window sizes should be adapted to the amount of available data.

9.2 Required metrics

For every strategy and model, record:

Metric	Purpose
Number of trades	Sample size
Win rate	Frequency of successful trades
Average win	Profitability of winning trades
Average loss	Cost of losing trades
Gross expectancy	Before costs
Net expectancy	After costs
Profit factor	Gross profit / gross loss
Maximum drawdown	Risk
Average holding time	Time efficiency
MAE	Maximum adverse excursion
MFE	Maximum favourable excursion
Brier score	Probability quality
Calibration error	Probability reliability
Monthly returns	Stability
Regime performance	Market dependence
9.3 Costs and execution

Include:

Brokerage.
Exchange transaction charges.
Securities transaction tax.
GST.
Stamp duty.
SEBI charges where applicable.
Bid-ask spread.
Slippage.
Entry delay.
Exit delay.

Use the applicable historical fee schedule.

9.4 Avoid overlapping observations

If a trade has a 15-minute outcome horizon, observations from consecutive minutes can share much of the same future price path.

This creates dependence between training samples.

Use appropriate chronological validation and purge overlapping label intervals around training/validation boundaries.

9.5 Out-of-sample requirements

Before considering deployment, require:

Positive out-of-sample net expectancy.
Stable results across multiple periods.
Acceptable drawdown.
Reasonable trade frequency.
Calibrated probabilities.
Performance after realistic costs.
No dependence on one exceptional trading day.

One year of historical data is a starting point, not proof of a durable edge.

10. Proposed Codebase Architecture

Retain existing indicator implementations where useful.

Change their responsibilities.

Existing module	New responsibility
NVS	Trend and momentum features
Balu pressure	Volume and candle-pressure features
Balu v3	Market-structure features
ORB	Opening-range features
VWAP	Location and trend features
RSI	Momentum feature
ATR	Volatility feature
Balu regime	Regime-classification feature
Research engine	Historical outcome evaluation
Market State	Market-regime classification

Suggested architecture:

text
src/
|
+-- data/
|   +-- market_data.py
|   +-- futures_data.py
|   +-- option_data.py
|   +-- data_validation.py
|
+-- features/
|   +-- trend_features.py
|   +-- momentum_features.py
|   +-- volatility_features.py
|   +-- volume_features.py
|   +-- structure_features.py
|   +-- feature_pipeline.py
|
+-- regimes/
|   +-- regime_classifier.py
|   +-- regime_validation.py
|
+-- statistics/
|   +-- historical_labels.py
|   +-- conditional_probability.py
|   +-- expected_value.py
|   +-- probability_calibration.py
|   +-- confidence_intervals.py
|
+-- models/
|   +-- logistic_model.py
|   +-- decision_tree_model.py
|   +-- boosting_model.py
|   +-- model_validation.py
|
+-- options/
|   +-- option_selector.py
|   +-- option_pricing_features.py
|   +-- premium_prediction.py
|
+-- execution/
|   +-- entry_engine.py
|   +-- exit_engine.py
|   +-- risk_manager.py
|   +-- transaction_costs.py
|
+-- research/
|   +-- walk_forward.py
|   +-- backtest.py
|   +-- performance_metrics.py
|   +-- trade_journal.py
|
+-- dashboard/
    +-- probability_dashboard.py
    +-- model_monitoring.py


The exact directory layout should be adapted to the current application stack.

Do not introduce unnecessary rewrites of working frontend and data-collection modules.

11. Implementation Roadmap
Phase 1: Existing strategy audit

Objective: Establish the actual performance of existing engines.

Tasks:

Audit NVS trades.
Audit Balu signals.
Audit ORB.
Recalculate realistic costs.
Measure target and stop outcomes.
Calculate MAE and MFE.
Identify market-regime performance.
Identify correlated features.

Deliverable:

A reliable baseline performance report.

Phase 2: Historical probability dataset

Objective: Create a dataset suitable for statistical learning.

Tasks:

Generate historical decision points.
Calculate features.
Generate target-first labels.
Generate stop-first labels.
Generate timeout labels.
Preserve chronological order.
Validate timestamps.
Prevent future data leakage.

Deliverable:

A reproducible historical training dataset.

Phase 3: Statistical model

Objective: Estimate target-first probability.

Tasks:

Build logistic regression baseline.
Build conditional probability analysis.
Test regime-specific models.
Add probability calibration.
Calculate confidence intervals.
Compare performance against random-entry baselines.

Deliverable:

A validated probability model.

Phase 4: Options integration

Objective: Translate underlying predictions into option outcomes.

Tasks:

Obtain historical option data.
Align option and underlying timestamps.
Calculate option features.
Model executable bid/ask prices.
Calculate premium target probabilities.
Estimate costs and slippage.

Deliverable:

An option-specific probability engine.

Phase 5: Live paper trading

Objective: Validate real-time predictions and execution assumptions.

Tasks:

Generate predictions without executing real orders.
Record every prediction.
Record actual bid and ask.
Track target and stop outcomes.
Measure model calibration.
Monitor regime changes.
Compare live results with historical expectations.

Deliverable:

A live paper-trading performance report.

Phase 6: Controlled deployment evaluation

Only consider deployment after sufficient independent validation.

Requirements:

Positive net expectancy.
Acceptable drawdown.
Stable performance.
Reliable probability calibration.
Validated execution assumptions.
Defined daily loss limits.
Monitoring and emergency shutdown capability.
12. Final Design Principles

The redesigned system should follow these principles:

Indicators are features, not independent trading strategies.
Market regime is evaluated before entry selection.
Probability must come from historical outcomes.
Expected value must include transaction costs.
Option premiums must be modelled separately from index prices.
Historical testing must prevent future data leakage.
Model selection must use chronological out-of-sample testing.
Probability estimates must be calibrated.
NO TRADE must be a valid output.
Live paper-trading performance must be monitored.
Every signal and decision must be reproducible.
No strategy should be considered profitable until independent testing demonstrates it.
13. Key Research Questions to Resolve

Before finalizing implementation, establish:

Is the target +15 points in option premium or a 15-point movement in NIFTY?
What stop-loss should be tested?
Is the maximum holding period 5, 10, 15 or 30 minutes?
Is historical option-chain data available?
Is historical bid/ask data available?
Should the model trade only NIFTY?
Should it allow multiple trades per day?
What is the maximum acceptable daily loss?
Should the system prioritize a single high-quality trade or multiple opportunities?
What execution and brokerage assumptions should the backtest use?
14. Final Recommendation

The existing trading setup should not be discarded.

It already contains useful information about:

Trend.
Momentum.
Volume.
Market structure.
Volatility.
Session behaviour.

However, these components should become inputs to a centralized statistical decision engine.

The most important next development is not another indicator or another combination of technical conditions.

It is a reproducible historical probability engine that measures:

Probability of target first.
Probability of stop first.
Probability of timeout.
Expected net value.
Probability calibration.
Performance across market regimes.

Once that engine is reliable, integrate historical options data and build the premium-specific prediction model.

The ultimate objective is not to predict every market movement. It is to identify a small number of opportunities where historical evidence demonstrates a favourable probability and positive expected net value, while avoiding trades where the evidence is insufficient.

A 15-point target is a trading objective, not proof of an achievable edge.

The system must discover whether that objective is statistically achievable after costs, rather than assume that it is.

End of document.
