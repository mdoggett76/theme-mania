"""Everything on the showground that is not the tent or a ride: light poles with string lights and bunting, the
ticket booth, circus wagons, popcorn cart, crates and barrels, the banner line, the stalls of the midway, trees,
escaping balloons, searchlights, and the placeholder mannequins on the performers' walk paths."""
import math

import bpy
import numpy as np

import kit as K
import layout as L
import mats as M
import tent as T
from meshkit import MB, along, catenary

N = K.N
TAU = 2 * math.pi


class Pal:
    """materials by name -> slot index, made on first use"""
    DEFS = {
        "red": lambda: M.paint("RedPaint", M.RED, rough=0.4),
        "deep": lambda: M.paint("ArchDeepRed", M.DEEP_RED, rough=0.45, dirt=0.3),
        "yellow": lambda: M.paint("YellowPaint", M.YELLOW, rough=0.4),
        "orange": lambda: M.paint("OrangePaint", M.ORANGE, rough=0.4),
        "cream": lambda: M.paint("ArchCream", M.CREAM, rough=0.45, dirt=0.35),
        "white": lambda: M.paint("PolePaint", M.WHITE, rough=0.45, dirt=0.4),
        "gold": lambda: M.paint("GoldPaint", M.GOLD, rough=0.3, metal=0.8, dirt=0.25),
        "teal": lambda: M.paint("TealPaint", M.TEAL, rough=0.4),
        "blue": lambda: M.paint("BluePaint", M.BLUE, rough=0.4),
        "wood": lambda: M.wood("PlankWood"),
        "crate": lambda: M.wood("CrateWood", (0.30, 0.19, 0.09)),
        "dark": lambda: M.flat("Dark", M.DARK, rough=0.8),
        "steel": lambda: M.paint("Steel", M.STEEL, rough=0.35, metal=0.9, dirt=0.3),
        "iron": lambda: M.paint("Stake", (0.10, 0.08, 0.07), rough=0.6, metal=0.6),
        "rope": lambda: M.flat("Rope", (0.42, 0.33, 0.20), rough=0.9),
        "wire": lambda: M.flat("Wire", (0.02, 0.02, 0.02), rough=0.6),
        "rubber": lambda: M.flat("Rubber", (0.015, 0.015, 0.015), rough=0.85),
        "glass": lambda: M.glow("LitGlass", (1.0, 0.62, 0.26), 0.35),
        "window": lambda: M.glow("LitWindow", (1.0, 0.55, 0.2), 1.6),
        "signface": lambda: M.glow("SignFace", (1.0, 0.50, 0.12), 3.0),
        "b_warm": lambda: M.bulb("BulbWarm", M.WARM, 60.0),
        "b_chase": lambda: M.bulb("BulbWarmChase", M.WARM, 60.0, "chase", k=10, duty=0.7, low=0.25),
        "b_twinkle": lambda: M.bulb("BulbWarmTwinkle", M.WARM, 70.0, "twinkle", k=8),
        "b_amber": lambda: M.bulb("BulbAmberChase", M.AMBER, 55.0, "chase", k=12, duty=0.6, low=0.2),
        "b_red": lambda: M.bulb("BulbRedSteady", M.HOT_RED, 45.0),
        "b_string": lambda: M.bulb("BulbString", (1.0, 0.58, 0.20), 55.0, "twinkle", k=3),
        "b_yellow": lambda: M.bulb("BulbYellow", (1.0, 0.78, 0.10), 50.0, "chase", k=6, duty=0.5, low=0.3),
        "c_redcream": lambda: M.canvas("AwningRedCream", M.RED, M.CREAM, trans=0.3, dirt=0.4),
        "c_yellowred": lambda: M.canvas("AwningYellowRed", M.YELLOW, M.RED, trans=0.3, dirt=0.4),
        "c_orangecream": lambda: M.canvas("AwningOrangeCream", M.ORANGE, M.CREAM, trans=0.3, dirt=0.4),
        "c_red": lambda: M.canvas("FlagRed", M.RED, M.RED, trans=0.25, seam=False, dirt=0.15),
        "c_yellow": lambda: M.canvas("FlagYellow", M.YELLOW, M.YELLOW, trans=0.25, seam=False, dirt=0.15),
        "c_orange": lambda: M.canvas("FlagOrange", M.ORANGE, M.ORANGE, trans=0.25, seam=False, dirt=0.15),
        "c_cream": lambda: M.canvas("FlagCream", M.CREAM, M.CREAM, trans=0.25, seam=False, dirt=0.15),
        "banner": lambda: banner_material("Banner"),
        "toy1": lambda: M.flat("Toy1", (0.85, 0.10, 0.25), rough=0.9),
        "toy2": lambda: M.flat("Toy2", (0.95, 0.65, 0.05), rough=0.9),
        "toy3": lambda: M.flat("Toy3", (0.10, 0.45, 0.75), rough=0.9),
        "toy4": lambda: M.flat("Toy4", (0.85, 0.82, 0.75), rough=0.9),
        "popcorn": lambda: M.flat("Popcorn", (0.95, 0.80, 0.42), rough=0.9, emit=0.6),
        "hay": lambda: M.paint("Hay", (0.45, 0.33, 0.12), rough=0.95, dirt=0.5, scale=8.0, bump=0.5),
        "foliage": lambda: M.foliage("Foliage"),
        "trunk": lambda: M.flat("Trunk", (0.03, 0.022, 0.016), rough=0.9),
        "balloon_r": lambda: M.flat("BalloonRed", (0.75, 0.02, 0.02), rough=0.25, emit=0.25),
        "balloon_y": lambda: M.flat("BalloonYellow", (0.9, 0.6, 0.03), rough=0.25, emit=0.25),
        "balloon_o": lambda: M.flat("BalloonOrange", (0.9, 0.25, 0.02), rough=0.25, emit=0.25),
        "grass_green": lambda: M.flat("GrassGreen", (0.05, 0.085, 0.02), rough=0.7),
        "grass_mid": lambda: M.flat("GrassMid", (0.085, 0.10, 0.03), rough=0.7),
        "grass_dry": lambda: M.flat("GrassDry", (0.17, 0.14, 0.05), rough=0.8),
        "straw": lambda: M.flat("Straw", (0.42, 0.31, 0.13), rough=0.8),
        "mannequin": lambda: M.flat("Mannequin", (0.62, 0.58, 0.52), rough=0.6),
    }

    def __init__(self):
        self.names, self.mats = {}, []

    def __call__(self, name):
        if name not in self.names:
            self.names[name] = len(self.mats)
            self.mats.append(self.DEFS[name]())
        return self.names[name]


def gh(x, y):
    return L.ground_height(x, y)


