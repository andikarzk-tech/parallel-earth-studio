"""Real market data for the Golden Pips daily brief: XAUUSD daily candles + this week's high-impact USD news."""
import csv, io, datetime, requests

UA = {'User-Agent': 'Mozilla/5.0 (GoldenPipsBot; +https://www.youtube.com/@goldenpipsid)'}


def _stooq():
    r = requests.get('https://stooq.com/q/d/l/', params={'s': 'xauusd', 'i': 'd'}, headers=UA, timeout=30)
    r.raise_for_status()
    rows = list(csv.DictReader(io.StringIO(r.text)))
    out = []
    for row in rows[-200:]:
        try:
            out.append({'date': row['Date'], 'o': float(row['Open']), 'h': float(row['High']), 'l': float(row['Low']), 'c': float(row['Close'])})
        except (KeyError, ValueError):
            continue
    if len(out) < 60:
        raise RuntimeError(f'stooq returned {len(out)} rows')
    return out, 'XAUUSD spot (stooq)'


def _yahoo():
    r = requests.get('https://query1.finance.yahoo.com/v8/finance/chart/GC=F', params={'interval': '1d', 'range': '1y'}, headers=UA, timeout=30)
    r.raise_for_status()
    res = r.json()['chart']['result'][0]
    q = res['indicators']['quote'][0]
    out = []
    for ts, o, h, l, c in zip(res['timestamp'], q['open'], q['high'], q['low'], q['close']):
        if None in (o, h, l, c):
            continue
        out.append({'date': datetime.datetime.utcfromtimestamp(ts).strftime('%Y-%m-%d'), 'o': o, 'h': h, 'l': l, 'c': c})
    if len(out) < 60:
        raise RuntimeError(f'yahoo returned {len(out)} rows')
    return out, 'Gold futures GC=F (Yahoo)'


def candles(log=print):
    for fn in (_stooq, _yahoo):
        try:
            cs, src = fn()
            log(f'market data: {src}, last {cs[-1]["date"]} close {cs[-1]["c"]:.2f}')
            return cs, src
        except Exception as e:
            log(f'market data {fn.__name__} failed: {str(e)[:150]}')
    return None, None


def news(now_utc, hours=30, log=print):
    try:
        r = requests.get('https://nfs.faireconomy.media/ff_calendar_thisweek.json', headers=UA, timeout=30)
        r.raise_for_status()
        out = []
        for e in r.json():
            if e.get('country') != 'USD' or e.get('impact') != 'High':
                continue
            t = datetime.datetime.fromisoformat(e['date']).astimezone(datetime.timezone.utc).replace(tzinfo=None)
            if now_utc - datetime.timedelta(hours=1) <= t <= now_utc + datetime.timedelta(hours=hours):
                out.append({'time': t.strftime('%H:%M'), 'day': t.strftime('%a'), 'title': e.get('title', '')[:60], 'utc': t.isoformat()})
        log(f'news: {len(out)} high-impact USD events in the next {hours} h')
        return out[:5], True
    except Exception as e:
        log(f'news calendar failed: {str(e)[:150]}')
        return [], False


def atr(cs, n=14):
    trs = []
    for i in range(1, len(cs)):
        h, l, pc = cs[i]['h'], cs[i]['l'], cs[i - 1]['c']
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    return sum(trs[-n:]) / min(n, len(trs))


def ema_last(vals, n):
    k, e = 2 / (n + 1), None
    for v in vals:
        e = v if e is None else v * k + e * (1 - k)
    return e


def brief_data(now_utc, log=print):
    cs, src = candles(log)
    if not cs:
        return None
    ev, ok = news(now_utc, log=log)
    last, prev = cs[-1], cs[-2]
    closes = [c['c'] for c in cs]
    d = {
        'candles': cs, 'source': src, 'date': last['date'],
        'close': last['c'], 'chg': (last['c'] - prev['c']) / prev['c'] * 100,
        'pdh': last['h'], 'pdl': last['l'],
        'wh': max(c['h'] for c in cs[-5:]), 'wl': min(c['l'] for c in cs[-5:]),
        'atr': atr(cs), 'ema20': ema_last(closes, 20), 'ema50': ema_last(closes, 50),
        'events': ev, 'news_ok': ok, 'st': None,
        'regime': (1 if closes[-1] > closes[-127] else -1) if len(closes) >= 127 else 0,
    }
    h1 = intraday(log)
    if h1:
        try:
            d['st'] = structure(h1, log)
        except Exception as e:
            log(f'structure failed: {str(e)[:150]}')
    return d


