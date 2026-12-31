"""Jurassic dinosaurs, the shared machinery: safe loading of the downloaded models, cheap instances, keyframe baking,
looping clips on the NLA, ground paths. Used by dinos.py (the module the scene imports) and dino_sauropod.py.

Downloaded files are untrusted: they are only ever imported (FBX / glTF) or appended from (objects only, .blend);
drivers are stripped from everything that arrives and any text block that arrives is deleted. Nothing in the model
folders is executed.

Conventions for every animal made here
--------------------------------------
root (an Empty)   the handle the scene places and that walk() animates. Root space is in METRES at life size:
                  +X = forward (nose), +Y = the animal's left, +Z = up, origin on the ground between the feet.
  fit (an Empty)  model units/axes -> root space (scale, turn, offset); never animated
    armature      this animal's own armature object (its own animation), sharing the species' armature data
      meshes      objects sharing the species' mesh data (linked duplicates), deformed by this armature
"""
import math
import os
import sys

import bpy
from mathutils import Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
for _p in (os.path.join(LIB, "engine", "blender"), HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import bltools as B  # noqa: E402

N = B.N
FPS = B.FPS
MODELS = os.path.join(LIB, "shared", "assets", "jurassic", "models")
CACHE = os.path.join(LIB, "build", "jurassic", "blender", "dino_tests", "texcache")     # down-sized copies of 8k maps
LINEAR, CONSTANT = 1, 0
FRAMES = list(range(-4, N + 5))                     # every bake covers a margin either side (motion blur, NLA)
LIB_COLL = "DinoLibrary"


# ------------------------------------------------------------------ loading (downloaded files are untrusted)
_COLLS = ("objects", "meshes", "armatures", "materials", "node_groups", "shape_keys", "cameras", "lights", "curves",
          "images", "actions", "texts", "collections")


def _snapshot():
    return {c: set(getattr(bpy.data, c)) for c in _COLLS}


def _sanitise(before):
    """strip drivers from everything the import added, delete text blocks, cameras and lights; returns new objects"""
    new = {c: [i for i in getattr(bpy.data, c) if i not in before[c]] for c in _COLLS}
    for t in new["texts"]:
        bpy.data.texts.remove(t)
    for c, ids in new.items():
        if c == "texts":
            continue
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
    return objs, new


def library_collection():
    """the hidden collection that holds one prototype of each species (never rendered)"""
    coll = bpy.data.collections.get(LIB_COLL)
    if coll is None:
        coll = bpy.data.collections.new(LIB_COLL)
        bpy.context.scene.collection.children.link(coll)
    return coll


def import_model(rel, only=None):
    """import a model file (path relative to the models folder). .fbx/.glb are imported; from a .blend only the
    objects named in `only` are appended (no scenes, texts or scripts). Returns (objects, new datablocks by kind)."""
    path = os.path.join(MODELS, rel)
    if not os.path.exists(path):
        raise FileNotFoundError(f"{path} (run the safe extraction first: see CREDITS.md)")
    before = _snapshot()
    low = path.lower()
    if low.endswith((".glb", ".gltf")):
        bpy.ops.import_scene.gltf(filepath=path)
    elif low.endswith(".fbx"):
        bpy.ops.import_scene.fbx(filepath=path)
    elif low.endswith(".blend"):
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            dst.objects = [n for n in src.objects if only is None or n in only]
        for o in dst.objects:
            if o is not None:
                bpy.context.scene.collection.objects.link(o)
    else:
        raise ValueError(path)
    objs, new = _sanitise(before)
    coll = library_collection()
    for o in list(objs):
        if o.name.startswith("Icosphere") and o.type == "MESH" and len(o.data.vertices) < 100:   # glTF placeholder
            objs.remove(o)
            bpy.data.objects.remove(o)
            continue
        for c in list(o.users_collection):
            c.objects.unlink(o)
        coll.objects.link(o)
    bpy.context.view_layer.update()
    return objs, new


def channel_fcurves(action):
    for layer in action.layers:
        for strip in layer.strips:
            for cb in strip.channelbags:
                yield cb, cb.fcurves


def drop_object_motion(action):
    """remove object-level transform curves (root motion / the importer's object keys)"""
    for _cb, fcs in channel_fcurves(action):
        for fc in list(fcs):
            if not fc.data_path.startswith("pose.bones"):
                fcs.remove(fc)


def drop_bone_channels(action, bone, kinds=("location", "rotation_quaternion", "rotation_euler", "scale")):
    for _cb, fcs in channel_fcurves(action):
        for fc in list(fcs):
            if fc.data_path.startswith(f'pose.bones["{bone}"]') and fc.data_path.split(".")[-1] in kinds:
                fcs.remove(fc)


def close_loop(action, a0, a1):
    """make a cycle clip's last frame equal its first: spread the small mismatch between frame a0 and a1 along the
    clip as a ramp (every key), so looping a0..a1 has no tick. Quaternion sign flips are left alone."""
    worst = 0.0
    for _cb, fcs in channel_fcurves(action):
        for fc in fcs:
            d = fc.evaluate(a1) - fc.evaluate(a0)
            if abs(d) < 1e-7 or (fc.data_path.endswith("rotation_quaternion") and abs(d) > 0.5):
                continue
            worst = max(worst, abs(d))
            for kp in fc.keyframe_points:
                w = min(1.0, max(0.0, (kp.co[0] - a0) / (a1 - a0)))
                kp.co[1] -= d * w
                kp.handle_left[1] -= d * w
                kp.handle_right[1] -= d * w
            fc.update()
    return worst


def clear_anim(obj):
    ad = obj.animation_data
    if ad:
        ad.action = None
        for t in list(ad.nla_tracks):
            ad.nla_tracks.remove(t)


def loop_clip(obj, action, a0, a1, cycle_frames, phase=0.0, track=None, blend="REPLACE", influence=1.0):
    """play action frames a0..a1 as a cycle lasting `cycle_frames` scene frames, forever (covers -N..2N).
    phase (in cycles) is where in the cycle the clip is at frame 0."""
    ad = obj.animation_data or obj.animation_data_create()
    tr = track or ad.nla_tracks.new()
    T = float(cycle_frames)
    before = math.ceil(N / T) + 2
    st = tr.strips.new(action.name, 0, action)
    if action.slots and getattr(st, "action_slot", None) is None:
        st.action_slot = action.slots[0]
    st.action_frame_start, st.action_frame_end = a0, a1
    st.scale = T / (a1 - a0)
    st.repeat = before + math.ceil(2 * N / T) + 2
    st.frame_start_ui = -(before + (phase % 1.0)) * T
    st.extrapolation = "HOLD"
    st.blend_type = blend
    st.influence = influence
    if influence != 1.0:
        st.use_animated_influence = True
        st.influence = influence
    return st


def play_sequence(obj, clips, k=1, phase=0.0, overlap=8.0):
    """play a list of clips [(action, a0, a1), ...] one after another, the whole list k times per film loop (time
    is stretched so it fits exactly), cross-fading over `overlap` frames at each join. Built from plain NLA strips
    on two tracks: strips alternate between them; a lower strip starts early holding its first pose and holds its
    last pose afterwards, an upper strip fades in and out over it. Returns the speed factor (1 = the clips' speed)."""
    clear_anim(obj)
    ad = obj.animation_data or obj.animation_data_create()
    lower, upper = ad.nla_tracks.new(), ad.nla_tracks.new()
    natural = sum(a1 - a0 for _a, a0, a1 in clips)
    Ts = N / k
    scale = Ts / natural
    count = 0
    j0 = -(k + 2)
    t = (j0 - (phase % 1.0)) * Ts
    idx = 0
    while t < 2 * N + Ts:
        act, a0, a1 = clips[idx % len(clips)]
        length = (a1 - a0) * scale
        top = (count % 2 == 1)
        tr = upper if top else lower
        st = tr.strips.new(f"{act.name}_{count}", 1000000 + count * 20000, act)
        if act.slots and getattr(st, "action_slot", None) is None:
            st.action_slot = act.slots[0]
        st.blend_type = "REPLACE"
        if top:
            st.action_frame_start, st.action_frame_end = a0, a1
            st.scale = scale
            st.frame_start_ui = t
            st.extrapolation = "NOTHING"
            st.use_auto_blend = False
            st.blend_in = st.blend_out = min(overlap, length / 3)
        else:
            ov = min(overlap, length / 3)
            st.action_frame_start, st.action_frame_end = a0 - ov / scale, a1
            st.scale = scale
            st.frame_start_ui = t - ov
            st.extrapolation = "HOLD_FORWARD" if count else "HOLD"
        t += length
        idx += 1
        count += 1
    return 1.0 / scale


def clip_named(actions, ending, exclude=()):
    """the imported armature action whose name ends with `ending` (the importer prefixes the object's name, which
    varies with what is already in the file; "Key|..." actions are shape keys)"""
    for a in actions:
        if a.name.endswith(ending) and not a.name.startswith("Key") and not any(a.name.endswith(x) for x in exclude):
            return a
    raise KeyError(ending)


def clip_mismatch(action, a0, a1):
    """largest difference between a clip's first and last frame over all channels (0 = a perfect cycle)"""
    worst = 0.0
    for _cb, fcs in channel_fcurves(action):
        for fc in fcs:
            d = abs(fc.evaluate(a1) - fc.evaluate(a0))
            if fc.data_path.endswith("rotation_quaternion") and d > 0.5:
                continue
            if fc.data_path.endswith("location"):
                d *= 0.0
            worst = max(worst, d)
    return worst


# ------------------------------------------------------------------ keyframes (fast, exact, periodic)
def set_keys(idb, path, index, values, frames=None, interp=None):
    """key idb.path[index] with one value per frame of `frames` (default FRAMES). idb may be a pose bone."""
    frames = FRAMES if frames is None else frames
    if isinstance(idb, bpy.types.PoseBone):
        path, idb = idb.path_from_id(path), idb.id_data
    ad = idb.animation_data or idb.animation_data_create()
    if ad.action is None:
        ad.action = bpy.data.actions.new(idb.name + "_baked")
    fc = ad.action.fcurve_ensure_for_datablock(idb, path, index=index)
    kp = fc.keyframe_points
    if len(kp):
        kp.clear()
    kp.add(len(frames))
    co = [0.0] * (2 * len(frames))
    co[0::2] = frames
    co[1::2] = values
    kp.foreach_set("co", co)
    kp.foreach_set("interpolation", interp if interp is not None else [LINEAR] * len(frames))
    fc.update()
    return fc


def key_vector(idb, path, vectors, frames=None, interp=None):
    """key a vector/quaternion property from a list of per-frame tuples"""
    for i in range(len(vectors[0])):
        set_keys(idb, path, i, [v[i] for v in vectors], frames, interp)


def frac(u):
    return u - math.floor(u)


def smooth(a, b, x):
    """smoothstep 0..1 as x goes a..b"""
    if a == b:
        return 1.0 if x >= b else 0.0
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def smoother(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * t * (t * (6 * t - 15) + 10)


# ------------------------------------------------------------------ prototypes and instances
class Proto:
    """one imported species: armature, meshes, clips, the model->root fit, and what the loaders need to know"""

    def __init__(self, species):
        self.species = species
        self.arm = None            # prototype armature object (in the hidden library collection)
        self.arm_world = None      # its world matrix at import
        self.meshes = []           # prototype mesh objects
        self.mesh_world = {}
        self.clips = {}            # name -> (action, first frame, last frame)
        self.fit = Matrix.Identity(4)      # model world -> root space at scale 1
        self.length = 0.0          # nose-to-tail length in metres at scale 1 (or wingspan)
        self.stride = 0.0          # metres travelled per walk cycle at scale 1
        self.walk_clip = None
        self.tris = 0
        self.count = 0
        self.extra = {}


class Animal:
    """one placed animal. root = the handle to place / animate; arm = its armature; meshes = its mesh objects"""

    def __init__(self, proto, name, root, fit, arm, meshes, scale):
        self.proto, self.name, self.root, self.fit, self.arm, self.meshes, self.scale = proto, name, root, fit, arm, meshes, scale
        self.species = proto.species
        self.info = {}

    @property
    def length(self):
        return self.proto.length * self.scale

    @property
    def stride(self):
        return self.proto.stride * self.scale

    def place(self, x, y, heading_deg=0.0, ground=None, z=None):
        """put the root at (x, y) on the ground, facing heading_deg (anticlockwise from +X)"""
        zz = z if z is not None else (ground(x, y) if ground else 0.0)
        self.root.location = (x, y, zz)
        self.root.rotation_euler = (0, 0, math.radians(heading_deg))
        return self


_PROTOS = {}


def proto_bounds(proto, fit=None):
    """bounds of the prototype's meshes in rest pose, in model world space (or through `fit`)"""
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for o in proto.meshes:
        mw = proto.mesh_world[o.name]
        if fit is not None:
            mw = fit @ mw
        vs = o.data.vertices
        step = max(1, len(vs) // 6000)
        for i in range(0, len(vs), step):
            w = mw @ vs[i].co
            lo = Vector(map(min, lo, w))
            hi = Vector(map(max, hi, w))
    return lo, hi


def make_fit(proto, forward, length, feet=None, length_axis=None, centre_z=False, lift=0.0):
    """work out proto.fit: turn the model so `forward` (a model-world direction such as (0, -1, 0)) is +X, scale so
    its extent along the forward axis (or `length_axis`: 0 = across, for wingspans) is `length` metres, put the
    origin on the ground between the feet (`feet` = bone names; else the middle of the bounding box)."""
    f = Vector(forward).normalized()
    ang = math.atan2(f.y, f.x)
    rot = Matrix.Rotation(-ang, 4, "Z")
    lo, hi = proto_bounds(proto, rot)
    ax = 0 if length_axis is None else length_axis
    s = length / (hi[ax] - lo[ax])
    if feet:
        pts = [rot @ (proto.arm_world @ proto.arm.data.bones[b].head_local) for b in feet]
        cx = sum(p.x for p in pts) / len(pts)
        cy = sum(p.y for p in pts) / len(pts)
    else:
        cx, cy = (lo.x + hi.x) / 2, (lo.y + hi.y) / 2
    cz = (lo.z + hi.z) / 2 if centre_z else lo.z + lift / s       # lift: the clips stand this far (m) above the bind pose's lowest point
    proto.fit = Matrix.Scale(s, 4) @ Matrix.Translation((-cx, -cy, -cz)) @ rot
    proto.length = length
    proto.extra["size"] = tuple((hi - lo) * s)
    return proto.fit


def register_proto(proto, objs):
    """record the armature/meshes of an import and hide the prototype from rendering"""
    arms = [o for o in objs if o.type == "ARMATURE"]
    proto.arm = arms[0] if arms else None
    proto.meshes = [o for o in objs if o.type == "MESH"]
    bpy.context.view_layer.update()
    if proto.arm:
        proto.arm_world = proto.arm.matrix_world.copy()
    proto.mesh_world = {o.name: o.matrix_world.copy() for o in proto.meshes}
    proto.tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in proto.meshes)
    coll = library_collection()
    coll.hide_render = True
    coll.hide_viewport = True
    for o in objs:
        o.hide_render = True
    _PROTOS[proto.species] = proto
    return proto


def spawn(proto, name=None, scale=1.0, collection=None, arm_data=None, var=None, lod=False):
    """a new animal of this species: its own armature object and linked-duplicate meshes under a new root"""
    proto.count += 1
    name = name or f"{proto.species.capitalize()}{proto.count}"
    coll = collection or bpy.context.scene.collection
    root = bpy.data.objects.new(name, None)
    root.empty_display_size = 1.0
    fit = bpy.data.objects.new(name + "_fit", None)
    fit.empty_display_size = 0.1
    coll.objects.link(root)
    coll.objects.link(fit)
    fit.parent = root
    fit.matrix_basis = Matrix.Scale(scale, 4) @ proto.fit
    meshes = []
    arm = None
    if proto.arm is not None:
        arm = proto.arm.copy()
        arm.name = name + "_rig"
        if arm_data is not None:
            arm.data = arm_data
        arm.animation_data_clear()
        for pb in arm.pose.bones:                        # importers leave the first clip's pose behind
            pb.location = (0, 0, 0)
            pb.rotation_quaternion = (1, 0, 0, 0)
            pb.rotation_euler = (0, 0, 0)
            pb.scale = (1, 1, 1)
        coll.objects.link(arm)
        arm.hide_render = False
        arm.parent = fit
        arm.matrix_parent_inverse = Matrix.Identity(4)
        arm.matrix_basis = proto.arm_world
    v = var if var is not None else ((proto.count * 0.6180339887) % 1.0)
    for src in proto.meshes:
        o = src.copy()                                   # shares the mesh data
        if lod:
            o.data = lod_mesh(proto, src, lod if isinstance(lod, float) else 0.12)
        o.name = f"{name}_{src.data.name}"[:60]
        o.animation_data_clear()
        coll.objects.link(o)
        o.hide_render = False
        o["dino_var"] = float(v)
        if arm is not None:
            o.parent = arm
            o.parent_type = "OBJECT"
            o.matrix_parent_inverse = Matrix.Identity(4)
            o.matrix_basis = proto.arm_world.inverted() @ proto.mesh_world[src.name]
            for m in o.modifiers:
                if m.type == "ARMATURE":
                    m.object = arm
        else:
            o.parent = fit
            o.matrix_parent_inverse = Matrix.Identity(4)
            o.matrix_basis = proto.mesh_world[src.name]
        meshes.append(o)
    return Animal(proto, name, root, fit, arm, meshes, scale)


def lod_mesh(proto, src, ratio=0.12):
    """a decimated copy of a prototype's mesh (made once, kept with its vertex groups and UVs) for far animals"""
    key = ("lod", src.name, ratio)
    if key not in proto.extra:
        tmp = src.copy()
        bpy.context.scene.collection.objects.link(tmp)
        for m in list(tmp.modifiers):
            tmp.modifiers.remove(m)
        d = tmp.modifiers.new("Decimate", "DECIMATE")
        d.ratio = ratio
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
        me.name = src.data.name + "_lod"
        bpy.data.objects.remove(tmp)
        proto.extra[key] = me
        print(f"LOD {src.name}: {len(src.data.polygons)} -> {len(me.polygons)} faces")
    return proto.extra[key]


# ------------------------------------------------------------------ textures and materials
def cached_image(path, max_size=4096, colorspace="sRGB"):
    """load an image; anything larger than max_size is scaled down once and kept in CACHE (8k maps cost 256 MB each
    on the GPU; 4k is ample at backdrop distances)"""
    img = bpy.data.images.load(path, check_existing=True)
    if max(img.size) > max_size:
        os.makedirs(CACHE, exist_ok=True)
        rel = os.path.relpath(path, MODELS).replace(os.sep, "_").replace(" ", "_")
        out = os.path.join(CACHE, f"{os.path.splitext(rel)[0]}_{max_size}.jpg")
        if not os.path.exists(out):
            k = max_size / max(img.size)
            img.scale(int(img.size[0] * k), int(img.size[1] * k))
            img.filepath_raw = out
            img.file_format = "JPEG"
            img.save(quality=92)
            print("cached", out)
        bpy.data.images.remove(img)
        img = bpy.data.images.load(out, check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def first_node(nt, kind):
    return next((n for n in nt.nodes if n.type == kind), None)


def skin_material(name, colour=None, bump=None, normal=None, rough=None, rough_value=0.62, bump_strength=0.35,
                  bump_distance=0.02, normal_strength=1.0, ao=None, variation=0.05, spec=0.35, uv_scale=None,
                  hue=0.5, saturation=1.0, value=1.0):
    """a hide material for Cycles: colour map, optional normal map / greyscale bump / roughness / AO maps, a small
    per-animal value shift from the object property "dino_var". Returns (material, node tree, the colour socket that
    feeds Base Color before grading) so loaders can add markings."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]
    uv = None
    if uv_scale:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = uv_scale
        nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
        uv = mp.outputs["Vector"]

    def tex(img):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = img
        if uv is not None:
            nt.links.new(uv, n.inputs["Vector"])
        return n

    col = None
    if colour is not None:
        col = tex(colour).outputs["Color"]
    if ao is not None and col is not None:
        mul = nt.nodes.new("ShaderNodeMix")
        mul.data_type = "RGBA"
        mul.blend_type = "MULTIPLY"
        mul.inputs[0].default_value = 0.6
        nt.links.new(col, mul.inputs[6])
        nt.links.new(tex(ao).outputs["Color"], mul.inputs[7])
        col = mul.outputs[2]
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.name = "DinoGrade"
    if col is not None:
        nt.links.new(col, hsv.inputs["Color"])
    att = nt.nodes.new("ShaderNodeAttribute")
    att.attribute_type = "OBJECT"
    att.attribute_name = "dino_var"
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = value * (1.0 - 2.5 * variation), value * (1.0 + 1.5 * variation)
    nt.links.new(att.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], hsv.inputs["Value"])
    mh = nt.nodes.new("ShaderNodeMapRange")
    mh.inputs["To Min"].default_value, mh.inputs["To Max"].default_value = hue - variation * 0.25, hue + variation * 0.25
    hsv.inputs["Saturation"].default_value = saturation
    nt.links.new(att.outputs["Fac"], mh.inputs["Value"])
    nt.links.new(mh.outputs["Result"], hsv.inputs["Hue"])
    nt.links.new(hsv.outputs["Color"], p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = rough_value
    p.inputs["Specular IOR Level"].default_value = spec
    if rough is not None:
        r = tex(rough)
        mrr = nt.nodes.new("ShaderNodeMapRange")
        mrr.inputs["To Min"].default_value, mrr.inputs["To Max"].default_value = max(0.3, rough_value - 0.2), min(1.0, rough_value + 0.2)
        nt.links.new(r.outputs["Color"], mrr.inputs["Value"])
        nt.links.new(mrr.outputs["Result"], p.inputs["Roughness"])
    nrm = None
    if normal is not None:
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = normal_strength
        nt.links.new(tex(normal).outputs["Color"], nm.inputs["Color"])
        nrm = nm.outputs["Normal"]
    if bump is not None:
        bn = nt.nodes.new("ShaderNodeBump")
        bn.inputs["Strength"].default_value = bump_strength
        bn.inputs["Distance"].default_value = bump_distance
        nt.links.new(tex(bump).outputs["Color"], bn.inputs["Height"])
        if nrm is not None:
            nt.links.new(nrm, bn.inputs["Normal"])
        nrm = bn.outputs["Normal"]
    if nrm is not None:
        nt.links.new(nrm, p.inputs["Normal"])
    return m, nt, hsv


def replace_material(meshes, old_name, new):
    for o in meshes:
        for i, slot in enumerate(o.data.materials):
            if slot is not None and slot.name.split(".")[0] == old_name.split(".")[0] and slot.name.startswith(old_name):
                o.data.materials[i] = new


# ------------------------------------------------------------------ ground paths
class Path:
    """a smooth ground path through (x, y) waypoints (Catmull-Rom), with arc length. closed = a circuit."""

    def __init__(self, waypoints, closed=None, step=0.25):
        P = [Vector((float(x), float(y))) for x, y in waypoints]
        if closed is None:
            closed = (P[0] - P[-1]).length < 1e-6
        if closed and (P[0] - P[-1]).length < 1e-6:
            P = P[:-1]
        self.closed = closed
        n = len(P)
        if closed:
            get = lambda i: P[i % n]                                              # noqa: E731
            segs = range(n)
        else:
            ext = [P[0] + (P[0] - P[1])] + P + [P[-1] + (P[-1] - P[-2])]
            get = lambda i: ext[i + 1]                                            # noqa: E731
            segs = range(n - 1)
        pts = []
        for i in segs:
            p0, p1, p2, p3 = get(i - 1), get(i), get(i + 1), get(i + 2)
            k = max(2, int((p2 - p1).length / step))
            for j in range(k):
                t = j / k
                pts.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                                  + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
        pts.append(get(0) if closed else P[-1])
        self.pts = pts
        self.s = [0.0]
        for a, b in zip(pts, pts[1:]):
            self.s.append(self.s[-1] + (b - a).length)
        self.length = self.s[-1]

    def at(self, d):
        """(x, y) at distance d along the path (wraps on a circuit, runs straight on past the ends otherwise)"""
        L = self.length
        if self.closed:
            d = d % L
        elif d <= 0:
            a, b = self.pts[0], self.pts[1]
            return a + (b - a).normalized() * d
        elif d >= L:
            a, b = self.pts[-2], self.pts[-1]
            return b + (b - a).normalized() * (d - L)
        lo, hi = 0, len(self.s) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if self.s[mid] <= d:
                lo = mid
            else:
                hi = mid
        t = (d - self.s[lo]) / max(self.s[hi] - self.s[lo], 1e-9)
        return self.pts[lo].lerp(self.pts[hi], t)


def bake_path(root, path, loops, phase, ground, wheelbase, z_offset=0.0, roll=None, bob=None):
    """key root location and rotation so it travels the path `loops` times per film loop (a fraction such as 1/3 on
    a circuit shared by 3 identical animals). Height and pitch follow ground(x, y) under the fore and hind feet.
    Where the lap restarts, the key before is CONSTANT and the restart key sits on the following half frame, so the
    jump falls between two motion-blur shutter windows (as in the Jungle module)."""
    ground = ground or (lambda x, y: 0.0)
    L = path.length

    def state(f):
        u = f / N * loops + phase
        d = frac(u) * L
        p = path.at(d)
        a, b = path.at(d - wheelbase / 2), path.at(d + wheelbase / 2)
        za, zb = ground(a.x, a.y), ground(b.x, b.y)
        heading = math.atan2(b.y - a.y, b.x - a.x)
        pitch_up = math.atan2(zb - za, max((b - a).length, 1e-6))
        return [p.x, p.y, 0.5 * (za + zb) + z_offset, 0.0, -pitch_up, heading], math.floor(u)

    frames, rows, interp = [], [], []
    prev = None
    for f in FRAMES:
        st, lap = state(f)
        if prev is not None and (prev[1] == lap or path.closed):       # keep the heading continuous within a lap
            while st[5] - prev[0][5] > math.pi:
                st[5] -= 2 * math.pi
            while st[5] - prev[0][5] < -math.pi:
                st[5] += 2 * math.pi
        frames.append(f)
        rows.append(st)
        _nxt, lap2 = state(f + 1)
        if lap2 != lap and not path.closed:                            # the lap restarts before the next frame
            interp.append(CONSTANT)
            st_h, _ = state(f + 0.5)
            frames.append(f + 0.5)
            rows.append(st_h)
            interp.append(LINEAR)
            prev = (st_h, lap2)
        else:
            interp.append(LINEAR)
            prev = (st, lap)
    root.rotation_mode = "XYZ"
    for i in range(3):
        set_keys(root, "location", i, [r[i] for r in rows], frames, interp)
        set_keys(root, "rotation_euler", i, [r[3 + i] for r in rows], frames, interp)
    return L


# ------------------------------------------------------------------ pose maths (armature space, no scene updates)
class Skeleton:
    """forward kinematics for an armature in plain Python: rest matrices from the bones, pose = per-bone local
    rotation (quaternion) and location. Lets a bake work out where the head or a shoulder is on every frame, and
    turn 'pitch this bone up 10 degrees in the animal's side view' into the bone's own local rotation."""

    def __init__(self, arm, to_root):
        self.arm = arm
        self.to_root = to_root.copy()                     # armature space -> root space (metres)
        self.inv_root = to_root.inverted()
        self.rest = {b.name: b.matrix_local.copy() for b in arm.data.bones}
        self.parent = {b.name: (b.parent.name if b.parent else None) for b in arm.data.bones}
        self.local = {}
        for b in arm.data.bones:
            self.local[b.name] = (self.rest[b.parent.name].inverted() @ self.rest[b.name]) if b.parent else self.rest[b.name].copy()
        rot_root = self.to_root.to_3x3().normalized()
        self.axes = {}
        for b in arm.data.bones:                          # the root-space X, Y, Z axes in each bone's own frame
            r = (rot_root @ self.rest[b.name].to_3x3().normalized()).inverted()
            self.axes[b.name] = (r @ Vector((1, 0, 0)), r @ Vector((0, 1, 0)), r @ Vector((0, 0, 1)))
        self.scale = self.to_root.to_scale()[0]

    def rot(self, bone, pitch_up=0.0, yaw_left=0.0, roll_right=0.0):
        """local quaternion that turns the bone (and its children) nose-up / to the animal's left / rolling, as seen
        in root space at rest"""
        ax, ay, az = self.axes[bone]
        q = Quaternion()
        if yaw_left:
            q = Quaternion(az, yaw_left) @ q
        if pitch_up:
            q = Quaternion(ay, -pitch_up) @ q
        if roll_right:
            q = Quaternion(ax, roll_right) @ q
        return q

    def loc(self, bone, v_root):
        """a root-space offset (metres) as the bone's local location"""
        r = (self.to_root.to_3x3() @ self.rest[bone].to_3x3())
        return r.inverted() @ Vector(v_root)

    def solve(self, pose, bones=None):
        """pose: {bone: (quat or None, loc Vector or None)} -> {bone: armature-space matrix} for `bones` and their
        ancestors (all bones if None)"""
        out = {}

        def mat(name):
            if name in out:
                return out[name]
            q, l = pose.get(name, (None, None))
            m = self.local[name].copy()
            if l is not None or q is not None:
                basis = (Matrix.Translation(l) if l is not None else Matrix.Identity(4)) @ \
                        (q.to_matrix().to_4x4() if q is not None else Matrix.Identity(4))
                m = m @ basis
            par = self.parent[name]
            if par is not None:
                m = mat(par) @ m
            out[name] = m
            return m
        for b in (bones or self.rest.keys()):
            mat(b)
        return out

    def head(self, mats, bone):
        """root-space position of a bone's head"""
        return self.to_root @ mats[bone].translation

    def tail(self, mats, bone):
        return self.to_root @ (mats[bone] @ Vector((0, self.arm.data.bones[bone].length, 0)))

    def set_world_rot(self, pose, bone, q_world):
        """set a bone's armature-space orientation in a pose dict (keeps its location)"""
        par = self.parent[bone]
        _q, l = pose.get(bone, (None, None))
        base = self.local[bone].copy()
        if l is not None:
            base = base @ Matrix.Translation(l)
        if par is not None:
            base = self.solve(pose, [par])[par] @ base
        pose[bone] = (base.to_quaternion().inverted() @ q_world, l)

    def ik2(self, pose, upper, lower, end, target, pole_root=(1, 0, 0), force=True):
        """analytic two-bone IK in armature space: bend upper/lower so `end`'s head reaches target. The joint keeps
        the side it already bends to; pole_root (a root-space direction) decides when the limb is straight."""
        m = self.solve(pose, [end])
        H, K, A = m[upper].translation, m[lower].translation, m[end].translation
        l1, l2 = (K - H).length, (A - K).length
        to = target - H
        d = min(max(to.length, abs(l1 - l2) + 1e-4), (l1 + l2) * 0.9995)
        dirn = to.normalized()
        pole = (K - H) - dirn * (K - H).dot(dirn)
        hint = self.inv_root.to_3x3() @ Vector(pole_root)
        hint = hint - dirn * hint.dot(dirn)
        if pole.length < 0.02 * l1 or (force and pole.dot(hint) < 0):
            pole = hint
        pole.normalize()
        a = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
        h = math.sqrt(max(l1 * l1 - a * a, 0.0))
        K2 = H + dirn * a + pole * h
        self.set_world_rot(pose, upper, (K - H).rotation_difference(K2 - H) @ m[upper].to_quaternion())
        m = self.solve(pose, [end])
        K3, A3 = m[lower].translation, m[end].translation
        T2 = H + dirn * d
        self.set_world_rot(pose, lower, (A3 - K3).rotation_difference(T2 - K3) @ m[lower].to_quaternion())


# ------------------------------------------------------------------ clips read in Python; planted feet
def clip_curves(action):
    out = {}
    for _cb, fcs in channel_fcurves(action):
        for fc in fcs:
            if not fc.data_path.startswith('pose.bones["'):
                continue
            bone = fc.data_path[12:fc.data_path.index('"]')]
            kind = fc.data_path.rsplit(".", 1)[-1]
            out.setdefault(bone, {}).setdefault(kind, {})[fc.array_index] = fc
    return out


def clip_pose(curves, frame, bones):
    pose = {}
    for b in bones:
        c = curves.get(b)
        if not c:
            continue
        q = l = None
        if "rotation_quaternion" in c:
            r = c["rotation_quaternion"]
            q = Quaternion([r[i].evaluate(frame) if i in r else (1.0 if i == 0 else 0.0) for i in range(4)])
            q.normalize()
        if "location" in c:
            r = c["location"]
            l = Vector([r[i].evaluate(frame) if i in r else 0.0 for i in range(3)])
        pose[b] = (q, l)
    return pose


def foot_lock(proto, clip, legs, step=0.5):
    """Make a walk clip whose feet do not skate. Game walk cycles move each foot back under the body at an uneven
    speed (and differently for each foot), so on the ground the feet slide. Here each foot's fore-and-aft path is
    re-drawn: while it is down it moves back at exactly the body's speed (one stride per cycle), and its swing is
    stretched to join up; the legs are re-bent to that by two-bone IK, the foot keeping the artist's angle.
    legs = [(upper bone, lower bone, foot bone), ...]. Adds proto.clips[clip + "_locked"], sets proto.stride (m at
    scale 1) and returns it."""
    act, a0, a1 = proto.clips[clip]
    sk = Skeleton(proto.arm, proto.fit @ proto.arm_world)
    curves = clip_curves(act)
    bones = list(sk.rest.keys())
    n = int(round((a1 - a0) / step))
    times = [a0 + j * step for j in range(n)]
    poses = [clip_pose(curves, t, bones) for t in times]
    info = []
    legs = [tuple(l) + (l[2],) * (4 - len(l)) for l in legs]      # (upper, lower, end, contact bone: default the end)
    for upper, lower, end, contact in legs:
        xs = [sk.head(sk.solve(p, [contact]), contact).x for p in poses]
        v = [xs[(j + 2) % n] - xs[(j - 2) % n] for j in range(n)]
        best = (0, 0)
        for start in range(n):                                  # the longest run moving backwards = the stance
            if v[start] < 0 and v[(start - 1) % n] >= 0:
                ln = 0
                while ln < n and v[(start + ln) % n] < 0:
                    ln += 1
                if ln > best[1]:
                    best = (start, ln)
        c, D = best
        info.append((c, D, xs[c % n], xs[(c + D) % n], xs))
    strides = [(x0 - x1) / (D / n) for c, D, x0, x1, xs in info]
    S = sum(strides) / len(strides)
    new = {}
    for (upper, lower, end, contact), (c, D, x0, x1, xs) in zip(legs, info):
        E, E2, mid = x0 - x1, S * D / n, (x0 + x1) / 2
        rows = {upper: [], lower: [], end: []}
        for j, p in enumerate(poses):
            m = (j - c) % n
            if m <= D:
                xd = mid + E2 * (0.5 - m / D)
            else:
                xd = mid - E2 / 2 + (xs[j] - x1) * E2 / E
            mats = sk.solve(p, [end])
            q_end = mats[end].to_quaternion()
            tgt = sk.inv_root @ (sk.head(mats, end) + Vector((xd - xs[j], 0.0, 0.0)))
            sk.ik2(p, upper, lower, end, tgt, force=False)
            sk.set_world_rot(p, end, q_end)
            for b in rows:
                q = p[b][0]
                if rows[b] and rows[b][-1].dot(q) < 0:
                    q = -q
                rows[b].append(q.copy())
        new.update(rows)
    act2 = act.copy()
    act2.name = act.name + "_locked"
    ts = times + [a1]
    for _cb, fcs in channel_fcurves(act2):
        for fc in fcs:
            if not fc.data_path.endswith("rotation_quaternion") or not fc.data_path.startswith('pose.bones["'):
                continue
            bone = fc.data_path[12:fc.data_path.index('"]')]
            if bone not in new:
                continue
            vals = [q[fc.array_index] for q in new[bone]]
            vals.append(vals[0] if new[bone][-1].dot(new[bone][0]) > 0 else -vals[0])
            kp = fc.keyframe_points
            kp.clear()
            kp.add(len(ts))
            co = [0.0] * (2 * len(ts))
            co[0::2] = ts
            co[1::2] = vals
            kp.foreach_set("co", co)
            kp.foreach_set("interpolation", [LINEAR] * len(ts))
            fc.update()
    proto.clips[clip + "_locked"] = (act2, a0, a1)
    proto.stride = S
    proto.extra["lock_info"] = dict(stride=S, per_leg=[round(x, 3) for x in strides], duty=[round(D / n, 2) for c, D, *_ in info])
    print("FOOTLOCK", proto.species, proto.extra["lock_info"])
    return S
