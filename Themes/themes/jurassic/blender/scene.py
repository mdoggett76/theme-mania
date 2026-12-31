"""Jurassic backdrop in Blender: a wide, sunlit Mesozoic meadow, ready for its dinosaurs.

    python engine/blender/run.py jurassic build [--res 1280x720]     build + save the scene
    python engine/blender/run.py jurassic still 0 out.png            one frame;  ... check / preview

The picture: from a knoll, a light-green meadow of grass, ferns and horsetails runs out to a wooded ridge, hills and
a hazy volcano under a big sky. Left of centre, 75 m out, stands a group of very tall araucarias (crowns from 12 m
up) where the sauropods feed; a pool fed by a small river catches the sky in the right foreground; a forest wing
closes the right side, tree ferns and cycads frame the left edge. Low sun from the front-left: long shadows,
back-lit grass.

Everything is made in code (no downloads):
  layout.py   the map: ground height, water, trails, where every clump, tree and ANIMAL goes (pure numpy; the
              dinosaur scripts import it too)
  plants.py   the plants, rocks and logs (numpy mesh builders)
  skytex.py   tileable cloud and cloud-shadow textures (numpy), written under build/jurassic/blender/
  this file   terrain, materials, scattering (geometry nodes), water, sky, haze, the grey stand-in dinosaurs

The dinosaurs are the real, rigged models (dinos.py) placed from layout.py in the collection "Dinosaurs"
(JUR_DINOS=0 leaves them out). JUR_PLACEHOLDERS=1 builds grey stand-ins at true size instead ("DinoPlaceholders").

Seamless loop (N = 1200 frames), everything periodic:
  * wind: grass, ferns and trees sway with whole numbers of cycles per loop (travelling waves across the meadow);
  * clouds: the cloud layer is a tileable texture; two copies, offset by one loop's drift, slide with the wind and
    cross-fade, so frame N shows exactly frame 0; a high streaky layer does not move;
  * cloud shadows: a tileable mask on an invisible sheet high above slides exactly one tile per loop;
  * water ripples: wave textures whose phase turns whole times per loop;
  * pollen / insects: each mote rides a closed curve (whole cycles);
  * the walkers go round closed circuits (see layout.py), one animal taking the next one's place each loop.

Render: Cycles (OptiX, denoised), JUR_SAMPLES (default 40); motion blur is on but only the walkers use it.
Test switches (environment): JUR_SET=plants (a line-up of the plants)  JUR_GRASS=0  JUR_FOREST=0  JUR_DINOS=0  JUR_PLACEHOLDERS=1
    JUR_HAZE=0  JUR_SAMPLES  JUR_EXPOSURE  JUR_DENSITY (grass, default 1)  BACKDROP_CAM=x,y,z,pitch,lens
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [HERE, os.path.join(LIB, "engine", "blender")]

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402

import bltools as B  # noqa: E402
from gnkit import GN  # noqa: E402
import layout as J  # noqa: E402
import plants as P  # noqa: E402
import skytex  # noqa: E402

N = B.N
TAU = 2 * math.pi
ENV = os.environ.get
WORK = os.path.join(LIB, "build", "jurassic", "blender")
VIEW = 60000.0
HALF_FOV = math.degrees(math.atan(0.5 * J.CAMERA["sensor"] / J.CAMERA["lens"]))        # 32.7 degrees
WIND = np.array([0.94, -0.34])                     # the wind blows left to right and a little towards the camera
SUN_EL, SUN_AZ = J.SUN["elevation_deg"], J.SUN["azimuth_deg"]
CLOUD_H, CLOUD_TILE, CLOUD_DRIFT = 2300.0, 14000.0, 520.0     # cloud base height, texture tile, metres drifted per loop
SHADOW_TILE = (600.0, 1200.0)                      # cloud-shadow tile: along the wind (= drift per loop), across it
HAZE_RGB = (0.80, 0.84, 0.86)


# ------------------------------------------------------------------ node helper
def _set(links, sock, v):
    if isinstance(v, bpy.types.NodeSocket):
        links.new(v, sock)
    elif isinstance(v, (tuple, list)) and len(v) == 3 and len(sock.default_value) == 4:
        sock.default_value = (*v, 1.0)
    else:
        sock.default_value = v


class NT:
    def __init__(self, nt):
        self.nt = nt
        self._f = None

    def n(self, kind, props=None, **inputs):
        nd = self.nt.nodes.new(kind)
        for k, v in (props or {}).items():
            setattr(nd, k, v)
        for k, v in inputs.items():
            _set(self.nt.links, nd.inputs[int(k[1:]) if k[0] == "_" else k.replace("_", " ")], v)
        return nd

    def link(self, a, b):
        self.nt.links.new(a, b)

    def math(self, op, a, b=None, c=None, clamp=False):
        nd = self.nt.nodes.new("ShaderNodeMath")
        nd.operation, nd.use_clamp = op, clamp
        for i, x in enumerate((a, b, c)):
            if x is not None:
                _set(self.nt.links, nd.inputs[i], x)
        return nd.outputs[0]

    def vmath(self, op, a, b=None, scale=None):
        nd = self.nt.nodes.new("ShaderNodeVectorMath")
        nd.operation = op
        _set(self.nt.links, nd.inputs[0], a)
        if b is not None:
            _set(self.nt.links, nd.inputs[1], b)
        if scale is not None:
            _set(self.nt.links, nd.inputs["Scale"], scale)
        return nd.outputs["Value"] if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else nd.outputs["Vector"]

    def mix(self, fac, a, b, mode="MIX"):
        nd = self.nt.nodes.new("ShaderNodeMix")
        nd.data_type, nd.blend_type = "RGBA", mode
        for i, x in ((0, fac), (6, a), (7, b)):
            _set(self.nt.links, nd.inputs[i], x)
        return nd.outputs[2]

    def attr(self, name, kind="GEOMETRY", out="Fac"):
        nd = self.nt.nodes.new("ShaderNodeAttribute")
        nd.attribute_type, nd.attribute_name = kind, name
        return nd.outputs[out]

    def noise(self, vec, scale, detail=4.0, rough=0.55, out="Fac", dist=0.0):
        nd = self.n("ShaderNodeTexNoise", Scale=scale, Detail=detail, Roughness=rough, Distortion=dist)
        if vec is not None:
            self.link(vec, nd.inputs["Vector"])
        return nd.outputs[out]

    def step(self, x, lo, hi, smooth=True):
        nd = self.n("ShaderNodeMapRange", {"interpolation_type": "SMOOTHSTEP" if smooth else "LINEAR"}, Value=x)
        nd.inputs["From Min"].default_value, nd.inputs["From Max"].default_value = lo, hi
        return nd.outputs["Result"]

    def xyz(self, x, y, z):
        return self.n("ShaderNodeCombineXYZ", X=x, Y=y, Z=z).outputs[0]

    def sep(self, v):
        s = self.n("ShaderNodeSeparateXYZ", Vector=v)
        return s.outputs[0], s.outputs[1], s.outputs[2]

    @property
    def f(self):
        """0..1 over the loop"""
        if self._f is None:
            nd = self.nt.nodes.new("ShaderNodeValue")
            fc = nd.outputs[0].driver_add("default_value")
            fc.driver.type = "SCRIPTED"
            fc.driver.expression = f"frame/{N}"
            self._f = nd.outputs[0]
        return self._f

    def pos(self):
        return self.n("ShaderNodeNewGeometry").outputs["Position"]

    def bump(self, height, strength=0.5, distance=0.1, normal=None):
        nd = self.n("ShaderNodeBump", Strength=strength, Distance=distance, Height=height)
        if normal is not None:
            self.link(normal, nd.inputs["Normal"])
        return nd.outputs["Normal"]


def new_mat(name):
    m, nt = B.node_mat(name)
    k = NT(nt)
    return m, k, nt.nodes["Principled BSDF"], nt.nodes["Material Output"]


# ------------------------------------------------------------------ materials
def foliage(name, root, tip, alt=None, alt_amt=0.6, dry=None, transl=0.4, rough=0.5, value_jitter=0.35, sheen=0.0, scales=0.0):
    """leaves: colour runs root -> tip along the leaf (u), each leaf a little different (rnd), each plant a little
    different (Object Random), sunlight shining through (translucent share)"""
    m, k, p, out = new_mat(name)
    u, rnd = k.attr("u"), k.attr("rnd")
    col = k.mix(k.math("POWER", u, 0.8), root, tip)
    if alt:
        col = k.mix(k.math("MULTIPLY", k.step(rnd, 0.35, 1.0), alt_amt), col, alt)
    if dry:
        col = k.mix(k.math("MULTIPLY", k.attr("dry", "INSTANCER"), 0.65, clamp=True), col, dry)
    oi = k.n("ShaderNodeObjectInfo")
    val = k.math("ADD", 1.0 - value_jitter / 2, k.math("MULTIPLY", oi.outputs["Random"], value_jitter))
    val = k.math("MULTIPLY", val, k.math("ADD", 0.85, k.math("MULTIPLY", rnd, 0.3)))
    hsv = k.n("ShaderNodeHueSaturation", Value=val, Color=col)
    hsv.inputs["Hue"].default_value = 0.5
    col = hsv.outputs[0]
    if scales:                                        # overlapping scale leaves (araucaria shoots): dark crevices, bumps
        vo = k.n("ShaderNodeTexVoronoi", Vector=k.n("ShaderNodeTexCoord").outputs["Object"], Scale=scales)
        dist = vo.outputs["Distance"]
        col = k.mix(k.step(dist, 0.55, 0.05), k.mix(0.72, col, (0.0, 0.0, 0.0)), col)
        k.link(k.bump(dist, 1.0, 0.08), p.inputs["Normal"])
    k.link(col, p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = rough
    if sheen:
        p.inputs["Sheen Weight"].default_value = sheen
    tr = k.n("ShaderNodeBsdfTranslucent", Color=k.mix(0.35, col, (0.5, 0.75, 0.1)))
    ms = k.n("ShaderNodeMixShader", _0=transl, _1=p.outputs[0], _2=tr.outputs[0])
    k.link(ms.outputs[0], out.inputs["Surface"])
    return m


def bark(name, c1, c2, scale=6.0, stretch=(1.0, 1.0, 0.12), bump=0.6, moss=0.0, rough=0.9, rings=0.0):
    m, k, p, out = new_mat(name)
    tc = k.n("ShaderNodeTexCoord")
    v = k.vmath("MULTIPLY", tc.outputs["Object"], stretch)
    n1 = k.noise(v, scale, 8.0, 0.65)
    n2 = k.noise(tc.outputs["Object"], scale * 0.35, 4.0)
    col = k.mix(k.step(n1, 0.3, 0.72), c1, c2)
    h = n1
    if rings:                                         # horizontal ring scars (araucaria trunks)
        _, _, z = k.sep(tc.outputs["Object"])
        ring = k.math("SINE", k.math("ADD", k.math("MULTIPLY", z, rings), k.math("MULTIPLY", n2, 5.0)))
        col = k.mix(k.math("MULTIPLY", k.step(ring, 0.6, 1.0), 0.45), col, k.mix(0.5, c1, (0.0, 0.0, 0.0)))
        h = k.math("SUBTRACT", h, k.math("MULTIPLY", k.step(ring, 0.6, 1.0), 0.4))
    if moss:
        nz = k.sep(k.n("ShaderNodeNewGeometry").outputs["Normal"])[2]
        mm = k.step(k.math("ADD", k.math("MULTIPLY", nz, 0.6), n2), 1.15 - 0.35 * moss, 1.4 - 0.35 * moss)
        col = k.mix(mm, col, k.mix(n1, (0.05, 0.11, 0.02), (0.13, 0.2, 0.04)))
    k.link(col, p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = rough
    k.link(k.bump(h, bump, 0.06), p.inputs["Normal"])
    return m


def rock_material():
    m, k, p, out = new_mat("Rock")
    tc = k.n("ShaderNodeTexCoord")
    pos = k.pos()
    n1 = k.noise(pos, 1.6, 9.0, 0.62)
    n2 = k.noise(pos, 9.0, 6.0, 0.7)
    strata = k.math("SINE", k.math("ADD", k.math("MULTIPLY", k.sep(pos)[2], 14.0), k.math("MULTIPLY", n1, 9.0)))
    col = k.mix(k.step(n1, 0.3, 0.75), (0.30, 0.13, 0.075), (0.42, 0.27, 0.17))          # red sandstone
    col = k.mix(k.math("MULTIPLY", k.step(strata, 0.2, 1.0), 0.35), col, (0.16, 0.08, 0.05))
    lich = k.step(k.noise(pos, 4.5, 3.0, 0.5), 0.62, 0.7)
    col = k.mix(k.math("MULTIPLY", lich, 0.7), col, (0.42, 0.44, 0.3))
    nz = k.sep(k.n("ShaderNodeNewGeometry").outputs["Normal"])[2]
    moss = k.step(k.math("ADD", nz, k.math("MULTIPLY", n1, 0.6)), 1.22, 1.5)
    col = k.mix(moss, col, (0.07, 0.14, 0.025))
    k.link(col, p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 0.85
    h = k.math("ADD", k.math("MULTIPLY", n1, 1.0), k.math("MULTIPLY", n2, 0.25))
    k.link(k.bump(h, 0.8, 0.12), p.inputs["Normal"])
    return m


def simple(name, rgb, rough=0.7, emit=0.0):
    m, k, p, out = new_mat(name)
    p.inputs["Base Color"].default_value = (*rgb, 1)
    p.inputs["Roughness"].default_value = rough
    if emit:
        p.inputs["Emission Color"].default_value = (*rgb, 1)
        p.inputs["Emission Strength"].default_value = emit
    return m


def materials():
    dry = (0.34, 0.37, 0.10)
    foliage("Grass", (0.035, 0.10, 0.012), (0.19, 0.43, 0.07), alt=(0.30, 0.42, 0.09), alt_amt=0.45, dry=dry, transl=0.42)
    foliage("GrassBroad", (0.03, 0.09, 0.012), (0.13, 0.36, 0.06), alt=(0.2, 0.4, 0.06), dry=dry, transl=0.4, rough=0.4)
    foliage("GrassDry", (0.14, 0.2, 0.04), (0.4, 0.42, 0.13), alt=(0.5, 0.36, 0.1), transl=0.35)
    foliage("Stalk", (0.2, 0.25, 0.06), (0.45, 0.33, 0.1), transl=0.2)
    foliage("SeedHead", (0.3, 0.1, 0.03), (0.55, 0.16, 0.035), alt=(0.62, 0.36, 0.08), alt_amt=0.6, transl=0.45, value_jitter=0.5)
    foliage("Fern", (0.04, 0.13, 0.015), (0.14, 0.38, 0.05), alt=(0.34, 0.4, 0.06), alt_amt=0.5, transl=0.45, rough=0.45)
    foliage("FernRusty", (0.12, 0.16, 0.02), (0.5, 0.28, 0.05), alt=(0.55, 0.14, 0.03), alt_amt=0.7, transl=0.4)
    foliage("TreeFern", (0.03, 0.12, 0.015), (0.12, 0.36, 0.045), alt=(0.25, 0.42, 0.06), alt_amt=0.4, transl=0.45, rough=0.42)
    foliage("DeadFrond", (0.2, 0.1, 0.03), (0.42, 0.19, 0.05), alt=(0.5, 0.33, 0.1), alt_amt=0.7, transl=0.3, rough=0.8)
    foliage("FernStem", (0.1, 0.07, 0.03), (0.18, 0.2, 0.05), transl=0.0)
    foliage("Horsetail", (0.04, 0.14, 0.02), (0.16, 0.4, 0.08), alt=(0.3, 0.42, 0.1), transl=0.3, rough=0.4)
    foliage("Cycad", (0.02, 0.085, 0.012), (0.07, 0.24, 0.03), alt=(0.12, 0.3, 0.03), alt_amt=0.5, transl=0.25, rough=0.3)
    foliage("CycadStem", (0.1, 0.1, 0.03), (0.2, 0.26, 0.06), transl=0.0)
    foliage("Cone", (0.75, 0.22, 0.03), (0.85, 0.42, 0.04), transl=0.1, rough=0.6, value_jitter=0.2)
    foliage("AraucariaLeaf", (0.012, 0.05, 0.012), (0.045, 0.16, 0.03), alt=(0.09, 0.21, 0.035), alt_amt=0.7, transl=0.12,
            rough=0.42, value_jitter=0.3, scales=16.0)
    foliage("Needles", (0.015, 0.055, 0.014), (0.05, 0.17, 0.035), alt=(0.11, 0.2, 0.04), alt_amt=0.6, transl=0.25, rough=0.5)
    foliage("NeedlesWarm", (0.03, 0.07, 0.014), (0.1, 0.22, 0.03), alt=(0.2, 0.24, 0.04), alt_amt=0.6, transl=0.25, rough=0.5)
    foliage("Ginkgo", (0.13, 0.26, 0.03), (0.3, 0.45, 0.05), alt=(0.62, 0.5, 0.05), alt_amt=0.9, transl=0.5, rough=0.45, value_jitter=0.2)
    foliage("GinkgoGold", (0.4, 0.36, 0.04), (0.72, 0.52, 0.05), alt=(0.75, 0.3, 0.04), alt_amt=0.5, transl=0.5, rough=0.45, value_jitter=0.2)
    bark("AraucariaBark", (0.075, 0.062, 0.055), (0.2, 0.17, 0.145), scale=5.0, stretch=(1, 1, 0.3), bump=0.9, rings=14.0)
    bark("ConiferBark", (0.09, 0.04, 0.025), (0.24, 0.11, 0.06), scale=7.0, bump=0.8)
    bark("GinkgoBark", (0.09, 0.075, 0.06), (0.22, 0.19, 0.15), scale=6.0, bump=0.7)
    bark("FernTrunk", (0.035, 0.022, 0.014), (0.12, 0.07, 0.035), scale=18.0, stretch=(1, 1, 0.5), bump=1.0, moss=0.3)
    bark("CycadTrunk", (0.05, 0.035, 0.025), (0.17, 0.12, 0.07), scale=22.0, stretch=(1, 1, 1), bump=1.0)
    bark("LogBark", (0.06, 0.04, 0.028), (0.2, 0.14, 0.09), scale=5.0, stretch=(0.12, 1, 1), bump=1.0, moss=0.35)
    rock_material()
    simple("Placeholder", (0.36, 0.36, 0.36), 0.8)
    m, k, p, out = new_mat("Mote")                         # pollen / tiny insects catching the low sun
    p.inputs["Base Color"].default_value = (1.0, 0.9, 0.6, 1)
    p.inputs["Emission Color"].default_value = (1.0, 0.85, 0.5, 1)
    p.inputs["Emission Strength"].default_value = 2.5


# ------------------------------------------------------------------ sky, sun, clouds, cloud shadows
def to_sun():
    el, az = math.radians(SUN_EL), math.radians(SUN_AZ)
    return Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))


def sky():
    cloud_png = os.path.join(WORK, "clouds_v3.png")
    if not os.path.exists(cloud_png):
        skytex.cloud_layer(cloud_png, 4096, CLOUD_TILE, SUN_AZ)
    w = bpy.data.worlds.new("Sky")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    k = NT(nt)
    sk = nt.nodes.new("ShaderNodeTexSky")
    for kind in ("MULTIPLE_SCATTERING", "NISHITA", "SINGLE_SCATTERING", "HOSEK_WILKIE"):
        try:
            sk.sky_type = kind
            break
        except TypeError:
            continue
    for attr, val in (("sun_disc", False), ("sun_elevation", math.radians(SUN_EL)),
                      ("sun_rotation", math.radians(float(ENV("JUR_SKYROT", str(90.0 - SUN_AZ))))), ("altitude", 300.0),
                      ("air_density", 1.0), ("dust_density", float(ENV("JUR_DUST", "2.2"))), ("ozone_density", 1.0),
                      ("aerosol_density", float(ENV("JUR_DUST", "2.2")))):
        if hasattr(sk, attr):
            try:
                setattr(sk, attr, val)
            except Exception:  # noqa: BLE001
                pass
    print("sky:", sk.sky_type)
    co = k.n("ShaderNodeTexCoord")
    x, y, z = k.sep(co.outputs["Generated"])
    zc = k.math("MAXIMUM", z, 0.012)
    # the cloud layer: where the view ray meets the plane at CLOUD_H, in tile units
    pu = k.math("DIVIDE", k.math("MULTIPLY", k.math("DIVIDE", x, zc), CLOUD_H), CLOUD_TILE)
    pv = k.math("DIVIDE", k.math("MULTIPLY", k.math("DIVIDE", y, zc), CLOUD_H), CLOUD_TILE)
    d = CLOUD_DRIFT / CLOUD_TILE
    f = k.f
    ua = k.math("SUBTRACT", pu, k.math("MULTIPLY", f, WIND[0] * d))
    va = k.math("SUBTRACT", pv, k.math("MULTIPLY", f, WIND[1] * d))

    def tex(u, v):
        nd = k.n("ShaderNodeTexImage", Vector=k.xyz(u, v, 0.0))
        nd.image = bpy.data.images.load(cloud_png, check_existing=True)
        nd.image.colorspace_settings.name = "Non-Color"
        nd.interpolation = "Cubic"
        s = k.n("ShaderNodeSeparateColor", Color=nd.outputs["Color"])
        return s.outputs[0], s.outputs[1]
    ra, la = tex(ua, va)                                                    # copy A, and copy B one drift ahead
    rb, lb = tex(k.math("ADD", ua, WIND[0] * d), k.math("ADD", va, WIND[1] * d))
    one_f = k.math("SUBTRACT", 1.0, f)
    raw = k.math("ADD", k.math("MULTIPLY", ra, one_f), k.math("MULTIPLY", rb, f))
    lit = k.math("ADD", k.math("MULTIPLY", la, one_f), k.math("MULTIPLY", lb, f))
    lo, hi = float(ENV("JUR_CLOUD_LO", "0.30")), float(ENV("JUR_CLOUD_HI", "1.05"))
    alpha = k.step(raw, 0.5 + lo / 6.0, 0.5 + hi / 6.0)
    dist = k.math("DIVIDE", CLOUD_H, zc)
    fade = k.math("POWER", 2.718, k.math("DIVIDE", dist, -38000.0))         # far clouds sink into the haze
    alpha = k.math("MULTIPLY", k.math("MULTIPLY", alpha, fade), k.step(z, 0.012, 0.05))
    thick = k.step(raw, 0.5 + hi / 6.0, 0.5 + (hi + 1.6) / 6.0)
    litc = k.math("MULTIPLY", lit, k.math("SUBTRACT", 1.0, k.math("MULTIPLY", thick, 0.35)))
    c_sun = tuple(float(v) for v in ENV("JUR_CLOUD_SUN", "1.0,0.93,0.82").split(","))
    c_shade = tuple(float(v) for v in ENV("JUR_CLOUD_SHADE", "0.50,0.56,0.68").split(","))
    kb = float(ENV("JUR_CLOUD_BRIGHT", "10.5"))
    ccol = k.mix(k.step(litc, 0.05, 0.85), tuple(v * kb * 0.5 for v in c_shade), tuple(v * kb for v in c_sun))
    # high, thin streaks far above: the same texture stretched, standing still
    hu = k.math("ADD", k.math("MULTIPLY", pu, 0.11), 0.37)
    hv = k.math("ADD", k.math("MULTIPLY", pv, 0.42), 0.21)
    hr, _ = tex(hu, hv)
    high = k.math("MULTIPLY", k.step(hr, 0.5, 0.72), float(ENV("JUR_CIRRUS", "0.3")))
    high = k.math("MULTIPLY", high, k.step(z, 0.0, 0.12))
    skyc = k.mix(high, sk.outputs[0], tuple(v * kb * 0.8 for v in (1.0, 0.95, 0.88)))
    col = k.mix(alpha, skyc, ccol)
    # below the horizon: the haze colour (the far ground ends at the haze)
    col = k.mix(k.step(z, 0.0, -0.02), col, tuple(v * kb * 0.55 for v in HAZE_RGB))
    bg = k.n("ShaderNodeBackground", Color=col)
    bg.inputs["Strength"].default_value = float(ENV("JUR_SKY", "0.19"))
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs[0], out.inputs["Surface"])

    sun = bpy.data.lights.new("Sun", "SUN")
    sun.energy = float(ENV("JUR_SUN", "17.0"))
    sun.color = (1.0, 0.81, 0.58)                                # a low sun: warm
    sun.angle = math.radians(1.6)                                # a little haze round the sun: soft shadow edges
    o = bpy.data.objects.new("Sun", sun)
    bpy.context.collection.objects.link(o)
    o.rotation_euler = to_sun().to_track_quat("Z", "Y").to_euler()


def cloud_shadows():
    """an invisible sheet high above that only shades the sunlight: soft cloud shadows drifting over the meadow"""
    png = os.path.join(WORK, "cloud_shadow_v2.png")
    if not os.path.exists(png):
        skytex.shadow_mask(png, 512, 1024)
    z = 500.0
    off = to_sun() * (z / to_sun().z)                            # centre the sheet on the sun's ray to the meadow
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(off.x, off.y + 500.0, z))
    o = bpy.context.object
    o.name = "CloudShadows"
    o.scale = (9000.0, 9000.0, 1.0)
    m, nt = B.node_mat("CloudShadows")
    nt.nodes.clear()
    k = NT(nt)
    pos = k.pos()
    x, y, _ = k.sep(pos)
    # shadow position on the ground: slide back along the sun's ray, then into wind coordinates
    x = k.math("SUBTRACT", x, off.x)
    y = k.math("SUBTRACT", y, off.y)
    along = k.math("ADD", k.math("MULTIPLY", x, float(WIND[0])), k.math("MULTIPLY", y, float(WIND[1])))
    across = k.math("ADD", k.math("MULTIPLY", x, float(-WIND[1])), k.math("MULTIPLY", y, float(WIND[0])))
    u = k.math("SUBTRACT", k.math("DIVIDE", along, SHADOW_TILE[0]), k.f)       # one tile along the wind per loop
    v = k.math("DIVIDE", across, SHADOW_TILE[1])
    img = k.n("ShaderNodeTexImage", Vector=k.xyz(u, v, 0.0))
    img.image = bpy.data.images.load(png, check_existing=True)
    img.image.colorspace_settings.name = "Non-Color"
    img.interpolation = "Cubic"
    depth = float(ENV("JUR_SHADOW", "0.62"))                      # how dark the shadows are (0 = none)
    light = k.math("ADD", 1.0 - depth, k.math("MULTIPLY", img.outputs["Color"], depth))
    tr = k.n("ShaderNodeBsdfTransparent", Color=k.xyz(light, light, light))
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(tr.outputs[0], out.inputs["Surface"])
    o.data.materials.append(m)
    o.visible_camera = o.visible_diffuse = o.visible_glossy = o.visible_transmission = o.visible_volume_scatter = False
    o.visible_shadow = True


def haze():
    """distance haze: a wide, low box of thin fog that only absorbs and glows (no scattering, so it is cheap)"""
    dist = float(ENV("JUR_HAZE_M", "4200"))
    top = 260.0
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, top / 2 - 40.0))
    o = bpy.context.object
    o.name = "Haze"
    o.scale = (80000.0, 80000.0, top + 80.0)
    m, nt = B.node_mat("Haze")
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    ab = nt.nodes.new("ShaderNodeVolumeAbsorption")
    ab.inputs["Density"].default_value = 1.0 / dist
    ab.inputs["Color"].default_value = (0, 0, 0, 1)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*HAZE_RGB, 1)
    em.inputs["Strength"].default_value = float(ENV("JUR_HAZE_GLOW", "1.25")) / dist
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(ab.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Volume"])
    o.data.materials.append(m)
    o.visible_shadow = o.visible_diffuse = o.visible_glossy = False


# ------------------------------------------------------------------ terrain
def patch_dry(x, y):
    """0 = lush, 1 = dry straw-coloured patches (shared by the ground colour and the grass)"""
    return J.smoothstep(0.52, 0.78, J.fbm(x, y, 55.0, 3, 40)) * 0.85 + 0.15 * J.fbm(x, y, 9.0, 2, 44)


def forest_amount(x, y):
    """0..1: wooded ground (dark floor under the trees)"""
    x, y = np.asarray(x, float), np.asarray(y, float)
    a = np.zeros(np.broadcast(x, y).shape)
    for b in J.FOREST_BLOCKS:
        if b["name"] == "ridge":
            continue
        a = np.maximum(a, J.smoothstep(-6, 3, np.minimum(np.minimum(x - b["x0"], b["x1"] - x), np.minimum(y - b["y0"], b["y1"] - y))))
    edge = y + 60.0 * (J.fbm(x, y, 260.0, 2, 6) - 0.5) - 0.12 * np.abs(x)
    woods = J.smoothstep(335.0, 372.0, edge) * J.smoothstep(0.30, 0.42, J.fbm(x, y, 330.0, 3, 52) + 0.25 * J.smoothstep(340, 520, edge))
    return np.maximum(a, woods)


def terrain_material():
    m, k, p, out = new_mat("Ground")
    pos = k.pos()
    trail, wet, dry, forest = (k.attr(a) for a in ("trail", "wet", "dry", "forest"))
    cam = k.n("ShaderNodeCameraData").outputs["View Distance"]
    n_fine = k.noise(pos, 3.2, 9.0, 0.7)
    n_mid = k.noise(pos, 0.35, 5.0, 0.6)
    n_big = k.noise(pos, 0.045, 4.0, 0.55)
    # under the grass (seen between the blades, close) -> the meadow's own colour (far, where blades are too small)
    near = k.mix(n_fine, (0.035, 0.08, 0.016), (0.075, 0.17, 0.03))
    far = k.mix(n_mid, (0.10, 0.235, 0.045), (0.16, 0.31, 0.06))
    far = k.mix(k.math("MULTIPLY", k.step(n_big, 0.35, 0.7), 0.5), far, (0.19, 0.3, 0.07))
    far = k.mix(k.math("MULTIPLY", dry, 0.7), far, (0.26, 0.31, 0.09))
    grass = k.mix(k.step(cam, 22.0, 150.0), near, far)
    soil = k.mix(n_fine, (0.16, 0.065, 0.035), (0.29, 0.13, 0.065))                       # red earth on the trails
    soil = k.mix(k.step(n_mid, 0.45, 0.7), soil, (0.22, 0.15, 0.09))
    col = k.mix(k.step(k.math("ADD", trail, k.math("MULTIPLY", k.math("SUBTRACT", n_fine, 0.5), 0.3)), 0.12, 0.45), grass, soil)
    mud = k.mix(n_fine, (0.045, 0.035, 0.022), (0.11, 0.08, 0.05))
    col = k.mix(k.step(wet, 0.35, 0.9), col, mud)
    woods = k.mix(k.noise(pos, 0.11, 6.0, 0.7), (0.012, 0.03, 0.01), (0.045, 0.095, 0.022))
    col = k.mix(forest, col, woods)
    k.link(col, p.inputs["Base Color"])
    rough = k.math("SUBTRACT", 0.95, k.math("MULTIPLY", k.step(wet, 0.5, 1.0), 0.6))
    k.link(rough, p.inputs["Roughness"])
    h = k.math("ADD", k.math("MULTIPLY", n_fine, 0.06), k.math("MULTIPLY", k.noise(pos, 22.0, 6.0, 0.7), 0.02))
    k.link(k.bump(h, 1.0, 1.0), p.inputs["Normal"])
    return m


def terrain():
    nr, na = 460, 420
    r = 2.5 * (3600.0 / 2.5) ** (np.arange(nr + 1) / nr)
    th = np.radians(np.linspace(-52.0, 52.0, na + 1))
    R, T = np.meshgrid(r, th, indexing="ij")
    X, Y = R * np.sin(T), R * np.cos(T)
    Z = J.ground_h(X, Y)
    idx = np.arange((nr + 1) * (na + 1)).reshape(nr + 1, na + 1)
    F = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], axis=-1).reshape(-1, 4).astype(np.int32)
    me = bpy.data.meshes.new("Ground")
    V = np.stack([X, Y, Z], axis=-1).reshape(-1, 3).astype(np.float32)
    me.vertices.add(len(V))
    me.vertices.foreach_set("co", V.ravel())
    me.loops.add(F.size)
    me.loops.foreach_set("vertex_index", F.ravel())
    me.polygons.add(len(F))
    me.polygons.foreach_set("loop_start", np.arange(len(F), dtype=np.int32) * 4)
    me.polygons.foreach_set("use_smooth", np.full(len(F), True))
    x, y = X.ravel(), Y.ravel()
    near = (np.hypot(x, y) < 260.0)
    trail = np.zeros(x.size)
    trail[near] = J.trail(x[near], y[near])
    e = np.asarray(J.water_edge_dist(x, y))
    wet = J.smoothstep(1.6, -0.1, e) * J.smoothstep(118.0, 104.0, y) * J.smoothstep(-20, 0, y)
    for name, vals in (("trail", trail), ("wet", wet), ("dry", patch_dry(x, y)), ("forest", forest_amount(x, y))):
        at = me.attributes.new(name, "FLOAT", "POINT")
        at.data.foreach_set("value", np.asarray(vals, np.float32))
    me.update(calc_edges=True)
    me.materials.append(terrain_material())
    o = bpy.data.objects.new("Ground", me)
    bpy.context.scene.collection.objects.link(o)
    return o


def far_mountains():
    """beyond the hills: a hazy volcano right of centre and a low blue range, plain shapes sunk in the haze"""
    m, k, p, out = new_mat("FarLand")
    pos = k.pos()
    z = k.sep(pos)[2]
    n = k.noise(pos, 0.0016, 6.0, 0.6)
    col = k.mix(n, (0.20, 0.26, 0.30), (0.30, 0.34, 0.36))
    col = k.mix(k.step(z, 900.0, 1500.0), col, (0.36, 0.33, 0.33))                        # bare upper slopes
    k.link(col, p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 1.0
    em = k.n("ShaderNodeEmission", Color=(*HAZE_RGB, 1), Strength=float(ENV("JUR_FAR_GLOW", "1.1")))
    ms = k.n("ShaderNodeMixShader", _0=float(ENV("JUR_FAR_HAZE", "0.72")), _1=p.outputs[0], _2=em.outputs[0])
    k.link(ms.outputs[0], out.inputs["Surface"])

    def cone(name, cx, cy, height, radius, seed, crater=0.0, squash=1.0):
        nr, na = 60, 160
        rr = np.linspace(0, 1, nr + 1) ** 1.3
        th = np.linspace(0, TAU, na, endpoint=False)
        R, T = np.meshgrid(rr, th, indexing="ij")
        X, Y = R * np.cos(T) * radius, R * np.sin(T) * radius * squash
        prof = np.exp(-(R * 3.1) ** 1.15)                                              # concave volcano flanks
        if crater:
            prof = np.minimum(prof, 1.0 - crater + 6.0 * R)
        gul = 0.75 + 0.5 * J.fbm(np.cos(T) * 9.0 + 7.0 * seed, np.sin(T) * 9.0, 1.0, 4, 60 + seed)   # gullies down the flanks
        rough = (J.fbm((cx + X) / 1.0, (cy + Y) / 1.0, 2400.0, 5, 70 + seed) - 0.5)
        Z = height * prof * (0.9 + 0.1 * gul) + height * 0.22 * rough * (prof * (1 - prof) * 4) - 30.0
        idx = np.arange((nr + 1) * na).reshape(nr + 1, na)
        F = np.stack([idx[:-1], np.roll(idx[:-1], -1, 1), np.roll(idx[1:], -1, 1), idx[1:]], axis=-1).reshape(-1, 4)
        me = bpy.data.meshes.new(name)
        me.from_pydata(np.stack([cx + X, cy + Y, Z], -1).reshape(-1, 3).tolist(), [], F.tolist())
        for pl in me.polygons:
            pl.use_smooth = True
        me.materials.append(m)
        o = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(o)
        o.visible_shadow = False
    cone("Volcano", 1350.0, 10500.0, 1700.0, 6200.0, 1, crater=0.07)       # screen x 0.60: between the stand and D3's tree
    cone("RangeA", -5200.0, 12500.0, 950.0, 6500.0, 2, squash=0.5)
    cone("RangeB", -1500.0, 15000.0, 760.0, 7500.0, 3, squash=0.5)
    cone("RangeC", 7200.0, 13500.0, 880.0, 7000.0, 4, squash=0.5)


# ------------------------------------------------------------------ water
def water():
    xs = np.arange(-8.0, 100.0, 0.5)
    ys = np.arange(0.0, 122.0, 0.5)
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    e = np.asarray(J.water_edge_dist(X, Y))
    keep = (e[:-1, :-1] < 5.0) | (e[1:, 1:] < 5.0)
    idx = np.arange(X.size).reshape(X.shape)
    F = np.stack([idx[:-1, :-1], idx[1:, :-1], idx[1:, 1:], idx[:-1, 1:]], axis=-1)[keep]
    used = np.unique(F)
    remap = np.full(X.size, -1)
    remap[used] = np.arange(used.size)
    V = np.stack([X.ravel()[used], Y.ravel()[used], np.full(used.size, J.WATER_Z)], axis=-1)
    me = bpy.data.meshes.new("Water")
    me.from_pydata(V.tolist(), [], remap[F].tolist())
    depth = J.WATER_Z - np.asarray(J.ground_h(V[:, 0], V[:, 1]))
    at = me.attributes.new("depth", "FLOAT", "POINT")
    at.data.foreach_set("value", depth.astype(np.float32))
    for pl in me.polygons:
        pl.use_smooth = True
    m, k, p, out = new_mat("Water")
    pos = k.pos()
    h = None
    for scale, rot, cycles, dist, amp in ((5.0, 0.35, 9, 3.0, 1.0), (8.0, 1.9, 14, 4.0, 0.6), (15.0, -0.8, 23, 5.0, 0.35),
                                          (1.3, 0.1, 4, 2.0, 0.8)):
        mp = k.n("ShaderNodeMapping", Vector=pos)
        mp.inputs["Rotation"].default_value = (0, 0, rot)
        wv = k.n("ShaderNodeTexWave", {"wave_type": "BANDS", "wave_profile": "SIN"}, Vector=mp.outputs[0], Scale=scale,
                 Distortion=dist, Detail=2.0)
        wv.inputs["Detail Scale"].default_value = 1.5
        k.link(k.math("MULTIPLY", k.math("FRACT", k.math("MULTIPLY", k.f, float(cycles))), TAU), wv.inputs["Phase Offset"])
        t = k.math("MULTIPLY", wv.outputs["Fac"], amp)
        h = t if h is None else k.math("ADD", h, t)
    p.inputs["Base Color"].default_value = (0.018, 0.028, 0.016, 1)
    p.inputs["Roughness"].default_value = 0.03
    p.inputs["IOR"].default_value = 1.33
    k.link(k.bump(h, float(ENV("JUR_RIPPLE", "0.3")), 0.05), p.inputs["Normal"])
    k.link(k.step(k.attr("depth"), 0.0, 0.3), p.inputs["Alpha"])
    me.materials.append(m)
    o = bpy.data.objects.new("Water", me)
    bpy.context.scene.collection.objects.link(o)
    o.visible_shadow = False
    return o


# ------------------------------------------------------------------ scattering (geometry nodes)
def kit(name, meshes):
    """a collection of plant objects kept out of the scene, picked by index in a scatter"""
    c = bpy.data.collections.new(name)
    for i, me in enumerate(meshes):
        o = bpy.data.objects.new(f"{name}_{i:02d}", me)
        c.objects.link(o)
    return c


def cyc(g, k):
    """the loop angle turned k whole times: 2 pi fract(k f). Exactly 0 again at frame N (k f would lose float precision)"""
    return g.m("MULTIPLY", g.m("FRACT", g.m("MULTIPLY", g.f, float(k))), TAU)


def scatter(name, coll, pts, amp, lean=0.0, k1=9, k2=14, wave=(9.0, 5.5)):
    """instance kit plants on points. pts: dict of arrays x, y, z, scale, sz, rot, idx (+ dry).
    Wind: every plant tips about its foot, as two travelling waves with whole cycles per loop."""
    n = len(pts["x"])
    me = bpy.data.meshes.new(name)
    me.vertices.add(n)
    me.vertices.foreach_set("co", np.stack([pts["x"], pts["y"], pts["z"]], -1).astype(np.float32).ravel())
    for key in ("scale", "sz", "rot", "dry"):
        at = me.attributes.new(key, "FLOAT", "POINT")
        at.data.foreach_set("value", np.asarray(pts.get(key, np.zeros(n)), np.float32))
    at = me.attributes.new("idx", "INT", "POINT")
    at.data.foreach_set("value", np.asarray(pts["idx"], np.int32))
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    g = GN(name + "Scatter")
    ia = g.n.new("GeometryNodeInputNamedAttribute")
    ia.data_type = "INT"
    ia.inputs["Name"].default_value = "idx"
    ci = g.n.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = coll
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    sc, sz, rot = g.a("scale"), g.a("sz"), g.a("rot")
    iop = g.node("GeometryNodeInstanceOnPoints", Points=g.gi.outputs[0], Instance=ci.outputs[0],
                 Rotation=g.xyz(0.0, 0.0, rot), Scale=g.xyz(sc, sc, sz))
    iop.inputs["Pick Instance"].default_value = True
    g.L(ia.outputs["Attribute"], iop.inputs["Instance Index"])
    geo = iop.outputs[0]
    if amp:
        x, y, z = g.pos()
        w1 = g.m("SINE", g.m("SUBTRACT", cyc(g, float(k1)),
                             g.m("ADD", g.m("MULTIPLY", x, TAU / wave[0] * 0.92), g.m("MULTIPLY", y, -TAU / wave[0] * 0.39))))
        w2 = g.m("SINE", g.m("SUBTRACT", cyc(g, float(k2)),
                             g.m("ADD", g.m("MULTIPLY", x, TAU / wave[1] * 0.71), g.m("MULTIPLY", y, TAU / wave[1] * 0.71))))
        w3 = g.m("SINE", g.m("ADD", cyc(g, 3.0), g.m("MULTIPLY", g.m("ADD", x, y), 0.021)))     # slow gusts
        tilt = g.m("ADD", g.m("MULTIPLY", g.m("ADD", g.m("MULTIPLY", w1, 0.6), g.m("MULTIPLY", w2, 0.4)),
                              g.m("MULTIPLY", g.m("ADD", 0.75, g.m("MULTIPLY", w3, 0.25)), amp)), lean)
        # tip downwind: rotate about the horizontal axis across the wind
        ax = (-WIND[1], WIND[0])
        ri = g.node("GeometryNodeRotateInstances", Instances=geo,
                    Rotation=g.xyz(g.m("MULTIPLY", tilt, float(-ax[0])), g.m("MULTIPLY", tilt, float(-ax[1])), 0.0))
        ri.inputs["Local Space"].default_value = False
        g.L(g.n.new("GeometryNodeInputPosition").outputs[0], ri.inputs["Pivot Point"])     # about its own foot (the default pivot is the world origin)
        geo = ri.outputs[0]
    g.out(geo)
    md = o.modifiers.new("Scatter", "NODES")
    md.node_group = g.g
    o.cycles.use_motion_blur = False          # slow sway: no blur needed, and the scene BVH builds much faster
    return o


def sway_group():
    """trees and big plants: points move downwind in proportion to their `flex`, plus a small flutter of the leaves"""
    g = GN("Sway")
    io = g.g.interface
    io.new_socket("Phase", in_out="INPUT", socket_type="NodeSocketFloat")
    io.new_socket("Amp", in_out="INPUT", socket_type="NodeSocketFloat")
    ph, amp = g.gi.outputs["Phase"], g.gi.outputs["Amp"]
    flex, rnd = g.a("flex"), g.a("rnd")
    x, y, z = g.pos()
    slow = g.m("ADD", g.m("MULTIPLY", g.m("SINE", g.m("ADD", cyc(g, 3.0), ph)), 0.6),
               g.m("MULTIPLY", g.m("SINE", g.m("ADD", cyc(g, 7.0), g.m("ADD", g.m("MULTIPLY", ph, 1.7), g.m("MULTIPLY", z, 0.25)))), 0.4))
    push = g.m("MULTIPLY", g.m("MULTIPLY", flex, amp), g.m("ADD", slow, 0.35))
    fl = g.m("MULTIPLY", g.m("MULTIPLY", g.m("MULTIPLY", flex, flex), g.m("MULTIPLY", amp, 0.3)),
             g.m("SINE", g.m("ADD", cyc(g, 19.0), g.m("ADD", g.m("MULTIPLY", rnd, 40.0), g.m("MULTIPLY", g.m("ADD", x, z), 1.3)))))
    fl2 = g.m("MULTIPLY", g.m("MULTIPLY", g.m("MULTIPLY", flex, flex), g.m("MULTIPLY", amp, 0.3)),
              g.m("SINE", g.m("ADD", cyc(g, 13.0), g.m("ADD", g.m("MULTIPLY", rnd, 23.0), g.m("MULTIPLY", y, 1.1)))))
    off = g.xyz(g.m("ADD", g.m("MULTIPLY", push, float(WIND[0])), g.m("MULTIPLY", fl2, 0.5)),
                g.m("ADD", g.m("MULTIPLY", push, float(WIND[1])), g.m("MULTIPLY", fl2, 0.5)), fl)
    sp = g.node("GeometryNodeSetPosition", Geometry=g.gi.outputs[0], Offset=off)
    g.out(sp.outputs[0])
    return g.g


def plant(name, mb_or_mesh, x, y, rot=0.0, scale=1.0, amp=0.12, sink=0.05, coll=None):
    """a single plant object standing on the ground, swaying"""
    me = mb_or_mesh.mesh(name) if isinstance(mb_or_mesh, P.MB) else mb_or_mesh
    o = P.obj(name, me, (x, y, J.ground_h(x, y) - sink), rot, scale, coll)
    if amp:
        md = o.modifiers.new("Sway", "NODES")
        md.node_group = bpy.data.node_groups.get("Sway") or sway_group()
        B.set_inputs(md, Phase=float((x * 0.37 + y * 0.23) % TAU), Amp=float(amp / scale))
    o.cycles.use_motion_blur = False
    return o


# ------------------------------------------------------------------ the meadow's cover
def wedge_points(rng, n, r0, r1, power, margin=4.0):
    """random points in the camera's wedge of view, density falling as 1 / r^power beyond r0 (constant inside)"""
    rs = np.linspace(1.0, r1, 6000)
    dens = np.minimum(1.0, (r0 / rs) ** power) * rs
    cdf = np.cumsum(dens)
    cdf /= cdf[-1]
    r = np.interp(rng.rand(n), cdf, rs)
    th = np.radians(rng.uniform(-(HALF_FOV + margin), HALF_FOV + margin, n))
    return r * np.sin(th), r * np.cos(th), r


