"""The funfair behind the big top: carousel, swing ride, helter-skelter, Ferris wheel, drop tower, a large wooden
roller coaster with a steel loop, and a scatter of small booths. Everything that moves repeats exactly over the loop
(see scene.py for the loop design)."""
import math

import bpy
import numpy as np

import kit as K
import layout as L
import mats as M
from meshkit import MB, along
from props import Pal, gh, place

N = K.N
FPS = 30
TAU = 2 * math.pi

Pal.DEFS.update({
    "rail_red": lambda: M.paint("CoasterRed", (0.55, 0.03, 0.02), rough=0.35, metal=0.3, world=True),
    "timber": lambda: M.paint("CoasterTimber", (0.62, 0.58, 0.50), rough=0.6, dirt=0.45, scale=0.4, world=True, bump=0.0),
    "steelw": lambda: M.paint("RideSteelWhite", (0.66, 0.64, 0.60), rough=0.4, metal=0.2, dirt=0.3, scale=0.3, bump=0.0),
    "b_track": lambda: M.bulb("BulbTrack", (1.0, 0.55, 0.16), 90.0, "chase", k=10, duty=0.5, low=0.25),
    "b_spoke_a": lambda: M.bulb("BulbSpokeA", (1.0, 0.62, 0.2), 80.0, "chase", k=6, duty=0.6, low=0.2),
    "b_spoke_b": lambda: M.bulb("BulbSpokeB", (1.0, 0.12, 0.04), 80.0, "chase", k=6, duty=0.6, low=0.2),
    "b_rim": lambda: M.bulb("BulbRim", (1.0, 0.75, 0.25), 90.0, "chase", k=12, duty=0.5, low=0.3),
    "b_far": lambda: M.bulb("BulbFar", (1.0, 0.6, 0.2), 90.0, "twinkle", k=5),
    "b_far_red": lambda: M.bulb("BulbFarRed", (1.0, 0.1, 0.03), 90.0, "chase", k=8, duty=0.5, low=0.3),
    "b_up": lambda: M.bulb("BulbUp", (1.0, 0.7, 0.2), 110.0, "chase", k=8, duty=0.35, low=0.15),
    "ceiling": lambda: M.glow("CarouselCeiling", (1.0, 0.62, 0.25), 2.2),
    "mirror": lambda: M.flat("Mirror", (0.9, 0.8, 0.6), rough=0.12, metal=1.0),
    "horse_w": lambda: M.flat("HorseWhite", (0.8, 0.76, 0.68), rough=0.35),
    "horse_b": lambda: M.flat("HorseBrown", (0.25, 0.11, 0.05), rough=0.35),
    "horse_k": lambda: M.flat("HorseBlack", (0.03, 0.03, 0.035), rough=0.3),
    # the wheel turns by a quarter turn per loop: its paint must look the same on every spoke (no object-space grime)
    "wheel_steel": lambda: M.flat("WheelSteel", (0.60, 0.58, 0.54), rough=0.45, metal=0.2),
    "wheel_red": lambda: M.flat("WheelRed", M.RED, rough=0.4),
    "spiral": lambda: spiral_paint("HelterSpiral"),
    "booth_glow": lambda: M.glow("BoothGlow", (1.0, 0.55, 0.18), 5.0),
})


