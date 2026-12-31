"""Aqua backdrop in Blender: the underwater scene, built entirely from code (no downloaded models).

    blender -b --factory-startup --python scene.py -- <scene.blend> [--res 1280x720]     build + save the scene
    then render it:  python render.py still <frame> <out.png>   /   python render.py anim <out_dir>

Seamless loop: everything that moves is driven by the frame through whole-number cycles per loop (N frames), using
Blender's simple driver expressions (sin/cos of 2*pi*frame/N*k) and geometry-node maths, so frame N == frame 0.
"""
import math
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

N = 1800                     # frames per loop (60 s at 30 fps); every cycle is a whole number per loop
FPS = 30
TAU = 2 * math.pi


# ------------------------------------------------------------------ helpers
def node_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree


def link(nt, a, b):
    nt.links.new(a, b)


def theta_driver(socket_owner, path, expr, index=-1):
    """drive a property from the loop phase. In expr, t = 2*pi*frame/N (whole-number multiples keep the loop)."""
    fc = socket_owner.driver_add(path, index) if index >= 0 else socket_owner.driver_add(path)
    d = fc.driver
    d.type = "SCRIPTED"
    d.expression = expr.replace("t", f"(2*pi*frame/{N})")
    return fc


def set_inputs(mod, **values):
    """set a geometry-nodes modifier's inputs by socket name (Blender 5: modifier.properties.inputs[socket id])"""
    ids = {it.name: it.identifier for it in mod.node_group.interface.items_tree if getattr(it, "in_out", "") == "INPUT"}
    for name, value in values.items():
        slot = mod.properties.inputs[ids[name]]
        if hasattr(slot, "keys") and "value" in slot.keys():       # Blender 5.3: each input is a group {value, type, ...}
            slot["value"] = value                                  # (assigning the input itself is silently ignored)
        else:
            mod.properties.inputs[ids[name]] = value
        got = mod.properties.inputs[ids[name]]
        got = got["value"] if hasattr(got, "keys") and "value" in got.keys() else got
        if abs(float(got) - float(value)) > 1e-6:
            raise RuntimeError(f"{mod.name}: input {name} did not take the value {value} (it is {got})")


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.use_scripts_auto_execute = True     # drivers use floor() for the wrap


# ------------------------------------------------------------------ caustics (shared node group)
def caustic_group():
    """CausticLight: a moving web of light, strongest on upward-facing surfaces and fading with depth.
    Seamless: the pattern's two layers drift round circles a whole number of times per loop."""
    g = bpy.data.node_groups.new("CausticLight", "ShaderNodeTree")
    g.interface.new_socket("Strength", in_out="INPUT", socket_type="NodeSocketFloat")
    g.interface.new_socket("Light", in_out="OUTPUT", socket_type="NodeSocketFloat")
    n = g.nodes
    gi, go = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
    geo = n.new("ShaderNodeNewGeometry")
    total = None
    for i, (scale, radius, k, ph) in enumerate(((2.2, 0.22, 1, 0.0), (3.1, 0.18, 2, 1.7))):    # slow, gentle drift
        off = n.new("ShaderNodeCombineXYZ")
        theta_driver(off.inputs[0], "default_value", f"{radius}*cos({k}*t+{ph})")
        theta_driver(off.inputs[1], "default_value", f"{radius}*sin({k}*t+{ph})")
        add = n.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        link(g, geo.outputs["Position"], add.inputs[0])
        link(g, off.outputs[0], add.inputs[1])
        wob = n.new("ShaderNodeTexNoise")                              # bend the cell edges into soft curves
        wob.inputs["Scale"].default_value = scale * 0.8
        wob.inputs["Detail"].default_value = 1
        lerpv = n.new("ShaderNodeMix")
        lerpv.data_type = "VECTOR"
        lerpv.inputs["Factor"].default_value = 0.35
        link(g, add.outputs[0], lerpv.inputs[4])
        link(g, wob.outputs["Color"], lerpv.inputs[5])
        link(g, add.outputs[0], wob.inputs["Vector"])
        vor = n.new("ShaderNodeTexVoronoi")
        vor.feature = "DISTANCE_TO_EDGE"
        vor.inputs["Scale"].default_value = scale
        link(g, lerpv.outputs[1], vor.inputs["Vector"])
        ramp = n.new("ShaderNodeMapRange")
        ramp.inputs["From Min"].default_value = 0.0
        ramp.inputs["From Max"].default_value = 0.035
        ramp.inputs["To Min"].default_value = 1.0
        ramp.inputs["To Max"].default_value = 0.0
        link(g, vor.outputs["Distance"], ramp.inputs["Value"])
        if total is None:
            total = ramp.outputs[0]
        else:
            mul = n.new("ShaderNodeMath")
            mul.operation = "MAXIMUM"
            link(g, total, mul.inputs[0])
            link(g, ramp.outputs[0], mul.inputs[1])
            total = mul.outputs[0]
    up = n.new("ShaderNodeSeparateXYZ")
    link(g, geo.outputs["Normal"], up.inputs[0])
    upc = n.new("ShaderNodeMath")
    upc.operation = "MAXIMUM"
    upc.inputs[1].default_value = 0.0
    link(g, up.outputs["Z"], upc.inputs[0])
    m1 = n.new("ShaderNodeMath")
    m1.operation = "MULTIPLY"
    link(g, total, m1.inputs[0])
    link(g, upc.outputs[0], m1.inputs[1])
    m2 = n.new("ShaderNodeMath")
    m2.operation = "MULTIPLY"
    link(g, m1.outputs[0], m2.inputs[0])
    link(g, gi.outputs["Strength"], m2.inputs[1])
    link(g, m2.outputs[0], go.inputs["Light"])
    return g