def grass():
    rng = np.random.RandomState(7)
    dens = float(ENV("JUR_DENSITY", "1.0"))
    r0 = 15.0
    x, y, r = wedge_points(rng, int(210000 * dens), r0, 520.0, 2.0)
    keep = r > 5.0
    e = np.asarray(J.water_edge_dist(x, y))
    live = (y < 112.0)
    keep &= ~((e < 0.15) & live)
    tr = np.zeros(x.size)
    nearm = r < 260
    tr[nearm] = J.trail(x[nearm], y[nearm])
    keep &= rng.rand(x.size) > J.smoothstep(0.3, 0.6, tr) * 0.96
    fo = forest_amount(x, y)
    keep &= rng.rand(x.size) > fo * 0.85
    x, y, r, e, tr = x[keep], y[keep], r[keep], e[keep], tr[keep]
    n = x.size
    dry = np.clip(patch_dry(x, y) + 0.5 * tr, 0, 1)
    scale = np.clip(r / r0, 1.0, 5.0) * rng.uniform(0.8, 1.25, n)
    sz = np.clip(1.0 + 0.07 * (scale - 1.0), 1.0, 1.3) * rng.uniform(0.75, 1.3, n) * (1.0 + 0.5 * J.smoothstep(2.5, 0.2, e))
    near_herd = (y > 50.0) & (y < 125.0) & (np.abs(x + 15.0) < 55.0)           # trodden short where the herd stands
    tram = np.zeros(n)
    tram[near_herd] = J.trample(x[near_herd], y[near_herd])
    sz = sz * (1.0 - 0.55 * tram)
    dry = np.clip(dry + 0.35 * tram, 0, 1)
    # which tuft: 0-3 fine grass, 4-5 broad-bladed, 6-8 with rusty seed heads (in drifts), 9-10 dry
    seedy = J.smoothstep(0.5, 0.72, J.fbm(x, y, 28.0, 3, 61))
    u = rng.rand(n)
    idx = rng.randint(0, 4, n)
    idx = np.where(u < 0.16, rng.randint(4, 6, n), idx)
    idx = np.where((u > 0.16) & (u < 0.165 + 0.13 * seedy), rng.randint(6, 9, n), idx)
    idx = np.where((u > 0.86) & (dry > 0.5), rng.randint(9, 11, n), idx)
    tufts = ([P.grass_tuft(s, blades=18, height=0.34 + 0.06 * s, spread=0.11).mesh(f"Tuft{s}") for s in range(4)]
             + [P.grass_tuft(10 + s, blades=10, height=0.5, spread=0.13, width=0.024, lean=0.6, mat="GrassBroad").mesh(f"Broad{s}") for s in range(2)]
             + [P.seed_grass(20 + s, stalks=4, height=0.75 + 0.1 * s).mesh(f"Seedy{s}") for s in range(3)]
             + [P.grass_tuft(30 + s, blades=14, height=0.45, spread=0.12, lean=0.55, mat="GrassDry").mesh(f"Dry{s}") for s in range(2)])
    pts = dict(x=x, y=y, z=J.ground_h(x, y) - 0.02, scale=scale, sz=sz, rot=rng.rand(n) * TAU, idx=idx, dry=dry)
    print(f"grass: {n} tufts")
    return scatter("Grass", kit("GrassKit", tufts), pts, amp=0.16, lean=0.05)


