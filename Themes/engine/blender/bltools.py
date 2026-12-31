"""Shared helpers for every theme's Blender backdrop (imported INSIDE Blender by themes/<slug>/blender/scene.py).

A theme's scene.py looks like:

    import bltools as B                       # engine/blender is put on sys.path by run.py
    def build(res):
        B.clear()
        ... make the world, camera, models ...
        B.render_settings(res, engine="CYCLES")
    if __name__ == "__main__":
        B.main(build)                         # parses --res, watchdog, saves the .blend

Lessons from Aqua (Blender 5.3), kept here so every theme gets them:
  * Seamless loop: everything that moves is driven by t = 2*pi*frame/N with WHOLE-number cycles per loop, so frame
    N == frame 0. Use theta_driver(); loop() wraps a linear crossing (floor) for things that pass across the view.
  * Build and SAVE the scene here; render from the command line (run.py). Rendering inside the build script
    deadlocks once drivers use Python (floor).
  * Geometry-nodes modifier inputs: modifier.properties.inputs[socket id] (set_inputs). Never point a GN modifier's
    OBJECT input at an object - it hangs every later bpy operator; set the object on an Object Info node instead,
    and add GN-instanced things last.
  * A world volume renders black; use a bounded volume object, and EEVEE needs use_volume_custom_range.
  * Turn shadows off on big thin movers (schools, rays) - they leave dark blots on the ground.
"""
import math
import os
import sys

import bpy

N = int(os.environ.get("BACKDROP_FRAMES", "1200"))       # frames per loop: 40 s at 30 fps
FPS = 30
TAU = 2 * math.pi


# ------------------------------------------------------------------ scene basics
def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.use_scripts_auto_execute = True     # drivers may use floor() for wraps


def node_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree


def link(nt, a, b):
    nt.links.new(a, b)


def theta_driver(owner, path, expr, index=-1):
    """Drive a property from the loop phase. In expr, t = 2*pi*frame/N; keep multiples of t whole for a clean loop."""
    fc = owner.driver_add(path, index) if index >= 0 else owner.driver_add(path)
    fc.driver.type = "SCRIPTED"
    fc.driver.expression = expr.replace("t", f"(2*pi*frame/{N})")
    return fc


def loop(k=1, phase=0.0):
    """Expression text for a 0..1 ramp that wraps k times per loop (for things crossing the view and coming back)."""
    return f"((frame/{N}*{k}+{phase}) - floor(frame/{N}*{k}+{phase}))"


def set_inputs(mod, **values):
    """Set a geometry-nodes modifier's inputs by socket name (Blender 5: modifier.properties.inputs[socket id])."""
    ids = {it.name: it.identifier for it in mod.node_group.interface.items_tree if getattr(it, "in_out", "") == "INPUT"}
    for name, value in values.items():
        mod.properties.inputs[ids[name]] = value


def camera(location, rotation_deg, lens=35, clip_end=1000, env="BACKDROP_CAM"):
    """Add the scene camera. env 'x,y,z,pitch,lens' overrides it for close-up tests."""
    bpy.ops.object.camera_add(location=location, rotation=tuple(math.radians(a) for a in rotation_deg))
    cam = bpy.context.object
    cam.data.lens = lens
    cam.data.clip_end = clip_end
    if os.environ.get(env):
        x, y, z, pitch, lens = (float(v) for v in os.environ[env].split(","))
        cam.location = (x, y, z)
        cam.rotation_euler = (math.radians(pitch), 0, cam.rotation_euler[2])
        cam.data.lens = lens
    bpy.context.scene.camera = cam
    return cam


def image_texture(nt, path, colorspace="sRGB"):
    """An Image Texture node for a file under shared/assets or the theme folder (Non-Color for normal/rough maps)."""
    n = nt.nodes.new("ShaderNodeTexImage")
    n.image = bpy.data.images.load(path, check_existing=True)
    n.image.colorspace_settings.name = colorspace
    return n


def hdri_world(path, strength=1.0, rotation_deg=0.0):
    """Light the world with an HDRI (realistic sky/space light)."""
    w = bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    coord, mapping = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeMapping")
    env, bg, out = nt.nodes.new("ShaderNodeTexEnvironment"), nt.nodes.new("ShaderNodeBackground"), nt.nodes.new("ShaderNodeOutputWorld")
    env.image = bpy.data.images.load(path, check_existing=True)
    mapping.inputs["Rotation"].default_value[2] = math.radians(rotation_deg)
    bg.inputs["Strength"].default_value = strength
    link(nt, coord.outputs["Generated"], mapping.inputs["Vector"])
    link(nt, mapping.outputs["Vector"], env.inputs["Vector"])
    link(nt, env.outputs["Color"], bg.inputs["Color"])
    link(nt, bg.outputs["Background"], out.inputs["Surface"])
    return w


# ------------------------------------------------------------------ render quality
def use_gpu():
    """Cycles on the GPU: OptiX on RTX cards, else CUDA, else CPU."""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            gpus = [d for d in prefs.devices if d.type == kind]
            if gpus:
                for d in prefs.devices:
                    d.use = d.type == kind
                bpy.context.scene.cycles.device = "GPU"
                return kind
        except Exception:  # noqa: BLE001
            continue
    return "CPU"


