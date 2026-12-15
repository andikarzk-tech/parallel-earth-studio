"""Golden Pips video engine.
One JSON config -> Kokoro voice-over + animated trading graphics (candlestick charts, SMC annotations,
levels, news) -> finished 1080x1920 MP4.
Env: GP_MODEL_DIR (kokoro-v1.0.onnx, voices-v1.0.bin), GP_FONT_DIR (Inter / InterDisplay .otf), GP_OUT_DIR
"""
import os, sys, json, math, random, re, subprocess, hashlib
import numpy as np

W, H, FPS = 1080, 1920, 30
SR = 24000
MODEL_DIR = os.environ.get('GP_MODEL_DIR', 'models')
FONT_DIR = os.environ.get('GP_FONT_DIR', 'fonts')
OUT_DIR = os.environ.get('GP_OUT_DIR', 'out')

BG = 0xFF07080C
BG2 = 0xFF12141C
GOLD = 0xFFF5C542
GOLD_D = 0xFFB8860B
WHITE = 0xFFF5F6FA
MUTED = 0xFF8C93A8
BULL = 0xFF22C55E
BEAR = 0xFFEF4444
BLUE = 0xFF60A5FA
PURPLE = 0xFFA78BFA
TAGS = {'setup': 'ENTRY MODEL', 'brief': 'XAUUSD DAILY BRIEF', 'lesson': 'BACKTEST LAB', 'mindset': 'TRADER MINDSET'}

S = {}


# ------------------------------------------------------------ helpers
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease(x):
    x = clamp(x); return 1 - (1 - x) ** 3


def ease_io(x):
    x = clamp(x); return 3 * x * x - 2 * x * x * x


def ease_back(x, s=1.7):
    x = clamp(x) - 1
    return 1 + x * x * ((s + 1) * x + s)


def acol(c, a):
    a = clamp(a); return ((int(((c >> 24) & 255) * a)) << 24) | (c & 0xFFFFFF)


def paint(c, a=1.0, stroke=0):
    skia = S['skia']
    p = skia.Paint(AntiAlias=True, Color=acol(c, a))
    if stroke:
        p.setStyle(skia.Paint.kStroke_Style); p.setStrokeWidth(stroke); p.setStrokeCap(skia.Paint.kRound_Cap)
    return p


def font(size, weight='Black'):
    skia = S['skia']
    f = skia.Font(S['tf'][weight], size)
    f.setEdging(skia.Font.Edging.kAntiAlias)
    return f


def text(cv, s, x, y, size, color=WHITE, a=1.0, weight='Black', align='center', spacing=0.0, outline=False):
    if a <= 0 or not s:
        return
    s = str(s)
    f = font(size, weight)
    w = f.measureText(s) + spacing * max(0, len(s) - 1)
    ox = x - w / 2 if align == 'center' else (x - w if align == 'right' else x)
    ps = [paint(color, a)]
    if outline:
        o = paint(0xFF000000, 0.8 * a, stroke=max(5, size * 0.14)); o.setStrokeJoin(S['skia'].Paint.kRound_Join)
        ps = [o] + ps
    for p in ps:
        if spacing == 0:
            cv.drawString(s, ox, y, f, p)
        else:
            cx = ox
            for ch in s:
                cv.drawString(ch, cx, y, f, p); cx += f.measureText(ch) + spacing


def measure(s, size, weight='Black'):
    return font(size, weight).measureText(str(s))


def fit_size(lines, maxw, start, weight='Black', minsize=40):
    size = start
    while size > minsize and max(measure(l, size, weight) for l in lines) > maxw:
        size -= 4
    return size


def wrap(s, size, maxw, weight='Bold'):
    words, lines, cur = str(s).split(), [], ''
    for wd in words:
        t_ = (cur + ' ' + wd).strip()
        if measure(t_, size, weight) <= maxw or not cur:
            cur = t_
        else:
            lines.append(cur); cur = wd
    if cur:
        lines.append(cur)
    return lines


def rrect(cv, l, t, r, b, rad, p):
    skia = S['skia']
    cv.drawRRect(skia.RRect.MakeRectXY(skia.Rect(l, t, r, b), rad, rad), p)


def fmt_price(v):
    return f'{v:,.0f}' if v >= 100000 else f'{v:,.2f}'


# ------------------------------------------------------------ backdrop & chrome
def backdrop(cv, t):
    skia = S['skia']
    cv.clear(BG)
    shade = skia.GradientShader.MakeRadial(skia.Point(540, 760), 1100, [acol(0xFF2A2210, 0.9), acol(BG, 1.0)])
    cv.drawRect(skia.Rect(0, 0, W, H), skia.Paint(Shader=shade))
    gp = paint(GOLD, 0.05, stroke=2)
    off = (t * 18) % 90
    for y in range(-90, H + 90, 90):
        cv.drawLine(0, y + off, W, y + off, gp)
    for x in range(0, W + 90, 90):
        cv.drawLine(x, 0, x, H, gp)
    for (x, y, r, ph) in S['dust']:
        a = 0.15 + 0.25 * (0.5 + 0.5 * math.sin(t * 1.3 + ph))
        cv.drawCircle(x, (y - t * 22) % H, r, paint(GOLD, a))


def coin(cv, x, y, r, a=1.0):
    cv.drawCircle(x, y, r, paint(GOLD_D, a))
    cv.drawCircle(x, y, r * 0.84, paint(GOLD, a))
    text(cv, 'G', x, y + r * 0.42, r * 1.15, GOLD_D, a, 'Black')


def brand(cv, t, sc):
    coin(cv, 96, 150, 30)
    text(cv, 'GOLDEN PIPS', 140, 162, 34, WHITE, 1, 'Black', 'left', 3)
    T, t0 = sc.get('_T'), sc.get('_t0')
    if T:
        p = clamp((float(t0) + t) / float(T))
        cv.drawRect(S['skia'].Rect(0, 0, W, 10), paint(WHITE, 0.15))
        cv.drawRect(S['skia'].Rect(0, 0, W * p, 10), paint(GOLD, 1))


