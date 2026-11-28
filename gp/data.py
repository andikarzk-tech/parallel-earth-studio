"""Real market data for the Golden Pips daily brief: XAUUSD daily candles + this week's high-impact USD news."""
import csv, io, datetime, requests

UA = {'User-Agent': 'Mozilla/5.0 (GoldenPipsBot; +https://www.youtube.com/@goldenpipsid)'}


def _stooq():
    r = requests.get('https://stooq.com/q/d/l/', params={'s': 'xauusd', 'i': 'd'}, headers=UA, timeout=30)
    r.raise_for_status()
    rows = list(csv.DictReader(io.StringIO(r.text)))
    out = []
    for row in rows[-120:]:
        try:
            out.append({'date': row['Date'], 'o': float(row['Open']), 'h': float(row['High']), 'l': float(row['Low']), 'c': float(row['Close'])})
        except (KeyError, ValueError):
            continue
    if len(out) < 60:
        raise RuntimeError(f'stooq returned {len(out)} rows')
    return out, 'XAUUSD spot (stooq)'


def _yahoo():
    r = requests.get('https://query1.finance.yahoo.com/v8/finance/chart/GC=F', params={'interval': '1d', 'range': '6mo'}, headers=UA, timeout=30)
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
    return {
        'candles': cs, 'source': src, 'date': last['date'],
        'close': last['c'], 'chg': (last['c'] - prev['c']) / prev['c'] * 100,
        'pdh': last['h'], 'pdl': last['l'],
        'wh': max(c['h'] for c in cs[-5:]), 'wl': min(c['l'] for c in cs[-5:]),
        'atr': atr(cs), 'ema20': ema_last(closes, 20), 'ema50': ema_last(closes, 50),
        'events': ev, 'news_ok': ok,
    }


def money(v):
    return f'{v:,.0f}'


def brief_config(d, now_utc):
    """Fully templated script: every number comes from the data, nothing is invented."""
    up = d['chg'] >= 0
    when = now_utc.strftime('%A, %B ') + str(now_utc.day)
    c, e20, e50 = d['close'], d['ema20'], d['ema50']
    pos = lambda v: 'above' if c > v else 'below'
    if c > e20 > e50:
        bias, word = 'That keeps the bigger picture bullish while price holds above these averages.', 'BULLISH'
    elif c < e20 < e50:
        bias, word = 'That keeps the bigger picture bearish while price stays below these averages.', 'BEARISH'
    else:
        bias, word = 'The averages disagree, so the trend is not clean right now. Patience pays in this kind of market.', 'MIXED'
    ev = d['events']
    if ev:
        lst = ', '.join(f"{e['title']} at {e['time']}" for e in ev[:3])
        news_say = f'High-impact US news in the next day, times in UTC: {lst}. Expect fast moves around these releases.'
    elif d.get('news_ok'):
        news_say = 'No high-impact US news on the calendar in the next day, so watch the London and New York session opens instead.'
    else:
        news_say = None
    chg = f"{'+' if up else '-'}{abs(d['chg']):.2f}%"
    scenes = [
        {'type': 'hook', 'head': ['GOLD', '*DAILY BRIEF*'], 'big': '$' + f"{c:,.2f}", 'sub': f"{chg} LAST SESSION",
         'say': f"Gold daily brief for {when}. Gold closed the last session at {money(c)} dollars, "
                f"{'up' if up else 'down'} {abs(d['chg']):.2f} percent."},
        {'type': 'chart', 'real': True, 'head': ['DAILY TREND:', f'*{word}*'],
         'say': f"On the daily chart, price is {pos(e20)} the 20 EMA and {pos(e50)} the 50 EMA. {bias}"},
        {'type': 'levels', 'head': ['KEY LEVELS', '*TODAY*'],
         'say': f"Key levels: the previous day high at {money(d['pdh'])} and the previous day low at {money(d['pdl'])}. "
                f"The five day range runs from {money(d['wl'])} to {money(d['wh'])}, and gold moves about {money(d['atr'])} dollars on an average day."},
    ]
    if news_say:
        scenes.append({'type': 'news', 'head': ['NEWS TO', '*WATCH*'], 'say': news_say})
    scenes.append({'type': 'cta', 'head': ['FOLLOW FOR', '*DAILY GOLD*'],
                   'say': 'This is education, not financial advice. Follow Golden Pips for your gold brief every trading day.'})
    return {
        'format': 'brief', 'title': f"Gold Daily Brief {now_utc:%Y-%m-%d}", 'voice': 'am_michael', 'speed': 1.05,
        'yt_title': f"Gold (XAUUSD) Daily Brief {now_utc:%b} {now_utc.day} | {word} | Key Levels #shorts",
        'description': (f"XAUUSD closed at {c:,.2f} ({chg}). Daily trend: {word.lower()}. Key levels: previous day high {d['pdh']:,.2f}, "
                        f"previous day low {d['pdl']:,.2f}, 5-day range {d['wl']:,.2f} - {d['wh']:,.2f}.\n"
                        f"Data: {d['source']}, session {d['date']}. News: ForexFactory calendar (times UTC)."),
        'hashtags': '#xauusd #gold #goldtrading #forex #smartmoneyconcepts #trading',
        'data': d, 'scenes': scenes,
    }
