"""Jungle animals: the downloaded (CC BY) models, loaded safely, scaled to life size and looped for the 40 s backdrop.

Every motion is periodic in the loop (N frames): walk cycles fit a whole number of times, and an animal that crosses the
view travels off one side and reappears on the other while it is out of shot (the jump happens on a half frame, so motion
blur never smears it across the picture).

  elephant  the artist's walk cycle (NLA, looped), walking left to right along the back of the trail
  tiger     the model only has an idle, so the walk is built here: IK legs on a 4-beat walk, body bob, tail and head
  macaws    the parrot model's flight cycle, a pair crossing high up
  toucan    flight cycle, crossing lower and closer
  hummingbird  hovering at the foreground heliconia
  snake     a banded snake built here (ground_snake), slithering across the litter in front of the fallen log
            (the downloaded cobra, snake(), is no longer placed: it could only rear up, and rose through the log)
  monkey    the free model has no rig: it sits still on the fallen log, breathing
"""
import math
import os

import bpy
from mathutils import Matrix, Vector

import bltools as B
import layout as J

N = B.N
MODELS = os.path.join(J.LIB, "shared", "assets", "jungle", "models")
LINEAR, CONSTANT = 1, 0


# ------------------------------------------------------------------ loading (downloaded files are untrusted)
_COLLS = ("objects", "meshes", "armatures", "materials", "node_groups", "shape_keys", "cameras", "lights", "curves",
          "images", "actions")


def _snapshot():
    return {c: set(getattr(bpy.data, c)) for c in _COLLS}


def _sanitise(before):
    """strip drivers from everything the import added, drop cameras/lights; returns the new objects"""
    new = {c: [i for i in getattr(bpy.data, c) if i not in before[c]] for c in _COLLS}
    for c, ids in new.items():
        for idb in ids:
            for owner in (idb, getattr(idb, "node_tree", None)):
                ad = getattr(owner, "animation_data", None) if owner is not None else None
                if ad:
                    for d in list(ad.drivers):
                        ad.drivers.remove(d)
    objs = []
    for o in new["objects"]:
        if o.type in ("CAMERA", "LIGHT"):
            bpy.data.objects.remove(o)
        else:
            objs.append(o)
    return objs


def load(rel, coll_name):
    """append a model (objects only from a .blend, or import a .glb) into its own collection"""
    path = os.path.join(MODELS, rel)
    before = _snapshot()
    coll = bpy.data.collections.new(coll_name)
    bpy.context.scene.collection.children.link(coll)
    if path.lower().endswith(".glb"):
        lc = bpy.context.view_layer.layer_collection.children[coll.name]
        bpy.context.view_layer.active_layer_collection = lc
        bpy.ops.import_scene.gltf(filepath=path)
        bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection
    else:
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            dst.objects = list(src.objects)                       # objects only: no text blocks or scripts
        for o in dst.objects:
            if o is not None:
                coll.objects.link(o)
    objs = _sanitise(before)
    for o in [o for o in objs if o.name.startswith("Icosphere")]:   # a stray placeholder sphere in the glTF exports
        objs.remove(o)
        bpy.data.objects.remove(o)
    for o in objs:                                                # glTF puts them in the active collection already
        if coll not in o.users_collection:
            coll.objects.link(o)
        for c in list(o.users_collection):
            if c is not coll:
                c.objects.unlink(o)
    return objs


def rig(objs, name):
    """parent the model's top objects to a fresh empty; returns (root, armature, meshes)"""
    root = bpy.data.objects.new(name, None)
    objs[0].users_collection[0].objects.link(root)
    for o in objs:
        if o.parent is None:
            o.parent = root
    arms = [o for o in objs if o.type == "ARMATURE"]
    meshes = [o for o in objs if o.type == "MESH"]
    return root, (arms[0] if arms else None), meshes


