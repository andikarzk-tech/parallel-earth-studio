"""
Big Head Life engine: one JSON config -> Kokoro voice-over + AI cartoon backgrounds + animated
big-head caricature (cairo) + captions + bouncy music -> finished 1080x1920 MP4.

Config:
{"title": "...", "voice": "am_puck",
 "scenes": [{"setting": "messy bedroom at night", "expression": "sleepy", "prop": "alarm",
             "caption": "ME AT 6:00 AM", "say": "Narration for this beat."}, ...]}

Env: BHL_MODEL_DIR (kokoro-v1.0.onnx, voices-v1.0.bin), CF_ACCOUNT_ID + CF_API_TOKEN (optional backgrounds)
"""
import base64
import hashlib
import json
import math
import os
import re
import subprocess

import numpy as np
import cairocffi as cairo

W, H, FPS, SR = 1080, 1920, 30, 24000
MODEL_DIR = os.environ.get('BHL_MODEL_DIR', 'models')
FONT = os.environ.get('BHL_FONT', 'DejaVu Sans')

NAVY = (0x1E / 255, 0x19 / 255, 0x1A / 255)   # near-black outline (cut-out paper look)
UI_NAVY = (0x1B / 255, 0x1F / 255, 0x3B / 255)
YELLOW = (1.0, 0xD2 / 255, 0x3F / 255)
SKIN = (1.0, 0xCF / 255, 0xA8 / 255)
CHEEK = (1.0, 0x8F / 255, 0x8F / 255)
TEAL = (0x16 / 255, 0xB8 / 255, 0xA6 / 255)
WHITE = (1.0, 1.0, 1.0)
CORAL = (1.0, 0x5A / 255, 0x5F / 255)
SKY = (0x6C / 255, 0xC7 / 255, 1.0)
RED = (0.93, 0.25, 0.25)

EXPRESSIONS = ('happy', 'shock', 'panic', 'sleepy', 'angry', 'sad', 'smug', 'cry', 'love', 'confused')
PROPS = ('none', 'alarm', 'phone', 'wallet', 'coffee', 'laptop', 'food', 'money', 'clock', 'bed', 'door', 'window', 'sofa', 'bag')
ART_STYLE = ('flat 2D cartoon background illustration, bright cheerful colors, simple shapes, thick clean outlines, '
             'empty scene with no people and no characters, no text, no letters, vertical composition, '
             'wide space in the lower half, children cartoon style')


# ---------------------------------------------------------------- helpers
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease_back(x, s=1.7):
    x = clamp(x) - 1
    return 1 + (s + 1) * x ** 3 + s * x ** 2


def ellipse(ctx, cx, cy, rx, ry):
    ctx.save()
    ctx.translate(cx, cy)
    ctx.scale(max(rx, 0.01), max(ry, 0.01))
    ctx.arc(0, 0, 1, 0, 2 * math.pi)
    ctx.restore()


def fill_stroke(ctx, fill, lw, a=1.0):
    ctx.set_source_rgba(*fill, a)
    ctx.fill_preserve()
    ctx.set_source_rgba(*NAVY, a)
    ctx.set_line_width(lw)
    ctx.stroke()


def shade(c, k=0.88):
    return tuple(max(0.0, x * k) for x in c)


def shaded_fill(ctx, col, lw, bx, by, bw, bh, a=1.0, light=(-0.22, -0.24)):
    """Fill the current path with a cel-shaded look (darker lower-right crescent, soft highlight), then outline it.
    (bx, by, bw, bh) = approximate centre + half-size of the shape."""
    path = ctx.copy_path()
    ctx.save()
    ctx.clip_preserve()
    ctx.set_source_rgba(*shade(col), a)
    ctx.fill()
    ellipse(ctx, bx + bw * light[0], by + bh * light[1], bw * 1.02, bh * 1.02)
    ctx.set_source_rgba(*col, a)
    ctx.fill()
    ellipse(ctx, bx + bw * -0.42, by + bh * -0.50, bw * 0.30, bh * 0.20)
    ctx.set_source_rgba(1, 1, 1, 0.13 * a)
    ctx.fill()
    ctx.restore()
    ctx.new_path()
    ctx.append_path(path)
    ctx.set_source_rgba(*NAVY, a)
    ctx.set_line_width(lw)
    ctx.stroke()


def slug(s):
    return re.sub(r'[^a-z0-9]+', '_', str(s).lower()).strip('_')[:60] or 'video'


# ---------------------------------------------------------------- mascot
def face(ctx, cx, cy, r, expr='happy', mouth=0.0, t=0.0, who='me', hair_lag=0.0, vis=None, gaze=0.0,
         brow_up=0.0, blink_now=False, side=False, back=False, gaze_y=0.0):
    """Head of a character. side=True: profile facing right (the viewer sees his left side). r = head radius. mouth 0..1 = how open (talking). hair_lag = spring offset (-1..1)."""
    lw = r * 0.07
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    skin = CAST.get(who, CAST['me'])['skin']
    if who == 'mom':  # bun behind the head
        ellipse(ctx, cx, cy - r * 0.95, r * 0.38, r * 0.30)
        fill_stroke(ctx, (0.35, 0.22, 0.15), lw)

    # ears + head
    for sx in (() if side else (-1, 1)):
        ex_ = cx + sx * r * 0.98
        ellipse(ctx, ex_, cy + r * 0.08, r * 0.16, r * 0.22)
        shaded_fill(ctx, skin, lw, ex_, cy + r * 0.08, r * 0.16, r * 0.22)
        ctx.arc(ex_ + sx * r * 0.01, cy + r * 0.08, r * 0.08, math.pi * 0.6 if sx > 0 else -math.pi * 0.4,
                math.pi * 1.4 if sx > 0 else math.pi * 0.4)
        ctx.set_source_rgb(*shade(skin, 0.7))
        ctx.set_line_width(lw * 0.6)
        ctx.stroke()
    ellipse(ctx, cx, cy, r, r * 0.94)
    shaded_fill(ctx, skin, lw * 1.1, cx, cy, r, r * 0.94)
    if side:
        # one ear in the middle of the head, nose bump on the front edge
        ex_ = cx - r * 0.12
        ellipse(ctx, ex_, cy + r * 0.10, r * 0.15, r * 0.21)
        shaded_fill(ctx, skin, lw * 0.8, ex_, cy + r * 0.10, r * 0.15, r * 0.21)
        ctx.arc(ex_ + r * 0.02, cy + r * 0.10, r * 0.07, -math.pi * 0.4, math.pi * 0.4)
        ctx.set_source_rgb(*shade(skin, 0.7))
        ctx.set_line_width(lw * 0.6)
        ctx.stroke()
        hair(ctx, cx - r * 0.12, cy, r, who, expr, hair_lag, lw)
        nx, ny = cx + r * 0.97, cy + r * 0.08
        ellipse(ctx, nx, ny, r * 0.13, r * 0.11)
        ctx.set_source_rgb(*skin)
        ctx.fill()
        ctx.arc(nx, ny, r * 0.13, -math.pi * 0.55, math.pi * 0.55)
        ctx.set_source_rgb(*NAVY)
        ctx.set_line_width(lw * 1.1)
        ctx.stroke()
    else:
        hair(ctx, cx, cy, r, who, expr, hair_lag, lw)
        if back:
            return
        # nose
        ctx.move_to(cx - r * 0.03, cy + r * 0.06)
        ctx.curve_to(cx + r * 0.09, cy + r * 0.08, cx + r * 0.09, cy + r * 0.17, cx - r * 0.02, cy + r * 0.17)
        ctx.set_source_rgb(*shade(skin, 0.62))
        ctx.set_line_width(lw * 0.65)
        ctx.stroke()
    eye_sides = ((1, 0.46),) if side else ((-1, 0.36), (1, 0.36))
    if back:  # seen from behind: just the back of the head and the hair
        return

    # eyebrows
    brow = {'angry': (0.10, -0.10), 'sad': (-0.08, 0.08), 'cry': (-0.08, 0.08), 'shock': (-0.10, 0.0),
            'panic': (-0.06, 0.05), 'smug': (0.02, -0.06), 'confused': (-0.10, 0.06)}.get(expr, (0.0, 0.0))
    ctx.save()
    ctx.translate(0, -r * 0.08 * brow_up)
    ctx.set_source_rgb(*NAVY)
    ctx.set_line_width(lw * 1.1)
    for sx, ex_k in eye_sides:
        ex = cx + sx * r * ex_k
        if expr == 'angry':  # straight brows slanting down toward the nose
            ctx.move_to(ex + sx * r * 0.2, cy - r * 0.55)
            ctx.line_to(ex - sx * r * 0.16, cy - r * 0.38)
            ctx.set_source_rgb(*NAVY)
            ctx.stroke()
            continue
        inner, outer = brow
        if expr == 'confused' and sx > 0:
            inner, outer = 0.05, -0.05
        yin = cy - r * (0.47 - inner)
        yout = cy - r * (0.47 - outer)
        ctx.move_to(ex - sx * r * 0.17, yin if sx > 0 else yout)
        ctx.curve_to(ex - sx * r * 0.05, cy - r * 0.56 + inner * r * 0.5, ex + sx * r * 0.08, cy - r * 0.56,
                     ex + sx * r * 0.18, yout if sx > 0 else yin)
        ctx.stroke()

    ctx.restore()
    # eyes
    blink = (t % 3.7) < 0.12 or blink_now
    for sx, ex_k in eye_sides:
        ex, ey = cx + sx * r * ex_k, cy - r * 0.14
        if expr == 'sleepy' or blink:
            ctx.move_to(ex - r * 0.2, ey + r * 0.02)
            ctx.curve_to(ex - r * 0.1, ey + r * 0.12, ex + r * 0.1, ey + r * 0.12, ex + r * 0.2, ey + r * 0.02)
            ctx.set_source_rgb(*NAVY)
            ctx.set_line_width(lw * 1.1)
            ctx.stroke()
            continue
        if expr == 'love':
            heart(ctx, ex, ey, r * 0.22, CORAL, lw * 0.6)
            continue
        if expr == 'smug':
            ellipse(ctx, ex, ey, r * 0.22, r * 0.14)
            fill_stroke(ctx, WHITE, lw)
            ctx.set_source_rgb(*NAVY)
            ellipse(ctx, ex + r * 0.06, ey + r * 0.02, r * 0.09, r * 0.09)
            ctx.fill()
            continue
        big = 1.25 if expr in ('shock', 'panic') else 1.0
        ellipse(ctx, ex, ey, r * 0.24 * big, r * 0.27 * big)
        fill_stroke(ctx, WHITE, lw)
        jitter = math.sin(t * 40) * r * 0.02 if expr == 'panic' else 0
        pr = 0.07 if expr in ('shock', 'panic') else 0.11
        look = (0.0 if expr in ('shock', 'panic', 'confused') else 0.07) + gaze * 0.07
        if side:
            look = 0.09  # looking where he is going
        ctx.set_source_rgb(*NAVY)
        gyo = gaze_y * r * 0.10                      # looking down at a phone / up at the sky
        ellipse(ctx, ex + r * look + jitter, ey + r * 0.02 + gyo, r * pr, r * (pr + 0.02))
        ctx.fill()
        ctx.set_source_rgb(*WHITE)
        ctx.arc(ex + r * (look + 0.03) + jitter, ey - r * 0.03 + gyo, r * 0.03, 0, 2 * math.pi)
        ctx.fill()

    # cheeks
    ctx.set_source_rgba(*CHEEK, 0.75 if expr in ('love', 'smug') else 0.5)
    for sx in ((0.48,) if side else (-0.62, 0.62)):
        ellipse(ctx, cx + sx * r, cy + r * 0.26, r * 0.13, r * 0.08)
        ctx.fill()

    # mouth (squeezed and moved to the front in profile)
    mx, my = (cx + r * 0.62, cy + r * 0.34) if side else (cx, cy + r * 0.32)
    ctx.save()
    if side:
        ctx.translate(mx, my)
        ctx.scale(0.55, 1)
        ctx.translate(-mx, -my)
    o = clamp(mouth)
    ctx.set_line_width(lw)
    if vis and vis != 'rest' and expr not in ('sleepy',):
        viseme_mouth(ctx, mx, my, r, vis, expr, lw, mouth)
    elif expr in ('happy', 'love') or (o > 0.15 and expr not in ('sad', 'cry', 'smug', 'angry', 'confused', 'sleepy', 'panic', 'shock')):
        depth = 0.18 + 0.30 * max(o, 0.5)
        wid = 0.40
        ctx.move_to(mx - r * wid, my)
        ctx.curve_to(mx - r * wid * 0.75, my + r * depth * 1.4, mx + r * wid * 0.75, my + r * depth * 1.4, mx + r * wid, my)
        ctx.close_path()
        ctx.save()
        ctx.clip_preserve()
        fill_stroke(ctx, NAVY, lw)
        ctx.set_source_rgb(*CORAL)
        ellipse(ctx, mx, my + r * depth * 1.1, r * 0.2, r * 0.12)
        ctx.fill()
        ctx.set_source_rgb(*WHITE)
        ctx.rectangle(mx - r * wid, my - r * 0.01, r * wid * 2, r * 0.08)
        ctx.fill()
        ctx.restore()
        ctx.move_to(mx - r * wid, my)
        ctx.curve_to(mx - r * wid * 0.75, my + r * depth * 1.4, mx + r * wid * 0.75, my + r * depth * 1.4, mx + r * wid, my)
        ctx.close_path()
        ctx.set_source_rgb(*NAVY)
        ctx.stroke()
    elif expr in ('shock', 'panic'):
        ellipse(ctx, mx, my + r * 0.08, r * (0.13 if expr == 'shock' else 0.2), r * (0.15 + 0.08 * o))
        fill_stroke(ctx, NAVY, lw)
        ctx.set_source_rgb(*CORAL)
        ellipse(ctx, mx, my + r * 0.16, r * 0.07, r * 0.05)
        ctx.fill()
    elif expr in ('sad', 'cry', 'angry'):
        open_ = 0.06 + 0.14 * o
        ctx.move_to(mx - r * 0.28, my + r * 0.16)
        ctx.curve_to(mx - r * 0.15, my - r * open_, mx + r * 0.15, my - r * open_, mx + r * 0.28, my + r * 0.16)
        if expr == 'angry':
            ctx.close_path()
            fill_stroke(ctx, NAVY, lw)
        else:
            ctx.set_source_rgb(*NAVY)
            ctx.stroke()
    elif expr == 'smug':
        ctx.move_to(mx - r * 0.22, my + r * 0.06)
        ctx.curve_to(mx - r * 0.05, my + r * 0.12, mx + r * 0.15, my + r * 0.08, mx + r * 0.28, my - r * 0.06)
        ctx.set_source_rgb(*NAVY)
        ctx.stroke()
    else:  # confused / sleepy
        ctx.move_to(mx - r * 0.2, my + r * 0.08)
        for i in range(1, 5):
            ctx.line_to(mx - r * 0.2 + i * r * 0.1, my + r * (0.08 + (0.05 if i % 2 else -0.0)))
        ctx.set_source_rgb(*NAVY)
        ctx.stroke()
        if o > 0.2:
            ellipse(ctx, mx, my + r * 0.12, r * 0.08, r * 0.06 * (1 + o))
            fill_stroke(ctx, NAVY, lw * 0.6)
    ctx.restore()

    # extras per expression
    if expr == 'panic' or expr == 'shock':
        for k, (dx, dy) in enumerate(((0.80, -0.55), (-0.85, -0.45))):
            yy = cy + r * dy + ((t * 0.6 + k * 0.5) % 1.0) * r * 0.25
            drop(ctx, cx + r * dx, yy, r * 0.12, lw)
    if expr == 'cry':
        for sx in (-1, 1):
            k = (t * 1.2 + (sx > 0) * 0.5) % 1.0
            drop(ctx, cx + sx * r * 0.36, cy + r * (0.05 + k * 0.55), r * 0.08, lw * 0.7)
    if expr == 'angry':
        vx, vy, s = cx + r * 0.62, cy - r * 0.62, r * 0.13 * (1 + 0.1 * math.sin(t * 12))
        ctx.set_source_rgb(*RED)
        ctx.set_line_width(lw * 0.9)
        for a0 in range(4):
            ang = a0 * math.pi / 2 + math.pi / 4
            ctx.move_to(vx + math.cos(ang) * s * 0.4, vy + math.sin(ang) * s * 0.4)
            ctx.line_to(vx + math.cos(ang) * s, vy + math.sin(ang) * s)
        ctx.stroke()
    if expr == 'sleepy':
        for k in range(3):
            ph = (t * 0.5 + k / 3) % 1.0
            zx, zy, zs = cx + r * (0.75 + ph * 0.4), cy - r * (0.6 + ph * 0.7), r * (0.12 + ph * 0.1)
            text_outline(ctx, 'Z', zx, zy, zs * 1.6, WHITE, NAVY, a=1 - ph)
    if expr == 'confused':
        text_outline(ctx, '?', cx + r * 0.95, cy - r * 0.75 + math.sin(t * 3) * r * 0.05, r * 0.5, YELLOW, NAVY)
    if expr == 'love':
        for k in range(2):
            ph = (t * 0.6 + k * 0.5) % 1.0
            heart(ctx, cx + r * (0.9 - k * 1.8), cy - r * (0.5 + ph * 0.6), r * 0.13, CORAL, lw * 0.5, a=1 - ph)


def drop(ctx, x, y, s, lw):
    ctx.move_to(x, y - s * 1.6)
    ctx.curve_to(x + s, y, x + s * 0.9, y + s * 0.9, x, y + s * 0.9)
    ctx.curve_to(x - s * 0.9, y + s * 0.9, x - s, y, x, y - s * 1.6)
    ctx.close_path()
    fill_stroke(ctx, SKY, lw * 0.7)


def heart(ctx, x, y, s, col, lw, a=1.0):
    ctx.move_to(x, y + s * 0.9)
    ctx.curve_to(x - s * 1.6, y - s * 0.2, x - s * 0.7, y - s * 1.3, x, y - s * 0.45)
    ctx.curve_to(x + s * 0.7, y - s * 1.3, x + s * 1.6, y - s * 0.2, x, y + s * 0.9)
    ctx.close_path()
    fill_stroke(ctx, col, lw, a)


# ---------------------------------------------------------------- lip sync (visemes)
VIS_OF = {'a': 'A', 'i': 'E', 'e': 'E', 'y': 'E', 'o': 'O', 'u': 'U', 'w': 'U', 'q': 'U', 'm': 'M', 'b': 'M', 'p': 'M',
          'f': 'F', 'v': 'F', 'l': 'L', 't': 'L', 'd': 'L', 'n': 'L', 'th': 'L', 's': 'E', 'z': 'E', 'c': 'E', 'k': 'E',
          'g': 'E', 'j': 'E', 'r': 'O', 'h': 'A', 'x': 'E', 'sh': 'U', 'ch': 'U', 'oo': 'U', 'ee': 'E', 'ou': 'O'}


def letters_to_vis(word):
    w = re.sub(r'[^a-z]', '', word.lower())
    out, i = [], 0
    while i < len(w):
        two = w[i:i + 2]
        if two in VIS_OF:
            out.append(VIS_OF[two])
            i += 2
            continue
        out.append(VIS_OF.get(w[i], 'E'))
        i += 1
    # drop silent trailing e, merge repeats
    if len(out) > 2 and w.endswith('e'):
        out.pop()
    merged = [v for j, v in enumerate(out) if j == 0 or v != out[j - 1]]
    return merged or ['A']


def viseme_track(wt, env, n):
    """Per-frame mouth shape from word timings (letters -> visemes), muted where the audio is quiet."""
    track = ['rest'] * n
    for word, a, b in wt:
        vs = letters_to_vis(word)
        for f in range(int(a * FPS), min(n, int(b * FPS) + 1)):
            k = (f / FPS - a) / max(b - a, 1e-3)
            track[f] = vs[min(len(vs) - 1, int(k * len(vs)))]
    for f in range(n):
        if f < len(env) and env[f] < 0.10:
            track[f] = 'rest'
    # hold each shape at least 2 frames so it reads (no flicker)
    for f in range(1, n - 1):
        if track[f] != track[f - 1] and track[f + 1] != track[f]:
            track[f] = track[f - 1]
    return track


def refine_visemes(track, a, env):
    """Pick vowel shapes from the real audio: bright sound (high spectral centroid) -> E, dark -> O/U, middle -> A.
    Closures (M, F) and pauses keep coming from the text timing."""
    hop = SR // FPS
    cents = []
    win = np.hanning(hop)
    freqs = np.fft.rfftfreq(hop, 1 / SR)
    for i in range(len(track)):
        seg = a[i * hop:(i + 1) * hop]
        if len(seg) < hop:
            cents.append(0.0)
            continue
        mag = np.abs(np.fft.rfft(seg * win))
        cents.append(float((mag * freqs).sum() / (mag.sum() + 1e-9)))
    voiced = [c for c, e in zip(cents, env) if e > 0.1 and c > 0]
    if len(voiced) < 5:
        return track
    lo, hi = np.percentile(voiced, 30), np.percentile(voiced, 72)
    out = list(track)
    for f, v in enumerate(track):
        if v in ('rest', 'M', 'F'):
            continue
        c = cents[f]
        if c >= hi:
            out[f] = 'E'
        elif c <= lo:
            out[f] = 'U' if v == 'U' or (f < len(env) and env[f] < 0.35) else 'O'
        else:
            out[f] = 'L' if v == 'L' else 'A'
    for f in range(1, len(out) - 1):
        if out[f] != out[f - 1] and out[f + 1] != out[f]:
            out[f] = out[f - 1]
    return out