def lit_material(name, base, rough=0.6, sss=0.0, caustic=1.0, bump=None, spec=0.4):
    """Principled surface + caustic light added as a faint emission of the same colour."""
    m, nt = node_mat(name)
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*base, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Specular IOR Level"].default_value = spec
    if sss:
        b.inputs["Subsurface Weight"].default_value = sss
        b.inputs["Subsurface Radius"].default_value = (0.4, 0.2, 0.15)
    if caustic:
        cg = nt.nodes.new("ShaderNodeGroup")
        cg.node_tree = bpy.data.node_groups["CausticLight"]
        cg.inputs["Strength"].default_value = caustic
        tint = nt.nodes.new("ShaderNodeMix")
        tint.data_type = "RGBA"
        tint.blend_type = "MULTIPLY"
        tint.inputs["Factor"].default_value = 1.0
        tint.inputs[6].default_value = (*base, 1)
        tint.inputs[7].default_value = (0.75, 0.95, 1.0, 1)
        link(nt, tint.outputs[2], b.inputs["Emission Color"])
        link(nt, cg.outputs["Light"], b.inputs["Emission Strength"])
    if bump:
        tex = nt.nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = bump[0]
        tex.inputs["Detail"].default_value = 8
        bn = nt.nodes.new("ShaderNodeBump")
        bn.inputs["Strength"].default_value = bump[1]
        link(nt, tex.outputs["Fac"], bn.inputs["Height"])
        link(nt, bn.outputs["Normal"], b.inputs["Normal"])
    return m


# ------------------------------------------------------------------ environment
def environment():
    scene = bpy.context.scene
    world = bpy.data.worlds.new("Ocean")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.004, 0.03, 0.06, 1)          # deep water beyond the volume
    bg.inputs["Strength"].default_value = 1.0

    # sun from the surface, slightly from the left
    bpy.ops.object.light_add(type="SUN", location=(0, 0, 30))
    sun = bpy.context.object
    sun.name = "Sun"
    sun.rotation_euler = (math.radians(14), math.radians(-10), 0)
    sun.data.energy = 4.5
    sun.data.color = (0.75, 0.92, 1.0)
    sun.data.angle = math.radians(3)

    # light scattered by the water itself: a broad, dim blue fill from the camera side and from below-front,
    # so creatures' sides aren't black silhouettes
    for loc, rot, energy, size in (((0, -14, 4), (math.radians(80), 0, 0), 900, 30),
                                   ((0, -6, -3), (math.radians(150), 0, 0), 300, 30)):
        bpy.ops.object.light_add(type="AREA", location=loc, rotation=rot)
        fill = bpy.context.object
        fill.name = "WaterFill"
        fill.data.energy = energy
        fill.data.size = size
        fill.data.color = (0.35, 0.65, 0.85)
        fill.data.use_shadow = False

    # water: a bounded scattering + absorbing volume (darker and bluer with distance)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 18, 8))
    water = bpy.context.object
    water.name = "Water"
    water.scale = (90, 80, 20)
    m, nt = node_mat("WaterVolume")
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    v = nt.nodes.new("ShaderNodeVolumePrincipled")
    v.inputs["Color"].default_value = (0.08, 0.45, 0.7, 1)
    v.inputs["Density"].default_value = 0.06
    v.inputs["Anisotropy"].default_value = 0.7                         # forward scattering: visible light shafts
    v.inputs["Absorption Color"].default_value = (0.25, 0.62, 0.8, 1)
    link(nt, v.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
    water.data.materials.append(m)

    # the water surface: casts dappled shadows (so the volume shows light shafts) and drifts in a loop
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 18, 17.5))
    surf = bpy.context.object
    surf.name = "SurfaceShadow"
    surf.scale = (90, 80, 1)
    m, nt = node_mat("SurfaceDapple")
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0, 0, 0, 1)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    add = nt.nodes.new("ShaderNodeVectorMath")
    add.operation = "ADD"
    off = nt.nodes.new("ShaderNodeCombineXYZ")
    theta_driver(off.inputs[0], "default_value", "0.02*cos(t)")        # object space x90: ~1.8 m circle per loop
    theta_driver(off.inputs[1], "default_value", "0.02*sin(t)")
    link(nt, tc.outputs["Object"], add.inputs[0])
    link(nt, off.outputs[0], add.inputs[1])
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 9
    noise.inputs["Detail"].default_value = 3
    link(nt, add.outputs[0], noise.inputs["Vector"])
    thr = nt.nodes.new("ShaderNodeMapRange")
    thr.inputs["From Min"].default_value = 0.5
    thr.inputs["From Max"].default_value = 0.56
    link(nt, noise.outputs["Fac"], thr.inputs["Value"])
    link(nt, thr.outputs[0], b.inputs["Alpha"])
    m.surface_render_method = "DITHERED"
    surf.data.materials.append(m)
    surf.visible_camera = False                                         # only its shadow matters

    # seabed: gently rolling sand, darker away from the light
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=160, y_subdivisions=120, size=1, location=(0, 18, 0))
    bed = bpy.context.object
    bed.name = "Seabed"
    bed.scale = (90, 80, 1)
    tex = bpy.data.textures.new("dunes", "CLOUDS")
    tex.noise_scale = 0.12
    disp = bed.modifiers.new("dunes", "DISPLACE")
    disp.texture = tex
    disp.strength = 0.6
    bed.data.materials.append(lit_material("Sand", (0.24, 0.22, 0.17), rough=0.95, caustic=0.55, bump=(40, 0.45)))
    bpy.ops.object.shade_smooth()
    light_shafts()