def tag_chip(cv, t, label, y=270):
    if not label:
        return
    k = ease_back(clamp(t / 0.35))
    size = 34
    w = measure(label, size, 'Black') + 3 * len(label) + 56
    cv.save(); cv.translate(540, y); cv.scale(k, k)
    rrect(cv, -w / 2, -34, w / 2, 26, 30, paint(GOLD, 1))
    text(cv, label, 0, 4 + 8, size, BG, 1, 'Black', 'center', 3)
    cv.restore()


def headline(cv, head, t, y0=420, maxsize=104):
    """Kinetic headline: words slam in; *words* in gold with an underline swipe."""
    if not head:
        return
    lines = [str(l) for l in head][:3]
    plain = [l.replace('*', '') for l in lines]
    size = fit_size([p.upper() for p in plain], 960, maxsize)
    gap = size * 1.12
    f = font(size, 'Black')
    sp = f.measureText(' ')
    wi = 0
    for i, ln in enumerate(lines):
        y = y0 + i * gap
        words = ln.upper().split()
        acc_line = ln.strip().startswith('*') and ln.strip().endswith('*')
        widths = [f.measureText(w.replace('*', '')) for w in words]
        total = sum(widths) + sp * (len(words) - 1)
        x = 540 - total / 2
        if acc_line:
            k = ease((t - 0.3 - i * 0.1) / 0.35)
            cv.drawRect(S['skia'].Rect(x, y + size * 0.14, x + total * k, y + size * 0.24), paint(GOLD, 0.95))
        for w, wd in zip(words, widths):
            col = GOLD if ('*' in w or acc_line) else WHITE
            w = w.replace('*', '')
            t0 = 0.08 + wi * 0.06
            k = clamp((t - t0) / 0.22)
            if k > 0:
                e = ease(k)
                sc_ = 1 + (1 - e) * 1.1
                cx, cy = x + wd / 2, y - size * 0.35
                cv.save(); cv.translate(cx, cy); cv.scale(sc_, sc_)
                cv.drawString(w, -wd / 2 + 4, size * 0.35 + 6, f, paint(0xFF000000, 0.5 * e))
                cv.drawString(w, -wd / 2, size * 0.35, f, paint(col, e))
                cv.restore()
            x += wd + sp
            wi += 1


# ------------------------------------------------------------ candlestick patterns (education)
def _path(waypoints, n, seed, vol=0.9):
    """Close prices following waypoints [(idx, price)] with a little noise."""
    rng = random.Random(seed)
    xs, ys = zip(*waypoints)
    out = []
    for i in range(n):
        v = float(np.interp(i, xs, ys))
        if i not in xs:
            v += rng.uniform(-vol, vol) * 0.5
        out.append(v)
    return out


def _candles(closes, seed, start=None, wick=0.9):
    rng = random.Random(seed + 1)
    cs, prev = [], closes[0] - 0.6 if start is None else start
    for c in closes:
        o = prev
        hi = max(o, c) + abs(rng.gauss(0, wick * 0.5))
        lo = min(o, c) - abs(rng.gauss(0, wick * 0.5))
        cs.append([o, hi, lo, c])
        prev = c
    return cs


