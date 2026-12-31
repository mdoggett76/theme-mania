"""The Carnival cast: who they are (MakeHuman body, skin, hair) and what they wear. Each maker returns a finished
figures.Figure standing at the origin in its rest pose; performers.py gives them their movement.

Costumes are the MakeHuman pack's clothes re-cut and re-coloured (baggy clown suits, waistcoats cut from shirts, a
red tailcoat from the elegant suit), skin-tight leotards and clown make-up painted in the skin shader, and simple
modelled pieces (ruffs, pom-poms, noses, hats, tails, epaulettes) that follow the bones.
"""
import math

import numpy as np

import figures as F
import mocap as MC

TAU = 2 * math.pi

# costume colours (linear), in the theme's reds, yellows and oranges, with white and a few accents
RED = (0.55, 0.012, 0.010)
SCARLET = (0.70, 0.03, 0.012)
DEEP_RED = (0.22, 0.008, 0.010)
YELLOW = (0.90, 0.52, 0.03)
ORANGE = (0.85, 0.20, 0.015)
GOLD = (0.90, 0.55, 0.14)
WHITE = (0.80, 0.78, 0.72)
CREAM = (0.78, 0.66, 0.44)
BLACK = (0.012, 0.011, 0.012)
TEAL = (0.01, 0.30, 0.33)
BLUE = (0.02, 0.07, 0.42)
GREEN = (0.04, 0.38, 0.06)
PINK = (0.85, 0.16, 0.20)
PURPLE = (0.16, 0.02, 0.30)


def _hand_w(fig):
    return _like(fig, "Hand")


def _like(fig, *subs, exclude=()):
    """summed weight of the body mesh to every bone whose name contains one of the words"""
    names = [g.name for g in fig.body.vertex_groups if g.name.startswith(MC.PFX)
             and any(s in g.name for s in subs) and not any(e in g.name for e in exclude)]
    ids = {fig.body.vertex_groups[n].index for n in names}
    w = np.zeros(len(fig.body.data.vertices), np.float32)
    for v in fig.body.data.vertices:
        for g in v.groups:
            if g.group in ids:
                w[v.index] += g.weight
    return w


def _skull(fig):
    """(x, y) of the middle of the skull and the height of its top"""
    co, lm = fig.co, fig.lm
    sel = fig.is_body & (co[:, 2] > lm["l-eye"][2] + 0.03)
    c = co[sel]
    return float(c[:, 0].mean()), float(c[:, 1].mean()), float(c[:, 2].max())


def _rest_co(obj):
    co = np.zeros(len(obj.data.vertices) * 3, np.float32)
    obj.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def _hat_seat(fig, drop, r):
    """where a hat whose band sits `drop` below the top of the skull must be to fit the head: (x, y) of its centre,
    the height of the top of the skull, and how much longer than wide it must be for a crown of radius r to go round
    the head and its hair at that height. (_skull's y is the mean of the vertices, which the detailed forehead pulls
    3-4 cm forward of the middle of the head: a hat centred there leaves the back of the head sticking out behind
    the crown, with the brim hanging in the air over it.)"""
    sx, _, top = _skull(fig)
    pts = fig.co[fig.is_body]
    if fig.hair is not None:
        pts = np.concatenate([pts, _rest_co(fig.hair)])
    ring = pts[np.abs(pts[:, 2] - (top - drop)) < 0.012]
    y0, y1 = float(ring[:, 1].min()), float(ring[:, 1].max())
    return sx, (y0 + y1) / 2, top, max(1.0, ((y1 - y0) / 2 + 0.004) / r)


# ------------------------------------------------------------------ make-up
def _face(fig):
    lm = fig.lm
    ez = (lm["l-eye"][2] + lm["r-eye"][2]) / 2
    ex = abs(lm["l-eye"][0])
    ey = lm["l-eye"][1]
    return ex, ey, ez, lm["mouth"], lm["nose"]


