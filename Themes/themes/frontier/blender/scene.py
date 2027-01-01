"""Frontier backdrop in Blender: a space station in orbit, the Earth turning behind it, debris drifting past.

    python engine/blender/run.py frontier build [--res 1280x720]    build + save the scene
    python engine/blender/run.py frontier still 0 out.png           one frame;  ... check / preview / anim / encode

Rendered with Cycles (path traced) for real sunlight, hard shadows, metal and the atmosphere's glow.

Seamless loop (N frames, from BACKDROP_FRAMES in theme.jsonc): the Earth and its clouds turn EARTH_TURNS whole times,
debris crosses a whole number of times, every blink/sway is a whole number of cycles, so frame N == frame 0.
Earth maps: NASA Blue Marble NG (day, relief + bathymetry) and Black Marble 2016 (city lights), public domain
(shared/assets/frontier/nasa, see shared/assets/ASSETS.md). Clouds are procedural.

Test switches (environment):  FRONTIER_PARTS=earth,station,debris   BACKDROP_CAM=x,y,z,pitch,lens
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [HERE, os.path.join(LIB, "engine", "blender")]

import bpy  # noqa: E402
from mathutils import Euler, Vector  # noqa: E402

import bltools as B  # noqa: E402

NASA = os.path.join(LIB, "shared", "assets", "frontier", "nasa")
DAY = os.path.join(NASA, "world.topo.bathy.200412.3x21600x10800.jpg")
NIGHT = os.path.join(NASA, "BlackMarble_2016_3km.jpg")

EARTH_R = 600.0
EARTH_C = Vector((-230.0, 1300.0, -700.0))     # lower left, behind everything: the limb arcs across the lower frame
EARTH_TILT = (math.radians(-23.4), math.radians(8), 0)
EARTH_TURNS = int(os.environ.get("FRONTIER_EARTH_TURNS", "1"))    # whole turns per loop (loop length sets the speed)
SUN_TOWARD = Vector((0.72, -0.42, 0.55)).normalized()   # sun to the upper right, a little in front of the camera:
SUN_ROT = SUN_TOWARD.to_track_quat("Z", "Y").to_euler()  # lights the station's face, half-lit Earth with a night side
PARTS = set(os.environ.get("FRONTIER_PARTS", "earth,station,debris").split(","))


def sun_dir():
    """unit vector pointing TOWARDS the sun (a sun lamp shines along its local -Z)"""
    return SUN_TOWARD


def node(nt, kind, **inputs):
    n = nt.nodes.new(kind)
    for k, v in inputs.items():
        n.inputs[k].default_value = v
    return n


def mix_rgb(nt, fac, a, b):
    """ShaderNodeMix in colour mode: returns the node (output 2 is the colour)"""
    m = nt.nodes.new("ShaderNodeMix")
    m.data_type = "RGBA"
    for sock, val in ((0, fac), (6, a), (7, b)):
        if isinstance(val, bpy.types.NodeSocket):
            nt.links.new(val, m.inputs[sock])
        else:
            m.inputs[sock].default_value = val
    return m


def sun_facing(nt, lo=-0.12, hi=0.25):
    """0 on the night side -> 1 in daylight, from the world normal and the sun direction (soft terminator)"""
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = sun_dir()
    nt.links.new(geo.outputs["Normal"], dot.inputs[0])
    mr = node(nt, "ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = lo, hi
    mr.interpolation_type = "SMOOTHSTEP"
    nt.links.new(dot.outputs["Value"], mr.inputs["Value"])
    return mr.outputs["Result"]


# ------------------------------------------------------------------ world: stars and a faint Milky Way
def world():
    w = bpy.data.worlds.new("Space")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    # stars (16 Dec 2026, replacing a few big dots): three layers of sub-pixel points (one star per Voronoi cell, a
    # tiny core at its centre) - dense and faint, fewer and brighter, rare and bright - each star a random brightness
    # on a steep curve (many faint, few bright) and a slight colour from blue-white to warm yellow-orange
    stars = None
    for scale, size, gain, steep, seed in ((2600.0, 0.16, 2.5, 5.0, 0.0), (1100.0, 0.10, 9.0, 4.0, 3.7),
                                           (420.0, 0.045, 40.0, 3.0, 7.1)):
        vor = node(nt, "ShaderNodeTexVoronoi", Scale=scale, Randomness=1.0)
        vor.feature = "F1"
        off = nt.nodes.new("ShaderNodeVectorMath")
        off.operation = "ADD"
        off.inputs[1].default_value = (seed, seed * 0.7, seed * 1.3)
        nt.links.new(tc.outputs["Generated"], off.inputs[0])
        nt.links.new(off.outputs[0], vor.inputs["Vector"])
        mr = node(nt, "ShaderNodeMapRange")
        mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = size, 0.0
        nt.links.new(vor.outputs["Distance"], mr.inputs["Value"])
        core = node(nt, "ShaderNodeMath")
        core.operation = "POWER"
        core.inputs[1].default_value = 2.0
        nt.links.new(mr.outputs["Result"], core.inputs[0])
        rnd = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(vor.outputs["Color"], rnd.inputs["Color"])
        lum = node(nt, "ShaderNodeMath")
        lum.operation = "POWER"
        lum.inputs[1].default_value = steep
        nt.links.new(rnd.outputs["Red"], lum.inputs[0])
        bright = node(nt, "ShaderNodeMath")
        bright.operation = "MULTIPLY"
        bright.inputs[1].default_value = gain
        nt.links.new(lum.outputs[0], bright.inputs[0])
        v = node(nt, "ShaderNodeMath")
        v.operation = "MULTIPLY"
        nt.links.new(core.outputs[0], v.inputs[0])
        nt.links.new(bright.outputs[0], v.inputs[1])
        ramp = nt.nodes.new("ShaderNodeValToRGB")                       # star colour from the cell's 2nd random
        el = ramp.color_ramp.elements
        el[0].position, el[0].color = 0.0, (0.62, 0.74, 1.0, 1)
        el[1].position, el[1].color = 1.0, (1.0, 0.72, 0.45, 1)
        mid = el.new(0.45)
        mid.color = (1.0, 0.97, 0.92, 1)
        nt.links.new(rnd.outputs["Green"], ramp.inputs["Fac"])
        col = nt.nodes.new("ShaderNodeVectorMath")
        col.operation = "SCALE"
        nt.links.new(ramp.outputs["Color"], col.inputs[0])
        nt.links.new(v.outputs[0], col.inputs["Scale"])
        if stars is None:
            stars = col.outputs[0]
        else:
            add = nt.nodes.new("ShaderNodeVectorMath")
            add.operation = "ADD"
            nt.links.new(stars, add.inputs[0])
            nt.links.new(col.outputs[0], add.inputs[1])
            stars = add.outputs[0]
    # Milky Way: a faint, mottled band across the sky
    band_dot = nt.nodes.new("ShaderNodeVectorMath")
    band_dot.operation = "DOT_PRODUCT"
    band_dot.inputs[1].default_value = Vector((0.35, -0.2, 0.92)).normalized()
    nt.links.new(tc.outputs["Generated"], band_dot.inputs[0])
    ab = node(nt, "ShaderNodeMath")
    ab.operation = "ABSOLUTE"
    nt.links.new(band_dot.outputs["Value"], ab.inputs[0])
    mr = node(nt, "ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.28, 0.0
    mr.interpolation_type = "SMOOTHSTEP"
    nt.links.new(ab.outputs[0], mr.inputs["Value"])
    nz = node(nt, "ShaderNodeTexNoise", Scale=6.0, Detail=10.0, Roughness=0.62)
    nt.links.new(tc.outputs["Generated"], nz.inputs["Vector"])
    mw = node(nt, "ShaderNodeMath")
    mw.operation = "MULTIPLY"
    nt.links.new(mr.outputs["Result"], mw.inputs[0])
    nt.links.new(nz.outputs["Fac"], mw.inputs[1])
    mw2 = node(nt, "ShaderNodeMath")
    mw2.operation = "MULTIPLY"
    mw2.inputs[1].default_value = 0.018
    nt.links.new(mw.outputs[0], mw2.inputs[0])
    mwc = nt.nodes.new("ShaderNodeVectorMath")                            # the Milky Way, faint blue-white
    mwc.operation = "SCALE"
    mwc.inputs[0].default_value = (0.92, 0.95, 1.0)
    nt.links.new(mw2.outputs[0], mwc.inputs["Scale"])
    total = nt.nodes.new("ShaderNodeVectorMath")
    total.operation = "ADD"
    nt.links.new(stars, total.inputs[0])
    nt.links.new(mwc.outputs[0], total.inputs[1])
    nt.links.new(total.outputs[0], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = float(os.environ.get("FRONTIER_STARS", "1.0"))
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    return w


# ------------------------------------------------------------------ the Earth
def earth_material():
    m, nt = B.node_mat("Earth")
    p = nt.nodes["Principled BSDF"]
    day = B.image_texture(nt, DAY)
    night = B.image_texture(nt, NIGHT)
    for img in (day, night):
        img.interpolation = "Cubic"
    nt.links.new(day.outputs["Color"], p.inputs["Base Color"])
    # oceans: dark and blue-dominant in the day map -> glossy (sun glint); land rough
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(day.outputs["Color"], sep.inputs["Color"])
    sub = node(nt, "ShaderNodeMath")
    sub.operation = "SUBTRACT"
    nt.links.new(sep.outputs["Blue"], sub.inputs[0])
    nt.links.new(sep.outputs["Red"], sub.inputs[1])
    ocean = node(nt, "ShaderNodeMapRange")
    ocean.inputs["From Min"].default_value, ocean.inputs["From Max"].default_value = 0.02, 0.10
    ocean.inputs["To Min"].default_value, ocean.inputs["To Max"].default_value = 0.9, 0.55   # a soft glint, not a sheen
    nt.links.new(sub.outputs[0], ocean.inputs["Value"])
    nt.links.new(ocean.outputs["Result"], p.inputs["Roughness"])
    p.inputs["Specular IOR Level"].default_value = 0.3
    # relief: the day map's brightness as a gentle bump
    bump = node(nt, "ShaderNodeBump", Strength=0.12, Distance=0.02)
    nt.links.new(day.outputs["Color"], bump.inputs["Height"])
    land = node(nt, "ShaderNodeMapRange")                   # relief on land only: the sea-floor shading isn't a surface
    land.inputs["From Min"].default_value, land.inputs["From Max"].default_value = 0.02, 0.10
    land.inputs["To Min"].default_value, land.inputs["To Max"].default_value = 0.12, 0.0
    nt.links.new(sub.outputs[0], land.inputs["Value"])
    nt.links.new(land.outputs["Result"], bump.inputs["Strength"])
    nt.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    # city lights only on the night side, warm sodium tint
    dayf = sun_facing(nt, -0.08, 0.18)
    inv = node(nt, "ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(dayf, inv.inputs[1])
    tint = mix_rgb(nt, 1.0, (0, 0, 0, 1), (1.0, 0.78, 0.5, 1))
    mul = nt.nodes.new("ShaderNodeVectorMath")
    mul.operation = "MULTIPLY"
    nt.links.new(night.outputs["Color"], mul.inputs[0])
    nt.links.new(tint.outputs[2], mul.inputs[1])
    nt.links.new(mul.outputs["Vector"], p.inputs["Emission Color"])
    st = node(nt, "ShaderNodeMath")
    st.operation = "MULTIPLY"
    st.inputs[1].default_value = 2.2
    nt.links.new(inv.outputs[0], st.inputs[0])
    nt.links.new(st.outputs[0], p.inputs["Emission Strength"])
    return m


def cloud_material():
    m, nt = B.node_mat("Clouds")
    p = nt.nodes["Principled BSDF"]
    out = nt.nodes["Material Output"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    unit = nt.nodes.new("ShaderNodeVectorMath")             # object coords span +-600: bring them to the unit sphere,
    unit.operation = "SCALE"                                # or the noise makes thousands of sub-pixel "clouds" (grey grain)
    unit.inputs["Scale"].default_value = 1.0 / (EARTH_R * 1.006)
    nt.links.new(tc.outputs["Object"], unit.inputs[0])
    obj = unit.outputs["Vector"]
    warp = node(nt, "ShaderNodeTexNoise", Scale=2.0, Detail=4.0)
    nt.links.new(obj, warp.inputs["Vector"])
    vadd = nt.nodes.new("ShaderNodeVectorMath")
    vadd.operation = "MULTIPLY_ADD"
    vadd.inputs[1].default_value = (0.35, 0.35, 0.35)
    nt.links.new(warp.outputs["Color"], vadd.inputs[0])
    nt.links.new(obj, vadd.inputs[2])
    n = node(nt, "ShaderNodeTexNoise", Scale=5.0, Detail=12.0, Roughness=0.6, Lacunarity=2.1)
    nt.links.new(vadd.outputs["Vector"], n.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.5, 0.66   # distinct clouds with clear sky between (no thin haze)
    nt.links.new(n.outputs["Fac"], ramp.inputs["Fac"])
    p.inputs["Base Color"].default_value = (0.95, 0.96, 0.98, 1)
    p.inputs["Roughness"].default_value = 0.95
    nt.links.new(ramp.outputs["Color"], p.inputs["Alpha"])
    return m


ATMO_R = EARTH_R * 1.03            # the glow's shell (the glow itself fades out well inside it)


def atmosphere_material():
    """the atmosphere seen edge-on (16 Dec 2026, replacing a solid rim): a thin, soft blue limb. For each pixel of the
    shell, the ray's closest approach to the Earth's centre (b = shell radius x sin of the view angle) gives its
    height above the surface; outside the disc the glow fades with height (scale height ATMO_H), over the disc's
    edge a fainter haze fades inwards. Brighter on the sunlit side, gone on the night side. Front faces only."""
    m, nt = B.node_mat("Atmosphere")
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    out = nt.nodes["Material Output"]
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    nt.links.new(geo.outputs["Normal"], dot.inputs[0])
    nt.links.new(geo.outputs["Incoming"], dot.inputs[1])

    def math_(op, a, b=None):
        n = node(nt, "ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, bpy.types.NodeSocket):
                nt.links.new(v, n.inputs[i])
            else:
                n.inputs[i].default_value = v
        return n.outputs[0]
    c = math_("ABSOLUTE", dot.outputs["Value"])
    sin = math_("SQRT", math_("SUBTRACT", 1.0, math_("MULTIPLY", c, c)))
    h = math_("SUBTRACT", math_("MULTIPLY", sin, ATMO_R), EARTH_R)           # height of the ray's closest approach
    H = EARTH_R * float(os.environ.get("FRONTIER_ATMO_H", "0.0045"))
    below = math_("LESS_THAN", h, 0.0)                                      # 1 where the ray meets the disc
    outside = math_("MULTIPLY", math_("EXPONENT", math_("DIVIDE", math_("MAXIMUM", h, 0.0), -H)),
                    math_("SUBTRACT", 1.0, below))
    inside = math_("MULTIPLY", math_("EXPONENT", math_("DIVIDE", math_("MINIMUM", h, 0.0), 2.5 * H)),
                   math_("MULTIPLY", below, 0.45))
    prof = math_("ADD", outside, inside)      # brightest right on the limb, fading out into space and in over the disc
    dayf = sun_facing(nt, -0.25, 0.35)
    k = math_("MULTIPLY", math_("MULTIPLY", prof, dayf), float(os.environ.get("FRONTIER_ATMO", "3.2")))
    k = math_("MULTIPLY", k, math_("SUBTRACT", 1.0, geo.outputs["Backfacing"]))
    em = node(nt, "ShaderNodeEmission", Color=(0.36, 0.6, 1.0, 1))
    nt.links.new(k, em.inputs["Strength"])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(tr.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    return m


def earth():
    pivot = bpy.data.objects.new("EarthPivot", None)                  # tilted axis; the globe spins inside it
    bpy.context.scene.collection.objects.link(pivot)
    pivot.location = EARTH_C
    pivot.rotation_euler = EARTH_TILT
    parts = []
    for name, r, mat in (("Earth", EARTH_R, earth_material()), ("Clouds", EARTH_R * 1.006, cloud_material()),
                         ("Atmosphere", ATMO_R, atmosphere_material())):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=256, ring_count=128, radius=r, location=(0, 0, 0))
        o = bpy.context.object
        o.name = name
        bpy.ops.object.shade_smooth()
        o.data.materials.append(mat)
        o.parent = pivot
        o.visible_shadow = name == "Earth"
        parts.append(o)
    earth_o, clouds, atmo = parts
    B.theta_driver(earth_o, "rotation_euler", f"t*{EARTH_TURNS}", 2)      # whole turns per loop
    B.theta_driver(clouds, "rotation_euler", f"t*{EARTH_TURNS}", 2)
    clouds.visible_diffuse = False
    atmo.visible_diffuse = atmo.visible_glossy = False
    return earth_o


def lights():
    bpy.ops.object.light_add(type="SUN")
    sun = bpy.context.object
    sun.name = "Sun"
    sun.rotation_euler = SUN_ROT
    sun.data.energy = 5.5
    sun.data.angle = math.radians(0.53)
    sun.data.color = (1.0, 0.98, 0.95)
    # earthshine: faint blue fill from below so the station's shadow side isn't pure black
    bpy.ops.object.light_add(type="SUN")
    fill = bpy.context.object
    fill.name = "Earthshine"
    fill.rotation_euler = (math.radians(180 - 25), math.radians(10), 0)
    fill.data.energy = 0.6                                            # 16 Dec 2026: more earthshine, so the
    fill.data.color = (0.5, 0.68, 1.0)                                # station sits in the Earth's blue light
    fill.data.angle = math.radians(40)


def build(res):
    B.clear()
    world()
    lights()
    B.camera((0, 0, 0), (90, 0, 0), lens=35, clip_end=5000)
    B.render_settings(res, engine="CYCLES", samples=int(os.environ.get("FRONTIER_SAMPLES", "128")), exposure=0.0,
                      look="AgX - Medium High Contrast", motion_blur=True)
    bpy.context.scene.render.motion_blur_shutter = 0.5
    if "earth" in PARTS:
        earth()
    if "station" in PARTS:
        import station                                                  # noqa: E402  (sibling module)
        station.build()
    if "debris" in PARTS:
        import debris                                                   # noqa: E402
        debris.build()


if __name__ == "__main__":
    B.main(build)