def viseme_mouth(ctx, mx, my, r, vis, expr, lw, open_k=1.0):
    corner = {'happy': 0.06, 'love': 0.06, 'smug': 0.04, 'sad': -0.05, 'cry': -0.06, 'angry': -0.04}.get(expr, 0.0)
    w, h, teeth_top, teeth_bot, tongue = {
        'A': (0.30, 0.30, True, False, True), 'E': (0.36, 0.15, True, True, False), 'O': (0.17, 0.22, False, False, True),
        'U': (0.10, 0.11, False, False, False), 'F': (0.26, 0.10, True, False, False), 'L': (0.26, 0.19, True, False, True),
        'M': (0.22, 0.0, False, False, False)}.get(vis, (0.2, 0.12, False, False, False))
    w *= r
    h *= r * (0.55 + 0.6 * clamp(open_k))
    cy_ = my + r * 0.06
    if vis == 'M':  # lips pressed together
        ctx.move_to(mx - w, cy_ - corner * r)
        ctx.curve_to(mx - w * 0.4, cy_ + r * 0.03, mx + w * 0.4, cy_ + r * 0.03, mx + w, cy_ - corner * r)
        ctx.set_source_rgb(*NAVY)
        ctx.set_line_width(lw * 1.2)
        ctx.stroke()
        return
    ctx.move_to(mx - w, cy_ - corner * r)
    ctx.curve_to(mx - w * 0.6, cy_ - h * 0.55, mx + w * 0.6, cy_ - h * 0.55, mx + w, cy_ - corner * r)
    ctx.curve_to(mx + w * 0.7, cy_ + h * 1.05, mx - w * 0.7, cy_ + h * 1.05, mx - w, cy_ - corner * r)
    ctx.close_path()
    path = ctx.copy_path()
    ctx.save()
    ctx.clip_preserve()
    ctx.set_source_rgb(*NAVY)
    ctx.fill()
    if tongue:
        ellipse(ctx, mx, cy_ + h * 0.75, w * 0.55, h * 0.45)
        ctx.set_source_rgb(*CORAL)
        ctx.fill()
    ctx.set_source_rgb(1, 1, 1)
    if teeth_top:
        ctx.rectangle(mx - w, cy_ - h, w * 2, h * 0.62)
        ctx.fill()
    if teeth_bot:
        ctx.rectangle(mx - w, cy_ + h * 0.55, w * 2, h)
        ctx.fill()
    ctx.restore()
    ctx.new_path()
    ctx.append_path(path)
    ctx.set_source_rgb(*NAVY)
    ctx.set_line_width(lw)
    ctx.stroke()
    if vis == 'F':  # lower lip under the teeth
        ctx.move_to(mx - w * 0.7, cy_ + h * 0.5)
        ctx.curve_to(mx - w * 0.3, cy_ + h * 1.2, mx + w * 0.3, cy_ + h * 1.2, mx + w * 0.7, cy_ + h * 0.5)
        ctx.set_source_rgb(*CORAL)
        ctx.set_line_width(lw * 0.9)
        ctx.stroke()


# ---------------------------------------------------------------- cast + rig (v2)
CAST = {
    'me': {'skin': SKIN, 'shirt': TEAL, 'pants': (0.25, 0.32, 0.55), 'shoes': NAVY},
    'boss': {'skin': (0.98, 0.80, 0.66), 'shirt': (0.30, 0.33, 0.40), 'pants': (0.22, 0.24, 0.30), 'shoes': (0.12, 0.10, 0.10)},
    'friend': {'skin': (0.82, 0.60, 0.42), 'shirt': (1.0, 0.55, 0.30), 'pants': (0.30, 0.45, 0.70), 'shoes': (0.95, 0.95, 0.95)},
    'mom': {'skin': (1.0, 0.84, 0.72), 'shirt': (0.85, 0.40, 0.60), 'pants': (0.55, 0.30, 0.50), 'shoes': (0.40, 0.20, 0.30)},
}
ACTIONS = ('sit', 'idle', 'talk', 'walk', 'run', 'jump', 'fall', 'facepalm', 'shrug', 'point', 'dance', 'sleep', 'shiver', 'type', 'celebrate',
           'phone_look', 'phone_call', 'knock', 'peek', 'hide', 'sofa_sit', 'reach')
OTHERS = ('none', 'boss', 'friend', 'mom', 'cat')
FXS = ('none', 'impact', 'speed', 'sparkle', 'rain', 'idea', 'hearts', 'stars', 'fire')


LEG = 1.12    # hip height when standing (long stick legs), in head radii
SEAT = 0.58   # hip height when sitting (shin length + a little)


def head_height(action):
    """Head centre above the floor, in head radii."""
    return (SEAT if action in ('sit', 'sofa_sit') else LEG) + 0.62 + 0.85


def office_chair(ctx, x, hip_y, r, lw):
    dark, mid = (0.22, 0.24, 0.30), (0.30, 0.33, 0.42)
    rr(ctx, x - r * 0.52, hip_y - r * 0.95, r * 1.04, r * 0.92, r * 0.14)          # backrest (behind the body)
    shaded_fill(ctx, mid, lw * 0.8, x, hip_y - r * 0.5, r * 0.52, r * 0.46)
    rr(ctx, x - r * 0.06, hip_y + r * 0.05, r * 0.12, r * 0.55, r * 0.03)          # stem
    fill_stroke(ctx, dark, lw * 0.6)
    for ang in (-0.5, 0.0, 0.5):                                                     # star base + wheels
        ex_, ey_ = x + math.sin(ang) * r * 0.6, hip_y + r * 0.88
        ctx.move_to(x, hip_y + r * 0.62)
        ctx.line_to(ex_, ey_)
        ctx.set_source_rgb(*NAVY)
        ctx.set_line_width(lw * 1.1)
        ctx.stroke()
        ellipse(ctx, ex_, ey_ + r * 0.03, r * 0.05, r * 0.05)
        fill_stroke(ctx, dark, lw * 0.4)
    ellipse(ctx, x, hip_y + r * 0.02, r * 0.55, r * 0.12)                          # seat
    shaded_fill(ctx, mid, lw * 0.8, x, hip_y, r * 0.55, r * 0.12)


def paper_sign(ctx, x, y, s, text, rot=0.0):
    """A sheet of paper / memo with readable text (like the memos in story-cartoon channels)."""
    text = str(text or '').strip()[:60]
    ctx.save()
    ctx.translate(x, y)
    ctx.rotate(rot)
    w, h = s * 1.1, s * 1.45
    ctx.rectangle(-w / 2 + s * 0.04, -h / 2 + s * 0.05, w, h)                     # soft shadow
    ctx.set_source_rgba(0, 0, 0, 0.18)
    ctx.fill()
    ctx.rectangle(-w / 2, -h / 2, w, h)
    fill_stroke(ctx, (0.99, 0.99, 0.97), s * 0.02)
    ctx.rectangle(-w / 2 + s * 0.06, -h / 2 + s * 0.08, w - s * 0.12, s * 0.2)      # header band
    ctx.set_source_rgb(*YELLOW)
    ctx.fill()
    words = text.upper().split()
    lines, cur = [], ''
    for wd in words:
        nxt = (cur + ' ' + wd).strip()
        if len(nxt) <= 11 or not cur:
            cur = nxt
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    lines = lines[:4] or ['NOTE']
    ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    size = s * 0.17
    for i, ln in enumerate(lines):
        ctx.set_font_size(size)
        tw = ctx.text_extents(ln)[4]
        if tw > w * 0.86:
            ctx.set_font_size(size * w * 0.86 / tw)
            tw = w * 0.86
        ctx.move_to(-tw / 2, -h / 2 + s * 0.5 + i * size * 1.3)
        ctx.set_source_rgb(*(RED if i == len(lines) - 1 and len(lines) > 1 else NAVY))
        ctx.show_text(ln)
    for k in range(3):                                                               # filler text lines
        yy = h / 2 - s * (0.38 - k * 0.1)
        ctx.move_to(-w / 2 + s * 0.12, yy)
        ctx.line_to(w / 2 - s * (0.12 + 0.15 * k), yy)
    ctx.set_source_rgba(*NAVY, 0.25)
    ctx.set_line_width(s * 0.025)
    ctx.stroke()
    ctx.restore()


def hair(ctx, cx, cy, r, who, expr, lag, lw):
    ctx.set_source_rgb(*NAVY)
    if who == 'me':
        up = 1.45 if expr in ('shock', 'panic') else 1.0
        ctx.set_line_width(lw * 1.3)
        for dx, h, lean in ((-0.18, 0.30, -0.12), (0.0, 0.40, 0.0), (0.18, 0.28, 0.14)):
            x0, y0 = cx + dx * r, cy - r * 0.90
            h *= up
            sw = lag * r * 0.35 * h
            ctx.move_to(x0, y0)
            ctx.curve_to(x0 + lean * r, y0 - h * r * 0.5, x0 + lean * r * 1.6 + sw * 0.5, y0 - h * r * 0.8,
                         x0 + lean * r * 2.2 + sw, y0 - h * r)
            ctx.stroke()
    elif who == 'boss':  # grey side hair + mustache
        for sx in (-1, 1):
            ellipse(ctx, cx + sx * r * 0.82, cy - r * 0.35, r * 0.22, r * 0.28)
            fill_stroke(ctx, (0.75, 0.75, 0.78), lw * 0.8)
        ctx.move_to(cx - r * 0.32, cy + r * 0.24)
        ctx.curve_to(cx - r * 0.15, cy + r * 0.08, cx, cy + r * 0.20, cx, cy + r * 0.20)
        ctx.curve_to(cx, cy + r * 0.20, cx + r * 0.15, cy + r * 0.08, cx + r * 0.32, cy + r * 0.24)
        ctx.curve_to(cx + r * 0.15, cy + r * 0.20, cx, cy + r * 0.24, cx - r * 0.32, cy + r * 0.24)
        fill_stroke(ctx, (0.45, 0.45, 0.50), lw * 0.6)
    elif who == 'friend':  # cap
        ctx.move_to(cx - r * 0.95, cy - r * 0.30)
        ctx.curve_to(cx - r * 0.95, cy - r * 1.15, cx + r * 0.95, cy - r * 1.15, cx + r * 0.95, cy - r * 0.30)
        ctx.close_path()
        fill_stroke(ctx, (0.20, 0.55, 0.95), lw)
        ctx.move_to(cx + r * 0.30, cy - r * 0.36)
        ctx.curve_to(cx + r * 0.9, cy - r * 0.42, cx + r * 1.35, cy - r * 0.30, cx + r * 1.40, cy - r * 0.22)
        ctx.line_to(cx + r * 0.30, cy - r * 0.26)
        ctx.close_path()
        fill_stroke(ctx, (0.20, 0.55, 0.95), lw)
    elif who == 'mom':  # fringe
        ctx.move_to(cx - r * 0.95, cy - r * 0.15)
        ctx.curve_to(cx - r * 1.0, cy - r * 1.05, cx + r * 1.0, cy - r * 1.05, cx + r * 0.95, cy - r * 0.15)
        ctx.curve_to(cx + r * 0.5, cy - r * 0.55, cx - r * 0.2, cy - r * 0.50, cx - r * 0.95, cy - r * 0.15)
        fill_stroke(ctx, (0.35, 0.22, 0.15), lw)


def ik(ax, ay, bx, by, l1, l2, prefer):
    """Two-bone inverse kinematics: joint between root (ax, ay) and target (bx, by) with bone lengths l1, l2.
    prefer = (px, py) direction the joint should bulge towards (elbows out/down, knees forward).
    Returns (jx, jy, ex, ey): joint and the reachable end point (target clamped to full reach)."""
    dx, dy = bx - ax, by - ay
    d = math.hypot(dx, dy) or 1e-6
    reach = (l1 + l2) * 0.999
    if d > reach:
        bx, by, d = ax + dx / d * reach, ay + dy / d * reach, reach
        dx, dy = bx - ax, by - ay
    d = max(d, abs(l1 - l2) + 1e-3)
    a_ = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, l1 * l1 - a_ * a_))
    mx, my = ax + dx / d * a_, ay + dy / d * a_
    nx, ny = -dy / d, dx / d
    if nx * prefer[0] + ny * prefer[1] < 0:
        nx, ny = -nx, -ny
    return mx + nx * h, my + ny * h, bx, by


def limb(ctx, x0, y0, x1, y1, bend, col, width, end_col=None, end_r=0, reach=None, prefer=None, joint=None):
    """Jointed limb (upper + lower bone) with a real elbow/knee found by IK. reach = total bone length;
    without it the limb is a little longer than the gap so it always bends softly. bend's sign picks the
    bulge side when prefer is not given. Returns the end point actually reached (hand / foot position)."""
    dx, dy = x1 - x0, y1 - y0
    ln = math.hypot(dx, dy) or 1
    if reach is None:
        reach = ln * 1.06 + abs(bend) * 0.6
    if prefer is None:
        s_ = 1 if bend >= 0 else -1
        prefer = (-dy / ln * s_, dx / ln * s_)
    if joint is not None:
        jx, jy = joint
    else:
        jx, jy, x1, y1 = ik(x0, y0, x1, y1, reach * 0.5, reach * 0.5, prefer)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for w, c, off in ((width * 1.45, NAVY, 0), (width, shade(col), 0), (width * 0.55, col, -width * 0.18)):
        ctx.move_to(x0 + off, y0 + off)
        ctx.line_to(jx + off, jy + off)
        ctx.line_to(x1 + off, y1 + off)
        ctx.set_source_rgb(*c)
        ctx.set_line_width(w)
        ctx.stroke()
    if end_r:
        ang = math.atan2(y1 - jy, x1 - jx)
        hc = end_col or col
        # cuff
        ctx.move_to(x1 - math.cos(ang) * end_r * 0.9 - math.sin(ang) * width * 0.62,
                    y1 - math.sin(ang) * end_r * 0.9 + math.cos(ang) * width * 0.62)
        ctx.line_to(x1 - math.cos(ang) * end_r * 0.9 + math.sin(ang) * width * 0.62,
                    y1 - math.sin(ang) * end_r * 0.9 - math.cos(ang) * width * 0.62)
        ctx.set_source_rgb(*shade(col, 0.6))
        ctx.set_line_width(width * 0.28)
        ctx.stroke()
        # mitten + thumb
        tx, ty = x1 + math.cos(ang - 1.2) * end_r * 0.95, y1 + math.sin(ang - 1.2) * end_r * 0.95
        ellipse(ctx, tx, ty, end_r * 0.42, end_r * 0.42)
        fill_stroke(ctx, hc, width * 0.26)
        ellipse(ctx, x1 + math.cos(ang) * end_r * 0.2, y1 + math.sin(ang) * end_r * 0.2, end_r * 1.05, end_r * 0.95)
        shaded_fill(ctx, hc, width * 0.3, x1, y1, end_r, end_r)
    return x1, y1


def shoe(ctx, x, y, r, col, lw, facing=1.0, heel=0.0):
    """Cartoon shoe whose sole rests at y; heel > 0 lifts the heel (toe stays down) during push-off."""
    ctx.save()
    ctx.translate(x, y)
    ctx.rotate(-heel * 0.5 * facing)
    ellipse(ctx, facing * r * 0.06, -r * 0.055, r * 0.17, r * 0.075)
    shaded_fill(ctx, col, lw * 0.6, facing * r * 0.06, -r * 0.055, r * 0.17, r * 0.075)
    ctx.move_to(facing * r * 0.06 - r * 0.15, -r * 0.004)
    ctx.line_to(facing * r * 0.06 + r * 0.15, -r * 0.004)
    ctx.set_source_rgb(*shade(col, 0.55))
    ctx.set_line_width(lw * 0.45)
    ctx.stroke()
    ctx.restore()


def gait(u, stride, lift, duty):
    """Foot path over one gait cycle u in [0, 1): stance (planted, slides back at ground speed) then an arched swing
    forward. Returns (x, y, heel) relative to the hip, y <= 0 is up."""
    u %= 1.0
    if u < duty:
        k = u / duty
        heel = max(0.0, (k - 0.75) / 0.25)            # heel peels off at the end of stance
        return stride - 2 * stride * k, 0.0, heel
    k = (u - duty) / (1 - duty)
    e = k * k * (3 - 2 * k)
    return -stride + 2 * stride * e, -lift * math.sin(math.pi * k), 0.0