def clown_face(fig, style, lips=SCARLET, accent=BLUE, cheeks=PINK):
    """friendly clown make-up. style 'white': a white face with rosy cheeks, a red smile and small coloured marks over
    the eyes; 'auguste': the natural skin with white round the mouth and eyes, a red smile and rosy cheeks."""
    ex, ey, ez, mo, nose = _face(fig)

    def front(y):
        return (ey + 0.045 - y) * 30.0                      # only the front of the head

    def white(x, y, z):
        zc = (ez + mo[2]) / 2 + 0.012
        e = 1.0 - (x / 0.074) ** 2 - ((z - zc) / 0.105) ** 2
        return np.minimum(e, front(y))

    def muzzle(x, y, z):
        e = 1.0 - (x / 0.052) ** 2 - ((z - (mo[2] - 0.004)) / 0.034) ** 2
        eyes = np.maximum(1.0 - ((np.abs(x) - ex) / 0.030) ** 2 - ((z - ez - 0.008) / 0.026) ** 2, -9)
        return np.minimum(np.maximum(e, eyes), front(y))

    def cheek(x, y, z):
        d = np.hypot(np.abs(x) - 0.047, z - (mo[2] + 0.030))
        return np.minimum(0.019 - d, front(y) * 0.01)

    def smile(x, y, z):
        curve = mo[2] - 0.007 + 7.0 * x * x
        return np.minimum(np.minimum(0.0075 - np.abs(z - curve), 0.040 - np.abs(x)), front(y) * 0.01)

    def marks(x, y, z):
        d = np.abs(np.abs(x) - ex) * 1.9 + np.abs(z - ez) * 0.75
        lid = np.hypot(np.abs(x) - ex, (z - ez) * 1.5)
        return np.minimum(np.minimum(0.021 - d, lid - 0.017), front(y) * 0.01)

    fig.paint(white if style == "white" else muzzle, dict(colour=(0.86, 0.84, 0.80), rough=0.65, emit=0.03))
    fig.paint(cheek, dict(colour=cheeks, rough=0.6, soft=0.003))
    fig.paint(smile, dict(colour=lips, rough=0.4))
    if style == "white":
        fig.paint(marks, dict(colour=accent, rough=0.5))


def gloves(fig, col=WHITE):
    w = _hand_w(fig)
    fig.paint(lambda x, y, z: w - 0.5, dict(colour=col, rough=0.7, sheen=0.4))


# ------------------------------------------------------------------ clowns
def big_shoes(fig, mat, sock, shoes="shoes01", grow=1.5):
    o = fig.wear(shoes)
    ay = fig.lm["l-ankle"][1]

    def shape(co):
        for sgn in (-1, 1):
            m = (co[:, 0] * sgn > 0) & (co[:, 2] < 0.13)
            cx = co[m][:, 0].mean()
            t = np.clip((ay + 0.02 - co[m][:, 1]) / 0.18, 0.0, 1.0)
            co[m, 1] = ay + 0.02 - (ay + 0.02 - co[m][:, 1]) * (1.0 + (grow - 1.0) * (co[m][:, 1] < ay + 0.02))
            co[m, 0] = cx + (co[m][:, 0] - cx) * (1.0 + 0.55 * t)
            co[m, 2] = co[m][:, 2] * (1.0 + 0.45 * t)
        return co
    gs = fig.garments(o)
    fig.reshape(o, shape)
    fig.dye(o, [(lambda g: g["zmax"] < 0.13, mat), (None, sock)])
    return o


def clown_suit(fig, outfit, top, bottom, baggy, ruff_cols, pom, nose=SCARLET, ruff_r=0.185, emit=0.04):
    """a baggy two-piece or one-piece clown suit from one of the pack's outfits, with pom-pom buttons, a ruff and a nose"""
    lm = fig.lm
    o = fig.wear(outfit)
    img = fig.image_of(o)
    waist = lm["pelvis"][2] + 0.06
    fig.inflate(o, lambda x, y, z: baggy * (0.55 + 0.45 * np.clip((1.30 * fig.height / 1.67 - z) / 0.25, 0, 1)))
    mt = F.cloth(fig.name + "Top", top, img, detail=0.35, rough=0.85, sheen=0.5, emit=emit)
    mb = F.cloth(fig.name + "Bottom", bottom, img, detail=0.35, rough=0.85, sheen=0.5, emit=emit)
    fig.dye(o, [(lambda g: g["zmin"] > waist - 0.25 and g["n"] > 60, mt), (None, mb)])
    acc = fig._acc if getattr(fig, "_acc", None) else fig.accessories()
    pm = F.fuzzy(fig.name + "Pom", pom)
    zn = lm["neck"][2]
    for k, (dz, bone) in enumerate(((0.13, "Spine2"), (0.25, "Spine1"), (0.37, "Spine"))):
        z = zn - dz
        acc.piece(bone).sphere((0.0, fig.front_y(z) - baggy * 0.75 - 0.015, z), 0.036, 10, 6, mat=pm)
    r1 = F.cloth(fig.name + "Ruff", ruff_cols[0], rough=0.8, sheen=0.6, emit=0.06)
    r2 = F.cloth(fig.name + "Ruff2", ruff_cols[1], rough=0.8, sheen=0.6, emit=0.06)
    c = (0.0, lm["neck"][1] + 0.005, zn + 0.035)
    F.ruff(acc.piece("Spine2"), c, 0.055, ruff_r, acc.mat(r1), tilt=-0.25)
    F.ruff(acc.piece("Spine2"), (c[0], c[1], c[2] + 0.022), 0.05, ruff_r * 0.73, acc.mat(r2), pleats=18, depth=0.028, tilt=-0.25)
    nm = F.plain(fig.name + "Nose", nose, rough=0.25, emit=0.08)
    n = lm["nose"]
    acc.piece("Head").sphere((n[0], n[1] - 0.004, n[2] + 0.002), 0.021, 12, 8, mat=nm)
    return o


