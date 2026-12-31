"""Jurassic dinosaurs: the downloaded (CC BY) models, loaded safely, scaled to life size, with looping motion for the
40 s backdrop. Import this from the scene (no side effects at import); see dino_core.py for the conventions.

    import dinos as D
    a = D.sauropod("D1")                       # an animal: a.root (place / animate this), a.arm, a.meshes
    a.place(x, y, heading_deg, ground=J.ground_h)
    D.rear_up(a, foliage_height=13.5, phase=0.2)          # or D.idle(a, ...), D.walk(a, waypoints, ...), D.graze(a)

Every animal: root space is metres at life size, +X = nose, +Y = its left, +Z = up, origin on the ground between
the feet (sauropod: between all four feet; D.SAUROPOD_HIND_X is where the hind feet are, for placing a rearing one).

Species (which download serves each, and why, is in themes/jurassic/CREDITS.md):
    sauropod()       Paluxysaurus, 25 m     walk clip; rear_up() and idle() are built here on its own skeleton
    stegosaurus()    8 m                    clips: walk, eat, drink, idle
    triceratops()    8.5 m                  clips: eat, idle; its walk is built here (IK legs, 4-beat amble)
    pachy()          Pachycephalosaurus, 4.5 m   clips: walk, eat low/high, drink, idle
    pterosaur()      5.5 m wingspan         flight cycle; soar() flies a closed circuit

Motion (all exactly periodic over the N = 1,200 frame loop):
    walk(animal, waypoints, loops=1, phase=0.0, ground=fn)   along a ground path, cycle matched to distance
    rear_up(animal, foliage_height, phase)                   sauropod: stand, rear onto hind legs + tail, browse, lower
    idle(animal, phase, look=...)                            sauropod standing: breathing, tail sway, head turns
    graze(animal, phase)                                     Stegosaurus / Triceratops / Pachycephalosaurus feeding
    soar(animal, centre, radii, height, laps, phase)         pterosaur circuit

Test scene:  blender -b --factory-startup --disable-autoexec --python themes/jurassic/blender/dinos.py -- demo <out.blend>
"""
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dino_core as C  # noqa: E402
from dino_core import N, Animal, Path  # noqa: E402,F401

B = C.B


def _tex(*parts):
    return os.path.join(C.MODELS, *parts)


# ================================================================== sauropod (Paluxysaurus)
PALUXY = os.path.join("paluxysaurus", "extracted")
SAUROPOD_LENGTH = 25.0
SAUROPOD_FEET = ("ANIM_P:j_right_ankle_bind", "ANIM_P:j_left_ankle_bind",
                 "ANIM_P:j_right_ankle_bind.001", "ANIM_P:j_left_ankle_bind.001")


def _sauropod_proto():
    if "sauropod" in C._PROTOS:
        return C._PROTOS["sauropod"]
    objs, new = C.import_model(os.path.join(PALUXY, "source", "testI.fbx"))
    p = C.Proto("sauropod")
    C.register_proto(p, objs)
    act = next(a for a in new["actions"] if "Take 001" in a.name)
    C.drop_object_motion(act)
    C.close_loop(act, 1, 81)
    p.clips["walk"] = (act, 1, 81)
    p.walk_clip = "walk"
    C.clear_anim(p.arm)
    C.make_fit(p, (0, -1, 0), SAUROPOD_LENGTH, feet=SAUROPOD_FEET, lift=0.60)   # the bind pose is on tiptoe
    side = lambda n: [tuple(f"ANIM_P:j_{s}_{v}" for v in (a, b, c, d)) for s in ("left", "right")   # noqa: E731
                      for a, b, c, d in n]
    C.foot_lock(p, "walk", side([("thigh_bind", "knee_bind", "ankle_bind", "ball_bind"),
                                  ("shoulder_bind", "elbo_bind", "ankle_bind.001", "toe03_02_bind")]))
    p.walk_clip = "walk_locked"
    # materials: the FBX arrives with empty materials; the colour maps and greyscale displacement maps are separate
    t = lambda n, cs="sRGB": C.cached_image(_tex(PALUXY, "textures", n), 4096, cs)          # noqa: E731
    skins = []
    for mat, colour, disp in (("body", "legBody.jpg", "body_DisA.jpg"), ("neck_tail", "neck_tail.jpg", "tail_Dis.jpg"),
                              ("head", "Head.jpg", "head_dis1.jpg")):
        m, nt, hsv = C.skin_material("Sauropod_" + mat, colour=t(colour), bump=t(disp, "Non-Color"), rough_value=0.66,
                                     bump_strength=0.5, bump_distance=0.03, variation=0.06)
        C.replace_material(p.meshes, mat, m)
        skins.append(nt)
    # markings in the owner's palette (light green, pale belly, rust bands, ochre flank line): see dino_paint.py
    sk = C.Skeleton(p.arm, p.fit @ p.arm_world)
    rest = sk.solve({}, None)
    line = ([(b, r) for b, r in zip([S.TAIL_END] + S.TAIL[::-1], [0.10, 0.14, 0.18, 0.24, 0.30, 0.38, 0.47, 0.58, 0.70, 0.84, 0.98])]
            + [(S.HIPS, 1.45)] + [(b, 1.6) for b in S.SPINE] + [(S.SPINE_END, 1.45), (S.NECK[0], 1.0)]
            + [(b, r) for b, r in zip(S.NECK[1:], [0.82, 0.70, 0.60, 0.52, 0.46, 0.42])] + [(S.HEAD, 0.34), (S.MOUTH, 0.26)])
    pts = sorted((sk.head(rest, b).x, sk.head(rest, b).z, r) for b, r in line)
    pts = [q for i, q in enumerate(pts) if i == 0 or q[0] - pts[i - 1][0] > 0.05]
    body = max(p.meshes, key=lambda o: len(o.data.vertices))
    for nt in skins:
        paint.sauropod(nt, p, body, [(x, z) for x, z, r in pts], [(x, r) for x, z, r in pts])
    eye, nt, hsv = C.skin_material("Sauropod_eye", colour=t("EyeBase.jpg"), rough_value=0.25, variation=0.0)
    C.replace_material(p.meshes, "eye1", eye)
    return p