def ground_plants():
    """ferns, horsetails, small cycads: drifts in the meadow, thick in the clumps, round the water and at the wood's edge"""
    rng = np.random.RandomState(9)
    kitm = ([P.ground_fern(40 + s, fronds=8 + s, length=0.75 + 0.12 * s).mesh(f"Fern{s}") for s in range(3)]              # 0-2
            + [P.ground_fern(50 + s, fronds=9, length=0.9, fertile=True).mesh(f"FernFertile{s}") for s in range(2)]         # 3-4
            + [P.ground_fern(55, fronds=8, length=0.8, mat="FernRusty").mesh("FernRusty")]                                  # 5
            + [P.horsetails(60 + s, stems=9 + 2 * s, height=1.3 + 0.25 * s).mesh(f"Horsetail{s}") for s in range(2)]        # 6-7
            + [P.cycad(70 + s, trunk=0.35 + 0.25 * s, leaves=20, length=1.2 + 0.15 * s, cone=s == 1).mesh(f"CycadSmall{s}") for s in range(2)])  # 8-9
    X, Y, S, I = [], [], [], []

    def add(x, y, s, i):
        X.append(x), Y.append(y), S.append(s), I.append(i)
    # drifts across the meadow
    x, y, r = wedge_points(rng, 26000, 30.0, 330.0, 1.6)
    drift = J.smoothstep(0.55, 0.75, J.fbm(x, y, 34.0, 3, 81))
    keep = (rng.rand(x.size) < 0.06 + 0.75 * drift) & (r > 7.0) & (J.keep_clear(x, y) > 0.6) & (forest_amount(x, y) < 0.3)
    x, y, r = x[keep], y[keep], r[keep]
    u = rng.rand(x.size)
    add(x, y, rng.uniform(0.7, 1.3, x.size) * np.clip(r / 90.0, 1.0, 1.4), np.where(u < 0.62, rng.randint(0, 3, x.size), np.where(u < 0.86, rng.randint(3, 5, x.size), 5)))
    # the water's edge: horsetails and ferns
    x, y = rng.uniform(-8, 70, 9000), rng.uniform(0, 112, 9000)
    e = np.asarray(J.water_edge_dist(x, y))
    keep = (e > 0.1) & (e < 3.2) & (rng.rand(x.size) < 0.55 * J.smoothstep(0.35, 0.6, J.fbm(x, y, 11.0, 2, 83))) & (J.keep_clear(x, y) > 0.3)
    x, y = x[keep], y[keep]
    add(x, y, rng.uniform(0.7, 1.35, x.size), np.where(rng.rand(x.size) < 0.7, rng.randint(6, 8, x.size), rng.randint(0, 3, x.size)))
    # clumps
    for c in J.CLUMPS:
        m = int({"frame": 30, "horsetails": 70, "ferns_cycads": 150, "understory": 420, "grove": 160}[c["kind"]])
        a, rr = rng.rand(m) * TAU, c["r"] * 1.25 * np.sqrt(rng.rand(m))
        x, y = c["x"] + rr * np.cos(a), c["y"] + rr * np.sin(a)
        keep = (J.keep_clear(x, y) > 0.5)
        x, y = x[keep], y[keep]
        u = rng.rand(x.size)
        if c["kind"] == "horsetails":
            i = np.where(u < 0.8, rng.randint(6, 8, x.size), rng.randint(0, 3, x.size))
        else:
            i = np.where(u < 0.5, rng.randint(0, 3, x.size), np.where(u < 0.72, rng.randint(3, 5, x.size), np.where(u < 0.82, 5, np.where(u < 0.93, rng.randint(8, 10, x.size), 6))))
        add(x, y, rng.uniform(0.8, 1.5, x.size), i)
    # the wood's edge: a bank of ferns along the front of each wing
    for b in J.FOREST_BLOCKS:
        if not b["understory"]:
            continue
        m = int((b["x1"] - b["x0"]) * 9)
        x, y = rng.uniform(b["x0"] - 5, b["x1"], m), b["y0"] + rng.normal(0.0, 4.0, m)
        keep = (J.keep_clear(x, y) > 0.5)
        x, y = x[keep], y[keep]
        add(x, y, rng.uniform(1.0, 1.9, x.size), np.where(rng.rand(x.size) < 0.8, rng.randint(0, 6, x.size), rng.randint(8, 10, x.size)))
    x, y, s, i = (np.concatenate(a) for a in (X, Y, S, I))
    n = x.size
    pts = dict(x=x, y=y, z=J.ground_h(x, y) - 0.03, scale=s, sz=s, rot=rng.rand(n) * TAU, idx=i, dry=np.zeros(n))
    print(f"ground plants: {n}")
    return scatter("GroundPlants", kit("PlantKit", kitm), pts, amp=0.07, k1=7, k2=11, wave=(13.0, 8.0))