def wig(fig, grow, lift=0.0):
    """puff the hair asset up into a clown wig"""
    sx, sy, top = _skull(fig)
    c = np.array([sx, sy, fig.lm["l-eye"][2] + 0.03])
    fig.reshape(fig.hair, lambda co: c + (co - c) * np.array([grow, grow, grow]) + [0, 0, lift])


def clown_bobo():
    """the big jolly one: yellow dungarees with red spots over a red-and-white hooped shirt, orange wig"""
    fig = F.Figure("Bobo", dict(gender=1.0, age=0.6, weight=0.95, muscle=0.35, height=0.52, proportions=0.4, race=(0, 1, 0)),
                   "middleage_caucasian_male", eyes="blue", hair="afro01", hair_tint=(0.95, 0.22, 0.01), tall=1.76, wig_glow=0.12)
    wig(fig, 1.22)
    clown_face(fig, "auguste")
    gloves(fig)
    clown_suit(fig, "male_worksuit01", ("stripes", SCARLET, WHITE, 0.035, 2), ("dots", YELLOW, SCARLET, 0.085, 0.026),
               0.05, (WHITE, SCARLET), SCARLET)
    big_shoes(fig, F.plain("BoboShoe", SCARLET, rough=0.3, emit=0.04), F.cloth("BoboSock", ("stripes", WHITE, BLUE, 0.02, 2)))
    acc = fig._acc
    sx, sy, top = _skull(fig)
    F.bowler(acc.piece("Head"), (sx + 0.03, sy - 0.01, top + 0.012), 0.058, acc.mat(F.plain("BoboHat", BLUE, rough=0.6, sheen=0.5)),
             acc.mat(F.plain("BoboHatBand", YELLOW, rough=0.5)))
    return fig


def clown_pip():
    """the small quick one: a red-and-yellow harlequin suit, turquoise wig, white face"""
    fig = F.Figure("Pip", dict(gender=0.0, age=0.42, weight=0.5, muscle=0.5, height=0.40, race=(0, 0.2, 0.8)),
                   "young_african_female", eyes="brown", hair="afro01", hair_tint=(0.02, 0.55, 0.60), tall=1.57, wig_glow=0.12)
    wig(fig, 1.12)
    clown_face(fig, "white", accent=TEAL)
    gloves(fig)
    zs = fig.lm["pelvis"][2] + 0.05
    clown_suit(fig, "female_casualsuit01", ("halves", SCARLET, YELLOW, zs), ("halves", SCARLET, YELLOW, zs), 0.055,
               (YELLOW, WHITE), WHITE, ruff_r=0.15)
    big_shoes(fig, F.plain("PipShoe", YELLOW, rough=0.3, emit=0.04), F.cloth("PipSock", ("stripes", WHITE, SCARLET, 0.02, 2)), grow=1.4)
    acc = fig._acc
    sx, sy, top = _skull(fig)
    F.cone_hat(acc.piece("Head"), (sx - 0.02, sy, top + 0.0), 0.06, 0.2,
               acc.mat(F.cloth("PipHat", ("stripes", SCARLET, WHITE, 0.03, 2), emit=0.05)), acc.mat(F.fuzzy("PipHatPom", YELLOW)), lean=(-0.03, 0.02))
    return fig