def sauropod(name=None, scale=1.0, collection=None, var=None, lod=False):
    """the long-neck (Paluxysaurus model at Diplodocus size: 25 m nose to tail at scale 1). Faces +X.
    lod=True (or a ratio): a decimated copy of the mesh, for animals 100 m or more from the camera."""
    return C.spawn(_sauropod_proto(), name, scale, collection, var=var, lod=lod)


# ---------------------------------------------------------------- sauropod: rear up to feed, and standing idle
import dino_sauropod as S  # noqa: E402
import dino_paint as paint  # noqa: E402


def _rig(animal):
    if "rig" not in animal.info:
        animal.info["rig"] = S.Rig(animal)
    return animal.info["rig"]


def sauropod_hind_x(animal):
    """root-space x of the midpoint between the hind feet (negative: behind the origin)"""
    return _rig(animal).hind_mid.x


def place_hind(animal, x, y, heading_deg=0.0, ground=None, z=None):
    """place a sauropod so the midpoint between its HIND feet is at (x, y) (what a rearing animal pivots on)"""
    a = math.radians(heading_deg)
    hx = sauropod_hind_x(animal)
    px, py = x - hx * math.cos(a), y - hx * math.sin(a)
    zz = z if z is not None else (ground(x, y) if ground else 0.0)
    animal.root.location = (px, py, zz)
    animal.root.rotation_euler = (0, 0, a)
    return animal


def rear_up(animal, foliage_height=13.5, phase=0.0, reach=None, amp=0.72, seed=None, side=1.0, neck_rest_deg=-14.0):
    """the feeding cycle, once per 1,200-frame loop: stands, sinks back onto its hind legs, rears up with the tail
    braced on the ground, stretches its neck to foliage at `foliage_height` metres above its feet, browses for about
    13 s, lets itself down, settles, stands. phase (0..1) shifts the whole cycle so a herd is staggered.
    amp = how far it rears (1.0: pelvis 39 degrees, chest 59; default 0.72); the neck's forward arc is solved so the mouth is at
    foliage_height. Give `reach` (metres from the hind feet forward to the mouth) to have amp solved as well.
    seed varies the small movements; side=-1 mirrors them (which fore foot leaves first, which way it sways).
    Returns dict(mouth=(x, y, z) in root space at mid browse, reach_ahead_of_hind_feet=..., amp=..., bend_deg=...)."""
    rig = _rig(animal)
    seed = phase * 3.7 + 0.13 if seed is None else seed
    nr = math.radians(neck_rest_deg)
    m = animal.scale
    amp, bend, mouth = S.solve_reach(rig, foliage_height, reach, amp, seed, nr)
    rig.bake(lambda f: S.rear_controls(f / N + phase, amp, bend, seed, nr, side))
    info = dict(amp=amp, bend_deg=math.degrees(bend), mouth=tuple(mouth), reach_ahead_of_hind_feet=mouth.x - rig.hind_mid.x,
                top_from=C.frac(0.31 - phase), top_to=C.frac(0.68 - phase))
    animal.info["rear_up"] = info
    return info


def idle(animal, phase=0.0, neck_deg=0.0, look_deg=28.0, browse_low=0.0, seed=None, side=1.0):
    """sauropod standing: weight shifting from side to side, breathing, the tail swaying, slow head turns.
    neck_deg raises (+) or lowers (-) the neck from the model's 45 degree carriage; browse_low (0..1) makes it dip
    its head to low plants twice a loop."""
    rig = _rig(animal)
    seed = phase * 2.9 + 0.31 if seed is None else seed
    rig.bake(lambda f: S.idle_controls(f / N + phase, seed, math.radians(neck_deg), math.radians(look_deg), browse_low, side))
    return animal


# ================================================================== Stegosaurus
STEGO = os.path.join("stegasaurus 1", "extracted", "source", "StegasaurusSF", "Stegasaurus")


