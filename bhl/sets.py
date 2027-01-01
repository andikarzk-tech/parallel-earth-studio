"""Hand-drawn 2D sets for Big Head Life, in the same flat cut-out style and at the same scale as the characters.

A set is a wide strip of world (three screens wide, x from -W to 2W) drawn once per scene into a surface. Besides the
picture it returns anchors: where the things the story can use stand (door, sofa, window, bed, table, desk, a clear
spot to talk), so the actors are placed next to them and the camera pans to them. Things the actors touch and that
move (the door being knocked, the sofa being sat on) are drawn live by the engine at those anchors; the set leaves
their place free.

All sizes are in head radii r (the actor's head), the floor line the actors stand on is gy."""
import math
import cairocffi as cairo
import engine as E

OUTDOOR = ('street',)


def box(ctx, x, y, w, h, col, r, rad=0.06, lwk=1.0):
    E.rr(ctx, x, y, w, h, r * rad)
    E.shaded_fill(ctx, col, r * 0.06 * lwk, x + w / 2, y + h / 2, w / 2, h / 2)


def line(ctx, pts, col, w):
    ctx.move_to(*pts[0])
    for p in pts[1:]:
        ctx.line_to(*p)
    ctx.set_source_rgb(*col)
    ctx.set_line_width(w)
    ctx.stroke()


# ---------------------------------------------------------------- shared pieces
def wall_and_floor(ctx, x0, x1, wall_y, H, r, wall, floor, night, planks=True, tiles=False):
    g = cairo.LinearGradient(0, 0, 0, wall_y)
    g.add_color_stop_rgb(0, *E.shade(wall, 0.93))
    g.add_color_stop_rgb(1, *wall)
    ctx.rectangle(x0, 0, x1 - x0, wall_y)
    ctx.set_source(g)
    ctx.fill()
    # faint wallpaper stripes
    ctx.set_source_rgba(1, 1, 1, 0.07)
    x = x0
    while x < x1:
        ctx.rectangle(x, 0, r * 0.18, wall_y)
        ctx.fill()
        x += r * 0.55
    ctx.rectangle(x0, wall_y, x1 - x0, H - wall_y)
    ctx.set_source_rgb(*floor)
    ctx.fill()
    if planks:
        ctx.set_source_rgba(*E.shade(floor, 0.8), 1)
        ctx.set_line_width(r * 0.025)
        rows = 6
        for i in range(1, rows):
            y = wall_y + (H - wall_y) * (i / rows) ** 1.25
            ctx.move_to(x0, y)
            ctx.line_to(x1, y)
        ctx.stroke()
        k = 0
        for i in range(rows):
            ya = wall_y + (H - wall_y) * (i / rows) ** 1.25
            yb = wall_y + (H - wall_y) * ((i + 1) / rows) ** 1.25
            x = x0 + (k % 2) * r * 0.9
            while x < x1:
                ctx.move_to(x, ya)
                ctx.line_to(x, yb)
                x += r * 1.8
            k += 1
        ctx.stroke()
    if tiles:
        ctx.set_source_rgba(*E.shade(floor, 0.82), 1)
        ctx.set_line_width(r * 0.025)
        for i in range(1, 5):
            y = wall_y + (H - wall_y) * (i / 5) ** 1.2
            ctx.move_to(x0, y)
            ctx.line_to(x1, y)
        x = x0
        while x < x1:
            ctx.move_to(x, wall_y)
            ctx.line_to(x + (x - (x0 + x1) / 2) * 0.25, H)
            x += r * 1.1
        ctx.stroke()
    box(ctx, x0 - r, wall_y - r * 0.16, x1 - x0 + 2 * r, r * 0.2, (0.97, 0.96, 0.93), r, 0.02, 0.7)   # skirting board
    # soft contact shade where wall meets floor
    g = cairo.LinearGradient(0, wall_y, 0, wall_y + r * 0.5)
    g.add_color_stop_rgba(0, 0, 0, 0.05, 0.18)
    g.add_color_stop_rgba(1, 0, 0, 0.05, 0)
    ctx.rectangle(x0, wall_y, x1 - x0, r * 0.5)
    ctx.set_source(g)
    ctx.fill()


def window(ctx, x, y, w, h, r, night, curtains=True, view='garden'):
    """Wall window; x,y = top-left of the glass."""
    box(ctx, x - r * 0.14, y - r * 0.14, w + r * 0.28, h + r * 0.28, (0.97, 0.97, 0.95), r, 0.05)
    ctx.save()
    ctx.rectangle(x, y, w, h)
    ctx.clip()
    g = cairo.LinearGradient(0, y, 0, y + h)
    if night:
        g.add_color_stop_rgb(0, 0.10, 0.13, 0.30)
        g.add_color_stop_rgb(1, 0.22, 0.22, 0.42)
    else:
        g.add_color_stop_rgb(0, 0.52, 0.76, 0.96)
        g.add_color_stop_rgb(1, 0.84, 0.93, 0.99)
    ctx.set_source(g)
    ctx.paint()
    if night:
        ctx.set_source_rgb(0.98, 0.96, 0.80)
        E.ellipse(ctx, x + w * 0.72, y + h * 0.25, r * 0.22, r * 0.22)
        ctx.fill()
        for i in range(9):
            ctx.arc(x + (i * 0.37 % 1) * w, y + ((i * 0.61) % 0.6) * h, r * 0.025, 0, 6.3)
            ctx.fill()
    else:
        ctx.set_source_rgba(1, 1, 1, 0.9)
        for cx_, cy_ in ((0.25, 0.25), (0.35, 0.22), (0.7, 0.35)):
            E.ellipse(ctx, x + w * cx_, y + h * cy_, r * 0.32, r * 0.13)
            ctx.fill()
    if view == 'city':
        for i in range(8):
            bw_, bh_ = w / 7, h * (0.35 + (i * 0.37 % 0.45))
            ctx.rectangle(x + i * w / 7.5, y + h - bh_, bw_ * 0.9, bh_)
            ctx.set_source_rgb(*((0.20, 0.22, 0.38) if night else (0.62, 0.70, 0.80)))
            ctx.fill()
            ctx.set_source_rgb(*((1.0, 0.88, 0.45) if night else (0.85, 0.92, 0.98)))
            for j in range(int(bh_ / (r * 0.22))):
                ctx.rectangle(x + i * w / 7.5 + bw_ * 0.2, y + h - bh_ + r * 0.1 + j * r * 0.22, bw_ * 0.18, r * 0.09)
                ctx.rectangle(x + i * w / 7.5 + bw_ * 0.55, y + h - bh_ + r * 0.1 + j * r * 0.22, bw_ * 0.18, r * 0.09)
            ctx.fill()
    else:
        ctx.set_source_rgb(*((0.16, 0.26, 0.20) if night else (0.56, 0.76, 0.46)))
        for i in range(8):
            E.ellipse(ctx, x + w * i / 7, y + h * 0.92, r * 0.5, r * 0.42)
            ctx.fill()
        ctx.set_source_rgb(*((0.13, 0.22, 0.17) if night else (0.45, 0.66, 0.38)))
        E.ellipse(ctx, x + w * 0.2, y + h * 0.62, r * 0.55, r * 0.6)
        ctx.fill()
    ctx.set_source_rgba(1, 1, 1, 0.16)
    ctx.move_to(x + w * 0.58, y)
    ctx.line_to(x + w * 0.74, y)
    ctx.line_to(x + w * 0.42, y + h)
    ctx.line_to(x + w * 0.26, y + h)
    ctx.close_path()
    ctx.fill()
    ctx.restore()
    line(ctx, [(x + w / 2, y), (x + w / 2, y + h)], (0.97, 0.97, 0.95), r * 0.1)
    line(ctx, [(x, y + h * 0.45), (x + w, y + h * 0.45)], (0.97, 0.97, 0.95), r * 0.08)
    ctx.rectangle(x, y, w, h)
    ctx.set_source_rgb(*E.NAVY)
    ctx.set_line_width(r * 0.04)
    ctx.stroke()
    box(ctx, x - r * 0.3, y + h, w + r * 0.6, r * 0.18, (0.97, 0.97, 0.95), r, 0.04)    # sill
    if curtains:
        for sx in (0, 1):
            cx_ = x - r * 0.55 if sx == 0 else x + w + r * 0.05
            ctx.move_to(cx_, y - r * 0.35)
            ctx.curve_to(cx_ + r * 0.6, y + h * 0.4, cx_ - r * 0.1, y + h * 0.8, cx_ + r * 0.25, y + h + r * 0.5)
            ctx.line_to(cx_ + r * 0.55, y + h + r * 0.5)
            ctx.curve_to(cx_ + r * 0.35, y + h * 0.7, cx_ + r * 0.75, y + h * 0.35, cx_ + r * 0.5, y - r * 0.35)
            ctx.close_path()
            E.shaded_fill(ctx, (0.93, 0.55, 0.45), r * 0.05, cx_ + r * 0.3, y + h / 2, r * 0.3, h / 2)
        line(ctx, [(x - r * 0.7, y - r * 0.38), (x + w + r * 0.7, y - r * 0.38)], (0.45, 0.32, 0.24), r * 0.07)