def clown_stretch():
    """the tall thin one: orange suit with white spots, checked trousers, green wig, auguste face"""
    fig = F.Figure("Stretch", dict(gender=1.0, age=0.5, weight=0.22, muscle=0.4, height=0.66, race=(0.1, 0.9, 0)),
                   "young_caucasian_male2", eyes="green", hair="afro01", hair_tint=(0.05, 0.50, 0.04), tall=1.93, wig_glow=0.12)
    wig(fig, 1.15)
    clown_face(fig, "auguste", cheeks=(0.9, 0.25, 0.1))
    gloves(fig)
    clown_suit(fig, "male_casualsuit03", ("dots", ORANGE, WHITE, 0.075, 0.022), ("checks", YELLOW, SCARLET, 0.06), 0.045,
               (WHITE, GREEN), YELLOW)
    big_shoes(fig, F.plain("StretchShoe", GREEN, rough=0.3, emit=0.03), F.cloth("StretchSock", ("stripes", YELLOW, SCARLET, 0.02, 2)),
              shoes="shoes04", grow=1.55)
    return fig


# ------------------------------------------------------------------ jugglers
def _waistcoat(fig, shirt, mat, offset=0.012):
    lm = fig.lm
    sx = abs(lm["l-shoulder"][0])
    zn = lm["neck"][2]
    zw = lm["pelvis"][2] + 0.03

    def test(x, y, z):
        return (np.abs(x) < sx - 0.012 + (zn - z) * 0.10) & (z < zn - 0.035 + 0.5 * np.abs(x)) & (z > zw)
    return fig.copy_layer(shirt, "waistcoat", test, offset, mat)


def _bow_tie(fig, acc, mat, shirt):
    """a bow tie at the front of the shirt's collar. (It used to be put at the height of the neck joint and 2 cm in
    front of the body's middle line within 3 cm of that height, which is the underside of the jaw: the tie hung in
    the air in front of the chin, 4-5 cm above the collar and 6-7 cm in front of the throat.)"""
    co = _rest_co(shirt)
    front = co[(np.abs(co[:, 0]) < 0.025) & (co[:, 1] < fig.lm["neck"][1] - 0.03)]     # the shirt's middle line, front
    z = float(front[:, 2].max()) - 0.012                                               # just under the collar's top
    y = float(front[np.abs(front[:, 2] - z) < 0.012][:, 1].min()) - 0.024              # on the waistcoat (1.2 cm out)
    p = acc.piece("Spine2")
    for sgn in (-1, 1):
        p.cyl((0.0, y, z), (0.05 * sgn, y, z), 0.008, 0.026, 8, mat=mat)
    p.sphere((0.0, y, z), 0.012, 8, 5, mat=mat)


def juggler(name, body, skin, hair, outfit, shirt, vest, legs, hat, eyes="brown", hair_tint=None, tall=1.75, shoes="shoes03"):
    fig = F.Figure(name, body, skin, eyes=eyes, hair=hair, hair_tint=hair_tint, tall=tall)
    o = fig.wear(outfit)
    img = fig.image_of(o)
    lref = 0.35 if "elegant" in outfit else 0.25
    ms = F.cloth(name + "Shirt", shirt, img, detail=0.3, rough=0.8, sheen=0.3, lum_ref=lref, emit=0.04)
    ml = F.cloth(name + "Legs", legs, img, detail=0.4, rough=0.8, lum_ref=0.2)
    fig.dye(o, [(0, ms), (None, ml)])
    mv = F.cloth(name + "Vest", vest, rough=0.45, sheen=0.6, emit=0.03)
    _waistcoat(fig, o, mv)
    acc = fig.accessories()
    _bow_tie(fig, acc, F.plain(name + "Tie", SCARLET if vest != SCARLET else YELLOW, rough=0.5, emit=0.05), o)
    if hat == "bowler":
        sx, sy, top, long = _hat_seat(fig, 0.062, 0.098)
        F.bowler(acc.piece("Head"), (sx, sy, top - 0.062), 0.098, acc.mat(F.plain(name + "Hat", DEEP_RED, rough=0.55, sheen=0.6)),
                 acc.mat(F.plain(name + "HatBand", GOLD, rough=0.35, metal=0.6)), long=long)
    elif hat == "boater":
        p = acc.piece("Head")
        straw = acc.mat(F.plain(name + "Hat", (0.80, 0.62, 0.30), rough=0.8, emit=0.03))
        band = acc.mat(F.plain(name + "HatBand", SCARLET, rough=0.6))
        sx, sy, top, long = _hat_seat(fig, 0.058, 0.097)
        c = np.array([sx, sy, top - 0.058])
        first = len(acc.mb.V)
        p.lathe([(0.0, -0.002), (0.16, 0.0), (0.16, 0.012), (0.099, 0.012), (0.097, 0.085), (0.0, 0.085)], c, 22, mat=straw, smooth=False)
        p.lathe([(0.1, 0.014), (0.099, 0.045)], c, 22, mat=band, smooth=False)
        F.oval(p, first, c, long)
    s = fig.wear(shoes)
    fig.dye(s, [(None, F.cloth(name + "Shoe", BLACK, fig.image_of(s), detail=0.3, rough=0.35, lum_ref=0.1))])
    return fig