def _plate_flush(nt, hsv, colour=(1.0, 0.17, 0.02, 1), v_min=0.775, u_min=0.905, strength=0.85):
    """Stegosaurus plates flush red-orange: in this model's UV layout the plates and tail spikes sit in a band
    along the top (and a strip down the right) of the texture, so the mask is made from the UV"""
    p = nt.nodes["Principled BSDF"]
    uv = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(uv.outputs["UV"], sep.inputs[0])
    top = nt.nodes.new("ShaderNodeMapRange")
    top.interpolation_type = "SMOOTHSTEP"
    top.inputs["From Min"].default_value, top.inputs["From Max"].default_value = v_min - 0.01, v_min + 0.015
    nt.links.new(sep.outputs["Y"], top.inputs["Value"])
    right = nt.nodes.new("ShaderNodeMapRange")
    right.interpolation_type = "SMOOTHSTEP"
    right.inputs["From Min"].default_value, right.inputs["From Max"].default_value = u_min - 0.005, u_min + 0.01
    nt.links.new(sep.outputs["X"], right.inputs["Value"])
    mx = nt.nodes.new("ShaderNodeMath")
    mx.operation = "MAXIMUM"
    nt.links.new(top.outputs["Result"], mx.inputs[0])
    nt.links.new(right.outputs["Result"], mx.inputs[1])
    def step(sock, a, b):
        n = nt.nodes.new("ShaderNodeMapRange")
        n.interpolation_type = "SMOOTHSTEP"
        n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = a, b
        nt.links.new(sock, n.inputs["Value"])
        return n.outputs["Result"]

    def mul(a, b):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = "MULTIPLY"
        for i, v in enumerate((a, b)):
            if isinstance(v, float):
                n.inputs[i].default_value = v
            else:
                nt.links.new(v, n.inputs[i])
        return n.outputs[0]
    # the head's island sits inside the band (u 0.44-0.60, v below 0.905): leave it green
    not_head = mul(mul(step(sep.outputs["X"], 0.61, 0.59), step(sep.outputs["X"], 0.43, 0.45)), step(sep.outputs["Y"], 0.915, 0.90))
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(not_head, inv.inputs[1])
    amt = nt.nodes.new("ShaderNodeMath")
    amt.operation = "MULTIPLY"
    nt.links.new(mul(mx.outputs[0], inv.outputs[0]), amt.inputs[0])
    amt.inputs[1].default_value = strength
    src = hsv.outputs["Color"]
    lum = nt.nodes.new("ShaderNodeRGBToBW")                  # keep the texture's light and dark, change its colour
    nt.links.new(src, lum.inputs["Color"])
    gain = nt.nodes.new("ShaderNodeMath")
    gain.operation = "MULTIPLY"
    gain.inputs[1].default_value = 5.4
    nt.links.new(lum.outputs["Val"], gain.inputs[0])
    tint = nt.nodes.new("ShaderNodeMix")
    tint.data_type = "RGBA"
    tint.blend_type = "MULTIPLY"
    tint.inputs[0].default_value = 1.0
    tint.inputs[6].default_value = colour
    nt.links.new(gain.outputs[0], tint.inputs[7])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(amt.outputs[0], mix.inputs[0])
    nt.links.new(src, mix.inputs[6])
    nt.links.new(tint.outputs[2], mix.inputs[7])
    nt.links.new(mix.outputs[2], p.inputs["Base Color"])
    return mix


def _game_clips(p, new, prefix, table, cycles=()):
    for short, name in table.items():
        act = C.clip_named(new["actions"], "|" + prefix + name)
        C.drop_object_motion(act)
        a0, a1 = act.frame_range
        if short in cycles:
            C.close_loop(act, a0, a1)
        p.clips[short] = (act, a0, a1)


def _stegosaurus_proto():
    if "stegosaurus" in C._PROTOS:
        return C._PROTOS["stegosaurus"]
    objs, new = C.import_model(os.path.join(STEGO, "Stegasaurus_20K.fbx"))
    p = C.Proto("stegosaurus")
    C.register_proto(p, objs)
    _game_clips(p, new, "Stegasaurus_", dict(walk="Walk", eat="Eat", drink="Drink", idle="IdleA", idle2="IdleB"),
                cycles=("walk", "idle", "idle2"))
    p.walk_clip = "walk"
    C.clear_anim(p.arm)
    C.make_fit(p, (0, -1, 0), 8.0, feet=("Foot.L", "Foot.R", "BackFoot.L", "BackFoot.R"))
    C.foot_lock(p, "walk", [("UpperArm.L", "LowerArm.L", "Foot.L", "Toes.L"), ("UpperArm.R", "LowerArm.R", "Foot.R", "Toes.R"),
                            ("UpperLeg.L", "LowerLeg.L", "BackFoot.L", "BackToes.L"),
                            ("UpperLeg.R", "LowerLeg.R", "BackFoot.R", "BackToes.R")])
    p.walk_clip = "walk_locked"
    p.extra["wheelbase"] = 2.6
    t = lambda n, cs="sRGB": C.cached_image(_tex(STEGO, "Textures", n), 4096, cs)           # noqa: E731
    m, nt, hsv = C.skin_material("Stego_skin", colour=t("Material_Base_color.png"), normal=t("Material_Normal_OpenGL.png", "Non-Color"),
                                 rough=t("Material_Roughness.png", "Non-Color"), ao=t("Material_Mixed_AO.png", "Non-Color"),
                                 rough_value=0.68, variation=0.07)
    _plate_flush(nt, hsv)
    paint.mottle(nt, paint.rest_position(nt, p, max(p.meshes, key=lambda o: len(o.data.vertices))), cell=0.13, strength=0.3,
                 value=0.13)
    C.replace_material(p.meshes, "Material", m)
    eye, nt, hsv = C.skin_material("Stego_eyes", colour=t("Other_AlbedoStega.png"), rough_value=0.2, variation=0.0)
    C.replace_material(p.meshes, "Eyes", eye)
    return p


def stegosaurus(name=None, scale=1.0, collection=None, var=None):
    """Stegosaurus, 8 m at scale 1, green hide with red-orange plates. Faces +X. Clips: walk, eat, drink, idle, idle2."""
    return C.spawn(_stegosaurus_proto(), name, scale, collection, var=var)


# ================================================================== Pachycephalosaurus
PACHY = os.path.join("pachycephalasaurus", "extracted", "source", "PachySF", "Pachy")