def frame_pic(ctx, x, y, w, h, r, seed):
    box(ctx, x, y, w, h, (0.50, 0.36, 0.26), r, 0.03, 0.7)
    inner = [(0.98, 0.86, 0.55), (0.70, 0.85, 0.95), (0.85, 0.75, 0.92)][seed % 3]
    E.rr(ctx, x + r * 0.08, y + r * 0.08, w - r * 0.16, h - r * 0.16, r * 0.02)
    ctx.set_source_rgb(*inner)
    ctx.fill()
    ctx.set_source_rgb(*E.shade(inner, 0.7))
    if seed % 2:
        ctx.move_to(x + r * 0.1, y + h - r * 0.1)
        ctx.line_to(x + w * 0.4, y + h * 0.4)
        ctx.line_to(x + w * 0.6, y + h * 0.6)
        ctx.line_to(x + w * 0.75, y + h * 0.35)
        ctx.line_to(x + w - r * 0.1, y + h - r * 0.1)
        ctx.close_path()
        ctx.fill()
    else:
        E.ellipse(ctx, x + w / 2, y + h / 2, w * 0.22, h * 0.22)
        ctx.fill()


def plant(ctx, x, floor_y, r, big=1.0):
    pw = r * 0.45 * big
    ctx.move_to(x - pw, floor_y - r * 0.75 * big)
    ctx.line_to(x + pw, floor_y - r * 0.75 * big)
    ctx.line_to(x + pw * 0.75, floor_y)
    ctx.line_to(x - pw * 0.75, floor_y)
    ctx.close_path()
    E.shaded_fill(ctx, (0.85, 0.50, 0.35), r * 0.05, x, floor_y - r * 0.4, pw, r * 0.4)
    for i, a in enumerate((-2.4, -2.0, -1.6, -1.25, -0.9, -1.8, -1.4)):
        L = r * (1.3 + 0.35 * (i % 3)) * big
        x1, y1 = x + math.cos(a) * L, floor_y - r * 0.75 * big + math.sin(a) * L
        mx_, my_ = (x + x1) / 2, (floor_y - r * 0.75 * big + y1) / 2
        nx, ny = -(y1 - floor_y + r * 0.75 * big) / L * r * 0.22 * big, (x1 - x) / L * r * 0.22 * big
        ctx.move_to(x, floor_y - r * 0.75 * big)
        ctx.curve_to(mx_ + nx, my_ + ny, x1, y1, x1, y1)
        ctx.curve_to(x1, y1, mx_ - nx, my_ - ny, x, floor_y - r * 0.75 * big)
        E.shaded_fill(ctx, (0.35, 0.65, 0.40) if i % 2 else (0.42, 0.72, 0.45), r * 0.045, mx_, my_, r * 0.3, r * 0.3)


def floor_lamp(ctx, x, floor_y, r, night):
    line(ctx, [(x, floor_y - r * 0.05), (x, floor_y - r * 3.0)], E.NAVY, r * 0.09)
    line(ctx, [(x, floor_y - r * 0.05), (x, floor_y - r * 3.0)], (0.75, 0.68, 0.55), r * 0.05)
    E.ellipse(ctx, x, floor_y - r * 0.05, r * 0.35, r * 0.08)
    E.fill_stroke(ctx, (0.45, 0.40, 0.35), r * 0.04)
    if night:
        g = cairo.RadialGradient(x, floor_y - r * 3.1, 0, x, floor_y - r * 3.1, r * 2.2)
        g.add_color_stop_rgba(0, 1, 0.9, 0.6, 0.45)
        g.add_color_stop_rgba(1, 1, 0.9, 0.6, 0)
        ctx.arc(x, floor_y - r * 3.1, r * 2.2, 0, 6.3)
        ctx.set_source(g)
        ctx.fill()
    ctx.move_to(x - r * 0.35, floor_y - r * 3.55)
    ctx.line_to(x + r * 0.35, floor_y - r * 3.55)
    ctx.line_to(x + r * 0.55, floor_y - r * 2.95)
    ctx.line_to(x - r * 0.55, floor_y - r * 2.95)
    ctx.close_path()
    E.shaded_fill(ctx, (1.0, 0.92, 0.70) if night else (0.98, 0.88, 0.66), r * 0.05, x, floor_y - r * 3.25, r * 0.45, r * 0.3)


def shelf(ctx, x, y, w, r, seed=0):
    box(ctx, x, y, w, r * 0.12, (0.62, 0.44, 0.32), r, 0.02, 0.7)
    cols = [(0.85, 0.35, 0.35), (0.35, 0.55, 0.80), (0.95, 0.78, 0.35), (0.45, 0.70, 0.50), (0.70, 0.50, 0.80)]
    bx = x + r * 0.1
    for i in range(int(w / (r * 0.2)) - 2):
        h_ = r * (0.45 + 0.15 * ((i * 7 + seed) % 3))
        bw_ = r * (0.14 + 0.04 * (i % 2))
        box(ctx, bx, y - h_, bw_, h_, cols[(i + seed) % 5], r, 0.02, 0.5)
        bx += bw_ + r * 0.02
        if bx > x + w * 0.7:
            break
    plant(ctx, x + w - r * 0.35, y, r, 0.35)


def tv(ctx, x, floor_y, r, night, t=0.0):
    box(ctx, x - r * 1.3, floor_y - r * 0.9, r * 2.6, r * 0.9, (0.55, 0.40, 0.30), r, 0.05)       # cabinet
    for k in (-1, 1):
        E.rr(ctx, x + k * r * 0.65 - r * 0.5, floor_y - r * 0.75, r * 1.0, r * 0.55, r * 0.04)
        ctx.set_source_rgb(*E.shade((0.55, 0.40, 0.30), 0.82))
        ctx.set_line_width(r * 0.03)
        ctx.stroke()
    box(ctx, x - r * 1.15, floor_y - r * 2.45, r * 2.3, r * 1.35, (0.14, 0.14, 0.18), r, 0.05)    # screen
    ctx.rectangle(x - r * 1.03, floor_y - r * 2.33, r * 2.06, r * 1.11)
    if night:
        g = cairo.LinearGradient(x - r, 0, x + r, 0)
        g.add_color_stop_rgb(0, 0.30, 0.50, 0.85)
        g.add_color_stop_rgb(1, 0.60, 0.35, 0.80)
        ctx.set_source(g)
    else:
        ctx.set_source_rgb(0.20, 0.22, 0.28)
    ctx.fill()
    line(ctx, [(x - r * 0.15, floor_y - r * 1.1), (x + r * 0.15, floor_y - r * 1.1)], E.NAVY, r * 0.08)


def door_frame(ctx, x, floor_y, r):
    """Opening where the engine draws the live door (x = door centre)."""
    dw, dh = r * 2.1, r * 4.7
    E.rr(ctx, x - dw / 2 - r * 0.16, floor_y - dh - r * 0.16, dw + r * 0.32, dh + r * 0.16, r * 0.05)
    E.fill_stroke(ctx, (0.96, 0.95, 0.92), r * 0.06)
    # welcome mat on the floor in front
    E.ellipse(ctx, x, floor_y + r * 0.35, r * 1.0, r * 0.14)
    E.fill_stroke(ctx, (0.70, 0.45, 0.35), r * 0.04)


def rug(ctx, x, y, w, r, col=(0.85, 0.55, 0.45)):
    E.ellipse(ctx, x, y, w / 2, r * 0.32)
    E.fill_stroke(ctx, col, r * 0.045)
    E.ellipse(ctx, x, y, w / 2 * 0.78, r * 0.22)
    ctx.set_source_rgb(*E.shade(col, 0.85))
    ctx.set_line_width(r * 0.035)
    ctx.stroke()


def wall_clock(ctx, x, y, r, t):
    E.furniture(ctx, 'wallclock', x, y, r, t)