def money(v):
    return f'{v:,.0f}'


def brief_config(d, now_utc):
    """Fully templated script: every number comes from the data, nothing is invented."""
    import random as _r
    rnd = _r.Random(now_utc.strftime('%Y%m%d'))
    up = d['chg'] >= 0
    when = now_utc.strftime('%A, %B ') + str(now_utc.day)
    c = d['close']
    chg = f"{'+' if up else '-'}{abs(d['chg']):.2f}%"
    ev = d['events']
    st = d.get('st')
    usd = abs(c - c / (1 + d['chg'] / 100))
    move = f"{'jumped' if up else 'dropped'} {usd:,.0f} dollars"
    hooks = [f"Gold just {move}. Buy, sell, or stay out? Our backtested system answers.",
             f"Gold {move} in one session. Here is what a tested system does next.",
             f"{usd:,.0f} dollars in one day. Gold {'ripped higher' if up else 'sank'}. Should you chase it?"]
    _old_hooks = [f"Gold daily brief for {when}. Gold closed the last session at {money(c)} dollars, {'up' if up else 'down'} {abs(d['chg']):.2f} percent.",
             f"Here is what gold is doing on {when}. Last close: {money(c)} dollars, {'up' if up else 'down'} {abs(d['chg']):.2f} percent.",
             f"{when}. Gold finished the last session {'up' if up else 'down'} {abs(d['chg']):.2f} percent at {money(c)} dollars. Let's run the Golden Pips system check."]
    scenes = [{'type': 'hook', 'head': ['GOLD', '*DAILY BRIEF*'], 'big': '$' + f"{c:,.2f}", 'sub': f"{chg} LAST SESSION", 'say': rnd.choice(hooks)}]
    if st:
        reg, ed = d.get('regime', 0), st.get('ema_dir', 0)
        word = 'UPTREND' if (reg == 1 and ed == 1) else 'DOWNTREND' if (reg == -1 and ed == -1) else 'MIXED'
        st['ann'] = []   # no SMC boxes/BOS lines: the system uses trend filters (EMA 50/200 drawn on the chart)
        rtxt = {1: 'up', -1: 'down', 0: 'unknown'}
        scenes.append({'type': 'chart', 'real': 'h1', 'head': ['SYSTEM VIEW:', f'*{word}*'],
                       'say': f"The six month trend is {rtxt[reg]}, and on the hourly chart the 50 EMA is "
                              f"{'above' if ed == 1 else 'below'} the 200 EMA. "
                              + ('Both agree, so the Golden Pips System only looks for buy setups today.' if word == 'UPTREND' else
                                 'Both agree, so the Golden Pips System only looks for sell setups today.' if word == 'DOWNTREND' else
                                 'They disagree, so the trend strategies stand aside.')})
        news_soon = [e for e in ev if e.get('utc', '') <= (now_utc + datetime.timedelta(hours=12)).isoformat()]
        g1 = [('6-MONTH TREND ' + ('UP' if reg == 1 else 'DOWN' if reg == -1 else 'N/A'), reg != 0),
              ('H1 EMA 50/200 ' + ('UP' if ed == 1 else 'DOWN'), ed != 0), ('BOTH AGREE', word != 'MIXED')]
        g2 = [(f"24H RANGE {money(st['lo24'])} - {money(st['hi24'])}", True), (f"DAILY MOVE ~{money(d['atr'])} USD", True)]
        g3 = [('NO HIGH-IMPACT NEWS NEXT 12H', not news_soon)]
        if word == 'MIXED':
            verdict, vsay = 'MIXED - SYSTEM STANDS ASIDE', 'Trend filters disagree. The system takes no trend trades until they line up again.'
        else:
            side = 'BUY' if word == 'UPTREND' else 'SELL'
            verdict = f'{side} SIDE ONLY - WAIT FOR A SETUP'
            vsay = (f"Direction is {side.lower()} only. The system still needs its own trigger: a pullback, a 24 hour breakout, "
                    f"or a wave three break. No trigger, no trade.")
        if news_soon:
            vsay += ' High-impact news is ahead, so the system pauses around the release.'
        scenes.append({'type': 'gates', 'head': ['GOLDEN PIPS', '*SYSTEM CHECK*'], 'names': ['TREND FILTER', 'MARKET', 'NEWS FILTER'],
                       'gates': [g1, g2, g3], 'verdict': verdict, 'say': vsay + ' This is a system check, not a trade signal.'})
    else:
        e20, e50 = d['ema20'], d['ema50']
        pos = lambda v: 'above' if c > v else 'below'
        word = 'BULLISH' if c > e20 > e50 else 'BEARISH' if c < e20 < e50 else 'MIXED'
        scenes.append({'type': 'chart', 'real': True, 'head': ['DAILY TREND:', f'*{word}*'],
                       'say': f"On the daily chart, price is {pos(e20)} the 20 EMA and {pos(e50)} the 50 EMA."})
    scenes.append({'type': 'levels', 'head': ['KEY LEVELS', '*TODAY*'],
                   'say': f"Key levels: previous day high {money(d['pdh'])}, previous day low {money(d['pdl'])}. "
                          f"The five day range is {money(d['wl'])} to {money(d['wh'])}, and gold moves about {money(d['atr'])} dollars on an average day."})
    if ev:
        lst = ', '.join(f"{e['title']} at {e['time']}" for e in ev[:3])
        scenes.append({'type': 'news', 'head': ['NEWS TO', '*WATCH*'], 'say': f'High-impact US news, times in UTC: {lst}.'})
    scenes.append({'type': 'cta', 'head': ['FOLLOW FOR', '*DAILY GOLD*'],
                   'say': rnd.choice(['This is education, not financial advice. Follow Golden Pips for the system check every trading day.',
                                      'Not financial advice. Follow Golden Pips for tested gold strategies, wins and losses.'])})
    bias = scenes[1]['head'][1].strip('*')
    try:
        _sd = datetime.datetime.strptime(str(d.get('date'))[:10], '%Y-%m-%d')   # session date, not run date
    except Exception:
        _sd = now_utc
    return {
        'format': 'brief', 'title': f"Gold Daily Brief {now_utc:%Y-%m-%d}", 'voice': 'am_michael', 'speed': 1.05,
        'yt_title': (f"Gold {'Jumped' if up else 'Dropped'} ${usd:,.0f}: Buy, Sell or Wait? {'🚀' if up else '😱'} ({_sd:%b} {_sd.day}) #shorts" if usd >= 20 else
                     f"Gold Went Nowhere: Trade or Wait? 🤔 ({_sd:%b} {_sd.day}) #shorts"),
        'description': (f"Gold closed at {c:,.2f} ({chg}). Bias: {bias.lower()}. Previous day high {d['pdh']:,.2f}, low {d['pdl']:,.2f}, "
                        f"5-day range {d['wl']:,.2f} - {d['wh']:,.2f}.\n"
                        f"Analysis: the Golden Pips System (trend filters backtested on 9.7 years of XAUUSD by GoldenPipsID), generated automatically from market data and narrated with an AI voice.\n"
                        f"Data: {d['source']} and gold futures H1, session {d['date']}. News: ForexFactory calendar (UTC)."),
        'hashtags': '#xauusd #gold #goldtrading #backtest #algotrading #trading',
        'data': d, 'scenes': scenes,
    }