def _pachy_proto():
    if "pachy" in C._PROTOS:
        return C._PROTOS["pachy"]
    objs, new = C.import_model(os.path.join(PACHY, "Pachycephalasaurus_24K.fbx"))
    p = C.Proto("pachy")
    C.register_proto(p, objs)
    _game_clips(p, new, "Pachycephalasaurus_", dict(walk="Walk", eat="EatLow", eat_high="EatHigh", drink="Drink",
                                                    idle="IdleA", idle2="IdleB"), cycles=("walk", "idle", "idle2"))
    p.walk_clip = "walk"
    C.clear_anim(p.arm)
    C.make_fit(p, (0, -1, 0), 4.5, feet=("Foot.L", "Foot.R"))
    p.stride = 1.33 * p.fit.to_scale()[0]
    p.extra["wheelbase"] = 1.0
    t = lambda n, cs="sRGB": C.cached_image(_tex(PACHY, "Textures", n), 4096, cs)           # noqa: E731
    mats = {}
    for variant, pattern in (("green", "ProtoMaleTexturePatternGreen.png"), ("red", "ProtoMaleTexturePatternRed.png"),
                             ("brown", "ProtoMaleTexturePatternBrown.png")):
        m, nt, hsv = C.skin_material("Pachy_" + variant, colour=t(pattern), normal=t("Pachycephalasaurus_Normal.png", "Non-Color"),
                                     ao=t("Pachycephalasaurus_AO.png", "Non-Color"), rough_value=0.6, variation=0.08)
        # the scale pattern is a separate grey map: multiply it in, and darken the pastel pattern to a hide colour
        scales = nt.nodes.new("ShaderNodeTexImage")
        scales.image = t("Pachycephalasaurus_Scales_Albedo.png")
        mul = nt.nodes.new("ShaderNodeMix")
        mul.data_type = "RGBA"
        mul.blend_type = "MULTIPLY"
        mul.inputs[0].default_value = 0.85
        gm = nt.nodes.new("ShaderNodeGamma")
        gm.inputs["Gamma"].default_value = 1.25
        nt.links.new(hsv.outputs["Color"], gm.inputs["Color"])
        nt.links.new(gm.outputs["Color"], mul.inputs[6])
        br = nt.nodes.new("ShaderNodeBrightContrast")
        br.inputs["Bright"].default_value = 0.55
        nt.links.new(scales.outputs["Color"], br.inputs["Color"])
        nt.links.new(br.outputs["Color"], mul.inputs[7])
        nt.links.new(mul.outputs[2], nt.nodes["Principled BSDF"].inputs["Base Color"])
        mats[variant] = m
    C.replace_material(p.meshes, "Body_Mat", mats["green"])
    other, nt, hsv = C.skin_material("Pachy_other", colour=t("Other_AlbedoPachy.png"), normal=t("Other_Normal.png", "Non-Color"),
                                     rough_value=0.3, variation=0.0)
    C.replace_material(p.meshes, "Other_Mat", other)
    p.extra["variants"] = mats
    return p


def pachy(name=None, scale=1.0, collection=None, var=None, variant="green"):
    """Pachycephalosaurus, 4.5 m at scale 1. variant: "green", "red" or "brown" markings. Faces +X.
    Clips: walk, eat (low), eat_high, drink, idle, idle2."""
    p = _pachy_proto()
    a = C.spawn(p, name, scale, collection, var=var)
    if variant != "green":
        for o in a.meshes:                                  # a per-object material: the mesh data stays shared
            for slot in o.material_slots:
                if slot.material is p.extra["variants"]["green"]:
                    slot.link = "OBJECT"
                    slot.material = p.extra["variants"][variant]
    return a


# ================================================================== Triceratops
TRIKE = os.path.join("triceratops 1", "extracted")


def _triceratops_proto():
    if "triceratops" in C._PROTOS:
        return C._PROTOS["triceratops"]
    objs, new = C.import_model(os.path.join(TRIKE, "source", "trike.fbx"))
    p = C.Proto("triceratops")
    C.register_proto(p, objs)
    for short, name, excl in (("eat", "|Armature|eating", ()), ("idle", "|Armature|idle", ()),
                              ("idle2", "|idle", ("|Armature|idle",)), ("bite", "|Armature|bite", ())):
        act = C.clip_named(new["actions"], name, excl)
        C.drop_object_motion(act)
        a0, a1 = act.frame_range
        p.clips[short] = (act, a0, a1)
    C.clear_anim(p.arm)
    C.make_fit(p, (0, -1, 0), 8.5, feet=("Bone.015.L", "Bone.015.R", "Bone.022.L", "Bone.022.R"))
    t = lambda n, cs="sRGB": C.cached_image(_tex(TRIKE, "textures", n), 4096, cs)           # noqa: E731
    m, nt, hsv = C.skin_material("Trike_skin", colour=t("triceraptors.png"), normal=t("trike1.png", "Non-Color"),
                                 rough_value=0.7, variation=0.07, value=1.15, normal_strength=1.6)
    # the paint is a very dark teal with an orange belly: turn the teal (more blue than red) into a lighter olive
    # green and leave the warm markings alone
    src = hsv.outputs["Color"]
    sepc = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(src, sepc.inputs["Color"])
    cool = nt.nodes.new("ShaderNodeMath")
    cool.operation = "SUBTRACT"
    nt.links.new(sepc.outputs["Blue"], cool.inputs[0])
    nt.links.new(sepc.outputs["Red"], cool.inputs[1])
    mask = nt.nodes.new("ShaderNodeMapRange")
    mask.inputs["From Min"].default_value, mask.inputs["From Max"].default_value = -0.01, 0.03
    nt.links.new(cool.outputs[0], mask.inputs["Value"])
    lum = nt.nodes.new("ShaderNodeRGBToBW")
    nt.links.new(src, lum.inputs["Color"])
    gain = nt.nodes.new("ShaderNodeMath")
    gain.operation = "POWER"
    gain.inputs[1].default_value = 0.78
    nt.links.new(lum.outputs["Val"], gain.inputs[0])
    olive = nt.nodes.new("ShaderNodeMix")
    olive.data_type = "RGBA"
    olive.blend_type = "MULTIPLY"
    olive.inputs[0].default_value = 1.0
    olive.inputs[6].default_value = (1.25, 1.55, 0.5, 1)
    nt.links.new(gain.outputs[0], olive.inputs[7])
    mixc = nt.nodes.new("ShaderNodeMix")
    mixc.data_type = "RGBA"
    nt.links.new(mask.outputs["Result"], mixc.inputs[0])
    nt.links.new(src, mixc.inputs[6])
    nt.links.new(olive.outputs[2], mixc.inputs[7])
    nt.links.new(mixc.outputs[2], nt.nodes["Principled BSDF"].inputs["Base Color"])
    body = max(p.meshes, key=lambda o: len(o.data.vertices))
    pos = paint.trike_frill(nt, p, body)
    paint.mottle(nt, pos, cell=0.16, strength=0.45)
    C.replace_material(p.meshes, "Material.001", m)
    horn, nt, hsv = C.skin_material("Trike_horn", normal=t("roga.001.png", "Non-Color"), rough_value=0.45, variation=0.0)
    hsv.inputs["Color"].default_value = (0.42, 0.34, 0.22, 1)
    C.replace_material(p.meshes, "Material.003", horn)
    eye, nt, hsv = C.skin_material("Trike_eye", colour=t("eye1.png"), rough_value=0.2, variation=0.0)
    C.replace_material(p.meshes, "Material.002", eye)
    p.stride = 2.7
    p.extra["wheelbase"] = 2.2
    p.extra["walk_builder"] = _trike_walk
    return p


