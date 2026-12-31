"""The sea turtle: a photogrammetry scan of a real flatback turtle ("Model 53A - Flatback Sea Turtle", Digital Life /
DBCA North West Shelf Flatback Turtle Conservation Program, CC BY 4.0; see shared/assets/aqua/CREDITS.md).

The downloaded .blend is untrusted: only its objects are appended (no text blocks or scripts; it is never opened with
scripts enabled), any animation or drivers that come with them are removed, and the materials are rebuilt here from the
texture files beside it. The model has a skeleton but no swim animation, so the stroke is driven here on whole-number
cycles per loop: the front flippers beat down-and-back / up-and-forward with a twist, the rear flippers paddle, the head
nods slightly. The result faces +x, like every other creature, so creatures.cross can move it."""
import math
import os

import bpy
from mathutils import Vector

import scene as S

DIR = os.path.normpath(os.path.join(S.HERE, "..", "..", "..", "shared", "assets", "aqua", "models", "turtle", "extracted"))
BLEND = os.path.join(DIR, "source", "combo_205_TEMP_MultiResBAKED_POSE.blend")
TEX = os.path.join(DIR, "textures")
PARTS = ["body_rig", "body_multi_1subD", "eye_l", "eye_r", "iris_l", "iris_r",
         "l_front_claw", "l_rear_claw", "r_front_claw", "r_rear_claw"]


def available():
    return os.path.isfile(BLEND)


def _image(name, colour=True):
    img = bpy.data.images.load(os.path.join(TEX, name), check_existing=True)
    if not colour:
        img.colorspace_settings.name = "Non-Color"
    return img


def _textured(name, col, normal=None, spec=None, rough=0.45, coat=0.0):
    m, nt = S.node_mat(name)
    b = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = _image(col)
    S.link(nt, t.outputs["Color"], b.inputs["Base Color"])
    if normal:
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = _image(normal, colour=False)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = 1.0
        S.link(nt, n.outputs["Color"], nm.inputs["Color"])
        S.link(nt, nm.outputs["Normal"], b.inputs["Normal"])
    if spec:                                                  # specular map: brighter = wetter / glossier
        s = nt.nodes.new("ShaderNodeTexImage")
        s.image = _image(spec, colour=False)
        r = nt.nodes.new("ShaderNodeMapRange")
        r.inputs["To Min"].default_value = 0.75
        r.inputs["To Max"].default_value = 0.25
        S.link(nt, s.outputs["Color"], r.inputs["Value"])
        S.link(nt, r.outputs[0], b.inputs["Roughness"])
    else:
        b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = 0.2
    return m


def _materials():
    body = _textured("TurtleScanBody", "body04_col.jpeg", "body03_normal_1subD.jpeg", "body03_spec.jpeg", coat=0.25)
    claw = _textured("TurtleScanClaw", "claw_diffuse.png", rough=0.4)
    iris = _textured("TurtleScanIris", "eye_iris_color.png", "eye_iris_normals.png", rough=0.2)
    eye = _textured("TurtleScanEye", "eye_color.png", rough=0.05, coat=1.0)
    return {"body_multi_1subD": body, "l_front_claw": claw, "l_rear_claw": claw, "r_front_claw": claw,
            "r_rear_claw": claw, "iris_l": iris, "iris_r": iris, "eye_l": eye, "eye_r": eye}


def _swing(rig, bone, axis_arm, expr):
    """rotate a pose bone about a fixed armature-space axis, by the angle expr (radians, in t)"""
    pb = rig.pose.bones[bone]
    local = (rig.data.bones[bone].matrix_local.to_3x3().inverted() @ Vector(axis_arm)).normalized()
    pb.rotation_mode = "AXIS_ANGLE"
    pb.rotation_axis_angle = (0.0, local.x, local.y, local.z)
    S.theta_driver(pb, "rotation_axis_angle", expr, 0)


def turtle(name, L, strokes):
    with bpy.data.libraries.load(BLEND, link=False) as (src, dst):
        dst.objects = [n for n in PARTS if n in src.objects]
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    mats = _materials()
    rig = None
    for o in dst.objects:
        if o is None:
            continue
        bpy.context.collection.objects.link(o)
        if o.animation_data:                                  # nothing from the file may animate or run
            o.animation_data_clear()
        if o.data is not None and getattr(o.data, "animation_data", None):
            o.data.animation_data_clear()
        if o.type == "ARMATURE":
            rig = o
            o.hide_render = True
        elif o.name.split(".")[0] in mats:
            o.data.materials.clear()
            o.data.materials.append(mats[o.name.split(".")[0]])
            for p in o.data.polygons:
                p.use_smooth = True
    # the scan is 1.28 m nose-to-tail along -y with its belly at z=0; turn it to face +x, centre it, scale to L
    k = L / 1.28
    rig.parent = root
    rig.rotation_euler = (0, 0, math.radians(90))
    rig.scale = (k, k, k)
    rig.location = (-0.065 * k, 0, -0.14 * k)
    # swim stroke. Body axis (tail-ward) is +y in the rig; up is +z. Positive flap = flipper down.
    for side, sfx in ((1, "L"), (-1, "R")):
        _swing(rig, f"shoulder_{sfx}", (0, 1, 0), f"{side * 0.62}*sin({strokes}*t) + {side * 0.08}")
        _swing(rig, f"ulna_{sfx}", (0, 0, 1), f"{side * 0.32}*sin({strokes}*t - 0.7)")
        _swing(rig, f"wrist_{sfx}", (1, 0, 0) if side > 0 else (-1, 0, 0), f"0.35*cos({strokes}*t)")
        _swing(rig, f"thigh_{sfx}", (0, 0, 1), f"{-side * 0.18}*sin({strokes}*t + 1.2)")
        _swing(rig, f"shin_{sfx}", (0, 1, 0), f"{side * 0.15}*sin({strokes}*t + 0.6)")
    _swing(rig, "head", (1, 0, 0), f"0.06*sin({strokes}*t + 2.0)")
    _swing(rig, "neckMid1", (0, 0, 1), "0.08*sin(2*t)")
    return root