def pattern(name, seed=7):
    """Returns (candles, annotations, n_context). Bull versions; '_bear' suffix mirrors."""
    bear = name.endswith('_bear')
    base = name.replace('_bear', '').replace('_bull', '')
    ann = []
    if base == 'bos':
        cl = _path([(0, 100), (6, 110), (10, 104.5), (17, 117), (22, 115), (27, 122)], 28, seed)
        cs = _candles(cl, seed)
        sh = max(c[1] for c in cs[4:8]); ih = max(range(4, 8), key=lambda i: cs[i][1])
        lo = min(c[2] for c in cs[9:12]); il = min(range(9, 12), key=lambda i: cs[i][2])
        brk = next(i for i in range(12, 28) if cs[i][3] > sh)
        ann += [('swing', ih, sh, 'HIGH', 9), ('swing', il, lo, 'HIGHER LOW', 12),
                ('hline', sh, ih, brk + 2, 'BOS', GOLD, brk), ('arrow', brk, cs[brk][1], 1, 'BREAK', BULL, brk)]
    elif base == 'choch':
        cl = _path([(0, 118), (5, 107), (8, 112.5), (13, 101), (18, 110), (20, 114.5), (25, 112), (29, 120)], 30, seed)
        cs = _candles(cl, seed)
        il = min(range(3, 7), key=lambda i: cs[i][2])
        ih = max(range(7, 10), key=lambda i: cs[i][1]); lh = cs[ih][1]
        ill = min(range(11, 15), key=lambda i: cs[i][2])
        brk = next(i for i in range(15, 30) if cs[i][3] > lh)
        ann += [('swing', il, cs[il][2], 'LOW', 7), ('swing', ih, lh, 'LOWER HIGH', 10), ('swing', ill, cs[ill][2], 'LOWER LOW', 15),
                ('hline', lh, ih, brk + 2, 'CHoCH', GOLD, brk), ('arrow', brk, cs[brk][1], 1, 'TREND SHIFT', BULL, brk)]
    elif base == 'fvg':
        cl = _path([(0, 101), (7, 98.5)], 8, seed, 0.6)
        cs = _candles(cl, seed)
        c8 = [cs[-1][3], cs[-1][3] + 1.0, cs[-1][3] - 0.6, cs[-1][3] + 0.8]
        c9 = [c8[3], c8[3] + 7.4, c8[3] - 0.2, c8[3] + 7.0]
        c10 = [c9[3], c9[3] + 2.6, c8[1] + 2.4, c9[3] + 2.0]
        cs += [c8, c9, c10]
        lo_gap, hi_gap = c8[1], c10[2]
        more = _path([(0, c10[3]), (3, c10[3] + 3.0), (7, (lo_gap + hi_gap) / 2 + 0.3), (14, c10[3] + 9)], 15, seed + 3, 0.5)
        cs += _candles(more[1:], seed + 3, start=c10[3], wick=0.6)
        rt = 8 + 3 + 6
        ann += [('box', lo_gap, hi_gap, 8, len(cs), 'FAIR VALUE GAP', GOLD, 10), ('arrow', rt, cs[rt][2], -1, 'RETEST', BULL, rt)]
    elif base == 'ob':
        cl = _path([(0, 106), (7, 100.6)], 8, seed, 0.6)
        cs = _candles(cl, seed)
        ob = [cs[-1][3], cs[-1][3] + 0.5, cs[-1][3] - 1.9, cs[-1][3] - 1.5]
        cs.append(ob)
        imp = _path([(0, ob[3]), (4, ob[3] + 12), (8, ob[1] + 0.4), (15, ob[3] + 19)], 16, seed + 5, 0.6)
        cs += _candles(imp[1:], seed + 5, start=ob[3], wick=0.7)
        i_ob = 8
        rt = i_ob + 8
        cs[rt][2] = min(cs[rt][2], ob[1] - 0.6)
        ann += [('box', ob[2], ob[1], i_ob, len(cs), 'ORDER BLOCK', PURPLE, 12), ('arrow', rt, cs[rt][2], -1, 'MITIGATION', BULL, rt)]
    elif base == 'sweep':
        cl = _path([(0, 104), (4, 100.2), (6, 105.5), (9, 100.2), (11, 104.5), (13, 101.5), (17, 108), (22, 114)], 23, seed, 0.5)
        cs = _candles(cl, seed, wick=0.6)
        for i_ in (4, 9):
            cs[i_][2] = 100.0
        sw = 14
        cs[sw] = [101.6, 102.6, 97.3, 101.9]
        cs[sw + 1][0] = 101.9
        ann += [('hline', 100.0, 3, len(cs), 'SELL-SIDE LIQUIDITY  $$$', BLUE, 9), ('arrow', sw, 97.3, -1, 'SWEEP', BULL, sw)]
    else:  # generic uptrend
        cl = _path([(0, 100), (8, 108), (12, 104), (20, 114), (24, 110), (30, 120)], 31, seed)
        cs = _candles(cl, seed)
    if bear:
        mid = (max(c[1] for c in cs) + min(c[2] for c in cs)) / 2
        cs = [[2 * mid - o, 2 * mid - lo, 2 * mid - hi, 2 * mid - c] for o, hi, lo, c in cs]
        swap = {'HIGH': 'LOW', 'HIGHER LOW': 'LOWER HIGH', 'LOW': 'HIGH', 'LOWER HIGH': 'HIGHER LOW', 'LOWER LOW': 'HIGHER HIGH',
                'SELL-SIDE LIQUIDITY  $$$': 'BUY-SIDE LIQUIDITY  $$$'}
        a2 = []
        for a in ann:
            if a[0] == 'swing':
                a2.append(('swing', a[1], 2 * mid - a[2], swap.get(a[3], a[3]), a[4]))
            elif a[0] == 'hline':
                a2.append(('hline', 2 * mid - a[1], a[2], a[3], swap.get(a[4], a[4]), a[5], a[6]))
            elif a[0] == 'box':
                a2.append(('box', 2 * mid - a[2], 2 * mid - a[1], a[3], a[4], a[5], a[6], a[7]))
            elif a[0] == 'arrow':
                a2.append(('arrow', a[1], 2 * mid - a[2], -a[3], a[4], BEAR, a[6]))
        ann = a2
    n_ctx = 6
    return cs, ann, n_ctx


PATTERNS = ['bos', 'choch', 'fvg', 'ob', 'sweep', 'trend']