def juggler_jack():
    return juggler("Jack", dict(gender=1.0, age=0.45, weight=0.45, muscle=0.55, height=0.56, race=(0, 1, 0)), "young_caucasian_male",
                   "short02", "male_casualsuit03", ("stripes", SCARLET, WHITE, 0.022, 0), GOLD, (0.02, 0.02, 0.03), "bowler", eyes="blue", tall=1.79)


def juggler_mei():
    return juggler("Mei", dict(gender=0.0, age=0.4, weight=0.42, muscle=0.5, height=0.45, race=(0.9, 0.1, 0)), "young_asian_female",
                   "braid01", "male_casualsuit03", ("stripes", YELLOW, WHITE, 0.022, 0), SCARLET, ("stripes", SCARLET, WHITE, 0.028, 0), None, tall=1.62)


def juggler_otto():
    return juggler("Otto", dict(gender=1.0, age=0.78, weight=0.62, muscle=0.45, height=0.5, race=(0, 1, 0)), "old_caucasian_male",
                   "short04", "male_casualsuit03", ("stripes", ORANGE, WHITE, 0.03, 2), ("stars", BLUE, GOLD, 0.03), (0.02, 0.02, 0.03),
                   "boater", eyes="grey", hair_tint=(0.5, 0.5, 0.5), tall=1.72)