def place(mb, name, pal, loc, rz=0.0, flutter=False, coll=None):
    o = mb.to_object(name, pal.mats, collection=coll)
    o.location = (loc[0], loc[1], gh(loc[0], loc[1]) + (loc[2] if len(loc) > 2 else 0.0))
    o.rotation_euler = (0, 0, rz)
    if flutter:
        K.add_flutter(o)
    return o


def to_world(loc, rz, p):
    c, s = math.cos(rz), math.sin(rz)
    return (loc[0] + p[0] * c - p[1] * s, loc[1] + p[0] * s + p[1] * c, gh(loc[0], loc[1]) + p[2])


def banner_material(name):
    """a painted sideshow banner: cream field, red border, a coloured disc with rays. Four designs by UV tile (u)."""
    m, nt = M.B.node_mat(name)
    s = M.S(nt)
    b = nt.nodes["Principled BSDF"]
    uv = s.n("ShaderNodeTexCoord").outputs["UV"]
    u, v, _ = s.sep(uv)
    tile = s.m("FLOOR", u)
    fu = s.m("FRACT", u)
    cx, cy = s.m("SUBTRACT", fu, 0.5), s.m("MULTIPLY", s.m("SUBTRACT", v, 0.56), 1.45)
    r = s.m("SQRT", s.m("ADD", s.m("MULTIPLY", cx, cx), s.m("MULTIPLY", cy, cy)))
    ang = s.m("ARCTAN2", cy, cx)
    rays = s.m("GREATER_THAN", s.m("SINE", s.m("MULTIPLY", ang, 14.0)), 0.0)
    hue = M.mix(s, s.m("GREATER_THAN", s.m("FRACT", s.m("MULTIPLY", tile, 0.5)), 0.25), (0.75, 0.30, 0.03), (0.03, 0.22, 0.26))
    field = M.mix(s, s.m("MULTIPLY", rays, M.ss(s, r, 0.2, 0.25)), M.CREAM, (0.82, 0.52, 0.10))
    col = M.mix(s, s.m("LESS_THAN", r, 0.23), field, hue)
    col = M.mix(s, s.m("LESS_THAN", r, 0.12), col, (0.8, 0.62, 0.3))
    # a scroll band low down and a red border
    band = s.m("MULTIPLY", s.m("GREATER_THAN", v, 0.08), s.m("LESS_THAN", v, 0.2))
    col = M.mix(s, band, col, M.RED)
    bx = s.m("ABSOLUTE", cx)
    border = s.m("MAXIMUM", s.m("GREATER_THAN", bx, 0.44), s.m("MAXIMUM", s.m("LESS_THAN", v, 0.035), s.m("GREATER_THAN", v, 0.965)))
    col = M.mix(s, border, col, M.DEEP_RED)
    p = s.n("ShaderNodeTexCoord").outputs["Object"]
    n1 = M.noise(s, p, 1.2, 5.0, 0.6)
    col = M.mix(s, s.m("MULTIPLY", M.ss(s, n1, 0.4, 0.8), 0.45), col, (0.06, 0.04, 0.03))
    s.link(col, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.8
    return m


# ------------------------------------------------------------------ worn ground and grass
def _sm(x, a, b):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def wear(x, y):
    """how worn the ground is at (x, y): 0 = meadow grass, 1 = bare earth and sawdust. The ground mesh carries this as
    the attribute 'wear' (its material reads it) and the grass tufts grow only where it is low."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    n1 = 1.5 * np.sin(x * 0.31 + y * 0.17) + 1.0 * np.sin(x * 0.13 - y * 0.29 + 2.0) + 0.6 * np.sin(x * 0.71 + y * 0.53 + 1.0)
    n2 = 1.2 * np.sin(x * 0.23 - y * 0.41 + 4.0) + 0.7 * np.sin(x * 0.59 + y * 0.67)
    prom = 1 - _sm(np.abs(y + 0.45 * n1 - L.PROMENADE_Y), L.PROMENADE_HALF - 1.0, L.PROMENADE_HALF + 1.2)
    way = (1 - _sm(np.abs(x + 0.5 * n2 - L.ENTRANCE_X), 2.6, 5.0)) * _sm(y, 14, 18) * (1 - _sm(y, 36, 38))
    court = (1 - _sm(y + n1, 27, 33)) * _sm(y + n1, 9.5, 12.5) * (0.45 + 0.2 * np.sin(x * 0.4 + n2))
    midway = _sm(x + n2, 9, 13) * (1 - _sm(x + n2, 23, 27)) * _sm(y, 24, 30) * 0.85
    far = _sm(y, 55, 75) * 0.75
    return np.clip(np.maximum.reduce([prom, way, court, midway, far]), 0, 1)


def grass(rnd):
    """tufts of meadow grass where the ground is not worn bare, near enough to the camera to be seen as blades"""
    pal = Pal()
    mb = MB()
    n = 150000
    x, y = rnd.uniform(-36, 36, n), 8.6 + 28.0 * rnd.random(n) ** 1.6
    w = wear(x, y)
    keep = rnd.random(n) < np.clip(1.0 - w / 0.5, 0, 1) ** 1.2
    inside_tent = (np.abs(x - L.TENT_C[0]) < L.TENT_L / 2 + L.TENT_R) & (y > L.ENTRANCE_Y - 0.3)
    keep &= ~inside_tent
    x, y, w = x[keep], y[keep], w[keep]
    m = len(x)
    z = np.array([gh(a, b) for a, b in zip(x, y)])
    nb = 5
    ang = rnd.random((m, nb)) * TAU
    lean = rnd.uniform(0.02, 0.13, (m, nb))
    hgt = rnd.uniform(0.05, 0.19, (m, nb)) * (1.0 - 0.9 * w[:, None]) * rnd.uniform(0.6, 1.25, (m, 1))
    wid = rnd.uniform(0.008, 0.016, (m, nb))
    rx = x[:, None] + rnd.normal(0, 0.06, (m, nb))
    ry = y[:, None] + rnd.normal(0, 0.06, (m, nb))
    ca, sa = np.cos(ang), np.sin(ang)
    V = np.zeros((m, nb, 3, 3))
    V[..., 0, 0], V[..., 0, 1], V[..., 0, 2] = rx - sa * wid, ry + ca * wid, z[:, None]
    V[..., 1, 0], V[..., 1, 1], V[..., 1, 2] = rx + sa * wid, ry - ca * wid, z[:, None]
    V[..., 2, 0], V[..., 2, 1], V[..., 2, 2] = rx + ca * lean, ry + sa * lean, z[:, None] + hgt
    kind = rnd.random(m)
    for sel, mat in ((kind < 0.45, "grass_green"), ((kind >= 0.45) & (kind < 0.8), "grass_mid"), (kind >= 0.8, "grass_dry")):
        Vs = V[sel].reshape(-1, 3)
        mb.add(Vs, np.arange(len(Vs)).reshape(-1, 3), pal(mat))
    # straw and wood shavings lying on the worn ground
    ns = 26000
    x, y = rnd.uniform(-30, 30, ns), 9.0 + 19.0 * rnd.random(ns) ** 1.3
    ok = rnd.random(ns) < wear(x, y)
    x, y = x[ok], y[ok]
    k = len(x)
    z = np.array([gh(a, b) for a, b in zip(x, y)]) + 0.006
    a = rnd.random(k) * TAU
    ln, wd = rnd.uniform(0.05, 0.22, k), rnd.uniform(0.004, 0.009, k)
    dx, dy = np.cos(a) * ln / 2, np.sin(a) * ln / 2
    ox, oy = -np.sin(a) * wd, np.cos(a) * wd
    Q = np.stack([np.stack([x - dx - ox, y - dy - oy, z], 1), np.stack([x + dx - ox, y + dy - oy, z + rnd.uniform(0, 0.02, k)], 1),
                  np.stack([x + dx + ox, y + dy + oy, z + 0.004], 1), np.stack([x - dx + ox, y - dy + oy, z], 1)], 1).reshape(-1, 3)
    mb.add(Q, np.arange(len(Q)).reshape(-1, 4), pal("straw"))
    o = mb.to_object("GrassTufts", pal.mats)
    o.visible_shadow = False
    print(f"grass: {m} tufts, {k} straws")


# ------------------------------------------------------------------ light poles, strings, bunting
POLES = [(-18.5, 22.6), (-1.0, 21.8), (12.7, 21.4), (23.5, 23.6), (-29.0, 25.0), (10.5, 33.0), (13.0, 44.0), (11.5, 57.0)]
POLE_H = 6.6


def poles_and_strings(rnd):
    pal = Pal()
    mb = MB()
    tops = []
    for i, (x, y) in enumerate(POLES):
        z = gh(x, y)
        n = 11
        for k in range(n):                                              # barber-pole bands
            mb.cyl((x, y, z + POLE_H * k / n), (x, y, z + POLE_H * (k + 1) / n), 0.075, None, 10, pal("red" if k % 2 == 0 else "white"), caps=False)
        mb.cyl((x, y, z), (x, y, z + 0.5), 0.14, 0.1, 10, pal("deep"))
        mb.sphere((x, y, z + POLE_H + 0.12), 0.16, 12, 7, pal("gold"))
        # a flood lamp on a short arm, pointing down at the ground in front of the pole
        mb.cyl((x, y, z + POLE_H - 0.5), (x, y - 0.5, z + POLE_H - 0.35), 0.03, None, 6, pal("iron"))
        mb.lathe([(0.05, 0.12), (0.2, 0.0), (0.21, -0.03)], (x, y - 0.5, z + POLE_H - 0.42), 12, pal("iron"))
        mb.sphere((x, y - 0.5, z + POLE_H - 0.45), 0.11, 10, 6, pal("glass"), scale=(1, 1, 0.5))
        tops.append(np.array([x, y, z + POLE_H - 0.1]))
        K.lamp(f"PoleFlood{i}", (x, y - 0.5, z + POLE_H - 0.6), 1500 if y < 30 else 1100, (1.0, 0.63, 0.27), spot=105, blend=0.9,
               aim=(x, y - 1.6, z), size=0.25)
    # strings of lights: pole to pole across the forecourt, king poles down to the poles, across the midway
    kp = [T.wpos((px, 0.0), T.HP + 2.6) for px in T.POLES_X]
    runs = [(tops[4], tops[0], 1.3), (tops[0], tops[1], 1.5), (tops[1], tops[2], 1.2), (tops[2], tops[3], 1.2),
            (kp[0], tops[4], 2.6), (kp[1], tops[0], 2.8), (kp[2], tops[1], 2.8), (kp[3], tops[2], 3.0), (kp[3], tops[5], 1.6),
            (tops[2], tops[5], 1.1), (tops[5], tops[6], 0.9), (tops[6], tops[7], 1.3), (tops[3], tops[6], 1.6)]
    for a, b, sag in runs:
        K.string_lights(mb, a, b, sag, pal("b_string"), pal("wire"), step=0.5, r=0.05, ph0=rnd.random(), ph_step=0.37)
    # bunting below some of the strings
    bm = [pal("c_red"), pal("c_yellow"), pal("c_orange"), pal("c_cream")]
    for a, b, sag in ((tops[0], tops[1], 2.2), (tops[1], tops[2], 1.9), (tops[2], tops[3], 1.9), (tops[4], tops[0], 2.0)):
        K.bunting(mb, a - [0, 0, 1.0], b - [0, 0, 1.0], sag, bm, rnd, line_mat=pal("rope"))
    o = mb.to_object("PolesAndStrings", pal.mats)
    K.add_flutter(o)


# ------------------------------------------------------------------ wheels and wagons
def wheel(mb, pal, c, r, axis_y=True, spokes=12, cols=("yellow", "red")):
    """a sunburst wagon wheel standing in the x-z plane at c"""
    c = np.asarray(c, float)
    th = np.linspace(0, TAU, 33)[:-1]
    rim = np.stack([c[0] + r * np.cos(th), np.full(32, c[1]), c[2] + r * np.sin(th)], 1)
    mb.tube(rim, 0.055, 6, pal(cols[1]), closed=True)
    rim2 = np.stack([c[0] + (r + 0.05) * np.cos(th), np.full(32, c[1]), c[2] + (r + 0.05) * np.sin(th)], 1)
    mb.tube(rim2, 0.03, 6, pal("iron"), closed=True)
    for k in range(spokes):
        a = k * TAU / spokes
        d = np.array([math.cos(a), 0, math.sin(a)])
        mb.beam(c + d * 0.1, c + d * (r - 0.04), 0.075, 0.05, pal(cols[k % 2]), up=(0, 1, 0))
    mb.cyl(c - [0, 0.11, 0], c + [0, 0.11, 0], 0.13, None, 12, pal("gold"))


def wagon(name, loc, rz, kind, rnd, length=6.0):
    """a circus wagon (local: length along x, front side at -y). kind 'cage' has bars and a dark inside; 'band' has
    painted sunburst panels."""
    pal = Pal()
    mb = MB()
    Wd, H, floor = 2.3, 2.25, 0.95
    hl = length / 2
    body_c = pal("red") if kind == "cage" else pal("teal")
    # chassis and floor
    mb.box((0, 0, floor - 0.1), (length, Wd, 0.2), 0, pal("deep"))
    for sx in (-1, 1):
        for sy in (-1, 1):
            wheel(mb, pal, (sx * (hl - 1.05), sy * (Wd / 2 + 0.1), 0.62), 0.62)
        mb.cyl((sx * (hl - 1.05), -Wd / 2 - 0.1, 0.62), (sx * (hl - 1.05), Wd / 2 + 0.1, 0.62), 0.05, None, 8, pal("iron"))
    # skirt boards between and beyond the wheels (scalloped lower edge)
    for sy in (-1, 1):
        n = 41
        P = np.zeros((n, 2, 3))
        for i in range(n):
            t = i / (n - 1)
            x = -hl + length * t
            lobe = abs(math.sin(t * math.pi * 6))
            P[i, 0], P[i, 1] = (x, sy * (Wd / 2 + 0.02), floor - 0.2), (x, sy * (Wd / 2 + 0.02), 0.13 + 0.13 * lobe)
        mb.grid(P, pal("yellow"), False)
    if kind == "cage":
        mb.box((0, 0.55, floor + H / 2), (length - 0.3, 1.1, H - 0.1), 0, pal("dark"))          # the dark den at the back
        mb.box((0, Wd / 2 - 0.03, floor + H / 2), (length - 0.2, 0.05, H), 0, body_c)
        for x in np.arange(-hl + 0.45, hl - 0.44, 0.19):
            mb.cyl((x, -Wd / 2 + 0.06, floor + 0.12), (x, -Wd / 2 + 0.06, floor + H - 0.12), 0.018, None, 6, pal("gold"), caps=False)
        mb.box((0, -0.2, floor + 0.14), (length - 0.5, 1.5, 0.12), 0, pal("hay"))
    else:
        mb.box((0, 0, floor + H / 2), (length - 0.2, Wd - 0.1, H), 0, body_c)
        for cx_ in (-hl * 0.5, hl * 0.5):                                   # sunburst panels
            for sy in (-1, 1):
                c = np.array([cx_, sy * (Wd / 2 - 0.03), floor + H / 2])
                mb.box(c, (hl * 0.78, 0.04, H * 0.7), 0, pal("cream"))
                for k in range(12):
                    a0, a1 = k * TAU / 12, (k + 0.5) * TAU / 12
                    r_ = 0.72
                    mb.add([c + [0, sy * 0.03, 0], c + [r_ * math.cos(a0), sy * 0.03, r_ * math.sin(a0)],
                            c + [r_ * math.cos(a1), sy * 0.03, r_ * math.sin(a1)]], [(0, 1, 2)], pal("orange"))
                mb.cyl(c + [0, sy * 0.02, 0], c + [0, sy * 0.07, 0], 0.2, None, 16, pal("gold"))
    # corner posts, sills and a carved cornice
    for sx in (-1, 1):
        for sy in (-1, 1):
            mb.box((sx * (hl - 0.1), sy * (Wd / 2 - 0.06), floor + H / 2), (0.2, 0.2, H + 0.04), 0, pal("gold"))
            mb.sphere((sx * (hl - 0.1), sy * (Wd / 2 - 0.06), floor + H + 0.42), 0.12, 10, 6, pal("gold"))
    for sy in (-1, 1):
        mb.box((0, sy * (Wd / 2 - 0.02), floor + 0.08), (length, 0.12, 0.16), 0, pal("gold"))
        mb.box((0, sy * (Wd / 2), floor + H + 0.14), (length + 0.2, 0.16, 0.3), 0, pal("gold"))
        mb.box((0, sy * (Wd / 2 + 0.01), floor + H + 0.14), (length - 0.6, 0.17, 0.14), 0, body_c)
    for sx in (-1, 1):
        mb.box((sx * hl, 0, floor + H + 0.14), (0.16, Wd, 0.3), 0, pal("gold"))
    # arched roof
    n = 9
    P = np.zeros((n, 2, 3))
    for i in range(n):
        t = i / (n - 1)
        y = -Wd / 2 - 0.12 + (Wd + 0.24) * t
        z = floor + H + 0.29 + 0.26 * math.sin(math.pi * t)
        P[i, 0], P[i, 1] = (-hl - 0.15, y, z), (hl + 0.15, y, z)
    mb.grid(P, pal("deep"), True)
    # drawbar and steps
    mb.beam((hl, 0, 0.6), (hl + 1.9, 0, 0.3), 0.1, 0.1, pal("wood"))
    for k in range(3):
        mb.box((-hl - 0.25 - 0.28 * k, 0.3, floor - 0.22 - 0.24 * k), (0.3, 0.9, 0.05), 0, pal("wood"))
    # a lantern at each front corner
    for sx in (-1, 1):
        mb.sphere((sx * (hl - 0.1), -Wd / 2 - 0.16, floor + H - 0.2), 0.11, 10, 6, pal("window"), scale=(1, 1, 1.4))
        K.lamp(f"{name}Lantern{sx}", to_world(loc, rz, (sx * (hl - 0.1), -Wd / 2 - 0.5, floor + H - 0.2)), 220, (1.0, 0.6, 0.25), size=0.12)
    return place(mb, name, pal, loc, rz)


def ticket_booth(loc, rz, rnd):
    pal = Pal()
    mb = MB()
    W, D, H = 3.2, 2.4, 2.6
    mb.box((0, 0, 0.55), (W, D, 1.1), 0, pal("red"))
    mb.box((0, -D / 2 - 0.12, 1.12), (W + 0.1, 0.34, 0.07), 0, pal("wood"))             # counter shelf
    for sx in (-1, 1):                                                                 # it is a wagon: sunburst wheels, drawbar
        for sy in (-1, 1):
            wheel(mb, pal, (sx * (W / 2 - 0.55), sy * (D / 2 + 0.09), 0.5), 0.5, spokes=10)
    mb.beam((W / 2, 0, 0.45), (W / 2 + 1.5, 0, 0.25), 0.09, 0.09, pal("wood"))
    for x in np.linspace(-W / 2 + 0.25, W / 2 - 0.25, 6):                               # gilt mouldings on the front panel
        mb.box((x, -D / 2 - 0.02, 0.62), (0.05, 0.04, 0.8), 0, pal("gold"))
    for sx in (-1, 1):
        for sy in (-1, 1):
            mb.box((sx * (W / 2 - 0.08), sy * (D / 2 - 0.08), H / 2 + 0.3), (0.16, 0.16, H + 0.5), 0, pal("gold"))
    mb.box((0, D / 2 - 0.04, 1.1 + (H - 1.1) / 2 + 0.3), (W - 0.2, 0.06, H - 0.6), 0, pal("deep"))
    for sx in (-1, 1):
        mb.box((sx * (W / 2 - 0.04), 0, 1.9), (0.06, D - 0.2, 1.6), 0, pal("deep"))
    mb.box((0, D / 2 - 0.12, 1.95), (W - 0.4, 0.04, 1.4), 0, pal("cream"))              # the back wall inside, lit by a bulb
    mb.sphere((0.5, 0.2, 2.45), 0.09, 8, 6, pal("b_warm"))
    for x in np.arange(-W / 2 + 0.3, W / 2 - 0.29, 0.22):                               # grille
        mb.cyl((x, -D / 2 + 0.05, 1.15), (x, -D / 2 + 0.05, 2.1), 0.012, None, 5, pal("gold"), caps=False)
    mb.box((0, -D / 2 + 0.05, 2.14), (W - 0.3, 0.05, 0.08), 0, pal("gold"))
    # sign board (on the front edge of the roof) and a pointed roof
    SY = -1.86
    mb.box((0, SY + 0.08, H + 0.72), (W + 0.3, 0.14, 0.78), 0, pal("deep"))
    rect = np.array([(-W / 2 - 0.1, SY, H + 0.38), (W / 2 + 0.1, SY, H + 0.38), (W / 2 + 0.1, SY, H + 1.06),
                     (-W / 2 - 0.1, SY, H + 1.06), (-W / 2 - 0.1, SY, H + 0.38)])
    pts = along(rect, 0.17, 0.08)
    mb.bulbs(pts, 0.035, pal("b_chase"), ph=(np.arange(len(pts)) / 8.0) % 1.0)
    mb.lathe([(2.45, H + 0.55), (1.5, H + 1.25), (0.5, H + 1.9), (0.0, H + 2.3)], (0, 0, 0), 4, pal("c_yellowred"), smooth=False, a0=math.pi / 4,
             a1=math.pi / 4 + TAU, uv_scale=16.0)
    mb.sphere((0, 0, H + 2.4), 0.14, 10, 6, pal("gold"))
    mb.cyl((0, 0, H + 2.4), (0, 0, H + 3.5), 0.02, None, 6, pal("gold"))
    K.pennant(mb, np.array([0, 0, H + 3.5]), 0.9, 0.45, pal("c_red"), rnd, k=56, nu=10, nv=3,
              wind=np.array([K.WIND[0] * math.cos(-rz) - K.WIND[1] * math.sin(-rz), K.WIND[0] * math.sin(-rz) + K.WIND[1] * math.cos(-rz), 0.0]))
    o = place(mb, "TicketBooth", pal, loc, rz, flutter=True)
    t = T.text_object("TicketsText", "TICKETS", 0.52, (0, SY, H + 0.52), M.flat("SignLetters", (1.0, 0.75, 0.25), emit=5.0),
                      extrude=0.02, bevel=0.004)
    t.parent = o
    K.lamp("TicketBoothInside", to_world(loc, rz, (0.5, 0.0, 2.3)), 45, (1.0, 0.6, 0.25), size=0.1)
    K.lamp("TicketBoothLamp", to_world(loc, rz, (0, -D / 2 - 0.9, 2.3)), 140, (1.0, 0.62, 0.27), size=0.3)
    return o


def popcorn_cart(loc, rz, rnd):
    pal = Pal()
    mb = MB()
    mb.box((0, 0, 0.95), (1.7, 0.95, 0.5), 0, pal("red"))
    mb.box((0, 0, 1.22), (1.8, 1.05, 0.06), 0, pal("gold"))
    mb.box((0, 0, 1.65), (1.5, 0.8, 0.8), 0, pal("glass"))
    mb.box((0, 0, 1.38), (1.4, 0.7, 0.26), 0, pal("popcorn"))
    for sx in (-1, 1):
        for sy in (-1, 1):
            mb.cyl((sx * 0.8, sy * 0.45, 1.2), (sx * 0.8, sy * 0.45, 2.45), 0.022, None, 6, pal("gold"))
    n = 7
    P = np.zeros((n, 2, 3))
    uv = np.zeros((n, 2, 2))
    for i in range(n):
        t = i / (n - 1)
        P[i, 0], P[i, 1] = (-1.05 + 2.1 * t, -0.75, 2.38), (-1.05 + 2.1 * t, 0.75, 2.38)
        uv[i, 0], uv[i, 1] = (t * 6, 0.2), (t * 6, 0.5)
    P[:, :, 2] += 0.16 * np.sin(np.linspace(0, math.pi, n))[:, None]
    mb.grid(P, pal("c_redcream"), True, uv=uv)
    for sy in (-1, 1):
        wheel(mb, pal, (0.3, sy * 0.58, 0.48), 0.48, spokes=10)
    mb.cyl((0.3, -0.58, 0.48), (0.3, 0.58, 0.48), 0.03, None, 6, pal("iron"))
    mb.cyl((-0.75, 0, 0.7), (-0.75, 0, 0.0), 0.03, None, 6, pal("iron"))
    mb.beam((0.85, -0.3, 1.0), (1.5, -0.3, 1.15), 0.04, 0.04, pal("wood"))
    mb.beam((0.85, 0.3, 1.0), (1.5, 0.3, 1.15), 0.04, 0.04, pal("wood"))
    rect = np.array([(-1.05, -0.76, 2.36), (1.05, -0.76, 2.36)])
    mb.bulbs(along(rect, 0.15, 0.07), 0.03, pal("b_warm"))
    K.lamp("PopcornLamp", to_world(loc, rz, (0, -0.7, 1.7)), 110, (1.0, 0.7, 0.35), size=0.3)
    return place(mb, "PopcornCart", pal, loc, rz)


def clutter(rnd):
    """crates, barrels, hay bales and a few trunks about the forecourt"""
    pal = Pal()
    mb = MB()

    def crate(x, y, s, rz, z=0.0):
        g = gh(x, y) + z
        mb.box((x, y, g + s / 2), (s, s, s), rz, pal("crate"))
        c, sn = math.cos(rz), math.sin(rz)
        for sx in (-1, 1):
            for sy in (-1, 1):
                mb.box((x + (sx * c - sy * sn) * s * 0.47, y + (sx * sn + sy * c) * s * 0.47, g + s / 2), (0.07, 0.07, s + 0.02), rz, pal("wood"))
        return g + s

    def barrel(x, y, h=0.95, r=0.33):
        g = gh(x, y)
        prof = [(r * 0.82, 0), (r * 0.95, h * 0.2), (r, h * 0.5), (r * 0.95, h * 0.8), (r * 0.82, h), (0.0, h - 0.03)]
        mb.lathe(prof, (x, y, g), 16, pal("wood"))
        for zz in (0.15, 0.82):
            mb.lathe([(r * 0.93 + 0.012, h * zz - 0.025), (r * 0.94 + 0.012, h * zz + 0.025)], (x, y, g), 16, pal("iron"))

    def lantern(x, y, z):
        mb.cyl((x, y, z), (x, y, z + 0.05), 0.09, None, 8, pal("iron"))
        mb.cyl((x, y, z + 0.05), (x, y, z + 0.27), 0.065, None, 8, pal("window"), caps=False)
        mb.lathe([(0.1, z + 0.27), (0.03, z + 0.36), (0.0, z + 0.36)], (x, y, 0), 8, pal("iron"))
        K.lamp(f"Lantern{x}", (x, y, z + 0.5), 60, (1.0, 0.55, 0.2), size=0.08)

    def bale(x, y, rz, z=0.0):
        mb.box((x, y, gh(x, y) + 0.23 + z), (1.05, 0.5, 0.45), rz, pal("hay"))

    # beside the cage wagon
    t = crate(15.0, 24.0, 0.95, 0.2)
    crate(15.1, 24.05, 0.6, 0.6, t - gh(15.1, 24.05))
    crate(16.2, 23.7, 0.7, -0.3)
    barrel(14.0, 24.8)
    barrel(14.2, 23.2, 0.8, 0.3)
    bale(17.6, 23.4, 0.3)
    bale(17.9, 24.1, -0.2)
    bale(17.7, 23.7, 0.1, 0.45)
    # left of the arch
    t = crate(-15.6, 27.4, 1.0, -0.15)
    crate(-15.5, 27.4, 0.62, 0.4, t - gh(-15.5, 27.4))
    crate(-16.8, 27.9, 0.75, 0.5)
    barrel(-14.6, 27.9)
    bale(-24.0, 26.4, 0.4)
    bale(-23.4, 27.0, -0.5)
    barrel(-22.6, 25.8)
    # by the ticket booth
    barrel(4.6, 27.3, 0.85, 0.3)
    crate(5.4, 27.8, 0.7, 0.3)
    mb.to_object("Clutter", pal.mats)


def banner_line(rnd):
    """tall painted sideshow banners on a pole frame in front of the tent wall, either side of the entrance"""
    pal = Pal()
    mb = MB()
    y = L.ENTRANCE_Y - 1.5
    k = 0
    for x0, n in ((-26.2, 4), (-2.4, 3)):
        w, h, gap = 2.5, 4.0, 0.35
        for i in range(n):
            xa = x0 + i * (w + gap)
            z = gh(xa + w / 2, y)
            nx_, nz_ = 7, 9
            P = np.zeros((nx_, nz_, 3))
            uv = np.zeros((nx_, nz_, 2))
            for a in range(nx_):
                for b in range(nz_):
                    ta, tb = a / (nx_ - 1), b / (nz_ - 1)
                    P[a, b] = (xa + w * ta, y - 0.10 * math.sin(math.pi * ta) * math.sin(math.pi * tb) + 0.02 * math.sin(tb * 9 + k), z + 0.9 + h * tb)
                    uv[a, b] = (k + 0.02 + 0.96 * ta, tb)
            mb.grid(P, pal("banner"), True, uv=uv)
            k += 1
            K.lamp(f"BannerSpot{k}", (xa + w / 2, y - 2.2, z + 0.35), 300, (1.0, 0.66, 0.3), spot=75, aim=(xa + w / 2, y, z + 3.2), size=0.15)
        for i in range(n + 1):
            xp = x0 + i * (w + gap) - gap / 2
            z = gh(xp, y)
            mb.cyl((xp, y + 0.05, z), (xp, y + 0.05, z + 5.5), 0.05, 0.04, 8, pal("white"))
            mb.sphere((xp, y + 0.05, z + 5.55), 0.07, 8, 5, pal("red"))
        za = gh(x0, y)
        mb.cyl((x0 - gap / 2, y + 0.05, za + 5.0), (x0 + n * (w + gap) - gap / 2, y + 0.05, za + 5.0), 0.035, None, 6, pal("white"))
        mb.cyl((x0 - gap / 2, y + 0.05, za + 0.85), (x0 + n * (w + gap) - gap / 2, y + 0.05, za + 0.85), 0.035, None, 6, pal("white"))
        line = np.array([(x0 - gap / 2, y - 0.02, za + 5.2), (x0 + n * (w + gap) - gap / 2, y - 0.02, za + 5.2)])
        pts = along(line, 0.3, 0.15)
        mb.bulbs(pts, 0.04, pal("b_string"), ph=rnd.random(len(pts)))
    mb.to_object("BannerLine", pal.mats)


# ------------------------------------------------------------------ stalls
def stall(name, loc, rz, rnd, w=5.0, canvas="c_redcream", sign="deep", toys=True):
    """a game or food stall (local: front at -y): counter, striped walls and awning, lit inside, sign with bulbs"""
    pal = Pal()
    mb = MB()
    D, Hf, Hb = 3.0, 2.75, 3.25
    cv = pal(canvas)
    # counter
    mb.box((0, -D / 2 + 0.25, 0.5), (w, 0.5, 1.0), 0, pal("red" if canvas != "c_yellowred" else "yellow"))
    mb.box((0, -D / 2 + 0.2, 1.03), (w + 0.1, 0.7, 0.06), 0, pal("wood"))
    for sx in (-1, 1):
        for sy in (-1, 1):
            mb.cyl((sx * w / 2, sy * D / 2, 0), (sx * w / 2, sy * D / 2, Hf if sy < 0 else Hb), 0.045, None, 8, pal("white"))
    # walls: back and sides, striped
    def wallq(a, b, top_a, top_b, stripes):
        P = np.array([[a + (0,), (a[0], a[1], top_a)], [b + (0,), (b[0], b[1], top_b)]], float)
        mb.grid(P, cv, False, uv=[[(0, 0.9), (0, 0.3)], [(stripes, 0.9), (stripes, 0.3)]])
    wallq((-w / 2, D / 2), (w / 2, D / 2), Hb, Hb, round(w / 0.5))
    wallq((-w / 2, -D / 2), (-w / 2, D / 2), Hf, Hb, 6)
    wallq((w / 2, -D / 2), (w / 2, D / 2), Hf, Hb, 6)
    mb.box((0, D / 2 - 0.06, 2.0), (w - 0.1, 0.03, 1.9), 0, pal("signface"))             # lit backdrop
    # awning roof with an overhang and a scalloped front
    nx_, ny_ = int(w / 0.5) * 2 + 1, 6
    P = np.zeros((nx_, ny_, 3))
    uv = np.zeros((nx_, ny_, 2))
    for i in range(nx_):
        for j in range(ny_):
            ta, tb = i / (nx_ - 1), j / (ny_ - 1)
            yy = D / 2 + 0.15 - tb * (D + 1.15)
            zz = Hb + 0.05 - (Hb - Hf + 0.22) * tb - 0.07 * math.sin(math.pi * tb) - 0.03 * math.sin(math.pi * ((ta * (nx_ - 1) / 4) % 1.0))
            P[i, j] = (-w / 2 - 0.15 + (w + 0.3) * ta, yy, zz)
            uv[i, j] = (ta * round(w / 0.5), 0.2 + 0.3 * tb)
    mb.grid(P, cv, True, uv=uv)
    front = P[:, -1, :]
    n = len(front)
    Pv = np.zeros((n * 4 - 3, 2, 3))
    uvv = np.zeros((n * 4 - 3, 2, 2))
    for i in range(n * 4 - 3):
        t = i / (n * 4 - 4)
        x = front[0, 0] + (front[-1, 0] - front[0, 0]) * t
        fr = (t * round(w / 0.5)) % 1.0
        drop = 0.16 + 0.17 * math.sqrt(max(0, 1 - (2 * fr - 1) ** 2))
        zt = np.interp(x, front[:, 0], front[:, 2])
        Pv[i, 0], Pv[i, 1] = (x, front[0, 1], zt), (x, front[0, 1] - 0.02, zt - drop)
        uvv[i, 0], uvv[i, 1] = (t * round(w / 0.5) + 1, 0.2), (t * round(w / 0.5) + 1, 0.35)
    mb.grid(Pv, cv, True, uv=uvv)
    # sign board above the awning's front edge, with a chase of bulbs
    sy_ = -D / 2 - 0.55
    sz = Hf + 0.62
    mb.box((0, sy_, sz), (w * 0.86, 0.1, 0.72), 0, pal(sign))
    for sx in (-1, 1):
        mb.cyl((sx * w * 0.36, sy_ + 0.08, Hf - 0.1), (sx * w * 0.36, sy_ + 0.08, sz), 0.03, None, 6, pal("white"))
    a, b = w * 0.43, 0.36
    rect = np.array([(-a, sy_ - 0.07, sz - b), (a, sy_ - 0.07, sz - b), (a, sy_ - 0.07, sz + b), (-a, sy_ - 0.07, sz + b), (-a, sy_ - 0.07, sz - b)])
    pts = along(rect, 0.16, 0.08)
    mb.bulbs(pts, 0.035, pal("b_chase" if canvas != "c_orangecream" else "b_amber"), ph=(np.arange(len(pts)) / 8.0) % 1.0)
    # a row of bulbs under the awning's edge, and prizes on shelves
    line = np.array([(-w / 2, -D / 2 - 0.75, Hf - 0.34), (w / 2, -D / 2 - 0.75, Hf - 0.34)])
    mb.bulbs(along(line, 0.28, 0.14), 0.04, pal("b_warm"))
    if toys:
        for zz in (1.35, 2.0, 2.6):
            mb.box((0, D / 2 - 0.3, zz - 0.02), (w - 0.3, 0.4, 0.04), 0, pal("wood"))
            for x in np.arange(-w / 2 + 0.4, w / 2 - 0.3, 0.42):
                tm = pal(f"toy{rnd.integers(1, 5)}")
                r = 0.13 + 0.05 * rnd.random()
                mb.sphere((x + 0.05 * rnd.random(), D / 2 - 0.3, zz + r * 1.05), r, 8, 5, tm, scale=(1, 0.9, 1.1))
                mb.sphere((x + 0.05 * rnd.random(), D / 2 - 0.3, zz + r * 2.4), r * 0.62, 8, 5, tm)
        for x in np.arange(-w / 2 + 0.5, w / 2 - 0.4, 0.75):                     # big prizes hung from the front beam
            tm = pal(f"toy{rnd.integers(1, 5)}")
            mb.sphere((x, -D / 2 + 0.1, Hf - 0.7), 0.2, 8, 6, tm, scale=(1, 0.9, 1.25))
            mb.sphere((x, -D / 2 + 0.1, Hf - 0.38), 0.13, 8, 5, tm)
    else:
        mb.box((0, -D / 2 + 0.3, 1.3), (w * 0.5, 0.45, 0.5), 0, pal("glass"))
        mb.box((w * 0.3, -D / 2 + 0.3, 1.2), (0.5, 0.4, 0.3), 0, pal("popcorn"))
    K.lamp(f"{name}Inside", to_world(loc, rz, (0, 0.2, 2.5)), 650, (1.0, 0.66, 0.3), size=0.4)
    K.lamp(f"{name}Front", to_world(loc, rz, (0, -D / 2 - 1.3, 2.5)), 480, (1.0, 0.62, 0.26), size=0.4)
    return place(mb, name, pal, loc, rz)


STALLS = [  # x, y, rotation (front faces -y turned by rz), width, canvas, toys: an echelon up the right of the midway
    (17.8, 38.0, -0.93, 5.0, "c_redcream", True),
    (20.7, 45.0, -0.93, 5.0, "c_yellowred", True),
    (23.7, 52.0, -0.93, 5.0, "c_orangecream", False),
    (26.6, 59.0, -0.93, 5.0, "c_redcream", True),
    (29.6, 66.0, -0.93, 5.0, "c_yellowred", True),
    (32.5, 73.0, -0.93, 5.0, "c_orangecream", True),
]


# ------------------------------------------------------------------ trees
def trees(rnd):
    pal = Pal()
    mb = MB()
    spots = []
    for x in np.arange(-420, 421, 13.0):
        spots.append((x + rnd.uniform(-5, 5), 285 + rnd.uniform(-22, 40) + 0.0006 * x * x, rnd.uniform(11, 20)))
    for y in np.arange(40, 280, 14.0):
        spots.append((-95 - 0.42 * y + rnd.uniform(-12, 4), y, rnd.uniform(10, 17)))
        spots.append((110 + 0.5 * y + rnd.uniform(-4, 12), y, rnd.uniform(10, 17)))
    for x, y, h in spots:
        z = gh(x, y)
        mb.cyl((x, y, z), (x, y, z + h * 0.5), h * 0.03, h * 0.018, 6, pal("trunk"), caps=False)
        for k in range(7):
            a, rr = rnd.random() * TAU, rnd.random() * h * 0.2
            r = h * rnd.uniform(0.2, 0.32)
            mb.sphere((x + rr * math.cos(a), y + rr * math.sin(a), z + h * rnd.uniform(0.5, 0.86)), r, 8, 5, pal("foliage"),
                      scale=(1, 1, rnd.uniform(0.7, 1.0)))
    mb.to_object("Trees", pal.mats)


# ------------------------------------------------------------------ balloons
def wrap_safe(k, phase):
    """nudge a phase so that fract(frame/N*k + phase) wraps half way between two frames (never inside a shutter)"""
    f_wrap = (1.0 - phase % 1.0) * N / k                     # the first frame at which it wraps
    f_wrap = math.floor(f_wrap) + 0.5
    return 1.0 - f_wrap * k / N


def balloons(rnd):
    """a few bunches of escaped balloons rising from behind the wagons and the tent, out of the top of the frame"""
    runs = [((18.0, 28.6, 1.2), (21.0, 28.0, 23.0), 0.07, ("balloon_r", "balloon_y", "balloon_o")),
            ((-21.0, 60.0, 2.0), (-12.0, 58.0, 46.0), 0.45, ("balloon_y", "balloon_r")),
            ((2.5, 28.6, 0.9), (5.0, 28.0, 24.0), 0.72, ("balloon_r",)),
            ((25.8, 53.2, 1.0), (31.0, 51.0, 40.0), 0.27, ("balloon_o", "balloon_y", "balloon_r"))]
    for i, (a, b, ph, cols) in enumerate(runs):
        pal = Pal()
        mb = MB()
        for j, cn in enumerate(cols):
            off = np.array([0.0, 0.0, 0.0]) if j == 0 else np.array([0.26 * math.cos(j * 2.3), 0.12 * math.sin(j * 2.3), -0.1 * j])
            c = off + [0, 0, 1.3]
            mb.lathe([(0.0, -0.21), (0.05, -0.19), (0.13, -0.08), (0.16, 0.03), (0.13, 0.14), (0.07, 0.2), (0.0, 0.22)], c, 12, pal(cn))
            mb.cyl(c - [0, 0, 0.2], (0, 0, 0), 0.004, None, 3, pal("wire"), caps=False)
        o = mb.to_object(f"Balloons{i}", pal.mats)
        ph = wrap_safe(1, ph)
        u = f"((frame/{N}+{ph:.6f}) - floor(frame/{N}+{ph:.6f}))"
        for k in range(3):
            sway = f" + {0.35 if k < 2 else 0.0}*sin({2 + k}*{K.TH} + {i + k})" if k < 2 else ""
            K.drive(o, "location", f"{a[k]} + {b[k] - a[k]}*{u}{sway}", k)
        K.drive(o, "rotation_euler", f"0.12*sin(3*{K.TH} + {i})", 0)
        o.visible_shadow = False


# ------------------------------------------------------------------ searchlights
def searchlights():
    mat = M.beam("SearchBeam", (1.0, 0.72, 0.42), K.envf("CV_BEAM", "0.16"))
    lampm = M.glow("SearchLamp", (1.0, 0.8, 0.55), 40.0)
    for i, (x, y, lean, sweep, k, ph) in enumerate([(-48.0, 215.0, -0.25, 0.30, 2, 0.0), (92.0, 240.0, 0.30, 0.34, 2, 2.1),
                                                     (-150.0, 260.0, 0.35, 0.25, 3, 4.0)]):
        mb = MB()
        Lb = 330.0
        n = 24
        zs = np.linspace(0, 1, n)
        prof = [(0.7 + 7.5 * t, Lb * t) for t in zs]
        a = np.arange(21) * TAU / 20
        P = np.stack([np.array([[r * math.cos(q), r * math.sin(q), z] for q in a]) for r, z in prof], 0)
        fade = np.repeat((1 - zs)[:, None], 21, 1)
        mb.grid(P, 0, True, fade=fade)
        mb.cyl((0, 0, -0.8), (0, 0, 0.1), 0.9, 0.75, 16, 1)
        o = mb.to_object(f"Searchlight{i}", [mat, lampm])
        o.location = (x, y, gh(x, y) + 3.0)
        o.visible_shadow = False
        K.drive(o, "rotation_euler", f"{lean} + {sweep}*sin({k}*{K.TH} + {ph})", 1)
        K.drive(o, "rotation_euler", f"-0.35 + 0.12*sin({k}*{K.TH} + {ph + 1.3})", 0)


# ------------------------------------------------------------------ placeholder performers
def placeholders():
    """plain 1.75 m mannequins sliding along the walk paths in layout.py, to be replaced by the real performers"""
    coll = K.collection("PerformerPlaceholders")
    mat = M.flat("Mannequin", (0.62, 0.58, 0.52), rough=0.6)
    for i, (path, phase) in enumerate(L.WALKERS):
        mb = MB()
        h = L.PERFORMER_HEIGHT
        r = 0.21
        mb.cyl((0, 0, r), (0, 0, h - 0.47), r, None, 14, 0, caps=False)                 # capsule body
        mb.sphere((0, 0, r), r, 14, 8, 0)
        mb.sphere((0, 0, h - 0.47), r, 14, 8, 0)
        mb.sphere((0, 0, h - 0.13), 0.13, 14, 8, 0)                                      # head
        mb.box((0.2, 0, h - 0.13), (0.06, 0.05, 0.05), 0, 0)                             # a nose, to show the heading
        o = mb.to_object(f"Placeholder_{path}_{i}", [mat], collection=coll)
        ph = L.safe_phase(path, phase)
        wraps = L.wrap_frames(path, ph)
        # key the walk every 15 frames; at each jump back to the start, a key just before (at the end of the path)
        # and just after (at the start), both between the same two frames
        keys = [(float(f), L.walker_u(path, f, ph)) for f in range(-15, N + 31, 15)]
        for w in wraps + [wraps[0] + N]:
            keys += [(w - 0.1, 1.0), (w + 0.1, 0.0)]
        for f, u in sorted(keys):
            x, y, z, hd = L.path_point(path, u)
            o.location = (x, y, z)
            o.rotation_euler = (0, 0, hd)
            o.keyframe_insert("location", frame=f)
            o.keyframe_insert("rotation_euler", frame=f)
        set_linear(o)


def set_linear(o):
    """make every key of an object's action linear (no easing, no overshoot)"""
    act = o.animation_data.action
    fcs = []
    if hasattr(act, "fcurves") and len(getattr(act, "fcurves", [])):
        fcs = list(act.fcurves)
    else:
        for layer in act.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    fcs += list(bag.fcurves)
    for fc in fcs:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


def build(rnd):
    poles_and_strings(rnd)
    wagon("CageWagon", (17.2, 26.5), 0.10, "cage", rnd)
    wagon("BandWagon", (-21.5, 30.4), -0.22, "band", rnd, length=6.5)
    ticket_booth((2.6, 27.0), -0.12, rnd)
    popcorn_cart((-13.2, 23.2), -0.3, rnd)
    clutter(rnd)
    banner_line(rnd)
    for i, (x, y, rz, w, cv, toys) in enumerate(STALLS):
        stall(f"Stall{i}", (x, y), rz, rnd, w, cv, toys=toys)
    grass(rnd)
    trees(rnd)
    balloons(rnd)
    searchlights()