# ---------------- intraday structure (H1 / H4) for the Golden Pips gate check ----------------
def intraday(log=print):
    try:
        r = requests.get('https://query1.finance.yahoo.com/v8/finance/chart/GC=F', params={'interval': '60m', 'range': '1mo'}, headers=UA, timeout=30)
        r.raise_for_status()
        res = r.json()['chart']['result'][0]
        q = res['indicators']['quote'][0]
        out = []
        for ts, o, h, l, c in zip(res['timestamp'], q['open'], q['high'], q['low'], q['close']):
            if None in (o, h, l, c):
                continue
            out.append({'t': ts, 'o': o, 'h': h, 'l': l, 'c': c})
        if len(out) < 80:
            raise RuntimeError(f'{len(out)} hourly candles')
        log(f'intraday: {len(out)} H1 candles, last close {out[-1]["c"]:.2f}')
        return out
    except Exception as e:
        log(f'intraday failed: {str(e)[:150]}')
        return None


def to_h4(h1):
    out, cur, key = [], None, None
    for c in h1:
        k = c['t'] // 14400
        if k != key:
            if cur:
                out.append(cur)
            cur, key = dict(c), k
        else:
            cur['h'] = max(cur['h'], c['h']); cur['l'] = min(cur['l'], c['l']); cur['c'] = c['c']
    if cur:
        out.append(cur)
    return out