# ------------------------------------------------------------------ trees
def forest():
    """the forest wings and the wooded ridge: instanced trees (0-3 conifers, 4 warm conifer, 5 far araucaria,
    6-7 ginkgo, 8-9 tree ferns)"""
    rng = np.random.RandomState(13)
    kitm = ([P.conifer(100 + s, height=24.0 + 4 * s, spread=0.17 + 0.02 * (s % 2), density=0.9).mesh(f"Conifer{s}") for s in range(4)]
            + [P.conifer(110, height=21.0, spread=0.22, density=0.9, mat="NeedlesWarm").mesh("ConiferWarm")]
            + [P.araucaria(111, 22.0, 11.0, 5.0, detail=0.6).mesh("AraucariaFar")]
            + [P.ginkgo(112, 13.0).mesh("GinkgoA"), P.ginkgo(113, 11.0, mat="GinkgoGold").mesh("GinkgoB")]
            + [P.tree_fern(114 + s, height=3.2 + 1.4 * s, fronds=14, length=2.8).mesh(f"TreeFernK{s}") for s in range(2)])
    X, Y, S, I = [], [], [], []
    for b in J.FOREST_BLOCKS:
        if b["name"] == "ridge":
            continue
        m = b["trees"]
        x, y = rng.uniform(b["x0"], b["x1"], m * 2), rng.uniform(b["y0"], b["y1"], m * 2)
        keep = (np.asarray(J.water_edge_dist(x, y)) > 2.0) & (J.keep_clear(x, y) > 2.0)
        x, y = x[keep][:m], y[keep][:m]
        front = J.smoothstep(b["y0"] + 9.0, b["y0"], y)
        u = rng.rand(x.size)
        i = np.where(u < 0.6, rng.randint(0, 4, x.size), np.where(u < 0.75, 4, np.where(u < 0.85, 5, rng.randint(6, 8, x.size))))
        i = np.where((front > 0.5) & (u > 0.55), np.where(u < 0.8, rng.randint(8, 10, x.size), rng.randint(6, 8, x.size)), i)
        X.append(x), Y.append(y), S.append(rng.uniform(0.75, 1.2, x.size)), I.append(i)
        if b["understory"]:                                          # tree ferns along the very front: no gaps to see through
            m2 = int((b["x1"] - b["x0"]) / 1.5)
            x, y = np.linspace(b["x0"] - 1, b["x1"], m2) + rng.normal(0, 1.0, m2), b["y0"] + rng.uniform(-2.5, 7.0, m2)
            keep = (np.asarray(J.water_edge_dist(x, y)) > 1.0) & (J.keep_clear(x, y) > 1.5)
            X.append(x[keep]), Y.append(y[keep]), S.append(rng.uniform(0.8, 1.3, keep.sum())), I.append(rng.randint(8, 10, keep.sum()))
    # the ridge and the hills: woods wherever forest_amount says so, thinning with distance
    x, y, r = wedge_points(rng, 26000, 300.0, 2400.0, 1.5, margin=6.0)
    fo = forest_amount(x, y)
    keep = (r > 300.0) & (rng.rand(x.size) < fo) & (np.asarray(J.water_edge_dist(x, y)) > 3.0)
    x, y, r = x[keep], y[keep], r[keep]
    u = rng.rand(x.size)
    X.append(x), Y.append(y), S.append(rng.uniform(0.55, 1.35, x.size) * np.clip(r / 700.0, 1.0, 1.7))
    I.append(np.where(u < 0.5, rng.randint(0, 4, x.size), np.where(u < 0.64, 4, np.where(u < 0.84, 5, rng.randint(6, 8, x.size)))))
    # the groves out on the meadow
    for c in J.CLUMPS:
        if c["kind"] != "grove":
            continue
        m = 9
        a, rr = rng.rand(m) * TAU, c["r"] * np.sqrt(rng.rand(m))
        X.append(c["x"] + rr * np.cos(a)), Y.append(c["y"] + rr * np.sin(a)), S.append(rng.uniform(0.6, 1.05, m))
        I.append(rng.choice([0, 1, 4, 5, 6, 7, 8, 9, 9], m))
    x, y, s, i = (np.concatenate(a) for a in (X, Y, S, I))
    n = x.size
    pts = dict(x=x, y=y, z=J.ground_h(x, y) - 0.25, scale=s, sz=s * rng.uniform(0.9, 1.15, n), rot=rng.rand(n) * TAU, idx=i, dry=np.zeros(n))
    print(f"forest: {n} trees")
    return scatter("Forest", kit("TreeKit", kitm), pts, amp=0.006, k1=3, k2=5, wave=(60.0, 37.0))


