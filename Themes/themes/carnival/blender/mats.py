"""Materials for the Carnival scene (all procedural). Each maker caches by name, so asking twice gives the same one."""
import math
import os

import bpy

import bltools as B
import layout as L
from gnkit import S

_CACHE = {}
TAU = 2 * math.pi


def envf(name, default):
    return float(os.environ.get(name, default))


def cached(fn):
    def wrap(name, *a, **k):
        if name not in _CACHE:
            _CACHE[name] = fn(name, *a, **k)
        return _CACHE[name]
    return wrap


def reset():
    _CACHE.clear()


def ss(s, x, a, b):
    """smoothstep(a, b, x) as a node"""
    n = s.n("ShaderNodeMapRange")
    n.interpolation_type = "SMOOTHSTEP"
    n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = a, b
    s.link(x, n.inputs["Value"]) if isinstance(x, bpy.types.NodeSocket) else setattr(n.inputs["Value"], "default_value", x)
    return n.outputs["Result"]


def mix(s, fac, a, b, blend="MIX"):
    n = s.n("ShaderNodeMix")
    n.data_type, n.blend_type = "RGBA", blend
    for sock, v in ((n.inputs[0], fac), (n.inputs[6], a), (n.inputs[7], b)):
        if isinstance(v, bpy.types.NodeSocket):
            s.link(v, sock)
        else:
            sock.default_value = v if not isinstance(v, tuple) else (*v[:3], 1.0)
    return n.outputs[2]


def noise(s, vec, scale, detail=4.0, rough=0.55, vscale=None):
    n = s.n("ShaderNodeTexNoise", Scale=scale, Detail=detail, Roughness=rough)
    if vscale is not None:
        vec = s.v("MULTIPLY", vec, vscale)
    s.link(vec, n.inputs["Vector"])
    return n.outputs["Fac"]


def obj_coord(s):
    return s.n("ShaderNodeTexCoord").outputs["Object"]