TRIKE_LEGS = {      # foot control bone: (IK bone, chain length, gait offset, lift m)  - a 4-beat lateral-sequence walk
    "Bone.022.L": ("Bone.021.L", 2, 0.00, 0.26),
    "Bone.015.L": ("Bone.014.L", 3, 0.25, 0.30),
    "Bone.022.R": ("Bone.021.R", 2, 0.50, 0.26),
    "Bone.015.R": ("Bone.014.R", 3, 0.75, 0.30),
}


def _trike_walk(animal, T, phase, stride, duty=0.68):
    """the Triceratops download has no walk clip, so its amble is built here: the four foot-control bones (separate
    roots in this rig) step through a 4-beat walk and IK constraints bend the legs to them; the pelvis bobs, rolls
    and sways, the spine counter-swings, the head nods and the tail swings. T = frames per cycle, stride in metres."""
    arm = animal.arm
    sk = C.Skeleton(arm, animal.fit.matrix_basis @ arm.matrix_basis)
    m = animal.scale
    E = duty * stride                                   # how far a foot travels back under the body, metres
    R = math.radians

    def gait(f, off=0.0):
        return C.frac(f / T + phase + off)

    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        for c in list(pb.constraints):
            pb.constraints.remove(c)
    for foot, (ikbone, chain, off, lift) in TRIKE_LEGS.items():
        locs, rots = [], []
        for f in C.FRAMES:
            g = gait(f, off)
            if g < duty:
                x = E / 2 - E * (g / duty)
                z, pitch = 0.0, 0.0
                late = max(0.0, (g / duty - 0.8) / 0.2)
                pitch = -R(10) * late * late                      # the heel peels up before the foot leaves
            else:
                sw = (g - duty) / (1 - duty)
                x = -E / 2 + E * (0.5 - 0.5 * math.cos(math.pi * sw))
                z = lift * m * math.sin(math.pi * sw) ** 1.2
                pitch = -R(10) * (1 - sw) - R(22) * math.sin(math.pi * sw) * (1 - sw) * 1.5 + R(9) * math.sin(math.pi * sw) * sw
            locs.append(tuple(sk.loc(foot, (x, 0.0, z))))
            rots.append(tuple(sk.rot(foot, pitch)))
        pb = arm.pose.bones[foot]
        C.key_vector(pb, "location", locs)
        C.key_vector(pb, "rotation_quaternion", rots)
        c = arm.pose.bones[ikbone].constraints.new("IK")
        c.target = arm
        c.subtarget = foot
        c.chain_count = chain
        c.use_tail = True
        c.use_stretch = False
        c.iterations = 300
    # body: two bobs per cycle (lowest when a fore and a hind foot share the load), roll and sway once per cycle
    def body(f):
        g = gait(f, 0.08)
        return dict(z=-0.035 * m * math.cos(2 * math.tau * g) - 0.03 * m, y=0.05 * m * math.sin(math.tau * g),
                    roll=R(1.6) * math.sin(math.tau * g + 0.4), yaw=R(2.2) * math.sin(math.tau * (g + 0.25)),
                    pitch=R(0.9) * math.sin(2 * math.tau * g + 0.6))
    rows = [body(f) for f in C.FRAMES]
    for b in ("Bone", "Bone.006"):                      # the pelvis and the tail root (a separate root at the pelvis)
        pb = arm.pose.bones[b]
        C.key_vector(pb, "location", [tuple(sk.loc(b, (0.0, r["y"], r["z"]))) for r in rows])
        C.key_vector(pb, "rotation_quaternion", [tuple(sk.rot(b, r["pitch"], r["yaw"], r["roll"])) for r in rows])
    spine = [("Bone.001", -0.9, 0.0), ("Bone.002", -0.5, 0.6), ("Bone.003", -0.3, 0.8), ("Bone.004", -0.2, 1.0)]
    for b, counter, nod in spine:                       # the chest swings against the hips; the head nods and stays level
        C.key_vector(arm.pose.bones[b], "rotation_quaternion",
                     [tuple(sk.rot(b, R(1.6) * nod * math.cos(2 * math.tau * gait(f, 0.16)) - r["pitch"] * 0.3,
                                   counter * r["yaw"] + R(1.2) * nod * math.sin(math.tau * gait(f, 0.4)), counter * 0.5 * r["roll"]))
                      for f, r in zip(C.FRAMES, rows)])
    C.key_vector(arm.pose.bones["Bone.005"], "rotation_quaternion", [tuple(sk.rot("Bone.005", R(15)))] * len(C.FRAMES))   # jaw shut
    for i, b in enumerate(("Bone.007", "Bone.008", "Bone.009", "Bone.010")):
        C.key_vector(arm.pose.bones[b], "rotation_quaternion",
                     [tuple(sk.rot(b, R(1.0) * math.sin(2 * math.tau * gait(f, -0.06 * i)),
                                   R(4.5 + 1.2 * i) * math.sin(math.tau * (gait(f, 0.3) - 0.09 * i)), 0.0)) for f in C.FRAMES])