# ---------------------------------------------------------------- locations
def living(ctx, W, H, gy, r, night, t):
    wall_y = gy - r * 0.45
    wall_and_floor(ctx, -W, 2 * W, wall_y, H, r, (0.96, 0.88, 0.74), (0.80, 0.62, 0.45), night)
    a = {}
    window(ctx, W * 0.5 - r * 4.9, wall_y - r * 4.3, r * 3.0, r * 2.6, r, night)
    a['window'] = W * 0.5 - r * 3.4
    frame_pic(ctx, W * 0.5 - r * 0.9, wall_y - r * 4.5, r * 1.1, r * 0.9, r, 1)
    frame_pic(ctx, W * 0.5 + r * 0.4, wall_y - r * 4.2, r * 0.8, r * 1.0, r, 2)
    shelf(ctx, W * 0.5 + r * 2.0, wall_y - r * 3.6, r * 2.2, r, 1)
    tv(ctx, W * 0.5 - r * 6.8, wall_y, r, night, t)
    a['tv'] = W * 0.5 - r * 6.8
    plant(ctx, W * 0.5 - r * 9.0, wall_y, r, 1.1)
    floor_lamp(ctx, W * 0.5 + r * 4.9, wall_y, r, night)
    rug(ctx, W * 0.5, gy + r * 0.05, r * 5.5, r)
    a['sofa'] = W * 0.5 + r * 3.3          # side sofa (drawn live, faces left towards the TV)
    door_frame(ctx, W * 0.5 + r * 8.2, wall_y, r)
    a['door'] = W * 0.5 + r * 8.2
    a['door_y'] = wall_y
    for i in range(3):                      # coat hooks by the door
        line(ctx, [(W * 0.5 + r * (9.9 + i * 0.35), wall_y - r * 3.2), (W * 0.5 + r * (9.9 + i * 0.35), wall_y - r * 3.0)], E.NAVY, r * 0.06)
    E.ellipse(ctx, W * 0.5 + r * 10.0, wall_y - r * 2.6, r * 0.28, r * 0.45)
    E.fill_stroke(ctx, (0.85, 0.40, 0.40), r * 0.05)
    a['stand'] = W * 0.5
    a['sofa_props'] = True
    return a


def bedroom(ctx, W, H, gy, r, night, t):
    wall_y = gy - r * 0.45
    wall_and_floor(ctx, -W, 2 * W, wall_y, H, r, (0.78, 0.86, 0.95), (0.78, 0.60, 0.45), night)
    a = {}
    window(ctx, W * 0.5 - r * 1.5, wall_y - r * 4.5, r * 3.0, r * 2.5, r, night)
    a['window'] = W * 0.5
    for i, (px, col) in enumerate(((-4.2, (0.95, 0.60, 0.45)), (-3.0, (0.55, 0.75, 0.95)))):
        box(ctx, W * 0.5 + r * px, wall_y - r * (4.6 - i * 0.3), r * 1.0, r * 1.3, col, r, 0.02, 0.6)   # posters
        E.ellipse(ctx, W * 0.5 + r * (px + 0.5), wall_y - r * (4.0 - i * 0.3), r * 0.25, r * 0.25)
        ctx.set_source_rgb(*E.shade(col, 0.7))
        ctx.fill()
    # wardrobe
    box(ctx, W * 0.5 + r * 2.6, wall_y - r * 4.6, r * 2.4, r * 4.6, (0.70, 0.52, 0.38), r, 0.05)
    line(ctx, [(W * 0.5 + r * 3.8, wall_y - r * 4.5), (W * 0.5 + r * 3.8, wall_y - r * 0.1)], E.shade((0.70, 0.52, 0.38), 0.7), r * 0.04)
    for k in (-1, 1):
        E.ellipse(ctx, W * 0.5 + r * (3.8 + k * 0.2), wall_y - r * 2.3, r * 0.07, r * 0.07)
        E.fill_stroke(ctx, (0.95, 0.80, 0.35), r * 0.03)
    shelf(ctx, W * 0.5 - r * 5.6, wall_y - r * 3.0, r * 2.0, r, 3)
    plant(ctx, W * 0.5 + r * 5.6, wall_y, r, 0.9)
    door_frame(ctx, W * 0.5 + r * 8.4, wall_y, r)
    a['door'] = W * 0.5 + r * 8.4
    a['door_y'] = wall_y
    rug(ctx, W * 0.5 - r * 0.5, gy + r * 0.1, r * 4.5, r, (0.60, 0.70, 0.90))
    a['bed'] = W * 0.62
    a['stand'] = W * 0.5
    a['desk'] = W * 0.5 - r * 7.0
    E.furniture(ctx, 'desk', W * 0.5 - r * 7.0, gy, r, t)
    return a


def kitchen(ctx, W, H, gy, r, night, t):
    wall_y = gy - r * 0.45
    wall_and_floor(ctx, -W, 2 * W, wall_y, H, r, (0.93, 0.95, 0.88), (0.86, 0.84, 0.80), night, planks=False, tiles=True)
    a = {}
    # splashback tiles
    ctx.set_source_rgba(1, 1, 1, 0.55)
    y = wall_y - r * 2.9
    ctx.rectangle(-W, y, 3 * W, r * 1.3)
    ctx.fill()
    ctx.set_source_rgba(0.6, 0.7, 0.75, 0.5)
    ctx.set_line_width(r * 0.02)
    xx = -W
    while xx < 2 * W:
        ctx.move_to(xx, y)
        ctx.line_to(xx, y + r * 1.3)
        xx += r * 0.35
    ctx.move_to(-W, y + r * 0.65)
    ctx.line_to(2 * W, y + r * 0.65)
    ctx.stroke()
    top = wall_y - r * 1.65
    cab = (0.55, 0.72, 0.68)
    x0, x1 = W * 0.5 - r * 7.5, W * 0.5 + r * 3.2
    box(ctx, x0, top, x1 - x0, wall_y - top, cab, r, 0.03)                           # lower cabinets
    xx = x0
    while xx < x1 - r * 0.5:
        E.rr(ctx, xx + r * 0.1, top + r * 0.3, r * 1.0, wall_y - top - r * 0.45, r * 0.04)
        ctx.set_source_rgb(*E.shade(cab, 0.8))
        ctx.set_line_width(r * 0.03)
        ctx.stroke()
        line(ctx, [(xx + r * 0.85, top + r * 0.5), (xx + r * 0.85, top + r * 0.8)], E.NAVY, r * 0.05)
        xx += r * 1.2
    box(ctx, x0 - r * 0.1, top - r * 0.15, x1 - x0 + r * 0.2, r * 0.2, (0.92, 0.90, 0.86), r, 0.02)   # worktop
    # upper cabinets
    for i in range(4):
        box(ctx, x0 + r * 0.2 + i * r * 1.55, wall_y - r * 5.0, r * 1.4, r * 1.6, cab, r, 0.03, 0.8)
    # window over the sink
    window(ctx, W * 0.5 - r * 1.2, wall_y - r * 4.6, r * 2.4, r * 1.6, r, night, curtains=False)
    a['window'] = W * 0.5
    # sink and tap
    E.rr(ctx, W * 0.5 - r * 0.7, top - r * 0.2, r * 1.4, r * 0.12, r * 0.03)
    E.fill_stroke(ctx, (0.75, 0.78, 0.80), r * 0.04)
    line(ctx, [(W * 0.5, top - r * 0.2), (W * 0.5, top - r * 0.65), (W * 0.5 + r * 0.3, top - r * 0.65)], (0.6, 0.62, 0.65), r * 0.08)
    # stove with a pot
    box(ctx, W * 0.5 - r * 4.6, top - r * 0.22, r * 1.8, r * 0.12, (0.2, 0.2, 0.22), r, 0.02, 0.6)
    box(ctx, W * 0.5 - r * 4.3, top - r * 0.85, r * 1.2, r * 0.65, (0.85, 0.35, 0.30), r, 0.08)
    line(ctx, [(W * 0.5 - r * 4.45, top - r * 0.75), (W * 0.5 - r * 4.3, top - r * 0.75)], E.NAVY, r * 0.07)
    line(ctx, [(W * 0.5 - r * 3.1, top - r * 0.75), (W * 0.5 - r * 2.95, top - r * 0.75)], E.NAVY, r * 0.07)
    for k in range(3):                                                                  # steam
        sx_ = W * 0.5 - r * (3.9 - k * 0.25)
        ctx.move_to(sx_, top - r * 0.95)
        ctx.curve_to(sx_ - r * 0.15, top - r * 1.2, sx_ + r * 0.15, top - r * 1.4, sx_, top - r * 1.65)
    ctx.set_source_rgba(1, 1, 1, 0.6)
    ctx.set_line_width(r * 0.05)
    ctx.stroke()
    # fridge
    fx = W * 0.5 + r * 4.6
    box(ctx, fx - r * 1.1, wall_y - r * 4.6, r * 2.2, r * 4.6, (0.93, 0.94, 0.96), r, 0.12)
    line(ctx, [(fx - r * 1.1, wall_y - r * 3.1), (fx + r * 1.1, wall_y - r * 3.1)], E.NAVY, r * 0.04)
    for yy in (wall_y - r * 3.7, wall_y - r * 2.4):
        line(ctx, [(fx + r * 0.75, yy - r * 0.3), (fx + r * 0.75, yy + r * 0.3)], (0.6, 0.62, 0.65), r * 0.09)
    for i, col in enumerate(((0.95, 0.40, 0.40), (0.40, 0.70, 0.95), (0.98, 0.80, 0.30))):   # magnets, a note
        E.ellipse(ctx, fx - r * 0.6 + i * r * 0.3, wall_y - r * 3.8, r * 0.08, r * 0.08)
        E.fill_stroke(ctx, col, r * 0.02)
    box(ctx, fx - r * 0.7, wall_y - r * 2.6, r * 0.6, r * 0.7, (1.0, 0.95, 0.55), r, 0.01, 0.5)
    a['fridge'] = fx
    wall_clock(ctx, W * 0.5 - r * 6.2, wall_y - r * 5.2, r, t)
    door_frame(ctx, W * 0.5 + r * 8.2, wall_y, r)
    a['door'] = W * 0.5 + r * 8.2
    a['door_y'] = wall_y
    a['table'] = W * 0.5
    a['stand'] = W * 0.5
    return a