def render_settings(res, engine="EEVEE", samples=None, exposure=0.0, look="AgX - Medium High Contrast", motion_blur=True):
    """engine: 'EEVEE' (fast, about 8 s a frame at 1440p) or 'CYCLES' (path traced, realistic light; slower).
    Cycles uses the GPU and the OptiX denoiser, so a modest sample count still looks clean."""
    s = bpy.context.scene
    s.render.resolution_x, s.render.resolution_y = res
    s.render.resolution_percentage = 100
    s.render.fps = FPS
    s.frame_start, s.frame_end = 0, N - 1
    s.render.use_motion_blur = motion_blur
    if engine == "CYCLES":
        s.render.engine = "CYCLES"
        dev = use_gpu()
        c = s.cycles
        c.samples = samples or 256
        c.use_adaptive_sampling = True
        c.adaptive_threshold = 0.01
        c.use_denoising = True
        try:
            c.denoiser = "OPTIX" if dev == "OPTIX" else "OPENIMAGEDENOISE"
        except Exception:  # noqa: BLE001
            pass
        c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transmission_bounces = 12, 4, 4, 8
        c.use_animated_seed = False            # a fixed noise pattern: no shimmer frame to frame
        print(f"Cycles on {dev}, {c.samples} samples (adaptive, denoised)")
    else:
        s.render.engine = "BLENDER_EEVEE"
        ee = s.eevee
        for attr, val in (("use_volume_custom_range", True), ("volumetric_start", 0.5), ("volumetric_end", 200.0),
                          ("volumetric_tile_size", "4"), ("volumetric_samples", 96), ("volumetric_shadow_samples", 32),
                          ("use_volumetric_shadows", True), ("taa_render_samples", samples or 64), ("use_shadows", True),
                          ("use_raytracing", True)):
            if hasattr(ee, attr):
                try:
                    setattr(ee, attr, val)
                except Exception:  # noqa: BLE001
                    pass
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = look
    s.view_settings.exposure = exposure
    s.render.image_settings.file_format = "PNG"


# ------------------------------------------------------------------ entry point for scene.py# ------------------------------------------------------------------ drivers -> keyframes (used by the Glacial and Nightmare scenes)
def bake_self_drivers(step=0.25):
    """Drivers that read the object's own clock property (Glacial's chunks and mist, Nightmare's creature eyes) were
    sometimes evaluated before the clock, using its old value, so for one frame a Glacial chunk shrank to nothing
    (the flicker reported 14 Dec 2026). Objects whose drivers use only the frame are baked as well. Here the same expressions are worked out in
    Python for every quarter frame and stored as keyframes, so there is no evaluation order left to get wrong."""
    from bpy_extras import anim_utils
    env0 = {"floor": math.floor, "exp": math.exp, "sin": math.sin, "cos": math.cos, "min": min, "max": max,
            "abs": abs, "pi": math.pi, "sqrt": math.sqrt}
    frames = [i * step for i in range(int(N / step) + 1)]
    for o in bpy.data.objects:
        ad = o.animation_data
        if not ad or not ad.drivers:
            continue
        drv = list(ad.drivers)
        clocks = [d for d in drv if not d.driver.variables]                 # the clock: depends on frame only
        rest = [d for d in drv if d.driver.variables]
        if not clocks or any(v.type != "SINGLE_PROP" or v.targets[0].id != o for d in rest for v in d.driver.variables):
            continue
        chans = [(d.data_path, d.array_index, d.driver.expression) for d in drv]
        clock_defs = [(d.data_path[2:-2], d.driver.expression) for d in clocks]
        vals = {c: [] for c in range(len(chans))}
        for f in frames:
            env = dict(env0, frame=f)
            for name, ex in clock_defs:
                env[name] = eval(ex, {"__builtins__": {}}, env)
            for c, (_, _, ex) in enumerate(chans):
                vals[c].append(float(eval(ex, {"__builtins__": {}}, env)))
        for d in drv:
            o.driver_remove(d.data_path, d.array_index)
        act = bpy.data.actions.new(o.name + "Baked")
        o.animation_data.action = act
        slot = act.slots.new(id_type="OBJECT", name=o.name)
        o.animation_data.action_slot = slot
        strip = act.layers.new("Baked").strips.new(type="KEYFRAME")
        bag = strip.channelbag(slot, ensure=True)
        for c, (path, idx, _) in enumerate(chans):
            fc = bag.fcurves.new(path, index=max(idx, 0))
            kp = fc.keyframe_points
            kp.add(len(frames))
            co = [x for pair in zip(frames, vals[c]) for x in pair]
            kp.foreach_set("co", co)
            kp.foreach_set("interpolation", [bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items["LINEAR"].value] * len(frames))
            fc.update()
        print(f"baked {o.name}: {len(chans)} channels")



def main(build):
    """Build the scene and SAVE it (render it with run.py). argv after '--': <scene.blend> [--res WxH]."""
    import faulthandler
    faulthandler.dump_traceback_later(float(os.environ.get("BACKDROP_WATCHDOG", "1800")), exit=True)  # report a hang
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    res = (1280, 720)
    if "--res" in argv:
        w, h = argv[argv.index("--res") + 1].split("x")
        res = (int(w), int(h))
    build(res)
    bpy.ops.wm.save_as_mainfile(filepath=argv[0])
    print("saved", argv[0])