def triceratops(name=None, scale=1.0, collection=None, var=None):
    """Triceratops, 8.5 m at scale 1. Faces +X. Clips: eat, idle, idle2, bite; walk() builds its walk (no clip)."""
    return C.spawn(_triceratops_proto(), name, scale, collection, var=var)


# ================================================================== pterosaur
def _pterosaur_proto():
    if "pterosaur" in C._PROTOS:
        return C._PROTOS["pterosaur"]
    objs, new = C.import_model(os.path.join("Pteradactal", "animated_flying_pteradactal_dinosaur_loop.glb"))
    p = C.Proto("pterosaur")
    C.register_proto(p, objs)
    act = next(a for a in new["actions"] if a.name.startswith("Animation"))
    C.drop_object_motion(act)
    a0, a1 = act.frame_range
    C.close_loop(act, a0, a1)
    p.clips["fly"] = (act, a0, a1)
    C.clear_anim(p.arm)
    C.make_fit(p, (0, -1, 0), 5.5, length_axis=1, centre_z=True)
    for m in {s.material for o in p.meshes for s in o.material_slots if s.material}:
        pr = C.first_node(m.node_tree, "BSDF_PRINCIPLED")
        if pr:
            pr.inputs["Specular IOR Level"].default_value = 0.3
            if not pr.inputs["Roughness"].is_linked:
                pr.inputs["Roughness"].default_value = 0.6
        m.blend_method = "HASHED" if hasattr(m, "blend_method") else m.blend_method
    return p


def pterosaur(name=None, scale=1.0, collection=None, var=None):
    """pterosaur, 5.5 m wingspan at scale 1, origin at the middle of the body. Faces +X. Clip: fly."""
    return C.spawn(_pterosaur_proto(), name, scale, collection, var=var)


def soar(animal, centre, radii, height, laps=1, phase=0.0, clockwise=False, bank_deg=14.0, flaps=None, bob=0.0):
    """fly a closed ellipse: centre (x, y), radii (rx, ry), height z, `laps` whole laps per loop. The body banks
    into the turn. flaps = how many times the flight clip plays per loop (default: its natural speed, rounded)."""
    act, a0, a1 = animal.proto.clips["fly"]
    k = flaps or max(1, round(N / (a1 - a0)))
    C.clear_anim(animal.arm)
    C.loop_clip(animal.arm, act, a0, a1, N / k, phase=phase * 1.7)
    sgn = -1.0 if clockwise else 1.0
    rx, ry = radii
    rows = []
    for f in C.FRAMES:
        a = sgn * math.tau * (phase + laps * f / N)
        x, y = centre[0] + rx * math.cos(a), centre[1] + ry * math.sin(a)
        dx, dy = -rx * math.sin(a) * sgn, ry * math.cos(a) * sgn
        heading = math.atan2(dy, dx)
        if rows:
            while heading - rows[-1][5] > math.pi:
                heading -= math.tau
            while heading - rows[-1][5] < -math.pi:
                heading += math.tau
        z = height + bob * math.sin(math.tau * (3 * f / N + phase))
        rows.append([x, y, z, -sgn * math.radians(bank_deg), 0.0, heading])
    animal.root.rotation_mode = "XYZ"
    for i in range(3):
        C.set_keys(animal.root, "location", i, [r[i] for r in rows])
        C.set_keys(animal.root, "rotation_euler", i, [r[3 + i] for r in rows])
    return animal


# ================================================================== grazing / standing about (the models' own clips)
GRAZE = {
    "stegosaurus": ["eat", "eat", "idle2", "eat", "drink", "idle", "eat"],
    "pachy": ["eat", "idle", "eat", "eat_high", "idle2", "eat", "drink"],
    "triceratops": ["eat", "eat", "idle", "eat", "idle2", "eat"],
}


def graze(animal, phase=0.0, clips=None, k=None):
    """feeding on the spot from the model's own clips (head down eating, looking up, tail moving), cross-faded and
    stretched slightly so the sequence fits the loop a whole number of times. clips = list of clip names."""
    p = animal.proto
    names = clips or GRAZE[p.species]
    seq = [p.clips[n] for n in names]
    natural = sum(a1 - a0 for _a, a0, a1 in seq)
    k = k or max(1, round(N / natural))
    speed = C.play_sequence(animal.arm, seq, k, phase)
    animal.info["graze"] = dict(speed=speed, k=k)
    return animal


# ================================================================== walking
def natural_speed(animal):
    """metres per second at which the animal's walk clip plays at the speed its artist made it"""
    act, a0, a1 = animal.proto.clips[animal.proto.walk_clip]
    return animal.stride / ((a1 - a0) / C.FPS)


def _neck_action(p):
    """a one-pose action that lowers the sauropod's neck by 45 degrees (layered over the walk clip, COMBINE)"""
    if "neck_action" in p.extra:
        return p.extra["neck_action"]
    sk = C.Skeleton(p.arm, p.fit @ p.arm_world)
    act = bpy.data.actions.new("SauropodNeckLower")
    slot = act.slots.new(id_type="OBJECT", name="neck")
    bag = act.layers.new("pose").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    for i, b in enumerate(S.NECK + [S.HEAD]):
        ang = math.radians(-45) * S.NECK_SHARE[i] if i < 7 else math.radians(16)
        q = sk.rot(b, ang)
        for c in range(4):
            fc = bag.fcurves.new(f'pose.bones["{b}"].rotation_quaternion', index=c)
            fc.keyframe_points.insert(0, q[c])
    p.extra["neck_action"] = act
    return act