def office(ctx, W, H, gy, r, night, t):
    wall_y = gy - r * 0.45
    wall_and_floor(ctx, -W, 2 * W, wall_y, H, r, (0.86, 0.88, 0.90), (0.55, 0.60, 0.66), night, planks=False, tiles=True)
    a = {}
    window(ctx, W * 0.5 - r * 3.2, wall_y - r * 5.2, r * 6.4, r * 3.0, r, night, curtains=False, view='city')
    a['window'] = W * 0.5
    # cubicle partitions with monitors behind them (far row)
    for i in range(-3, 4):
        px = W * 0.5 + i * r * 3.2 - r * 1.5
        box(ctx, px, wall_y - r * 1.9, r * 3.0, r * 1.9, (0.60, 0.68, 0.78), r, 0.04)
        box(ctx, px + r * 0.9, wall_y - r * 2.55, r * 1.2, r * 0.8, (0.18, 0.18, 0.22), r, 0.05, 0.7)
        ctx.rectangle(px + r * 0.98, wall_y - r * 2.47, r * 1.04, r * 0.6)
        ctx.set_source_rgb(*((0.35, 0.55, 0.85) if (i + int(night)) % 2 else (0.75, 0.85, 0.95)))
        ctx.fill()
    box(ctx, W * 0.5 + r * 5.2, wall_y - r * 4.4, r * 2.6, r * 1.6, (0.98, 0.98, 0.98), r, 0.03)   # whiteboard
    for k in range(3):
        line(ctx, [(W * 0.5 + r * 5.5, wall_y - r * (4.0 - k * 0.35)), (W * 0.5 + r * (6.9 + k * 0.2), wall_y - r * (4.0 - k * 0.35))],
             [(0.85, 0.3, 0.3), (0.3, 0.5, 0.85), (0.3, 0.7, 0.4)][k], r * 0.05)
    # water cooler
    wx = W * 0.5 - r * 5.6
    box(ctx, wx - r * 0.45, wall_y - r * 1.7, r * 0.9, r * 1.7, (0.93, 0.94, 0.96), r, 0.06)
    box(ctx, wx - r * 0.38, wall_y - r * 2.6, r * 0.76, r * 0.95, (0.60, 0.80, 0.98), r, 0.25)
    plant(ctx, W * 0.5 - r * 7.2, wall_y, r, 1.0)
    door_frame(ctx, W * 0.5 + r * 9.0, wall_y, r)
    a['door'] = W * 0.5 + r * 9.0
    a['door_y'] = wall_y
    a['desk'] = W * 0.5
    a['stand'] = W * 0.5
    return a


def street(ctx, W, H, gy, r, night, t):
    a = {}
    g = cairo.LinearGradient(0, 0, 0, gy)
    if night:
        g.add_color_stop_rgb(0, 0.08, 0.10, 0.25)
        g.add_color_stop_rgb(1, 0.25, 0.22, 0.40)
    else:
        g.add_color_stop_rgb(0, 0.50, 0.75, 0.96)
        g.add_color_stop_rgb(1, 0.85, 0.93, 0.99)
    ctx.rectangle(-W, 0, 3 * W, H)
    ctx.set_source(g)
    ctx.fill()
    walk_y = gy - r * 0.55        # where the house fronts meet the pavement
    # house fronts
    cols = [(0.95, 0.75, 0.55), (0.70, 0.82, 0.90), (0.95, 0.85, 0.60), (0.85, 0.70, 0.78), (0.75, 0.88, 0.70)]
    hx = -W
    i = 0
    while hx < 2 * W:
        hw = r * (5.2 + (i % 2) * 1.2)
        hh = r * (6.2 + (i % 3) * 0.6)
        col = cols[i % len(cols)]
        box(ctx, hx, walk_y - hh, hw, hh, col, r, 0.02)
        ctx.move_to(hx - r * 0.3, walk_y - hh)
        ctx.line_to(hx + hw / 2, walk_y - hh - r * 1.6)
        ctx.line_to(hx + hw + r * 0.3, walk_y - hh)
        ctx.close_path()
        E.shaded_fill(ctx, (0.75, 0.35, 0.30), r * 0.06, hx + hw / 2, walk_y - hh - r * 0.6, hw / 2, r * 0.6)
        for wxk in (0.12, 0.62):
            window(ctx, hx + hw * wxk, walk_y - hh + r * 1.0, hw * 0.26, r * 1.3, r, night, curtains=False)
        dxc = hx + hw * 0.5
        a.setdefault('doors', []).append(dxc)
        door_frame(ctx, dxc, walk_y, r)
        box(ctx, dxc - r * 1.05, walk_y - r * 4.7, r * 2.1, r * 4.7, E.shade(col, 0.6), r, 0.04)      # other houses' doors
        E.ellipse(ctx, dxc + r * 0.8, walk_y - r * 1.55, r * 0.1, r * 0.1)
        E.fill_stroke(ctx, (0.95, 0.78, 0.30), r * 0.03)
        hx += hw + r * 0.9
        i += 1
    # pavement, kerb, road
    ctx.rectangle(-W, walk_y, 3 * W, gy + r * 0.6 - walk_y)
    ctx.set_source_rgb(0.80, 0.78, 0.74)
    ctx.fill()
    ctx.set_source_rgba(0.55, 0.53, 0.50, 1)
    ctx.set_line_width(r * 0.025)
    xx = -W
    while xx < 2 * W:
        ctx.move_to(xx, walk_y)
        ctx.line_to(xx - r * 0.3, gy + r * 0.6)
        xx += r * 1.6
    ctx.stroke()
    box(ctx, -W, gy + r * 0.6, 3 * W, r * 0.18, (0.90, 0.88, 0.84), r, 0.0, 0.7)
    ctx.rectangle(-W, gy + r * 0.78, 3 * W, H)
    ctx.set_source_rgb(0.33, 0.34, 0.38)
    ctx.fill()
    xx = -W
    while xx < 2 * W:
        ctx.rectangle(xx, gy + r * 1.05, r * 1.0, r * 0.08)
        xx += r * 2.0
    ctx.set_source_rgb(0.95, 0.90, 0.60)
    ctx.fill()
    # street lamps and trees on the pavement line
    for k in range(-3, 6):
        lx = W * 0.5 + k * r * 7.0 + r * 3.3
        line(ctx, [(lx, walk_y + r * 0.1), (lx, walk_y - r * 5.2), (lx + r * 0.6, walk_y - r * 5.4)], E.NAVY, r * 0.12)
        line(ctx, [(lx, walk_y + r * 0.1), (lx, walk_y - r * 5.2), (lx + r * 0.6, walk_y - r * 5.4)], (0.35, 0.38, 0.42), r * 0.07)
        E.ellipse(ctx, lx + r * 0.7, walk_y - r * 5.3, r * 0.25, r * 0.14)
        E.fill_stroke(ctx, (1.0, 0.92, 0.55) if night else (0.95, 0.95, 0.90), r * 0.04)
        if night:
            gg = cairo.RadialGradient(lx + r * 0.7, walk_y - r * 5.2, 0, lx + r * 0.7, walk_y - r * 5.2, r * 2.5)
            gg.add_color_stop_rgba(0, 1, 0.9, 0.55, 0.40)
            gg.add_color_stop_rgba(1, 1, 0.9, 0.55, 0)
            ctx.arc(lx + r * 0.7, walk_y - r * 5.2, r * 2.5, 0, 6.3)
            ctx.set_source(gg)
            ctx.fill()
    a['door'] = min(a['doors'], key=lambda d: abs(d - (W * 0.5 + r * 2.0)))
    a['door_y'] = walk_y
    a['stand'] = W * 0.5
    return a