def hero_plants():
    """the feeding stand and the single plants near the camera and in the clumps (each its own mesh, swaying)"""
    rng = np.random.RandomState(17)
    for t in J.STAND_TREES:
        mb = P.araucaria(t["seed"], t["height"], t["crown_base"], t["crown_radius"], kind=t["kind"], detail=1.0)
        plant("Stand_" + t["name"], mb, t["x"], t["y"], rot=rng.rand() * TAU, amp=0.28, sink=0.3)
        print(f"  {t['name']}: {mb.tris} triangles")
    # young araucarias and tree ferns under and beside the stand (clear of the animals)
    for i, (x, y, h) in enumerate(((-19.5, 86.5, 4.6), (-9.0, 80.5, 3.4), (-25.5, 79.5, 3.8), (-33.0, 81.0, 5.0), (3.0, 82.5, 4.2),
                                   (-16.5, 71.5, 2.6), (-46.0, 68.5, 4.4), (-49.5, 72.0, 3.2), (33.5, 76.5, 3.6), (-21.0, 96.0, 5.2))):
        plant(f"TreeFern{i}", P.tree_fern(200 + i, height=h, fronds=15, length=2.6 + 0.12 * h), x, y, rot=rng.rand() * TAU, amp=0.14)
    for i, (x, y, tr, ln) in enumerate(((-13.0, 78.0, 1.1, 1.8), (-26.0, 83.0, 0.8, 1.6), (-4.5, 79.0, 1.3, 1.9), (-44.5, 71.5, 1.0, 1.7),
                                        (31.5, 73.5, 0.9, 1.6), (35.0, 77.5, 1.2, 1.8))):
        plant(f"CycadMid{i}", P.cycad(220 + i, trunk=tr, leaves=26, length=ln), x, y, rot=rng.rand() * TAU, amp=0.05)
    # the frame at the left edge, close to the camera
    plant("FrameTreeFern", P.tree_fern(230, height=2.9, fronds=18, length=3.3, dead=9), -11.6, 13.8, rot=0.6, amp=0.13)
    plant("FrameCycadA", P.cycad(231, trunk=0.75, leaves=30, length=1.75), -8.3, 14.2, rot=1.2, amp=0.05)
    plant("FrameCycadB", P.cycad(232, trunk=0.45, leaves=24, length=1.4, cone=True), -7.0, 11.6, rot=2.9, amp=0.05)
    # a ginkgo turning gold and two conifers at the left end of the right wing, and a gold ginkgo in the left clump
    plant("GinkgoWing", P.ginkgo(240, 14.0, mat="GinkgoGold"), 45.5, 92.5, amp=0.2, sink=0.2)
    plant("GinkgoLeft", P.ginkgo(241, 11.0), -52.5, 66.5, amp=0.2, sink=0.2)