def walk(animal, waypoints, loops=1, phase=0.0, ground=None, closed=None, cycles=None, neck_deg=None):
    """walk along a ground path through `waypoints` [(x, y), ...] `loops` times per 1,200-frame loop.

    neck_deg (sauropod only): carry the neck lower than the clip's own high carriage, down to -45.
    Open path (the usual case): the ends must be out of shot; the animal jumps from the end back to the start on a
    half frame. Closed path (first point == last, or closed=True): no jump. loops may be a fraction 1/k for a
    circuit shared by k identical animals at phases i/k (each ends the loop where the next began).
    The walk cycle plays a whole number of times per lap, the nearest to the model's natural stride (cycles=
    overrides it), so the feet stay planted; the body height and pitch follow ground(x, y).
    Returns a dict: speed (m/s), natural_speed, cycles (per lap), stride_error (1.0 = natural stride)."""
    path = waypoints if isinstance(waypoints, Path) else Path(waypoints, closed)
    p = animal.proto
    L = path.length
    k = cycles or max(1, round(L / animal.stride))
    wb = p.extra.get("wheelbase", 0.3 * p.length) * animal.scale
    C.bake_path(animal.root, path, loops, phase, ground, wb)
    T = N / (k * loops)                                   # frames per walk cycle
    C.clear_anim(animal.arm)
    if p.walk_clip:
        act, a0, a1 = p.clips[p.walk_clip]
        C.loop_clip(animal.arm, act, a0, a1, T, phase=k * phase)
        if neck_deg and p.species == "sauropod":                      # carry the neck lower (-) or higher (+)
            na = _neck_action(p)
            tr = animal.arm.animation_data.nla_tracks.new()
            st = tr.strips.new("neck", -4 * N, na)
            st.action_slot = na.slots[0]
            st.action_frame_start, st.action_frame_end = 0, 1
            st.scale = 8 * N
            st.extrapolation = "HOLD"
            st.blend_type = "COMBINE"
            st.use_animated_influence = True
            st.influence = max(0.0, min(1.0, -neck_deg / 45.0))
            st.keyframe_insert("influence", frame=0)
    elif "walk_builder" in p.extra:
        p.extra["walk_builder"](animal, T, k * phase, L / k)
    speed = L * loops / (N / C.FPS)
    info = dict(speed=speed, natural_speed=natural_speed(animal) if p.walk_clip else None, cycles=k,
                stride_error=(L / k) / animal.stride, cycle_seconds=T / C.FPS, length=L)
    animal.info["walk"] = info
    return info


# ================================================================== test scene
def _ground_mat():
    m, nt = B.node_mat("DemoGrass")
    p = nt.nodes["Principled BSDF"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.35
    noise.inputs["Detail"].default_value = 8
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.035, 0.075, 0.018, 1)
    ramp.color_ramp.elements[1].color = (0.10, 0.17, 0.04, 1)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 0.9
    return m


def _demo_tree(x, y, height=15.0, crown=4.5):
    bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=0.6, radius2=0.35, depth=height, location=(x, y, height / 2))
    trunk = bpy.context.object
    m, nt = B.node_mat("DemoTrunk")
    nt.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.09, 0.06, 0.04, 1)
    trunk.data.materials.append(m)
    lm, nt = B.node_mat("DemoLeaves")
    nt.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.03, 0.10, 0.02, 1)
    nt.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.8
    import random
    rnd = random.Random(int(x * 7 + y * 13))
    for i in range(9):
        a, r = rnd.uniform(0, math.tau), rnd.uniform(0.5, crown * 0.65)
        z = height + rnd.uniform(-2.5, 2.0)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=rnd.uniform(1.6, 2.6),
                                              location=(x + r * math.cos(a), y + r * math.sin(a), z))
        bpy.context.object.data.materials.append(lm)
    return trunk


