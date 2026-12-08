# Indicator audit: buy/sell rules on main2, replayed on Mon 7 Dec 2026

**How this was measured.** Every engine on branch `main2` (commit c382519) was replayed on the dev DB at
1m, 3m and 5m over one year of NIFTY 50 1m bars (2025-12-08 → 2026-12-07), the same history the chart
uses. Default settings throughout. NVS VWAP is weighted by futures volume (the app default). The UI-only
rules (pop-ups) were ported line by line from `web/src/indicators/*.ts` and run on the same bars.
Script: scratchpad `audit_dec7.py` (not committed). **All times are IST bar start**. A signal is known at the
bar's close (+1/+3/+5 min) and is entered at the next bar's open.

**The day.** Open 25,726.9, high 25,856.05, low 25,677.0, close 25,845.65. Previous close 25,698.9. Opening
range (09:15–09:30) 25,688.4–25,789.2. Price stayed inside that range from about 09:45 to 14:40, swinging
about 120 points, then broke out upward after 14:45. A choppy range day like this is hard for every
trend rule below.

> None of these rules has a tested edge (see `docs/STATE.md`). "Triggered" means the rule fired, not that the
> trade was good.

---

## 1. What makes each rule fire

### A. Rules that say BUY / SELL

| # | Rule | Where you see it | BUY when (all must be true) | SELL = mirror |
|---|------|------------------|-----------------------------|---------------|
| A1 | **NVS Scalper** `pine.nvs_scalper` | Chart marker + "what to buy" badge, on any timeframe | close > VWAP · EMA9 > EMA21 · RSI(14) ≥ 60 **and** RSI was < 60 on at least one of the previous 3 bars (a fresh cross) · close is 0.25–1.6 ATR above VWAP · the gap to VWAP grew ≥ 0.35 ATR over 3 bars · green candle · close in the top 40 % of the bar | below VWAP, EMA9 < 21, RSI ≤ 40 and was > 40 recently, 0.25–1.6 ATR below, falling ≥ 0.35 ATR, red, close in the bottom 40 % |
| | *NVS gates (both sides)* | | bar ends 09:30–14:45 · ≤ 3 VWAP crossings in the last 20 bars (chop filter) · at least 30 bars of warm-up and 5 bars into the session · fewer than 6 trades today · day loss not past −3R · at least 2 bars since the last exit · no open trade | |
| | *NVS trade filters* | | stop = bar low, widened to at least 0.7 ATR · skip if the candle's own stop is wider than 1.8 ATR · skip if 1.5 × risk < 2.5 × cost (cost 2.5 bps ≈ 6.4 pts, so **risk must be ≥ ~10.7 pts**) | |
| A2 | **NVS + 50-day trend** (pop-up) | Pop-up, **5m chart only** | an NVS 5m BUY **and** the previous official close is above the average of the last 50 closes → "paper buy CE"; else "against the trend · skip" | NVS 5m SELL and previous close below the 50-day average |
| A3 | **Opening-range breakout** (pop-up) | Pop-up and OR lines on 1m/3m/5m/15m | first 15-minute bar after 09:30 that **closes above** the 09:15–09:30 high, ending by 13:45, once per day; skipped if the stop would be wider than 2.5 × the 15m ATR | first 15m close below the range low |
| A4 | **Balu pressure** `pine.balu_zone` (press_buy / press_sell) | Circle marker + "what to buy" badge | the bar has ≥ 3 one-minute sub-bars · their total effort (range) ≥ 1.3 × the 20-bar average · imbalance ≥ +0.50 (sub-bars closing near their highs) · price is **at a demand zone** | imbalance ≤ −0.50 at a supply zone |
| A5 | **Balu v3** `research.balu_v3` | Marker "⚡ Buy CE/PE" or "NO TRADE" + badge | a bar dips below a fresh level (yesterday's low or the opening-range low) and **closes back above it**, while touching a Balu demand zone · the **next** bar is green, closes above the sweep bar's close and stays above its wick · there is an untouched level above to aim for · reward after a 3-pt cost ≥ 1.5 × risk (stop = wick − 2 pts) | the same at yesterday's high / OR high with a supply zone |
| A6 | **Research engine** `research.distance_entry_v1` | Research page only (not on the live chart) | 4 variants, fixed 10-pt target / 12-pt stop, 10-bar time exit, entries 09:30–14:45: **ema_gap_reexpansion** (the EMA9–EMA21 gap starts widening again and close > EMA9) · **ema_aligned_…** (same, and EMA9 > EMA21) · **anchor_cross_ema_order** (close crosses up through the session average while EMA9 > EMA21) · **armed_resumption** (a 2–5 bar pullback in an EMA uptrend, then a close above the pullback's high within 5 bars; skipped if that stop is > 12 pts) | mirror |

### B. Rules that only warn or describe (no BUY/SELL)

| Rule | What fires it |
|------|---------------|
| Balu regime flip (`regime_bull` / `regime_bear`) | close moves more than 0.25 ATR above (below) the session VWAP ("golden line") and that line's 5-bar slope is not against it |
| Balu divergence | a new swing high (low) with a lower (higher) cumulative-delta reading than the last one |
| Balu sweep (x-cross) | a wick through a zone edge with a close back inside, confirmed when a close within 3 bars passes the sweep bar's high (low) |
| Zone "Get ready / held / broke" pop-ups | a close inside a demand (supply) zone arms a 6-bar watch; a close above the last 3 bars' high (below their low) = **held**; a close past the zone's far edge = **broke**. **3m and 5m only** (switched off on 1m) |
| Market state (C23 box and pop-ups) | 3 price checks: vs previous close, vs the opening range, vs futures-weighted VWAP. 2+ agreeing = BULLISH/BEARISH, held 10 minutes before the box changes. Minute-based |
| Ladder zones, Futures VWAP, Flow candles | Display only: lines, zones and candle colours. No signals |

---

## 2. What fired on 7 Dec

| Rule | 1m | 3m | 5m |
|------|----|----|----|
| **A1 NVS** | **1 BUY** at 12:32 (close 25,757.2; entry 25,757.5; stop moved to break-even at 12:38; **out at 12:39, +0.05R**) | **0** | **1 BUY** at 09:35 (close 25,788.8; entry 25,788.15 at 09:40; **stopped in the same bar at 25,767.95, −1.28R, −20 pts**) |
| **A2 NVS + trend pop-up** | not shown on 1m | not shown on 3m | **1** at 09:40: "paper buy CE" (previous close 25,698.9 was well above the 50-day average ≈ 23,950, so it counted as with the trend) |
| **A3 Opening-range breakout** | **1 BUY** (same on every timeframe): the 09:30–09:45 15m bar closed at 25,791.0, **1.8 pts** above the OR high of 25,789.2 → pop-up at 09:45 "paper buy CE", risk 84 pts. No SELL: no 15m close went below 25,688.4 | same | same |
| **A4 Balu pressure** | **0** (cannot fire on 1m, see §3) | **0** | **0** |
| **A5 Balu v3** | **0 trades**. 1 NO TRADE: OR-low sweep at 12:18, the 12:19 bar did not confirm | **0**, nothing to judge | **0 trades**. 2 NO TRADE: OR-high sweep at 09:35 (SELL side), the 09:40 bar went higher. OR-low sweep at 12:15, the 12:20 bar went below the wick |
| **A6 Research** (paper, 10/12 pts, no cost) | gap: 31 trades, −120 pts · aligned: 17, −90 · anchor: 16, −84 · armed: 2, −2 | gap: 14, −14 · aligned: 7, +4 · anchor: 12, −78 · armed: 0 | gap: 10, +34 · aligned: 3, +8 · anchor: 9, −42 · armed: 0 |
| Balu regime flips | 26 | 15 | 12 |
| Balu divergence | 8 | 3 | 1 |
| Balu sweeps | 4 (3 supply, 1 demand) | 2 demand (12:21, 13:21) | 0 |
| Zone watch pop-ups | (off on 1m) | 24 get-ready, **7 held**, 12 broke | 10 get-ready, **5 held**, 5 broke |
| Market state (box) | BULLISH at 09:41, 11:10, 12:41, 14:54 · NO CLEAR DIRECTION at 10:03, 11:45, 14:24 · **never BEARISH, never CONFLICT** (36 raw flips, 7 shown). The same on every timeframe | | |

**Why the others did not fire**
- **NVS 3m**: RSI on 3m never made a fresh cross of 60 (or 40) while the other conditions held. It peaked at 59.0 (see §4).
- **NVS SELL (all timeframes)**: whenever price fell well below VWAP on 1m, it was already more than 1.6 ATR away (too stretched) or the stop was too small to beat costs. On 3m and 5m, EMA9 stayed above EMA21 during the dips.
- **ORB SELL**: the lowest 15m close (10:00, 25,715.65) stayed 27 pts above the OR low.
- **Balu pressure**: the strong buying bars (5m 12:20, 12:30, 14:45, 14:55) happened **at a supply zone**. The rule only counts buy pressure at a demand zone. At the demand zones, the buying was not big enough.
- **Balu v3**: price never came near yesterday's low (25,457). It took out yesterday's high (25,802.65) late in the day by **closing above it**. That is a breakout, not a sweep-and-reclaim, so v3 ignores it by design.

---

## 3. Does the timeframe (1m / 3m / 5m) change the rules?

**Yes, for every engine on the chart. No, for the two minute- or 15m-based pop-ups.**

| Rule | Effect of the timeframe |
|------|-------------------------|
| NVS | Every threshold is measured in the **chart timeframe's ATR**, RSI and EMAs (1m ATR was 7–16 pts on 7 Dec, 5m was ~30). The cost filter is in **fixed points** (risk ≥ ~10.7), so on 1m it blocks most otherwise valid setups. On 5m it almost never matters. "Max 15 bars" and "2-bar cooldown" also mean 15/45/75 min and 2/6/10 min. The 20-bar chop filter covers 20 min on 1m but 100 min on 5m |
| NVS + trend pop-up | **5m only**. It was tested on 5m, so the pop-up does not appear on 1m or 3m even when NVS fires there |
| ORB | **Identical** on 1m/3m/5m: it always rebuilds 15m bars. Only the line drawing changes |
| Balu pressure | Needs 1-minute sub-bars **inside** the chart bar, so **on 1m it is switched off** (panel shows "n/a"). On 3m there are exactly 3 sub-bars, the minimum. On 5m there are 5 |
| Balu zones / regime / sweeps | Zones come from chart-timeframe swing points, so 1m has many small zones and 5m fewer, wider ones. Regime uses a 0.25 ATR dead band, so 1m flips far more (26 vs 12 on 7 Dec) |
| Balu v3 | The opening range is always 15 minutes, but a "sweep" needs the wick through and the close back **in the same bar**. A longer bar is more likely to contain both. On 3m both levels were closed through by 1–2 pts (a break), so v3 saw nothing |
| Zone watch pop-ups | Off on 1m. The 6-bar watch lasts 18 min on 3m and 30 min on 5m |
| Research engine | Target/stop are fixed points (10/12), so on 5m one bar often spans both and the stop is assumed first. Results across timeframes are not comparable. It was designed and tested on 1m |
| Market state | Minute-based: **identical** on every timeframe |

---

## 4. Near misses by timeframe: rules that almost fired

The NVS gates (time window, chop, trade count, warm-up) were all passing in every row below. "Missed by" is
the one or two conditions that failed.

### 1m

| Time | Rule / side | What passed | Missed by |
|------|-------------|-------------|-----------|
| 11:01 | NVS BUY | **all 9 conditions** | candle stop 20.5 pts > 1.8 ATR limit (18.6): bar too long |
| 11:30 | NVS SELL | **all 9 conditions** | cost filter: risk 8.4 pts < 10.7 needed |
| 13:12 | NVS SELL | **all 9 conditions** | cost filter: risk 8.3 < 10.7 |
| 13:17 | NVS SELL | **all 9 conditions** | cost filter: risk 8.2 < 10.7 |
| 14:44 | NVS BUY | **all 9 conditions** | cost filter: risk 9.5 < 10.7 (the breakout started right after) |
| 11:38 | NVS SELL | 8 of 9 | RSI 40.7 (needs ≤ 40), and cost filter |
| 11:39 | NVS SELL | 8 of 9 | close at 45 % of the bar (needs ≤ 40 %), and cost filter |
| 13:18 | NVS SELL | 8 of 9 | close at 41 % of the bar (needs ≤ 40 %), and cost filter |
| 10:24 | NVS BUY | 8 of 9 | only 0.16 ATR above VWAP (needs 0.25) |
| 12:44 | NVS BUY | 8 of 9 | 2.01 ATR above VWAP (max 1.6), and risk 10.3 vs 10.7 |
| 09:36–11:02, 12:53–12:54 | NVS BUY (×6) | 8 of 9 | too stretched: 2.0–2.4 ATR above VWAP |
| 10:11–12:17 | NVS SELL (×12) | 8 of 9 | too stretched: 1.7–5.1 ATR below VWAP |
| 12:18–12:19 | Balu v3 BUY | OR-low swept at a demand zone | confirm bar failed |
| — | Balu pressure | — | cannot fire on 1m |

### 3m

| Time | Rule / side | What passed | Missed by |
|------|-------------|-------------|-----------|
| 12:42 | NVS BUY | 7 of 9 | **RSI 59.0** (needs 60) and speed 0.349 ATR (needs 0.35): the closest 3m call |
| 12:36 | NVS BUY | 7 of 9 | RSI 58.8 and close at 59 % of the bar (needs 60 %) |
| 13:12 | NVS BUY | 7 of 9 | RSI 55.4 and speed 0.34 |
| 12:33, 12:39, 12:51 | NVS BUY | 7 of 9 | RSI 57.5–58.5 plus EMA order / red candle / speed |
| 09:27, 13:15 | NVS SELL | 7 of 9 | EMA9 still above EMA21, RSI 46–48 |
| 13:51 | Balu pressure BUY | at demand, imbalance +0.57 | effort only 1.07 × average (needs 1.3) |
| 14:12 | Balu pressure BUY | at demand, imbalance +0.74 | effort 0.90 × average |
| 12:18 | Balu v3 BUY | — | bar **closed 1.65 pts below** the OR low (25,686.75 vs 25,688.4): a break, not a sweep |
| 09:36 | Balu v3 SELL | — | bar **closed 0.95 pts above** the OR high: a break, not a sweep |

### 5m

| Time | Rule / side | What passed | Missed by |
|------|-------------|-------------|-----------|
| 13:10 | NVS BUY | 7 of 9 | RSI 54.2 and speed 0.03 ATR |
| 11:30 | NVS BUY | 7 of 9 | RSI 52.8 and the gap to VWAP shrinking |
| 10:10 | NVS SELL | 7 of 9 | EMA9 3.1 pts above EMA21, RSI 44.9 |
| 09:55, 10:00, 13:15 | NVS SELL | 7 of 9 | EMA9 above EMA21, RSI 47–52 |
| 12:20, 12:30, 14:45, 14:55 | Balu pressure BUY | effort 1.3–1.6 ×, imbalance +0.51 to +0.77 | **at a supply zone**, not demand (setting "pressure at zones only") |
| 12:15 | Balu pressure BUY | at demand, effort 1.38 × | imbalance −0.46 (sellers, not buyers) |
| 09:35 | Balu v3 SELL | OR high swept by 3 pts and closed back 0.4 pts under it | 09:40 bar closed higher (no confirm) |
| 12:15 | Balu v3 BUY | OR low swept by 0.35 pts at a demand zone | 12:20 bar dipped below the wick |

### Every timeframe
- **ORB SELL**: the 10:00 15m close was 27 pts above the OR low.
- **ORB BUY** fired by a margin of only 1.8 pts.

---

## Takeaways

1. **1m is the noisiest.** NVS passed all of its conditions five times and was stopped only by "stop too wide" or
   "target too small for costs". Those cost guards are doing their job: a 1m stop of 8 pts cannot pay a ~6-pt
   round trip.
2. **On 5m the one NVS BUY (09:35) was stopped out in its entry bar**, and the pop-up called it with the
   trend. That BUY, and the ORB BUY at 09:45, both came at the top of the opening range just before a
   drop of 80–120 points (to 25,715 by 10:00, and to 25,677 at 12:18).
3. **3m produced no trade signal from any engine**. The nearest was an NVS BUY at 12:42 that missed by
   1 RSI point.
4. Balu pressure saw real buying four times on 5m, but **at supply zones**, where the rule ignores it by
   design.
5. The market-state box stayed BULLISH or NO CLEAR DIRECTION all day, correctly never bearish on a day that
   closed +147 pts. As noted in STATE, it describes the market and does not predict.

**Caveats.** These are replays of today's code on today's stored bars. A live session can differ slightly if the
collector was restarted mid-day, or if bars arrived late. The research-engine numbers ignore costs.