def smooth(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def kf(t, keys, overshoot=0.0):
    """Interpolate between key poses [(time, value|tuple), ...] with ease-in-out (optional overshoot on arrival)."""
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t < t1:
            u = (t - t0) / max(t1 - t0, 1e-6)
            e = ease_back(u, overshoot) if overshoot else smooth(u)
            if isinstance(v0, tuple):
                return tuple(a + (b - a) * e for a, b in zip(v0, v1))
            return v0 + (v1 - v0) * e
    return keys[-1][1]


GESTURES = {  # hand_l, hand_r, tilt, lean
    'rest': ((-0.78, 0.40), (0.78, 0.40), 0.0, 0.0),   # arms hang relaxed
    'open': ((-1.25, -0.55), (1.25, -0.55), 0.03, 0.0),
    'point_up': ((-0.95, -0.05), (0.85, -1.40), -0.06, 0.02),
    'chest': ((-0.95, -0.05), (0.18, -0.55), 0.07, -0.02),
    'explain': ((-0.95, -0.05), (1.20, -0.65), 0.05, 0.03),
    'both_up': ((-1.05, -1.25), (1.05, -1.25), 0.0, 0.0),
    'count': ((-0.55, -0.70), (0.55, -0.75), -0.04, 0.0),
    'hips': ((-0.62, 0.02), (0.62, 0.02), 0.08, 0.0),
}
HOLD_POSE = {'paper': (0.55, -0.95), 'phone': (0.30, -0.30), 'coffee': (0.70, -0.55), 'wallet': (0.78, -0.62), 'money': (0.78, -0.62),
             'food': (0.80, -0.50), 'bag': (0.80, 0.30)}


def plan_gestures(sc):
    """One gesture per spoken phrase, like a real speaker's beat gestures."""
    expr = sc.get('expression', 'happy')
    pool = {'happy': ['open', 'explain', 'point_up', 'count', 'chest'], 'love': ['chest', 'open'],
            'smug': ['hips', 'explain', 'chest'], 'angry': ['explain', 'count', 'hips'], 'confused': ['open', 'chest'],
            'sad': ['rest', 'chest'], 'cry': ['rest', 'chest'], 'sleepy': ['rest'], 'shock': ['both_up', 'open'],
            'panic': ['both_up', 'open']}.get(expr, ['open', 'explain'])
    out = []
    for i, g in enumerate(sc.get('_groups') or []):
        h = int(hashlib.md5(f"{sc.get('say', '')}{i}".encode()).hexdigest()[:4], 16)
        out.append((g[0][1], g[-1][2], pool[h % len(pool)]))
    sc['_gest'] = out


def gesture_at(sc, t):
    g = sc.get('_gest') or []
    prev, cur, start = 'rest', 'rest', -1.0
    for a, b, name in g:
        if a - 0.12 <= t:
            prev, cur, start = cur, name, a - 0.12
    if t > (g[-1][1] + 0.3 if g else 0):
        prev, cur, start = cur, 'rest', (g[-1][1] + 0.3 if g else 0)
    u = clamp((t - start) / 0.24)
    e = ease_back(u, 1.3)
    A, B = GESTURES[prev], GESTURES[cur]
    mix = lambda a, b: tuple(x + (y - x) * e for x, y in zip(a, b))
    nod = math.sin(math.pi * clamp((t - start) / 0.28)) * 0.07 if start >= 0 else 0.0
    return mix(A[0], B[0]), mix(A[1], B[1]), A[2] + (B[2] - A[2]) * e + nod, A[3] + (B[3] - A[3]) * e, nod / 0.07


def pose(action, t, mouth, expr, sc=None, held=None):
    """Pose params (units of head radius). Talking uses phrase-timed key gestures; actions use key poses with
    anticipation and overshoot instead of plain sine waves."""
    p = {'bob': 0.0, 'lean': 0.0, 'tilt': 0.0, 'sq': 1.0, 'jump': 0.0, 'lying': 0.0,
         'hand_l': (-0.78, 0.40), 'hand_r': (0.78, 0.40), 'foot_l': (-0.22, 0.0), 'foot_r': (0.22, 0.0),
         'scroll': 0.0, 'shake': 0.0, 'hair_v': 0.0, 'dx': 0.0, 'look': 0.0, 'breath': 0.0, 'brow': 0.0, 'hipx': 0.0}
    # life: breathing, weight shift from foot to foot (hips sway, feet stay planted), eye darts
    p['breath'] = math.sin(t * 2.1) * 0.018
    p['lean'] = math.sin(t * 0.9) * 0.010
    p['hipx'] = math.sin(t * 0.9 + 0.6) * 0.045
    p['bob'] = -abs(p['hipx']) * 0.35               # the standing knee bends a little as the weight moves over it
    p['look'] = kf((t * 0.77) % 3.0, [(0, 0.0), (0.9, 0.0), (1.0, -0.6), (1.7, -0.6), (1.8, 0.4), (2.6, 0.4), (2.7, 0.0)])
    if sc is not None and action in ('idle', 'talk', 'sit', 'sofa_sit'):
        hl, hr, tilt, lean, emph = gesture_at(sc, t)
        p['brow'] = emph
        drift = math.sin(t * 1.7) * 0.03
        p['hand_l'] = (hl[0], hl[1] + drift)
        p['hand_r'] = (hr[0], hr[1] - drift)
        p['tilt'] += tilt
        p['lean'] += lean
        p['hair_v'] = math.sin(t * 3.0) * 0.12 + tilt * 2
    if action in ('walk', 'run', 'sit', 'sofa_sit', 'type', 'sleep', 'jump', 'fall', 'dance', 'celebrate', 'phone_look', 'knock'):
        p['hipx'], p['bob'] = 0.0, 0.0
    if action in ('walk', 'run'):
        run = action == 'run'
        period, speed, duty = (0.62, 2.8, 0.38) if run else (1.0, 1.15, 0.6)
        u = t / period
        p['gait'] = (u, speed * period * duty / 2, 0.30 if run else 0.16, duty)   # stride = half the stance travel
        p['scroll'] = t * speed
        p['ph'] = u * 2 * math.pi
        p['lean'] = 0.14 if run else 0.045
        p['hair_v'] = -0.9 if run else math.sin(u * 4 * math.pi) * 0.3
        fl, fr = gait(u, *p['gait'][1:]), gait(u + 0.5, *p['gait'][1:])
        reach = LEG * 1.02
        planted = [math.sqrt(max(0.0, reach * reach - f[0] * f[0])) for f in (fl, fr) if f[1] == 0.0]
        # the hip can only be as high as the planted leg allows: lowest at heel strike, highest when passing
        p['bob'] = (min(planted) - LEG) if planted else 0.10
    elif action == 'jump':  # crouch (anticipation) -> launch -> air -> squash landing -> recover
        u = t % 1.15
        p['jump'] = kf(u, [(0, 0), (0.22, 0), (0.42, 0.95), (0.62, 0.95), (0.80, 0), (1.15, 0)])
        p['sq'] = kf(u, [(0, 1.0), (0.2, 0.80), (0.3, 1.10), (0.7, 1.0), (0.82, 0.80), (1.0, 1.04), (1.15, 1.0)])
        arm = kf(u, [(0, -0.05), (0.2, 0.25), (0.35, -1.25), (0.75, -1.05), (0.85, -0.2), (1.15, -0.05)])
        p['hand_l'], p['hand_r'] = (-0.8, arm), (0.8, arm)
        p['hair_v'] = kf(u, [(0, 0), (0.3, -0.8), (0.6, 0.6), (0.82, 0.9), (1.15, 0)])
    elif action == 'fall':  # stumble -> topple -> bounce
        p['lean'] = kf(t, [(0, 0), (0.22, 0.18), (0.62, -1.48), (0.72, -1.36), (0.82, -1.45)])
        p['dx'] = kf(t, [(0, 0), (0.62, 1.1)])
        flail = math.sin(t * 22) * 0.35 * (t < 0.62)
        p['hand_l'] = (-1.1, -0.9 + flail)
        p['hand_r'] = (1.1, -0.7 - flail)
        p['shake'] = 1.0 if 0.6 < t < 0.8 else 0.0
        p['hair_v'] = 0.6
    elif action == 'facepalm':  # hand rises, slaps face, head sinks
        p['hand_r'] = kf(t, [(0, (0.95, -0.05)), (0.18, (0.9, -0.6)), (0.32, (0.35, -1.45))], 1.6)
        p['tilt'] = kf(t, [(0, 0), (0.3, 0), (0.45, -0.16)])
        p['bob'] = kf(t, [(0, 0), (0.35, 0), (0.5, -0.04)])
        p['shake'] = 0.3 if 0.3 < t < 0.4 else 0.0
    elif action == 'shrug':
        u = t % 2.2
        k = kf(u, [(0, 0), (0.25, 1.0), (1.5, 1.0), (1.8, 0), (2.2, 0)], 0)
        p['hand_l'] = (-0.95 - 0.25 * k, -0.05 - 0.75 * k)
        p['hand_r'] = (0.95 + 0.25 * k, -0.05 - 0.75 * k)
        p['tilt'] = 0.13 * k
        p['bob'] = -0.05 * k
    elif action == 'point':  # pull back (anticipation) then thrust with overshoot
        p['hand_r'] = kf(t, [(0, (0.95, -0.05)), (0.15, (0.55, -0.35)), (0.38, (1.6, -0.6))], 1.4)
        p['lean'] = kf(t, [(0, 0), (0.15, -0.05), (0.38, 0.07)])
    elif action in ('dance', 'celebrate'):
        ph = t * (6.0 if action == 'dance' else 9.0)
        s_ = math.sin(ph)
        p['lean'] = s_ * 0.12
        p['hand_l'] = (-0.95, -1.2 + s_ * 0.35)
        p['hand_r'] = (0.95, -1.2 - s_ * 0.35)
        p['bob'] = abs(s_) * 0.07
        p['foot_l'] = (-0.3, -max(0, s_) * 0.12)
        p['foot_r'] = (0.3, -max(0, -s_) * 0.12)
        p['hair_v'] = s_ * 0.6
    elif action == 'sleep':
        p['tilt'] = 0.25
        p['bob'] = math.sin(t * 1.4) * 0.03
        p['hand_l'] = (-0.75, 0.1)
        p['hand_r'] = (0.75, 0.1)
        p['look'] = 0
    elif action == 'shiver':
        p['shake'] = 0.35
        p['hand_l'] = (0.35, -0.2)
        p['hand_r'] = (-0.35, -0.25)
    elif action == 'sit' and sc is None:  # background extra working at a desk
        p['hand_l'] = (-0.40, -0.30 + abs(math.sin(t * 15)) * 0.06)
        p['hand_r'] = (0.40, -0.30 + abs(math.sin(t * 15 + 1.5)) * 0.06)
        p['look'] = 0.8 + 0.2 * math.sin(t * 0.7)
        p['tilt'] = 0.08 * math.sin(t * 0.5)
    elif action == 'type':
        p['hand_l'] = (-0.45, -0.25 + abs(math.sin(t * 18)) * 0.08)
        p['hand_r'] = (0.45, -0.25 + abs(math.sin(t * 18 + 1.5)) * 0.08)
        p['lean'] = 0.05
        p['look'] = 0
    if action == 'cross':  # arms crossed, foot tapping
        p['hand_l'] = (0.45, -0.42)
        p['hand_r'] = (-0.45, -0.38)
        p['foot_r'] = (0.3, -max(0, math.sin(t * 9)) * 0.07)
        p['tilt'] = 0.05
    elif action == 'headshake':
        p['tilt'] = math.sin(t * 7) * 0.12 * (0.5 + 0.5 * math.sin(t * 0.8))
        p['hand_l'] = (-0.62, 0.02)
        p['hand_r'] = (0.62, 0.02)
    elif action == 'hips':
        p['hand_l'] = (-0.62, 0.02)
        p['hand_r'] = (0.62, 0.02)
        p['tilt'] = 0.08 + math.sin(t * 1.3) * 0.03
    elif action == 'cheer':
        p['hand_l'] = (-0.95, -1.15 + math.sin(t * 8) * 0.12)
        p['hand_r'] = (0.95, -1.15 - math.sin(t * 8) * 0.12)
        p['bob'] = abs(math.sin(t * 8)) * 0.05
    if action == 'phone_look':      # phone in front of the chest, head down, thumb scrolling
        p['hand_r'] = (0.30, -0.15 + math.sin(t * 5.5) * 0.02)
        p['hand_l'] = (-0.05, -0.22)
        p['gaze_y'], p['look'] = 1.0, 0.25
        p['tilt'] = 0.04
    elif action == 'phone_call':    # phone held to the cheek, head tilted into it
        p['hand_r'] = (1.25, -0.92)
        p['hand_l'] = (-0.78, 0.40)
        p['tilt'] = 0.10 + math.sin(t * 1.2) * 0.02
        p['look'] = -0.4
    elif action == 'knock':         # knuckles hit the door to his right, three quick knocks then a pause
        u = t % 1.3
        k = kf(u, [(0, 0), (0.12, 1), (0.22, 0), (0.34, 1), (0.44, 0), (0.56, 1), (0.66, 0), (1.3, 0)])
        p['hand_r'] = (1.25 + 0.12 * k, -0.70)
        p['lean'] = 0.05 + 0.02 * k
        p['knock'] = k
        p['look'] = 0.8                 # eyes on the door
    elif action == 'peek':          # hands on the sill, head bobbing up to look in
        p['hand_l'], p['hand_r'] = (-0.62, -0.62), (0.62, -0.62)
        p['bob'] = kf(t % 3.0, [(0, -0.75), (0.5, 0.0), (2.2, 0.0), (2.7, -0.75), (3.0, -0.75)])
        p['look'] = kf(t % 3.0, [(0, 0), (0.8, -0.6), (1.6, 0.6), (2.2, 0.0)])
    elif action == 'reach':         # something he had slips away: startle, then lunge after it with both hands
        td = (sc or {}).get('_td', 0.6)
        k = kf(t - td, [(-0.12, 0.0), (0.05, 0.35), (0.35, 1.0), (9.0, 1.0)])
        jolt = kf(t - td, [(-0.1, 0.0), (0.0, 0.12), (0.18, 0.0), (9.0, 0.0)])
        p['hand_r'] = (0.78 + 0.55 * k, 0.40 - 0.05 * k - jolt * 2)
        p['hand_l'] = (-0.78 + 1.30 * k, 0.40 - 0.35 * k - jolt * 2)
        p['lean'] = 0.11 * k
        p['bob'] = jolt - 0.12 * k
        p['look'], p['gaze_y'] = 0.8 * k, 1.0 * k
        p['tilt'] = 0.05 * k
        p['hipx'] = 0.0
    elif action == 'hide':          # crouched behind furniture, pops up to peek
        p['bob'] = kf(t % 2.6, [(0, -0.85), (0.7, -0.85), (1.0, -0.55), (1.9, -0.55), (2.2, -0.85), (2.6, -0.85)])
        p['hand_l'], p['hand_r'] = (-0.55, -0.95), (0.55, -0.95)
        p['look'] = kf(t % 2.6, [(0, 0), (1.1, -0.7), (1.6, 0.7), (2.0, 0)])
        p['foot_l'], p['foot_r'] = (-0.40, 0.0), (0.40, 0.0)
        p['hipx'] = 0.0
    if expr == 'panic' and action in ('idle', 'talk'):
        p['hand_l'] = (-0.95, -1.15 + math.sin(t * 14) * 0.15)
        p['hand_r'] = (0.95, -1.15 - math.sin(t * 14) * 0.15)
        p['shake'] = max(p['shake'], 0.25)
    if held in HOLD_POSE and action not in ('run', 'jump', 'fall', 'facepalm', 'phone_look', 'phone_call'):
        hx, hy = HOLD_POSE[held]
        p['hand_r'] = (hx, hy + math.sin(t * 2.3) * 0.03)
        if held == 'phone':
            p['look'] = 0.8
            p['tilt'] = max(p['tilt'], 0.08)
    return p


def side_body(ctx, p, c, r, lw, hip_y, neck_y, action, who):
    """Body in profile, facing right. Feet follow a real gait cycle (planted during stance, arched swing), knees bend
    forward by IK, arms swing opposite to the legs with bent elbows. Far limbs are drawn first and darker.
    Returns the near hand position."""
    run = action == 'run'
    u, stride, lift, duty = p.get('gait', (0.0, 0.3, 0.16, 0.6))
    sh_x, sh_y = r * 0.04, neck_y + r * 0.17
    hip_x = 0.0
    leg_l = LEG * r * 0.51

    def leg(off, dark):
        fx, fy, heel = gait(u + off, stride, lift, duty)
        col = shade(c['pants'], 0.8) if dark else c['pants']
        ex, ey = limb(ctx, hip_x, hip_y, fx * r, fy * r - r * 0.02, 0, col, r * 0.105, reach=leg_l * 2, prefer=(1.0, 0.15))
        shoe(ctx, ex + r * 0.02, ey + r * 0.02, r * 1.05, shade(c['shoes'], 0.8) if dark else c['shoes'], lw, 1.0, heel)
        return fx

    def arm(off, dark):
        fx, _, _ = gait(u + off, stride, lift, duty)
        sw = -fx / max(stride, 1e-6)                       # opposite to the leg on the same side
        if run:
            hx, hy, reach = sh_x + sw * 0.42 * r, sh_y + r * (0.36 - 0.10 * abs(sw)), r * 0.64
        else:
            hx, hy, reach = sh_x + sw * 0.30 * r, sh_y + r * (0.60 - 0.05 * abs(sw)), r * 0.70
        col = shade(c['shirt'], 0.8) if dark else c['shirt']
        skin = shade(c['skin'], 0.88) if dark else c['skin']
        return limb(ctx, sh_x, sh_y, hx, hy, 0, col, r * 0.092, skin, r * 0.082, reach=reach, prefer=(-1.0, 0.35))

    if action == 'sofa_sit':        # sitting in profile: thigh along the seat, 90-degree knee, shin to the floor
        def seat_leg(dk, dark):
            col = shade(c['pants'], 0.8) if dark else c['pants']
            kx, ky = r * (0.62 + dk), hip_y - r * 0.03
            ex, ey = limb(ctx, hip_x - r * 0.05, hip_y, kx + r * 0.04, -r * 0.02, 0, col, r * 0.118, joint=(kx, ky))
            shoe(ctx, ex + r * 0.04, ey + r * 0.02, r * 1.05, shade(c['shoes'], 0.8) if dark else c['shoes'], lw, 1.0, 0.0)

        def seat_arm(dk, dark):
            col = shade(c['shirt'], 0.8) if dark else c['shirt']
            skin = shade(c['skin'], 0.88) if dark else c['skin']
            hx = r * (0.46 + dk) + math.sin(p.get('ph', 0.0)) * 0.0
            return limb(ctx, sh_x, sh_y, hx, hip_y - r * 0.10, 0, col, r * 0.092, skin, r * 0.082,
                        reach=r * 0.70, prefer=(-1.0, 0.35))
        seat_arm(-0.06, True)
        seat_leg(-0.07, True)
        seat_leg(0.0, False)
    else:
        arm(0.5, True)
        leg(0.5, True)
        leg(0.0, False)
    # torso in profile: narrower, a little belly in front
    bw = r * 0.27
    ctx.move_to(-bw, hip_y + r * 0.05)
    ctx.curve_to(-bw * 1.05, neck_y + r * 0.15, -bw * 0.5, neck_y, 0, neck_y)
    ctx.curve_to(bw * 0.7, neck_y, bw * 1.25, neck_y + r * 0.3, bw * 1.05, hip_y + r * 0.05)
    ctx.close_path()
    shaded_fill(ctx, c['shirt'], lw, 0, (hip_y + neck_y) / 2, bw, (hip_y - neck_y) / 2)
    ctx.move_to(-bw * 0.98, hip_y - r * 0.02)
    ctx.line_to(bw * 1.02, hip_y - r * 0.02)
    ctx.set_source_rgb(*shade(c['pants'], 0.7))
    ctx.set_line_width(r * 0.07)
    ctx.stroke()
    ctx.move_to(bw * 0.25, neck_y + r * 0.03)                 # collar tip at the front
    ctx.line_to(bw * 0.75, neck_y + r * 0.05)
    ctx.line_to(bw * 0.35, neck_y + r * 0.17)
    ctx.close_path()
    fill_stroke(ctx, (1, 1, 1) if who != 'friend' else shade(c['shirt'], 0.85), lw * 0.5)
    if who == 'boss':
        ctx.move_to(bw * 0.7, neck_y + r * 0.06)
        ctx.line_to(bw * 1.05, neck_y + r * 0.38)
        ctx.line_to(bw * 0.85, neck_y + r * 0.45)
        ctx.close_path()
        fill_stroke(ctx, RED, lw * 0.6)
    return seat_arm(0.0, False) if action == 'sofa_sit' else arm(0.0, False)


def character(ctx, gx, gy, r, who='me', expr='happy', mouth=0.0, t=0.0, action='idle', flip=False, appear=1.0,
              sc=None, held=None, vis=None, back=False):
    """Full-body cartoon character standing with feet at (gx, gy). Head radius r."""
    if who == 'cat':
        return cat(ctx, gx, gy, r * 0.75, expr, t, appear)
    c = CAST.get(who, CAST['me'])
    p = pose(action, t, mouth, expr, sc, held)
    lw = r * 0.07
    ctx.save()
    sh = p['shake']
    ctx.translate(gx + (p['dx'] * (-1 if flip else 1) + math.sin(t * 61) * 0.05 * sh) * r, gy - p['jump'] * r - (1 - appear) * r * 4)
    if flip:
        ctx.scale(-1, 1)
    ctx.rotate(p['lean'])
    ctx.scale(1 / p['sq'], p['sq'])
    sitting = action in ('sit', 'sofa_sit')
    hip_y = -r * (SEAT if sitting else LEG) - p['bob'] * r
    neck_y = hip_y - r * (0.62 + p['breath'])
    if action == 'sit':
        office_chair(ctx, 0, hip_y, r, lw)
    side = action in ('walk', 'run', 'sofa_sit')
    if side:
        hand_r_pos = side_body(ctx, p, c, r, lw, hip_y, neck_y, action, who)
    else:
        # legs: planted feet, hips sway over them (weight shift), knees found by IK
        hipx = p['hipx'] * r
        for sx, (fx_, fy_) in ((-1, p['foot_l']), (1, p['foot_r'])):
            fx, fy = fx_ * r, fy_ * r
            if sitting:   # thigh lies along the seat out to a bent knee, shin drops straight down to the floor
                kx, ky = sx * r * 0.40, hip_y + r * 0.07
                ex, ey = limb(ctx, hipx + sx * r * 0.15, hip_y, kx, -r * 0.02, 0, c['pants'], r * 0.115,
                              joint=(kx, ky))
                ellipse(ctx, kx, ky - r * 0.01, r * 0.075, r * 0.06)          # knee cap catches the light
                ctx.set_source_rgba(1, 1, 1, 0.18)
                ctx.fill()
            else:
                ex, ey = limb(ctx, hipx + sx * r * 0.17, hip_y, fx, fy - r * 0.02, 0, c['pants'], r * 0.105,
                              reach=LEG * r * 1.006, prefer=(sx * 0.4, -1.0))
            shoe(ctx, ex + sx * r * 0.03, ey + r * 0.02, r * 0.95, c['shoes'], lw, sx)
        ctx.translate(hipx, 0)                       # torso, arms and head ride on the swaying hips
        # torso
        bw = r * 0.40
        ctx.move_to(-bw, hip_y + r * 0.05)
        ctx.curve_to(-bw * 1.05, neck_y + r * 0.15, -bw * 0.6, neck_y, 0, neck_y)
        ctx.curve_to(bw * 0.6, neck_y, bw * 1.05, neck_y + r * 0.15, bw, hip_y + r * 0.05)
        ctx.close_path()
        shaded_fill(ctx, c['shirt'], lw, 0, (hip_y + neck_y) / 2, bw, (hip_y - neck_y) / 2)
        # belt
        ctx.move_to(-bw * 0.98, hip_y - r * 0.02)
        ctx.line_to(bw * 0.98, hip_y - r * 0.02)
        ctx.set_source_rgb(*shade(c['pants'], 0.7))
        ctx.set_line_width(r * 0.07)
        ctx.stroke()
        rr(ctx, -r * 0.06, hip_y - r * 0.06, r * 0.12, r * 0.08, r * 0.02)
        fill_stroke(ctx, (0.95, 0.80, 0.35), lw * 0.4)
        # collar
        for sx in (-1, 1):
            ctx.move_to(0, neck_y + r * 0.03)
            ctx.line_to(sx * r * 0.20, neck_y + r * 0.02)
            ctx.line_to(sx * r * 0.12, neck_y + r * 0.17)
            ctx.close_path()
            fill_stroke(ctx, (1, 1, 1) if who != 'friend' else shade(c['shirt'], 0.85), lw * 0.5)
        # pocket
        if who in ('me', 'friend'):
            rr(ctx, bw * 0.25, neck_y + r * 0.26, r * 0.17, r * 0.15, r * 0.03)
            ctx.set_source_rgb(*shade(c['shirt'], 0.75))
            ctx.set_line_width(lw * 0.45)
            ctx.stroke()
        if who == 'boss':  # tie
            ctx.move_to(0, neck_y + r * 0.05)
            ctx.line_to(-r * 0.07, neck_y + r * 0.35)
            ctx.line_to(0, neck_y + r * 0.50)
            ctx.line_to(r * 0.07, neck_y + r * 0.35)
            ctx.close_path()
            fill_stroke(ctx, RED, lw * 0.6)
        # arms
        for sx, (hx, hy) in ((-1, p['hand_l']), (1, p['hand_r'])):
            sx0, sy0 = sx * bw * 0.8, neck_y + r * 0.14
            hx_, hy_ = hx * r * 0.72, neck_y + r * 0.14 + (hy + 0.45) * r * 0.72
            ex, ey = limb(ctx, sx0, sy0, hx_, hy_, 0, c['shirt'], r * 0.092, c['skin'], r * 0.082,
                          reach=r * 0.70, prefer=(sx * 0.35, 0.2))
            if sx > 0:
                hand_r_pos = (ex, ey)
    # head on neck, tilted, spring hair
    hy = neck_y - r * 0.85
    p0 = pose(action, t - 0.07, mouth, expr, sc, held)
    lag_y = (p['jump'] - p0['jump'] + p['bob'] - p0['bob']) * r * 0.55
    lag_rot = -(p['lean'] - p0['lean']) * 1.1
    blink_now = False
    for g in (sc or {}).get('_groups') or []:
        if 0.0 < t - g[-1][2] < 0.11:
            blink_now = True
    ctx.save()
    ctx.translate(0, neck_y + lag_y)
    ctx.rotate(p['tilt'] + lag_rot)
    face(ctx, 0, hy - neck_y, r, expr, mouth, t, who, p['hair_v'] + lag_y / r * 3 - lag_rot * 2, vis=vis,
         gaze=p['look'], brow_up=p['brow'], blink_now=blink_now, side=side, back=back, gaze_y=p.get('gaze_y', 0.0))
    ctx.restore()
    if action in ('phone_look', 'phone_call'):
        held = 'phone'
    if held in HOLD_POSE and action not in ('run', 'jump', 'fall', 'facepalm'):
        hx_, hy_ = hand_r_pos
        if flip:
            ctx.save()
            ctx.translate(hx_, hy_)
            ctx.scale(-1, 1)
            ctx.translate(-hx_, -hy_)
        if held == 'paper':
            paper_sign(ctx, hx_ + r * 0.22, hy_ - r * 0.42, r * 0.95, (sc or {}).get('sign', ''), -0.06)
        else:
            if action == 'phone_call':
                prop(ctx, 'phone', hx_ - r * 0.02, hy_ - r * 0.22, r * 0.30, t)
            elif held == 'phone':      # held low in front of the chest, screen towards him
                prop(ctx, 'phone', hx_ - r * 0.10, hy_ - r * 0.16, r * 0.26, t)
            else:
                prop(ctx, held, hx_ + r * 0.05, hy_ - r * 0.18, r * 0.46, t)
        if flip:
            ctx.restore()
        # fingers wrapped over the prop
        ellipse(ctx, hx_, hy_, r * 0.10, r * 0.09)
        fill_stroke(ctx, c['skin'], lw * 0.6)
    if action == 'facepalm':  # hand drawn again in front of the face
        ellipse(ctx, p['hand_r'][0] * r * 0.72, neck_y + r * 0.14 + (p['hand_r'][1] + 0.45) * r * 0.72, r * 0.09, r * 0.09)
        fill_stroke(ctx, c['skin'], lw * 0.7)
    ctx.restore()
    return hy - p['jump'] * r  # head centre y (ground coords) for camera focus


def cat(ctx, gx, gy, r, expr, t, appear=1.0):
    lw = r * 0.08
    ctx.save()
    ctx.translate(gx, gy - (1 - appear) * r * 4)
    orange, white = (1.0, 0.70, 0.35), (1, 1, 1)
    # tail
    ctx.move_to(r * 0.7, -r * 0.4)
    ctx.curve_to(r * 1.4, -r * 0.6, r * 1.3, -r * (1.3 + 0.2 * math.sin(t * 3)), r * 1.0, -r * 1.5)
    ctx.set_source_rgb(*NAVY)
    ctx.set_line_width(r * 0.24)
    ctx.stroke()
    ctx.move_to(r * 0.7, -r * 0.4)
    ctx.curve_to(r * 1.4, -r * 0.6, r * 1.3, -r * (1.3 + 0.2 * math.sin(t * 3)), r * 1.0, -r * 1.5)
    ctx.set_source_rgb(*orange)
    ctx.set_line_width(r * 0.15)
    ctx.stroke()
    ellipse(ctx, 0, -r * 0.45, r * 0.75, r * 0.5)
    fill_stroke(ctx, orange, lw)
    hy = -r * 1.25 + math.sin(t * 2) * r * 0.03
    for sx in (-1, 1):
        ctx.move_to(sx * r * 0.55, hy - r * 0.2)
        ctx.line_to(sx * r * 0.5, hy - r * 0.95)
        ctx.line_to(sx * r * 0.1, hy - r * 0.55)
        ctx.close_path()
        fill_stroke(ctx, orange, lw)
    ellipse(ctx, 0, hy, r * 0.65, r * 0.55)
    fill_stroke(ctx, orange, lw)
    judging = expr in ('smug', 'angry', 'confused', 'happy')
    for sx in (-1, 1):
        ellipse(ctx, sx * r * 0.25, hy - r * 0.05, r * 0.13, r * (0.06 if judging else 0.14))
        fill_stroke(ctx, white, lw * 0.6)
        ellipse(ctx, sx * r * 0.25, hy - r * 0.05, r * 0.05, r * (0.04 if judging else 0.1))
        ctx.set_source_rgb(*NAVY)
        ctx.fill()
    ctx.move_to(-r * 0.08, hy + r * 0.15)
    ctx.line_to(r * 0.08, hy + r * 0.15)
    ctx.line_to(0, hy + r * 0.24)
    ctx.close_path()
    fill_stroke(ctx, CORAL, lw * 0.5)
    ctx.restore()
    return gy + hy


# ---------------------------------------------------------------- effects
def fx_layer(ctx, kind, x, y, r, t, front):
    """Background (front=False) or foreground effects around a character whose head centre is (x, y)."""
    if kind == 'impact' and not front:
        k = clamp(t / 0.25)
        ctx.save()
        ctx.translate(x, y)
        ctx.rotate(t * 0.4)
        n = 14
        ctx.move_to(r * 2.6 * k, 0)
        for i in range(1, n * 2 + 1):
            rad = (r * 2.6 if i % 2 == 0 else r * 1.5) * k
            ang = i * math.pi / n
            ctx.line_to(math.cos(ang) * rad, math.sin(ang) * rad)
        ctx.close_path()
        fill_stroke(ctx, YELLOW, r * 0.05, 0.9)
        ctx.restore()
    elif kind == 'speed' and not front:
        ctx.set_line_width(10)
        for i in range(14):
            yy = (i * 157 + 80) % H
            ln = 220 + (i * 61) % 260
            xx = (W - ((t * 2200 + i * 311) % (W + ln * 2))) + ln
            ctx.move_to(xx, yy)
            ctx.line_to(xx + ln, yy)
            ctx.set_source_rgba(1, 1, 1, 0.55)
            ctx.stroke()
    elif kind == 'rain' and front:
        cy = y - r * 1.9
        for dx in (-0.55, 0, 0.55):
            ellipse(ctx, x + dx * r, cy, r * 0.55, r * 0.35)
            fill_stroke(ctx, (0.55, 0.60, 0.70), r * 0.05)
        ctx.set_line_width(r * 0.04)
        ctx.set_source_rgb(*SKY)
        for i in range(8):
            ph = (t * 1.6 + i * 0.13) % 1.0
            xx = x + (-0.8 + i * 0.23) * r
            yy = cy + r * 0.3 + ph * r * 1.4
            ctx.move_to(xx, yy)
            ctx.line_to(xx - r * 0.05, yy + r * 0.18)
            ctx.stroke()
    elif kind == 'idea' and front:
        k = ease_back(clamp(t / 0.35))
        bx, by_ = x + r * 1.1, y - r * 1.45
        ctx.save()
        ctx.translate(bx, by_)
        ctx.scale(k, k)
        for i in range(8):
            ang = i * math.pi / 4 + t
            ctx.move_to(math.cos(ang) * r * 0.5, math.sin(ang) * r * 0.5)
            ctx.line_to(math.cos(ang) * r * 0.7, math.sin(ang) * r * 0.7)
        ctx.set_source_rgb(*YELLOW)
        ctx.set_line_width(r * 0.06)
        ctx.stroke()
        ellipse(ctx, 0, 0, r * 0.32, r * 0.36)
        fill_stroke(ctx, (1.0, 0.95, 0.55), r * 0.05)
        rr(ctx, -r * 0.14, r * 0.3, r * 0.28, r * 0.2, r * 0.05)
        fill_stroke(ctx, (0.7, 0.7, 0.75), r * 0.04)
        ctx.restore()
    elif kind in ('sparkle', 'stars') and front:
        for i in range(7):
            ph = (t * 0.9 + i / 7) % 1.0
            ang = i * 0.9
            rad = r * (1.2 + ph * 0.9)
            star(ctx, x + math.cos(ang) * rad, y + math.sin(ang) * rad * 0.8, r * 0.16 * (1 - ph), YELLOW if kind == 'stars' else WHITE)
    elif kind == 'hearts' and front:
        for i in range(5):
            ph = (t * 0.7 + i / 5) % 1.0
            heart(ctx, x + (-1.2 + i * 0.6) * r, y - r * (1.0 + ph * 1.3), r * 0.14, CORAL, r * 0.03, a=1 - ph)
    elif kind == 'fire' and not front:
        for i in range(9):
            xx = x + (-1.6 + i * 0.4) * r
            hh = r * (0.9 + 0.35 * math.sin(t * 9 + i * 1.7))
            base = y + r * 2.4
            ctx.move_to(xx - r * 0.25, base)
            ctx.curve_to(xx - r * 0.25, base - hh * 0.6, xx, base - hh * 0.8, xx, base - hh)
            ctx.curve_to(xx, base - hh * 0.8, xx + r * 0.25, base - hh * 0.6, xx + r * 0.25, base)
            ctx.close_path()
            fill_stroke(ctx, (1.0, 0.45 + 0.1 * (i % 2), 0.15), r * 0.04, 0.9)


def star(ctx, x, y, s, col):
    if s <= 0.5:
        return
    ctx.move_to(x, y - s)
    for i in range(1, 10):
        rad = s if i % 2 == 0 else s * 0.42
        ang = -math.pi / 2 + i * math.pi / 5
        ctx.line_to(x + math.cos(ang) * rad, y + math.sin(ang) * rad)
    ctx.close_path()
    fill_stroke(ctx, col, s * 0.18)


# ---------------------------------------------------------------- camera
def shots(sc, si):
    """Edited-feel camera: alternate wide / medium / close every ~1.5-2.2 s, crash zoom on big reactions."""
    dur = sc['_dur']
    expr = sc.get('expression', 'happy')
    action = sc.get('action', 'idle')
    two = sc.get('other', 'none') not in ('none', '')
    big = expr in ('shock', 'panic', 'angry') and action not in ('fall', 'jump', 'run') and not two
    cycle = [(1.0, 'wide'), (1.28, 'mid'), (1.6, 'close')]
    if two or action in ('fall', 'jump', 'run', 'walk', 'dance', 'celebrate'):
        cycle = [(1.0, 'wide'), (1.15, 'wide2'), (1.0, 'wide')]
    out, t, k = [], 0.0, si % 3
    if big:
        out.append((0.0, 0.45, 'crash'))
        t = 0.45
        k = 2
    while t < dur - 0.2:
        ln = 1.5 + ((si * 7 + len(out) * 3) % 5) * 0.18
        z, name = cycle[k % 3]
        out.append((t, min(dur, t + ln), name))
        t += ln
        k += 1 if (k + si) % 2 else 2
    if two and len(out) >= 2 and dur > 2.6:  # cut to the other character's reaction
        i = len(out) // 2
        a, b, _ = out[i]
        out[i] = (a, min(b, a + 1.1), 'react')
        if b > a + 1.1:
            out.insert(i + 1, (a + 1.1, b, 'wide'))
    return out


def camera(sc, t):
    for a, b, name in sc['_shots']:
        if a <= t < b or b >= sc['_dur'] - 0.01:
            lt = t - a
            if name == 'react':
                return 1.5 * (1.0 + 0.04 * (1 - clamp(lt / 0.2))), 'other', 0.0
            if name == 'crash':
                return 1.0 + 0.75 * (1 - (1 - clamp(lt / 0.18)) ** 3), 'face', 1.0 if lt < 0.35 else 0.0
            base = 1.2 if sc.get('other', 'none') != 'none' else 1.3
            z = base * {'wide': 1.0, 'wide2': 1.1, 'mid': 1.2, 'close': 1.4}[name]
            punch = 1.0 + 0.04 * (1 - clamp(lt / 0.2))  # tiny settle after each cut
            dolly = 1.0 + 0.035 * clamp(lt / 2.2)          # slow push-in, like a film camera
            return z * punch * dolly, ('face' if name == 'close' else 'body'), 0.0
    return 1.0, 'body', 0.0


# ---------------------------------------------------------------- props (held/next to the character)
def prop(ctx, kind, x, y, s, t):
    lw = s * 0.08
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    shake = math.sin(t * 50) * s * 0.06
    if kind in ('alarm', 'clock'):
        x += shake if kind == 'alarm' else 0
        for sx in (-1, 1):
            ellipse(ctx, x + sx * s * 0.55, y - s * 0.75, s * 0.28, s * 0.22)
            fill_stroke(ctx, CORAL, lw)
        ellipse(ctx, x, y, s * 0.85, s * 0.85)
        fill_stroke(ctx, CORAL if kind == 'alarm' else SKY, lw)
        ellipse(ctx, x, y, s * 0.65, s * 0.65)
        fill_stroke(ctx, WHITE, lw * 0.7)
        ctx.set_source_rgb(*NAVY)
        ctx.set_line_width(lw)
        ctx.move_to(x, y)
        ctx.line_to(x, y - s * 0.45)
        ctx.move_to(x, y)
        ctx.line_to(x + s * 0.32 * math.cos(t), y + s * 0.32 * math.sin(t))
        ctx.stroke()
    elif kind == 'phone':
        ctx.save()
        ctx.translate(x, y)
        ctx.rotate(-0.12)
        rr(ctx, -s * 0.45, -s * 0.85, s * 0.9, s * 1.7, s * 0.15)
        fill_stroke(ctx, NAVY, lw)
        rr(ctx, -s * 0.36, -s * 0.72, s * 0.72, s * 1.42, s * 0.08)
        ctx.set_source_rgb(*SKY)
        ctx.fill()
        # battery
        lvl = 0.12 + 0.08 * (math.sin(t * 6) > 0)
        rr(ctx, -s * 0.2, -s * 0.15, s * 0.36, s * 0.2, s * 0.04)
        fill_stroke(ctx, WHITE, lw * 0.5)
        ctx.rectangle(-s * 0.18, -s * 0.13, s * 0.32 * lvl * 3, s * 0.16)
        ctx.set_source_rgb(*RED)
        ctx.fill()
        ctx.restore()
    elif kind in ('wallet', 'money'):
        if kind == 'wallet':
            rr(ctx, x - s * 0.8, y - s * 0.5, s * 1.6, s * 1.0, s * 0.15)
            fill_stroke(ctx, (0.55, 0.35, 0.2), lw)
            rr(ctx, x + s * 0.2, y - s * 0.2, s * 0.6, s * 0.4, s * 0.1)
            fill_stroke(ctx, (0.7, 0.48, 0.3), lw * 0.7)
            # a moth flying out = empty wallet
            ph = (t * 0.7) % 1.0
            mx_, my_ = x - s * 0.2 + ph * s * 0.6, y - s * (0.7 + ph * 0.9)
            for sx in (-1, 1):
                ellipse(ctx, mx_ + sx * s * 0.12, my_, s * 0.12, s * 0.08 * (1 + 0.5 * math.sin(t * 30)))
                fill_stroke(ctx, (0.85, 0.82, 0.75), lw * 0.4, 1 - ph)
        else:
            for k in range(3):
                yy = y - k * s * 0.25 + math.sin(t * 4 + k) * s * 0.05
                rr(ctx, x - s * 0.8, yy - s * 0.35, s * 1.6, s * 0.7, s * 0.08)
                fill_stroke(ctx, (0.45, 0.8, 0.45), lw * 0.7)
            text_outline(ctx, '$', x, y - s * 0.45, s * 0.6, WHITE, NAVY)
    elif kind == 'coffee':
        rr(ctx, x - s * 0.5, y - s * 0.5, s * 1.0, s * 1.1, s * 0.12)
        fill_stroke(ctx, WHITE, lw)
        ellipse(ctx, x + s * 0.6, y, s * 0.2, s * 0.25)
        ctx.set_source_rgb(*NAVY)
        ctx.set_line_width(lw)
        ctx.stroke()
        for k in range(3):
            ph = (t * 0.8 + k / 3) % 1.0
            ctx.move_to(x - s * 0.25 + k * s * 0.25, y - s * (0.6 + ph * 0.6))
            ctx.rel_curve_to(s * 0.1, -s * 0.1, -s * 0.1, -s * 0.2, 0, -s * 0.3)
            ctx.set_source_rgba(*NAVY, 0.6 * (1 - ph))
            ctx.stroke()
    elif kind == 'laptop':
        rr(ctx, x - s * 0.9, y - s * 0.75, s * 1.8, s * 1.1, s * 0.08)
        fill_stroke(ctx, (0.75, 0.78, 0.85), lw)
        rr(ctx, x - s * 0.78, y - s * 0.65, s * 1.56, s * 0.9, s * 0.05)
        ctx.set_source_rgb(*SKY)
        ctx.fill()
        rr(ctx, x - s * 1.05, y + s * 0.35, s * 2.1, s * 0.18, s * 0.06)
        fill_stroke(ctx, (0.75, 0.78, 0.85), lw)
    elif kind == 'food':
        ellipse(ctx, x, y + s * 0.2, s * 0.95, s * 0.3)
        fill_stroke(ctx, WHITE, lw)
        ellipse(ctx, x, y - s * 0.05, s * 0.6, s * 0.4)
        fill_stroke(ctx, (0.95, 0.62, 0.25), lw)
        for k in range(3):
            ph = (t * 0.8 + k / 3) % 1.0
            ctx.move_to(x - s * 0.3 + k * s * 0.3, y - s * (0.5 + ph * 0.5))
            ctx.rel_curve_to(s * 0.1, -s * 0.1, -s * 0.1, -s * 0.2, 0, -s * 0.3)
            ctx.set_source_rgba(*NAVY, 0.5 * (1 - ph))
            ctx.set_line_width(lw)
            ctx.stroke()
    elif kind == 'bag':
        line_w = lw
        ctx.save()
        ctx.translate(x, y + s * 0.9)
        rr(ctx, -s * 0.5, -s * 0.15, s * 0.22, s * 1.0, s * 0.08)                      # baguette
        ctx.rotate(0)
        fill_stroke(ctx, (0.92, 0.72, 0.42), line_w)
        for k, dx in enumerate((0.05, 0.3)):                                            # greens
            ellipse(ctx, s * dx, -s * 0.05, s * 0.22, s * 0.3)
            fill_stroke(ctx, (0.40, 0.72, 0.38), line_w)
        rr(ctx, -s * 0.15, s * 0.05, s * 0.6, s * 0.2, s * 0.05)                        # egg carton
        fill_stroke(ctx, (0.85, 0.80, 0.70), line_w * 0.7)
        ctx.move_to(-s * 0.7, s * 0.25)                                                 # the paper bag
        ctx.line_to(s * 0.7, s * 0.25)
        ctx.line_to(s * 0.6, s * 1.5)
        ctx.line_to(-s * 0.6, s * 1.5)
        ctx.close_path()
        shaded_fill(ctx, (0.80, 0.62, 0.42), line_w, 0, s * 0.9, s * 0.65, s * 0.62)
        ctx.restore()
    elif kind == 'bed':
        rr(ctx, x - s * 1.3, y - s * 0.2, s * 2.6, s * 0.6, s * 0.1)
        fill_stroke(ctx, SKY, lw)
        rr(ctx, x - s * 1.2, y - s * 0.45, s * 0.7, s * 0.35, s * 0.15)
        fill_stroke(ctx, WHITE, lw)


def rr(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    ctx.close_path()


# ---------------------------------------------------------------- text
def text_outline(ctx, s, x, y, size, color, outline, a=1.0, bold=True):
    ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)
    xb, yb, tw, th, xa, _ = ctx.text_extents(s)
    ctx.move_to(x - tw / 2 - xb, y)
    ctx.text_path(s)
    path = ctx.copy_path()
    ctx.set_source_rgba(*outline, a)
    ctx.set_line_width(size * 0.16)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.stroke()
    ctx.append_path(path)
    ctx.set_source_rgba(*color, a)
    ctx.fill()


def text_width(ctx, s, size):
    ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(size)
    return ctx.text_extents(s)[4]


def wrap(ctx, s, size, maxw):
    words, lines, cur = str(s).split(), [], ''
    for w in words:
        nxt = (cur + ' ' + w).strip()
        if text_width(ctx, nxt, size) <= maxw or not cur:
            cur = nxt
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def caption_block(ctx, s, cy, maxsize, maxw, pop):
    """Big meme caption, auto-sized, max 3 lines."""
    s = str(s).upper()
    size = maxsize
    while size > 48:
        lines = wrap(ctx, s, size, maxw)
        if len(lines) <= 3:
            break
        size -= 6
    lines = wrap(ctx, s, size, maxw)[:3]
    k = ease_back(pop)
    ctx.save()
    ctx.translate(W / 2, cy)
    ctx.scale(k, k)
    lh = size * 1.12
    y0 = -lh * (len(lines) - 1) / 2 + size * 0.36
    for i, ln in enumerate(lines):
        text_outline(ctx, ln, 0, y0 + i * lh, size, WHITE, NAVY)
    ctx.restore()


def word_times(say, start, end):
    words = str(say).split()
    if not words:
        return []
    wts = [len(w) + (4 if w[-1] in '.!?' else 2 if w[-1] in ',;:' else 0) + 2 for w in words]
    tot = float(sum(wts))
    out, c = [], start
    for w, wt in zip(words, wts):
        d = (end - start) * wt / tot
        out.append((w, c, c + d))
        c += d
    return out


def word_groups(wt, maxw=3):
    groups, cur = [], []
    for item in wt:
        cur.append(item)
        if len(cur) >= maxw or item[0][-1] in '.!?,;:':
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups


def subtitles(ctx, t, sc, y):
    groups = sc.get('_groups') or []
    for g in groups:
        if g[0][1] - 0.05 <= t < g[-1][2] + 0.05:
            line = ' '.join(w for w, _, _ in g)
            size = 66
            while text_width(ctx, line, size) > W - 140 and size > 40:
                size -= 4
            tw = text_width(ctx, line, size)
            rr(ctx, W / 2 - tw / 2 - 34, y - size * 1.0, tw + 68, size * 1.45, 26)
            ctx.set_source_rgba(*NAVY, 0.82)
            ctx.fill()
            # highlight the word being said
            x = W / 2 - tw / 2
            ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            ctx.set_font_size(size)
            for w, a, b in g:
                ww = ctx.text_extents(w + ' ')[4]
                ctx.move_to(x, y)
                ctx.set_source_rgb(*(YELLOW if a <= t < b else WHITE))
                ctx.show_text(w + ' ')
                x += ww
            return


# ---------------------------------------------------------------- backgrounds
_CF_EMPTY = [False]


def cf_art(setting, path, seed, log=print):
    acc, tok = os.environ.get('CF_ACCOUNT_ID', '').strip(), os.environ.get('CF_API_TOKEN', '').strip()
    prompt = f'{setting}. {ART_STYLE}'
    if not (acc and tok) or _CF_EMPTY[0]:
        return False
    import requests
    try:
        r = requests.post(f'https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/@cf/black-forest-labs/flux-1-schnell',
                          headers={'Authorization': f'Bearer {tok}'}, json={'prompt': prompt[:2000], 'steps': 4},
                          timeout=120)
        img = (r.json().get('result') or {}).get('image')
        if img:
            raw = path + '.jpg'
            open(raw, 'wb').write(base64.b64decode(img))
            subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', raw, '-vf',
                            f'scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},gblur=sigma=2.2', path], check=True)
            return True
        if 'daily free allocation' in r.text:
            _CF_EMPTY[0] = True
        log(f'    cloudflare: {r.text[:120]}')
    except Exception as e:
        log(f'    cloudflare failed: {str(e)[:120]}')
    return False


