"""Mountains' Start emblem (START_EMBLEM = "peak"): a steep snow-capped peak with a lower shoulder peak, lit from the
left with a blue shadow face, standing above a band of white cloud (the backdrop's summit above the cloud sea).

engine/generate.py calls draw() for the Start button (48 px tile, 100/150/200 %), the labelled Start button, the
128 px logo, the skin's loading splash and the Edge theme's icon. c is a generate.Canvas; cx, cy, r are in its
logical pixels; state is "normal", "hover" or "pressed".
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from palette import GRAD_END, GRAD_END_HI, GRAD_END_LO, RED, RED_HI  # noqa: E402

W = (255, 255, 255, 255)
# all in units of the emblem radius, y down
APEX, FOOT_L, FOOT_R, RIDGE = (0.14, -0.98), (-0.86, 0.80), (1.0, 0.80), (0.30, 0.80)
LIT = [APEX, FOOT_L, RIDGE]                                # the sunlit west face
SHADE = [APEX, RIDGE, FOOT_R]                              # the shadow face
SNOW_LIT = [APEX, (-0.33, -0.14), (-0.17, -0.27), (-0.07, 0.02), (0.07, -0.2), (0.2, 0.06), (0.19, -0.3)]
SNOW_SHADE = [APEX, (0.19, -0.3), (0.2, 0.06), (0.33, -0.2), (0.45, -0.02), (0.56, -0.24)]
SHOULDER = [(-0.56, -0.2), (-1.0, 0.80), (-0.02, 0.80)]    # the lower peak in front, on the left
SHOULDER_SNOW = [(-0.56, -0.2), (-0.74, 0.2), (-0.62, 0.1), (-0.54, 0.26), (-0.44, 0.08), (-0.36, 0.2)]
CLOUDS = [(-0.72, 0.80, 0.26), (-0.3, 0.72, 0.30), (0.16, 0.80, 0.26), (0.56, 0.72, 0.30), (0.9, 0.82, 0.22)]


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a[:3], b[:3]))


def draw(c, cx, cy, r, state, ring_w=2.2):
    tone = {"pressed": lambda col: _mix(col, (8, 14, 30), 0.26), "hover": lambda col: _mix(col, (255, 255, 255), 0.22)
            }.get(state, lambda col: tuple(col[:3]))
    s = r * 1.0
    P = lambda pts: [(cx + x * s, cy + y * s) for x, y in pts]  # noqa: E731
    box = (cx - s, cy - s, cx + s, cy + s)

    def clouds(m, grow=0.0):
        for x, y, k in CLOUDS:
            k = k * s + grow / 2
            m.ellipse(cx + x * s - k, cy + y * s - k, cx + x * s + k, cy + y * s + k, fill=W)
        m.rrect(cx - 0.98 * s - grow / 2, cy + 0.74 * s, cx + 1.1 * s + grow / 2, cy + 1.04 * s + grow / 2, 0.14 * s, fill=W)

    def massif(m, grow=0.0):
        for pts in (LIT, SHADE, SHOULDER):
            m.polygon(P(pts), fill=W, outline=W, width=0.6 + grow)

    def fill(pts, c0, c1, along="v"):
        c.grad_shape(lambda m: m.polygon(P(pts), fill=W), tone(c0), tone(c1), along, sharp=1.1, bbox=box)

    c.grad_shape(lambda m: (massif(m, ring_w * 1.5), clouds(m, ring_w * 1.2)), (3, 7, 18), (3, 7, 18), "v", opacity=170)
    fill(SHADE, GRAD_END_HI, GRAD_END_LO)                          # shadow face: alpine blue, deeper lower down
    fill(LIT, (210, 224, 246), RED)                                # sunlit face: pale rock and snow to sky blue
    fill(SNOW_SHADE, (188, 210, 248), RED_HI)                      # the snow cap in shadow
    fill(SNOW_LIT, (255, 255, 255), (244, 248, 255))               # the snow cap in the sun
    fill(SHOULDER, _mix(GRAD_END_HI, RED_HI, 0.5), GRAD_END)       # the shoulder peak
    fill(SHOULDER_SNOW, (255, 255, 255), (226, 236, 252))
    c.grad_shape(clouds, tone((255, 255, 255)), tone((206, 222, 246)), "v", opacity=244,
                 bbox=(cx - s, cy + 0.46 * s, cx + s, cy + 1.04 * s))                             # the cloud sea
