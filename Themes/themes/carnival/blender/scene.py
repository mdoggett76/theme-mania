"""Carnival backdrop in Blender: a circus big top on a showground at dusk, with a funfair behind it.

    python engine/blender/run.py carnival build [--res 1280x720]   build + save the scene
    python engine/blender/run.py carnival still 0 out.png          one frame;  ... check / preview / anim / encode

The picture (metres; the plan is in layout.py, which also holds the performers' walk paths):
- foreground: a trodden sawdust promenade crossing the frame (12-20 m from the camera) where the performers walk:
  three clowns, three jugglers, three acrobats, the ringmaster and a visiting couple (performers.py; collection
  Performers). They are MakeHuman figures in costumes of our own, moved by Mixamo clips: see CREDITS.md.
  NEEDS the MakeHuman add-on: set the environment variable BLENDER_USER_EXTENSIONS=D:/Tools/Blender/extensions_tm
  before calling run.py (run.py does not set it), and the clips in shared/assets/carnival/mixamo. Without them,
  CV_PEOPLE=placeholders builds the plain mannequins (collection PerformerPlaceholders) on the same paths instead.
- left of centre: the big top (tent.py), 38 m x 24 m, red and yellow canvas lit from inside, king poles with
  pennants, guy ropes, a porch and a marquee arch whose CIRCUS sign is filled with bulbs.
- forecourt and midway (props.py): ticket wagon, circus wagons, popcorn cart, crates, barrels, light poles with
  string lights and bunting, banner line, a row of striped stalls leading away on the right, grass and straw.
- background (rides.py): carousel, swing ride, helter-skelter, Ferris wheel (rising behind the tent), drop tower and
  a large wooden roller coaster (54 m lift hill climbing to the right, first drop, vertical loop, camelback, timber
  trestle, two trains); small booths and strings of lights between them; searchlights; trees on the horizon.
- sky: after sunset, orange-red on the horizon rising through purple to deep blue, with lit bands of cloud.

Seamless loop (N = 1200 frames):
- rides turn a whole number of times, or by a whole number of their repeating steps (the Ferris wheel turns a
  quarter turn = 6 of its 24 identical gondola steps); the drop tower runs 2 cycles; the coaster's circuit takes
  2 loops with 2 trains half a circuit apart, so the picture repeats every loop
- bulb chases and twinkles, flags, bunting, searchlight sweeps: whole cycles per loop (kit.py, mats.py)
- walkers and balloons cross and jump back to the start while out of sight (the jump is placed between two
  shutter intervals so motion blur cannot streak it)
- clouds drift with the flow-map trick (two copies half a cycle apart, cross-faded)

Render: Cycles (OptiX, denoised), 80 samples, motion blur. Bulbs are emissive but not sampled as lamps; about 75 real
lamps stand in for them (light pools, the tent's inside light, stalls, floods on the rides, and two soft key lights
on the promenade from the camera's side). Bloom and distance haze (mist pass) are added in the compositor.

Test switches (environment): CV_PARTS=ground,tent,props,rides,people,sky  CV_SAMPLES  CV_EXPOSURE  CV_LAMP  CV_BULB
CV_GLOW  CV_SKY  CV_HAZE  CV_BLOOM  BACKDROP_CAM=x,y,z,pitch,lens  CV_PEOPLE=placeholders  CV_CAST=name,name
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [HERE, os.path.join(LIB, "engine", "blender")]

import bpy  # noqa: E402
import numpy as np  # noqa: E402

import bltools as B  # noqa: E402
import kit as K  # noqa: E402
import layout as L  # noqa: E402
import mats as M  # noqa: E402
from gnkit import S  # noqa: E402
from meshkit import MB  # noqa: E402

N = B.N
TAU = 2 * math.pi
PARTS = set(os.environ.get("CV_PARTS", "ground,tent,props,rides,people,sky").split(","))
envf = K.envf


HAZE_COL = (0.34, 0.13, 0.04)           # warm dust and smoke lit by the fair (compositor distance haze)


# ------------------------------------------------------------------ sky
def ramp(s, x, stops):
    r = s.n("ShaderNodeValToRGB")
    e = r.color_ramp.elements
    e[0].position, e[0].color = stops[0][0], (*stops[0][1], 1)
    e[1].position, e[1].color = stops[-1][0], (*stops[-1][1], 1)
    for pos, col in stops[1:-1]:
        e.new(pos).color = (*col, 1)
    s.link(x, r.inputs[0])
    return r.outputs[0]


def world():
    w = bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    s = S(nt)
    d = s.n("ShaderNodeTexCoord").outputs["Generated"]
    dx, dy, dz = s.sep(d)
    z = s.m("MAXIMUM", dz, 0.0)
    sky = ramp(s, z, [(0.0, (1.45, 0.66, 0.10)), (0.07, (1.25, 0.40, 0.05)), (0.16, (0.85, 0.18, 0.04)),
                      (0.28, (0.36, 0.07, 0.055)), (0.42, (0.10, 0.042, 0.12)), (0.62, (0.03, 0.03, 0.10)),
                      (1.0, (0.008, 0.012, 0.05))])
    # the afterglow is behind the fair and a little to the left; the sky behind the camera is darker and bluer
    hl = s.m("SQRT", s.m("ADD", s.m("MULTIPLY", dx, dx), s.m("MULTIPLY", dy, dy)))
    az = s.m("DIVIDE", s.m("ADD", s.m("MULTIPLY", dx, -0.30), s.m("MULTIPLY", dy, 0.954)), s.m("MAXIMUM", hl, 1e-4))
    toward = s.m("ADD", 0.5, s.m("MULTIPLY", az, 0.5))
    east = ramp(s, z, [(0.0, (0.10, 0.06, 0.13)), (0.2, (0.04, 0.035, 0.11)), (1.0, (0.008, 0.012, 0.05))])
    col = M.mix(s, s.m("POWER", toward, 1.6), east, sky)
    # bands of cloud, lit from below near the horizon, dark higher up; they drift and loop
    def sample(v):
        n = s.n("ShaderNodeTexNoise", Scale=1.0, Detail=7.0, Roughness=0.6, Distortion=0.6)
        s.link(s.v("MULTIPLY", v, (2.6, 2.6, 17.0)), n.inputs["Vector"])
        return n.outputs["Fac"]
    dn = s.v("NORMALIZE", d)
    cl = s.flow(sample, dn, (1.0, 0.0, 0.0), 0.10, 1)
    band = s.m("MULTIPLY", M.ss(s, z, 0.015, 0.07), s.m("SUBTRACT", 1.0, M.ss(s, z, 0.33, 0.6)))
    cover = s.m("MULTIPLY", M.ss(s, cl, 0.44, 0.66), band)
    lit = ramp(s, z, [(0.0, (1.6, 0.50, 0.10)), (0.10, (1.25, 0.26, 0.08)), (0.2, (0.95, 0.20, 0.07)), (0.4, (0.40, 0.085, 0.09))])
    edge = s.m("MULTIPLY", M.ss(s, cl, 0.44, 0.54), s.m("SUBTRACT", 1.0, M.ss(s, cl, 0.56, 0.74)))       # thin edges catch the light
    ccol = M.mix(s, edge, M.mix(s, 0.55, lit, (0.05, 0.02, 0.05)), lit)
    ccol = M.mix(s, s.m("POWER", toward, 1.6), (0.035, 0.03, 0.07), ccol)
    col = M.mix(s, s.m("MULTIPLY", cover, 0.92), col, ccol)
    # a few early stars high up
    vo = s.n("ShaderNodeTexVoronoi", Scale=300.0)
    s.link(dn, vo.inputs["Vector"])
    star = s.m("MULTIPLY", s.m("LESS_THAN", vo.outputs["Distance"], 0.035), M.ss(s, z, 0.38, 0.7))
    col = M.mix(s, s.m("MULTIPLY", star, s.m("SUBTRACT", 1.0, cover)), col, (0.5, 0.5, 0.6), "ADD")
    # below the horizon: dark earth (it only shows in reflections and as bounce light)
    col = M.mix(s, M.ss(s, dz, -0.06, 0.0), (0.02, 0.012, 0.01), col)
    # the compositor lays distance haze over everything, the sky included (its mist value is 1): take that haze
    # back out of the sky the camera sees, so the sky keeps its own colours
    h = envf("CV_HAZE", "0.38")
    if h > 0:
        pre = s.v("SCALE", s.v("MAXIMUM", s.v("SUBTRACT", col, tuple(c * h for c in HAZE_COL)), (0.0, 0.0, 0.0)), scale=1.0 / (1.0 - h))
        col = M.mix(s, s.n("ShaderNodeLightPath").outputs["Is Camera Ray"], col, pre)
    bg = s.n("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = envf("CV_SKY", "0.8")
    s.link(col, bg.inputs["Color"])
    s.link(bg.outputs[0], s.n("ShaderNodeOutputWorld").inputs["Surface"])
    w.mist_settings.start, w.mist_settings.depth, w.mist_settings.falloff = 25.0, 420.0, "LINEAR"


def compositor():
    sc = bpy.context.scene
    bpy.context.view_layer.use_pass_mist = True
    ng = bpy.data.node_groups.new("CarnivalComp", "CompositorNodeTree")
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = ng.nodes.new("CompositorNodeRLayers")
    img = rl.outputs["Image"]
    haze = envf("CV_HAZE", "0.38")
    if haze > 0:
        mx = ng.nodes.new("ShaderNodeMix")
        mx.data_type, mx.blend_type = "RGBA", "MIX"
        mul = ng.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = haze
        ng.links.new(rl.outputs["Mist"], mul.inputs[0])
        ng.links.new(mul.outputs[0], mx.inputs[0])
        ng.links.new(img, mx.inputs[6])
        mx.inputs[7].default_value = (*HAZE_COL, 1.0)
        img = mx.outputs[2]
    gl = ng.nodes.new("CompositorNodeGlare")
    gl.inputs["Type"].default_value = "Bloom"
    gl.inputs["Quality"].default_value = "High"
    gl.inputs["Threshold"].default_value = envf("CV_BLOOM_T", "1.0")
    gl.inputs["Strength"].default_value = envf("CV_BLOOM", "0.28")
    gl.inputs["Size"].default_value = envf("CV_BLOOM_S", "0.55")
    out = ng.nodes.new("NodeGroupOutput")
    ng.links.new(img, gl.inputs["Image"])
    ng.links.new(gl.outputs[0], out.inputs[0])
    sc.compositing_node_group = ng
    sc.render.use_compositing = True


# ------------------------------------------------------------------ ground
def ground():
    xs = np.concatenate([np.linspace(-420, -60, 37, endpoint=False), np.linspace(-60, 60, 241, endpoint=False), np.linspace(60, 420, 37)])
    ys = np.concatenate([np.linspace(-12, 60, 181, endpoint=False), np.linspace(60, 140, 81, endpoint=False), np.linspace(140, 620, 49)])
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    Z = np.vectorize(L.ground_height)(X, Y)
    import props
    mb = MB()
    mb.grid(np.stack([X, Y, Z], -1), 0, True, wear=props.wear(X, Y))
    return mb.to_object("Ground", [M.ground("Ground")])


def lights():
    """the real lamps that stand in for the thousands of bulbs"""
    cx, cy = L.TENT_C
    import tent as T
    for i, px in enumerate(T.POLES_X):                               # the show lights inside the big top
        K.lamp(f"TentInside{i}", (cx + px, cy, 7.5), envf("CV_INSIDE", "2800"), (1.0, 0.66, 0.30), size=1.2)
    ex, ay = L.ENTRANCE_X, L.ARCH_Y
    # the sign and the arch light the forecourt
    K.lamp("SignGlow", (ex, ay - 3.5, 6.2), 1300, M.WARM, size=2.0)
    K.lamp("ArchUnder", (ex, ay - 0.6, 3.2), 900, M.WARM, size=1.0)
    for side in (-1, 1):
        K.lamp(f"PylonGlow{side}", (ex + side * 4.7, ay - 1.2, 3.0), 200, M.WARM, size=0.8)
    # soft warm light on the promenade from the camera's side (other stalls behind the viewer): the performers' key light
    K.lamp("PromenadeKeyL", (-10.0, 3.0, 4.6), envf("CV_KEY", "2600"), (1.0, 0.64, 0.30), size=1.6)
    K.lamp("PromenadeKeyR", (11.0, 4.0, 4.2), envf("CV_KEY", "2600") * 0.8, (1.0, 0.58, 0.24), size=1.6)
    # a soft warm fill from beside the camera for the faces of the performers on the near lanes
    K.lamp("NearFill", (0.5, -1.5, 4.8), envf("CV_FILL", "800"), (1.0, 0.74, 0.46), size=2.6)
    K.lamp("PorchLamp", (ex, L.ENTRANCE_Y - 2.5, 3.6), 500, (1.0, 0.7, 0.4), size=0.5)


def build(res):
    B.clear()
    M.reset()
    K.LAMPS.clear()
    rnd = np.random.default_rng(7)
    B.camera(L.CAM, (90.0 + L.CAM_PITCH_UP, 0, 0), lens=L.CAM_LENS, clip_end=3000)
    B.render_settings(res, engine="CYCLES", samples=int(envf("CV_SAMPLES", "80")), exposure=envf("CV_EXPOSURE", "0.0"),
                      look=os.environ.get("CV_LOOK", "AgX - High Contrast"), motion_blur=True)
    c = bpy.context.scene.cycles
    c.sample_clamp_indirect = envf("CV_CLAMP", "6.0")
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transmission_bounces, c.transparent_max_bounces = 6, 2, 2, 4, 8
    c.caustics_reflective = c.caustics_refractive = False
    c.adaptive_threshold = envf("CV_ADAPT", "0.02")
    world()
    compositor()
    if "ground" in PARTS:
        ground()
    if "tent" in PARTS:
        import tent
        tent.build(rnd)
        lights()
    if "props" in PARTS:
        import props
        props.build(rnd)
    if "rides" in PARTS:
        import rides
        rides.build(rnd)
    if "people" in PARTS:
        if os.environ.get("CV_PEOPLE", "performers") == "placeholders":
            import props
            props.placeholders()                      # the plain mannequins (no add-on or clips needed)
        else:
            import performers
            performers.build()
    print(f"carnival: {len(bpy.data.objects)} objects, {len(K.LAMPS)} lamps, "
          f"{sum(len(m.polygons) for m in bpy.data.meshes)} faces")


if __name__ == "__main__":
    B.main(build)