# ------------------------------------------------------------ chart drawing
def draw_chart(cv, t, D, candles, ann, n_ctx, box=(70, 640, 1010, 1380), lines=None, show_prices=False, levels=None):
    skia = S['skia']
    l, tp, r, b = box
    n = len(candles)
    grow = D * 0.62
    vis = n_ctx + (n - n_ctx) * clamp(t / max(grow, 0.5))
    nv = int(vis)
    frac = vis - nv
    prices = [c[1] for c in candles] + [c[2] for c in candles]
    for a in ann:
        if a[0] == 'box':
            prices += [a[1], a[2]]
        elif a[0] == 'hline':
            prices.append(a[1])
    for lv in (levels or []):
        prices.append(lv[1])
    for vals, _c, _l in (lines or []):   # keep overlay lines (e.g. EMA 200) inside the chart box
        prices += [v for v in vals if v == v]
    lo, hi = min(prices), max(prices)
    pad = (hi - lo) * 0.12 + 1e-9
    lo, hi = lo - pad, hi + pad

    def Y(p):
        return b - (p - lo) / (hi - lo) * (b - tp)
    step = (r - l) / n
    cw = step * 0.62

    def X(i):
        return l + step * (i + 0.5)
    # panel
    rrect(cv, l - 24, tp - 30, r + 24, b + 30, 26, paint(BG2, 0.82))
    rrect(cv, l - 24, tp - 30, r + 24, b + 30, 26, paint(GOLD, 0.25, stroke=2))
    gl = paint(WHITE, 0.06, stroke=1)
    for k in range(1, 5):
        y = tp + (b - tp) * k / 5
        cv.drawLine(l, y, r, y, gl)
    if show_prices:
        for k in range(0, 6):
            p = lo + (hi - lo) * k / 5
            text(cv, fmt_price(p), r + 4, Y(p) - 6, 22, MUTED, 0.8, 'SemiBold', 'right')
    # key levels (brief)
    for j, (name, p, col) in enumerate(levels or []):
        k = ease((t - 0.4 - j * 0.35) / 0.5)
        if k <= 0:
            continue
        y = Y(p)
        dash = paint(col, 0.9 * k, stroke=3)
        dash.setPathEffect(skia.DashPathEffect.Make([18, 12], -t * 40))
        cv.drawLine(l, y, l + (r - l) * k, y, dash)
        lab = f'{name}  {fmt_price(p)}'
        wl = measure(lab, 26, 'Black') + 24
        rrect(cv, l + 4, y - 40, l + 4 + wl, y - 6, 10, paint(col, 0.92 * k))
        text(cv, lab, l + 4 + wl / 2, y - 14, 26, BG, k, 'Black')
    # moving averages
    for (vals, col, name) in (lines or []):
        pth = skia.Path(); started = False
        for i, v in enumerate(vals[:max(1, min(n, nv + 1))]):
            if v is None:
                continue
            if not started:
                pth.moveTo(X(i), Y(v)); started = True
            else:
                pth.lineTo(X(i), Y(v))
        cv.drawPath(pth, paint(col, 0.9, stroke=4))
        if started:
            lastv = [v for v in vals[:max(1, min(n, nv + 1))] if v is not None]
            if lastv:
                text(cv, name, r - 120, Y(lastv[-1]) + 34, 24, col, 0.95, 'Black', 'left', outline=True)
    # boxes under candles
    for a in ann:
        if a[0] == 'box' and nv >= a[7]:
            k = ease((vis - a[7]) / 1.2)
            x0 = X(a[3]) - cw / 2
            x1 = X(min(a[4], nv) - 1) + cw
            y0, y1 = Y(a[2]), Y(a[1])
            cv.drawRect(skia.Rect(x0, y0, x0 + (x1 - x0) * k, y1), paint(a[6], 0.22 * k))
            cv.drawRect(skia.Rect(x0, y0, x0 + (x1 - x0) * k, y1), paint(a[6], 0.85 * k, stroke=3))
            lw_ = measure(a[5], 30, 'Black')
            lx = min(x0 + 12, r - lw_ - 8)
            text(cv, a[5], lx, y0 - 14 if y0 - 50 > tp else y1 + 40, 30, a[6], k, 'Black', 'left', outline=True)
    # candles
    for i in range(min(n, nv + 1)):
        o, h_, lw, c = candles[i]
        if i == nv:
            if frac <= 0.02:
                break
            c = o + (c - o) * ease(frac)
            h_ = max(o, c) + (h_ - max(candles[i][0], candles[i][3])) * frac
            lw = min(o, c) - (min(candles[i][0], candles[i][3]) - lw) * frac
        col = BULL if c >= o else BEAR
        x = X(i)
        cv.drawLine(x, Y(h_), x, Y(lw), paint(col, 1, stroke=max(2, cw * 0.14)))
        y0, y1 = Y(max(o, c)), Y(min(o, c))
        if y1 - y0 < 3:
            y1 = y0 + 3
        cv.drawRect(skia.Rect(x - cw / 2, y0, x + cw / 2, y1), paint(col))
    # lines, swings, arrows on top
    for a in ann:
        if a[0] == 'hline' and nv >= a[6]:
            k = ease((vis - a[6]) / 1.0)
            y = Y(a[1]); x0 = X(a[2]); x1 = X(min(a[3], n - 1))
            cv.drawLine(x0, y, x0 + (x1 - x0) * k, y, paint(a[5], 1, stroke=5))
            lw_ = measure(a[4], 34, 'Black')
            text(cv, a[4], min(max((x0 + x1) / 2, l + lw_ / 2 + 8), r - lw_ / 2 - 8), y - 16, 34, a[5], k, 'Black', outline=True)
        elif a[0] == 'swing' and nv >= a[4]:
            k = ease_back(clamp((vis - a[4]) / 0.8))
            y = Y(a[2]); x = X(a[1])
            up = a[2] >= candles[a[1]][1] - 1e-6
            yy = y - 34 if up else y + 54
            cv.drawCircle(x, y + (-10 if up else 10), 9 * k, paint(GOLD, 1))
            text(cv, a[3], x, yy, 26, WHITE, k, 'Black', outline=True)
        elif a[0] == 'arrow' and nv >= a[6]:
            k = ease_back(clamp((vis - a[6]) / 0.8))
            x, y, d = X(a[1]), Y(a[2]), a[3]
            ys = y + (60 if d < 0 else -60)
            yt = y + (12 if d < 0 else -12)
            cv.drawLine(x, ys + (40 if d < 0 else -40) * k, x, yt, paint(a[5], k, stroke=7))
            pth = skia.Path(); pth.moveTo(x, yt); pth.lineTo(x - 16, yt + (18 if d < 0 else -18)); pth.lineTo(x + 16, yt + (18 if d < 0 else -18)); pth.close()
            cv.drawPath(pth, paint(a[5], k))
            text(cv, a[4], x, ys + (88 if d < 0 else -58), 30, a[5], k, 'Black', outline=True)


# ------------------------------------------------------------ scenes
def sc_hook(cv, t, D, sc):
    backdrop(cv, t)
    tag_chip(cv, t, sc.get('tag') or TAGS.get(S['format'], ''), 300)
    headline(cv, sc.get('head'), t, 520, 120)
    big = str(sc.get('big', '') or '')
    if big:
        k = ease_back(clamp((t - 0.5) / 0.4))
        cv.save(); cv.translate(540, 1000); cv.scale(k, k)
        text(cv, big, 0, 60, fit_size([big], 900, 190), GOLD, 1, 'Black')
        cv.restore()
        sub = str(sc.get('sub', '') or '')
        if sub:
            col = BULL if sub.strip().startswith('+') else BEAR if sub.strip().startswith(('-', '−')) else WHITE
            text(cv, sub, 540, 1160, 64, col, ease((t - 0.8) / 0.4), 'Black')
    else:
        # spinning gold coin emblem
        k = ease_back(clamp((t - 0.4) / 0.5))
        cv.save(); cv.translate(540, 1080); cv.scale(abs(math.cos(t * 1.6)) * k + 0.02, k)
        coin(cv, 0, 0, 150)
        cv.restore()


def sc_chart(cv, t, D, sc):
    backdrop(cv, t)
    tag_chip(cv, t, sc.get('tag', ''), 270)
    headline(cv, sc.get('head'), t, 420, 92)
    if sc.get('_real'):
        cs, ann, n_ctx, lines, lv = sc['_real']
        draw_chart(cv, t, D, cs, ann, n_ctx, (70, 620, 1000, 1380), lines, True, lv)
    else:
        name = str(sc.get('pattern', 'trend')).lower()
        cs, ann, n_ctx = pattern(name, int(hashlib.md5(str(sc.get('head')).encode()).hexdigest()[:4], 16) % 50 + 3)
        draw_chart(cv, t, D, cs, ann, n_ctx, (30, 560, 1050, 1480) if sc.get('big') else (70, 640, 1010, 1380))