def rocks_and_logs():
    rng = np.random.RandomState(21)
    meshes = [P.rock(300 + i, 1.0, flat=0.55 + 0.25 * (i % 3) / 2, detail=4) for i in range(5)]
    for me in meshes:
        me.materials.append(bpy.data.materials["Rock"])
    spots = [(-4.6, 9.6, 1.0), (-3.1, 10.6, 0.55), (4.2, 11.0, 0.5), (-3.2, 31.0, 0.9), (-4.4, 32.2, 0.5), (27.5, 30.5, 1.1),
             (28.6, 32.0, 0.6), (-31.0, 45.0, 1.9), (-28.5, 46.8, 1.1), (-33.2, 47.0, 0.8), (9.0, 23.5, 0.45), (-17.0, 25.0, 0.6),
             (37.0, 60.5, 0.9), (30.5, 44.5, 0.7), (-58.0, 96.0, 2.2), (-55.0, 98.5, 1.2), (14.0, 128.0, 2.0), (52.0, 70.0, 1.2),
             (-20.5, 18.5, 0.35), (12.5, 15.5, 0.4)]
    for i, (x, y, s) in enumerate(spots):
        o = P.obj(f"Rock{i}", meshes[i % len(meshes)], (x, y, J.ground_h(x, y) + 0.08 * s), rng.rand() * TAU, s)
        o.scale = (s * rng.uniform(0.85, 1.25), s * rng.uniform(0.85, 1.25), s * rng.uniform(0.75, 1.1))
    for i, (x, y, rot, ln, rad) in enumerate(((7.2, 18.2, 0.5, 8.5, 0.42), (-26.0, 43.2, 2.7, 7.0, 0.36), (9.0, 27.6, -0.2, 6.5, 0.3))):
        me = P.fallen_log(310 + i, ln, rad).mesh(f"Log{i}")
        P.obj(f"Log{i}", me, (x, y, J.ground_h(x, y) - 0.1 * rad), rot)


