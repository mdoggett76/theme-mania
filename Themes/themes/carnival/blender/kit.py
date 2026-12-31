"""Shared pieces for the Carnival scene: drivers, lamps, the flutter modifier, flags, bunting, string lights."""
import math
import os

import bpy
import numpy as np

import bltools as B
import mats as M
from gnkit import GN
from meshkit import MB, along, catenary

N = B.N
TAU = 2 * math.pi
TH = f"(2*pi*frame/{N})"            # the loop angle, for driver expressions
WIND = np.array([0.93, -0.36, 0.0])          # flags stream this way (to the right and a little towards the camera)
WIND /= np.linalg.norm(WIND)


def envf(name, default):
    return float(os.environ.get(name, default))


def drive(owner, path, expr, index=-1):
    """a driver that depends on the frame only (write the loop angle as {TH} in an f-string)"""
    fc = owner.driver_add(path, index) if index >= 0 else owner.driver_add(path)
    fc.driver.type = "SCRIPTED"
    fc.driver.expression = expr
    return fc


def collection(name):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(c)
    return c


def empty(name, loc=(0, 0, 0), rot=(0, 0, 0), parent=None, coll=None):
    o = bpy.data.objects.new(name, None)
    o.location, o.rotation_euler = loc, rot
    (coll or bpy.context.scene.collection).objects.link(o)
    if parent is not None:
        o.parent = parent
    return o


LAMPS = []


def lamp(name, loc, energy, col=M.WARM, kind="POINT", size=0.25, spot=None, aim=None, blend=0.6, parent=None,
         shadow=True, coll=None):
    """a real light. energy in watts (scaled by CV_LAMP); spot = cone angle in degrees; aim = point it looks at"""
    d = bpy.data.lights.new(name, "SPOT" if spot else kind)
    d.color = col[:3]
    d.energy = energy * envf("CV_LAMP", "1.0")
    d.shadow_soft_size = size
    d.use_shadow = shadow
    if spot:
        d.spot_size, d.spot_blend = math.radians(spot), blend
    o = bpy.data.objects.new(name, d)
    o.location = loc
    if aim is not None:
        from mathutils import Vector
        o.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    (coll or collection("Lamps")).objects.link(o)
    if parent is not None:
        o.parent = parent
    LAMPS.append(o)
    return o


# ------------------------------------------------------------------ flutter (flags, pennants, bunting)
_FLUTTER = None


def flutter_group():
    """position += (nx, ny, nz) * (amp sin(ph + k theta) + amp2 sin(ph2 + k2 theta)); k, k2 whole numbers per vertex,
    so the cloth is back where it started after one loop. Vertices without the attributes (amp = 0) stay put."""
    global _FLUTTER
    if _FLUTTER is not None and _FLUTTER.name in bpy.data.node_groups:
        return _FLUTTER
    G = GN("Flutter")
    off = G.m("ADD", G.wave("amp", "ph", "k"), G.wave("amp2", "ph2", "k2"))
    sp = G.node("GeometryNodeSetPosition")
    G.L(G.gi.outputs[0], sp.inputs["Geometry"])
    sc = G.n.new("ShaderNodeVectorMath")
    sc.operation = "SCALE"
    G.L(G.xyz(G.a("nx"), G.a("ny"), G.a("nz")), sc.inputs[0])
    G.L(off, sc.inputs["Scale"])
    G.L(sc.outputs["Vector"], sp.inputs["Offset"])
    _FLUTTER = G.out(sp.outputs[0])
    return _FLUTTER


def add_flutter(obj):
    obj.modifiers.new("Flutter", "NODES").node_group = flutter_group()
    return obj