def sc_points(cv, t, D, sc):
    backdrop(cv, t)
    headline(cv, sc.get('head'), t, 400, 96)
    pts = [str(p) for p in (sc.get('points') or [])][:4]
    y = 700
    for i, ptxt in enumerate(pts):
        st = 0.5 + i * max(0.6, (D - 1.5) / max(1, len(pts)))
        k = ease((t - st) / 0.35)
        if k <= 0:
            continue
        lines = wrap(ptxt, 52, 760, 'Bold')[:3]
        hgt = 60 + 62 * len(lines)
        x = 70 + (1 - k) * -120
        rrect(cv, x, y, x + 940, y + hgt, 26, paint(BG2, 0.9 * k))
        rrect(cv, x, y, x + 940, y + hgt, 26, paint(GOLD, 0.35 * k, stroke=2))
        cv.drawCircle(x + 70, y + hgt / 2, 34, paint(GOLD, k))
        text(cv, str(i + 1), x + 70, y + hgt / 2 + 16, 44, BG, k, 'Black')
        for j, ln in enumerate(lines):
            text(cv, ln, x + 130, y + 72 + j * 62, 52, WHITE, k, 'Bold', 'left')
        y += hgt + 28


def sc_stat(cv, t, D, sc):
    backdrop(cv, t)
    headline(cv, sc.get('head'), t, 420, 96)
    big = str(sc.get('big', ''))
    k = ease_back(clamp((t - 0.3) / 0.45))
    m = re.search(r'-?\d[\d,]*(?:\.\d+)?', big)
    shown = big
    if m:
        v = float(m.group(0).replace(',', ''))
        dec = len(m.group(0).split('.')[1]) if '.' in m.group(0) else 0
        cur = v * ease(clamp((t - 0.3) / 1.0))
        shown = big[:m.start()] + (f'{cur:,.{dec}f}' if ',' in m.group(0) else f'{cur:.{dec}f}') + big[m.end():]
    cv.save(); cv.translate(540, 980); cv.scale(k, k)
    size = fit_size([big], 940, 260)
    text(cv, shown, 0, size * 0.35, size, GOLD, 1, 'Black')
    cv.restore()
    lab = str(sc.get('label', '') or '')
    for j, ln in enumerate(wrap(lab.upper(), 58, 940, 'Black')[:2]):
        text(cv, ln, 540, 1220 + j * 70, 58, WHITE, ease((t - 0.7) / 0.4), 'Black')


def sc_quote(cv, t, D, sc):
    backdrop(cv, t)
    q = str(sc.get('quote', ''))
    text(cv, '“', 120, 640, 260, GOLD, ease(t / 0.4), 'Black', 'left')
    lines = wrap(q, 70, 900, 'Black')[:6]
    for j, ln in enumerate(lines):
        k = ease((t - 0.3 - j * 0.18) / 0.4)
        text(cv, ln, 540, 760 + j * 92 + (1 - k) * 30, 70, WHITE if j % 2 == 0 else 0xFFFFE7A3, k, 'Black')
    au = str(sc.get('author', '') or '')
    if au:
        text(cv, '— ' + au.upper(), 540, 800 + len(lines) * 92, 40, GOLD, ease((t - 1.0) / 0.4), 'Bold', spacing=2)


def sc_levels(cv, t, D, sc):
    backdrop(cv, t)
    headline(cv, sc.get('head') or ['KEY LEVELS', '*TODAY*'], t, 400, 96)
    rows = sc.get('rows') or []
    y = 640
    for i, (name, val, col) in enumerate(rows[:6]):
        k = ease((t - 0.4 - i * 0.35) / 0.35)
        if k <= 0:
            continue
        x = 70 + (1 - k) * 200
        rrect(cv, x, y, x + 940, y + 118, 24, paint(BG2, 0.92 * k))
        cv.drawRect(S['skia'].Rect(x, y + 18, x + 10, y + 100), paint(col, k))
        text(cv, name, x + 44, y + 76, 44, MUTED, k, 'Bold', 'left')
        text(cv, val, x + 900, y + 80, 56, col, k, 'Black', 'right')
        y += 140


def sc_news(cv, t, D, sc):
    backdrop(cv, t)
    headline(cv, sc.get('head') or ['NEWS TO', '*WATCH*'], t, 400, 96)
    ev = sc.get('events') or []
    if not ev:
        k = ease((t - 0.4) / 0.4)
        rrect(cv, 90, 760, 990, 1000, 30, paint(BG2, 0.9 * k))
        text(cv, 'NO HIGH-IMPACT', 540, 860, 62, WHITE, k, 'Black')
        text(cv, 'USD NEWS TODAY', 540, 940, 62, GOLD, k, 'Black')
        return
    y = 640
    for i, e in enumerate(ev[:5]):
        k = ease((t - 0.4 - i * 0.3) / 0.35)
        if k <= 0:
            continue
        rrect(cv, 70, y, 1010, y + 130, 24, paint(BG2, 0.92 * k))
        rrect(cv, 96, y + 28, 250, y + 102, 16, paint(BEAR, k))
        text(cv, e.get('time', ''), 173, y + 80, 34, WHITE, k, 'Black')
        for j, ln in enumerate(wrap(e.get('title', ''), 40, 700, 'Black')[:2]):
            text(cv, ln, 280, y + (60 if j == 0 else 104) + (18 if len(wrap(e.get('title', ''), 40, 700, 'Black')) == 1 else 0), 40, WHITE, k, 'Black', 'left')
        y += 150
    text(cv, 'TIMES IN UTC', 540, y + 50, 30, MUTED, ease((t - 1) / 0.4), 'Bold', spacing=3)