def depth_blur(path, sigma=2.2):
    """Soft depth of field so the characters pop off the background."""
    tmp = path + '.blur.png'
    r = subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', path, '-vf', f'gblur=sigma={sigma}', tmp])
    if r.returncode == 0:
        os.replace(tmp, path)


def room_decor(c, kind, fy, night, wall, floor, lw, seed):
    # light pool from the window
    lg = cairo.RadialGradient(260, 760, 40, 260, 900, 900)
    lg.add_color_stop_rgba(0, 1, 0.97, 0.85, 0.0 if night else 0.35)
    lg.add_color_stop_rgba(1, 1, 0.97, 0.85, 0)
    c.rectangle(0, 0, W, fy)
    c.set_source(lg)
    c.fill()
    # skirting board
    c.rectangle(0, fy - 34, W, 34)
    c.set_source_rgb(*shade(wall, 0.85))
    c.fill_preserve()
    c.set_source_rgb(*NAVY)
    c.set_line_width(lw * 0.6)
    c.stroke()
    # floor planks / tiles with perspective
    c.set_source_rgba(*shade(floor, 0.8), 1)
    c.set_line_width(4)
    for i in range(-6, 14):
        c.move_to(W / 2 + i * 130 * 0.35, fy)
        c.line_to(W / 2 + i * 130 * 1.6, H)
    for y in (fy + 90, fy + 230, fy + 420):
        c.move_to(0, y)
        c.line_to(W, y)
    c.stroke()
    # rug
    if kind in ('bedroom', 'living', 'office'):
        ellipse(c, W * 0.58, fy + 300, 420, 110)
        fill_stroke(c, (0.95, 0.55, 0.45) if kind != 'office' else (0.55, 0.65, 0.85), lw * 0.6)
        ellipse(c, W * 0.58, fy + 300, 330, 80)
        c.set_source_rgba(1, 1, 1, 0.35)
        c.set_line_width(6)
        c.stroke()
    if kind not in ('bath', 'gym'):
        # curtains
        for x0, d in ((70, 1), (450, -1)):
            c.move_to(x0, 500)
            c.curve_to(x0 + d * 60, 650, x0 + d * 20, 820, x0 + d * 70, 980)
            c.line_to(x0 - d * 10, 980)
            c.line_to(x0 - d * 10, 500)
            c.close_path()
            fill_stroke(c, (0.95, 0.75, 0.40) if not night else (0.45, 0.38, 0.30), lw * 0.6)
        rr(c, 40, 480, 440, 26, 10)
        fill_stroke(c, (0.55, 0.38, 0.28), lw * 0.5)
    # wall frames + clock + shelf
    if kind in ('bedroom', 'living', 'office', 'kitchen', 'cafe'):
        rr(c, 820, 560 + (seed % 3) * 15, 170, 130, 8)
        fill_stroke(c, (0.98, 0.95, 0.88), lw * 0.6)
        c.move_to(840, 670)
        c.line_to(890, 610)
        c.line_to(930, 650)
        c.line_to(970, 600)
        c.set_source_rgb(0.45, 0.70, 0.55)
        c.set_line_width(8)
        c.stroke()
        if kind == 'living':
            return_clock = True
        else:
            return_clock = False
        ellipse(c, 640 if not return_clock else 980, 640 if not return_clock else 440, 62, 62)
        fill_stroke(c, (1, 1, 1), lw * 0.6)
        c.set_source_rgb(*NAVY)
        c.set_line_width(6)
        ccx, ccy = (640, 640) if not return_clock else (980, 440)
        c.move_to(ccx, ccy); c.line_to(ccx, ccy - 42)
        c.move_to(ccx, ccy); c.line_to(ccx + 30, ccy + 12)
        c.stroke()
    if kind in ('bedroom', 'living', 'class'):
        rr(c, 600, 470 if kind != 'class' else 950, 260, 22, 6)
        fill_stroke(c, (0.60, 0.42, 0.30), lw * 0.5)
        cols = [(0.90, 0.35, 0.35), (0.30, 0.60, 0.90), (0.95, 0.80, 0.35), (0.45, 0.75, 0.50), (0.70, 0.50, 0.85)]
        x = 615
        base = 470 if kind != 'class' else 950
        for i, col in enumerate(cols):
            h = 70 + (i * 17) % 35
            rr(c, x, base - h, 34, h, 4)
            fill_stroke(c, col, lw * 0.4)
            x += 40
    if kind in ('living', 'bedroom', 'cafe'):
        rr(c, 40, fy - 140, 90, 110, 12)
        fill_stroke(c, (0.85, 0.50, 0.35), lw * 0.6)
        for k in range(5):
            ang = -2.6 + k * 0.5
            ellipse(c, 85 + math.cos(ang) * 60, fy - 170 + math.sin(ang) * 70, 26, 48)
            fill_stroke(c, (0.35, 0.72, 0.45), lw * 0.4)


