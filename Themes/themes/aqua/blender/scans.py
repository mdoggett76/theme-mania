"""Realistic sea life from downloaded models (CC BY 4.0; see themes/aqua/CREDITS.md and shared/assets/ASSETS.md):
great white shark, oceanic manta ray, blue tang and yellow tang; and (CC0 photo scans by ffish.asia / floraZia) a
steephead parrotfish, yellow grouper, multicolorfin rainbowfish (wrasse) and blue-striped angelfish, plus a French
angelfish (CC BY 4.0) in place of the Moorish idol.

prep_scans.py turns each downloaded model into one clean mesh (facing +x, back up, length 1; the manta: wingspan 1)
in its own Blender process, cached in build/aqua/blender/scans/. Here those meshes are appended (meshes only, with
their materials and textures) and placed. Copies of a species share one mesh; each object is scaled to the animal's
size, and the swim and wing-beat geometry nodes bend it, so every movement stays on whole-number cycles per loop.
"""
import os
import subprocess

import bpy

import scene as S

PREP = os.path.join(S.HERE, "prep_scans.py")
MODELS = os.path.normpath(os.path.join(S.HERE, "..", "..", "..", "shared", "assets", "aqua", "models"))
CACHE = os.path.normpath(os.path.join(S.HERE, "..", "..", "..", "build", "aqua", "blender", "scans"))
FILES = {"shark": "shark/realistic_shark.glb", "manta": "manta/giant_oceanic_manta_ray.glb",
         "tang": "bluetang/bluetang.glb", "yellowtang": "yellowtang/yellow_tang.glb",
         "parrot": "parrotfish/steephead_parrotfish.glb", "grouper": "grouper/cc0___yellow_grouper_epinephelus_awoara.glb",
         "wrasse": "wrasse/cc0____multicolorfin_rainbowfish.glb", "angel": "blueangel/cc0___blue-striped_angelfish.glb",
         "idol": "frenchangel/french_angelfish.glb"}


def available(kind):
    return kind in FILES and os.environ.get("AQUA_SCANS", "1") != "0" and os.path.isfile(os.path.join(MODELS, FILES[kind]))


def _cached(kind):
    out = os.path.join(CACHE, f"{kind}.blend")
    src = os.path.join(MODELS, FILES[kind])
    if not os.path.isfile(out) or os.path.getmtime(out) < max(os.path.getmtime(src), os.path.getmtime(PREP)):
        subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", "--python", PREP, "--", kind, out],
                       check=True, stdin=subprocess.DEVNULL)
    return out


def mesh(kind):
    name = f"Scan_{kind}"
    if name in bpy.data.meshes:
        return bpy.data.meshes[name]
    with bpy.data.libraries.load(_cached(kind), link=False) as (src, dst):
        dst.meshes = [name]
    me = dst.meshes[0]
    if kind == "yellowtang":                       # the model has no colour: paint it
        me.materials.clear()
        me.materials.append(yellow_tang_material())
    return me


def place(kind, name, size):
    """an object of this species, `size` metres long (the manta: wingspan)"""
    o = bpy.data.objects.new(name, mesh(kind))
    bpy.context.collection.objects.link(o)
    o.scale = (size, size, size)
    o["scan"] = True
    return o


def yellow_tang_material():
    """bright lemon yellow, a little paler on the belly, with a dark eye ringed in yellow on each side"""
    m, nt = S.node_mat("YellowTangScan")
    n = nt.nodes
    b = n["Principled BSDF"]
    tc = n.new("ShaderNodeTexCoord")
    sep = n.new("ShaderNodeSeparateXYZ")
    S.link(nt, tc.outputs["Object"], sep.inputs[0])

    def math(op, a, bb=0.0):
        node = n.new("ShaderNodeMath")
        node.operation = op
        for k, x in enumerate((a, bb)):
            if isinstance(x, (int, float)):
                node.inputs[k].default_value = x
            else:
                S.link(nt, x, node.inputs[k])
        return node.outputs[0]
    # body colour: belly (low z) slightly paler
    belly = n.new("ShaderNodeMapRange")
    S.link(nt, sep.outputs["Z"], belly.inputs["Value"])
    belly.inputs["From Min"].default_value = -0.25
    belly.inputs["From Max"].default_value = 0.2
    body = n.new("ShaderNodeMix")
    body.data_type = "RGBA"
    S.link(nt, belly.outputs[0], body.inputs["Factor"])
    body.inputs["A"].default_value = (1.0, 0.86, 0.1, 1)
    body.inputs["B"].default_value = (1.0, 0.7, 0.0, 1)
    # eye: distance from the eye centre in the side view (x, z), the same on both sides
    dx = math("SUBTRACT", sep.outputs["X"], 0.317)
    dz = math("SUBTRACT", sep.outputs["Z"], 0.024)
    d = math("SQRT", math("ADD", math("MULTIPLY", dx, dx), math("MULTIPLY", dz, dz)))
    pupil = math("LESS_THAN", d, 0.021)
    ring = math("LESS_THAN", d, 0.029)
    eye_ring = n.new("ShaderNodeMix")
    eye_ring.data_type = "RGBA"
    S.link(nt, ring, eye_ring.inputs["Factor"])
    S.link(nt, body.outputs["Result"], eye_ring.inputs["A"])
    eye_ring.inputs["B"].default_value = (0.55, 0.42, 0.05, 1)
    eye = n.new("ShaderNodeMix")
    eye.data_type = "RGBA"
    S.link(nt, pupil, eye.inputs["Factor"])
    S.link(nt, eye_ring.outputs["Result"], eye.inputs["A"])
    eye.inputs["B"].default_value = (0.01, 0.01, 0.012, 1)
    S.link(nt, eye.outputs["Result"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.45
    b.inputs["Subsurface Weight"].default_value = 0.05
    b.inputs["Subsurface Radius"].default_value = (0.02, 0.015, 0.005)
    b.inputs["Coat Weight"].default_value = 0.1
    b.inputs["Coat Roughness"].default_value = 0.15
    return m