def sc_cta(cv, t, D, sc):
    backdrop(cv, t)
    k = ease_back(clamp(t / 0.5))
    cv.save(); cv.translate(540, 640); cv.scale(k, k)
    coin(cv, 0, 0, 130)
    cv.restore()
    text(cv, 'GOLDEN PIPS', 540, 880, 96, WHITE, ease((t - 0.2) / 0.4), 'Black', spacing=6)
    for j, ln in enumerate([str(x) for x in (sc.get('head') or ['FOLLOW FOR', '*DAILY GOLD*'])][:2]):
        text(cv, ln.replace('*', '').upper(), 540, 1010 + j * 84, 70, GOLD if '*' in ln else WHITE, ease((t - 0.4 - j * 0.15) / 0.4), 'Black')
    kb = ease_back(clamp((t - 0.9) / 0.4))
    cv.save(); cv.translate(540, 1270); cv.scale(kb, kb)
    rrect(cv, -250, -55, 250, 55, 55, paint(BEAR, 1))
    text(cv, 'SUBSCRIBE', 0, 20, 52, WHITE, 1, 'Black', spacing=2)
    cv.restore()
    text(cv, 'Educational content. Not financial advice.', 540, 1420, 32, MUTED, ease((t - 1.2) / 0.4), 'SemiBold')


def sc_gates(cv, t, D, sc):
    """Golden Pips 3-gate check: items tick in one by one, then the verdict."""
    backdrop(cv, t)
    headline(cv, sc.get('head') or ['GOLDEN PIPS', '*GATE CHECK*'], t, 380, 92)
    names = sc.get('names') or ['GATE 1 - BIAS', 'GATE 2 - ZONE', 'GATE 3 - EXECUTION']
    gates = sc.get('gates') or []
    y = 520
    step = max(0.35, (D * 0.7) / max(1, sum(len(g) for g in gates) + len(gates)))
    k_t = 0.4
    for gi, items in enumerate(gates[:3]):
        hgt = 96 + 70 * len(items)
        k = ease((t - k_t) / 0.3)
        ok = all(v for _, v in items)
        if k > 0:
            rrect(cv, 70, y, 1010, y + hgt, 26, paint(BG2, 0.92 * k))
            rrect(cv, 70, y, 1010, y + hgt, 26, paint(BULL if ok else BEAR, 0.6 * k, stroke=3))
            text(cv, names[gi], 110, y + 62, 40, GOLD, k, 'Black', 'left', 2)
        k_t += step
        for j, (lab, val) in enumerate(items):
            kk = ease_back(clamp((t - k_t) / 0.3))
            if kk > 0:
                yy = y + 120 + j * 70
                col = BULL if val else BEAR
                cv.drawCircle(130, yy - 14, 22 * kk, paint(col, 1))
                if val:
                    p = S['skia'].Path(); p.moveTo(119, yy - 14); p.lineTo(127, yy - 5); p.lineTo(142, yy - 24)
                    cv.drawPath(p, paint(WHITE, kk, stroke=5))
                else:
                    cv.drawLine(121, yy - 23, 139, yy - 5, paint(WHITE, kk, stroke=5)); cv.drawLine(139, yy - 23, 121, yy - 5, paint(WHITE, kk, stroke=5))
                text(cv, lab, 172, yy, 38, WHITE, kk, 'Bold', 'left')
            k_t += step
        kc = ease_back(clamp((t - k_t) / 0.3))
        if kc > 0:
            lab = 'PASS' if ok else 'FAIL'
            rrect(cv, 850, y + 24, 990, y + 76, 24, paint(BULL if ok else BEAR, kc))
            text(cv, lab, 920, y + 62, 34, WHITE, kc, 'Black')
        y += hgt + 24
    v = str(sc.get('verdict', '') or '')
    kv = ease_back(clamp((t - k_t - 0.2) / 0.4))
    if v and kv > 0:
        cv.save(); cv.translate(540, y + 70); cv.scale(kv, kv)
        size = fit_size([v], 900, 50)
        w = measure(v, size) + 70
        rrect(cv, -w / 2, -52, w / 2, 40, 46, paint(GOLD, 1))
        text(cv, v, 0, size * 0.35 - 6, size, BG, 1, 'Black')
        cv.restore()


SCENES = {'hook': sc_hook, 'chart': sc_chart, 'points': sc_points, 'stat': sc_stat, 'quote': sc_quote,
          'levels': sc_levels, 'news': sc_news, 'cta': sc_cta, 'gates': sc_gates}


# ------------------------------------------------------------ captions, transitions
def word_times(say, start, end):
    words = str(say).split()
    if not words:
        return []
    wts = [len(w) + (4 if w[-1] in '.!?' else 2 if w[-1] in ',;:' else 0) + 2 for w in words]
    tot = float(sum(wts))
    out, c = [], start
    for w, wt in zip(words, wts):
        d = (end - start) * wt / tot
        out.append((w, c, c + d)); c += d
    return out


def captions(cv, t, sc):
    if not sc.get('_speech') or sc.get('type') == 'cta':
        return
    wt = word_times(sc.get('say', ''), *sc['_speech'])
    groups, cur = [], []
    for it in wt:
        cur.append(it)
        if len(cur) >= 3 or it[0][-1] in '.!?,;:':
            groups.append(cur); cur = []
    if cur:
        groups.append(cur)
    g = next((g for g in groups if g[0][1] <= t < g[-1][2] + 0.05), None)
    if not g:
        return
    words = [re.sub(r'[^\w%$+\-.,\'’]', '', w).strip('.,;:').upper() for w, _, _ in g]
    size = 78
    f = font(size, 'Black'); sp = f.measureText(' ')
    total = sum(f.measureText(w) for w in words) + sp * (len(words) - 1)
    while total > 960 and size > 44:
        size -= 6; f = font(size, 'Black'); sp = f.measureText(' ')
        total = sum(f.measureText(w) for w in words) + sp * (len(words) - 1)
    y = 1600
    pop = ease((t - g[0][1]) / 0.12)
    cv.save(); cv.translate(540, y); s_ = 0.86 + 0.14 * pop; cv.scale(s_, s_); cv.translate(-540, -y)
    x = 540 - total / 2
    st = paint(0xFF000000, 1, stroke=14); st.setStrokeJoin(S['skia'].Paint.kRound_Join)
    for w, (_, a, b) in zip(words, g):
        on = a <= t < b + 0.05
        cv.drawString(w, x, y + size * 0.35, f, st)
        cv.drawString(w, x, y + size * 0.35, f, paint(GOLD if on else WHITE))
        x += f.measureText(w) + sp
    cv.restore()