def street_decor(c, fy, night, lw):
    # clouds or stars
    if night:
        c.set_source_rgba(1, 1, 0.9, 0.9)
        for i in range(30):
            c.arc((i * 211) % W, (i * 97) % 600 + 40, 3 + i % 3, 0, 2 * math.pi)
            c.fill()
    else:
        for cx_, cy_, k in ((200, 260, 1.0), (760, 180, 0.8), (980, 420, 0.6)):
            for dx, dy, rr_ in ((-60, 10, 55), (0, -15, 70), (65, 10, 55)):
                ellipse(c, cx_ + dx * k, cy_ + dy * k, rr_ * k * 1.3, rr_ * k)
                c.set_source_rgba(1, 1, 1, 0.95)
                c.fill()
    # sidewalk + trees + lamp posts
    c.rectangle(0, fy, W, 70)
    c.set_source_rgb(0.80, 0.80, 0.84)
    c.fill()
    for x in (120, 760):
        rr(c, x - 14, fy - 240, 28, 250, 8)
        fill_stroke(c, (0.55, 0.38, 0.25), lw * 0.6)
        for dx, dy, rr_ in ((-60, -260, 80), (50, -280, 85), (0, -340, 90)):
            ellipse(c, x + dx, fy + dy, rr_, rr_ * 0.9)
            fill_stroke(c, (0.35, 0.70, 0.40), lw * 0.6)
    x = 470
    rr(c, x - 8, fy - 380, 16, 390, 6)
    fill_stroke(c, (0.30, 0.32, 0.38), lw * 0.5)
    ellipse(c, x, fy - 390, 36, 26)
    fill_stroke(c, (1.0, 0.92, 0.55) if night else (0.92, 0.92, 0.95), lw * 0.5)


def flat_bg(path, setting, seed):
    """Procedural cartoon room/place chosen by keywords in the setting. Free and on-brand."""
    st = str(setting).lower()
    night = any(w in st for w in ('night', 'midnight', 'dark', '3am', '3 am', 'late'))
    kinds = [('bedroom', ('bed', 'bedroom', 'sleep', 'pillow')), ('office', ('office', 'desk', 'work', 'meeting', 'cubicle')),
             ('kitchen', ('kitchen', 'fridge', 'cook', 'stove')), ('cafe', ('cafe', 'coffee', 'restaurant', 'shop', 'store')),
             ('class', ('class', 'school', 'exam', 'lecture', 'university')), ('bath', ('bath', 'toilet', 'mirror', 'shower')),
             ('gym', ('gym', 'workout', 'fitness')),
             ('street', ('street', 'road', 'bus', 'outside', 'park', 'city', 'sidewalk', 'traffic', 'station'))]
    kind = next((k for k, keys in kinds if any(w in st for w in keys)), 'living')
    pal = {'bedroom': ((0.72, 0.80, 0.98), (0.55, 0.42, 0.35)), 'office': ((0.86, 0.90, 0.95), (0.62, 0.66, 0.72)),
           'kitchen': ((0.98, 0.93, 0.78), (0.85, 0.70, 0.55)), 'cafe': ((0.96, 0.84, 0.70), (0.55, 0.38, 0.28)),
           'class': ((0.82, 0.93, 0.85), (0.70, 0.55, 0.40)), 'bath': ((0.80, 0.95, 0.97), (0.90, 0.92, 0.95)),
           'gym': ((0.95, 0.82, 0.82), (0.40, 0.42, 0.48)), 'living': ((0.99, 0.88, 0.80), (0.68, 0.52, 0.42)),
           'street': ((0.62, 0.84, 1.0), (0.55, 0.57, 0.62))}[kind]
    wall, floor = pal
    if night:
        wall = tuple(c * 0.45 for c in wall)
        floor = tuple(c * 0.55 for c in floor)
    srf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    c = cairo.Context(srf)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    lw = 9
    c.set_source_rgb(*wall)
    c.paint()
    fy = H * 0.70
    if kind == 'street':
        sky = cairo.LinearGradient(0, 0, 0, fy)
        top = (0.10, 0.12, 0.30) if night else (0.45, 0.75, 1.0)
        sky.add_color_stop_rgb(0, *top)
        sky.add_color_stop_rgb(1, *((0.25, 0.22, 0.45) if night else (0.80, 0.92, 1.0)))
        c.rectangle(0, 0, W, fy)
        c.set_source(sky)
        c.fill()
        xs = [-40, 190, 420, 640, 860]
        for i, x in enumerate(xs):
            bh = 520 + (i * 137) % 300
            rr(c, x, fy - bh, 210, bh + 20, 10)
            fill_stroke(c, [(0.95, 0.75, 0.55), (0.70, 0.80, 0.95), (0.95, 0.85, 0.60), (0.80, 0.70, 0.90), (0.65, 0.85, 0.75)][i], lw)
            for wy in range(int(fy - bh + 50), int(fy - 60), 110):
                for wx in (x + 35, x + 120):
                    rr(c, wx, wy, 55, 70, 6)
                    fill_stroke(c, (1.0, 0.90, 0.45) if night else (0.85, 0.95, 1.0), lw * 0.6)
        c.rectangle(0, fy, W, H - fy)
        c.set_source_rgb(*floor)
        c.fill()
        c.set_source_rgb(1, 1, 1)
        for x in range(0, W, 220):
            c.rectangle(x + 40, fy + 170, 120, 22)
            c.fill()
    else:
        # floor + skirting line
        c.rectangle(0, fy, W, H - fy)
        c.set_source_rgb(*floor)
        c.fill()
        c.set_source_rgb(*NAVY)
        c.set_line_width(lw)
        c.move_to(0, fy)
        c.line_to(W, fy)
        c.stroke()
        if kind == 'bath':  # tiles
            c.set_source_rgba(1, 1, 1, 0.5)
            c.set_line_width(3)
            for x in range(0, W, 90):
                c.move_to(x, 0); c.line_to(x, fy)
            for y in range(0, int(fy), 90):
                c.move_to(0, y); c.line_to(W, y)
            c.stroke()
        # window (top-left) unless bath/gym
        if kind not in ('bath', 'gym'):
            rr(c, 90, 520, 340, 420, 16)
            fill_stroke(c, (0.12, 0.15, 0.35) if night else (0.65, 0.86, 1.0), lw)
            c.set_source_rgb(*NAVY)
            c.move_to(260, 520); c.line_to(260, 940)
            c.move_to(90, 730); c.line_to(430, 730)
            c.stroke()
            if night:
                ellipse(c, 360, 610, 38, 38)
                fill_stroke(c, (1.0, 0.95, 0.70), lw * 0.6)
            else:
                ellipse(c, 175, 610, 42, 42)
                fill_stroke(c, YELLOW, lw * 0.6)
        if kind == 'bedroom':  # wardrobe (the bed itself is scene furniture, drawn at character scale)
            rr(c, 790, 640, 250, 700, 14)
            fill_stroke(c, (0.78, 0.60, 0.45), lw)
            c.set_source_rgb(*NAVY)
            c.move_to(915, 660); c.line_to(915, 1320)
            c.stroke()
            for kx in (890, 940):
                ellipse(c, kx, 1000, 10, 10)
                fill_stroke(c, (0.95, 0.80, 0.35), lw * 0.4)
        elif kind == 'office':
            rr(c, 560, 1050, 560, 40, 8)
            fill_stroke(c, (0.75, 0.55, 0.38), lw)
            rr(c, 680, 820, 300, 210, 14)
            fill_stroke(c, (0.25, 0.28, 0.35), lw)
            rr(c, 700, 840, 260, 170, 8)
            c.set_source_rgb(*((0.45, 0.75, 1.0) if not night else (0.35, 0.55, 0.85)))
            c.fill()
            rr(c, 160, 1010, 120, 120, 14)
            fill_stroke(c, CORAL, lw)
            for k in range(3):
                ellipse(c, 190 + k * 30, 970 - k * 10, 34, 60)
                fill_stroke(c, (0.35, 0.75, 0.45), lw * 0.6)
        elif kind == 'kitchen':
            rr(c, 0, 1010, W, 80, 6)
            fill_stroke(c, (0.95, 0.95, 0.95), lw)
            rr(c, 760, 600, 280, 480, 20)
            fill_stroke(c, (0.88, 0.93, 0.97), lw)
            c.set_source_rgb(*NAVY)
            c.move_to(760, 780); c.line_to(1040, 780)
            c.stroke()
        elif kind == 'cafe':
            rr(c, 520, 560, 480, 300, 14)
            fill_stroke(c, (0.20, 0.25, 0.22), lw)
            for k in range(4):
                c.rectangle(560, 610 + k * 55, 260 - k * 30, 14)
                c.set_source_rgba(1, 1, 1, 0.75)
                c.fill()
            rr(c, -20, 1000, W + 40, 90, 10)
            fill_stroke(c, (0.62, 0.42, 0.30), lw)
        elif kind == 'class':
            rr(c, 470, 520, 560, 360, 14)
            fill_stroke(c, (0.20, 0.38, 0.30), lw)
            c.set_source_rgba(1, 1, 1, 0.8)
            c.set_line_width(6)
            c.move_to(520, 600); c.line_to(760, 600)
            c.move_to(520, 680); c.line_to(900, 680)
            c.move_to(520, 760); c.line_to(700, 760)
            c.stroke()
        elif kind == 'bath':
            rr(c, 340, 420, 400, 500, 30)
            fill_stroke(c, (0.80, 0.92, 1.0), lw)
            rr(c, 300, 1020, 480, 70, 20)
            fill_stroke(c, WHITE, lw)
        elif kind == 'gym':
            for x in (240, 840):
                rr(c, x - 110, 980, 220, 22, 10)
                fill_stroke(c, (0.75, 0.75, 0.80), lw * 0.6)
                for dx in (-110, 110):
                    rr(c, x + dx - 22, 930, 44, 120, 10)
                    fill_stroke(c, NAVY, lw * 0.6)
        else:  # living room
            rr(c, 520, 600, 260, 200, 10)
            fill_stroke(c, (0.95, 0.80, 0.50), lw)
            rr(c, 545, 625, 210, 150, 6)
            fill_stroke(c, (0.55, 0.80, 0.65), lw * 0.6)
            c.set_source_rgb(*NAVY)
            c.move_to(960, fy); c.line_to(960, 760)
            c.stroke()
            c.move_to(900, 760); c.line_to(1020, 760); c.line_to(990, 650); c.line_to(930, 650); c.close_path()
            fill_stroke(c, (1.0, 0.90, 0.55), lw)
    if kind != 'street':
        room_decor(c, kind, fy, night, wall, floor, lw, seed)
    else:
        street_decor(c, fy, night, lw)
    # soft dots for texture
    c.set_source_rgba(1, 1, 1, 0.10 if not night else 0.05)
    for y in range(40, int(fy), 120):
        for x in range((y // 120 % 2) * 60 + 30, W, 120):
            c.arc(x, y, 6, 0, 2 * math.pi)
            c.fill()
    srf.write_to_png(path)
    depth_blur(path)


# ---------------------------------------------------------------- v6: 3D background library, extras, word captions
LIB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'backgrounds')
LOCATIONS = {  # slug: (keywords, prompt for the 3D-render background)
    'office': (('office', 'desk', 'work', 'cubicle', 'boss', 'coworker'),
               'modern open-plan office interior with wooden desks, blue office chairs, potted plants, glass walls and a city skyline through big windows'),
    'meeting': (('meeting', 'conference', 'presentation', 'interview'),
                'corporate meeting room with a long wooden table, chairs, a whiteboard and a wall screen'),
    'bedroom': (('bedroom', 'bed', 'sleep', 'pillow', 'alarm'),
                'cozy bedroom interior with a bed, nightstand with lamp, wardrobe, posters on the wall and a window with curtains'),
    'living': (('living', 'sofa', 'couch', 'tv', 'home', 'apartment'),
               'cozy living room with a sofa, coffee table, TV cabinet, plants and framed pictures'),
    'kitchen': (('kitchen', 'fridge', 'cook', 'stove', 'breakfast', 'dinner'),
                'home kitchen with cabinets, fridge, stove, a dining table and a window'),
    'cafe': (('cafe', 'coffee', 'barista', 'coffee shop'),
             'trendy coffee shop interior with a counter, espresso machine, menu boards, wooden tables and warm lamps'),
    'restaurant': (('restaurant', 'diner', 'food court', 'date'),
                   'casual restaurant interior with booths, tables, warm lights and a bar counter'),
    'class': (('class', 'school', 'exam', 'lecture', 'university', 'teacher'),
              'school classroom with rows of desks, a big green chalkboard, windows and a teacher desk'),
    'bath': (('bath', 'toilet', 'mirror', 'shower'),
             'clean bathroom with white tiles, a mirror, sink and a shower curtain'),
    'gym': (('gym', 'workout', 'fitness', 'treadmill'),
            'fitness gym interior with treadmills, dumbbell racks, mirrors and rubber floor'),
    'store': (('store', 'supermarket', 'shop', 'mall', 'checkout', 'cashier'),
              'supermarket aisle with colorful shelves full of products and a checkout counter'),
    'bus': (('bus', 'train', 'subway', 'commute', 'metro'),
            'inside a city bus with seats, hand rails and windows showing the street'),
    'park': (('park', 'garden', 'outside', 'picnic'),
             'sunny city park with trees, benches, a path and lawn'),
    'street': (('street', 'road', 'city', 'sidewalk', 'traffic', 'station'),
               'city street sidewalk with shops, trees, street lamps and buildings'),
}
NIGHT_WORDS = ('night', 'midnight', 'dark', '3am', '3 am', '2am', '2 am', 'late')
LIB_STYLE = ('3D animated movie set, stylized semi-realistic cartoon environment like a Pixar film still, '
             'soft global illumination, cinematic warm lighting, eye-level camera, wide angle, shallow depth of field, '
             'detailed props, empty scene with no people and no characters, no text, no letters, no logos')


def location_of(setting):
    st = str(setting).lower()
    if any(w in st for w in ('bus stop', 'sidewalk', 'outside my', 'outside the house', 'front yard', 'driveway', 'crosswalk')):
        return 'street', any(w in st for w in NIGHT_WORDS)
    for slug, (keys, _) in LOCATIONS.items():
        if any(k in st for k in keys):
            return slug, any(w in st for w in NIGHT_WORDS)
    return 'living', any(w in st for w in NIGHT_WORDS)


def library_bg(setting, path, log=print):
    """Use the pre-made 3D-render background for this kind of place (generated once, stored in the repo)."""
    slug, night = location_of(setting)
    for name in ([f'{slug}_night', f'{slug}_day'] if night else [f'{slug}_day', f'{slug}_night']):
        src = os.path.join(LIB_DIR, name + '.jpg')
        if os.path.exists(src):
            vf = f'scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},gblur=sigma=2.6,eq=saturation=0.88:brightness=0.015'
            if night and name.endswith('_day'):
                vf += ',eq=brightness=-0.18:saturation=0.8,colorbalance=bs=0.15'
            r = subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', src, '-vf', vf, path])
            if r.returncode == 0:
                return name
    return False


EXTRA_CAST = [
    {'skin': (0.98, 0.82, 0.68), 'shirt': (0.85, 0.35, 0.35), 'pants': (0.25, 0.25, 0.35), 'shoes': NAVY},
    {'skin': (0.78, 0.56, 0.40), 'shirt': (0.40, 0.65, 0.45), 'pants': (0.30, 0.30, 0.30), 'shoes': NAVY},
    {'skin': (1.0, 0.86, 0.74), 'shirt': (0.55, 0.50, 0.85), 'pants': (0.20, 0.25, 0.40), 'shoes': NAVY},
    {'skin': (0.90, 0.70, 0.55), 'shirt': (0.95, 0.75, 0.35), 'pants': (0.35, 0.28, 0.25), 'shoes': NAVY},
]


# Where people can be in each library background, in background pixels (1080x1920 crop).
# sit  = seated facing the camera behind furniture (clip = top edge of the desk/table/counter that hides the body)
# back = seated with the back to the camera (students facing the board)
# stand = standing on the floor; tread = walking on a treadmill (profile); walk = lane people walk along
EXTRA_SPOTS = {
    'office_day': [dict(k='sit', x=185, clip=1148, r=88), dict(k='sit', x=372, clip=1150, r=88),
                   dict(k='sit', x=965, clip=1240, r=100)],
    'office_night': [dict(k='sit', x=60, clip=1062, r=48), dict(k='sit', x=880, clip=1060, r=48),
                     dict(k='sit', x=860, clip=1258, r=92)],
    'meeting_day': [dict(k='sit', x=545, clip=1072, r=42), dict(k='sit', x=175, y=1185, r=52),
                    dict(k='sit', x=900, y=1190, r=56, flip=True)],
    'class_day': [dict(k='back', x=100, y=1332, r=62), dict(k='back', x=975, y=1325, r=64),
                  dict(k='back', x=870, y=1212, r=46), dict(k='back', x=240, y=1180, r=44)],
    'cafe_day': [dict(k='stand', x=190, y=1370, r=70, clip=1218), dict(k='sit', x=870, y=1294, r=50, flip=True)],
    'cafe_night': [dict(k='stand', x=300, y=1471, r=80, clip=1300), dict(k='sit', x=190, clip=1385, r=90)],
    'restaurant_day': [dict(k='sit', x=90, clip=1090, r=60), dict(k='sit', x=760, y=1137, r=40),
                       dict(k='sit', x=990, clip=1150, r=70, flip=True)],
    'store_day': [dict(k='stand', x=330, y=1425, r=62, flip=True), dict(k='stand', x=800, y=1385, r=54),
                  dict(k='walk', y=1470, r=74, d=-1, sp=0.06)],
    'gym_day': [dict(k='tread', x=225, y=1258, r=50, flip=True), dict(k='stand', x=815, y=1330, r=55)],
    'park_day': [dict(k='sit', x=470, y=1340, r=44), dict(k='sit', x=170, y=1435, r=58, flip=True),
                 dict(k='walk', y=1320, r=48, d=1, sp=0.05)],
    'street_day': [dict(k='walk', y=1385, r=66, d=1, sp=0.07), dict(k='walk', y=1470, r=82, d=-1, sp=0.09),
                   dict(k='stand', x=150, y=1365, r=60)],
    'street_night': [dict(k='walk', y=1335, r=54, d=-1, sp=0.06), dict(k='walk', y=1425, r=70, d=1, sp=0.08)],
}
EXTRA_PAD = 0.15  # the extras layer covers a bit more than the screen (parallax zoom shows the edges)


def draw_extras(ctx, sc, gt, tx, ty, mains, moving):
    """Background people placed on the background's own furniture and floor, sized for their depth, drawn in the
    background's coordinates so they stay glued to it. tx/ty = the background offset (scroll + drift).
    mains = [(x, head_r)] of the main characters: extras behind their heads are left out.
    moving = the camera follows a walking/running hero: only passers-by then (the room slides away)."""
    spots = EXTRA_SPOTS.get(sc.get('_bgname', ''))
    if not spots:
        return
    seed = int(hashlib.md5(str(sc.get('setting', '')).encode()).hexdigest()[:6], 16)
    k3 = 3
    ox, oy = W * EXTRA_PAD, H * EXTRA_PAD
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(W * (1 + 2 * EXTRA_PAD) / k3), int(H * (1 + 2 * EXTRA_PAD) / k3))
    c = cairo.Context(surf)
    c.scale(1 / k3, 1 / k3)
    c.translate(ox, oy)
    sx = 1.02

    def clear_of_mains(u, er):
        return all(abs(u - mxh) > hr * 1.05 + er * 0.6 for mxh, hr in mains)

    for i, sp in enumerate(spots):
        CAST['_x'] = EXTRA_CAST[(seed + i) % len(EXTRA_CAST)]
        er = sp['r'] * sx
        uy = sp.get('y', 0) * sx - ty
        if sp['k'] == 'walk':
            span = W * 1.5
            x0 = ((seed * (i + 3)) % 997) / 997 * span
            u = (x0 + sp['d'] * sp['sp'] * W * gt - tx) % span - W * 0.25
            character(c, u, uy, er, '_x', 'happy', 0.0, gt + i * 0.41, 'walk', flip=sp['d'] < 0)
            continue
        if moving:
            continue
        u = sp['x'] * sx - tx
        if 'y' not in sp:  # seated behind furniture: head peeks over the edge given by clip
            uy = (sp['clip'] + 1.9 * sp['r']) * sx - ty
        if not clear_of_mains(u, er):
            continue
        c.save()
        if sp.get('clip'):
            c.rectangle(-ox, -oy, W * 2, sp['clip'] * sx - ty + oy)
            c.clip()
        if sp['k'] == 'tread':
            character(c, u, uy, er, '_x', 'happy', 0.0, gt * 0.8 + i, 'walk', flip=sp.get('flip', False))
        elif sp['k'] == 'stand':
            character(c, u, uy, er, '_x', ['happy', 'smug', 'confused'][(seed + i) % 3], 0.0, gt * 0.9 + i * 1.3,
                      'idle', flip=sp.get('flip', False))
        else:
            character(c, u, uy, er, '_x', ['happy', 'smug', 'confused'][(seed + i) % 3], 0.0, gt * 0.9 + i * 1.3,
                      'sit', flip=sp.get('flip', False), back=sp['k'] == 'back')
        c.restore()
    pat = cairo.SurfacePattern(surf)
    pat.set_filter(cairo.FILTER_GOOD)
    m = cairo.Matrix()
    m.translate(ox, oy)
    m.scale(1 / k3, 1 / k3)
    pat.set_matrix(cairo.Matrix(1 / k3, 0, 0, 1 / k3, ox / k3, oy / k3))
    ctx.save()
    ctx.set_source(pat)
    ctx.paint_with_alpha(0.93)
    ctx.restore()