# ------------------------------------------------------------------ painted / plain surfaces
@cached
def paint(name, col, rough=0.5, metal=0.0, dirt=0.35, scale=2.0, bump=0.06, world=False, emit=0.0):
    """painted wood or steel with grime and a little unevenness"""
    m, nt = B.node_mat(name)
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    p = s.pos() if world else obj_coord(s)
    n1 = noise(s, p, scale, 6.0, 0.6)
    n2 = noise(s, p, scale * 9, 3.0, 0.5)
    grime = ss(s, n1, 0.35, 0.75)
    dark = tuple(c * 0.35 for c in col[:3])
    c1 = mix(s, s.m("MULTIPLY", grime, dirt), col, dark)
    c2 = mix(s, s.m("MULTIPLY", n2, 0.25), c1, tuple(min(1.0, c * 1.25 + 0.01) for c in col[:3]))
    s.link(c2, b.inputs["Base Color"])
    s.link(s.m("ADD", rough, s.m("MULTIPLY", grime, 0.25)), b.inputs["Roughness"])
    b.inputs["Metallic"].default_value = metal
    if bump:
        bp = s.n("ShaderNodeBump", Strength=bump, Distance=0.02)
        s.link(s.m("ADD", n1, s.m("MULTIPLY", n2, 0.4)), bp.inputs["Height"])
        s.link(bp.outputs[0], b.inputs["Normal"])
    if emit:
        s.link(c2, b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = emit
    return m


@cached
def wood(name, col=(0.16, 0.09, 0.045), rough=0.75):
    """bare planks: grain stretched along the object's longest direction is not known, so use fine streaky noise"""
    m, nt = B.node_mat(name)
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    p = obj_coord(s)
    g = noise(s, p, 6.0, 5.0, 0.6, vscale=(1.0, 14.0, 14.0))
    g2 = noise(s, p, 1.5, 3.0, 0.5)
    c = mix(s, g, tuple(x * 0.45 for x in col), tuple(min(1, x * 1.5) for x in col))
    c = mix(s, s.m("MULTIPLY", g2, 0.5), c, tuple(x * 0.3 for x in col))
    s.link(c, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    bp = s.n("ShaderNodeBump", Strength=0.25, Distance=0.01)
    s.link(g, bp.inputs["Height"])
    s.link(bp.outputs[0], b.inputs["Normal"])
    return m


@cached
def flat(name, col, rough=0.6, metal=0.0, emit=0.0, emit_col=None):
    m, nt = B.node_mat(name)
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col[:3], 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*(emit_col or col)[:3], 1)
        b.inputs["Emission Strength"].default_value = emit
    return m


# ------------------------------------------------------------------ canvas
@cached
def canvas(name, col_a, col_b, trans=0.30, seam=True, dirt=0.5, stripe_scale=1.0):
    """tent canvas: stripes from the UV map (u counts panels, colour changes every panel; v runs 0 top .. 1 bottom),
    stitched seams, weathering, a fine weave, and some light let through from inside"""
    m, nt = B.node_mat(name)
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    uv = s.n("ShaderNodeTexCoord").outputs["UV"]
    u, v, _ = s.sep(uv)
    u = s.m("MULTIPLY", u, stripe_scale)
    stripe = s.m("GREATER_THAN", s.m("FRACT", s.m("MULTIPLY", u, 0.5)), 0.5)
    col = mix(s, stripe, col_a, col_b)
    p = obj_coord(s)
    n1 = noise(s, p, 0.35, 6.0, 0.62)                       # big weather stains
    n2 = noise(s, p, 2.5, 5.0, 0.6, vscale=(1.0, 1.0, 0.25))   # streaks running down
    n3 = noise(s, p, 30.0, 2.0, 0.5)
    stain = s.m("MULTIPLY", s.m("ADD", ss(s, n1, 0.42, 0.78), s.m("MULTIPLY", ss(s, n2, 0.45, 0.8), 0.6)), dirt)
    stain = s.m("ADD", stain, s.m("MULTIPLY", ss(s, v, 0.75, 1.0), dirt * 0.5))        # grubbier at the bottom
    col = mix(s, s.m("MINIMUM", stain, 0.8), col, (0.045, 0.03, 0.022))
    if seam:
        d = s.m("ABSOLUTE", s.m("SUBTRACT", s.m("FRACT", u), 0.5))
        sm = ss(s, d, 0.465, 0.495)
        col = mix(s, s.m("MULTIPLY", sm, 0.55), col, (0.03, 0.02, 0.015))
    col = mix(s, s.m("MULTIPLY", n3, 0.18), col, (1.0, 0.95, 0.85))
    s.link(col, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.82
    if "Sheen Weight" in b.inputs:
        b.inputs["Sheen Weight"].default_value = 0.25
    # weave + slack wrinkles
    wv = s.n("ShaderNodeTexWave", Scale=220.0, Distortion=0.0)
    s.link(p, wv.inputs["Vector"])
    wr = noise(s, p, 1.4, 3.0, 0.5, vscale=(1.0, 1.0, 0.3))
    bp = s.n("ShaderNodeBump", Strength=0.18, Distance=0.03)
    s.link(s.m("ADD", s.m("MULTIPLY", wv.outputs["Fac"], 0.08), s.m("ADD", wr, s.m("MULTIPLY", n1, 0.6))), bp.inputs["Height"])
    s.link(bp.outputs[0], b.inputs["Normal"])
    if trans > 0:
        tr = s.n("ShaderNodeBsdfTranslucent")
        s.link(col, tr.inputs["Color"])
        s.link(bp.outputs[0], tr.inputs["Normal"])
        mx = s.n("ShaderNodeMixShader")
        mx.inputs[0].default_value = trans
        s.link(b.outputs[0], mx.inputs[1])
        s.link(tr.outputs[0], mx.inputs[2])
        s.link(mx.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    return m


# ------------------------------------------------------------------ lights you can see
@cached
def bulb(name, col, strength, mode="steady", k=0, duty=0.5, low=0.1):
    """a glowing lamp. The pattern uses the per-bulb attribute 'ph' (0..1) and whole cycles per loop:
       steady           always on
       twinkle          strength * (0.72 + 0.28 sin(2 pi (k f + ph)))
       chase            on while fract(k f - ph) < duty, else `low` of the strength
    Not sampled as a light (thousands of tiny lamps only add noise): real lamps in lights.py stand in for them."""
    m, nt = B.node_mat(name)
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*[c * 0.5 for c in col[:3]], 1)
    b.inputs["Emission Color"].default_value = (*col[:3], 1)
    strength = strength * envf("CV_BULB", "0.38")
    if mode == "steady":
        b.inputs["Emission Strength"].default_value = strength
    else:
        ph = s.attr("ph")
        if mode == "twinkle":
            x = s.m("SINE", s.m("MULTIPLY", s.m("ADD", s.m("MULTIPLY", s.f, float(k)), ph), TAU))
            e = s.m("MULTIPLY", s.m("ADD", 0.72, s.m("MULTIPLY", x, 0.28)), strength)
        else:
            x = s.m("FRACT", s.m("ADD", s.m("SUBTRACT", s.m("MULTIPLY", s.f, float(k)), ph), 0.0137))    # (never exactly on a step at frame 0)
            on = s.m("LESS_THAN", x, duty)
            e = s.m("MULTIPLY", s.m("ADD", low, s.m("MULTIPLY", on, 1.0 - low)), strength)
        s.link(e, b.inputs["Emission Strength"])
    m.cycles.emission_sampling = "NONE"
    return m


@cached
def glow(name, col, strength, sampled=False):
    """a plain glowing surface (lit windows, sign faces, lamp shades)"""
    m, nt = B.node_mat(name)
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*[c * 0.6 for c in col[:3]], 1)
    b.inputs["Emission Color"].default_value = (*col[:3], 1)
    b.inputs["Emission Strength"].default_value = strength * envf("CV_GLOW", "1.0")
    if not sampled:
        m.cycles.emission_sampling = "NONE"
    return m


@cached
def beam(name, col, strength):
    """a searchlight beam: a see-through glowing cone, brighter looking along it, fading to its far end
    (attribute 'fade' 1 at the lamp, 0 at the far end)"""
    m, nt = B.node_mat(name)
    s = S(nt)
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    em = s.n("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*col[:3], 1)
    lw = s.n("ShaderNodeLayerWeight", Blend=0.35)
    edge = s.m("POWER", s.m("SUBTRACT", 1.0, lw.outputs["Facing"]), 2.0)        # soft edges of the cone
    fade = s.m("POWER", s.attr("fade"), 1.6)
    s.link(s.m("MULTIPLY", s.m("MULTIPLY", edge, fade), strength), em.inputs["Strength"])
    tr = s.n("ShaderNodeBsdfTransparent")
    add = s.n("ShaderNodeAddShader")
    s.link(em.outputs[0], add.inputs[0])
    s.link(tr.outputs[0], add.inputs[1])
    s.link(add.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    m.cycles.emission_sampling = "NONE"
    return m


# ------------------------------------------------------------------ ground
@cached
def ground(name):
    """meadow grass worn to bare earth and sawdust where people walk: the promenade, the way in to the tent, the
    forecourt and the midway"""
    m, nt = B.node_mat(name)
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    p = s.pos()
    wear = s.attr("wear")                                        # painted on the ground mesh by props.wear()
    patch = noise(s, p, 0.9, 5.0, 0.65)
    wear = s.m("MULTIPLY", wear, s.m("ADD", 0.55, s.m("MULTIPLY", ss(s, patch, 0.3, 0.7), 0.6)), clamp=True)
    wear = ss(s, wear, 0.25, 0.8)
    # grass
    g1 = noise(s, p, 1.7, 6.0, 0.7)
    g2 = noise(s, p, 14.0, 3.0, 0.6)
    grass = mix(s, g1, (0.018, 0.032, 0.008), (0.055, 0.070, 0.018))
    grass = mix(s, s.m("MULTIPLY", g2, 0.5), grass, (0.085, 0.08, 0.03))
    # earth and sawdust
    d1 = noise(s, p, 3.0, 6.0, 0.7, vscale=(0.35, 1.0, 1.0))                       # scuffed along the walking direction
    d2 = noise(s, p, 40.0, 3.0, 0.6)
    dirt = mix(s, d1, (0.075, 0.048, 0.027), (0.20, 0.135, 0.075))
    d3 = noise(s, p, 0.45, 5.0, 0.7)                                                # drifts of fresh sawdust
    dirt = mix(s, s.m("MULTIPLY", ss(s, d3, 0.5, 0.72), 0.75), dirt, (0.36, 0.26, 0.14))
    dirt = mix(s, s.m("MULTIPLY", ss(s, d2, 0.5, 0.8), 0.5), dirt, (0.40, 0.31, 0.19))        # sawdust flecks
    d4 = noise(s, p, 130.0, 2.0, 0.5)                                               # grit
    dirt = mix(s, s.m("MULTIPLY", ss(s, d4, 0.55, 0.75), 0.45), dirt, (0.035, 0.025, 0.018))
    col = mix(s, wear, grass, dirt)
    s.link(col, b.inputs["Base Color"])
    s.link(s.m("SUBTRACT", 0.95, s.m("MULTIPLY", wear, 0.12)), b.inputs["Roughness"])
    bp = s.n("ShaderNodeBump", Strength=0.6, Distance=0.05)
    h = s.m("ADD", s.m("MULTIPLY", g2, s.m("SUBTRACT", 1.2, wear)), s.m("ADD", s.m("MULTIPLY", d1, 0.6), s.m("MULTIPLY", d2, 0.3)))
    s.link(h, bp.inputs["Height"])
    s.link(bp.outputs[0], b.inputs["Normal"])
    return m


@cached
def foliage(name, col=(0.02, 0.035, 0.012)):
    m, nt = B.node_mat(name)
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    n = noise(s, s.pos(), 0.8, 5.0, 0.7)
    s.link(mix(s, n, tuple(c * 0.5 for c in col), tuple(c * 1.8 for c in col)), b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.9
    bp = s.n("ShaderNodeBump", Strength=1.0, Distance=0.5)
    s.link(noise(s, s.pos(), 1.6, 6.0, 0.75), bp.inputs["Height"])
    s.link(bp.outputs[0], b.inputs["Normal"])
    return m


# colours used across the scene (linear RGB)
RED = (0.44, 0.016, 0.012)
DEEP_RED = (0.26, 0.012, 0.012)
YELLOW = (0.84, 0.47, 0.03)
CREAM = (0.78, 0.66, 0.42)
ORANGE = (0.80, 0.22, 0.02)
WHITE = (0.75, 0.72, 0.66)
GOLD = (0.85, 0.55, 0.12)
TEAL = (0.02, 0.22, 0.24)
BLUE = (0.03, 0.08, 0.35)
STEEL = (0.35, 0.35, 0.36)
DARK = (0.02, 0.018, 0.016)
WARM = (1.0, 0.56, 0.15)            # tungsten bulb
AMBER = (1.0, 0.42, 0.06)
HOT_RED = (1.0, 0.07, 0.03)