def transition(cv, t, idx):
    d = 0.4
    if idx == 0 or t >= d:
        return
    q = ease_io(t / d)
    skia = S['skia']
    if idx % 2:
        x = W * q * 1.3
        pth = skia.Path(); pth.moveTo(x, 0); pth.lineTo(W + 300, 0); pth.lineTo(W + 300, H); pth.lineTo(x - 300, H); pth.close()
        cv.drawPath(pth, paint(GOLD, 1))
        cv.drawPath(pth, paint(BG, 0.0))
    else:
        cv.drawRect(skia.Rect(0, 0, W, H / 2 * (1 - q)), paint(GOLD, 1))
        cv.drawRect(skia.Rect(0, H - H / 2 * (1 - q), W, H), paint(GOLD, 1))


# ------------------------------------------------------------ brief data -> scenes
def ema(vals, n):
    out, k, e = [], 2 / (n + 1), None
    for i, v in enumerate(vals):
        e = v if e is None else v * k + e * (1 - k)
        out.append(e if i >= n - 1 else None)
    return out


def brief_scenes(data):
    """Builds chart/levels/news scene payloads from real market data (never from the language model)."""
    cs = [[d['o'], d['h'], d['l'], d['c']] for d in data['candles']]
    closes = [c[3] for c in cs]
    e20, e50 = ema(closes, 20), ema(closes, 50)
    show = 32
    cs_s, e20s, e50s = cs[-show:], e20[-show:], e50[-show:]
    lv = [('PDH', data['pdh'], BEAR), ('PDL', data['pdl'], BULL)]
    real = (cs_s, [], show - 10, [(e20s, GOLD, 'EMA 20'), (e50s, BLUE, 'EMA 50')], lv)
    rows = [('LAST CLOSE', fmt_price(data['close']), WHITE),
            ('PREV DAY HIGH', fmt_price(data['pdh']), BEAR),
            ('PREV DAY LOW', fmt_price(data['pdl']), BULL),
            ('5-DAY HIGH', fmt_price(data['wh']), BEAR),
            ('5-DAY LOW', fmt_price(data['wl']), BULL),
            ('AVG DAILY RANGE', fmt_price(data['atr']), GOLD)]
    return real, rows


# ------------------------------------------------------------ render
def setup_state(cfg):
    import skia
    S['skia'] = skia
    tf = {}
    for w in ('Black', 'Bold', 'SemiBold'):
        for nm in (f'InterDisplay-{w}.otf', f'Inter-{w}.otf'):
            p = os.path.join(FONT_DIR, nm)
            if os.path.exists(p):
                tf[w] = skia.Typeface.MakeFromFile(p); break
        tf.setdefault(w, skia.Typeface('Arial', skia.FontStyle.Bold()))
    S['tf'] = tf
    S['format'] = str(cfg.get('format', 'lesson'))
    rnd = random.Random(7)
    S['dust'] = [(rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(1.2, 3.2), rnd.uniform(0, 6.28)) for _ in range(60)]


def render_frame(cv, sc, t, D):
    cv.clear(BG)
    fn = SCENES.get(str(sc.get('type', 'points')), sc_points)
    z = 1.04 - 0.04 * ease(t / 0.6)
    cv.save(); cv.translate(540, 960); cv.scale(z, z); cv.translate(-540, -960)
    fn(cv, t, D, sc)
    cv.restore()
    brand(cv, t, sc)
    captions(cv, t, sc)
    transition(cv, t, int(sc.get('_idx', 0)))


def render_scene(args):
    cfg, i, D, path = args
    setup_state(cfg)
    skia = S['skia']
    sc = cfg['scenes'][i]
    surf = skia.Surface(W, H)
    n = int(round(D * FPS))
    tmp = path[:-4] + '.part.mp4'
    pr = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', f'{W}x{H}', '-r', str(FPS),
                           '-i', '-', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p', tmp], stdin=subprocess.PIPE)
    for f in range(n):
        with surf as cv:
            render_frame(cv, sc, f / FPS, D)
        pr.stdin.write(surf.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType).tobytes())
    pr.stdin.close()
    ok = pr.wait() == 0
    if ok:
        os.replace(tmp, path)
    return ok


def still(cfg, i, D, t, path):
    setup_state(cfg)
    prep(cfg)
    skia = S['skia']
    surf = skia.Surface(W, H)
    sc = cfg['scenes'][i]
    sc.setdefault('_speech', [0.1, D - 0.3])
    with surf as cv:
        render_frame(cv, sc, t, D)
    surf.makeImageSnapshot().save(path, skia.kPNG)


def prep(cfg):
    """Attach real market data to brief scenes."""
    data = cfg.get('data')
    if not data:
        return
    real, rows = brief_scenes(data)
    st = data.get('st')
    for sc in cfg['scenes']:
        if sc.get('type') == 'chart' and sc.get('real') == 'h1' and st:
            lines = [(st['ema50'], GOLD, 'EMA 50'), (st['ema200'], BLUE, 'EMA 200')] if st.get('ema50') else [(st['st'], GOLD, 'SUPERTREND')]
            sc['_real'] = (st['h1'], [tuple(a) for a in st['ann']], 30, lines, [])
        elif sc.get('type') == 'chart' and sc.get('real'):
            sc['_real'] = real
        if sc.get('type') == 'levels' and not sc.get('rows'):
            sc['rows'] = rows
        if sc.get('type') == 'news' and 'events' not in sc:
            sc['events'] = data.get('events', [])


def slug(s):
    return re.sub(r'[^a-z0-9]+', '_', str(s).lower()).strip('_')[:50] or 'video'


def trim_silence(a, thr=0.01):
    idx = np.where(np.abs(a) > thr)[0]
    if len(idx) == 0:
        return a
    return a[max(0, idx[0] - int(SR * 0.03)):min(len(a), idx[-1] + int(SR * 0.08))]