def word_caption(ctx, t, sc, y):
    """One or two words at a time in the centre of the screen, popping in as they are spoken."""
    wt = sc.get('_wt') or []
    for i, (w, a, b) in enumerate(wt):
        if a - 0.03 <= t < b + 0.06:
            text = w.strip('"“”')
            if len(text) <= 4 and i + 1 < len(wt) and len(wt[i + 1][0]) <= 5 and not text.endswith(('.', '!', '?', ',')):
                text += ' ' + wt[i + 1][0].strip('"“”')
            text = text.rstrip(',;:')
            k = ease_back(clamp((t - a) / 0.12), 2.2)
            size = 96
            while text_width(ctx, text, size) > W - 160 and size > 50:
                size -= 4
            ctx.save()
            ctx.translate(W / 2, y)
            ctx.scale(0.75 + 0.25 * k, 0.75 + 0.25 * k)
            text_outline(ctx, text, 0, 0, size, WHITE, NAVY)
            ctx.restore()
            return


# ---------------------------------------------------------------- audio
def music(dur, seed=1):
    """Light bouncy pluck loop so Shorts are not silent between lines."""
    rng = np.random.default_rng(seed)
    bpm = 112
    beat = 60 / bpm
    n = int(dur * SR)
    out = np.zeros(n, dtype=np.float32)
    scale = [0, 2, 4, 7, 9, 12]
    root = 220 * 2 ** (rng.integers(0, 5) / 12)
    prog = [0, 5, 3, 4]
    t_ = 0.0
    step = 0
    while t_ < dur:
        chord = prog[(step // 8) % 4]
        semi = scale[rng.integers(0, len(scale))] + [0, 5, 3, 7][chord % 4]
        f = root * 2 ** (semi / 12)
        ln = int(SR * beat * 0.9)
        tt = np.arange(ln) / SR
        note = (np.sin(2 * np.pi * f * tt) + 0.4 * np.sin(4 * np.pi * f * tt)) * np.exp(-tt * 7)
        i0 = int(t_ * SR)
        out[i0:i0 + ln] += note[:max(0, min(ln, n - i0))] * 0.10
        if step % 2 == 0:  # soft kick
            kl = int(SR * 0.12)
            kt = np.arange(kl) / SR
            kick = np.sin(2 * np.pi * (90 - 300 * kt) * kt) * np.exp(-kt * 30)
            out[i0:i0 + kl] += kick[:max(0, min(kl, n - i0))] * 0.18
        t_ += beat / 2
        step += 1
    return out


def pop_sfx():
    ln = int(SR * 0.12)
    t = np.arange(ln) / SR
    return (np.sin(2 * np.pi * (600 + 2200 * t) * t) * np.exp(-t * 35) * 0.35).astype(np.float32)


def trim_silence(a, thr=0.01):
    idx = np.where(np.abs(a) > thr)[0]
    return a[max(0, idx[0] - 600):idx[-1] + 1200] if len(idx) else a


# ---------------------------------------------------------------- build
def build(cfg, out_dir='out', log=print, tts=None):
    """tts(text, voice, speed) -> float32 array @24k. Defaults to Kokoro."""
    os.makedirs(out_dir, exist_ok=True)
    name = slug(cfg.get('title', 'big_head_life'))
    work = os.path.join(out_dir, 'bhl_work_' + name)
    os.makedirs(work, exist_ok=True)
    scenes = [s for s in cfg.get('scenes', []) if isinstance(s, dict) and str(s.get('say', '')).strip()]
    if not scenes:
        raise ValueError('config has no scenes')
    prepare(scenes, str(cfg.get('title', '')))

    if tts is None:
        from kokoro_onnx import Kokoro
        k = Kokoro(os.path.join(MODEL_DIR, 'kokoro-v1.0.onnx'), os.path.join(MODEL_DIR, 'voices-v1.0.bin'))

        def tts(txt, v, spd):
            a, _ = k.create(txt, voice=v, speed=spd, lang='en-gb' if v.startswith('b') else 'en-us')
            return np.asarray(a, dtype=np.float32)

    voice = str(cfg.get('voice') or 'am_puck')
    speed = float(cfg.get('speed') or 1.05)

    # 1) voice-over per scene
    log(f'Scenes: {len(scenes)} -> voice-over ({voice})')
    segs = []
    for sc in scenes:
        a = trim_silence(tts(str(sc['say']).strip(), voice, speed))
        lead, tail = 0.25, 0.35
        a = np.concatenate([np.zeros(int(SR * lead)), a, np.zeros(int(SR * tail))]).astype(np.float32)
        sc['_dur'] = len(a) / SR
        sc['_wt'] = word_times(sc['say'], lead, sc['_dur'] - tail)
        sc['_groups'] = word_groups(sc['_wt'])
        hop = SR // FPS
        nfr = len(a) // hop + 1
        rms = np.array([np.sqrt(np.mean(a[i * hop:(i + 1) * hop] ** 2)) if i * hop < len(a) else 0 for i in range(nfr)])
        ref = np.percentile(rms[rms > 0], 90) if np.any(rms > 0) else 1
        sc['_env'] = np.clip(rms / (ref + 1e-9), 0, 1)
        sc['_vis'] = refine_visemes(viseme_track(sc['_wt'], sc['_env'], nfr), a, sc['_env'])
        plan_gestures(sc)
        segs.append(a)
    voice_track = np.concatenate(segs)
    total = len(voice_track) / SR
    log(f'Duration {total:.1f} s')

    # 2) backgrounds
    import sets
    for i, sc in enumerate(scenes):
        loc, night = location_of(str(sc.get('setting') or 'cozy living room'))
        built = sets.build(loc, night, W, H, 1720, 185)
        if built:
            sc['_set'] = built
            log(f'Scene {i}: hand-drawn set {loc}{" night" if night else ""}')
            continue
        p = os.path.join(work, f'bg{i}.png')
        if not os.path.exists(p):
            setting = str(sc.get('setting') or 'cozy living room')
            bgname = library_bg(setting, p, log)
            if bgname:
                open(p + '.name', 'w').write(bgname)
            elif not cf_art(setting, p, 1000 + i, log):
                flat_bg(p, setting, i)
        if os.path.exists(p + '.name'):
            sc['_bgname'] = open(p + '.name').read().strip()
        sc['_bg'] = cairo.ImageSurface.create_from_png(p)

    # 3) audio mix: voice + music + pop at each scene start
    n = len(voice_track)
    mix = voice_track.copy()
    bgm = music(total + 0.5, seed=int(hashlib.md5(name.encode()).hexdigest()[:4], 16))
    bgm = np.pad(bgm, (0, max(0, n - len(bgm))))[:n]
    mix += bgm * 0.6
    c = 0.0
    for sc in scenes:
        sc['_shots'] = shots(sc, scenes.index(sc))
        for st, kind in sfx_events(sc):
            fx_ = sfx(kind)
            i0 = int((c + st) * SR)
            if i0 < n:
                mix[i0:i0 + len(fx_)] += fx_[:n - i0]
        c += sc['_dur']
    mix = np.clip(mix / max(1.0, np.max(np.abs(mix)) / 0.95), -1, 1)
    wav = os.path.join(work, 'audio.wav')
    import soundfile as sf
    sf.write(wav, mix, SR)

    # 4) frames -> ffmpeg
    out = os.path.join(out_dir, name + '.mp4')
    cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{W}x{H}', '-r', str(FPS),
           '-i', '-', '-i', wav, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-pix_fmt', 'yuv420p',
           '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', out]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    t0 = 0.0
    for si, sc in enumerate(scenes):
        nf = int(round(sc['_dur'] * FPS))
        for f in range(nf):
            t = f / FPS
            frame(ctx, sc, si, t, t0 + t, total, len(scenes))
            surf.flush()
            pr.stdin.write(bytes(surf.get_data()))
        t0 += sc['_dur']
    pr.stdin.close()
    if pr.wait() != 0:
        raise RuntimeError('ffmpeg failed')
    log('Video:', out)
    return out


def furniture(ctx, kind, x, gy, r, t, night=False):
    """Scene furniture drawn at character scale. Returns useful anchor points."""
    lw = r * 0.06
    if kind == 'bed':
        bw = r * 4.6
        ym = gy - r * 0.95
        rr(ctx, x - bw / 2 - r * 0.12, ym - r * 1.05, r * 0.32, r * 1.05 + (gy - ym), r * 0.1)   # headboard
        shaded_fill(ctx, (0.62, 0.42, 0.30), lw, x - bw / 2, ym - r * 0.5, r * 0.2, r * 0.8)
        for lx in (x - bw / 2 + r * 0.25, x + bw / 2 - r * 0.25):                               # legs
            rr(ctx, lx - r * 0.08, ym + r * 0.3, r * 0.16, gy - ym - r * 0.3, r * 0.04)
            fill_stroke(ctx, (0.50, 0.33, 0.24), lw * 0.7)
        rr(ctx, x - bw / 2, ym + r * 0.15, bw, r * 0.25, r * 0.06)                              # frame
        fill_stroke(ctx, (0.62, 0.42, 0.30), lw)
        rr(ctx, x - bw / 2 + r * 0.05, ym - r * 0.18, bw - r * 0.1, r * 0.38, r * 0.12)          # mattress
        shaded_fill(ctx, (0.96, 0.96, 1.0), lw, x, ym, bw / 2, r * 0.2)
        return {'top': ym, 'left': x - bw / 2, 'right': x + bw / 2}
    if kind == 'nightstand':
        rr(ctx, x - r * 0.45, gy - r * 0.95, r * 0.9, r * 0.95, r * 0.06)
        shaded_fill(ctx, (0.70, 0.50, 0.36), lw, x, gy - r * 0.5, r * 0.45, r * 0.47)
        rr(ctx, x - r * 0.3, gy - r * 0.7, r * 0.6, r * 0.25, r * 0.04)
        ctx.set_source_rgb(*shade((0.70, 0.50, 0.36), 0.75))
        ctx.set_line_width(lw * 0.5)
        ctx.stroke()
        return {'top': gy - r * 0.95}
    if kind in ('desk', 'table'):
        top = gy - r * (0.88 if kind == 'desk' else 0.80)
        col = (0.72, 0.52, 0.36) if kind == 'desk' else (0.95, 0.95, 0.95)
        for lx in (x - r * 1.35, x + r * 1.35):
            rr(ctx, lx - r * 0.07, top, r * 0.14, gy - top, r * 0.03)
            fill_stroke(ctx, shade(col, 0.8), lw * 0.7)
        rr(ctx, x - r * 1.6, top - r * 0.12, r * 3.2, r * 0.18, r * 0.05)
        shaded_fill(ctx, col, lw, x, top, r * 1.6, r * 0.1)
        return {'top': top - r * 0.12}
    if kind == 'door':               # x = hinge-side centre of the door, gy = floor; knock makes it shudder
        dw, dh = r * 2.1, r * 4.7
        wob = math.sin(t * 60) * r * 0.012 * night          # `night` doubles as the knock strength here
        rr(ctx, x - dw / 2 - r * 0.12, gy - dh - r * 0.12, dw + r * 0.24, dh + r * 0.12, r * 0.05)   # frame
        fill_stroke(ctx, (0.93, 0.90, 0.84), lw)
        rr(ctx, x - dw / 2 + wob, gy - dh, dw, dh, r * 0.04)
        shaded_fill(ctx, (0.62, 0.40, 0.26), lw, x, gy - dh / 2, dw / 2, dh / 2)
        for py in (0.12, 0.55):                                          # panels
            rr(ctx, x - dw / 2 + r * 0.2 + wob, gy - dh + dh * py, dw - r * 0.4, dh * 0.33, r * 0.04)
            ctx.set_source_rgb(*shade((0.62, 0.40, 0.26), 0.78))
            ctx.set_line_width(lw * 0.6)
            ctx.stroke()
        kx = x + dw / 2 - r * 0.25 + wob
        ellipse(ctx, kx, gy - r * 1.55, r * 0.11, r * 0.11)
        fill_stroke(ctx, (0.95, 0.78, 0.30), lw * 0.6)
        return {'left': x - dw / 2, 'right': x + dw / 2, 'knock_y': gy - dh * 0.55}
    if kind == 'sofa':               # drawn behind a sitting character; seat top sits at hip height
        sw = r * 3.4
        seat = gy - r * SEAT
        rr(ctx, x - sw / 2, seat - r * 1.25, sw, r * 1.0, r * 0.25)               # back cushion
        shaded_fill(ctx, (0.36, 0.55, 0.70), lw, x, seat - r * 0.75, sw / 2, r * 0.5)
        rr(ctx, x - sw / 2, seat - r * 0.05, sw, gy - seat - r * 0.12, r * 0.15)  # seat base
        shaded_fill(ctx, (0.30, 0.48, 0.62), lw, x, (seat + gy) / 2, sw / 2, (gy - seat) / 2)
        for sx in (-1, 1):                                                          # arms
            rr(ctx, x + sx * sw / 2 - r * 0.35, seat - r * 0.55, r * 0.7, gy - seat + r * 0.43, r * 0.22)
            shaded_fill(ctx, (0.33, 0.51, 0.66), lw, x + sx * sw / 2, seat, r * 0.35, r * 0.5)
            rr(ctx, x + sx * (sw / 2 - r * 0.15) - r * 0.06, gy - r * 0.14, r * 0.12, r * 0.14, r * 0.02)
            fill_stroke(ctx, (0.35, 0.25, 0.18), lw * 0.5)
        return {'seat': seat}
    if kind == 'sofa_side':          # x = where the sitter's hips go; a plush sofa seen from its end
        col = (0.36, 0.55, 0.70)
        seat = gy - r * SEAT
        ctx.move_to(x - r * 0.28, seat)                                               # thick, slightly raked back
        ctx.line_to(x - r * 0.52, seat - r * 1.55)
        ctx.curve_to(x - r * 0.60, seat - r * 1.85, x - r * 1.25, seat - r * 1.85, x - r * 1.30, seat - r * 1.50)
        ctx.line_to(x - r * 1.30, gy - r * 0.12)
        ctx.line_to(x - r * 0.28, gy - r * 0.12)
        ctx.close_path()
        shaded_fill(ctx, col, lw, x - r * 0.8, seat - r * 0.8, r * 0.5, r * 1.0)
        rr(ctx, x - r * 1.30, seat - r * 0.02, r * 2.35, gy - seat - r * 0.10, r * 0.16)   # seat base
        shaded_fill(ctx, shade(col, 0.9), lw, x - r * 0.12, (seat + gy) / 2, r * 1.17, (gy - seat) / 2)
        rr(ctx, x - r * 0.40, seat - r * 0.14, r * 1.42, r * 0.18, r * 0.09)          # seat cushion under the thighs
        shaded_fill(ctx, col, lw * 0.8, x + r * 0.31, seat - r * 0.05, r * 0.71, r * 0.09)
        ellipse(ctx, x - r * 0.58, seat - r * 0.95, r * 0.22, r * 0.38)               # throw pillow
        shaded_fill(ctx, (0.95, 0.75, 0.40), lw * 0.8, x - r * 0.58, seat - r * 0.95, r * 0.22, r * 0.38)
        for lx in (x - r * 1.18, x + r * 0.92):
            rr(ctx, lx - r * 0.05, gy - r * 0.14, r * 0.10, r * 0.14, r * 0.02)
            fill_stroke(ctx, (0.35, 0.25, 0.18), lw * 0.5)
        return {'seat': seat}
    if kind == 'sofa_front':         # the low front of a sofa seen from behind it, for hiding
        sw = r * 3.6
        top = gy - r * 1.35
        rr(ctx, x - sw / 2, top, sw, gy - top + r * 0.02, r * 0.3)
        shaded_fill(ctx, (0.36, 0.55, 0.70), lw, x, (top + gy) / 2, sw / 2, (gy - top) / 2)
        for k in (-1, 1):
            ctx.move_to(x + k * sw / 6, top + r * 0.2)
            ctx.line_to(x + k * sw / 6, gy - r * 0.2)
        ctx.set_source_rgb(*shade((0.36, 0.55, 0.70), 0.75))
        ctx.set_line_width(lw * 0.6)
        ctx.stroke()
        return {'top': top}
    if kind == 'wallclock':
        s = r * 0.6
        ellipse(ctx, x, gy, s, s)
        shaded_fill(ctx, (1, 1, 1), lw, x, gy, s, s)
        for i in range(12):
            a = i * math.pi / 6
            ctx.move_to(x + math.cos(a) * s * 0.78, gy + math.sin(a) * s * 0.78)
            ctx.line_to(x + math.cos(a) * s * 0.88, gy + math.sin(a) * s * 0.88)
        ctx.set_source_rgb(*NAVY)
        ctx.set_line_width(lw * 0.5)
        ctx.stroke()
        ctx.set_line_width(lw * 0.9)
        ctx.move_to(x, gy)
        ctx.line_to(x + math.cos(t * 0.5 - 1.5) * s * 0.45, gy + math.sin(t * 0.5 - 1.5) * s * 0.45)
        ctx.move_to(x, gy)
        ctx.line_to(x + math.cos(t * 6 - 1.5) * s * 0.7, gy + math.sin(t * 6 - 1.5) * s * 0.7)
        ctx.stroke()
        return {}


def window_peek(ctx, draw_char, x, sill_y, r, t, night=False):
    """A wall window seen from inside. draw_char(ctx) draws the person outside; it is clipped to the glass so only
    what shows above the sill is visible, then the frame is drawn over it."""
    lw = r * 0.06
    ww, wh = r * 3.8, r * 2.5
    x0, y0 = x - ww / 2, sill_y - wh
    ctx.save()
    rr(ctx, x0, y0, ww, wh, r * 0.05)
    ctx.clip()
    g = cairo.LinearGradient(0, y0, 0, sill_y)
    g.add_color_stop_rgb(0, *((0.15, 0.18, 0.35) if night else (0.55, 0.78, 0.95)))
    g.add_color_stop_rgb(1, *((0.25, 0.25, 0.42) if night else (0.82, 0.92, 0.98)))
    ctx.set_source(g)
    ctx.paint()
    ctx.set_source_rgb(*((0.18, 0.30, 0.22) if night else (0.55, 0.75, 0.45)))   # hedge far behind
    for k in range(7):
        ellipse(ctx, x0 + ww * k / 6, sill_y - r * 0.2, r * 0.5, r * 0.45)
        ctx.fill()
    draw_char(ctx)
    ctx.set_source_rgba(1, 1, 1, 0.18)                                            # glass glint
    ctx.move_to(x0 + ww * 0.62, y0)
    ctx.line_to(x0 + ww * 0.78, y0)
    ctx.line_to(x0 + ww * 0.45, sill_y)
    ctx.line_to(x0 + ww * 0.29, sill_y)
    ctx.close_path()
    ctx.fill()
    ctx.restore()
    wood = (0.96, 0.96, 0.94)
    for (a, b, c_, d) in ((x0 - r * 0.12, y0 - r * 0.12, ww + r * 0.24, r * 0.16),     # top
                          (x0 - r * 0.12, y0 - r * 0.12, r * 0.16, wh + r * 0.12),     # left
                          (x0 + ww - r * 0.04, y0 - r * 0.12, r * 0.16, wh + r * 0.12),  # right
                          (x0, y0 + wh * 0.30, ww, r * 0.10)):                            # transom bar, above the head
        rr(ctx, a, b, c_, d, r * 0.03)
        fill_stroke(ctx, wood, lw * 0.6)
    rr(ctx, x0 - r * 0.3, sill_y - r * 0.02, ww + r * 0.6, r * 0.22, r * 0.05)           # sill
    shaded_fill(ctx, wood, lw * 0.7, x, sill_y + r * 0.1, ww / 2 + r * 0.3, r * 0.11)


def side_laptop(ctx, x, top, r, t):
    lw = r * 0.06
    rr(ctx, x - r * 0.55, top - r * 0.07, r * 1.1, r * 0.09, r * 0.03)
    fill_stroke(ctx, (0.80, 0.82, 0.88), lw * 0.8)
    ctx.save()
    ctx.translate(x + r * 0.5, top - r * 0.06)
    ctx.rotate(-1.85)
    rr(ctx, 0, -r * 0.05, r * 0.85, r * 0.1, r * 0.03)
    fill_stroke(ctx, (0.80, 0.82, 0.88), lw * 0.8)
    ctx.restore()
    glow = 0.5 + 0.3 * math.sin(t * 7)
    ellipse(ctx, x + r * 0.25, top - r * 0.5, r * 0.4, r * 0.35)
    ctx.set_source_rgba(0.55, 0.80, 1.0, 0.18 * glow)
    ctx.fill()


def plate(ctx, x, top, r, t):
    lw = r * 0.06
    ellipse(ctx, x, top - r * 0.05, r * 0.6, r * 0.13)
    shaded_fill(ctx, (1, 1, 1), lw, x, top - r * 0.05, r * 0.6, r * 0.13)
    ellipse(ctx, x, top - r * 0.18, r * 0.4, r * 0.18)
    shaded_fill(ctx, (0.95, 0.62, 0.25), lw, x, top - r * 0.18, r * 0.4, r * 0.18)
    for k in range(3):
        ph = (t * 0.8 + k / 3) % 1.0
        ctx.move_to(x - r * 0.2 + k * r * 0.2, top - r * (0.45 + ph * 0.5))
        ctx.rel_curve_to(r * 0.08, -r * 0.08, -r * 0.08, -r * 0.16, 0, -r * 0.24)
        ctx.set_source_rgba(*NAVY, 0.45 * (1 - ph))
        ctx.set_line_width(lw * 0.7)
        ctx.stroke()


_FG = {}


def _fg_surface(outdoor, night):
    """A soft, out-of-focus foreground object (leaves of a pot plant / bush) that sits between camera and set."""
    key = (outdoor, night)
    if key in _FG:
        return _FG[key]
    from PIL import Image, ImageDraw, ImageFilter
    S = 520
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    base = (40, 70, 45) if night else ((70, 120, 60) if outdoor else (60, 105, 70))
    rnd = np.random.RandomState(7 if outdoor else 3)
    for i in range(38):
        a = rnd.uniform(-2.6, -0.5)
        L = rnd.uniform(150, 330)
        x0, y0 = S * 0.5 + rnd.uniform(-60, 60), S + 20
        x1, y1 = x0 + math.cos(a) * L, y0 + math.sin(a) * L
        w = rnd.uniform(34, 60)
        sh = rnd.uniform(0.75, 1.15)
        col = tuple(int(c * sh) for c in base) + (255,)
        nx, ny = -(y1 - y0) / L * w, (x1 - x0) / L * w
        d.polygon([(x0, y0), ((x0 + x1) / 2 + nx, (y0 + y1) / 2 + ny), (x1, y1), ((x0 + x1) / 2 - nx, (y0 + y1) / 2 - ny)], fill=col)
    im = im.filter(ImageFilter.GaussianBlur(9))
    arr = np.array(im)
    arr[..., 3] = (arr[..., 3] * 0.92).astype(np.uint8)
    bgra = arr[..., [2, 1, 0, 3]].astype(np.float32)
    bgra[..., :3] *= bgra[..., 3:4] / 255.0                                 # cairo wants premultiplied alpha
    buf = np.ascontiguousarray(bgra.astype(np.uint8))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, S, S)
    np.frombuffer(surf.get_data(), np.uint8)[:] = buf.reshape(-1)
    surf.mark_dirty()
    _FG[key] = surf
    return surf