def pennant(mb, hoist, length, height, mat, rnd, wind=WIND, droop=0.18, tri=True, k=40, nu=18, nv=4, uv_stripes=0):
    """a flag streaming from `hoist` (the top of its pole edge): a triangle (pennant) or rectangle. Flutters as a wave
    running out along it; k whole flaps per loop."""
    hoist = np.asarray(hoist, float)
    u = np.linspace(0, 1, nu + 1)[:, None]
    v = np.linspace(0, 1, nv + 1)[None, :]
    taper = (1 - u) if tri else np.ones_like(u)
    x = u * length
    zc = -height / 2 - droop * length * u ** 1.6                      # centre line sags away from the pole
    z = zc + (0.5 - v) * height * np.maximum(taper, 0.02)
    P = hoist[None, None, :] + wind[None, None, :] * x[:, :, None] + np.array([0, 0, 1.0])[None, None, :] * z[:, :, None]
    nrm = np.cross(wind, [0, 0, 1.0])
    ph0, ph1 = rnd.random() * TAU, rnd.random() * TAU
    uu = np.broadcast_to(u, (nu + 1, nv + 1))
    vv = np.broadcast_to(v, (nu + 1, nv + 1))
    kk = k + rnd.integers(-4, 5)
    mb.grid(P, mat, True, uv=np.stack([uu * max(uv_stripes, 1), vv], -1),
            amp=0.11 * length * uu ** 0.9, ph=ph0 - uu * TAU * 1.35 + vv * 0.6, k=np.full(uu.shape, kk),
            amp2=0.045 * length * uu, ph2=ph1 - uu * TAU * 2.9 - vv * 0.9, k2=np.full(uu.shape, 2 * kk + 17),
            nx=np.full(uu.shape, nrm[0]), ny=np.full(uu.shape, nrm[1]), nz=np.full(uu.shape, 0.0))


def bunting(mb, p0, p1, sag, mats, rnd, step=0.42, size=0.34, line_mat=None, k=30):
    """a line of little triangular flags between two points; they flick in the breeze (whole flicks per loop)"""
    P = catenary(p0, p1, sag, 30)
    if line_mat is not None:
        mb.tube(P, 0.008, 4, line_mat)
    pts = along(P, step, step * 0.5)
    d = np.asarray(p1, float) - np.asarray(p0, float)
    d[2] = 0
    d /= max(np.linalg.norm(d), 1e-9)
    nrm = np.cross(d, [0, 0, 1.0])
    for i, c in enumerate(pts):
        a, b, t = c - d * size * 0.45, c + d * size * 0.45, c - np.array([0, 0, size])
        ph = rnd.random() * TAU
        kk = k + int(rnd.integers(-8, 9))
        mb.add([a, b, t], [(0, 1, 2)], mats[i % len(mats)], amp=[0, 0, 0.09], ph=ph, k=kk, amp2=[0, 0, 0.04],
               ph2=ph * 1.7, k2=2 * kk + 7, nx=nrm[0], ny=nrm[1], nz=0.0)


def string_lights(mb, p0, p1, sag, bulb_mat, wire_mat, step=0.45, r=0.045, ph_step=0.0, ph0=0.0, n=30):
    """a sagging cable with a bulb every `step` metres. Returns the bulb positions."""
    P = catenary(p0, p1, sag, n)
    mb.tube(P, 0.012, 4, wire_mat)
    pts = along(P, step, step * 0.5)
    pts[:, 2] -= r * 1.2
    mb.bulbs(pts, r, bulb_mat, ph=(ph0 + np.arange(len(pts)) * ph_step) % 1.0)
    return pts


def bulb_line(mb, P, step, r, mat, ph_step=0.0, ph0=0.0, offset=None):
    pts = along(P, step, step * 0.5)
    if offset is not None:
        pts = pts + np.asarray(offset, float)
    mb.bulbs(pts, r, mat, ph=(ph0 + np.arange(len(pts)) * ph_step) % 1.0)
    return pts


def key_curves(obj, frames, channels, name=None):
    """store ready-made animation on an object: channels = {(data_path, index): values per frame}. Linear keys."""
    frames = [float(f) for f in frames]
    act = bpy.data.actions.new((name or obj.name) + "Keys")
    if obj.animation_data is None:
        obj.animation_data_create()
    obj.animation_data.action = act
    slot = act.slots.new(id_type="OBJECT", name=obj.name)
    obj.animation_data.action_slot = slot
    strip = act.layers.new("Keys").strips.new(type="KEYFRAME")
    bag = strip.channelbag(slot, ensure=True)
    lin = bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items["LINEAR"].value
    for (path, idx), vals in channels.items():
        fc = bag.fcurves.new(path, index=idx)
        kp = fc.keyframe_points
        kp.add(len(frames))
        kp.foreach_set("co", [x for pair in zip(frames, [float(v) for v in vals]) for x in pair])
        kp.foreach_set("interpolation", [lin] * len(frames))
        fc.update()