def supertrend(cs, period=10, mult=3.0):
    """Returns list of (line, dir) with dir +1 bull / -1 bear."""
    trs, out = [], []
    up_prev = dn_prev = None
    d = 1
    atr_v = None
    for i, c in enumerate(cs):
        pc = cs[i - 1]['c'] if i else c['c']
        tr = max(c['h'] - c['l'], abs(c['h'] - pc), abs(c['l'] - pc))
        atr_v = tr if atr_v is None else (atr_v * (period - 1) + tr) / period
        mid = (c['h'] + c['l']) / 2
        up, dn = mid - mult * atr_v, mid + mult * atr_v
        if up_prev is not None and pc > up_prev:
            up = max(up, up_prev)
        if dn_prev is not None and pc < dn_prev:
            dn = min(dn, dn_prev)
        if d == 1 and c['c'] < (up_prev if up_prev is not None else up):
            d = -1
        elif d == -1 and c['c'] > (dn_prev if dn_prev is not None else dn):
            d = 1
        out.append((up if d == 1 else dn, d))
        up_prev, dn_prev = up, dn
    return out


def swings(cs, k=2):
    hi, lo = [], []
    for i in range(k, len(cs) - k):
        if all(cs[i]['h'] >= cs[j]['h'] for j in range(i - k, i + k + 1)):
            hi.append(i)
        if all(cs[i]['l'] <= cs[j]['l'] for j in range(i - k, i + k + 1)):
            lo.append(i)
    return hi, lo


def last_bos(cs, k=2):
    """Last candle CLOSE beyond the most recent confirmed swing. Returns (dir, level, swing_idx, break_idx) or None."""
    hi, lo = swings(cs, k)
    ev = None
    for i in range(len(cs)):
        sh = [j for j in hi if j + k < i]
        sl = [j for j in lo if j + k < i]
        if sh and cs[i]['c'] > cs[sh[-1]]['h'] and (ev is None or ev[2] != sh[-1]):
            if cs[i - 1]['c'] <= cs[sh[-1]]['h']:
                ev = (1, cs[sh[-1]]['h'], sh[-1], i)
        if sl and cs[i]['c'] < cs[sl[-1]]['l'] and (ev is None or ev[2] != sl[-1]):
            if cs[i - 1]['c'] >= cs[sl[-1]]['l']:
                ev = (-1, cs[sl[-1]]['l'], sl[-1], i)
    return ev


def fvgs(cs):
    """All 3-candle gaps with their binary status (fresh / partial / mitigated)."""
    out = []
    for i in range(2, len(cs)):
        a, c3 = cs[i - 2], cs[i]
        if c3['l'] > a['h']:
            lo, hi, d = a['h'], c3['l'], 1
        elif c3['h'] < a['l']:
            lo, hi, d = c3['h'], a['l'], -1
        else:
            continue
        size = hi - lo
        fill = 0.0
        for j in range(i + 1, len(cs)):
            bl, bh = min(cs[j]['o'], cs[j]['c']), max(cs[j]['o'], cs[j]['c'])
            f = (hi - max(bl, lo)) / size if d == 1 else (min(bh, hi) - lo) / size
            fill = max(fill, f if (bl < hi and bh > lo) else 0.0)
        status = 'FRESH' if fill <= 0 else 'PARTIAL' if fill < 0.5 else 'MITIGATED'
        out.append({'i': i - 1, 'lo': lo, 'hi': hi, 'dir': d, 'status': status, 'size': size})
    return out