def foreground(ctx, sc, si, gt, z, sx_, sy_):
    """Depth: an out-of-focus plant in a bottom corner, moving more than the set (it is nearer the camera)."""
    if sc.get('action') in ('peek',) or sc.get('prop') == 'window':
        return
    setting = str(sc.get('setting', '')).lower()
    outdoor = any(w in setting for w in ('street', 'road', 'park', 'outside', 'city', 'bus', 'garden', 'yard'))
    surf = _fg_surface(outdoor, 'night' in setting)
    side = -1 if (si + len(setting)) % 2 else 1
    if sc.get('event') == 'drop':
        side = -1          # keep the corner where the object lands clear
    k = 1.0 + (z - 1.0) * 1.6                                             # grows faster than the set when zooming
    x = (W + 40 if side > 0 else -40) - sx_ * 1.8 + math.sin(gt * 0.5) * 6
    y = H + 150 - sy_ * 1.8
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(k * -side * 0.9, k * 0.9)
    ctx.set_source_surface(surf, -surf.get_width() * 0.5, -surf.get_height())
    ctx.paint()
    ctx.restore()


def frame(ctx, sc, si, t, gt, total, nsc):
    r = 185
    gy = 1720
    ctx.set_source_rgb(0.93, 0.90, 0.84)       # never leave the previous frame showing through
    ctx.paint()
    two = sc.get('other', 'none') in OTHERS and sc.get('other', 'none') != 'none'
    action = sc.get('action', 'idle')
    expr = sc.get('expression', 'happy')
    kind = sc.get('prop', 'none')
    held = kind if kind in HOLD_POSE and kind != 'food' else ('paper' if sc.get('sign') and kind == 'none' else None)
    lying = kind == 'bed' and (action == 'sleep' or expr == 'sleepy')
    drop = sc.get('event') == 'drop'
    du = t - drop_time(sc) if drop else -1.0          # time since the object started to fall
    drop_hand = drop and sc.get('_drop_from') == 'hand'
    if drop_hand:
        held = sc.get('event_obj') if du < 0 else None
        kind = 'none' if kind == 'food' else kind      # a plate in his hand, not on a table
    # staging: main and co-star at least 2.5 head radii apart (no overlapping heads, both fully in frame);
    # a door goes on the main character's right, so the pair shifts left to make room for it
    door = kind == 'door' or action == 'knock'
    sofa = kind == 'sofa' or action == 'sofa_sit'
    peek = kind == 'window' or action == 'peek'
    if two:   # fixed 2.45-radius gap between the pair; the camera then frames the group (see below)
        mx = W / 2 + r * 1.3
        ox = mx - r * (3.0 if action in ('walk', 'run', 'jump', 'dance', 'celebrate', 'fall') else 2.45)   # big moves need room
    else:
        mx, ox = (W * 0.40 if door else W / 2), W * 0.28
    # walking/running direction: towards the other character, else alternate per scene (+1 right, -1 left)
    # with a co-star: run away from them (they are on the left), walk up to them; alone: alternate per scene
    wdir = (1 if action == 'run' else -1) if two else (1 if si % 2 == 0 else -1)
    face_left = (two and action in ('point', 'sofa_sit')) or (action in ('walk', 'run') and wdir < 0)
    # hand-drawn set: actors stand at the set's own door / sofa / window, the camera pans to them
    st = sc.get('_set')
    A = st[1] if st else {}
    if st:
        if door and 'door' in A:
            mx = A['door'] - r * 1.65
        elif (sofa or action == 'hide') and 'sofa' in A:
            mx = A['sofa']
        elif peek and 'window' in A:
            mx = A['window']
        else:
            mx = A.get('stand', W / 2) + (r * 1.3 if two else 0)
        if two:
            ox = mx - r * (3.0 if action in ('walk', 'run', 'jump', 'dance', 'celebrate', 'fall') else 2.45)
            if action == 'walk':
                ox = mx - r * 6.0      # far enough to actually walk up to them
        if sofa and 'sofa' in A:
            face_left = True          # the set's sofa faces the TV on the left
    moving = action in ('walk', 'run')
    travel = pose(action, t, 0.0, expr)['scroll'] * r * wdir if moving else 0.0
    if two and action == 'walk' and st:          # stop one step short of the person he walks up to
        room = (mx - ox) - r * 2.6
        if -travel >= room:
            travel = -room
            action, moving = 'talk', False
            face_left = True
    if st:
        mx += travel      # the hero really travels through the set; people and furniture stay where they are
    elif two:
        ox -= travel      # old picture background scrolls past: whoever stands still goes with it
    env = sc['_env']
    fi = min(len(env) - 1, int(t * FPS))
    mouth = float(env[fi])
    vt = sc.get('_vis')
    vis = vt[min(len(vt) - 1, fi)] if vt else None
    appear = ease_back(clamp(t / 0.32)) if sc.get('_enter') else 1.0
    bed_x = A.get('bed', W * 0.62)
    feet_x = bed_x + r * 1.6
    line_y = gy - r * 0.95 - r * 0.30
    head = (feet_x - r * head_height('sleep'), line_y) if lying else (mx, gy - r * head_height(action))
    if peek:   # seen from inside: the window is on the back wall, he is outside looking in
        sill_y = gy - r * 1.75
        head = (mx, sill_y - r * 0.55)

    # camera
    z, focus, shake = camera(sc, t)
    if focus == 'other' and two:
        fx_, fy_ = ox, gy - r * 0.95 * head_height('idle')
    elif focus == 'face' and not (door or sofa or peek or action == 'hide' or drop):
        fx_, fy_ = head
    elif lying:
        fx_, fy_ = W / 2, gy - r * 1.3
    elif st and moving:   # follow the traveller; whoever stands still is left behind
        fx_, fy_ = mx, gy - r * 1.85
    else:   # frame everything that tells the story (both people, the door, the sofa, the window), never cut it
        ext = [(mx - r * 3.0, mx + r * 1.4) if action == 'fall' else
               (mx - r * (1.6 if action == 'run' else 1.15), mx + r * (1.6 if action == 'run' else 1.15))]
        if two:
            ext.append((ox - r * 1.1, ox + r * 1.1))
        if door:
            ext.append((mx + r * 0.4, mx + r * 2.85))
        if sofa:
            ext.append((mx - r * 1.05, mx + r * 1.4) if face_left else (mx - r * 1.4, mx + r * 1.05))
        if action == 'hide' or kind == 'sofa_front':
            ext.append((mx - r * 1.9, mx + r * 1.9))
        if peek:
            ext.append((mx - r * 2.15, mx + r * 2.15))
            z = min(z, 1.08)
        if drop:   # keep the floor where it lands in the picture
            sgn_ = -1 if face_left else 1
            ext.append((mx, mx + sgn_ * r * 3.4) if sgn_ > 0 else (mx - r * 3.4, mx))
            z = min(z, 1.15)
        lo, hi = min(e[0] for e in ext), max(e[1] for e in ext)
        z = min(z, W * 0.97 / (hi - lo))
        fx_, fy_ = (lo + hi) / 2, gy - r * 1.85
    k = clamp((z - 1.0) / 0.6)
    ay = fy_ + (1000 - fy_) * k
    ax = fx_ + (W / 2 - fx_) * k
    staged = door or sofa or peek or action == 'hide' or drop
    if focus != 'other' and (two or staged) and not (focus == 'face' and not staged):
        ax = W / 2                                  # the framed group sits in the middle of the picture
    if st:
        ax = W / 2                                  # sets are wider than the screen: always aim the camera at the action
    sx_ = math.sin(gt * 57) * 22 * shake + math.sin(gt * 0.71) * 7 + math.sin(gt * 1.37) * 4   # + handheld sway
    sy_ = math.cos(gt * 49) * 22 * shake + math.sin(gt * 0.53 + 1) * 6 + math.sin(gt * 1.91) * 3
    ctx.save()
    ctx.translate(ax + sx_, ay + sy_)
    ctx.rotate(math.sin(gt * 0.6) * 0.004)
    ctx.scale(z, z)
    ctx.translate(-fx_, -fy_)

    # background (parallax: it zooms less than the characters; scrolls when walking/running)
    if st:
        pat = cairo.SurfacePattern(st[0])
        pat.set_extend(cairo.EXTEND_REFLECT)
        pat.set_matrix(cairo.Matrix(x0=W, y0=0))
        ctx.rectangle(fx_ - W * 2, -H, W * 4, H * 3)
        ctx.set_source(pat)
        ctx.fill()
    ctx.save()
    pz = (1 + (z - 1) * 0.5) / z
    ctx.translate(fx_, fy_)
    ctx.scale(pz, pz)
    ctx.translate(-fx_ - sx_ * 0.4, -fy_ - sy_ * 0.4)
    bg = sc.get('_bg')
    scroll = travel
    pat = cairo.SurfacePattern(bg) if bg is not None else None
    if pat is not None:
        pat.set_extend(cairo.EXTEND_REFLECT)
    m = cairo.Matrix()
    if bg is not None:
        m.scale(bg.get_width() / (W * 1.02), bg.get_height() / (H * 1.02))
    btx, bty = scroll + W * 0.01 + math.sin(gt * 0.3) * 8, H * 0.01
    m.translate(btx, bty)
    if pat is not None and not st:
        pat.set_matrix(m)
        ctx.rectangle(-W, -H, W * 3, H * 3)
        ctx.set_source(pat)
        ctx.fill()
        mains = [(mx, r)] + ([(ox, r * 0.95)] if two else [])
        draw_extras(ctx, sc, gt, btx, bty, mains, action in ('walk', 'run'))
    ctx.restore()
    if not any(w in str(sc.get('setting', '')).lower() for w in ('street', 'road', 'park', 'outside', 'city', 'bus')):
        for i in range(26):  # dust motes floating in the room light
            px = (i * 263 + gt * (12 + i % 5 * 4)) % (W + 200) - 100 + (fx_ - W / 2 if st else 0)
            py = (i * 151 + math.sin(gt * 0.6 + i) * 40 - gt * 8) % (H * 0.75)
            ctx.arc(px, py, 2.5 + i % 4, 0, 2 * math.pi)
            ctx.set_source_rgba(1, 0.98, 0.9, 0.28 + 0.15 * math.sin(gt * 2 + i))
            ctx.fill()
    if action == 'run':
        fx_layer(ctx, 'speed', mx, head[1], r, t, False)
    fx = sc.get('fx', 'none')
    fx_layer(ctx, fx, head[0], head[1], r, t, False)

    # furniture behind the characters
    if kind == 'clock':
        furniture(ctx, 'wallclock', mx + (r * 1.75 if not two else -r * 3.4), gy - r * 3.05, r, gt)
    if kind == 'alarm':
        nx = W * 0.12 if lying else (mx + r * 1.45 if not two else mx + r * 1.4)
        top = furniture(ctx, 'nightstand', nx, gy, r, gt)['top']
        prop(ctx, 'alarm', nx, top - r * 0.42, r * 0.42, gt)
    if kind == 'bed' or A.get('slug') == 'bedroom':
        furniture(ctx, 'bed', bed_x, gy, r, gt)
    knock_k = pose('knock', t, 0, expr)['knock'] if action == 'knock' else 0.0
    if st:   # the set's live furniture: its door (shudders when knocked) and its sofa (faces the TV)
        if 'door' in A and (A.get('slug') != 'street' or door):
            furniture(ctx, 'door', A['door'], A.get('door_y', gy), r, gt, night=knock_k)
        if 'sofa' in A and action != 'hide':
            ctx.save()
            ctx.translate(A['sofa'] * 2, 0)
            ctx.scale(-1, 1)
            furniture(ctx, 'sofa_side', A['sofa'], gy, r, gt)
            ctx.restore()
    elif door:
        furniture(ctx, 'door', mx + r * 1.65, gy, r, gt, night=knock_k)
    if sofa and not st:
        ctx.save()
        if face_left:
            ctx.translate(mx * 2, 0)
            ctx.scale(-1, 1)
        furniture(ctx, 'sofa_side', mx, gy, r, gt)
        ctx.restore()

    # ground shadows
    shadows = [] if lying else [(mx, True), (ox, two)]
    for x_, on in shadows:
        if on:
            g = cairo.RadialGradient(x_, gy + 6, 0, x_, gy + 6, r * 0.85)
            g.add_color_stop_rgba(0, 0, 0, 0.08, 0.32)
            g.add_color_stop_rgba(1, 0, 0, 0.08, 0)
            ctx.save()
            ctx.translate(x_, gy + 6)
            ctx.scale(1, 0.2)
            ctx.translate(-x_, -(gy + 6))
            ctx.arc(x_, gy + 6, r * 0.85, 0, 2 * math.pi)
            ctx.set_source(g)
            ctx.fill()
            ctx.restore()
    if two:
        oe = sc.get('other_expression', 'smug')
        oact = {'angry': 'cross', 'smug': 'hips', 'confused': 'headshake', 'sad': 'headshake', 'cry': 'headshake',
                'happy': 'cheer' if expr in ('happy', 'love') else 'idle', 'love': 'cheer'}.get(oe, 'idle')
        character(ctx, ox, gy, r * 0.95, sc['other'], oe, 0.0, t + 1.3, oact,
                  appear=ease_back(clamp((t - 0.12) / 0.32)) if sc.get('_enter') else 1.0)

    if lying:
        # pillow, the sleeper (rotated: head on the pillow), then the blanket over the body
        ellipse(ctx, head[0] - r * 0.15, line_y + r * 0.35, r * 0.95, r * 0.32)
        shaded_fill(ctx, (1, 1, 1), r * 0.06, head[0] - r * 0.15, line_y + r * 0.35, r * 0.95, r * 0.32)
        ctx.save()
        ctx.translate(feet_x, line_y)
        ctx.rotate(-math.pi / 2)
        character(ctx, 0, 0, r, 'me', expr, mouth, t, 'sleep', vis=vis, sc=sc)
        ctx.restore()
        bx0, bx1 = feet_x - r * 1.78, feet_x + r * 0.40
        breathe = math.sin(t * 1.4) * r * 0.03
        ctx.move_to(bx0, line_y - r * 0.55 - breathe)
        ctx.curve_to(bx0 + r * 0.6, line_y - r * 0.75 - breathe, bx1 - r * 0.4, line_y - r * 0.62, bx1, line_y - r * 0.5)
        ctx.line_to(bx1 + r * 0.1, gy - r * 0.95 + r * 0.25)
        ctx.line_to(bx0 - r * 0.05, gy - r * 0.95 + r * 0.25)
        ctx.close_path()
        shaded_fill(ctx, (0.45, 0.60, 0.95), r * 0.06, (bx0 + bx1) / 2, line_y - r * 0.2, (bx1 - bx0) / 2, r * 0.5)
        ctx.move_to(bx0 + r * 0.15, line_y - r * 0.45 - breathe)
        ctx.line_to(bx0 + r * 0.15, gy - r * 0.95 + r * 0.2)
        ctx.set_source_rgba(1, 1, 1, 0.6)
        ctx.set_line_width(r * 0.08)
        ctx.stroke()
    else:
        z_crash = sc['_shots'] and sc['_shots'][0][2] == 'crash' and t < 0.3
        if action in ('run', 'jump', 'fall', 'dance', 'celebrate') or z_crash:
            for k_, a_ in ((3, 0.12), (1.5, 0.22)):
                ctx.push_group()
                character(ctx, mx, gy, r, 'me', expr, mouth, t - k_ / FPS * (2 if action == 'run' else 1), action,
                          flip=face_left, appear=appear, sc=sc, held=held, vis=vis)
                ctx.pop_group_to_source()
                ctx.paint_with_alpha(a_)
        if peek:
            r2 = r * 0.9
            window_peek(ctx, lambda c: character(c, mx, sill_y + r2 * 1.66, r2, 'me', expr, mouth, t, 'peek', vis=vis, sc=sc),
                        mx, sill_y, r, gt, night='night' in str(sc.get('setting', '')).lower())
        else:
            character(ctx, mx, gy, r, 'me', expr, mouth, t, action, flip=face_left, appear=appear,
                      sc=sc, held=held, vis=vis)
        if action == 'knock' and knock_k > 0.8:            # impact marks where the knuckles hit
            ctx.set_source_rgb(*NAVY)
            ctx.set_line_width(r * 0.045)
            x0, y0 = mx + r * 1.05, gy - r * 1.95
            for a_ in (-0.5, 0.0, 0.5):
                ctx.move_to(x0 + math.cos(a_) * r * 0.16, y0 + math.sin(a_) * r * 0.16)
                ctx.line_to(x0 + math.cos(a_) * r * 0.34, y0 + math.sin(a_) * r * 0.34)
            ctx.stroke()
        if action == 'hide' or kind == 'sofa_front':
            furniture(ctx, 'sofa_front', mx, gy, r, gt)

    # furniture in front
    if kind == 'laptop':
        top = furniture(ctx, 'desk', mx, gy, r, gt)['top']
        side_laptop(ctx, mx + r * 0.95 * (-1 if two else 1), top, r, gt)
    elif kind == 'food' and action == 'sofa_sit':
        sx = mx + r * (-1.35 if face_left else 1.35)
        top = furniture(ctx, 'nightstand', sx, gy, r, gt)['top']
        plate(ctx, sx, top, r * 0.8, gt)
    elif kind == 'food':   # big moves (falling, jumping, running) happen beside the table, not through it
        tx = mx + (r * 2.1 if action in BIG else 0.0)
        top = furniture(ctx, 'table', tx, gy, r, gt)['top']
        side = -1 if two else 1
        if drop and du >= 0:   # the plate slides off the table edge and falls to the floor
            drop_anim(ctx, 'food', tx + r * 0.75 * side, top, gy, r, du, side, gt, table=True)
        else:
            plate(ctx, tx + r * 0.75 * side, top, r, gt)
    if drop_hand and du >= 0:  # it slips out of his hand
        obj = sc.get('event_obj', 'phone')
        hx, hy = HOLD_POSE.get(obj, (0.7, -0.5))
        sgn = -1 if face_left else 1
        neck = -r * (LEG + 0.62)
        drop_anim(ctx, obj, mx + sgn * (hx * r * 0.72 + r * 0.05), gy + neck + r * 0.14 + (hy + 0.45) * r * 0.72 - r * 0.18,
                  gy, r, du, sgn, gt)

    fx_layer(ctx, fx, head[0], head[1], r, t, True)
    if action == 'fall' and t > 0.62:
        for i in range(5):
            ang = gt * 3 + i * 1.25
            star(ctx, mx + math.cos(ang) * r * 0.9, head[1] + r * 1.2 + math.sin(ang) * r * 0.3, r * 0.12, YELLOW)
    ctx.restore()
    foreground(ctx, sc, si, gt, z, sx_, sy_)

    # colour grade: warm wash + vignette
    ctx.set_source_rgba(1.0, 0.86, 0.62, 0.06)
    ctx.paint()
    vg = cairo.RadialGradient(W / 2, H * 0.52, H * 0.35, W / 2, H * 0.52, H * 0.78)
    vg.add_color_stop_rgba(0, 0, 0, 0.05, 0)
    vg.add_color_stop_rgba(1, 0, 0, 0.05, 0.38)
    ctx.set_source(vg)
    ctx.paint()

    # flash on the very first shot
    if sc.get('_enter') and si == 0 and t < 0.12:
        ctx.set_source_rgba(1, 1, 1, 0.7 * (1 - t / 0.12))
        ctx.paint()

    # UI (not affected by camera)
    caption_block(ctx, sc.get('caption', ''), 330, 100, W - 120, clamp(t / 0.3))  # hook text, every scene
    # word captions never sit on a face: above the head when there is room under the hook text, else on the chest
    def to_screen(y_):
        return ay + sy_ + (y_ - fy_) * z
    top = to_screen(head[1] - r * 1.15)
    if two:
        top = min(top, to_screen(gy - r * 0.95 * (head_height('idle') + 1.15)))
    chin = to_screen(head[1] + r * 1.0)
    cap_y = top - 70 if top - 70 > 530 else min(max(chin + 110, 530), H * 0.80)
    word_caption(ctx, t, sc, cap_y)
    text_outline(ctx, 'BIG HEAD LIFE', W / 2, 110, 34, YELLOW, NAVY)
    p = clamp(gt / max(total, 0.1))
    ctx.rectangle(0, 0, W, 10)
    ctx.set_source_rgba(1, 1, 1, 0.3)
    ctx.fill()
    ctx.rectangle(0, 0, W * p, 10)
    ctx.set_source_rgb(*YELLOW)
    ctx.fill()

    # whip-pan into a new location (motion-blurred slide)
    if sc.get('_enter') and si > 0 and t < 0.2:
        k = (1 - t / 0.2) ** 2
        tgt = ctx.get_target()
        tgt.flush()
        snap = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        c2 = cairo.Context(snap)
        c2.set_source_surface(tgt, 0, 0)
        c2.paint()
        off = k * W * 0.55
        ctx.set_source_rgb(*NAVY)
        ctx.paint()
        for j, a_ in ((0, 1.0), (1, 0.35), (2, 0.25), (3, 0.18), (4, 0.12)):
            ctx.set_source_surface(snap, off + j * k * 55, 0)
            ctx.paint_with_alpha(a_)