def tree(ctx, x, base_y, r, k=1.0, night=False):
    line(ctx, [(x, base_y), (x, base_y - r * 2.6 * k)], E.NAVY, r * 0.5 * k)
    line(ctx, [(x, base_y), (x, base_y - r * 2.6 * k)], (0.55, 0.38, 0.26), r * 0.38 * k)
    cols = [(0.30, 0.55, 0.32), (0.38, 0.65, 0.38), (0.45, 0.72, 0.42)] if not night else [(0.15, 0.28, 0.20)] * 3
    for i, (dx, dy, rr_) in enumerate(((-0.9, -3.0, 1.2), (0.9, -3.1, 1.2), (0.0, -3.9, 1.4), (-0.4, -3.3, 1.0), (0.5, -3.6, 1.0))):
        E.ellipse(ctx, x + dx * r * k, base_y + dy * r * k, rr_ * r * k, rr_ * r * 0.9 * k)
        E.shaded_fill(ctx, cols[i % 3], r * 0.06, x + dx * r * k, base_y + dy * r * k, rr_ * r * k, rr_ * r * 0.9 * k)


def park(ctx, W, H, gy, r, night, t):
    a = {}
    g = cairo.LinearGradient(0, 0, 0, gy)
    if night:
        g.add_color_stop_rgb(0, 0.08, 0.10, 0.25)
        g.add_color_stop_rgb(1, 0.25, 0.22, 0.40)
    else:
        g.add_color_stop_rgb(0, 0.50, 0.75, 0.96)
        g.add_color_stop_rgb(1, 0.88, 0.95, 0.99)
    ctx.rectangle(-W, 0, 3 * W, H)
    ctx.set_source(g)
    ctx.fill()
    if not night:
        ctx.set_source_rgba(1, 1, 1, 0.9)
        for i in range(10):
            cx_, cy_ = -W + i * r * 3.7, r * (2.0 + (i * 0.7) % 1.8)
            for dx, rr_ in ((-0.5, 0.5), (0.0, 0.7), (0.6, 0.5)):
                E.ellipse(ctx, cx_ + dx * r, cy_, rr_ * r, rr_ * r * 0.7)
                ctx.fill()
    horizon = gy - r * 2.6
    # distant hills
    ctx.move_to(-W, horizon)
    for i in range(13):
        x = -W + i * W * 3 / 12
        ctx.curve_to(x + r * 1.5, horizon - r * (1.2 + (i % 3) * 0.5), x + r * 3, horizon - r * (1.0 + (i % 2) * 0.6), x + W / 4, horizon)
    ctx.line_to(2 * W, gy)
    ctx.line_to(-W, gy)
    ctx.close_path()
    ctx.set_source_rgb(*((0.20, 0.30, 0.30) if night else (0.62, 0.80, 0.60)))
    ctx.fill()
    # grass
    ctx.rectangle(-W, horizon, 3 * W, H - horizon)
    ctx.set_source_rgb(*((0.22, 0.38, 0.25) if night else (0.52, 0.76, 0.42)))
    ctx.fill()
    ctx.set_source_rgba(*((0.18, 0.32, 0.20) if night else (0.44, 0.68, 0.36)), 1)
    for i in range(160):
        x = -W + (i * 137.3) % (3 * W)
        y = horizon + r * 0.3 + ((i * 53.1) % 1.0) * (H - horizon - r * 0.3)
        ctx.move_to(x, y)
        ctx.line_to(x + r * 0.05, y - r * 0.18)
        ctx.line_to(x + r * 0.1, y)
    ctx.set_line_width(r * 0.03)
    ctx.stroke()
    # path the actors stand on
    ctx.move_to(-W, gy - r * 0.55)
    ctx.line_to(2 * W, gy - r * 0.55)
    ctx.line_to(2 * W, gy + r * 0.55)
    ctx.line_to(-W, gy + r * 0.55)
    ctx.close_path()
    ctx.set_source_rgb(*((0.50, 0.45, 0.40) if night else (0.90, 0.82, 0.66)))
    ctx.fill()
    # trees, bushes, a bench, lamp posts, fence in the distance
    for k in range(-4, 5):
        tree(ctx, W * 0.5 + k * r * 5.5 + r * 1.2, horizon + r * 0.3, r, 0.75 + 0.15 * (k % 2), night)
    for k in range(-6, 8):
        fx = W * 0.5 + k * r * 2.5
        E.ellipse(ctx, fx, gy - r * 0.75, r * 0.9, r * 0.5)
        E.shaded_fill(ctx, (0.18, 0.34, 0.22) if night else (0.36, 0.62, 0.36), r * 0.05, fx, gy - r * 0.75, r * 0.9, r * 0.5)
        if k % 2 == 0 and not night:
            for j in range(3):
                E.ellipse(ctx, fx - r * 0.4 + j * r * 0.4, gy - r * (0.95 + 0.1 * j), r * 0.09, r * 0.09)
                E.fill_stroke(ctx, [(0.98, 0.55, 0.55), (0.98, 0.90, 0.40), (0.85, 0.60, 0.95)][j], r * 0.02)
    bx = W * 0.5 - r * 4.5
    for yy in (gy - r * 1.6, gy - r * 1.25):
        box(ctx, bx - r * 1.5, yy, r * 3.0, r * 0.16, (0.70, 0.48, 0.32), r, 0.02, 0.7)
    box(ctx, bx - r * 1.6, gy - r * 0.85, r * 3.2, r * 0.18, (0.70, 0.48, 0.32), r, 0.02, 0.7)
    for lx in (bx - r * 1.3, bx + r * 1.3):
        line(ctx, [(lx, gy - r * 0.85), (lx, gy - r * 0.35)], E.NAVY, r * 0.12)
    a['bench'] = bx
    for k in (-2, 1, 4):
        lx = W * 0.5 + k * r * 4.4 + r * 2.0
        line(ctx, [(lx, gy - r * 0.5), (lx, gy - r * 4.6)], E.NAVY, r * 0.13)
        line(ctx, [(lx, gy - r * 0.5), (lx, gy - r * 4.6)], (0.30, 0.32, 0.36), r * 0.08)
        E.ellipse(ctx, lx, gy - r * 4.8, r * 0.28, r * 0.3)
        E.fill_stroke(ctx, (1.0, 0.92, 0.55) if night else (0.95, 0.95, 0.90), r * 0.05)
    a['stand'] = W * 0.5
    return a


def pendant(ctx, x, y, r, night, col=(0.95, 0.75, 0.35)):
    line(ctx, [(x, -10), (x, y)], E.NAVY, r * 0.04)
    if night:
        g = cairo.RadialGradient(x, y + r * 0.3, 0, x, y + r * 0.3, r * 1.8)
        g.add_color_stop_rgba(0, 1, 0.9, 0.6, 0.35)
        g.add_color_stop_rgba(1, 1, 0.9, 0.6, 0)
        ctx.arc(x, y + r * 0.3, r * 1.8, 0, 6.3)
        ctx.set_source(g)
        ctx.fill()
    ctx.move_to(x - r * 0.15, y)
    ctx.line_to(x + r * 0.15, y)
    ctx.line_to(x + r * 0.45, y + r * 0.4)
    ctx.line_to(x - r * 0.45, y + r * 0.4)
    ctx.close_path()
    E.shaded_fill(ctx, col, r * 0.045, x, y + r * 0.2, r * 0.4, r * 0.2)


def cafe_table(ctx, x, floor_y, r, col=(0.98, 0.98, 0.96), k=0.8):
    top = floor_y - r * 1.1 * k
    line(ctx, [(x, top), (x, floor_y)], E.NAVY, r * 0.14 * k)
    line(ctx, [(x - r * 0.5 * k, floor_y), (x + r * 0.5 * k, floor_y)], E.NAVY, r * 0.1 * k)
    E.ellipse(ctx, x, top, r * 0.9 * k, r * 0.18 * k)
    E.fill_stroke(ctx, col, r * 0.05)
    box(ctx, x - r * 0.15 * k, top - r * 0.38 * k, r * 0.3 * k, r * 0.3 * k, (0.95, 0.55, 0.40), r, 0.05, 0.6)   # cup


