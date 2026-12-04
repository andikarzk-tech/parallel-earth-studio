# THE GOLDEN PIPS SYSTEM + RESEARCH LOG (by GoldenPipsID) - source of truth for every script
Golden Pips is a gold (XAUUSD) research channel. We test trading ideas on 9.7 years of real XAUUSD data and only keep what survives.
Every number below comes from our own backtests. Scripts may quote ONLY these numbers (or pure math). Never invent other statistics.

## How every idea is tested (the 4 tests)
1. Data: XAUUSD 2017 to 2026 (about 9.7 years), M5 to D1 candles.
2. Real costs: 0.30 dollars per trade (spread + slippage). Many strategies that look good without costs lose money with them.
3. Out-of-sample: rules are chosen on 2017-2022 only, then checked on 2023-2026 data the system has never seen. It must be profitable in BOTH periods (profit factor 1.15 or higher).
4. Random-entry test: the same direction filter, stop and target with RANDOM entries. If random entries do as well, the entry has no edge - the profit came from the trend, not the setup.
Extra: double the costs (0.60) and it must still be profitable.
Honest correction: early on we said "3,000 strategies". Those were 3,000 variations of about 15 ideas. Today: 29 strategy families tested.
Profit factor (PF) = gross profit divided by gross loss. Above 1 = profitable. 1.2 is decent, 1.5+ is strong.

## The system (4 strategies that passed)
- A - H4 trend pullback: trades only with the 6-month trend (daily close vs 126 trading days ago) and the H4 EMA 50/200 direction. Entry on a pullback to the 20 EMA with a bullish candle; skips over-extended moves (more than 1.8 ATR above the 50 EMA). Stop 2 ATR, trailing stop 3 ATR, no fixed target. About 2 trades a month.
- B - M15 24-hour breakout: pending stop order at the 24-hour high (or low) in the H1 EMA 50/200 direction, only when volatility is high enough. Stop 3 ATR, target 1R. Stops after 2 losses a day. About 12 trades a month. PF 1.21, win rate 56%.
- C - Elliott Wave 3 entry (H1): swings found with an ATR zigzag. Wave 1 up, wave 2 retraces 50% to 78.6% of wave 1 and stays above its start. Buy stop at the top of wave 1 (start of wave 3). Stop at the wave 2 low. Target = wave 2 low + 2.618 x wave 1. Only with the 6-month trend and H1 EMA 50/200. PF 1.67, win rate 46%, about 2 trades a month. Beat 300 random-entry simulations (0% did as well).
- D - Turtle 55-day breakout (D1): buy stop at the 55-day high with the 6-month trend. Stop 2 ATR, trailing 3 ATR. PF 3.6 but only about 5 trades a year (small sample - treat with care).
- Combined, 1% risk per strategy, compounded, backtest 2017-2026: 1,000 dollars grew to about 26,200. Max drawdown -20%. 9 of 10 years positive (2021 was -11%). About 16 trades a month in total, very uneven - some months zero.
- Honest context: most of the growth came during gold's 2023-2026 bull run. In calmer years (2017-2022) the average was about 1.4% per month at 1% risk.
- Old system A+B alone: 1,000 to 7,552, max drawdown -16%.

## Risk research
- Risk per strategy 0.5% -> max drawdown about -10%. 1% -> about -20%. 2% -> about -36%. 3% -> about -50%. 5% -> about -73%.
- Above 1.5% risk, drawdown grows much faster than profit. Our cap: 1% per strategy.
- Growing risk slowly: start at 0.5%, step up to 0.75% and 1% only after 3 profitable months; step down after a -10% drawdown.
- Optimizing the weights of each strategy on 2017-2022 did NOT hold up on 2023-2026 (the "best" mix was below average out of sample). Equal weights were more reliable.
- Prop-firm idea: dynamic risk = remaining drawdown room divided by 6 (max 1.5%). It almost never breaches the max loss but grows slower.

## What FAILED (and why)
- Scalping on M5 and M15: 0 of more than 1,400 variations passed. Even with the most optimistic assumptions the best profit factor was about 0.94. A 0.30 cost is 10-20% of a 1-ATR move on M5/M15, and intrabar noise hits tight stops.
- Our own old 3-gate SMC method, coded as strict rules (H1 and M15): profit factor about 0.60. That is why the channel moved from the old method to the tested system.
- Fair value gap (FVG) limit entries on H1/H4: 0 of 48 passed (median PF 0.92).
- Order block limit entries on H1/H4: 0 of 48 passed (median PF 0.78).
- Triple SuperTrend alignment (M15 + H1 + H4): 0 of 27 passed (median PF 0.90).
- Wyckoff spring: 0 of 48 (median PF 0.86). Bollinger mean reversion: 0 of 36 (median PF 0.80).
- Daily pivot breakouts and bounces: 0 of 48 (median PF 0.87). Intraday VWAP cross: 0 of 8.
- NFP straddle (buy and sell stops around the release): 0 of 10 (median PF 0.87).
- Harmonic patterns (Gartley, Bat): no variation passed.
- Range-box breakout on M5: 1 of 510 passed - and that one was just a weaker copy of strategy B. Tighter "squeeze" boxes were WORSE (median PF 0.63).
- Break and retest: PF about 0.97. Breakout + Fibonacci pullback entry: PF about 1.02. Entering after a pullback was worse than entering on the breakout itself.
- RSI(3) dip-buying with a 70% win rate: looked great on 2 years, failed on 9.7 years, even at very low costs.
- London and New York session breakouts, Asian-session drift: failed after costs.
- Seasonality: no hour of the day was profitable after costs. Monthly "best months" had only 9-10 samples - not reliable.
- MACD divergence, momentum, double bottom, head and shoulders: profitable, BUT random entries with the same trend filter did about as well. The profit came from the trend filter, not the pattern.
- Ichimoku (H4): passed most tests but sat at the edge of the random test (5%) and added more drawdown than profit next to strategy A. Rejected.

## Lessons from the research
- A high win rate means nothing without the size of wins and losses (and costs).
- Most "edges" are the trend in disguise - always compare with random entries.
- Wider stops and longer holds survived; tight scalping did not.
- Simple rules + strict testing beat complex discretionary checklists.
- Live forward test: EA v1.07 runs on MT5 with risk caps, a news filter and a prop-firm mode. Real results are reported weekly - wins and losses.
