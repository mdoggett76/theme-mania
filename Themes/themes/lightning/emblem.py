"""Lightning's Start emblem (START_EMBLEM = "bolt"): a forked bolt of lightning striking out of a violet storm cloud.

engine/generate.py calls draw() for the Start button (48 px tile, 100/150/200 %), the labelled Start button, the
128 px logo, the skin's loading splash and the Edge theme's icon. c is a generate.Canvas; cx, cy, r are in its
logical pixels; state is "normal", "hover" or "pressed".
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from palette import GRAD_END, GRAD_END_HI, GRAD_END_LO, GREEN, GREEN_HI, GREEN_LO, RED_HI  # noqa: E402

W = (255, 255, 255, 255)
# the bolt, in units of the emblem radius (y down): top slab, the kink, the long lower blade to the tip
BOLT = [(0.16, -0.98), (-0.56, 0.14), (-0.08, 0.14), (-0.34, 1.02), (0.60, -0.20), (0.10, -0.20), (0.50, -0.98)]
# the bright core: the same bolt drawn thinner, a little up and left (the lit edge)
CORE = [(0.22, -0.80), (-0.30, 0.04), (0.04, 0.04), (-0.14, 0.62), (0.36, -0.10), (-0.02, -0.10), (0.34, -0.80)]
# the storm cloud behind the top of the bolt: (x, y, radius)
CLOUD = [(-0.62, -0.50, 0.30), (-0.22, -0.70, 0.38), (0.30, -0.66, 0.40), (0.70, -0.44, 0.28), (0.04, -0.42, 0.34)]


def draw(c, cx, cy, r, state, ring_w=2.2):
    top, bot = {"pressed": (GREEN, GREEN_LO), "hover": ((255, 252, 214), GREEN_HI)}.get(state, (GREEN_HI, GREEN))
    c0, c1 = {"pressed": (GRAD_END, GRAD_END_LO), "hover": (RED_HI, GRAD_END_HI)}.get(state, (GRAD_END_HI, GRAD_END))
    s = r * 1.04
    P = lambda pts: [(cx + x * s, cy + y * s) for x, y in pts]  # noqa: E731

    def cloud(m, grow=0.0):
        for x, y, k in CLOUD:
            k = k * s + grow / 2
            m.ellipse(cx + x * s - k, cy + y * s - k, cx + x * s + k, cy + y * s + k, fill=W)
        m.rrect(cx - 0.84 * s - grow / 2, cy - 0.5 * s, cx + 0.9 * s + grow / 2, cy - 0.16 * s + grow / 2, 0.16 * s, fill=W)

    def bolt(m, grow=0.0):
        m.polygon(P(BOLT), fill=W, outline=W, width=0.6 + grow)

    c.grad_shape(lambda m: cloud(m, ring_w * 1.2), (5, 4, 18), (5, 4, 18), "v", opacity=150)        # soft dark outline
    c.grad_shape(cloud, c0, c1, "v", sharp=1.1, bbox=(cx - s, cy - s * 1.1, cx + s, cy - s * 0.1))  # violet storm cloud
    c.grad_shape(lambda m: bolt(m, ring_w * 1.5), (5, 4, 18), (5, 4, 18), "v", opacity=190)         # the bolt's dark edge
    c.grad_shape(bolt, top, bot, "v", sharp=1.1, bbox=(cx - s, cy - s, cx + s, cy + s))             # the bolt
    c.grad_shape(lambda m: m.polygon(P(CORE), fill=W), (255, 255, 244), top, "v", opacity=170,
                 bbox=(cx - s, cy - s, cx + s, cy + s * 0.7))                                       # white-hot core