# ------------------------------------------------------------------ ringmaster
def ringmaster():
    fig = F.Figure("Ringmaster", dict(gender=1.0, age=0.62, weight=0.6, muscle=0.6, height=0.60, race=(0, 0.3, 0.7)),
                   "middleage_african_male", eyes="brown", hair="short01", tall=1.87)
    lm = fig.lm
    o = fig.wear("male_elegantsuit01")
    img = fig.image_of(o)
    coat = F.cloth("RingCoat", SCARLET, img, detail=0.5, rough=0.55, sheen=0.6, lum_ref=0.035, keep_light=(0.25, 0.45), emit=0.05)
    breeches = F.cloth("RingBreeches", WHITE, img, detail=0.3, rough=0.7, lum_ref=0.035, emit=0.03)
    boots = F.plain("RingBoots", BLACK, rough=0.18, sheen=0.3)
    fig.dye(o, [(0, coat), (None, breeches)])
    knee = lm["l-knee"][2]
    waist = lm["pelvis"][2]
    fig.split_faces(o, lambda x, y, z: (z < knee - 0.03) & (np.abs(x) > 0.02), boots)
    s = fig.wear("shoes03")
    fig.dye(s, [(None, boots)])
    gloves(fig)
    acc = fig.accessories()
    gold = acc.mat(F.plain("RingGold", GOLD, rough=0.3, metal=0.9, emit=0.02))
    black = acc.mat(F.plain("RingBlack", BLACK, rough=0.3, sheen=0.5))
    red = acc.mat(F.cloth("RingTail", SCARLET, rough=0.55, sheen=0.6, emit=0.05))
    # tails
    p = acc.piece("Hips")
    zb = waist + 0.10
    yb = fig.front_y(zb, back=True) + 0.03
    for sgn in (-1, 1):
        rows = []
        for t in np.linspace(0, 1, 6):
            z = zb - t * (zb - knee - 0.03)
            w0, w1 = 0.012, 0.15 - 0.07 * t
            y = yb + 0.045 * math.sin(t * math.pi * 0.7) + 0.02 * t
            rows.append([(sgn * w0, y + 0.004, z), (sgn * (w0 + w1) / 2, y + 0.012, z), (sgn * w1, y - 0.01 - 0.02 * t, z)])
        P = np.array(rows)
        p.grid(P if sgn > 0 else P[:, ::-1], mat=red)
    # gold buttons and epaulettes
    for k in range(3):
        z = lm["neck"][2] - 0.17 - 0.085 * k
        bone = "Spine2" if k == 0 else "Spine1"
        for sgn in (-1, 1):
            acc.piece(bone).sphere((sgn * 0.045, fig.front_y(z) - 0.022, z), 0.011, 8, 5, mat=gold)
    for side, sgn in (("Left", 1), ("Right", -1)):
        sh = lm[("l" if sgn > 0 else "r") + "-shoulder"]
        q = acc.piece(side + "Shoulder")
        top = float(fig.co[fig.is_body & (np.abs(fig.co[:, 0] - sh[0]) < 0.03)][:, 2].max()) + 0.03
        q.box((sh[0] - sgn * 0.005, sh[1], top), (0.13, 0.09, 0.018), 0.0, mat=gold)
        for j in range(7):
            a = -0.5 + j / 6.0
            q.cyl((sh[0] + sgn * 0.055, sh[1] + a * 0.085, top), (sh[0] + sgn * 0.08, sh[1] + a * 0.09, top - 0.05), 0.006, 0.005, 5, mat=gold)
    sx, sy, top, long = _hat_seat(fig, 0.06, 0.094)
    fig.marks = {"brim": (sx - 0.115, sy - 0.095 * long, top - 0.055)}       # where his fingers take the brim to tip it
    F.top_hat(acc.piece("Head"), (sx, sy, top - 0.06), 0.094, 0.19, black, acc.mat(F.plain("RingHatBand", SCARLET, rough=0.4, emit=0.05)),
              long=long)
    return fig


# ------------------------------------------------------------------ acrobats
def _suit_fields(fig):
    lm = fig.lm
    co = fig.co
    hand, foot = _like(fig, "Hand"), _like(fig, "Foot", "Toe")
    arm = _like(fig, "Arm", "Hand")
    leg = _like(fig, "UpLeg", "Leg", "Foot", "Toe")
    zn = lm["neck"][2]
    front = fig._front
    crotch = float(front[front[:, 2] > 0.5 * fig.height / 1.67][:, 2].min())
    return dict(hand=hand, foot=foot, arm=arm, leg=leg, zn=zn, crotch=crotch, waist=lm["pelvis"][2] + 0.085)


def acrobat(name, body, skin, hair, style, main, trim, eyes="brown", hair_tint=None, tall=1.7, second=None):
    """style: 'unitard' (neck to ankle, long sleeves), 'singlet' (neck to ankle, bare arms), 'leotard' (bare arms, white
    tights). All sequinned, with a trim-coloured belt and neckline."""
    fig = F.Figure(name, body, skin, eyes=eyes, hair=hair, hair_tint=hair_tint, tall=tall)
    f = _suit_fields(fig)
    zn = f["zn"]
    ny = fig.lm["neck"][1]

    def neckline(x, y, z):
        return np.where(y < ny + 0.02, zn - 0.075 + 0.55 * np.abs(x), zn - 0.02 + 0.3 * np.abs(x))

    def suit(x, y, z):
        v = np.minimum(neckline(x, y, z) - z, 0.5 - f["hand"])
        v = np.minimum(v, (0.5 - f["foot"]) * 0.1)
        if style != "unitard":
            v = np.minimum(v, (0.42 - f["arm"]) * 0.1)
        if style == "leotard":
            v = np.minimum(v, z - (f["crotch"] - 0.012 + 0.85 * np.abs(x)))
        return v

    def tights(x, y, z):
        return np.minimum(f["leg"] - 0.5, (0.5 - f["foot"]))

    def belt(x, y, z):
        return np.minimum(0.02 - np.abs(z - f["waist"]), (0.3 - f["arm"]) * 0.1)

    def trim_line(x, y, z):
        return np.minimum(np.minimum(0.013 - np.abs(neckline(x, y, z) - z), 0.5 - f["arm"]), z - (zn - 0.2))

    def slippers(x, y, z):
        return f["foot"] - 0.5

    if style == "leotard":
        fig.paint(tights, dict(colour=(0.72, 0.62, 0.52), rough=0.45, sheen=0.5))
    fig.paint(suit, dict(colour=main, rough=0.32, metal=0.55, sequins=True, emit=0.05))
    if second is not None:
        # a diagonal sash of the second colour
        def sash(x, y, z):
            return np.minimum(np.minimum(0.05 - np.abs((z - f["waist"] - 0.17) - 1.0 * x) * 0.7, suit(x, y, z)), (0.3 - f["arm"]) * 0.1)
        fig.paint(sash, dict(colour=second, rough=0.3, metal=0.6, sequins=True, emit=0.05))
    fig.paint(belt, dict(colour=trim, rough=0.25, metal=0.85, sequins=True, emit=0.04))
    fig.paint(trim_line, dict(colour=trim, rough=0.25, metal=0.85, emit=0.04))
    fig.paint(slippers, dict(colour=trim if style != "leotard" else WHITE, rough=0.4, metal=0.3))
    sh = fig.wear("shoes03")                                     # soft boots in the trim colour
    fig.dye(sh, [(None, F.cloth(name + "Shoe", trim if style != "leotard" else WHITE, rough=0.4, sheen=0.5, emit=0.03))])
    return fig