def chair_side(ctx, x, floor_y, r, col, k=0.8, facing=1):
    seat = floor_y - r * 0.75 * k
    line(ctx, [(x - facing * r * 0.35 * k, seat), (x - facing * r * 0.35 * k, seat - r * 1.0 * k)], col, r * 0.14 * k)
    line(ctx, [(x - r * 0.35 * k, seat), (x + r * 0.35 * k, seat)], col, r * 0.16 * k)
    for dx in (-0.3, 0.3):
        line(ctx, [(x + dx * r * k, seat), (x + dx * r * k, floor_y)], E.NAVY, r * 0.07 * k)


def cafe(ctx, W, H, gy, r, night, t):
    wall_y = gy - r * 0.45
    wall_and_floor(ctx, -W, 2 * W, wall_y, H, r, (0.86, 0.72, 0.60), (0.55, 0.40, 0.30), night)
    a = {}
    # brick feature wall
    ctx.set_source_rgba(0.70, 0.40, 0.32, 0.45)
    for row in range(14):
        y = wall_y - r * 5.6 + row * r * 0.4
        off = (row % 2) * r * 0.45
        x = W * 0.5 - r * 7.5 + off
        while x < W * 0.5 + r * 0.5:
            E.rr(ctx, x, y, r * 0.82, r * 0.33, r * 0.04)
            ctx.fill()
            x += r * 0.9
    # menu board
    box(ctx, W * 0.5 - r * 6.2, wall_y - r * 5.3, r * 3.6, r * 2.0, (0.20, 0.24, 0.22), r, 0.04)
    for k in range(4):
        line(ctx, [(W * 0.5 - r * 5.9, wall_y - r * (4.8 - k * 0.4)), (W * 0.5 - r * (3.9 + (k % 2) * 0.4), wall_y - r * (4.8 - k * 0.4))],
             (0.95, 0.95, 0.90), r * 0.05)
    # counter with coffee machine and pastry case
    cx0, cx1 = W * 0.5 - r * 7.0, W * 0.5 - r * 1.5
    box(ctx, cx0, wall_y - r * 1.9, cx1 - cx0, r * 1.9, (0.62, 0.42, 0.30), r, 0.03)
    box(ctx, cx0 - r * 0.15, wall_y - r * 2.1, cx1 - cx0 + r * 0.3, r * 0.22, (0.30, 0.22, 0.18), r, 0.02)
    box(ctx, cx0 + r * 0.4, wall_y - r * 3.4, r * 1.5, r * 1.3, (0.75, 0.78, 0.80), r, 0.06)
    box(ctx, cx0 + r * 0.7, wall_y - r * 2.55, r * 0.35, r * 0.4, (0.95, 0.95, 0.95), r, 0.05, 0.6)
    box(ctx, cx0 + r * 2.5, wall_y - r * 3.0, r * 2.4, r * 0.9, (0.85, 0.93, 0.98), r, 0.03)
    for k in range(4):
        E.ellipse(ctx, cx0 + r * (2.85 + k * 0.55), wall_y - r * 2.35, r * 0.22, r * 0.14)
        E.fill_stroke(ctx, (0.92, 0.70, 0.40), r * 0.03)
    a['counter'] = (cx0 + cx1) / 2
    for k in range(3):
        pendant(ctx, W * 0.5 - r * (6 - k * 2.2), wall_y - r * 6.2, r, night)
    window(ctx, W * 0.5 + r * 1.6, wall_y - r * 5.0, r * 4.6, r * 3.2, r, night, curtains=False, view='city')
    cafe_table(ctx, W * 0.5 + r * 3.9, wall_y, r)
    chair_side(ctx, W * 0.5 + r * 2.9, wall_y, r, (0.35, 0.30, 0.28), facing=1)
    chair_side(ctx, W * 0.5 + r * 4.9, wall_y, r, (0.35, 0.30, 0.28), facing=-1)
    plant(ctx, W * 0.5 + r * 7.2, wall_y, r, 1.1)
    door_frame(ctx, W * 0.5 + r * 9.6, wall_y, r)
    a['door'] = W * 0.5 + r * 9.6
    a['door_y'] = wall_y
    a['stand'] = W * 0.5
    return a


def restaurant(ctx, W, H, gy, r, night, t):
    wall_y = gy - r * 0.45
    wall_and_floor(ctx, -W, 2 * W, wall_y, H, r, (0.75, 0.30, 0.28), (0.42, 0.28, 0.22), night)
    a = {}
    box(ctx, -W, wall_y - r * 1.8, 3 * W, r * 1.8, (0.50, 0.32, 0.24), r, 0.0)      # wood panelling
    x = -W
    while x < 2 * W:
        line(ctx, [(x, wall_y - r * 1.75), (x, wall_y - r * 0.05)], E.shade((0.50, 0.32, 0.24), 0.75), r * 0.03)
        x += r * 1.0
    for k in range(-2, 3):
        frame_pic(ctx, W * 0.5 + k * r * 3.6 - r * 0.6, wall_y - r * 4.6, r * 1.3, r * 1.0, r, k + 3)
        pendant(ctx, W * 0.5 + k * r * 3.6, wall_y - r * 6.0, r, night, (0.98, 0.85, 0.50))
    for k in (-2, 2):
        tx = W * 0.5 + k * r * 3.3
        box(ctx, tx - r * 1.2, wall_y - r * 1.05, r * 2.4, r * 0.16, (0.98, 0.98, 0.96), r, 0.03)   # tablecloth
        ctx.move_to(tx - r * 1.2, wall_y - r * 0.9)
        ctx.line_to(tx + r * 1.2, wall_y - r * 0.9)
        ctx.line_to(tx + r * 1.05, wall_y - r * 0.35)
        ctx.line_to(tx - r * 1.05, wall_y - r * 0.35)
        ctx.close_path()
        E.fill_stroke(ctx, (0.98, 0.98, 0.96), r * 0.05)
        line(ctx, [(tx, wall_y - r * 1.05), (tx, wall_y - r * 1.5)], (0.95, 0.90, 0.75), r * 0.08)   # candle
        E.ellipse(ctx, tx, wall_y - r * 1.6, r * 0.05, r * 0.09)
        E.fill_stroke(ctx, (1.0, 0.75, 0.30), r * 0.02)
        chair_side(ctx, tx - r * 1.6, wall_y, r, (0.45, 0.28, 0.20), facing=1)
        chair_side(ctx, tx + r * 1.6, wall_y, r, (0.45, 0.28, 0.20), facing=-1)
    plant(ctx, W * 0.5 - r * 8.5, wall_y, r, 1.1)
    door_frame(ctx, W * 0.5 + r * 8.8, wall_y, r)
    a['door'] = W * 0.5 + r * 8.8
    a['door_y'] = wall_y
    a['stand'] = W * 0.5
    return a


def store(ctx, W, H, gy, r, night, t):
    wall_y = gy - r * 0.45
    wall_and_floor(ctx, -W, 2 * W, wall_y, H, r, (0.93, 0.95, 0.97), (0.88, 0.88, 0.86), night, planks=False, tiles=True)
    a = {}
    prod = [(0.90, 0.35, 0.30), (0.30, 0.60, 0.85), (0.98, 0.80, 0.30), (0.45, 0.75, 0.45), (0.95, 0.60, 0.25), (0.75, 0.50, 0.85)]
    for k in range(-3, 3):
        sx = W * 0.5 + k * r * 3.3 - r * 0.6
        box(ctx, sx, wall_y - r * 4.4, r * 3.0, r * 4.4, (0.85, 0.87, 0.90), r, 0.03)
        for row in range(4):
            y = wall_y - r * (1.0 + row * 1.0)
            box(ctx, sx + r * 0.1, y, r * 2.8, r * 0.1, (0.65, 0.68, 0.72), r, 0.01, 0.5)
            for j in range(6):
                c = prod[(j + row + k) % 6]
                if (j + row) % 3 == 0:
                    box(ctx, sx + r * (0.2 + j * 0.44), y - r * 0.55, r * 0.36, r * 0.55, c, r, 0.03, 0.5)
                else:
                    box(ctx, sx + r * (0.2 + j * 0.44), y - r * 0.42, r * 0.36, r * 0.42, c, r, 0.08, 0.5)
    # signs hanging from the ceiling
    for k, (txt_col, xk) in enumerate((((0.9, 0.3, 0.3), -4.0), ((0.3, 0.6, 0.9), 2.5))):
        line(ctx, [(W * 0.5 + r * xk, 0), (W * 0.5 + r * xk, wall_y - r * 5.6)], E.NAVY, r * 0.03)
        box(ctx, W * 0.5 + r * (xk - 1.0), wall_y - r * 5.7, r * 2.0, r * 0.6, txt_col, r, 0.08)
    # checkout counter (anchor) on the right
    cx = W * 0.5 + r * 8.0
    box(ctx, cx - r * 1.6, wall_y - r * 1.5, r * 3.2, r * 1.5, (0.35, 0.45, 0.60), r, 0.04)
    box(ctx, cx - r * 1.2, wall_y - r * 2.3, r * 0.9, r * 0.7, (0.2, 0.2, 0.22), r, 0.05)
    ctx.rectangle(cx - r * 1.12, wall_y - r * 2.22, r * 0.74, r * 0.45)
    ctx.set_source_rgb(0.5, 0.85, 0.6)
    ctx.fill()
    a['counter'] = cx
    a['stand'] = W * 0.5
    return a