def prepare(scenes, topic=''):
    """Normalise fields and mark scene entrances (camera shots are made once durations are known)."""
    prev = None
    for si, sc in enumerate(scenes):
        for key, allowed, default in (('expression', EXPRESSIONS, 'happy'), ('prop', PROPS, 'none'),
                                      ('action', ACTIONS, 'idle'), ('other', OTHERS, 'none'), ('fx', FXS, 'none'),
                                      ('other_expression', EXPRESSIONS, 'smug')):
            v = str(sc.get(key, default) or default).lower().strip()
            sc[key] = v if v in allowed else default
        setting = str(sc.get('setting', '')).lower().strip()
        sc['_enter'] = si == 0 or setting != prev
        if topic:
            sc.setdefault('_topic', topic)
        prev = setting
        direct(sc)


DROP_OBJ = {
    'bag': ('groceries', 'grocery', 'shopping bags?', 'bags?', 'eggs?', 'carton'),
    'food': ('food', 'pizza', 'plate', 'sandwich', 'toast', 'burger', 'fries', 'snack', 'cookie', 'cake', 'ice cream',
             'noodles', 'dinner', 'lunch', 'breakfast', 'meal', 'donut', 'taco', 'chips', 'slice', 'bread', 'egg'),
    'phone': ('phone', 'smartphone', 'iphone'),
    'coffee': ('coffee', 'cup', 'mug', 'drink', 'tea', 'latte', 'juice', 'soda'),
    'money': ('money', 'cash', 'coins?', 'wallet', 'bills?'),
}
FALL_VERBS = ('fell', 'falls', 'fall', 'falling', 'dropped', 'drops', 'drop', 'dropping', 'slipped', 'slips', 'slip',
              'spilled', 'spills', 'spill', 'landed', 'lands', 'hit the floor', 'hits the floor', 'tumbled', 'splat',
              'flipped', 'face down', 'on the floor', 'on the ground')
SELF_FALL = ('i fell', 'i fall', 'i slipped', 'i slip', 'i tripped', 'i trip', 'fell on my', 'i hit the floor', 'i crashed',
             'i tumbled', 'landed on my (face|back|butt)', 'i went down', 'i faceplanted')


def drop_time(sc):
    """When the object starts to fall: just before the word that says so is spoken."""
    if '_td' in sc:
        return sc['_td']
    for w, a, b in sc.get('_wt') or []:
        if re.sub(r'[^a-z]', '', w.lower()) in ('fell', 'falls', 'fall', 'dropped', 'drops', 'drop', 'slipped', 'slips',
                                                  'slip', 'spilled', 'spills', 'spill', 'landed', 'lands', 'tumbled', 'flipped'):
            sc['_td'] = max(0.25, a - 0.15)
            return sc['_td']
    return max(0.4, sc.get('_dur', 3.0) * 0.35)


def drop_anim(ctx, obj, x0, y0, floor_y, r, u, dirx, gt, table=False):
    """The object slides/slips, falls with gravity and spin, and lands: food splats, a phone bounces face down
    and cracks, coffee spills into a puddle, money flutters down."""
    lw = r * 0.06
    slide = 0.22 if table else 0.0
    if u < slide:
        x = x0 + dirx * r * 1.0 * (u / slide) ** 2 if slide else x0
        ang = dirx * 0.2 * (u / slide) if slide else 0
        y = y0
    else:
        tau = u - slide
        g = r * (5.0 if obj == 'money' else 17.0)
        x = x0 + dirx * (r * 1.0 if table else 0) + dirx * r * 0.9 * tau + (math.sin(tau * 9) * r * 0.35 if obj == 'money' else 0)
        y = y0 + 0.5 * g * tau * tau
        ang = dirx * tau * (3.0 if obj == 'money' else 8.0)
    land = floor_y - r * 0.08
    if y < land:
        ctx.save()
        ctx.translate(x, y)
        ctx.rotate(ang)
        if obj == 'food':
            plate(ctx, 0, r * 0.12, r * 0.8, gt)
        elif obj == 'bag':
            prop(ctx, 'bag', 0, -r * 0.55, r * 0.42, gt)
        else:
            prop(ctx, obj, 0, 0, r * (0.32 if obj == 'phone' else 0.42), gt)
        ctx.restore()
        return
    # landed: how long ago, and where
    tau_land = math.sqrt(2 * max(land - y0, 1) / (r * (5.0 if obj == 'money' else 17.0)))
    since = u - slide - tau_land
    lx = x0 + dirx * (r * 1.0 if table else 0) + dirx * r * 0.9 * tau_land
    k = clamp(since / 0.18)
    if obj == 'food':
        ctx.save()
        ctx.translate(lx, land)
        ctx.scale(1.0 + 0.5 * k, 1.0)
        ellipse(ctx, 0, r * 0.02, r * 0.55, r * 0.12)                       # the splat
        fill_stroke(ctx, (0.95, 0.62, 0.25), lw)
        ctx.restore()
        for i in range(6):                                                   # bits flying out
            a_ = -math.pi * (0.1 + 0.8 * i / 5)
            d = r * (0.5 + 0.5 * k) * (0.7 + 0.3 * (i % 2))
            ellipse(ctx, lx + math.cos(a_) * d, land + math.sin(a_) * d * 0.35, r * 0.08, r * 0.06)
            fill_stroke(ctx, (0.92, 0.55, 0.22), lw * 0.5)
        ctx.save()                                                           # plate upside down beside it
        ctx.translate(lx + dirx * r * 0.7, land - r * 0.05)
        ctx.rotate(dirx * 0.15)
        ellipse(ctx, 0, 0, r * 0.5, r * 0.1)
        fill_stroke(ctx, (1, 1, 1), lw)
        ctx.restore()
    elif obj == 'phone':
        hop = max(0.0, math.sin(clamp(since / 0.25) * math.pi)) * r * 0.25 * (since < 0.25)
        rr(ctx, lx - r * 0.35, land - r * 0.08 - hop, r * 0.7, r * 0.1, r * 0.03)
        fill_stroke(ctx, NAVY, lw * 0.6)
        if since > 0.25:
            ctx.set_source_rgb(*NAVY)
            ctx.set_line_width(lw * 0.5)
            for a_ in (-2.6, -2.0, -1.2, -0.6):
                ctx.move_to(lx, land - r * 0.12)
                ctx.line_to(lx + math.cos(a_) * r * 0.3, land - r * 0.12 + math.sin(a_) * r * 0.3)
            ctx.stroke()
    elif obj == 'coffee':
        ctx.save()
        ctx.translate(lx + dirx * r * 0.5 * k, land)
        ctx.scale(0.3 + 1.2 * k, 1.0)
        ellipse(ctx, 0, r * 0.03, r * 0.6, r * 0.1)                         # puddle grows
        fill_stroke(ctx, (0.45, 0.28, 0.18), lw * 0.6)
        ctx.restore()
        ctx.save()
        ctx.translate(lx, land - r * 0.18)
        ctx.rotate(dirx * math.pi / 2)
        prop(ctx, 'coffee', 0, 0, r * 0.42, gt)
        ctx.restore()
    elif obj == 'bag':
        ctx.save()
        ctx.translate(lx, land - r * 0.25)
        ctx.rotate(dirx * 1.35)
        prop(ctx, 'bag', 0, -r * 0.55, r * 0.42, gt)
        ctx.restore()
        for i in range(4):                                                   # cracked eggs rolling out
            ex = lx + dirx * r * (0.6 + 0.35 * i) * (0.4 + 0.6 * k)
            ellipse(ctx, ex, land - r * 0.02, r * 0.2, r * 0.06)
            fill_stroke(ctx, (1.0, 1.0, 0.96), lw * 0.5)
            ellipse(ctx, ex, land - r * 0.04, r * 0.08, r * 0.05)
            fill_stroke(ctx, (1.0, 0.80, 0.15), lw * 0.4)
    else:
        for i in range(3):
            rr(ctx, lx - r * 0.5 + i * r * 0.4, land - r * 0.05 - i * r * 0.02, r * 0.45, r * 0.08, r * 0.02)
            fill_stroke(ctx, (0.55, 0.80, 0.50), lw * 0.5)
    if 0 < since < 0.3:                                                      # impact lines
        ctx.set_source_rgb(*NAVY)
        ctx.set_line_width(lw * 0.7)
        for a_ in (-2.5, -1.57, -0.64):
            ctx.move_to(lx + math.cos(a_) * r * 0.55, land + math.sin(a_) * r * 0.45)
            ctx.line_to(lx + math.cos(a_) * r * 0.85, land + math.sin(a_) * r * 0.7)
        ctx.stroke()


SEATS = {'office', 'meeting', 'class', 'cafe'}          # places with a chair to sit on (office-style chair)
TABLES = {'kitchen', 'restaurant', 'cafe'}             # places where sitting means sitting at a table with food
DOORS = {'living', 'bedroom', 'kitchen', 'street', 'cafe', 'restaurant', 'bath', 'office'}
BIG = ('jump', 'fall', 'run', 'facepalm', 'celebrate', 'dance', 'shiver', 'sleep')


def _has(text, words):
    return any(re.search(r'\b' + w + r'\b', text) for w in words)


def direct(sc):
    """Stage director: turn what the narration says into an action the set can actually show, so the picture
    matches the words (sitting on the sofa at home, knocking on the real door, peeking through the window...).
    Big reactions written by the script (jump, fall, run...) are never overridden."""
    if sc.get('_directed'):
        return
    sc['_directed'] = True
    text = (str(sc.get('say', '')) + ' ' + str(sc.get('caption', ''))).lower()
    slug, _ = location_of(str(sc.get('setting', '')))
    act, prop_ = sc.get('action', 'idle'), sc.get('prop', 'none')
    # an OBJECT falls (the food, the phone, the coffee): the object drops, he only reacts - he does not fall himself
    obj = next((o for o, words in DROP_OBJ.items() if _has(text, words)), None)
    if sc.get('event') == 'drop' or (obj and _has(text, FALL_VERBS) and not _has(text, SELF_FALL)):
        obj = obj or (sc.get('event_obj') if sc.get('event_obj') in DROP_OBJ else (prop_ if prop_ in DROP_OBJ else 'food'))
        sc['event'], sc['event_obj'] = 'drop', obj
        from_hand = obj in ('phone', 'coffee', 'money', 'bag') or _has(text, ('hand', 'hands', 'holding', 'carrying', 'carried', 'grip', 'fingers'))
        sc['_drop_from'] = 'hand' if from_hand else 'table'
        if sc.get('fx') == 'impact':
            sc['fx'] = 'none'      # the splat on the floor is the impact; a burst would hide it
        sc['prop'] = obj if from_hand else 'food'
        if act not in ('facepalm', 'shrug', 'point') or act == 'fall':
            sc['action'] = 'reach'
        return
    topic = str(sc.get('_topic', '')).lower()
    carrying = act in ('walk', 'run', 'shiver', 'jump') and _has(topic, DROP_OBJ['bag'])
    if (obj == 'bag' or carrying) and prop_ in ('none', 'door') and act not in ('sleep', 'type', 'sit', 'sofa_sit'):
        sc['prop'] = 'bag'          # carrying the shopping: show the bag in his hand
    if act in BIG:
        return
    if _has(text, ('hide', 'hid', 'hiding', 'duck', 'ducked', 'pretend(ed)? i was(n.t)? home')) and slug in ('living', 'bedroom', 'office', 'kitchen'):
        sc['action'], sc['prop'] = 'hide', 'none'
        return
    if _has(text, ('knock', 'knocked', 'knocking', 'doorbell', 'rang the bell', 'ring the bell')) and slug in DOORS:
        sc['action'], sc['prop'] = 'knock', 'door'
        return
    if _has(text, ('peek', 'peeked', 'peeking', 'window', 'look(ed)? outside', 'stared outside', 'spy', 'spied')) \
            and slug in ('living', 'bedroom', 'kitchen', 'office', 'cafe') and act in ('idle', 'talk', 'point', 'shrug', 'sit'):
        sc['action'], sc['prop'] = 'peek', 'window'
        return
    looking = ('text(ed)?', 'texts', 'message[sd]?', 'notification', 'app', 'scroll(ed|ing)?', 'tracking', 'group chat',
               'checked', 'check', 'refresh(ed)?', 'screen', 'social media', 'posted', 'online', 'feed', 'email',
               'delivery', 'order(ed)?', 'package', 'said', 'says', 'read', 'reads', 'photo', 'video')
    calling = ('call', 'called', 'calling', 'rang', 'ringing', 'answer(ed)?', 'voicemail', 'on the phone', 'hung up')
    if act in ('idle', 'talk', 'sit', 'point', 'shrug') and (prop_ == 'phone' or _has(text, ('phone',))):
        new = 'phone_call' if _has(text, calling) else ('phone_look' if _has(text, looking) else None)
        if new:
            if slug == 'living' and act == 'sit' and new == 'phone_look':
                sc['action'], sc['prop'] = 'sofa_sit', 'phone'      # on the sofa, scrolling
            else:
                sc['action'], sc['prop'] = new, 'none'
            return
    if _has(text, ('door', 'front door', 'doorstep', 'delivery (guy|man|driver)', 'at the door')) and slug in DOORS \
            and act in ('idle', 'talk', 'point', 'shrug', 'sit'):
        sc['prop'] = 'door'
        if act == 'sit':
            sc['action'] = 'idle'
        return
    if act == 'sit':
        if slug == 'living' or _has(text, ('sofa', 'couch')):
            sc['action'] = 'sofa_sit'
        elif slug in TABLES and prop_ in ('none', 'food', 'coffee'):
            sc['prop'] = 'food' if prop_ == 'none' else prop_
        elif slug not in SEATS and prop_ not in ('laptop', 'food'):
            sc['action'] = 'talk'           # no chair here (street, park, bedroom, store...): stand instead
    if act == 'type' and prop_ != 'laptop':
        sc['prop'] = 'laptop'


# ---------------------------------------------------------------- sound effects
def _env(n, attack=0.005, decay=8.0):
    t = np.arange(n) / SR
    return np.minimum(1, t / max(attack, 1e-4)) * np.exp(-t * decay)


def sfx(kind):
    rng = np.random.default_rng(len(kind))
    if kind == 'whoosh':
        n = int(SR * 0.35)
        noise = rng.standard_normal(n)
        t = np.arange(n) / SR
        sweep = np.sin(np.cumsum(2 * np.pi * (300 + 2500 * t / t[-1]) / SR))
        out = noise * (0.5 + 0.5 * sweep) * np.sin(np.pi * t / t[-1]) ** 2 * 0.22
    elif kind == 'boing':
        n = int(SR * 0.4)
        t = np.arange(n) / SR
        f = 180 + 420 * np.exp(-t * 6) * (1 + 0.3 * np.sin(2 * np.pi * 14 * t))
        out = np.sin(np.cumsum(2 * np.pi * f / SR)) * _env(n, 0.003, 6) * 0.35
    elif kind == 'thud':
        n = int(SR * 0.35)
        t = np.arange(n) / SR
        out = (np.sin(2 * np.pi * (70 - 40 * t) * t) + 0.3 * rng.standard_normal(n) * np.exp(-t * 40)) * _env(n, 0.002, 10) * 0.6
    elif kind == 'ding':
        n = int(SR * 0.8)
        t = np.arange(n) / SR
        out = (np.sin(2 * np.pi * 1318 * t) + 0.5 * np.sin(2 * np.pi * 2637 * t)) * _env(n, 0.002, 5) * 0.22
    elif kind == 'sting':  # dramatic "dun dun"
        n = int(SR * 0.9)
        t = np.arange(n) / SR
        out = np.zeros(n)
        for st, f in ((0.0, 110), (0.32, 98)):
            i0 = int(st * SR)
            tt = t[:n - i0]
            out[i0:] += (np.sin(2 * np.pi * f * tt) + 0.6 * np.sign(np.sin(2 * np.pi * f * 2 * tt)) * 0.3) * np.exp(-tt * 4) * 0.35
    else:  # pop
        n = int(SR * 0.12)
        t = np.arange(n) / SR
        out = np.sin(2 * np.pi * (600 + 2200 * t) * t) * np.exp(-t * 35) * 0.35
    return out.astype(np.float32)


def sfx_events(sc):
    ev = [(0.0, 'whoosh' if sc.get('_enter') else 'pop')]
    if sc['expression'] in ('shock', 'panic') or sc['action'] == 'fall':
        ev.append((0.05, 'sting'))
    if sc['action'] == 'fall':
        ev.append((0.55, 'thud'))
    if sc.get('event') == 'drop':                      # the gasp as it slips, the splat when it lands
        td = drop_time(sc)
        ev.append((td, 'sting'))
        ev.append((td + (0.55 if sc.get('_drop_from') == 'table' else 0.35), 'thud'))
    if sc['action'] == 'jump':
        t = 0.0
        while t < sc['_dur'] - 0.3:
            ev.append((t + 0.02, 'boing'))
            t += 0.8
    if sc['fx'] in ('sparkle', 'idea', 'hearts', 'stars'):
        ev.append((0.25, 'ding'))
    return ev


def still(cfg, scene_index, t, path, tts=None):
    """Render one frame for previews/tests (no Kokoro needed when tts is given)."""
    prepare(cfg['scenes'], str(cfg.get('title', '')))
    sc = cfg['scenes'][scene_index]
    sc.setdefault('_dur', 3.0)
    sc['_shots'] = shots(sc, scene_index)
    sc.setdefault('_env', np.full(int(sc['_dur'] * FPS) + 1, 0.6))
    sc.setdefault('_wt', word_times(sc.get('say', ''), 0.25, sc['_dur'] - 0.3))
    sc.setdefault('_groups', word_groups(sc['_wt']))
    sc.setdefault('_vis', viseme_track(sc['_wt'], sc['_env'], len(sc['_env'])))
    plan_gestures(sc)
    if '_set' not in sc and '_bg' not in sc:
        import sets
        slug, night = location_of(str(sc.get('setting', 'room')))
        built = sets.build(slug, night, W, H, 1720, 185)
        if built:
            sc['_set'] = built
    if '_set' not in sc and '_bg' not in sc:
        p = path + '.bg.png'
        name = library_bg(str(sc.get('setting', 'room')), p)
        if name:
            sc['_bgname'] = name
        else:
            flat_bg(p, str(sc.get('setting', 'room')), scene_index)
        sc['_bg'] = cairo.ImageSurface.create_from_png(p)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    frame(cairo.Context(surf), sc, scene_index, t, t, sc['_dur'] * len(cfg['scenes']), len(cfg['scenes']))
    surf.write_to_png(path)


if __name__ == '__main__':
    import sys
    cfg = json.load(open(sys.argv[1]))
    build(cfg, sys.argv[2] if len(sys.argv) > 2 else 'out')