def spiral_paint(name):
    """red and yellow bands winding up the helter-skelter (from the lathe's UV: u round, v up)"""
    m, nt = M.B.node_mat(name)
    s = M.S(nt)
    b = nt.nodes["Principled BSDF"]
    u, v, _ = s.sep(s.n("ShaderNodeTexCoord").outputs["UV"])
    band = s.m("GREATER_THAN", s.m("FRACT", s.m("ADD", s.m("MULTIPLY", u, 3.0), s.m("MULTIPLY", v, 7.0))), 0.5)
    col = M.mix(s, band, M.RED, M.YELLOW)
    n1 = M.noise(s, s.pos(), 0.5, 5.0, 0.6)
    col = M.mix(s, s.m("MULTIPLY", M.ss(s, n1, 0.4, 0.8), 0.35), col, (0.05, 0.03, 0.02))
    s.link(col, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.5
    return m


# ------------------------------------------------------------------ Ferris wheel
def ferris_wheel(rnd):
    cx, cy = L.FERRIS_WHEEL
    g = gh(cx, cy)
    R, HUB, HALF, NG = 26.0, 31.0, 1.7, 24
    # the stand
    pal = Pal()
    mb = MB()
    for sy in (-1, 1):
        for sx in (-1, 1):
            foot = np.array([sx * 15.0, sy * 6.5, 0.0])
            top = np.array([0.0, sy * (HALF + 0.9), HUB])
            mb.cyl(foot, top, 0.55, 0.4, 10, pal("steelw"))
            mb.box(foot + [0, 0, 0.4], (2.4, 2.4, 0.8), 0, pal("deep"))
            pts = along(np.array([foot, top]), 0.9, 0.45) + [0, -0.6 if sy < 0 else 0.6, 0]
            if sy < 0:
                mb.bulbs(pts, 0.11, pal("b_up"), ph=(np.arange(len(pts)) / 10.0) % 1.0)
        mb.cyl((-9.5, sy * 4.4, 11.5), (9.5, sy * 4.4, 11.5), 0.25, None, 8, pal("steelw"))
    mb.cyl((0, -HALF - 1.5, HUB), (0, HALF + 1.5, HUB), 0.7, None, 16, pal("steelw"))
    place(mb, "FerrisStand", pal, (cx, cy))
    # the wheel
    pal = Pal()
    mb = MB()
    th = np.linspace(0, TAU, 97)[:-1]
    for sy in (-1, 1):
        y = sy * HALF
        for rr, tr in ((R, 0.16), (R * 0.64, 0.09), (R * 0.3, 0.08)):
            mb.tube(np.stack([rr * np.cos(th), np.full(96, y), rr * np.sin(th)], 1), tr, 6, pal("wheel_steel"), closed=True)
        for k in range(NG):
            a = k * TAU / NG
            d = np.array([math.cos(a), 0, math.sin(a)])
            mb.cyl(d * 1.2 + [0, y, 0], d * R + [0, y, 0], 0.08, None, 6, pal("wheel_steel"), caps=False)
            a2 = (k + 1) * TAU / NG                                         # zig-zag bracing between the rings
            d2 = np.array([math.cos(a2), 0, math.sin(a2)])
            mb.cyl(d * R * 0.64 + [0, y, 0], d2 * R + [0, y, 0], 0.04, None, 4, pal("wheel_steel"), caps=False)
    for k in range(NG):
        a = k * TAU / NG
        d = np.array([math.cos(a), 0, math.sin(a)])
        mb.cyl(d * R + [0, -HALF, 0], d * R + [0, HALF, 0], 0.07, None, 6, pal("wheel_steel"), caps=False)       # gondola axle
        mb.cyl(d * R * 0.64 + [0, -HALF, 0], d * R * 0.64 + [0, HALF, 0], 0.05, None, 6, pal("wheel_steel"), caps=False)
        rs = np.arange(2.2, R - 0.3, 0.8)                                   # bulbs out along the spoke
        pts = d[None, :] * rs[:, None] + [0, -HALF - 0.14, 0]
        mb.bulbs(pts, 0.12, pal("b_spoke_a" if k % 2 == 0 else "b_spoke_b"), ph=(rs / R) % 1.0)
    for rr, step, m_, mult in ((R, 0.62, "b_rim", 2), (R * 0.64, 0.7, "b_far", 1)):
        nb = int(round(TAU * rr / step / NG)) * NG
        a = np.arange(nb) * TAU / nb
        pts = np.stack([rr * np.cos(a), np.full(nb, -HALF - 0.2), rr * np.sin(a)], 1)
        mb.bulbs(pts, 0.12, pal(m_), ph=(a / TAU * NG * mult / 2) % 1.0)
    # hub: a disc with a star of bulbs
    mb.cyl((0, -HALF - 0.35, 0), (0, HALF + 0.35, 0), 1.6, None, 24, pal("wheel_red"))
    for k in range(NG):
        a = k * TAU / NG
        rs = np.arange(0.4, 1.7 if k % 2 else 2.6, 0.3)
        mb.bulbs(np.stack([rs * math.cos(a), np.full(len(rs), -HALF - 0.42), rs * math.sin(a)], 1), 0.09, pal("b_rim"), ph=(rs / 3.0) % 1.0)
    wheel = mb.to_object("FerrisWheel", pal.mats)
    wheel.location = (cx, cy, g + HUB)
    turn = f"{TAU / 4}*frame/{N}"                                           # a quarter turn = 6 gondola steps per loop
    K.drive(wheel, "rotation_euler", turn, 1)
    # gondolas (three colourways, sharing meshes); each hangs level
    meshes = []
    for cname in ("red", "yellow", "orange"):
        gp = Pal()
        gm = MB()
        gm.cyl((0, -HALF + 0.1, 0), (0, -0.75, -0.9), 0.04, None, 5, gp("steelw"), caps=False)
        gm.cyl((0, HALF - 0.1, 0), (0, 0.75, -0.9), 0.04, None, 5, gp("steelw"), caps=False)
        gm.lathe([(0.0, -0.7), (0.7, -0.85), (1.25, -1.15), (1.3, -1.25)], (0, 0, 0), 14, gp(cname))               # roof
        gm.lathe([(1.18, -1.25), (1.18, -2.0)], (0, 0, 0), 14, gp("window"))                                       # lit windows
        gm.lathe([(1.25, -2.0), (1.28, -2.6), (1.05, -3.0), (0.0, -3.0)], (0, 0, 0), 14, gp(cname))               # body
        for k in range(7):
            a = k * TAU / 7
            gm.cyl((1.22 * math.cos(a), 1.22 * math.sin(a), -1.25), (1.22 * math.cos(a), 1.22 * math.sin(a), -2.0), 0.045, None, 4, gp(cname), caps=False)
        o = gm.to_object("GondolaProto" + cname, gp.mats)
        meshes.append(o.data)
        bpy.data.objects.remove(o)
    for k in range(NG):
        a = k * TAU / NG
        o = bpy.data.objects.new(f"Gondola{k:02d}", meshes[k % 3])
        bpy.context.scene.collection.objects.link(o)
        o.parent = wheel
        o.location = (R * math.cos(a), 0, R * math.sin(a))
        K.drive(o, "rotation_euler", f"-{turn}", 1)
    K.lamp("WheelGlow", (cx, cy - 9, g + HUB), 26000, (1.0, 0.55, 0.2), size=6.0)
    K.lamp("WheelBase", (cx, cy - 12, g + 6), 9000, (1.0, 0.6, 0.25), size=3.0)


# ------------------------------------------------------------------ carousel
def horse_mesh(body, saddle="red"):
    pal = Pal()
    mb = MB()
    b = pal(body)
    mb.sphere((0, 0, 0), 1.0, 12, 8, b, scale=(0.62, 0.24, 0.27))                                  # barrel
    mb.cyl((0.42, 0, 0.1), (0.72, 0, 0.62), 0.16, 0.1, 8, b)                                        # neck
    mb.sphere((0.86, 0, 0.66), 1.0, 10, 6, b, scale=(0.26, 0.1, 0.13))                              # head
    for sy in (-1, 1):
        mb.cyl((0.72, sy * 0.06, 0.78), (0.70, sy * 0.07, 0.92), 0.03, 0.005, 4, b)                 # ears
        mb.cyl((0.4, sy * 0.11, -0.12), (0.72, sy * 0.11, -0.42), 0.06, 0.045, 6, b)                # forelegs, galloping
        mb.cyl((0.72, sy * 0.11, -0.42), (0.6, sy * 0.11, -0.72), 0.045, 0.04, 6, b)
        mb.cyl((-0.42, sy * 0.11, -0.12), (-0.62, sy * 0.11, -0.5), 0.07, 0.05, 6, b)               # hind legs
        mb.cyl((-0.62, sy * 0.11, -0.5), (-0.9, sy * 0.11, -0.66), 0.05, 0.04, 6, b)
    mb.cyl((-0.6, 0, 0.1), (-0.95, 0, -0.25), 0.07, 0.02, 6, pal("gold"))                          # tail
    mb.cyl((0.5, 0, 0.3), (0.7, 0, 0.7), 0.05, 0.03, 5, pal("gold"))                                # mane
    mb.sphere((-0.02, 0, 0.2), 1.0, 10, 5, pal(saddle), scale=(0.3, 0.26, 0.12))                    # saddle
    mb.box((0.0, 0, 0.02), (0.5, 0.5, 0.3), 0, pal(saddle))                                         # saddle cloth
    o = mb.to_object("HorseProto", pal.mats)
    me = o.data
    bpy.data.objects.remove(o)
    return me


def carousel(rnd):
    cx, cy = L.CAROUSEL
    g = gh(cx, cy)
    Rf, Hc = 7.0, 4.7
    pal = Pal()
    mb = MB()
    mb.lathe([(Rf + 0.9, 0.0), (Rf + 0.9, 0.22), (Rf + 0.45, 0.22), (Rf + 0.45, 0.45), (0.0, 0.45)], (0, 0, 0), 48, pal("deep"), smooth=False)
    mb.cyl((0, 0, 0), (0, 0, Hc + 5.2), 0.35, 0.2, 10, pal("gold"))
    mb.sphere((0, 0, Hc + 5.3), 0.3, 12, 7, pal("gold"))
    K.pennant(mb, np.array([0, 0, Hc + 6.6]), 1.6, 0.8, pal("c_red"), rnd, k=48, nu=12, nv=3)
    mb.cyl((0, 0, Hc + 5.3), (0, 0, Hc + 6.6), 0.03, None, 6, pal("gold"))
    place(mb, "CarouselBase", pal, (cx, cy), flutter=True)
    pal = Pal()
    mb = MB()
    mb.lathe([(Rf, 0.45), (Rf, 0.62), (0.0, 0.62)], (0, 0, 0), 48, pal("wood"), smooth=False)
    # centre drum: mirrors and gilded pilasters
    for k in range(12):
        a0, a1 = k * TAU / 12, (k + 1) * TAU / 12
        mb.lathe([(1.7, 0.62), (1.7, Hc)], (0, 0, 0), 2, pal("mirror" if k % 2 else "red"), smooth=False, a0=a0, a1=a1)
        mb.cyl((1.74 * math.cos(a0), 1.74 * math.sin(a0), 0.62), (1.74 * math.cos(a0), 1.74 * math.sin(a0), Hc), 0.09, None, 6, pal("gold"))
        pts = np.array([(1.82 * math.cos(a0), 1.82 * math.sin(a0), z) for z in np.arange(1.0, Hc - 0.2, 0.3)])
        mb.bulbs(pts, 0.045, pal("b_warm"))
    # canopy: striped cone, rounding board with two rows of bulbs, glowing ceiling
    mb.lathe([(Rf + 0.75, Hc + 0.75), (Rf * 0.6, Hc + 1.9), (Rf * 0.25, Hc + 3.2), (0.35, Hc + 4.6)], (0, 0, 0), 48, pal("c_redcream"),
             uv_scale=24.0)
    mb.lathe([(Rf + 0.78, Hc + 0.78), (Rf + 0.8, Hc - 0.05)], (0, 0, 0), 48, pal("cream"))
    mb.lathe([(Rf + 0.6, Hc), (0.0, Hc + 0.3)], (0, 0, 0), 48, pal("ceiling"))
    for k in range(24):                                                    # shields on the rounding board
        a = (k + 0.5) * TAU / 24
        c = np.array([(Rf + 0.84) * math.cos(a), (Rf + 0.84) * math.sin(a), Hc + 0.36])
        mb.sphere(c, 0.3, 8, 5, pal("gold" if k % 2 else "red"), scale=(0.35, 0.35, 1.0))
    for zz, m_, off in ((Hc + 0.74, "b_chase", 0.0), (Hc - 0.02, "b_amber", 0.5)):
        nb = 120
        a = np.arange(nb) * TAU / nb
        mb.bulbs(np.stack([(Rf + 0.86) * np.cos(a), (Rf + 0.86) * np.sin(a), np.full(nb, zz)], 1), 0.05, pal(m_), ph=(a / TAU * 24 + off) % 1.0)
    for k in range(12):                                                    # bulbs along the canopy's ribs and under the ceiling
        a = k * TAU / 12
        rs = np.arange(0.8, Rf + 0.6, 0.35)
        mb.bulbs(np.stack([rs * math.cos(a), rs * math.sin(a), Hc + 0.72 + (Rf + 0.75 - rs) * 0.53], 1), 0.045, pal("b_warm"))
        rs = np.arange(2.0, Rf + 0.4, 0.45)
        mb.bulbs(np.stack([rs * math.cos(a + 0.26), rs * math.sin(a + 0.26), np.full(len(rs), Hc - 0.06)], 1), 0.05, pal("b_twinkle"), ph=rs % 1.0)
    rot = mb.to_object("CarouselTurning", pal.mats)
    rot.location = (cx, cy, g)
    K.drive(rot, "rotation_euler", f"3*{K.TH}", 2)
    horses = [horse_mesh("horse_w"), horse_mesh("horse_b", "yellow"), horse_mesh("horse_k"), horse_mesh("horse_w", "blue")]
    pm = MB()
    pp = Pal()
    i = 0
    for rr, n in ((3.3, 9), (4.8, 13), (6.2, 17)):
        for k in range(n):
            a = k * TAU / n + rr
            x, y = rr * math.cos(a), rr * math.sin(a)
            pm.cyl((x, y, 0.62), (x, y, Hc + 0.1), 0.032, None, 6, pp("gold"), caps=False)
            o = bpy.data.objects.new(f"Horse{i:02d}", horses[i % 4])
            bpy.context.scene.collection.objects.link(o)
            o.parent = rot
            o.location = (x, y, 1.9)
            o.rotation_euler = (0, 0, a + math.pi / 2)
            K.drive(o, "location", f"1.95 + 0.32*sin(12*{K.TH} + {i * 2.4:.2f})", 2)
            i += 1
    poles = pm.to_object("CarouselPoles", pp.mats)
    poles.parent = rot
    for k in range(3):
        a = k * TAU / 3 + 0.5
        K.lamp(f"CarouselLamp{k}", (cx + 4.4 * math.cos(a), cy + 4.4 * math.sin(a), g + Hc - 0.6), 900, (1.0, 0.66, 0.3), size=0.6)
    K.lamp("CarouselOut", (cx - 3, cy - 10.5, g + 4.0), 1500, (1.0, 0.62, 0.26), size=1.5)


# ------------------------------------------------------------------ swing ride (chair-o-plane)
def swing_ride(rnd):
    cx, cy = L.SWING_RIDE
    g = gh(cx, cy)
    H = 11.0
    pal = Pal()
    mb = MB()
    mb.lathe([(7.5, 0.0), (7.5, 0.5), (6.9, 0.5), (6.9, 0.8), (0.0, 0.8)], (0, 0, 0), 32, pal("deep"), smooth=False)
    mb.lathe([(1.7, 0.8), (1.25, 2.2), (1.0, 6.0), (0.95, H)], (0, 0, 0), 24, pal("spiral"), uv_scale=1.0)
    for k in range(6):
        a = k * TAU / 6
        zs = np.arange(1.2, H - 0.3, 0.32)
        rr = np.interp(zs, [0.8, 2.2, 6.0, H], [1.7, 1.25, 1.0, 0.95]) + 0.07
        mb.bulbs(np.stack([rr * math.cos(a), rr * math.sin(a), zs], 1), 0.06, pal("b_up"), ph=(zs / 3.0) % 1.0)
    place(mb, "SwingTower", pal, (cx, cy))
    tilt = K.empty("SwingTilt", (cx, cy, g + H), (math.radians(7.0), 0, 0.5))
    pal = Pal()
    mb = MB()
    Rc = 6.2
    mb.lathe([(1.0, -0.6), (Rc, -0.25), (Rc + 0.25, 0.0), (Rc, 0.55), (Rc * 0.55, 1.5), (0.4, 2.6), (0.0, 2.7)], (0, 0, 0), 40, pal("c_yellowred"),
             uv_scale=20.0)
    mb.lathe([(Rc + 0.27, -0.45), (Rc + 0.3, 0.55)], (0, 0, 0), 40, pal("cream"))
    mb.lathe([(Rc, -0.3), (1.0, -0.62)], (0, 0, 0), 40, pal("ceiling"))
    mb.sphere((0, 0, 2.9), 0.35, 12, 7, pal("gold"))
    for zz, m_ in ((-0.4, "b_chase"), (0.5, "b_amber")):
        nb = 100
        a = np.arange(nb) * TAU / nb
        mb.bulbs(np.stack([(Rc + 0.36) * np.cos(a), (Rc + 0.36) * np.sin(a), np.full(nb, zz)], 1), 0.07, pal(m_), ph=(a / TAU * 20) % 1.0)
    for k in range(10):
        a = k * TAU / 10
        rs = np.arange(0.8, Rc, 0.4)
        zz = np.interp(rs, [0.4, Rc * 0.55, Rc], [2.65, 1.55, 0.6])
        mb.bulbs(np.stack([rs * math.cos(a), rs * math.sin(a), zz], 1), 0.06, pal("b_warm"))
    NCH, CL, PHI = 20, 5.6, math.radians(42.0)
    for k in range(NCH):
        a = k * TAU / NCH
        d = np.array([math.cos(a), math.sin(a), 0.0])
        t = np.array([-math.sin(a), math.cos(a), 0.0])
        top = d * (Rc - 0.3) + [0, 0, -0.3]
        seat = top + d * CL * math.sin(PHI) - np.array([0, 0, CL * math.cos(PHI)])
        for sgn in (-1, 1):
            mb.cyl(top + t * sgn * 0.25, seat + t * sgn * 0.25, 0.012, None, 3, pal("steel"), caps=False)
        up = (top - seat) / np.linalg.norm(top - seat)
        mb.beam(seat - t * 0.27, seat + t * 0.27, 0.45, 0.05, pal("red" if k % 2 else "yellow"), up=up)
        back = seat - d * 0.2 + up * 0.28
        mb.beam(back - t * 0.27, back + t * 0.27, 0.05, 0.5, pal("red" if k % 2 else "yellow"), up=up)
        # a plain seated rider (far away: a body, a head, legs)
        if k % 5 != 3:
            mb.sphere(seat + up * 0.42 + d * 0.02, 0.2, 6, 5, pal("dark"), scale=(0.9, 0.9, 1.5))
            mb.sphere(seat + up * 0.86 + d * 0.02, 0.11, 6, 5, pal("toy4"))
            mb.cyl(seat + up * 0.08 + d * 0.1, seat + d * 0.45 - up * 0.3, 0.09, 0.07, 5, pal("dark"))
    rot = mb.to_object("SwingCrown", pal.mats)
    rot.parent = tilt
    K.drive(rot, "rotation_euler", f"5*{K.TH}", 2)
    K.lamp("SwingLamp", (cx - 2, cy - 5, g + H - 1.5), 5000, (1.0, 0.6, 0.22), size=2.0)
    K.lamp("SwingBase", (cx, cy - 9, g + 3.0), 2500, (1.0, 0.62, 0.26), size=1.5)


# ------------------------------------------------------------------ helter-skelter
def helter_skelter(rnd):
    cx, cy = L.HELTER_SKELTER
    pal = Pal()
    mb = MB()
    Ht = 18.0
    def tr(z):
        return 3.7 - 1.5 * z / Ht
    mb.lathe([(tr(z), z) for z in np.linspace(0, Ht, 10)], (0, 0, 0), 32, pal("spiral"), uv_scale=1.0)
    mb.lathe([(2.2, Ht), (3.3, Ht + 0.1), (3.3, Ht + 0.35), (2.3, Ht + 0.35)], (0, 0, 0), 24, pal("deep"), smooth=False)
    for k in range(16):                                                    # gallery railing
        a = k * TAU / 16
        mb.cyl((3.2 * math.cos(a), 3.2 * math.sin(a), Ht + 0.35), (3.2 * math.cos(a), 3.2 * math.sin(a), Ht + 1.4), 0.04, None, 4, pal("yellow"))
    th = np.linspace(0, TAU, 33)[:-1]
    mb.tube(np.stack([3.2 * np.cos(th), 3.2 * np.sin(th), np.full(32, Ht + 1.4)], 1), 0.05, 5, pal("yellow"), closed=True)
    mb.lathe([(2.2, Ht + 0.35), (2.2, Ht + 2.7)], (0, 0, 0), 12, pal("window"))                    # the lit lantern room
    mb.lathe([(2.9, Ht + 2.6), (1.6, Ht + 4.2), (0.5, Ht + 5.6), (0.0, Ht + 6.2)], (0, 0, 0), 24, pal("c_redcream"), uv_scale=16.0)
    mb.sphere((0, 0, Ht + 6.3), 0.25, 10, 6, pal("gold"))
    mb.cyl((0, 0, Ht + 6.3), (0, 0, Ht + 8.3), 0.03, None, 5, pal("gold"))
    K.pennant(mb, np.array([0, 0, Ht + 8.3]), 1.8, 0.9, pal("c_yellow"), rnd, k=46, nu=12, nv=3)
    nb = 40
    a = np.arange(nb) * TAU / nb
    mb.bulbs(np.stack([2.95 * np.cos(a), 2.95 * np.sin(a), np.full(nb, Ht + 2.6)], 1), 0.08, pal("b_chase"), ph=(a / TAU * 8) % 1.0)
    mb.bulbs(np.stack([3.35 * np.cos(a), 3.35 * np.sin(a), np.full(nb, Ht + 0.22)], 1), 0.08, pal("b_amber"), ph=(a / TAU * 8) % 1.0)
    # the slide: a chute winding 3 turns down the tower
    turns, n = 3.0, 180
    t = np.linspace(0, 1, n)
    z = Ht - 1.0 - (Ht - 2.0) * t
    ang = -t * turns * TAU - 1.2
    rin = np.array([tr(v) for v in z]) - 0.05
    P = np.zeros((n, 4, 3))
    for j, (dr, dz) in enumerate(((0.0, 0.1), (0.15, 0.0), (1.45, 0.0), (1.6, 0.75))):
        P[:, j, 0], P[:, j, 1], P[:, j, 2] = (rin + dr) * np.cos(ang), (rin + dr) * np.sin(ang), z + dz
    mb.grid(P, pal("cream"), True)
    rim = P[:, 3, :]
    mb.tube(rim, 0.06, 5, pal("red"))
    pts = along(rim + [0, 0, 0.1], 0.5, 0.25)
    mb.bulbs(pts, 0.075, pal("b_track"), ph=(np.arange(len(pts)) / 10.0) % 1.0)
    for i in range(0, n, 6):                                               # brackets under the chute
        mb.cyl(P[i, 2] - [0, 0, 0.05], (tr(z[i] - 1.2) * math.cos(ang[i]), tr(z[i] - 1.2) * math.sin(ang[i]), max(z[i] - 1.2, 0)), 0.05, None, 4, pal("deep"))
    place(mb, "HelterSkelter", pal, (cx, cy), flutter=True)
    g = gh(cx, cy)
    K.lamp("HelterLamp", (cx - 6, cy - 9, g + 7.0), 6000, (1.0, 0.62, 0.25), size=2.5)
    K.lamp("HelterTop", (cx, cy - 4.5, g + Ht + 1.5), 1500, (1.0, 0.66, 0.3), size=1.0)


# ------------------------------------------------------------------ drop tower
def drop_tower(rnd):
    cx, cy = L.DROP_TOWER
    g = gh(cx, cy)
    Ht, W = 56.0, 1.6
    pal = Pal()
    mb = MB()
    mb.box((0, 0, 1.0), (9, 9, 2.0), 0, pal("deep"))
    corners = [(-W, -W), (W, -W), (W, W), (-W, W)]
    for i, (x, y) in enumerate(corners):
        mb.cyl((x, y, 2), (x, y, Ht), 0.2, None, 8, pal("steelw"), caps=False)
        x2, y2 = corners[(i + 1) % 4]
        for lv in np.arange(2.0, Ht - 0.1, 3.6):
            mb.cyl((x, y, lv), (x2, y2, lv), 0.07, None, 4, pal("steelw"), caps=False)
            mb.cyl((x, y, lv), (x2, y2, min(lv + 3.6, Ht)), 0.06, None, 4, pal("steelw"), caps=False)
        if y < 0 or x < 0:
            zs = np.arange(3.0, Ht, 0.75)
            mb.bulbs(np.stack([np.full(len(zs), x * 1.18), np.full(len(zs), y * 1.18), zs], 1), 0.13, pal("b_up"), ph=(zs / 9.0) % 1.0)
    mb.lathe([(3.0, Ht), (3.2, Ht + 0.8), (2.2, Ht + 1.6), (0.3, Ht + 3.4), (0.0, Ht + 3.5)], (0, 0, 0), 16, pal("red"))
    nb = 32
    a = np.arange(nb) * TAU / nb
    mb.bulbs(np.stack([3.3 * np.cos(a), 3.3 * np.sin(a), np.full(nb, Ht + 0.8)], 1), 0.16, pal("b_far_red"), ph=(a / TAU * 4) % 1.0)
    mb.sphere((0, 0, Ht + 4.3), 0.5, 10, 6, pal("b_far_red"))
    place(mb, "DropTower", pal, (cx, cy))
    # the carriage: a ring of seats that climbs slowly and drops, twice per loop
    pal = Pal()
    mb = MB()
    mb.lathe([(2.4, 0.9), (4.0, 0.7), (4.2, 0.0), (4.0, -0.5), (2.4, -0.3)], (0, 0, 0), 24, pal("red"))
    for k in range(16):
        a = k * TAU / 16
        d = np.array([math.cos(a), math.sin(a), 0])
        mb.box(d * 4.45 + [0, 0, -0.1], (0.5, 0.7, 1.3), a, pal("yellow"))
        mb.sphere(d * 4.75 + [0, 0, 0.1], 0.22, 6, 5, pal("dark"), scale=(0.9, 0.9, 1.5))
        mb.sphere(d * 4.75 + [0, 0, 0.55], 0.12, 6, 5, pal("toy4"))
        mb.cyl(d * 4.8 + [0, 0, -0.2], d * 4.95 + [0, 0, -0.85], 0.09, 0.07, 5, pal("dark"))
    nb = 48
    a = np.arange(nb) * TAU / nb
    mb.bulbs(np.stack([4.25 * np.cos(a), 4.25 * np.sin(a), np.full(nb, 0.78)], 1), 0.13, pal("b_rim"), ph=(a / TAU * 24) % 1.0)
    mb.bulbs(np.stack([4.1 * np.cos(a), 4.1 * np.sin(a), np.full(nb, -0.55)], 1), 0.13, pal("b_far"), ph=(a / TAU * 5) % 1.0)
    car = mb.to_object("DropCarriage", pal.mats)
    period = N // 2

    def zc(f):
        f = f % period
        lo, hi = 4.0, 50.0
        if f < 330:                                       # the slow climb
            u = f / 330
            return lo + (hi - lo) * (u * u * (3 - 2 * u))
        if f < 400:                                       # hanging at the top
            return hi
        if f < 452:                                       # the drop: free fall, then the brakes
            u = (f - 400) / 52
            return hi - (hi - lo) * (u ** 2 * (1.8 - 0.8 * u))
        u = min(1.0, (f - 452) / 30)                      # a small bounce on the brakes
        return lo + 0.5 * math.sin(u * math.pi) * (1 - u)
    frames = list(range(-2, N + 3))
    K.key_curves(car, frames, {("location", 2): [g + zc(f) for f in frames]})
    car.location = (cx, cy, g + 4.0)
    K.lamp("DropTowerLamp", (cx + 4, cy - 12, g + 18.0), 22000, (1.0, 0.5, 0.2), size=4.0)


# ------------------------------------------------------------------ roller coaster
def catmull_closed(P, per=14):
    """centripetal Catmull-Rom through the points of a closed loop"""
    P = np.asarray(P, float)
    n = len(P)
    out = []
    for i in range(n):
        p0, p1, p2, p3 = P[(i - 1) % n], P[i], P[(i + 1) % n], P[(i + 2) % n]
        t0 = 0.0
        t1 = t0 + np.linalg.norm(p1 - p0) ** 0.5
        t2 = t1 + np.linalg.norm(p2 - p1) ** 0.5
        t3 = t2 + np.linalg.norm(p3 - p2) ** 0.5
        for t in np.linspace(t1, t2, per, endpoint=False):
            a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
            a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
            a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
            b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
            b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
            out.append((t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2)
    return np.array(out)


def smooth_closed(A, passes):
    for _ in range(passes):
        A = (np.roll(A, 1, 0) + A * 2 + np.roll(A, -1, 0)) / 4
    return A


def coaster_track():
    """the centre line of the track (closed), every 0.5 m, with tangent, up and side vectors, speed and time"""
    Y0, Y1 = 144.0, 127.0                                                                       # back lane (lift), front lane
    pts = [(-22, Y0, 5), (-12, Y0, 5), (-4, Y0, 5.3)]
    pts += [(x, Y0, 5.5 + 0.56 * x) for x in (4, 22, 44, 64, 78)]                                # the lift hill, rising to the right
    pts += [(88, Y0, 53.2), (96, Y0 - 0.6, 54.2), (105, Y0 - 4, 53.8), (109, Y0 - 9, 52.5), (106, Y0 - 14, 50.5), (98, Y0 - 17, 48.0)]
    pts += [(89, Y1, 43), (78, Y1, 26), (70, Y1, 12.5), (62, Y1, 6), (55, Y1, 4.6)]              # the first drop, heading left
    lc, lr = 40.0, 14.5                                                                         # the vertical loop
    loop_i0 = len(pts)
    for ph in range(0, 361, 30):
        a = math.radians(ph)
        pts.append((lc - lr * math.sin(a), Y1 - 4.0 * ph / 360.0, 4.5 + lr - lr * math.cos(a)))
    loop_i1 = len(pts)
    Y2 = Y1 - 4.2
    pts += [(28, Y2, 4.8), (20, Y2, 11), (12, Y2, 24), (4, Y2, 31.5), (-4, Y2, 24), (-12, Y2, 11), (-19, Y2, 5.5)]   # camelback
    pts += [(-27, Y1 - 3, 5), (-33, Y1 + 4, 5), (-33, Y1 + 11, 5), (-28, Y0 - 0.5, 5)]           # low turn back to the station
    P = catmull_closed(pts, 16)
    seg = np.linalg.norm(np.roll(P, -1, 0) - P, axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    total = s[-1]
    n = int(round(total / 0.5))
    ds = total / n
    d = np.arange(n) * ds
    Pc = np.concatenate([P, P[:1]])
    P = np.stack([np.interp(d, s, Pc[:, k]) for k in range(3)], 1)
    P = smooth_closed(P, 6)
    T = np.roll(P, -1, 0) - np.roll(P, 1, 0)
    T /= np.linalg.norm(T, axis=1)[:, None]
    Kv = smooth_closed((np.roll(T, -1, 0) - np.roll(T, 1, 0)) / (2 * ds), 10)                   # curvature vector
    # where the control points fall along the resampled track (for the lift and the loop)
    idx = lambda i: int(round(s[i * 16] / ds)) % n
    lift0, lift1 = idx(2), idx(9)
    loop0, loop1 = idx(loop_i0), idx(loop_i1 - 1)
    v = np.sqrt(np.maximum(2 * 9.81 * (56.0 - P[:, 2]), 30.0))
    chain = np.zeros(n)
    chain[:lift1] = 1.0                                                                          # station + lift: chain speed
    chain[-int(40 / ds):] = np.linspace(0, 1, int(40 / ds)) ** 2                                 # the brake run into the station
    chain = smooth_closed(chain, 60)
    v = v * (1 - chain) + 6.5 * chain
    v = smooth_closed(v, 8)
    U = Kv * (v ** 2)[:, None] + np.array([0, 0, 9.81])
    U[:lift1] = [0, 0, 1.0]
    # Outside the vertical loop the track must stay the right way up. Where the train is light in its seat (over the
    # camelback, and on the straight of the first drop) the sum above passes through zero and points DOWN, which
    # turned the rails, spine, bulbs and trains upside down from one track sample to the next. Keep the part of it
    # that points up out of the track (N0: straight up, less its part along the track) at 0.4 g or more there.
    N0 = np.array([0, 0, 1.0]) - T * T[:, 2:3]
    N0 /= np.maximum(np.linalg.norm(N0, axis=1), 1e-6)[:, None]
    upright = np.ones(n, bool)
    upright[:lift1] = False
    upright[loop0:loop1 + 1] = False
    # the stretches that used to come out upside down never carried timber trestle; coaster() still leaves it off them
    light = upright & (np.sum(smooth_closed(U, 20) * N0, axis=1) < 0.0)
    un = np.sum(U * N0, axis=1)
    U[upright] += (N0 * (np.maximum(un, 0.4 * 9.81) - un)[:, None])[upright]
    U = smooth_closed(U, 20)
    U -= T * np.sum(U * T, axis=1)[:, None]
    U /= np.linalg.norm(U, axis=1)[:, None]
    Bn = np.cross(T, U)
    t = np.concatenate([[0], np.cumsum(ds / ((v + np.roll(v, -1)) / 2))])
    return dict(P=P, T=T, U=U, B=Bn, v=v, t=t, ds=ds, n=n, total=total, lift=(lift0, lift1), loop=(loop0, loop1), light=light)


def coaster(rnd):
    tr = coaster_track()
    P, T, U, Bn, n, ds = tr["P"], tr["T"], tr["U"], tr["B"], tr["n"], tr["ds"]
    circuit = tr["t"][-1]
    print(f"coaster: {tr['total']:.0f} m of track, top {P[:, 2].max():.1f} m, natural circuit {circuit:.1f} s (run as 80 s), "
          f"top speed {tr['v'].max() * circuit / 80:.1f} m/s")
    pal = Pal()
    mb = MB()
    gz = np.array([gh(x, y) for x, y in P[:, :2]])
    P = P + np.stack([np.zeros(n), np.zeros(n), gz], 1)
    for off, r_, m_ in ((0.6, 0.11, "rail_red"), (-0.6, 0.11, "rail_red")):
        mb.tube(P + Bn * off, r_, 6, pal(m_), closed=True)
    mb.tube(P - U * 0.5, 0.2, 6, pal("rail_red"), closed=True)
    for i in range(0, n, 3):                                               # ties
        mb.beam(P[i] + Bn[i] * 0.6, P[i] - U[i] * 0.42, 0.1, 0.1, pal("rail_red"))
        mb.beam(P[i] - Bn[i] * 0.6, P[i] - U[i] * 0.42, 0.1, 0.1, pal("rail_red"))
    # chase lights along the outside of the track
    idx = np.arange(0, n, 4)
    # (on the stretches that used to come out upside down the bulbs stay where they have always been: on the
    # camera's side of the camelback, where they can be seen; on the track's other side they hide behind it)
    side = np.where(tr["light"][idx], -1.0, 1.0)[:, None]
    mb.bulbs(P[idx] + (Bn[idx] * 0.95 + U[idx] * 0.1) * side, 0.17, pal("b_track"), ph=(np.arange(len(idx)) / 12.0) % 1.0)
    lo0, lo1 = tr["loop"]
    # timber trestle under everything that is the right way up and off the ground
    step = int(round(5.0 / ds))
    LV = 5.0
    bents = {}
    for i in range(0, n, step):
        if lo0 - 6 <= i <= lo1 + 6 or U[i, 2] < 0.55 or tr["light"][i]:
            continue
        top = P[i, 2] - 0.7
        g0 = gz[i]
        if top - g0 < 2.0:
            continue
        th_ = np.array([T[i, 0], T[i, 1], 0.0])
        th_ /= np.linalg.norm(th_)
        h = np.cross([0, 0, 1.0], th_)
        base = np.array([P[i, 0], P[i, 1], 0.0])
        hgt = top - g0
        posts = [(-1.4, 0.0), (1.4, 0.0)]
        if hgt > 12:
            posts += [(-1.4, hgt / 5.5), (1.4, hgt / 5.5)]                # outer raking posts: (top offset, extra spread at the ground)
        feet = []
        for off, spread in posts:
            sg = 1 if off > 0 else -1
            a = base + h * (off + sg * spread) + [0, 0, g0]
            b = base + h * off + [0, 0, top]
            mb.beam(a, b, 0.22, 0.22, pal("timber"))
            feet.append((a, b))
        mb.beam(base + h * -1.6 + [0, 0, top], base + h * 1.6 + [0, 0, top], 0.22, 0.26, pal("timber"))
        levels = np.arange(math.ceil((g0 + 1.5) / LV) * LV, top - 1.0, LV)
        def at(pair, z):
            a, b = pair
            return a + (b - a) * (z - a[2]) / (b[2] - a[2])
        outer = feet[2:] if len(feet) > 2 else feet[:2]
        prev = None
        for z in levels:
            l, r = at(outer[0], z), at(outer[1], z)
            mb.beam(l, r, 0.16, 0.18, pal("timber"))
            if prev is not None:
                mb.beam(prev[0], r, 0.13, 0.13, pal("timber"))
                mb.beam(prev[1], l, 0.13, 0.13, pal("timber"))
            prev = (l, r)
        bents[i] = (feet[:2], levels, top)
    keys = sorted(bents)
    for a, b in zip(keys, keys[1:] + keys[:1]):
        if (b - a) % n != step:
            continue
        fa, la, ta = bents[a]
        fb, lb, tb = bents[b]
        for side in (0, 1):
            prev = None
            for z in sorted(set(la) & set(lb)):
                pa, pb = at_post(fa[side], z), at_post(fb[side], z)
                mb.beam(pa, pb, 0.14, 0.16, pal("timber"))
                if prev is not None and side == 0:
                    mb.beam(prev, pb, 0.11, 0.11, pal("timber"))
                prev = pa
            mb.beam(fa[side][1] + [0, 0, 0.9], fb[side][1] + [0, 0, 0.9], 0.1, 0.1, pal("timber"))        # handrail
    # steel columns for the loop
    for i in (lo0 + (lo1 - lo0) // 4, lo0 + 3 * (lo1 - lo0) // 4, lo0 + (lo1 - lo0) // 8, lo0 + 7 * (lo1 - lo0) // 8):
        p = P[i]
        foot = np.array([p[0] + (4.0 if p[0] > 40 else -4.0), p[1] + 5.0, gz[i]])
        mb.cyl(foot, p - U[i] * 0.5, 0.32, 0.22, 8, pal("steelw"))
        mb.cyl(np.array([foot[0], p[1] - 5.0, gz[i]]), p - U[i] * 0.5, 0.32, 0.22, 8, pal("steelw"))
    # the station
    sx, sy = -13.0, 144.0
    sg = gh(sx, sy)
    mb.box((sx, sy, sg + 2.0), (20, 7, 4.0), 0, pal("deep"))
    mb.box((sx, sy, sg + 8.6), (22, 9, 0.4), 0, pal("red"))
    for x in np.arange(sx - 10, sx + 10.1, 4.0):
        for y in (sy - 4, sy + 4):
            mb.cyl((x, y, sg + 4), (x, y, sg + 8.6), 0.15, None, 6, pal("steelw"))
    rect = np.array([(sx - 11, sy - 4.6, sg + 8.6), (sx + 11, sy - 4.6, sg + 8.6)])
    pts = along(rect, 0.6, 0.3)
    mb.bulbs(pts, 0.15, pal("b_far"), ph=rnd.random(len(pts)))
    mb.to_object("Coaster", pal.mats)
    # the trains: the circuit takes two loops; two trains half a circuit apart make the picture repeat every loop
    tt = tr["t"] * (2 * N / FPS) / circuit                                 # time at each track sample, rescaled to 80 s
    sd = np.arange(n + 1) * ds
    car_m = car_mesh()
    frames = np.arange(-2, N + 3)
    for j in range(2):
        for c in range(6):
            tau = (frames / FPS + j * N / FPS) % (2 * N / FPS)
            s_at = (np.interp(tau, tt, sd) - c * 2.55) % tr["total"]
            fi = s_at / ds
            i0 = np.floor(fi).astype(int) % n
            i1 = (i0 + 1) % n
            w = (fi - np.floor(fi))[:, None]
            Pp = P[i0] * (1 - w) + P[i1] * w
            Tt = T[i0] * (1 - w) + T[i1] * w
            Uu = U[i0] * (1 - w) + U[i1] * w
            Tt /= np.linalg.norm(Tt, axis=1)[:, None]
            Uu -= Tt * np.sum(Uu * Tt, axis=1)[:, None]
            Uu /= np.linalg.norm(Uu, axis=1)[:, None]
            Bb = np.cross(Uu, Tt)                                          # local y (left) so that x = forward, z = up
            Q = quats(Tt, Bb, Uu)
            o = bpy.data.objects.new(f"CoasterCar{j}{c}", car_m)
            bpy.context.scene.collection.objects.link(o)
            o.rotation_mode = "QUATERNION"
            ch = {("location", k): Pp[:, k] + Uu[:, k] * 0.25 for k in range(3)}
            ch.update({("rotation_quaternion", k): Q[:, k] for k in range(4)})
            K.key_curves(o, frames, ch)
    # floodlights on the trestle (the bulbs are not sampled as lamps)
    for x, y, z, e in ((0, 114, 5, 18000), (28, 114, 5, 18000), (56, 114, 5, 20000), (84, 116, 6, 24000), (40, 136, 5, 16000), (72, 136, 5, 20000), (96, 134, 20, 16000)):
        K.lamp(f"CoasterFlood{x}", (x, y, gh(x, y) + z), e, (1.0, 0.52, 0.2), size=5.0)


def at_post(pair, z):
    a, b = pair
    return a + (b - a) * (z - a[2]) / (b[2] - a[2])


def quats(X, Y, Z):
    """rotation matrices with columns X, Y, Z -> quaternions (w, x, y, z), kept continuous from frame to frame"""
    out = np.zeros((len(X), 4))
    prev = None
    for i in range(len(X)):
        m = np.stack([X[i], Y[i], Z[i]], 1)
        tr_ = m[0, 0] + m[1, 1] + m[2, 2]
        if tr_ > 0:
            s = math.sqrt(tr_ + 1.0) * 2
            q = np.array([0.25 * s, (m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s])
        elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
            s = math.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
            q = np.array([(m[2, 1] - m[1, 2]) / s, 0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s])
        elif m[1, 1] > m[2, 2]:
            s = math.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
            q = np.array([(m[0, 2] - m[2, 0]) / s, (m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s])
        else:
            s = math.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
            q = np.array([(m[1, 0] - m[0, 1]) / s, (m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s])
        if prev is not None and np.dot(q, prev) < 0:
            q = -q
        out[i] = prev = q
    return out


def car_mesh():
    pal = Pal()
    mb = MB()
    mb.box((0, 0, 0.45), (2.3, 1.5, 0.7), 0, pal("red"))
    mb.box((0.95, 0, 0.75), (0.5, 1.5, 0.5), 0, pal("yellow"))
    mb.box((-1.0, 0, 0.9), (0.2, 1.4, 0.9), 0, pal("yellow"))
    for x in (-0.35, 0.45):                                                # riders, two abreast
        for y in (-0.36, 0.36):
            mb.sphere((x, y, 1.05), 0.24, 6, 5, pal("dark"), scale=(0.9, 0.9, 1.4))
            mb.sphere((x, y, 1.5), 0.13, 6, 5, pal("toy4"))
    mb.bulbs(np.array([(1.2, -0.5, 0.6), (1.2, 0.5, 0.6), (-1.15, -0.5, 0.6), (-1.15, 0.5, 0.6), (0, -0.78, 0.5), (0, 0.78, 0.5)]), 0.14, pal("b_far"))
    o = mb.to_object("CarProto", pal.mats)
    me = o.data
    bpy.data.objects.remove(o)
    return me


# ------------------------------------------------------------------ small booths filling the fairground
def booths(rnd):
    pal = Pal()
    mb = MB()
    spots = [(-70, 96), (-55, 104), (-42, 92), (-80, 118), (-38, 112), (-25, 126), (-8, 118), (4, 104), (14, 96), (48, 124), (60, 112),
             (70, 128), (56, 96), (74, 100), (86, 116), (-48, 138), (-20, 142), (44, 140), (62, 146), (88, 138), (-90, 140), (100, 124),
             (-64, 150), (78, 152)]
    cvs = ["c_redcream", "c_yellowred", "c_orangecream"]
    spots = [p for p in spots if not (-38 < p[0] < 114 and 117 < p[1] < 150)] + [(-100, 104), (-18, 104), (66, 104), (92, 100), (118, 112)]
    for i, (x, y) in enumerate(spots):
        g = gh(x, y)
        w, d, h = rnd.uniform(4.5, 7), rnd.uniform(3.5, 5), rnd.uniform(2.8, 3.4)
        rz = rnd.uniform(-0.5, 0.5)
        c, s = math.cos(rz), math.sin(rz)
        mb.box((x, y, g + h / 2), (w, d, h), rz, pal("deep" if i % 2 else "red"))
        mb.box((x + s * (d / 2 + 0.03), y - c * (d / 2 + 0.03), g + h * 0.58), (w * 0.86, 0.05, h * 0.6), rz, pal("booth_glow"))
        rr = math.hypot(w, d) / 2 + 0.5
        mb.lathe([(rr, h), (rr * 0.5, h + 1.3), (0.0, h + 2.4)], (x, y, g), 4, pal(cvs[i % 3]), smooth=False, a0=rz + math.atan2(d, w),
                 a1=rz + math.atan2(d, w) + TAU, uv_scale=16.0)
        line = np.array([(x - c * w / 2 + s * (d / 2 + 0.3), y - s * w / 2 - c * (d / 2 + 0.3), g + h + 0.1),
                         (x + c * w / 2 + s * (d / 2 + 0.3), y + s * w / 2 - c * (d / 2 + 0.3), g + h + 0.1)])
        pts = along(line, 0.4, 0.2)
        mb.bulbs(pts, 0.09, pal("b_far" if i % 2 else "b_far_red"), ph=(np.arange(len(pts)) / 6.0) % 1.0)
        if i % 3 == 0:
            K.lamp(f"BoothLamp{i}", (x + s * (d / 2 + 2.5), y - c * (d / 2 + 2.5), g + 3.0), 2600, (1.0, 0.6, 0.24), size=1.5)
    # masts with strings of lights criss-crossing the fairground
    masts = [(-74, 108), (-30, 100), (6, 110), (54, 106), (86, 104), (-52, 118), (-8, 116), (36, 116), (74, 116), (-96, 122), (108, 112)]
    tops = []
    for x, y in masts:
        g = gh(x, y)
        mb.cyl((x, y, g), (x, y, g + 12), 0.12, 0.08, 6, pal("white"))
        tops.append(np.array([x, y, g + 11.8]))
    for a, b in ((0, 1), (1, 2), (2, 3), (3, 4), (5, 6), (6, 7), (7, 8), (0, 5), (1, 6), (2, 7), (3, 8), (9, 0), (9, 5), (4, 10), (8, 10), (1, 5),
                 (2, 6), (3, 7)):
        K.string_lights(mb, tops[a], tops[b], 2.5, pal("b_far"), pal("wire"), step=1.1, r=0.12, ph0=rnd.random(), ph_step=0.37)
    mb.to_object("Booths", pal.mats)
    for x, y, e in ((-55, 110, 30000), (-10, 105, 30000), (40, 112, 30000), (80, 120, 30000), (10, 132, 30000)):
        K.lamp(f"FairGlow{x}", (x, y, gh(x, y) + 11.0), e, (1.0, 0.55, 0.2), size=5.0)


def build(rnd):
    ferris_wheel(rnd)
    carousel(rnd)
    swing_ride(rnd)
    helter_skelter(rnd)
    drop_tower(rnd)
    coaster(rnd)
    booths(rnd)