def bus(ctx, W, H, gy, r, night, t):
    a = {}
    wall_y = gy - r * 0.45
    ctx.rectangle(-W, 0, 3 * W, wall_y)
    ctx.set_source_rgb(0.90, 0.88, 0.82)
    ctx.fill()
    ctx.rectangle(-W, wall_y, 3 * W, H - wall_y)
    ctx.set_source_rgb(0.40, 0.42, 0.46)
    ctx.fill()
    line(ctx, [(-W, wall_y - r * 6.0), (2 * W, wall_y - r * 6.0)], (0.70, 0.72, 0.75), r * 0.12)    # grab rail
    x = -W + r
    while x < 2 * W:
        window(ctx, x, wall_y - r * 4.9, r * 3.2, r * 2.0, r, night, curtains=False,
               view='city' if int(x / r) % 2 else 'garden')
        for hk in (0.8, 2.4):
            line(ctx, [(x + r * hk, wall_y - r * 6.0), (x + r * hk, wall_y - r * 5.4)], (0.70, 0.72, 0.75), r * 0.05)
            E.ellipse(ctx, x + r * hk, wall_y - r * 5.25, r * 0.16, r * 0.16)
            ctx.set_source_rgb(*E.NAVY)
            ctx.set_line_width(r * 0.05)
            ctx.stroke()
        # seat row under the window
        box(ctx, x + r * 0.2, wall_y - r * 1.7, r * 2.8, r * 0.9, (0.25, 0.45, 0.70), r, 0.12)
        box(ctx, x + r * 0.1, wall_y - r * 0.9, r * 3.0, r * 0.35, (0.22, 0.40, 0.62), r, 0.08)
        x += r * 4.2
        line(ctx, [(x - r * 0.5, wall_y - r * 6.0), (x - r * 0.5, wall_y)], (0.85, 0.75, 0.25), r * 0.14)   # yellow pole
    a['stand'] = W * 0.5 + r * 1.5
    return a


def classroom(ctx, W, H, gy, r, night, t):
    wall_y = gy - r * 0.45
    wall_and_floor(ctx, -W, 2 * W, wall_y, H, r, (0.96, 0.92, 0.78), (0.72, 0.58, 0.44), night)
    a = {}
    box(ctx, W * 0.5 - r * 4.0, wall_y - r * 5.6, r * 8.0, r * 3.0, (0.22, 0.40, 0.32), r, 0.03)     # blackboard
    box(ctx, W * 0.5 - r * 4.2, wall_y - r * 5.8, r * 8.4, r * 3.4, (0.62, 0.44, 0.30), r, 0.03, 0.6)
    box(ctx, W * 0.5 - r * 4.0, wall_y - r * 5.6, r * 8.0, r * 3.0, (0.22, 0.40, 0.32), r, 0.03)
    ctx.set_source_rgba(1, 1, 1, 0.85)
    ctx.set_line_width(r * 0.05)
    ctx.move_to(W * 0.5 - r * 3.4, wall_y - r * 4.9)
    ctx.line_to(W * 0.5 - r * 1.6, wall_y - r * 4.9)
    ctx.move_to(W * 0.5 - r * 3.4, wall_y - r * 4.3)
    ctx.line_to(W * 0.5 - r * 0.6, wall_y - r * 4.3)
    ctx.move_to(W * 0.5 + r * 0.8, wall_y - r * 3.4)
    ctx.curve_to(W * 0.5 + r * 1.6, wall_y - r * 5.2, W * 0.5 + r * 2.4, wall_y - r * 3.2, W * 0.5 + r * 3.3, wall_y - r * 5.0)
    ctx.stroke()
    wall_clock(ctx, W * 0.5 + r * 5.5, wall_y - r * 5.0, r, t)
    window(ctx, W * 0.5 - r * 8.6, wall_y - r * 4.8, r * 2.6, r * 2.8, r, night, curtains=False)
    shelf(ctx, W * 0.5 + r * 6.6, wall_y - r * 3.2, r * 2.2, r, 2)
    for k in range(-3, 4):                        # row of students' desks against the back
        dx = W * 0.5 + k * r * 2.8
        box(ctx, dx - r * 0.95, wall_y - r * 1.2, r * 1.9, r * 0.14, (0.72, 0.55, 0.40), r, 0.02, 0.6)
        for lx in (dx - r * 0.8, dx + r * 0.8):
            line(ctx, [(lx, wall_y - r * 1.1), (lx, wall_y)], E.NAVY, r * 0.08)
    door_frame(ctx, W * 0.5 - r * 11.5, wall_y, r)
    a['stand'] = W * 0.5
    a['desk'] = W * 0.5
    return a


def gym(ctx, W, H, gy, r, night, t):
    wall_y = gy - r * 0.45
    wall_and_floor(ctx, -W, 2 * W, wall_y, H, r, (0.80, 0.84, 0.88), (0.30, 0.32, 0.36), night, planks=False, tiles=True)
    a = {}
    # mirror wall
    box(ctx, W * 0.5 - r * 5.0, wall_y - r * 5.4, r * 10.0, r * 4.0, (0.82, 0.90, 0.96), r, 0.02)
    ctx.set_source_rgba(1, 1, 1, 0.35)
    for k in range(4):
        ctx.move_to(W * 0.5 - r * (4.0 - k * 2.6), wall_y - r * 5.4)
        ctx.line_to(W * 0.5 - r * (3.3 - k * 2.6), wall_y - r * 5.4)
        ctx.line_to(W * 0.5 - r * (4.6 - k * 2.6), wall_y - r * 1.4)
        ctx.line_to(W * 0.5 - r * (5.3 - k * 2.6), wall_y - r * 1.4)
        ctx.close_path()
        ctx.fill()
    box(ctx, -W, wall_y - r * 6.2, 3 * W, r * 0.5, (0.95, 0.55, 0.20), r, 0.0, 0.6)        # orange stripe
    # treadmill
    tx = W * 0.5 - r * 7.0
    ctx.move_to(tx - r * 1.6, wall_y)
    ctx.line_to(tx + r * 1.4, wall_y - r * 0.45)
    ctx.line_to(tx + r * 1.4, wall_y - r * 0.2)
    ctx.line_to(tx - r * 1.6, wall_y + r * 0.1)
    ctx.close_path()
    E.fill_stroke(ctx, (0.25, 0.25, 0.28), r * 0.05)
    line(ctx, [(tx + r * 1.2, wall_y - r * 0.4), (tx + r * 1.0, wall_y - r * 2.6)], (0.60, 0.62, 0.66), r * 0.14)
    box(ctx, tx + r * 0.4, wall_y - r * 2.9, r * 1.1, r * 0.5, (0.35, 0.36, 0.40), r, 0.06)
    # dumbbell rack and a bench
    rx = W * 0.5 + r * 6.5
    box(ctx, rx - r * 1.8, wall_y - r * 1.5, r * 3.6, r * 0.15, (0.50, 0.52, 0.56), r, 0.02)
    for k in range(5):
        for yy in (wall_y - r * 1.65, wall_y - r * 0.75):
            line(ctx, [(rx - r * (1.5 - k * 0.72), yy), (rx - r * (1.0 - k * 0.72), yy)], (0.15, 0.15, 0.18), r * 0.3)
    box(ctx, rx - r * 1.8, wall_y - r * 0.6, r * 3.6, r * 0.15, (0.50, 0.52, 0.56), r, 0.02)
    box(ctx, W * 0.5 + r * 2.5, wall_y - r * 0.95, r * 2.4, r * 0.3, (0.85, 0.30, 0.30), r, 0.1)
    for lx in (W * 0.5 + r * 2.8, W * 0.5 + r * 4.6):
        line(ctx, [(lx, wall_y - r * 0.7), (lx, wall_y)], E.NAVY, r * 0.1)
    plant(ctx, W * 0.5 - r * 9.5, wall_y, r, 1.0)
    a['stand'] = W * 0.5
    return a