def bounds(meshes):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for o in meshes:
        oe = o.evaluated_get(dg)
        mw = oe.matrix_world
        vs = oe.data.vertices
        step = max(1, len(vs) // 4000)
        for i in range(0, len(vs), step):
            w = mw @ vs[i].co
            lo = Vector(map(min, lo, w))
            hi = Vector(map(max, hi, w))
    return lo, hi


def normalise(root, meshes, size, axis=2, ground=True):
    """scale the model so its extent along axis is `size` metres, centred on x/y, feet at z=0 (in root space)"""
    root.matrix_world = Matrix.Identity(4)
    lo, hi = bounds(meshes)
    s = size / max(hi[axis] - lo[axis], 1e-6)
    inner = bpy.data.objects.new(root.name + "_fit", None)
    root.users_collection[0].objects.link(inner)
    for o in [c for c in root.children]:
        o.parent = inner
    inner.parent = root
    c = (lo + hi) / 2
    inner.scale = (s,) * 3
    inner.location = (-c.x * s, -c.y * s, -(lo.z if ground else c.z) * s)
    return inner, s


# ------------------------------------------------------------------ keyframe baking (fast, exact, periodic)
def bake(idb, path, index, fn, frames=None, interp=LINEAR):
    """key idb.path[index] = fn(frame) on every frame (plus a margin either side for motion blur)"""
    frames = list(frames if frames is not None else range(-4, N + 5))
    if isinstance(idb, bpy.types.PoseBone):                           # pose channels live on the armature object
        path, idb = idb.path_from_id(path), idb.id_data
    ad = idb.animation_data or idb.animation_data_create()
    if ad.action is None:
        ad.action = bpy.data.actions.new(idb.name + "_baked")
    fc = ad.action.fcurve_ensure_for_datablock(idb, path, index=index)
    kp = fc.keyframe_points
    if len(kp):
        kp.clear()
    pts = [(f, fn(f)) for f in frames]
    kp.add(len(pts))
    kp.foreach_set("co", [v for p in pts for v in p])
    kp.foreach_set("interpolation", [interp] * len(pts))
    fc.update()
    return fc


def crossing(frame, x0, x1, phase=0.0, k=1):
    """position along a crossing: x0 -> x1 k times per loop, with the jump back on a half frame"""
    u = frame / N * k + phase
    return x0 + (x1 - x0) * (u - math.floor(u))


def bake_crossing(obj, x0, x1, y, z, phase=0.0, k=1, axis=0, extra=None):
    """bake a straight crossing on `axis`; the wrap key is CONSTANT and the restart key sits on the following half frame
    so the jump falls between two motion-blur shutter windows (each frame is sampled over +-0.2 of a frame)"""
    ad = obj.animation_data or obj.animation_data_create()
    if ad.action is None:
        ad.action = bpy.data.actions.new(obj.name + "_baked")
    fc = ad.action.fcurve_ensure_for_datablock(obj, "location", index=axis)
    kp = fc.keyframe_points
    pts, interp = [], []
    for f in range(-4, N + 5):
        a = crossing(f, x0, x1, phase, k)
        b = crossing(f + 1, x0, x1, phase, k)
        pts.append((f, a))
        if (b - a) * (x1 - x0) < 0:                                   # wraps before the next frame: hold, then restart
            interp.append(CONSTANT)
            u = (f + 0.5) / N * k + phase
            pts.append((f + 0.5, x0 + (x1 - x0) * (u - math.floor(u))))
            interp.append(LINEAR)
        else:
            interp.append(LINEAR)
    kp.add(len(pts))
    kp.foreach_set("co", [v for p in pts for v in p])
    kp.foreach_set("interpolation", interp)
    fc.update()
    other = [i for i in range(3) if i != axis]
    obj.location[other[0]] = y
    obj.location[other[1]] = z
    if extra:
        for (path, idx, fn) in extra:
            bake(obj, path, idx, fn)
    return fc


# ------------------------------------------------------------------ actions on the NLA
def _channelbag_fcurves(action):
    for layer in action.layers:
        for strip in layer.strips:
            for cb in strip.channelbags:
                yield cb, cb.fcurves


def drop_object_motion(action):
    """remove object-level transform curves (root motion that would fly the model away)"""
    for cb, fcs in _channelbag_fcurves(action):
        for fc in list(fcs):
            if fc.data_path in ("location", "rotation_euler", "rotation_quaternion", "scale"):
                fcs.remove(fc)


def clear_anim(obj):
    ad = obj.animation_data
    if ad:
        ad.action = None
        for t in list(ad.nla_tracks):
            ad.nla_tracks.remove(t)


def loop_action(obj, action, a0, a1, cycles, phase=0.0):
    """play action frames a0..a1 exactly `cycles` times per loop (a whole number, so the loop is seamless)"""
    clear_anim(obj)
    ad = obj.animation_data or obj.animation_data_create()
    T = N / cycles
    tr = ad.nla_tracks.new()
    st = tr.strips.new(action.name, 0, action)
    if action.slots and getattr(st, "action_slot", None) is None:
        st.action_slot = action.slots[0]
    st.action_frame_start, st.action_frame_end = a0, a1
    st.scale = T / (a1 - a0)
    st.repeat = cycles + 3
    st.frame_start_ui = -T * (2 - phase)
    st.extrapolation = "HOLD"
    st.blend_type = "REPLACE"
    return st


def pingpong_action(obj, action, a0, a1, k=1, phase=0.0, top_hold=0.12):
    """play the clip a0..a1 forwards, hold, then backwards and rest, k times per loop (for clips that aren't cycles).
    Built from plain NLA strips (one forward, one reversed per cycle). Blender 5.3 silently ignores an animated
    strip time, which left the snake playing its clip once and then frozen for the rest of the loop."""
    clear_anim(obj)
    ad = obj.animation_data or obj.animation_data_create()
    tr = ad.nla_tracks.new()
    assert N % k == 0, "k must divide the loop"
    T = N // k
    span = a1 - a0
    go = int(min(span, 0.38 * T))                                     # frames each way (the clip's own speed if it fits)
    hold = int(round(top_hold * T))
    off = int(round(phase * T)) - 2 * T                              # start early so the loop is covered from frame 0
    strips = []
    for c in range(k + 4):
        s0 = off + c * T
        for rev, start in ((False, s0), (True, s0 + go + hold)):
            st = tr.strips.new(f"{action.name}_{c}_{int(rev)}", start, action)
            if action.slots and getattr(st, "action_slot", None) is None:
                st.action_slot = action.slots[0]
            st.action_frame_start, st.action_frame_end = a0, a1
            st.scale = go / span
            st.use_reverse = rev
            st.blend_type = "REPLACE"
            st.extrapolation = "HOLD_FORWARD"
            strips.append(st)
    strips[0].extrapolation = "HOLD"
    return strips


def eased_action(obj, action, a0, a1, k=1, phase=0.0):
    """play the clip a0..a1 forwards then backwards k times per loop, easing smoothly in and out at each end, so the
    motion never stops dead or restarts with a jerk (16 Dec 2026: the NLA ping-pong held still, then snapped back
    into motion, twice a loop). Baked into a new action: every channel keyed on every frame with the clip's value
    at clip time a0 + (a1 - a0) * (1 - cos(2 pi (k f / N + phase))) / 2."""
    src = [(fc.data_path, fc.array_index, fc) for _cb, fcs in _channelbag_fcurves(action) for fc in fcs]
    clear_anim(obj)
    frames = range(-4, N + 5)
    t = {f: a0 + (a1 - a0) * 0.5 * (1 - math.cos(2 * math.pi * (k * f / N + phase))) for f in frames}
    for path, idx, fc in src:
        vals = [fc.evaluate(t[f]) for f in frames]
        bake(obj, path, idx, lambda f, v=dict(zip(frames, vals)): v[f], frames=frames)
    return obj.animation_data.action


# ------------------------------------------------------------------ materials
def _first(nt, kind):
    return next((n for n in nt.nodes if n.type == kind), None)


def fix_toucan_texture(meshes):
    img_path = os.path.join(MODELS, "toucan", "textures", "tucano_bird_col5_unity.tga.png")
    img = bpy.data.images.load(img_path, check_existing=True)
    for o in meshes:
        for slot in o.material_slots:
            m = slot.material
            if not m:
                continue
            m.use_nodes = True
            nt = m.node_tree
            p = _first(nt, "BSDF_PRINCIPLED")
            if not p:
                continue
            tex = _first(nt, "TEX_IMAGE") or nt.nodes.new("ShaderNodeTexImage")
            tex.image = img
            nt.links.new(tex.outputs["Color"], p.inputs["Base Color"])
            p.inputs["Roughness"].default_value = 0.55
            for n in [n for n in nt.nodes if n.type in ("OUTPUT_MATERIAL", "BSDF_DIFFUSE")]:   # two outputs in the file
                nt.nodes.remove(n)
            out = nt.nodes.new("ShaderNodeOutputMaterial")
            out.is_active_output = True
            nt.links.new(p.outputs[0], out.inputs["Surface"])


def orange_tiger(meshes):
    """the model is a white tiger: keep its stripes, paint the coat orange, leave belly, chest, muzzle and chin white"""
    for o in meshes:
        for slot in o.material_slots:
            m = slot.material
            if not m or m.get("orange"):
                continue
            m["orange"] = 1
            nt = m.node_tree
            p = _first(nt, "BSDF_PRINCIPLED")
            if not p or not p.inputs["Base Color"].is_linked:
                continue
            src = p.inputs["Base Color"].links[0].from_socket
            tc = nt.nodes.new("ShaderNodeTexCoord")
            sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
            nt.links.new(tc.outputs["Normal"], sep_n.inputs[0])            # object-space normal
            sep_p = nt.nodes.new("ShaderNodeSeparateXYZ")
            nt.links.new(tc.outputs["Object"], sep_p.inputs[0])            # object-space position (cm, head at -y)
            belly = nt.nodes.new("ShaderNodeMapRange")                     # downward-facing -> white
            nt.links.new(sep_n.outputs["Z"], belly.inputs["Value"])
            belly.inputs["From Min"].default_value, belly.inputs["From Max"].default_value = -0.05, -0.45
            muzzle = nt.nodes.new("ShaderNodeMapRange")                    # front of the face, below the eyes
            nt.links.new(sep_p.outputs["Y"], muzzle.inputs["Value"])
            muzzle.inputs["From Min"].default_value, muzzle.inputs["From Max"].default_value = -92, -100
            low = nt.nodes.new("ShaderNodeMapRange")
            nt.links.new(sep_p.outputs["Z"], low.inputs["Value"])
            low.inputs["From Min"].default_value, low.inputs["From Max"].default_value = 96, 90
            face = nt.nodes.new("ShaderNodeMath")
            face.operation = "MULTIPLY"
            nt.links.new(muzzle.outputs[0], face.inputs[0])
            nt.links.new(low.outputs[0], face.inputs[1])
            white = nt.nodes.new("ShaderNodeMath")
            white.operation = "MAXIMUM"
            nt.links.new(belly.outputs[0], white.inputs[0])
            nt.links.new(face.outputs[0], white.inputs[1])
            coat = nt.nodes.new("ShaderNodeMix")
            coat.data_type = "RGBA"
            nt.links.new(white.outputs[0], coat.inputs[0])
            coat.inputs[6].default_value = (0.78, 0.30, 0.045, 1)             # orange
            coat.inputs[7].default_value = (0.86, 0.82, 0.74, 1)              # cream white
            mul = nt.nodes.new("ShaderNodeMix")                                 # the texture's stripes and shading on top
            mul.data_type = "RGBA"
            mul.blend_type = "MULTIPLY"
            mul.inputs[0].default_value = 1.0
            nt.links.new(coat.outputs[2], mul.inputs[6])
            nt.links.new(src, mul.inputs[7])
            nt.links.new(mul.outputs[2], p.inputs["Base Color"])


# ------------------------------------------------------------------ the animals
TRAIL_Z = None


def trail_z(x, y):
    return J.ground_h(x, y)


def elephant(y=17.6, x_span=15.5, height=3.0, cycles=25, phase=0.0, direction=1):
    """the artist's walk cycle (frames 1..79), walking along the trail; it faces +Y in the file"""
    objs = load(os.path.join("elephant_cycle", "source", "elephant.blend"), "Elephant")
    root, arm, meshes = rig(objs, "Elephant")
    act = arm.animation_data.action if arm.animation_data else bpy.data.actions.get("ArmatureAction")
    drop_object_motion(act)
    clear_anim(arm)
    loop_action(arm, act, 1, 79, cycles)
    bpy.context.scene.frame_set(0)
    inner, s = normalise(root, meshes, height)
    root.rotation_euler = (0, 0, -math.pi / 2 * direction)                # +Y forward -> +X (or -X)
    x0, x1 = -x_span * direction, x_span * direction
    bake_crossing(root, x0, x1, y, trail_z(0, y) - 0.1, phase)
    return root


TIGER_LEGS = {   # (ik bone, chain length, gait phase offset, lift cm)
    "l_foot_00_uJnt": (11, 0.00, 11.0),
    "l_footFront_00_uJnt": (11, 0.25, 13.0),
    "r_foot_00_uJnt": (11, 0.50, 11.0),
    "r_footFront_00_uJnt": (11, 0.75, 13.0),
}
TIGER_FREE = ("femurRibbon_00", "tibiaRibbon_00", "foot_00", "femurRibbonFront_00", "tibiaRibbonFront_00", "footFront_00")


def tiger(y=14.6, x_span=14.0, length=2.1, cycles=20, phase=0.5, direction=-1, duty=0.62):
    """the model's own clip is an idle, so it walks with IK legs driven by a 4-beat walk built here.
    In the file it faces -Y and is in centimetres (2.09 m nose to tail tip)."""
    objs = load(os.path.join("tiger", "source", "White Tiger.blend"), "Tiger")
    root, arm, meshes = rig(objs, "Tiger")
    clear_anim(arm)
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"
        pb.location = (0, 0, 0)
        pb.rotation_euler = (0, 0, 0)
        pb.scale = (1, 1, 1)
    orange_tiger(meshes)
    bpy.context.view_layer.update()
    lo, hi = bounds(meshes)
    s = length / (hi.y - lo.y)
    # mover: world position and heading; everything below it is in the model's centimetres
    mover = root
    for o in [c for c in root.children]:
        o.matrix_parent_inverse = Matrix.Identity(4)
    mover.scale = (s,) * 3
    mover.rotation_euler = (0, 0, math.pi / 2 * direction)               # -Y forward -> -X (direction -1) or +X
    D = 2 * x_span                                                        # metres travelled per loop
    S = D / cycles / s                                                    # model units per gait cycle
    E = duty * S                                                          # foot excursion relative to the body
    T = N / cycles
    x0, x1 = (x_span, -x_span) if direction < 0 else (-x_span, x_span)
    bake_crossing(mover, x0, x1, y, trail_z(0, y) - lo.z * s - 0.02, phase)

    def gait(f, off):
        u = f / T + off
        return u - math.floor(u)

    # body bob, sway and pitch on the armature object (inside the mover)
    bake(arm, "location", 2, lambda f: -1.6 * math.cos(4 * math.pi * gait(f, 0.1)))
    bake(arm, "rotation_euler", 1, lambda f: math.radians(1.5) * math.sin(2 * math.pi * gait(f, 0.1)))
    bake(arm, "rotation_euler", 2, lambda f: math.radians(1.8) * math.sin(2 * math.pi * gait(f, 0.35)))
    # legs: IK to targets in mover space; only hip, knee and ankle bend
    for pb in arm.pose.bones:
        if "Ribbon" in pb.name and not any(pb.name.endswith(k + "_uJnt") for k in TIGER_FREE):
            pb.lock_ik_x = pb.lock_ik_y = pb.lock_ik_z = True
        if any(pb.name.endswith(k + "_uJnt") for k in TIGER_FREE):
            pb.lock_ik_y = True
    for bone, (chain, off, lift) in TIGER_LEGS.items():
        b = arm.data.bones[bone]
        rest = b.tail_local.copy()                                        # the ball of the foot (armature space)
        tgt = bpy.data.objects.new("TigerIK_" + bone[:8], None)
        mover.users_collection[0].objects.link(tgt)
        tgt.parent = mover
        tgt.empty_display_size = 5
        ground = rest.z

        def fy(f, off=off, rest=rest):
            g = gait(f, off)
            if g < duty:
                return rest.y - E / 2 + E * (g / duty)
            sw = (g - duty) / (1 - duty)
            return rest.y + E / 2 - E * (0.5 - 0.5 * math.cos(math.pi * sw))

        def fz(f, off=off, ground=ground, lift=lift):
            g = gait(f, off)
            if g < duty:
                return ground
            sw = (g - duty) / (1 - duty)
            return ground + lift * math.sin(math.pi * sw) ** 1.3

        tgt.location = rest
        bake(tgt, "location", 1, fy)
        bake(tgt, "location", 2, fz)
        c = arm.pose.bones[bone].constraints.new("IK")
        c.target = tgt
        c.chain_count = chain
        c.use_tail = True
        c.use_stretch = False
        c.iterations = 500
    # tail sways in a slow wave; head nods against the bob
    tail = [pb for pb in arm.pose.bones if pb.name.startswith("c_tail_")]
    for i, pb in enumerate(tail):
        bake(pb, "rotation_euler", 2, lambda f, i=i: math.radians(4 + i * 0.6) * math.sin(2 * math.pi * (gait(f, 0) - i * 0.07)))
        bake(pb, "rotation_euler", 0, lambda f, i=i: math.radians(2) * math.sin(2 * math.pi * (gait(f, 0.3) - i * 0.07)))
    for nm, amp in (("c_neck_01_uJnt", 1.5), ("c_head_00_uJnt", 2.5)):
        if nm in arm.pose.bones:
            bake(arm.pose.bones[nm], "rotation_euler", 0, lambda f, a=amp: math.radians(a) * math.cos(4 * math.pi * gait(f, 0.1)))
    return mover


def _clip(arm, name_part):
    """find an action of the model by part of its name"""
    cands = [a for a in bpy.data.actions if name_part.lower() in a.name.lower()]
    if arm.animation_data:
        for t in arm.animation_data.nla_tracks:
            for st in t.strips:
                if st.action and name_part.lower() in st.action.name.lower():
                    return st.action
    return cands[0] if cands else None


def flyer(rel, coll, clip, length, forward, path, cycles, phase=0.0, k=1, bank=0.0, fix=None, frame_range=None):
    """a bird flying a straight line `path` = (start, end) k times per loop; forward = the model's facing axis"""
    objs = load(rel, coll)
    root, arm, meshes = rig(objs, coll)
    act = _clip(arm, clip)
    if fix:
        fix(meshes)
    for o in objs:
        if o is not arm and o.type in ("MESH", "EMPTY") and o.animation_data:
            o.animation_data_clear()
    drop_object_motion(act)
    a0, a1 = frame_range or (act.frame_range[0], act.frame_range[1])
    loop_action(arm, act, a0, a1, cycles)
    bpy.context.scene.frame_set(0)
    axis = {"X": 0, "Y": 1, "Z": 2}[forward]
    inner, s = normalise(root, meshes, length, axis=axis, ground=False)
    p0, p1 = Vector(path[0]), Vector(path[1])
    d = (p1 - p0).normalized()
    heading = math.atan2(d.y, d.x)
    face = {"X": 0.0, "Y": math.pi / 2}[forward]
    root.rotation_euler = (bank, 0, heading - face)
    # move along the line: bake x, y, z from one parameter (they all wrap together)
    root.animation_data_create().action = bpy.data.actions.new(root.name + "_baked")
    for i in range(3):
        _bake_line(root, i, p0[i], p1[i], phase, k)
    return root


def _bake_line(obj, i, a, b, phase, k):
    """same wrap timing as bake_crossing, on another axis"""
    ad = obj.animation_data
    fc = ad.action.fcurve_ensure_for_datablock(obj, "location", index=i)
    kp = fc.keyframe_points
    pts, interp = [], []
    for f in range(-4, N + 5):
        u0, u1 = f / N * k + phase, (f + 1) / N * k + phase
        pts.append((f, a + (b - a) * (u0 - math.floor(u0))))
        if math.floor(u1) != math.floor(u0):
            interp.append(CONSTANT)
            uh = (f + 0.5) / N * k + phase
            pts.append((f + 0.5, a + (b - a) * (uh - math.floor(uh))))
            interp.append(LINEAR)
        else:
            interp.append(LINEAR)
    kp.add(len(pts))
    kp.foreach_set("co", [v for p in pts for v in p])
    kp.foreach_set("interpolation", interp)
    fc.update()


def _is_prop(o, prefix="Prop_"):
    while o is not None:
        if o.name.startswith(prefix):
            return True
        o = o.parent
    return False


def hummingbird(at, face_deg, length=0.11, cycles=17):
    """feeding at a trumpet flower: the model's own "Flower Feeding" clip, with the flower it was animated against
    (so the bill goes right into it). The perch prop goes. A tall flower stalk runs from the flower down out of frame,
    so the flower grows from a plant rather than floating. 72-frame clip x 17 per loop (a whole number)."""
    objs = load(os.path.join("hummingbird", "hummingbird__rigged_6_animations_open_bill.glb"), "Hummingbird")
    root, arm, meshes = rig(objs, "Hummingbird")
    for o in list(objs):
        if _is_prop(o, "Prop_Perch"):
            if o in meshes:
                meshes.remove(o)
            if o in objs:
                objs.remove(o)
            bpy.data.objects.remove(o)
    meshes = [o for o in meshes if o.name in bpy.data.objects]
    for o in objs:                                   # the props are scaled to nothing outside the clips that use them
        if o.name in bpy.data.objects and o.name.startswith("Prop_TrumpetFlower"):
            if o.animation_data:
                o.animation_data_clear()
            o.scale = (1, 1, 1)
    bird = [o for o in meshes if not _is_prop(o)]
    flower = [o for o in meshes if _is_prop(o)]
    act = _clip(arm, "Flower_Feeding")
    drop_object_motion(act)
    # the flower hangs off the "prop_flower" bone, which the clips shrink to nothing to hide it: keep it full size
    for _cb, fcs in _channelbag_fcurves(act):
        for fc in [fc for fc in fcs if 'prop_flower' in fc.data_path and fc.data_path.endswith("scale")]:
            fcs.remove(fc)
    for pb in arm.pose.bones:
        if pb.name.startswith("prop_flower"):
            pb.scale = (1, 1, 1)
    loop_action(arm, act, act.frame_range[0], act.frame_range[1], cycles)
    bpy.context.scene.frame_set(0)
    normalise(root, bird, length, axis=0, ground=False)
    root.rotation_euler = (0, 0, math.radians(face_deg))
    root.location = at
    root["flower_meshes"] = ",".join(o.name for o in flower)
    return root


def flower_stalk(root, rise=1.6):
    """the hummingbird's flower hangs on a slender vine from the canopy (like the lianas round it): the vine runs from
    the end of the flower's own stem up and out of the top of the frame, with a few leaves along it"""
    import bmesh
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    names = [n for n in root.get("flower_meshes", "").split(",") if n]
    pts = []
    for n in names:
        ev = bpy.data.objects[n].evaluated_get(dg)
        me = ev.to_mesh()
        pts += [ev.matrix_world @ v.co for v in me.vertices]
        ev.to_mesh_clear()
    if not pts:
        return None
    centre = sum(pts, Vector()) / len(pts)
    bird = root.matrix_world.translation
    end = max(pts, key=lambda p: (p - bird).length)                    # the stem's far end, away from the bird
    out = (end - centre).normalized()
    cu = bpy.data.curves.new("FlowerVine", "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("BEZIER")
    ctrl = [end, end + out * 0.08 + Vector((0, 0, 0.18)), end + Vector((0.05, 0.06, 0.7)),
            end + Vector((-0.04, 0.12, rise))]
    sp.bezier_points.add(len(ctrl) - 1)
    for bp, p in zip(sp.bezier_points, ctrl):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    cu.bevel_depth = 0.0028
    cu.bevel_resolution = 3
    o = bpy.data.objects.new("FlowerVine", cu)
    root.users_collection[0].objects.link(o)
    m = bpy.data.materials.new("FlowerVine")
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.05, 0.1, 0.025, 1)
    p.inputs["Roughness"].default_value = 0.6
    o.data.materials.append(m)
    lm = bpy.data.materials.new("FlowerVineLeaf")
    lm.use_nodes = True
    lp = lm.node_tree.nodes["Principled BSDF"]
    lp.inputs["Base Color"].default_value = (0.04, 0.14, 0.025, 1)
    lp.inputs["Roughness"].default_value = 0.45
    lp.inputs["Transmission Weight"].default_value = 0.15
    spline_pts = [cu.splines[0].bezier_points[k].co for k in range(len(ctrl))]
    for i, (t, ang, ln) in enumerate(((0.2, 60, 0.09), (0.38, 230, 0.11), (0.6, 140, 0.12), (0.82, 320, 0.12))):
        k = min(int(t * (len(spline_pts) - 1)), len(spline_pts) - 2)
        f = t * (len(spline_pts) - 1) - k
        q = spline_pts[k].lerp(spline_pts[k + 1], f)
        bm = bmesh.new()
        n = 8
        rows = []
        for j in range(n + 1):
            u = j / n
            w = 0.022 * math.sin(math.pi * u) ** 0.8
            x, z = ln * u, -0.5 * ln * u * u                           # out and drooping
            rows.append((bm.verts.new((x, -w, z)), bm.verts.new((x, w, z))))
        for a, b in zip(rows, rows[1:]):
            bm.faces.new((a[0], b[0], b[1], a[1]))
        me = bpy.data.meshes.new(f"FlowerVineLeaf{i}")
        bm.to_mesh(me)
        bm.free()
        lo = bpy.data.objects.new(f"FlowerVineLeaf{i}", me)
        root.users_collection[0].objects.link(lo)
        lo.location = q
        lo.rotation_euler = (0, math.radians(-20), math.radians(ang))
        lo.modifiers.new("thick", "SOLIDIFY").thickness = 0.0012
        lo.data.materials.append(lm)
    return o


def snake(at, heading_deg, length=1.25, k=2, phase=0.2):
    """one of the two snakes in the file, in the litter, raising its head and lowering it again (twice a loop)"""
    objs = load(os.path.join("snake", "source", "SNAKE SKETCHFAB.blend"), "Snake")
    arms = [o for o in objs if o.type == "ARMATURE"]
    for extra in arms[1:]:                                            # the file holds two snakes: keep one
        for o in [o for o in objs if o is extra or o.parent is extra]:
            objs.remove(o)
            bpy.data.objects.remove(o)
    root, arm, meshes = rig(objs, "Snake")
    act = _clip(arm, "new animation")
    drop_object_motion(act)
    eased_action(arm, act, 1, 200, k=k, phase=phase)               # a half rear, not the full strike pose
    bpy.context.scene.frame_set(0)
    lo, hi = bounds(meshes)
    inner, s = normalise(root, meshes, length, axis=1, ground=True)
    root.location = at
    root.rotation_euler = (0, 0, math.radians(heading_deg))
    return root


def ground_snake(waypoints, length=2.3, radius=0.036, k=1, phase=0.0, wave=(0.10, 0.8)):
    """a banded snake (black and yellow, like a banded krait) slithering along the ground through `waypoints` (x, y),
    which must start and end out of shot by more than its own length. Built here rather than from the cobra model,
    whose only pose is reared up (28 Dec 2026: the cobra rose through the fallen log, so it was replaced).
    The body is a tapered tube bent along a wavy track by a Curve modifier and slid along it, so every part of the
    body follows the same curves over the ground, which is how a real snake moves; k crossings per loop."""
    P = [Vector((x, y, 0.0)) for x, y in waypoints]
    P = [P[0] + (P[0] - P[1])] + P + [P[-1] + (P[-1] - P[-2])]
    mid = []
    for i in range(1, len(P) - 2):                                    # a smooth centre line (Catmull-Rom), 2 cm steps
        p0, p1, p2, p3 = P[i - 1:i + 3]
        n = max(2, int((p2 - p1).length / 0.02))
        for j in range(n):
            t = j / n
            mid.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
    mid.append(P[-2])
    amp, lam = wave
    track, dist = [], 0.0
    for i, q in enumerate(mid):                                       # the side-to-side curves of the track
        a = mid[min(i + 1, len(mid) - 1)] - mid[max(i - 1, 0)]
        side = Vector((-a.y, a.x, 0.0)).normalized()
        if i:
            dist += (q - mid[i - 1]).length
        off = amp * math.sin(2 * math.pi * dist / lam) + 0.45 * amp * math.sin(2 * math.pi * dist / (lam * 2.7) + 1.3)
        q = q + side * off
        track.append(Vector((q.x, q.y, J.ground_h(q.x, q.y) + 0.012)))
    total = sum((track[i] - track[i - 1]).length for i in range(1, len(track)))
    cu = bpy.data.curves.new("SnakeTrack", "CURVE")
    cu.dimensions = "3D"
    cu.twist_mode = "Z_UP"
    sp = cu.splines.new("POLY")
    sp.points.add(len(track) - 1)
    for q, v in zip(sp.points, track):
        q.co = (*v, 1)
    path = bpy.data.objects.new("SnakeTrack", cu)
    bpy.context.scene.collection.objects.link(path)
    path.hide_render = True
    # the body: snout at x=0, tail tip at x=-length, belly on z=0 (a flattened underside)
    rings, sides = int(length / 0.012), 14
    def r_at(d):                                                      # radius at distance d back from the snout
        u = d / length
        if u < 0.035:                                                 # the head: a blunt snout widening to the jaw
            return radius * (0.35 + 0.8 * math.sin(math.pi / 2 * u / 0.035) ** 0.7)
        if u < 0.07:                                                  # the neck narrows a little
            return radius * (1.15 - 0.3 * (u - 0.035) / 0.035)
        if u < 0.25:
            return radius * (0.85 + 0.15 * (u - 0.07) / 0.18)
        if u < 0.62:
            return radius
        return radius * max(0.06, 1.0 - ((u - 0.62) / 0.38) ** 1.6)
    verts, faces = [], []
    for i in range(rings + 1):
        d = length * i / rings
        r = r_at(d)
        flat = 0.72 if d < 0.07 * length else 0.9                     # the head is flatter than the body
        for j in range(sides):
            a = 2 * math.pi * j / sides
            z = math.sin(a)
            z = r * flat * z if z > 0 else r * 0.5 * z                # flat belly
            verts.append((-d, r * math.cos(a), z + r * 0.5))
    for i in range(rings):
        for j in range(sides):
            a, b = i * sides + j, i * sides + (j + 1) % sides
            faces.append((a, b, b + sides, a + sides))
    faces.append(tuple(range(sides - 1, -1, -1)))
    faces.append(tuple(range(rings * sides, (rings + 1) * sides)))
    me = bpy.data.meshes.new("GroundSnake")
    me.from_pydata(verts, [], faces)
    for poly in me.polygons:
        poly.use_smooth = True
    o = bpy.data.objects.new("GroundSnake", me)
    bpy.context.scene.collection.objects.link(o)
    # skin: glossy black and yellow bands (uneven edges), a dark head, fine scales
    m, nt = B.node_mat("SnakeSkin")
    pr = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    wob = nt.nodes.new("ShaderNodeTexNoise")
    wob.inputs["Scale"].default_value = 60.0
    nt.links.new(tc.outputs["Generated"], wob.inputs["Vector"])
    def math_node(op, a=None, b=None):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        for k_, v in ((0, a), (1, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[k_].default_value = v
            else:
                nt.links.new(v, n.inputs[k_])
        return n.outputs[0]
    bands = 26
    x = math_node("ADD", sep.outputs["X"], math_node("MULTIPLY", wob.outputs["Fac"], 0.006))
    fr = math_node("FRACT", math_node("MULTIPLY", x, bands))
    tri = math_node("ABSOLUTE", math_node("SUBTRACT", fr, 0.5))       # 0 mid-band .. 0.5 at its edges
    ramp = nt.nodes.new("ShaderNodeMapRange")
    ramp.interpolation_type = "SMOOTHSTEP"
    ramp.inputs["From Min"].default_value, ramp.inputs["From Max"].default_value = 0.20, 0.27
    nt.links.new(tri, ramp.inputs["Value"])
    head = nt.nodes.new("ShaderNodeMapRange")                         # the head and neck stay dark
    head.inputs["From Min"].default_value, head.inputs["From Max"].default_value = 0.965, 0.955
    nt.links.new(sep.outputs["X"], head.inputs["Value"])
    yellow = math_node("MULTIPLY", ramp.outputs["Result"], head.outputs["Result"])
    col = nt.nodes.new("ShaderNodeMix")
    col.data_type = "RGBA"
    col.inputs[6].default_value = (0.012, 0.011, 0.010, 1)
    col.inputs[7].default_value = (0.66, 0.43, 0.045, 1)
    nt.links.new(yellow, col.inputs[0])
    nt.links.new(col.outputs[2], pr.inputs["Base Color"])
    pr.inputs["Roughness"].default_value = 0.3
    pr.inputs["Specular IOR Level"].default_value = 0.6
    mp = nt.nodes.new("ShaderNodeMapping")                            # scales about 6 mm across
    mp.inputs["Scale"].default_value = (length / 0.006, 2 * radius / 0.006, 1.4 * radius / 0.006)
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 1.0
    nt.links.new(mp.outputs["Vector"], vor.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.3
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], pr.inputs["Normal"])
    me.materials.append(m)
    md = o.modifiers.new("Track", "CURVE")
    md.object = path
    md.deform_axis = "POS_X"
    bake_crossing(o, 0.0, total, 0.0, 0.0, phase=phase, k=k)          # the snout's distance along the track
    print(f"ground snake: track {total:.1f} m, {total * k / (N / 30):.2f} m/s")
    return o


def monkey(at, heading_deg, height=0.62):
    """no rig in the free model: a still monkey with a slow breath"""
    objs = load(os.path.join("monkey", "monkey_3d_model_free.glb"), "Monkey")
    root, arm, meshes = rig(objs, "Monkey")
    normalise(root, meshes, height)
    root.location = at
    root.rotation_euler = (0, 0, math.radians(heading_deg))
    bake(root, "scale", 2, lambda f: 1.0 + 0.008 * math.sin(2 * math.pi * 16 * f / N))
    bake(root, "rotation_euler", 2, lambda f: math.radians(heading_deg) + math.radians(3) * math.sin(2 * math.pi * f / N))
    return root


def _route(env, default):
    """a route that a test can override: ENV="x,y x,y ..." """
    v = os.environ.get(env)
    return [tuple(float(c) for c in q.split(",")) for q in v.split()] if v else default


def add_animals():
    """everything, placed for the full jungle camera (origin, looking +Y, trail at y=16)"""
    out = {}
    out["elephant"] = elephant(y=J.TRAIL_Y + 1.6, phase=0.0, direction=1)
    out["tiger"] = tiger(y=J.TRAIL_Y - 1.4, phase=0.5, direction=-1)
    parrot = os.path.join("parrot", "parrotbird.glb")
    out["macaw1"] = flyer(parrot, "Macaw1", "Fly01", 0.85, "Y", ((-170, 10.5, 5.2), (170, 14.5, 7.6)), cycles=10, phase=0.15)
    out["macaw2"] = flyer(parrot, "Macaw2", "Fly01", 0.8, "Y", ((-171.4, 11.3, 5.7), (168.6, 15.3, 8.0)), cycles=11, phase=0.152)
    out["toucan"] = flyer(os.path.join("toucan", "source", "toucan_bird.blend"), "Toucan", "ArmatureAction", 0.55, "Y",
                          ((160, 10, 5.2), (-160, 8, 6.4)), cycles=100, phase=0.72, fix=fix_toucan_texture,
                          frame_range=(0, 37))                       # one wingbeat (the clip's end doesn't match its start)
    out["hummingbird"] = hummingbird((1.3, 3.0, 1.8), 30, length=0.13)   # in frame by the heliconia, feeding at its flower
    flower_stalk(out["hummingbird"])
    # in from the left along the open trail, between the tiger's line and the elephant's (the clearest ground in the
    # view: nearer the camera it is mostly under ferns and the near branch), then across the tiger's line towards the
    # camera, through the ferns and out of sight behind the fallen log, which hides the rest of the track and the
    # jump back to the start. The tiger passes it going the other way; they are never at the crossing point together.
    out["snake"] = ground_snake(_route("JUNGLE_SNAKE", [(-14.5, 16.4), (-10.0, 16.2), (-6.0, 16.4), (-3.2, 15.9),
                                                        (-1.9, 14.4), (-1.2, 12.6), (-0.6, 11.4), (0.6, 10.9),
                                                        (2.4, 10.7), (4.6, 10.6)]),
                                length=3.4, radius=0.058, phase=0.36, wave=(0.17, 1.25))
    # (phase 0.36: it is on the trail while the elephant and tiger are over on the right, and crosses the tiger's
    # line about five seconds after the tiger has gone by)
    out["monkey"] = monkey(J.gp(2.2, 8.5, 0.0) + Vector((0, 0, 0.55)), 200)
    return out
