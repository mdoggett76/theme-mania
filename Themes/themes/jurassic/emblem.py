"""Jurassic's Start emblem: a long-necked sauropod in front of a low red sun (engine/generate.py emblem() calls draw()).

The animal is the theme's light green shading to amber yellow along the signature gradient; the sun behind it is the
close red, so the three colours of the brief are all in the mark. Normal / hover / pressed use the palette's
plain / _HI / _LO colours, as the other themes' emblems do.
"""
import math

import palette as P

W = (255, 255, 255, 255)

# the back line from tail tip to head, as (x, y, half-thickness) in units of the emblem radius; x right, y down
SPINE = [(-1.0, 0.56, 0.015), (-0.86, 0.5, 0.045), (-0.7, 0.4, 0.085), (-0.54, 0.3, 0.17), (-0.36, 0.25, 0.27),
         (-0.16, 0.24, 0.3), (0.02, 0.22, 0.27), (0.17, 0.12, 0.19), (0.29, -0.04, 0.125), (0.39, -0.24, 0.095),
         (0.47, -0.44, 0.08), (0.54, -0.62, 0.07), (0.62, -0.77, 0.065)]
HEAD = (0.79, -0.8, 0.175, 0.105)                                              # an ellipse: centre x, y, radii
LEGS = [(-0.45, 0.4, -0.48, 0.92, 0.1), (-0.31, 0.44, -0.3, 0.87, 0.09),       # hind pair (x0, y0, x1, y1, half-width)
        (0.06, 0.38, 0.05, 0.87, 0.085), (0.18, 0.3, 0.22, 0.92, 0.09)]        # fore pair; the far legs are shorter


def _smooth(pts, sub=6):
    """Catmull-Rom through the points, so the back and belly are curves, not corners"""
    out = []
    for i in range(len(pts) - 1):
        p0, p1, p2, p3 = pts[max(0, i - 1)], pts[i], pts[i + 1], pts[min(len(pts) - 1, i + 2)]
        for k in range(sub):
            t = k / sub
            out.append(tuple(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3)
                             for a, b, c, d in zip(p0, p1, p2, p3)))
    return out + [pts[-1]]


def _a(col, a):
    return tuple(col[:3]) + (int(a),)


def _outline():
    """the body's outline from the spine: one side out, the other side back"""
    up, down = [], []
    sp = _smooth(SPINE)
    for i, (x, y, h) in enumerate(sp):
        x0, y0 = sp[max(0, i - 1)][:2]
        x1, y1 = sp[min(len(sp) - 1, i + 1)][:2]
        n = math.hypot(x1 - x0, y1 - y0)
        nx, ny = (y1 - y0) / n, -(x1 - x0) / n                 # unit normal, pointing "up" (to the animal's back)
        up.append((x + nx * h, y + ny * h))
        down.append((x - nx * h, y - ny * h))
    return up + list(reversed(down))


def draw(c, cx, cy, r, state, ring_w=2.2):
    g0, g1 = {"pressed": (P.GREEN_LO, P.GRAD_END_LO), "hover": (P.GREEN_HI, P.GRAD_END_HI)}.get(state, (P.GREEN, P.GRAD_END))
    sun0, sun1 = {"pressed": (P.RED_LO, P.RED_LO), "hover": (P.RED_HI, P.RED)}.get(state, (P.RED, P.RED_LO))
    s = r * 1.04
    X = lambda x: cx + x * s                      # noqa: E731
    Y = lambda y: cy + y * s                      # noqa: E731
    body = [(X(x), Y(y)) for x, y in _outline()]
    hx, hy, ha, hb = HEAD

    def animal(m, grow=0.0):
        m.polygon(body, fill=W, outline=W, width=0.8 + grow)
        m.ellipse(X(hx - ha) - grow / 2, Y(hy - hb) - grow / 2, X(hx + ha) + grow / 2, Y(hy + hb) + grow / 2, fill=W)
        for x0, y0, x1, y1, h in LEGS:
            m.line([(X(x0), Y(y0)), (X(x1), Y(y1))], W, 2 * h * s + grow)

    sr = 0.6                                                                                  # the low sun
    sun = (X(-0.14 - sr), Y(-0.2 - sr), X(-0.14 + sr), Y(-0.2 + sr))
    c.grad_shape(lambda m: m.ellipse(sun[0] - ring_w * 0.6, sun[1] - ring_w * 0.6, sun[2] + ring_w * 0.6, sun[3] + ring_w * 0.6,
                                     fill=W), (5, 8, 4), (5, 8, 4), "v", opacity=150)
    c.grad_shape(lambda m: m.ellipse(*sun, fill=W), sun0, sun1, "v", bbox=sun)
    c.grad_shape(lambda m: animal(m, ring_w * 1.5), (5, 8, 4), (5, 8, 4), "v", opacity=190)      # soft dark outline
    c.grad_shape(animal, g0, g1, "d", sharp=1.2, bbox=(cx - s, cy - s, cx + s, cy + s))
    k = max(0.5, s * 0.035)                                                                   # eye
    c.ellipse(X(0.83) - k, Y(-0.83) - k, X(0.83) + k, Y(-0.83) + k, fill=_a(P.BG_0, 235))