def demo_world(res=(1280, 720), samples=48):
    """flat grassy ground, sun, sky"""
    B.clear()
    bpy.context.preferences.filepaths.use_scripts_auto_execute = False
    bpy.ops.mesh.primitive_plane_add(size=600, location=(0, 0, 0))
    bpy.context.object.data.materials.append(_ground_mat())
    bpy.ops.object.light_add(type="SUN", rotation=(math.radians(58), 0, math.radians(200)))
    sun = bpy.context.object
    sun.data.energy = 4.2
    sun.data.color = (1.0, 0.93, 0.82)
    sun.data.angle = math.radians(1.5)
    w = bpy.data.worlds.new("DemoSky")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    grad = nt.nodes.new("ShaderNodeTexGradient")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0, -math.pi / 2, 0)
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.62, 0.72, 0.80, 1)
    ramp.color_ramp.elements[1].position = 0.6
    ramp.color_ramp.elements[1].color = (0.16, 0.33, 0.68, 1)
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], grad.inputs["Vector"])
    nt.links.new(grad.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0
    B.render_settings(res, engine="CYCLES", samples=samples, motion_blur=False)
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = 0, N


def add_camera(name, location, target, lens=35):
    cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    bpy.context.scene.collection.objects.link(cam)
    cam.location = location
    d = Vector(target) - Vector(location)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.clip_end = 3000
    if bpy.context.scene.camera is None:
        bpy.context.scene.camera = cam
    return cam


def look(species, out):
    """one animal of a species on the test ground, walking on the spot, with side / three-quarter / front cameras"""
    demo_world()
    a = globals()[species]()
    p = a.proto
    for n, (act, a0, a1) in p.clips.items():
        print("CLIP", n, a0, a1, "mismatch", round(C.clip_mismatch(act, a0, a1), 4))
    clip = os.environ.get("DINO_CLIP", p.walk_clip)
    if clip == "walkpath" or (clip is None and "walk_builder" in p.extra):
        print("WALK", walk(a, [(-p.length * 3, 0), (p.length * 3, 0)], phase=0.0))
    elif clip == "graze":
        graze(a)
    elif clip and clip != "rest":
        act, a0, a1 = p.clips[clip]
        C.loop_clip(a.arm, act, a0, a1, (a1 - a0), phase=-a0 / (a1 - a0))
    Lm = p.length
    add_camera("side", (0, -Lm * 1.25, Lm * 0.2), (0, 0, Lm * 0.16), 35)
    add_camera("quarter", (Lm * 0.85, -Lm * 0.8, Lm * 0.25), (0, 0, Lm * 0.15), 35)
    add_camera("front", (Lm * 1.1, -Lm * 0.15, Lm * 0.12), (0, 0, Lm * 0.15), 35)
    add_camera("feet", (0, -Lm * 0.9, Lm * 0.06), (0, 0, Lm * 0.07), 50)
    bpy.ops.wm.save_as_mainfile(filepath=out)
    print("size", p.extra.get("size"), "tris", p.tris, "stride", p.stride)


def demo(out, res=(1280, 720)):
    """the test scene: every species, every motion, on flat ground"""
    demo_world(res)
    flat = lambda x, y: 0.0                                                    # noqa: E731
    report = {}
    _demo_tree(-8.0, 10.0, 15.0)
    _demo_tree(12.0, 16.0, 15.0)
    # three sauropods at the trees: two rearing (staggered), one standing
    r1 = sauropod("RearA")
    place_hind(r1, -19.8, 9.5, 0.0)
    report["RearA"] = rear_up(r1, 13.5, phase=0.0)
    r2 = sauropod("RearB", scale=0.94)
    place_hind(r2, 22.8, 17.0, 185.0)
    report["RearB"] = rear_up(r2, 13.0, phase=0.42, side=-1.0)
    s3 = sauropod("Stander", scale=0.9).place(-6.0, 34.0, 205.0)
    idle(s3, phase=0.3, neck_deg=-18, browse_low=1.0)
    # one sauropod walking across the foreground
    w = sauropod("Walker")
    report["Walker"] = walk(w, [(-40, -44), (0, -42), (40, -44)], phase=0.0, ground=flat, neck_deg=-35)
    # Stegosaurus and Triceratops: one walking, one grazing each
    st1 = stegosaurus("StegoWalk")
    report["StegoWalk"] = walk(st1, [(-44, -24), (-10, -22), (44, -26)], phase=0.35, ground=flat)
    graze(stegosaurus("StegoGraze").place(-27.0, -6.0, 25.0), phase=0.2)
    t1 = triceratops("TrikeWalk")
    report["TrikeWalk"] = walk(t1, [(46, -31), (5, -30), (-46, -33)], phase=0.1, ground=flat)
    graze(triceratops("TrikeGraze").place(27.0, -8.0, 200.0), phase=0.6)
    # Pachycephalosaurus: two feeding, one walking a closed circuit round them
    graze(pachy("PachyA").place(-3.0, -12.0, 40.0), phase=0.0)
    graze(pachy("PachyB", variant="red", scale=0.9).place(2.5, -10.0, 170.0), phase=0.45)
    circuit = [(-9, -12), (-4, -17), (4, -17), (9, -12), (5, -6), (-5, -6)]
    report["PachyWalk"] = walk(pachy("PachyWalk", variant="brown"), circuit, closed=True, phase=0.2, ground=flat)
    # two pterosaurs circling high up
    soar(pterosaur("PteroA"), (0, 60), (70, 32), 42.0, phase=0.1, bank_deg=12)
    soar(pterosaur("PteroB", scale=1.08), (20, 90), (55, 30), 58.0, phase=0.55, clockwise=True, bank_deg=12)
    cam = add_camera("main", (0, -92, 13), (0, -8, 7), 32)
    add_camera("rear_side", (-14, -21, 5.5), (-14, 9.5, 7.5), 30)
    add_camera("rear_quarter", (7, -9, 3.5), (-13, 9.5, 8.0), 30)
    add_camera("rear_back", (-36, -8, 5), (-12, 9.5, 7.5), 35)
    add_camera("walk_side", (0, -70, 3.5), (0, -43, 5.5), 35)
    add_camera("feet", (0, -58, 1.6), (0, -43, 2.0), 50)
    add_camera("small", (0, -44, 4), (0, -14, 1.5), 35)
    add_camera("sky", (0, -30, 2), (5, 70, 50), 50)
    bpy.context.scene.camera = cam
    bpy.ops.wm.save_as_mainfile(filepath=out)
    for k, v in report.items():
        print("DEMO", k, {a: (round(b, 3) if isinstance(b, float) else b) for a, b in v.items()})
    return report


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if argv and argv[0] == "rear":
        demo_world()
        _demo_tree(9.0, 3.5)
        a = sauropod("Rearer")
        print("REAR", rear_up(a, float(os.environ.get("DINO_FOLIAGE", "13.5")), 0.0))
        b = sauropod("Idler")
        b.place(4, 22, 200)
        idle(b, 0.3, neck_deg=-20, browse_low=1.0)
        add_camera("side", (0, -34, 6.5), (-1, 0, 6.5), 35)
        add_camera("quarter", (22, -24, 5), (-1, 0, 7), 35)
        add_camera("rearq", (-24, -20, 4), (0, 0, 7), 35)
        add_camera("close", (4, -17, 3.5), (-3, 0, 5.5), 35)
        add_camera("idle", (4, 22 - 34, 6), (4, 22, 5), 35)
        bpy.ops.wm.save_as_mainfile(filepath=argv[1])
    elif argv and argv[0] == "look":
        look(argv[1], argv[2])
    elif argv and argv[0] == "demo":
        demo(argv[1])                                                   # noqa: F821