def structure(h1, log=print):
    h4 = to_h4(h1)
    st1, st4 = supertrend(h1), supertrend(h4)
    d1, d4 = st1[-1][1], st4[-1][1]
    win = h1[-48:]
    off = len(h1) - len(win)
    bos = last_bos(h1)
    bias = d4
    # last impulse in the bias direction inside the window -> fib zone
    if bias == 1:
        i_hi = max(range(len(win)), key=lambda i: win[i]['h'])
        i_lo = min(range(0, i_hi + 1), key=lambda i: win[i]['l'])
        top, bot = win[i_hi]['h'], win[i_lo]['l']
        z_hi, z_lo = top - 0.236 * (top - bot), top - 0.786 * (top - bot)
    else:
        i_lo = min(range(len(win)), key=lambda i: win[i]['l'])
        i_hi = max(range(0, i_lo + 1), key=lambda i: win[i]['h'])
        top, bot = win[i_hi]['h'], win[i_lo]['l']
        z_lo, z_hi = bot + 0.236 * (top - bot), bot + 0.786 * (top - bot)
    trs = [max(c['h'] - c['l'], abs(c['h'] - h1[i - 1]['c']), abs(c['l'] - h1[i - 1]['c'])) for i, c in enumerate(h1) if i]
    atr1 = sum(trs[-24:]) / 24
    gaps = [g for g in fvgs(h1) if g['i'] >= off and g['size'] >= 0.25 * atr1]
    with_bias = [g for g in gaps if g['dir'] == bias and g['status'] != 'MITIGATED']
    in_zone = [g for g in with_bias if g['hi'] >= z_lo and g['lo'] <= z_hi]
    price = h1[-1]['c']
    in_zone.sort(key=lambda g: abs((g['lo'] + g['hi']) / 2 - price))
    g1 = [('H4 SUPERTREND ' + ('BULL' if d4 == 1 else 'BEAR'), True),
          ('H1 SUPERTREND AGREES', d1 == d4),
          ('H1 BOS CLOSED ' + ('UP' if d4 == 1 else 'DOWN'), bool(bos and bos[0] == d4))]
    g2 = [('FRESH/PARTIAL FVG WITH BIAS', bool(with_bias)),
          ('INSIDE FIB 0.236-0.786', bool(in_zone))]
    log(f'structure: H4 {d4} H1 {d1} bos {bos and bos[0]} gaps {len(with_bias)} in-zone {len(in_zone)}')
    ann = []
    for g in (in_zone or with_bias)[:1]:
        ann.append(('box', g['lo'], g['hi'], g['i'] - off, len(win), f"H1 FVG - {g['status']}", 0xFFF5C542, max(0, g['i'] - off + 1)))
    if bos and bos[2] >= off:
        ann.append(('hline', bos[1], bos[2] - off, min(len(win) - 1, bos[3] - off + 2), 'BOS', 0xFF60A5FA, bos[3] - off))
    cl = [c['c'] for c in h1]
    ema_dir = (1 if ema_last(cl, 50) > ema_last(cl, 200) else -1) if len(cl) >= 200 else 0
    def ema_series(vals, n):
        k, e, out = 2 / (n + 1), None, []
        for v in vals:
            e = v if e is None else v * k + e * (1 - k); out.append(e)
        return out
    day = h1[-24:]
    return {
        'ema_dir': ema_dir, 'hi24': max(c['h'] for c in day), 'lo24': min(c['l'] for c in day),
        'ema50': ema_series(cl, 50)[-48:], 'ema200': ema_series(cl, 200)[-48:],
        'h1': [[c['o'], c['h'], c['l'], c['c']] for c in win], 'st': [v for v, _ in st1[-48:]], 'ann': ann,
        'h4_dir': d4, 'h1_dir': d1, 'bos': bos[0] if bos else 0, 'bos_level': bos[1] if bos else None,
        'zone': (z_lo, z_hi), 'gap': in_zone[0] if in_zone else (with_bias[0] if with_bias else None),
        'gate1': g1, 'gate2': g2, 'g1_ok': all(v for _, v in g1), 'g2_ok': all(v for _, v in g2), 'price': price,
    }