def motes():
    """pollen and tiny insects drifting in the low sun; a dancing swarm of midges over the pool. Each mote rides a
    closed curve: whole cycles per loop."""
    rng = np.random.RandomState(23)
    n1, n2 = 520, 160
    x = np.concatenate([rng.uniform(-22, 26, n1), rng.normal(11.0, 2.8, n2)])
    y = np.concatenate([rng.uniform(9, 62, n1), rng.normal(37.0, 1.8, n2)])
    h = np.concatenate([rng.uniform(0.3, 4.5, n1), rng.uniform(0.3, 2.2, n2)])
    n = n1 + n2
    cols = dict(co=np.stack([x, y, J.ground_h(x, y).clip(J.WATER_Z) + h], -1).tolist())
    fast = np.concatenate([np.zeros(n1), np.ones(n2)])
    for ax in "xyz":
        cols["a" + ax] = np.where(fast > 0, rng.uniform(0.15, 0.5, n), rng.uniform(0.3, 1.6, n) * (0.4 if ax == "z" else 1.0))
        cols["p" + ax] = rng.rand(n) * TAU
        cols["k" + ax] = np.where(fast > 0, rng.randint(5, 14, n), rng.randint(1, 4, n)).astype(float)
    cols["drift"] = np.where(fast > 0, 0.0, rng.uniform(0.3, 1.2, n))
    cols["size"] = np.where(fast > 0, rng.uniform(0.004, 0.007, n), rng.uniform(0.005, 0.012, n))
    from gnkit import point_cloud
    o = point_cloud("Motes", cols)
    g = GN("MotesGN")
    def wave(amp, ph, k):
        return g.m("MULTIPLY", g.m("SINE", g.m("ADD", g.a(ph), g.m("MULTIPLY", g.m("FRACT", g.m("MULTIPLY", g.a(k), g.f)), TAU))), g.a(amp))
    off = g.xyz(g.m("ADD", wave("ax", "px", "kx"), g.m("MULTIPLY", g.a("drift"), g.m("SINE", g.m("ADD", cyc(g, 1), g.a("py"))))),
                wave("ay", "py", "ky"), wave("az", "pz", "kz"))
    sp = g.node("GeometryNodeSetPosition", Geometry=g.gi.outputs[0], Offset=off)
    ico = g.node("GeometryNodeMeshIcoSphere", Radius=1.0)
    ico.inputs["Subdivisions"].default_value = 1
    sz = g.a("size")
    iop = g.node("GeometryNodeInstanceOnPoints", Points=sp.outputs[0], Instance=ico.outputs[0], Scale=g.xyz(sz, sz, sz))
    g.out(g.material(iop.outputs[0], bpy.data.materials["Mote"]))
    md = o.modifiers.new("Motes", "NODES")
    md.node_group = g.g
    o.visible_shadow = False


# ------------------------------------------------------------------ grey stand-in dinosaurs (true size)
def key_object(o, chans):
    """chans: {(data_path, index): [(frame, value), ...]} -> linear keyframes"""
    o.animation_data_create()
    act = bpy.data.actions.new(o.name)
    o.animation_data.action = act
    slot = act.slots.new(id_type="OBJECT", name=o.name)
    o.animation_data.action_slot = slot
    bag = act.layers.new("Walk").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    lin = bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items["LINEAR"].value
    for (path, idx), kv in chans.items():
        fc = bag.fcurves.new(path, index=idx)
        fc.keyframe_points.add(len(kv))
        fc.keyframe_points.foreach_set("co", [a for pair in kv for a in pair])
        fc.keyframe_points.foreach_set("interpolation", [lin] * len(kv))
        fc.update()


def _legs(mb, spots, r=0.38):
    for (x, y, top) in spots:
        mb.tubes(np.array([[x, y, top]]), np.array([[0.0, 0.0, -1.0]]), top, r, r * 0.85, "Placeholder", segs=2, sides=8)


def ph_sauropod(reared=False, feed_h=13.0, neck="level"):
    """Diplodocus stand-in, 26 m. Standing: origin under the middle of the body, +X forward. Reared: origin between
    the hind feet, mouth at (REAR_REACH, 0, feed_h)."""
    mb = P.MB(1)
    if not reared:
        tail = [(-15.5, 0, 1.0, 0.05), (-12, 0, 1.6, 0.16), (-8, 0, 2.5, 0.36), (-4.5, 0, 3.3, 0.72)]
        body = [(-2.4, 0, 3.6, 1.2), (0, 0, 3.5, 1.35), (2.4, 0, 3.3, 1.15)]
        up = {"level": 0.12, "raised": 0.62, "high": 1.0, "low": -0.32}[neck]
        nk = [(2.4 + d * math.cos(up * (0.5 + 0.5 * d / 7.5)), 0, 3.5 + d * math.sin(up * (0.4 + 0.6 * d / 7.5)), 0.62 - 0.045 * d) for d in (1.5, 3.0, 4.5, 6.0, 7.5)]
        head = [(nk[-1][0] + 0.7, 0, nk[-1][2] - 0.1, 0.24), (nk[-1][0] + 1.1, 0, nk[-1][2] - 0.2, 0.12)]
        sp = np.array(tail + body + nk + head)
        mb.path_tube(sp[:, :3], sp[:, 3], "Placeholder", sides=12)
        _legs(mb, [(-2.3, 0.8, 3.2), (-2.3, -0.8, 3.2), (2.2, 0.75, 2.9), (2.2, -0.75, 2.9)])
    else:
        a = math.radians(50)
        hip = np.array([0.0, 0.0, 4.2])
        sh = hip + 4.8 * np.array([math.cos(a), 0, math.sin(a)])
        tail = [(-14.5, 0, 0.2, 0.05), (-11, 0, 0.3, 0.16), (-7, 0, 0.5, 0.36), (-3.2, 0, 1.6, 0.66), (-1.2, 0, 3.3, 0.95)]
        body = [(hip[0], 0, hip[2], 1.25), (*(0.5 * (hip + sh)), 1.35), (*sh, 1.1)]
        body = [(b[0], b[1], b[2], b[3]) for b in body]
        tgt = np.array([J.REAR_REACH - 0.6, 0.0, feed_h + 0.1])
        nk = []
        for s in (0.25, 0.5, 0.75, 1.0):
            q = sh + (tgt - sh) * s + np.array([0.9 * math.sin(math.pi * s), 0, 0.0])
            nk.append((q[0], 0, q[2], 0.62 - 0.36 * s))
        head = [(J.REAR_REACH, 0, feed_h, 0.2), (J.REAR_REACH + 0.35, 0, feed_h - 0.15, 0.1)]
        sp = np.array(tail + body + nk + head)
        mb.path_tube(sp[:, :3], sp[:, 3], "Placeholder", sides=12)
        _legs(mb, [(0.2, 0.85, 3.9), (0.2, -0.85, 3.9)], r=0.42)
        f = np.array([[sh[0] + 0.3, 0.7, sh[2] - 0.6], [sh[0] + 0.3, -0.7, sh[2] - 0.6]])     # fore legs reaching for the trunk
        mb.tubes(f, np.array([[0.75, 0, -0.66]] * 2), 2.9, 0.36, 0.3, "Placeholder", segs=2, sides=8)
    return mb.mesh("PH_Diplodocus_" + ("reared" if reared else neck))


def ph_stegosaurus():
    mb = P.MB(2)
    sp = np.array([(-4.6, 0, 1.5, 0.06), (-3.2, 0, 1.75, 0.22), (-1.8, 0, 2.05, 0.6), (-0.4, 0, 2.2, 0.95), (0.9, 0, 2.0, 0.9),
                   (2.0, 0, 1.55, 0.55), (2.8, 0, 1.15, 0.28), (3.4, 0, 0.95, 0.12)])
    mb.path_tube(sp[:, :3], sp[:, 3], "Placeholder", sides=12)
    _legs(mb, [(-0.9, 0.55, 1.9), (-0.9, -0.55, 1.9), (1.5, 0.5, 1.4), (1.5, -0.5, 1.4)], r=0.28)
    xs = np.linspace(-2.6, 2.2, 12)                                                    # the plates
    top = np.interp(xs, sp[:, 0], sp[:, 2] + sp[:, 3])
    size = 0.35 + 0.75 * np.sin(np.pi * (xs + 2.9) / 5.6) ** 0.8
    base = np.stack([xs, 0.12 * np.where(np.arange(12) % 2 == 0, 1, -1), top - 0.1], -1)
    mb.ribbons(base, np.array([[0, 0, 1.0]] * 12), np.array([[1.0, 0, 0]] * 12), size * 1.25, size * 0.95, "Placeholder", segs=3, shape="leaf")
    sb = np.array([[-4.2, 0.0, 1.5]] * 4)                                              # tail spikes
    mb.tubes(sb, np.array([[-0.3, 1, 0.5], [-0.3, -1, 0.5], [-0.6, 0.9, 0.3], [-0.6, -0.9, 0.3]]), 0.8, 0.06, 0.01, "Placeholder", segs=1, sides=5)
    return mb.mesh("PH_Stegosaurus")