def music(n, seed):
    """Soft minimal beat + pad, generated procedurally (no licensing issues)."""
    tt = np.arange(n) / SR
    root = [55.0, 58.27, 61.74, 65.41][seed % 4]
    pad = sum(w * np.sin(2 * np.pi * root * m * tt + 1.5 * np.sin(2 * np.pi * 0.06 * tt)) for m, w in [(1, 1), (1.5, .5), (2, .45), (2.5, .2)])
    pad = pad / np.abs(pad).max() * 0.05
    bpm = 92
    beat = np.zeros(n, dtype=np.float32)
    L = int(SR * 0.18); tk = np.arange(L) / SR
    kick = np.sin(2 * np.pi * (50 + 70 * np.exp(-tk * 30)) * tk) * np.exp(-tk * 18) * 0.12
    hat_rng = np.random.default_rng(seed)
    Lh = int(SR * 0.04)
    hat = hat_rng.standard_normal(Lh) * np.exp(-np.arange(Lh) / SR * 120) * 0.012
    spb = 60 / bpm
    k = 0
    while k * spb * SR < n:
        i = int(k * spb * SR)
        if k % 2 == 0:
            m = min(L, n - i); beat[i:i + m] += kick[:m]
        j = int((k + 0.5) * spb * SR)
        if j < n:
            m = min(Lh, n - j); beat[j:j + m] += hat[:m]
        k += 1
    fade = np.minimum(1, np.minimum(tt / 1.5, (tt[-1] - tt) / 2.0 + 1e-9))
    return ((pad + beat) * fade).astype(np.float32)


def whoosh_track(n, starts):
    rng = np.random.default_rng(5)
    L = int(SR * 0.5); tt = np.arange(L) / SR
    nz = rng.standard_normal(L)
    sp = np.fft.rfft(nz); fr = np.fft.rfftfreq(L, 1 / SR); sp[(fr < 500) | (fr > 6000)] = 0
    nz = np.fft.irfft(sp, L)
    env = np.minimum(tt / 0.25, 1) * np.exp(-np.maximum(tt - 0.25, 0) * 14)
    wh = (nz / np.abs(nz).max() * env * 0.10).astype(np.float32)
    out = np.zeros(n, dtype=np.float32)
    for s in starts[1:]:
        i = int(max(0, s - 0.2) * SR)
        m = min(L, n - i)
        if m > 0:
            out[i:i + m] += wh[:m]
    return out


def build(cfg, out_dir=None, workers=2, log=print):
    import soundfile as sf
    from kokoro_onnx import Kokoro
    from multiprocessing import Pool
    out_dir = out_dir or OUT_DIR
    os.makedirs(out_dir, exist_ok=True)
    name = slug(cfg.get('title', 'golden_pips'))
    work = os.path.join(out_dir, 'gp_work_' + name)
    os.makedirs(work, exist_ok=True)
    scenes = [s for s in cfg.get('scenes', []) if isinstance(s, dict)]
    cfg['scenes'] = scenes
    k = Kokoro(os.path.join(MODEL_DIR, 'kokoro-v1.0.onnx'), os.path.join(MODEL_DIR, 'voices-v1.0.bin'))
    voice = str(cfg.get('voice', 'am_michael'))
    lang = 'en-gb' if voice.startswith('b') else 'en-us'
    speed = float(cfg.get('speed', 1.05) or 1.05)
    segs, durs = [], []
    log(f'Scenes: {len(scenes)} -> voice-over ({voice})')
    for sc in scenes:
        say = str(sc.get('say', '') or '').strip()
        if say:
            a, _ = k.create(say, voice=voice, speed=speed, lang=lang)
            a = trim_silence(np.asarray(a, dtype=np.float32))
        else:
            a = np.zeros(int(SR * 1.5), dtype=np.float32)
        sc['_speech'] = [0.25, 0.25 + len(a) / SR]
        a = np.concatenate([np.zeros(int(SR * 0.25)), a, np.zeros(int(SR * 0.45))]).astype(np.float32)
        if sc.get('type') == 'cta':
            a = np.concatenate([a, np.zeros(int(SR * 1.2), dtype=np.float32)])
        segs.append(a); durs.append(len(a) / SR)
    frames, cum = [], 0.0
    for d in durs:
        s0 = round(cum * FPS); cum += d; frames.append((round(cum * FPS) - s0) / FPS)
    total = sum(frames)
    vo = np.concatenate(segs)
    vo = np.pad(vo, (0, max(0, int(total * SR) - len(vo))))[:int(total * SR)]
    starts = list(np.cumsum([0] + frames[:-1]))
    for j, sc in enumerate(scenes):
        sc['_idx'], sc['_t0'], sc['_T'] = j, float(starts[j]), float(total)
    prep(cfg)
    seed = int(hashlib.md5(name.encode()).hexdigest()[:4], 16)
    mix = vo / max(1e-6, np.abs(vo).max()) * 0.92 + music(len(vo), seed) + whoosh_track(len(vo), starts)
    sf.write(os.path.join(work, 'audio.wav'), mix.astype(np.float32), SR)
    log(f'Voice-over {total:.1f} s -> rendering')
    jobs = [(cfg, i, frames[i], os.path.join(work, f'scene_{i+1:02d}.mp4')) for i in range(len(scenes))]
    with Pool(workers) as pool:
        res = pool.map(render_scene, jobs)
    if not all(res):
        raise RuntimeError('scene render failed')
    lst = os.path.join(work, 'list.txt')
    open(lst, 'w').write(''.join(f"file 'scene_{i+1:02d}.mp4'\n" for i in range(len(scenes))))
    out = os.path.join(out_dir, f'{name}.mp4')
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', lst, '-i', os.path.join(work, 'audio.wav'),
                    '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-ar', '48000',
                    '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', out], check=True)
    log(f'Done: {out}')
    return out


if __name__ == '__main__':
    cfg = json.load(open(sys.argv[1]))
    if len(sys.argv) > 2 and sys.argv[2] == 'stills':
        os.makedirs(os.path.join(OUT_DIR, 'stills'), exist_ok=True)
        for i in range(len(cfg['scenes'])):
            still(cfg, i, 6.0, 4.5, os.path.join(OUT_DIR, 'stills', f's{i+1:02d}.png'))
    else:
        build(cfg)