def light_shafts():
    """God rays: soft beams of light slanting down from the surface. Each is a tilted cylinder of glowing volume,
    brightest near the surface and at its core, fading out downwards and towards its edges; each slowly brightens and
    dims on whole-number cycles per loop, so the loop still joins."""
    import bmesh
    m, nt = node_mat("ShaftVolume")
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    link(nt, tc.outputs["Object"], sep.inputs[0])
    # radial falloff: distance from the beam's axis (object x, y; radius 1)
    rad = nt.nodes.new("ShaderNodeVectorMath")
    rad.operation = "LENGTH"
    xy = nt.nodes.new("ShaderNodeCombineXYZ")
    link(nt, sep.outputs["X"], xy.inputs[0])
    link(nt, sep.outputs["Y"], xy.inputs[1])
    link(nt, xy.outputs[0], rad.inputs[0])
    edge = nt.nodes.new("ShaderNodeMapRange")
    edge.inputs["From Min"].default_value = 0.15
    edge.inputs["From Max"].default_value = 1.0
    edge.inputs["To Min"].default_value = 1.0
    edge.inputs["To Max"].default_value = 0.0
    link(nt, rad.outputs["Value"], edge.inputs["Value"])
    # vertical falloff: object z runs 0 (top, at the surface) .. -1 (bottom)
    depth = nt.nodes.new("ShaderNodeMapRange")
    depth.inputs["From Min"].default_value = -1.0
    depth.inputs["From Max"].default_value = 0.0
    depth.inputs["To Min"].default_value = 0.0
    depth.inputs["To Max"].default_value = 1.0
    link(nt, sep.outputs["Z"], depth.inputs["Value"])
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.inputs[1].default_value = 1.6
    link(nt, depth.outputs[0], pw.inputs[0])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    link(nt, edge.outputs[0], mul.inputs[0])
    link(nt, pw.outputs[0], mul.inputs[1])
    sq = nt.nodes.new("ShaderNodeMath")                        # soften the core into a smooth hump
    sq.operation = "POWER"
    sq.inputs[1].default_value = 1.5
    link(nt, mul.outputs[0], sq.inputs[0])
    obj = nt.nodes.new("ShaderNodeObjectInfo")                 # per-beam brightness (driven object colour alpha)
    sepc = nt.nodes.new("ShaderNodeSeparateColor")
    link(nt, obj.outputs["Color"], sepc.inputs[0])
    mul2 = nt.nodes.new("ShaderNodeMath")
    mul2.operation = "MULTIPLY"
    link(nt, sq.outputs[0], mul2.inputs[0])
    link(nt, sepc.outputs["Red"], mul2.inputs[1])
    v = nt.nodes.new("ShaderNodeVolumePrincipled")
    v.inputs["Density"].default_value = 0.0
    v.inputs["Emission Color"].default_value = (0.55, 0.85, 1.0, 1)
    link(nt, mul2.outputs[0], v.inputs["Emission Strength"])
    link(nt, v.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
    # beams: x, y, radius, brightness, cycles per loop, phase
    for i, (x, y, r, k, cyc, ph) in enumerate(((-9.0, 9.0, 1.4, 0.22, 1, 0.0), (-3.5, 14.0, 2.2, 0.18, 2, 1.3),
                                               (1.5, 6.0, 1.0, 0.2, 1, 2.6), (5.5, 11.0, 1.8, 0.2, 2, 4.0),
                                               (11.0, 16.0, 2.6, 0.16, 1, 5.1), (-14.0, 18.0, 2.8, 0.15, 2, 0.7),
                                               (8.0, 4.0, 0.8, 0.16, 3, 3.3))):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=1.0, radius2=1.0, depth=1.0)
        for vert in bm.verts:
            vert.co.z -= 0.5                                   # top at z=0, bottom at z=-1
        me = bpy.data.meshes.new(f"Shaft{i}")
        bm.to_mesh(me)
        bm.free()
        o = bpy.data.objects.new(f"Shaft{i}", me)
        bpy.context.collection.objects.link(o)
        o.data.materials.append(m)
        o.location = (x, y, 17.5)
        o.scale = (r, r, 19.0)
        o.rotation_euler = (math.radians(-12), math.radians(8), 0)    # slanting with the sun
        o.color = (k, 0, 0, 1)
        theta_driver(o, "color", f"{k}*(0.55 + 0.45*sin({cyc}*t + {ph}))", 0)
        o.visible_shadow = False