def ph_triceratops():
    mb = P.MB(3)
    sp = np.array([(-4.3, 0, 1.25, 0.06), (-3.0, 0, 1.6, 0.3), (-1.6, 0, 1.95, 0.95), (0.0, 0, 2.0, 1.05), (1.3, 0, 1.85, 0.9),
                   (2.2, 0, 1.75, 0.6), (3.2, 0, 1.45, 0.45), (4.0, 0, 1.1, 0.22), (4.2, 0, 1.0, 0.1)])
    mb.path_tube(sp[:, :3], sp[:, 3], "Placeholder", sides=12)
    _legs(mb, [(-1.5, 0.7, 1.7), (-1.5, -0.7, 1.7), (1.3, 0.65, 1.6), (1.3, -0.65, 1.6)], r=0.34)
    mb.blob((2.25, 0, 2.15), (0.28, 1.05, 0.85), "Placeholder", rings=8, sides=12)      # the frill: top at 3 m
    hb = np.array([[3.0, 0.32, 1.85], [3.0, -0.32, 1.85], [3.9, 0.0, 1.3]])
    mb.tubes(hb, np.array([[0.8, 0.12, 0.6], [0.8, -0.12, 0.6], [0.5, 0, 0.85]]), np.array([1.0, 1.0, 0.3]), 0.09, 0.01, "Placeholder", segs=2, sides=6)
    return mb.mesh("PH_Triceratops")


def placeholders():
    coll = bpy.data.collections.new("DinoPlaceholders")
    bpy.context.scene.collection.children.link(coll)
    cache = {}
    for a in J.DIPLODOCUS:
        if a["pose"] == "reared":
            me = ph_sauropod(True, a["feed_height"])
        else:
            neck = "high" if "55" in a["neck"] else "raised" if "raised" in a["neck"] else "low" if "low" in a["neck"] else "level"
            me = cache.setdefault(neck, ph_sauropod(False, neck=neck))
        o = P.obj("PH_" + a["name"], me, (a["x"], a["y"], a["z"]), math.radians(a["heading_deg"]), a["scale"], coll)
    for key, mesh in (("stegosaurus", ph_stegosaurus()), ("triceratops", ph_triceratops())):
        w = J.WALKS[key]
        for an in w["animals"]:
            o = P.obj("PH_" + an["name"], mesh, coll=coll)
            fr = list(range(-2, N + 3))                               # keys past both ends: motion blur at frames 0 and N match
            poses = [J.walk_pose(w, f, an["phase"]) for f in fr]
            head = np.unwrap(np.radians([p["heading_deg"] for p in poses]))
            chans = {("location", 0): [(f, p["x"]) for f, p in zip(fr, poses)],
                     ("location", 1): [(f, p["y"]) for f, p in zip(fr, poses)],
                     ("location", 2): [(f, p["z"]) for f, p in zip(fr, poses)],
                     ("rotation_euler", 1): [(f, -math.radians(p["slope_deg"])) for f, p in zip(fr, poses)],
                     ("rotation_euler", 2): [(f, float(h)) for f, h in zip(fr, head)]}
            key_object(o, chans)
    return coll


# ------------------------------------------------------------------ the real dinosaurs (dinos.py)
def dinosaurs():
    """the herd at the stand, the walkers on their circuits, small grazers far out, pterosaurs. Returns a report."""
    import dinos as D
    coll = bpy.data.collections.new("Dinosaurs")
    bpy.context.scene.collection.children.link(coll)
    rep = {}
    # --- the sauropod herd. Rearing phases a third of a loop apart: each is at full height for 0.37 of the loop
    # (0.31 - 0.68 of its own cycle) and rising or lowering for 0.31, so one is always up and one always moving.
    phases = {"D1": 0.0, "D2": 1 / 3, "D3": 2 / 3}
    far = float(ENV("JUR_LOD_DIST", "95"))
    for i, a in enumerate(J.DIPLODOCUS):
        lod = math.hypot(a["x"], a["y"]) > far and a["pose"] == "standing"
        an = D.sauropod(a["name"], scale=a["scale"], collection=coll, var=(i * 0.37) % 1.0, lod=lod)
        if a["pose"] == "reared":
            D.place_hind(an, a["x"], a["y"], a["heading_deg"], z=a["z"])
            want = a["feed_point"][2] - a["z"]
            info = D.rear_up(an, want, phase=phases[a["name"]], reach=a["reach"], side=1.0 if i % 2 == 0 else -1.0)
            m = an.root.matrix_basis @ Vector(info["mouth"])
            info["mouth_world"] = tuple(round(v, 2) for v in m)
            info["feed_point"] = a["feed_point"]
            rep[a["name"]] = info
        else:
            an.place(a["x"], a["y"], a["heading_deg"], z=a["z"])
            neck, low, look = {"D4": (-10.0, 0.0, 30.0), "D5": (-38.0, 1.0, 22.0), "D6": (8.0, 0.0, 34.0)}[a["name"]]
            D.idle(an, phase=0.21 + 0.31 * i, neck_deg=neck, look_deg=look, browse_low=low, side=1.0 if i % 2 else -1.0)
        for o in an.meshes:
            o.cycles.use_motion_blur = False             # slow movers: no blur needed, half the memory
    # --- the walkers: every animal on a circuit is identical and takes the next one's place each loop
    for key, make in (("stegosaurus", D.stegosaurus), ("triceratops", D.triceratops)):
        w = J.WALKS[key]
        path = D.C.Path(w["waypoints"], closed=True)
        for an_ in w["animals"]:
            an = make(an_["name"], collection=coll, var=0.5)
            rep[an_["name"]] = D.walk(an, path, loops=1 / w["period_loops"], phase=an_["phase"], ground=J.ground_h, closed=True)
    # --- small grazers far out on the meadow
    rng = np.random.RandomState(5)
    kinds = ("green", "brown", "red")
    n = 0
    for slot in J.SMALL_ANIMAL_SLOTS:
        for j in range(min(slot["count"], int(ENV("JUR_PACHY_PER_SLOT", "3")))):
            r, t = slot["spread_m"] * (0.25 + 0.75 * rng.rand()) * 0.5, rng.rand() * TAU
            x, y = slot["x"] + r * math.cos(t), slot["y"] + r * math.sin(t)
            an = D.pachy(f"Pachy{n}", scale=float(rng.uniform(0.85, 1.05)), collection=coll, var=float(rng.rand()),
                         variant=kinds[n % 2] if n % 5 else "red")
            an.place(x, y, slot["heading_deg"] + float(rng.uniform(-50, 50)), z=float(J.ground_h(x, y)))
            D.graze(an, phase=float(rng.rand()))
            for o in an.meshes:
                o.cycles.use_motion_blur = False
            n += 1
    # --- pterosaurs gliding closed circuits
    for j, slot in enumerate(J.PTEROSAUR_SLOTS):
        an = D.pterosaur("Ptero_" + slot["name"], scale=(1.7, 1.9, 2.4)[j % 3], collection=coll)
        D.soar(an, (slot["cx"], slot["cy"]), (slot["rx"], slot["ry"]), slot["cz"], laps=slot["laps_per_loop"],
               phase=slot["phase"], clockwise=slot["clockwise"], bank_deg=10)
    for k, v in rep.items():
        print("DINO", k, {a: (round(b, 3) if isinstance(b, float) else b) for a, b in v.items()})
    return rep


# ------------------------------------------------------------------ test set: the plants in a row
def lineup(res):
    materials()
    sky()
    bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 60, 0))
    bpy.context.object.data.materials.append(simple("Floor", (0.12, 0.2, 0.06), 0.9))
    row = [(P.grass_tuft(0), -9.0, 6.0), (P.seed_grass(20), -8.0, 6.0), (P.ground_fern(40, fertile=True), -6.5, 6.5),
           (P.horsetails(60), -5.0, 6.5), (P.cycad(70, 0.9, 26, 1.7), -2.5, 8.0), (P.tree_fern(114, 4.0), 2.0, 11.0),
           (P.ginkgo(112, 13.0), 12.0, 30.0), (P.conifer(100, 26.0), 26.0, 48.0), (P.araucaria(1, 23.0, 11.5, 5.2), -14.0, 48.0),
           (P.araucaria(4, 21.0, 15.0, 5.0, kind="umbrella"), -34.0, 55.0), (P.fallen_log(310), 0.0, 5.0)]
    for i, (mb, x, y) in enumerate(row):
        P.obj(f"P{i}", mb.mesh(f"P{i}"), (x, y, 0))
        print(i, mb.tris, "triangles")
    me = P.rock(300, 1.0)
    me.materials.append(bpy.data.materials["Rock"])
    P.obj("Rock", me, (5.5, 7.0, 0.1))
    cam = B.camera((0, -6, 2.4), (93, 0, 0), lens=24, clip_end=VIEW)
    B.render_settings(res, engine="CYCLES", samples=int(ENV("JUR_SAMPLES", "64")), motion_blur=False,
                      exposure=float(ENV("JUR_EXPOSURE", "0.0")))


# ------------------------------------------------------------------ build
def build(res):
    B.clear()
    if ENV("JUR_SET") == "plants":
        return lineup(res)
    c = J.CAMERA
    cam = B.camera((c["x"], c["y"], c["z"]), (c["pitch_deg"], 0, c["yaw_deg"]), lens=c["lens"], clip_end=VIEW)
    cam.data.clip_start = 0.3
    cam.data.sensor_width = c["sensor"]
    B.render_settings(res, engine="CYCLES", samples=int(ENV("JUR_SAMPLES", "40")), motion_blur=True,
                      exposure=float(ENV("JUR_EXPOSURE", "0.0")), look=ENV("JUR_LOOK", "AgX - Medium High Contrast"))
    s = bpy.context.scene
    s.render.motion_blur_shutter = 0.4
    cy = s.cycles
    cy.adaptive_threshold = float(ENV("JUR_NOISE", "0.05"))
    nb = int(ENV("JUR_BOUNCES", "2"))
    cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces, cy.transmission_bounces = nb + 3, nb, 3, 3
    cy.transparent_max_bounces = 12
    cy.volume_bounces = 0
    cy.caustics_reflective = cy.caustics_refractive = False
    materials()
    sky()
    cloud_shadows()
    terrain()
    far_mountains()
    water()
    rocks_and_logs()
    hero_plants()
    if ENV("JUR_PLACEHOLDERS", "0") == "1":             # the grey stand-ins (true size), for layout work
        placeholders()
    elif ENV("JUR_DINOS", "1") == "1":
        dinosaurs()
    if ENV("JUR_HAZE", "1") == "1":
        haze()
    motes()
    # geometry-nodes instancing last
    if ENV("JUR_FOREST", "1") == "1":
        forest()
    ground_plants()
    if ENV("JUR_GRASS", "1") == "1":
        grass()


if __name__ == "__main__":
    B.main(build)
