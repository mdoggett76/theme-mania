"""Eclipse's Start emblem (START_EMBLEM = "eclipse"): the Moon's black disc in front of the Sun, with the corona's
streamers around it, a bright inner ring and the diamond ring's bead of sunlight on the upper-left limb.

engine/generate.py calls draw() for the Start button (48 px tile, 100/150/200 %), the labelled Start button, the
128 px logo, the skin's loading splash and the Edge theme's icon. c is a generate.Canvas; cx, cy, r are in its
logical pixels; state is "normal", "hover" or "pressed".
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from palette import GRAD_END, GRAD_END_HI, GRAD_END_LO, GREEN, GREEN_HI, GREEN_LO  # noqa: E402

W = (255, 255, 255, 255)
MOON = 0.60                       # the Moon's radius, in units of the emblem radius
BEAD = math.radians(222)          # where the diamond sits on the limb (upper left)
# corona streamers: (angle in degrees, length beyond the limb, half width in degrees); the two long ones lie along one
# axis like the Sun's equatorial streamers, the shorter ones fill in between
RAYS = [(-20, 0.46, 18), (160, 0.46, 18), (35, 0.34, 15), (215, 0.30, 15), (100, 0.30, 14), (280, 0.30, 14),
        (68, 0.2, 11), (248, 0.2, 11), (-58, 0.24, 12), (128, 0.22, 11), (190, 0.18, 10), (6, 0.18, 10)]


def draw(c, cx, cy, r, state, ring_w=2.2):
    hot, warm = {"pressed": (GREEN, GRAD_END_LO), "hover": ((255, 250, 226), GRAD_END_HI)}.get(state, (GREEN_HI, GRAD_END))
    ring = {"pressed": GREEN_LO, "hover": (255, 252, 236)}.get(state, GREEN_HI)
    bead = {"pressed": GREEN_HI}.get(state, (255, 255, 246))
    s = r * 1.0
    box = (cx - s * 1.05, cy - s * 1.05, cx + s * 1.05, cy + s * 1.05)

    def disc(m, k):
        m.ellipse(cx - k * s, cy - k * s, cx + k * s, cy + k * s, fill=W)

    def rays(m, grow=0.0):
        for a, ln, hw in RAYS:
            a0, a1, am = math.radians(a - hw), math.radians(a + hw), math.radians(a)
            k0, k1 = MOON * 0.96, MOON + ln + grow
            m.polygon([(cx + k0 * s * math.cos(a0), cy + k0 * s * math.sin(a0)),
                       (cx + k1 * s * math.cos(am), cy + k1 * s * math.sin(am)),
                       (cx + k0 * s * math.cos(a1), cy + k0 * s * math.sin(a1))], fill=W)

    c.grad_shape(lambda m: (rays(m, 0.06), disc(m, MOON + 0.16)), (10, 5, 2), (10, 5, 2), "v", opacity=120)  # dark edge
    c.grad_shape(lambda m: disc(m, MOON + 0.4), hot, warm, "d", opacity=38, bbox=box)                 # soft corona glow,
    c.grad_shape(lambda m: disc(m, MOON + 0.24), hot, warm, "d", opacity=70, bbox=box)                # brighter near the limb
    c.grad_shape(rays, hot, warm, "d", sharp=1.2, opacity=235, bbox=box)                              # streamers
    c.grad_shape(lambda m: disc(m, MOON + 0.1), ring, hot, "d", bbox=box)                            # bright inner ring
    c.grad_shape(lambda m: disc(m, MOON), (16, 11, 8), (2, 2, 3), "d", bbox=box)                      # the Moon
    bx, by = cx + (MOON + 0.05) * s * math.cos(BEAD), cy + (MOON + 0.05) * s * math.sin(BEAD)

    def diamond(m):
        k = 0.17 * s
        m.ellipse(bx - k, by - k, bx + k, by + k, fill=W)
        for a, ln in ((0, 0.46), (math.pi / 2, 0.46), (math.pi, 0.46), (-math.pi / 2, 0.46)):
            ux, uy = math.cos(a), math.sin(a)                                          # a four-point sparkle
            px, py = -uy * 0.07 * s, ux * 0.07 * s
            m.polygon([(bx + px, by + py), (bx + ux * ln * s, by + uy * ln * s), (bx - px, by - py)], fill=W)
    c.grad_shape(lambda m: m.ellipse(bx - 0.3 * s, by - 0.3 * s, bx + 0.3 * s, by + 0.3 * s, fill=W),
                 hot, hot, "v", opacity=80)                                                           # the bead's glow
    c.grad_shape(diamond, bead, bead, "v")                                                            # the diamond