def camera():
    bpy.ops.object.camera_add(location=(0, -9.5, 1.3), rotation=(math.radians(97), 0, 0))
    cam = bpy.context.object
    cam.data.lens = 28
    cam.data.clip_end = 400
    if os.environ.get("AQUA_CAM"):                                       # close-up tests: x,y,z,pitch_deg,lens
        x, y, z, pitch, lens = (float(v) for v in os.environ["AQUA_CAM"].split(","))
        cam.location = (x, y, z)
        cam.rotation_euler = (math.radians(pitch), 0, 0)
        cam.data.lens = lens
    bpy.context.scene.camera = cam
    return cam


def render_settings(res):
    s = bpy.context.scene
    s.render.engine = "BLENDER_EEVEE"
    s.render.resolution_x, s.render.resolution_y = res
    s.render.fps = FPS
    s.frame_start, s.frame_end = 0, N - 1
    ee = s.eevee
    for attr, val in (("use_volume_custom_range", True), ("volumetric_start", 0.5), ("volumetric_end", 120.0),
                      ("volumetric_tile_size", "4"), ("volumetric_samples", 96), ("volumetric_shadow_samples", 32),
                      ("use_volumetric_shadows", True), ("taa_render_samples", 64), ("use_shadows", True),
                      ("use_raytracing", True)):
        if hasattr(ee, attr):
            try:
                setattr(ee, attr, val)
            except Exception:  # noqa: BLE001
                pass
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - Medium High Contrast"
    s.view_settings.exposure = -0.4
    s.render.image_settings.file_format = "PNG"


def build(res):
    """Order matters: every step that uses Blender operators (environment, camera, reef, turtle, manta, jellyfish)
    runs before the geometry-nodes fish are added - after those exist, an operator hangs Blender 5.3 in background."""
    clear()
    caustic_group()
    environment()
    camera()
    render_settings(res)
    import reef                                                         # noqa: E402  (sibling module)
    if os.environ.get("AQUA_NO_REEF") == "1":                           # quick creature tests
        reef.R.seed(4)
    else:
        reef.build()
    if os.environ.get("AQUA_NO_CREATURES") != "1":
        import creatures                                                # noqa: E402
        creatures.build()


if __name__ == "__main__":
    # Build the scene and SAVE it; render with a second command (render.py). Rendering from inside this script would
    # deadlock: the path drivers use Python (floor) and the render thread waits on the script's Python lock.
    import faulthandler
    faulthandler.dump_traceback_later(float(os.environ.get("AQUA_WATCHDOG", "1800")), exit=True)   # report a hang
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    res = (1280, 720)
    if "--res" in argv:
        w, h = argv[argv.index("--res") + 1].split("x")
        res = (int(w), int(h))
    build(res)
    bpy.ops.wm.save_as_mainfile(filepath=argv[0] if argv else os.path.join(HERE, "aqua_scene.blend"))