def acrobat_lena():
    return acrobat("Lena", dict(gender=0.0, age=0.42, weight=0.36, muscle=0.75, height=0.5, race=(0, 1, 0)), "young_caucasian_female",
                   "ponytail01", "unitard", ("stars", TEAL, GOLD, 0.045), GOLD, eyes="green", tall=1.67, hair_tint=(0.75, 0.5, 0.2))


def acrobat_kenji():
    return acrobat("Kenji", dict(gender=1.0, age=0.42, weight=0.45, muscle=0.9, height=0.5, race=(1, 0, 0)), "young_asian_male",
                   "short02", "singlet", SCARLET, GOLD, second=YELLOW, tall=1.74)


def acrobat_rosa():
    return acrobat("Rosa", dict(gender=0.0, age=0.42, weight=0.38, muscle=0.7, height=0.4, race=(0, 0.6, 0.4)), "young_caucasian_female2",
                   "ponytail01", "leotard", ORANGE, GOLD, second=YELLOW, tall=1.61)


# ------------------------------------------------------------------ visitors
def visitor(name, body, skin, hair, outfit, shoes, eyes="brown", tall=1.75, hair_tint=None, top=None, legs=None):
    fig = F.Figure(name, body, skin, eyes=eyes, hair=hair, hair_tint=hair_tint, tall=tall)
    o = fig.wear(outfit)
    if top is not None:
        img = fig.image_of(o)
        fig.dye(o, [(0, F.cloth(name + "Top", top, img, detail=0.4, rough=0.8, sheen=0.3, lum_ref=0.25, emit=0.03)),
                    (None, F.cloth(name + "Legs", legs, img, detail=0.4, rough=0.8, lum_ref=0.22, emit=0.02))])
    fig.wear(shoes)
    return fig


def visitor_tom():
    return visitor("Tom", dict(gender=1.0, age=0.55, weight=0.6, muscle=0.5, height=0.58, race=(0, 1, 0)), "middleage_caucasian_male",
                   "short04", "male_casualsuit05", "shoes04", eyes="blue", tall=1.81, top=(0.10, 0.36, 0.62), legs=(0.50, 0.40, 0.24))


def visitor_ann():
    return visitor("Ann", dict(gender=0.0, age=0.5, weight=0.5, muscle=0.4, height=0.45, race=(0, 1, 0)), "middleage_caucasian_female",
                   "long01", "female_casualsuit01", "shoes05", eyes="green", tall=1.65, top=(0.80, 0.22, 0.38), legs=(0.68, 0.62, 0.50))


CAST = {
    "Bobo": clown_bobo, "Pip": clown_pip, "Stretch": clown_stretch,
    "Jack": juggler_jack, "Mei": juggler_mei, "Otto": juggler_otto,
    "Ringmaster": ringmaster,
    "Lena": acrobat_lena, "Kenji": acrobat_kenji, "Rosa": acrobat_rosa,
    "Tom": visitor_tom, "Ann": visitor_ann,
}
