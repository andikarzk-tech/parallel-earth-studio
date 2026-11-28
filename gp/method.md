# THE GOLDEN PIPS METHOD (by GoldenPipsID / Andika) - source of truth for every script
A rule-based smart-money approach to trading gold (XAUUSD). Every trade must pass 3 binary gates. YES or NO only - one NO = no trade. Zero exceptions.

## Timeframes
- H4 = main bias. H4 bearish = no buys (H4 bullish = no sells).
- H1 = structure: a Break of Structure (BOS) must be confirmed by a candle CLOSE beyond the level, not just a wick.
- M15 = entry trigger. M5 = precision entries after a rejection on H1/H4.
- Trend filter: SuperTrend on M15, H1 and H4 ("Triple SuperTrend"). Gold: at least 2 of 3 aligned. Other pairs: all 3 aligned.

## Gate 1 - Bias
- H4 SuperTrend in the trade direction; H1 SuperTrend agrees with H4; H1 BOS confirmed by a candle close; D1 not against the trade.
- Buy setup: price already broke the previous high (BOS up), not a double top / lower high. Sell setup is the mirror image.

## Gate 2 - Zone
- A FRESH fair value gap (FVG) or order block (OB) inside the Fibonacci 0.236 - 0.786 retracement of the last impulse.
- The correction into the zone must be gradual, not impulsive.
- FVG status is binary: FRESH = no candle body has entered the gap (valid). PARTIAL = bodies filled less than 50% (valid, needs confirmation). MITIGATED = bodies filled 50% or more (skip, no exception).
- Discount-zone rule: when price sits in an H1/H4 FVG/OB the M15 SuperTrend is usually still against the trade. Waiting for it to flip ruins the risk-reward. So if H4 + H1 agree, the M15 may disagree IF either (A) at least 2 M15 FVGs form inside the zone, or (B) an M5 change of character (CHoCH) closes in the zone.

## Entry trigger (multiple-FVG rule)
- Wait for at least 2 FVGs to form on M15 inside the H1/H4 zone. Multiple FVGs = footprints of institutional accumulation.
- Pending order only (limit order) at the lowest M15 FVG plus a 2-pip buffer (gold: 1 pip = 1.00). No market orders.
- After a rejection at an H1/H4 zone: drop to M5, wait for at least 2 M5 FVGs, limit order at the lowest M5 FVG plus buffer.

## Stop loss
- At the swing-low ORIGIN of the lowest FVG: the swing low that formed right before the impulse candle that created the gap.
- That origin must sit inside or near the H1/H4 zone. If it is far outside, skip the setup.
- Logic: if price breaks the origin, the gap is invalid - real institutional interest was not there.

## Targets and management
- TP1 = the nearest swing high (liquidity). TP2 = Fibonacci 1.618 extension. Always full close, no partial closes.
- Minimum risk-reward 1:1.5, checked before the setup counts as valid.
- Move the stop to break-even at 60% of the way to target, then trail behind M15 swings.
- Invalidation: H4 SuperTrend flips against the trade, or an H1 CHoCH is confirmed.

## Gate 3 - Execution
- No high-impact news within 60 minutes. After a single release wait 30 minutes; after stacked releases (NFP, FOMC, GDP + PCE) wait 60-90 minutes and a settled candle.
- No active major geopolitical headline (war escalation, big negotiations) - wait at least 30-60 minutes after a headline.
- Fewer than 2 losses today. Mental state at least 7/10.

## Risk rules
- 2 losses in a day = stop, computer off. Monthly drawdown limit 8-10%; hit it = stop until next month.
- Pre-session check: mental state, sleep, today's P&L, news, market condition (trending / ranging / high volatility).
- Post-trade (5 minutes): which gates passed, win or loss, was any rule broken.
- Zero Exception Policy: no "almost valid", no "this one is too good to skip the rule". Rules exist to be followed, not worked around. Test any rule change for a full month before trusting it.

## Momentum confluence (optional)
- Stochastic oversold zone + fresh FVG = extra confidence for Gate 2. A bullish cross inside the oversold zone + 2 FVGs = strong confirmation. A cross outside the zone = ignore. Never place orders at indicator levels.