def bath(ctx, W, H, gy, r, night, t):
    wall_y = gy - r * 0.45
    wall_and_floor(ctx, -W, 2 * W, wall_y, H, r, (0.80, 0.92, 0.94), (0.92, 0.94, 0.95), night, planks=False, tiles=True)
    a = {}
    ctx.set_source_rgba(1, 1, 1, 0.45)                       # wall tiles
    ctx.set_line_width(r * 0.025)
    y = wall_y - r * 2.8
    while y < wall_y:
        ctx.move_to(-W, y)
        ctx.line_to(2 * W, y)
        y += r * 0.45
    x = -W
    while x < 2 * W:
        ctx.move_to(x, wall_y - r * 2.8)
        ctx.line_to(x, wall_y)
        x += r * 0.45
    ctx.stroke()
    # sink + mirror (anchor)
    mx_ = W * 0.5
    box(ctx, mx_ - r * 1.3, wall_y - r * 5.6, r * 2.6, r * 2.2, (0.78, 0.88, 0.95), r, 0.2)
    ctx.set_source_rgba(1, 1, 1, 0.4)
    ctx.move_to(mx_ - r * 0.6, wall_y - r * 5.5)
    ctx.line_to(mx_ - r * 0.1, wall_y - r * 5.5)
    ctx.line_to(mx_ - r * 0.9, wall_y - r * 3.5)
    ctx.line_to(mx_ - r * 1.2, wall_y - r * 3.7)
    ctx.close_path()
    ctx.fill()
    box(ctx, mx_ - r * 1.2, wall_y - r * 2.2, r * 2.4, r * 0.45, (0.98, 0.98, 0.98), r, 0.15)
    line(ctx, [(mx_, wall_y - r * 1.75), (mx_, wall_y)], (0.98, 0.98, 0.98), r * 0.5)
    line(ctx, [(mx_, wall_y - r * 2.2), (mx_, wall_y - r * 2.55), (mx_ + r * 0.3, wall_y - r * 2.55)], (0.70, 0.72, 0.75), r * 0.08)
    a['mirror'] = mx_
    # bathtub with shower curtain
    bx = W * 0.5 - r * 5.5
    box(ctx, bx - r * 2.2, wall_y - r * 1.4, r * 4.4, r * 1.4, (0.98, 0.98, 0.98), r, 0.35)
    line(ctx, [(bx - r * 2.3, wall_y - r * 5.8), (bx + r * 2.3, wall_y - r * 5.8)], (0.70, 0.72, 0.75), r * 0.07)
    ctx.move_to(bx + r * 0.6, wall_y - r * 5.8)
    for k in range(5):
        ctx.line_to(bx + r * (0.9 + k * 0.3), wall_y - r * (5.8 - 4.2 * (k % 2 == 0) * 0 - 0.0))
    ctx.line_to(bx + r * 2.2, wall_y - r * 1.5)
    ctx.line_to(bx + r * 0.9, wall_y - r * 1.5)
    ctx.close_path()
    E.shaded_fill(ctx, (0.55, 0.80, 0.85), r * 0.05, bx + r * 1.5, wall_y - r * 3.6, r * 0.7, r * 2.1)
    # toilet
    tx = W * 0.5 + r * 4.5
    box(ctx, tx - r * 0.5, wall_y - r * 2.6, r * 1.0, r * 1.2, (0.98, 0.98, 0.98), r, 0.1)
    E.ellipse(ctx, tx, wall_y - r * 1.2, r * 0.85, r * 0.3)
    E.fill_stroke(ctx, (0.98, 0.98, 0.98), r * 0.05)
    ctx.move_to(tx - r * 0.6, wall_y - r * 1.1)
    ctx.line_to(tx + r * 0.6, wall_y - r * 1.1)
    ctx.line_to(tx + r * 0.35, wall_y)
    ctx.line_to(tx - r * 0.35, wall_y)
    ctx.close_path()
    E.fill_stroke(ctx, (0.96, 0.96, 0.96), r * 0.05)
    # towel rail
    line(ctx, [(W * 0.5 + r * 6.5, wall_y - r * 3.6), (W * 0.5 + r * 8.3, wall_y - r * 3.6)], (0.70, 0.72, 0.75), r * 0.07)
    box(ctx, W * 0.5 + r * 6.8, wall_y - r * 3.6, r * 1.1, r * 1.6, (0.95, 0.65, 0.55), r, 0.08)
    door_frame(ctx, W * 0.5 + r * 10.5, wall_y, r)
    a['door'] = W * 0.5 + r * 10.5
    a['door_y'] = wall_y
    a['stand'] = W * 0.5 + r * 1.6
    return a


def meeting(ctx, W, H, gy, r, night, t):
    wall_y = gy - r * 0.45
    wall_and_floor(ctx, -W, 2 * W, wall_y, H, r, (0.88, 0.90, 0.92), (0.45, 0.50, 0.58), night, planks=False, tiles=True)
    a = {}
    window(ctx, W * 0.5 + r * 4.5, wall_y - r * 5.2, r * 4.6, r * 3.0, r, night, curtains=False, view='city')
    # screen with a falling chart
    box(ctx, W * 0.5 - r * 3.2, wall_y - r * 5.6, r * 5.2, r * 3.0, (0.18, 0.18, 0.22), r, 0.04)
    ctx.rectangle(W * 0.5 - r * 3.05, wall_y - r * 5.45, r * 4.9, r * 2.7)
    ctx.set_source_rgb(0.95, 0.97, 0.99)
    ctx.fill()
    for k, hh in enumerate((2.0, 1.6, 1.8, 1.1, 0.6)):
        box(ctx, W * 0.5 - r * (2.6 - k * 0.9), wall_y - r * (2.95 + hh), r * 0.55, r * hh, (0.35, 0.55, 0.85) if k < 3 else (0.90, 0.35, 0.30), r, 0.02, 0.5)
    # long table with chairs behind
    for k in range(-4, 5):
        box(ctx, W * 0.5 + k * r * 1.6 - r * 0.45, wall_y - r * 2.1, r * 0.9, r * 1.2, (0.25, 0.28, 0.35), r, 0.15, 0.8)
    box(ctx, W * 0.5 - r * 8.0, wall_y - r * 1.2, r * 16.0, r * 0.22, (0.55, 0.40, 0.30), r, 0.03)
    for lx in (W * 0.5 - r * 7.0, W * 0.5 + r * 7.0):
        line(ctx, [(lx, wall_y - r * 1.0), (lx, wall_y)], E.NAVY, r * 0.18)
    for k in range(-3, 4):
        box(ctx, W * 0.5 + k * r * 2.2 - r * 0.3, wall_y - r * 1.55, r * 0.6, r * 0.35, (0.98, 0.98, 0.98), r, 0.05, 0.5)
    plant(ctx, W * 0.5 - r * 9.5, wall_y, r, 1.0)
    door_frame(ctx, W * 0.5 - r * 12.0, wall_y, r)
    a['stand'] = W * 0.5
    a['desk'] = W * 0.5
    return a


BUILDERS = {'living': living, 'bedroom': bedroom, 'kitchen': kitchen, 'office': office, 'street': street, 'park': park,
            'cafe': cafe, 'restaurant': restaurant, 'store': store, 'bus': bus, 'class': classroom, 'gym': gym,
            'bath': bath, 'meeting': meeting}


def build(slug, night, W, H, gy, r, t=0.0):
    """Draw the set for a location. Returns (surface covering world x -W..2W, anchors) or None if not drawn yet."""
    fn = BUILDERS.get(slug)
    if not fn:
        return None
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 3 * W, H)
    ctx = cairo.Context(surf)
    ctx.translate(W, 0)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    anchors = fn(ctx, W, H, gy, r, night, t)
    if night:   # evening light: cooler, darker room; indoors the ceiling lights pool warm light down the walls
        ctx.identity_matrix()
        ctx.set_source_rgba(0.10, 0.10, 0.30, 0.18 if slug not in OUTDOOR + ('park',) else 0.24)
        ctx.paint()
        if slug not in OUTDOOR + ('park',):
            for k in range(7):
                x = W * 0.5 + W + (k - 3) * r * 5.0
                g = cairo.RadialGradient(x, 0, 0, x, 0, r * 6.5)
                g.add_color_stop_rgba(0, 1.0, 0.85, 0.55, 0.22)
                g.add_color_stop_rgba(1, 1.0, 0.85, 0.55, 0)
                ctx.arc(x, 0, r * 6.5, 0, 6.3)
                ctx.set_source(g)
                ctx.fill()
    surf.flush()
    anchors['slug'] = slug
    anchors['night'] = night
    return surf, anchors
