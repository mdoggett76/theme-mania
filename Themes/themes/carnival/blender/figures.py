"""MakeHuman figures for the Carnival performers, built with the MPFB add-on (GPL) from its CC0 asset pack, and the
pieces their circus costumes are made of.

    fig = Figure("Bobo", body=dict(gender=1, weight=0.8, ...), skin="middleage_caucasian_male", ...)
    fig.wear("male_worksuit01")           an outfit from the pack (fitted and skinned by MPFB)
    fig.dye(obj, part, cloth(...))        give one garment of an outfit a material of ours
    fig.inflate(obj, amount)              make an outfit baggy
    fig.paint("suit", field)              a per-vertex value on the body; the skin shader shows a paint layer where it is > 0
    acc = fig.accessories()               a mesh builder for rigid pieces (hats, ruffs, noses, buttons) that follow bones
    fig.finish()                          tidy up: one collection, no helper geometry, no subdivision

All sizes are in the figure's own metres, standing at the origin facing -Y, before the armature object is scaled.
The add-on must be found by Blender: set BLENDER_USER_EXTENSIONS=D:/Tools/Blender/extensions_tm before starting it.
"""
import math
import os

import bmesh
import bpy
import numpy as np

import bltools as B
import kit as K
import mats as M
import mocap as MC
from gnkit import S
from meshkit import MB

TAU = 2 * math.pi
DATA = os.environ.get("MPFB_DATA", r"D:\Tools\Blender\extensions_tm\.user\user_default\mpfb\data")
_HS = None


def mpfb():
    """the add-on's HumanService (enables the add-on on first use; nothing is written to the preferences file)"""
    global _HS
    if _HS is None:
        import addon_utils
        if addon_utils.enable("bl_ext.user_default.mpfb", default_set=True) is None:
            raise RuntimeError("The MakeHuman add-on (MPFB) was not found. Set the environment variable "
                               "BLENDER_USER_EXTENSIONS=D:/Tools/Blender/extensions_tm before running run.py.")
        from bl_ext.user_default.mpfb.services.humanservice import HumanService
        from bl_ext.user_default.mpfb.services.targetservice import TargetService
        _HS = (HumanService, TargetService)
    return _HS


def asset(kind, name, ext=".mhclo"):
    d = os.path.join(DATA, kind, name)
    for f in os.listdir(d):
        if f.endswith(ext):
            return os.path.join(d, f)
    raise FileNotFoundError(f"{kind}/{name}/*{ext}")


# ------------------------------------------------------------------ materials
def _rest(s):
    a = s.nt.nodes.new("ShaderNodeAttribute")
    a.attribute_type, a.attribute_name = "GEOMETRY", "rest"
    return a.outputs["Vector"]


def _lum(s, col):
    n = s.n("ShaderNodeRGBToBW")
    s.link(col, n.inputs[0])
    return n.outputs[0]


def pattern(s, spec):
    """a colour socket (or a plain colour) for a pattern spec, drawn in the garment's rest-pose space so it does not
    swim when the figure moves:
        (r, g, b)                               plain
        ("stripes", a, b, width, axis)          axis 0 = stripes running up the body, 2 = hoops
        ("dots", ground, dot, spacing, size)    polka dots
        ("halves", a, b, z_split)               harlequin: left/right halves, swapped below z_split
        ("checks", a, b, size)                  diamonds
        ("stars", ground, star, spacing)        scattered small sparkles of a second colour
    """
    if not isinstance(spec[0], str):
        return tuple(spec[:3])
    kind = spec[0]
    p = _rest(s)
    x, y, z = s.sep(p)
    if kind == "stripes":
        _, a, b, width, axis = spec
        v = (x, y, z)[axis]
        if axis == 0:                                            # go round the body rather than straight across it
            v = s.m("ADD", x, s.m("MULTIPLY", y, 0.6))
        t = s.m("FRACT", s.m("DIVIDE", v, 2.0 * width))
        return M.mix(s, s.m("GREATER_THAN", t, 0.5), a, b)
    if kind == "dots":
        _, ground, dot, spacing, size = spec
        vo = s.n("ShaderNodeTexVoronoi", Scale=1.0 / spacing, Randomness=0.35)
        s.link(p, vo.inputs["Vector"])
        return M.mix(s, s.m("LESS_THAN", vo.outputs["Distance"], size / spacing), ground, dot)
    if kind == "halves":
        _, a, b, zs = spec
        side = s.m("GREATER_THAN", x, 0.0)
        upper = s.m("GREATER_THAN", z, zs)
        flip = s.m("ABSOLUTE", s.m("SUBTRACT", side, upper))
        return M.mix(s, flip, a, b)
    if kind == "checks":
        _, a, b, size = spec
        u = s.m("FLOOR", s.m("DIVIDE", s.m("ADD", x, z), size))
        v = s.m("FLOOR", s.m("DIVIDE", s.m("SUBTRACT", x, z), size))
        return M.mix(s, s.m("MODULO", s.m("ABSOLUTE", s.m("ADD", u, v)), 2.0), a, b)
    if kind == "stars":
        _, ground, star, spacing = spec
        vo = s.n("ShaderNodeTexVoronoi", Scale=1.0 / spacing, Randomness=1.0)
        s.link(p, vo.inputs["Vector"])
        return M.mix(s, s.m("LESS_THAN", vo.outputs["Distance"], 0.28), ground, star)
    raise ValueError(kind)


def _sequins(s, bsdf, scale=110.0, strength=0.9):
    """tiny mirror discs: every cell of a fine pattern tilts the surface its own way, so the lamps glint off them"""
    vo = s.n("ShaderNodeTexVoronoi", Scale=scale, Randomness=1.0)
    s.link(_rest(s), vo.inputs["Vector"])
    tilt = s.v("SUBTRACT", vo.outputs["Color"], (0.5, 0.5, 0.5))
    geo = s.n("ShaderNodeNewGeometry").outputs["Normal"]
    nrm = s.v("NORMALIZE", s.v("ADD", geo, s.v("SCALE", tilt, scale=strength)))
    s.link(nrm, bsdf.inputs["Normal"])


def cloth(name, colour, image=None, detail=0.6, rough=0.8, metal=0.0, sheen=0.3, sequins=False, lum_ref=0.25,
          keep_light=None, emit=0.0):
    """a costume fabric. colour: a pattern spec. image: the outfit's own texture, used only for its light and dark
    (folds, seams, buttons), scaled so lum_ref becomes the full colour. keep_light = (lo, hi): where the texture is
    brighter than that (a white shirt under a jacket) it stays white."""
    m, nt = B.node_mat(name)
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    col = pattern(s, colour)
    if image is not None:
        tex = s.n("ShaderNodeTexImage")
        tex.image = image
        lum = _lum(s, tex.outputs["Color"])
        shade = s.m("ADD", 1.0 - detail, s.m("MULTIPLY", s.m("DIVIDE", lum, lum_ref), detail))
        shade = s.m("MINIMUM", s.m("MAXIMUM", shade, 0.35), 1.5)
        mul = s.n("ShaderNodeMix")
        mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
        mul.inputs[0].default_value = 1.0
        if isinstance(col, tuple):
            mul.inputs[6].default_value = (*col, 1.0)
        else:
            s.link(col, mul.inputs[6])
        s.link(shade, mul.inputs[7])
        col = mul.outputs[2]
        if keep_light:
            col = M.mix(s, M.ss(s, lum, keep_light[0], keep_light[1]), col, (0.78, 0.76, 0.72))
    if isinstance(col, tuple):
        b.inputs["Base Color"].default_value = (*col, 1.0)
    else:
        s.link(col, b.inputs["Base Color"])
        if emit:
            s.link(col, b.inputs["Emission Color"])
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Sheen Weight"].default_value = sheen
    b.inputs["Emission Strength"].default_value = emit
    if emit and isinstance(col, tuple):
        b.inputs["Emission Color"].default_value = (*col, 1.0)
    if sequins:
        _sequins(s, b)
    m.use_fake_user = True                  # MPFB clears unused materials when it loads an asset
    return m


def plain(name, col, rough=0.5, metal=0.0, emit=0.0, sheen=0.0):
    m = M.flat(name, col, rough=rough, metal=metal, emit=emit)
    m.node_tree.nodes["Principled BSDF"].inputs["Sheen Weight"].default_value = sheen
    m.use_fake_user = True
    return m


def fuzzy(name, col):
    """pom-poms, wigs made of wool: soft, a little glowing so they stay bright at dusk"""
    m, nt = B.node_mat(name)
    s = S(nt)
    b = nt.nodes["Principled BSDF"]
    n = M.noise(s, s.n("ShaderNodeTexCoord").outputs["Object"], 160.0, 3.0, 0.6)
    c = M.mix(s, n, tuple(x * 0.55 for x in col), tuple(min(1.0, x * 1.25) for x in col))
    s.link(c, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.95
    b.inputs["Sheen Weight"].default_value = 0.8
    bp = s.n("ShaderNodeBump", Strength=0.8, Distance=0.01)
    s.link(n, bp.inputs["Height"])
    s.link(bp.outputs[0], b.inputs["Normal"])
    m.use_fake_user = True
    return m


# ------------------------------------------------------------------ the figure
class Figure:
    def __init__(self, name, body, skin, eyes="brown", brows="eyebrow001", hair=None, hair_tint=None, scale=1.0, tall=None, smile=0.6, wig_glow=0.0):
        HS, TS = mpfb()
        self.name = name
        md = TS.get_default_macro_info_dict()
        race = body.pop("race", None)
        md.update(body)
        if race:
            md["race"] = dict(zip(("asian", "caucasian", "african"), race))
        for o in bpy.context.selected_objects:
            o.select_set(False)
        bm = HS.create_human(macro_detail_dict=md)
        if smile:                                               # a friendly face: MakeHuman's own expression shapes
            from bl_ext.user_default.mpfb.services.locationservice import LocationService
            d = os.path.join(LocationService.get_mpfb_data("targets"), "expression", "units", "caucasian")
            for unit, k in (("mouth-corner-puller", 1.0), ("mouth-upward-retraction", 0.25), ("eyebrows-left-up", 0.3), ("eyebrows-right-up", 0.3)):
                try:
                    TS.load_target(bm, os.path.join(d, unit + ".target.gz"), weight=smile * k, name=unit)
                except Exception as e:  # noqa: BLE001
                    print("no expression", unit, e)
        TS.bake_targets(bm)
        bm.name = name
        self.body = bm
        self.arm = HS.add_builtin_rig(bm, "mixamo")
        self.arm.name = self.arm.data.name = name + "Rig"
        self.parts = {}
        self._landmarks()
        if tall:                                                # metres: scale the whole figure to this height
            scale = tall / self.height
        self.arm.scale = (scale,) * 3
        self.scale = scale
        HS.set_character_skin(asset("skins", skin, ".mhmat"), bm, skin_type="MAKESKIN", material_instances=False)
        self.skin_mat = bm.data.materials[0]
        self.skin_mat.name = name + "Skin"
        self.eyes = self._add("eyes", "low-poly", "Eyes")
        self._eye_material(eyes)
        if brows:
            self._add("eyebrows", brows, "Eyebrows")
        self.hair = None
        if hair:
            self.hair = self._add("hair", hair, "Hair")
            if hair_tint:
                self.tint(self.hair, hair_tint, emit=wig_glow)
        self._rest_attribute(bm)
        self._paints = []
        self._acc = None

    # -------------------------------------------------------------- building blocks
    def _add(self, kind, name, atype):
        HS, _ = mpfb()
        o = HS.add_mhclo_asset(asset(kind, name), self.body, asset_type=atype, subdiv_levels=0, material_type="MAKESKIN")
        for m in list(o.modifiers):
            if m.type == "SUBSURF":
                o.modifiers.remove(m)
        o.name = f"{self.name}_{name}"
        self.parts[name] = o
        return o

    def _landmarks(self):
        """centres of MakeHuman's joint cubes, and the tip of the nose"""
        me = self.body.data
        co = np.zeros(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        self.co = co
        gi = {g.index: g.name for g in self.body.vertex_groups}
        sums = {}
        body = np.zeros(len(co), bool)
        for v in me.vertices:
            for g in v.groups:
                nm = gi[g.group]
                if nm.startswith("joint-"):
                    sums.setdefault(nm[6:], []).append(v.index)
                elif nm == "body":
                    body[v.index] = True
        self.is_body = body
        self.lm = {k: co[v].mean(0) for k, v in sums.items()}
        lm = self.lm
        eye_z = (lm["l-eye"][2] + lm["r-eye"][2]) / 2
        sel = body & (np.abs(co[:, 0]) < 0.012) & (co[:, 2] < eye_z) & (co[:, 2] > lm["mouth"][2])
        self.lm["nose"] = co[sel][np.argmin(co[sel][:, 1])]
        self.height = float(co[body][:, 2].max())
        front = body & (np.abs(co[:, 0]) < 0.02)
        self._front = co[front]

    def front_y(self, z, back=False):
        """how far forward (-Y) the body's middle line is at a height (or how far back)"""
        c = self._front[np.abs(self._front[:, 2] - z) < 0.03]
        return float(c[:, 1].max() if back else c[:, 1].min())

    def _rest_attribute(self, obj):
        me = obj.data
        co = np.zeros(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        a = me.attributes.get("rest") or me.attributes.new("rest", "FLOAT_VECTOR", "POINT")
        a.data.foreach_set("vector", co)

    def _eye_material(self, colour):
        img = bpy.data.images.load(os.path.join(DATA, "eyes", "materials", colour + "_eye.png"), check_existing=True)
        m = bpy.data.materials.get("Eye_" + colour)
        if m is None:
            m, nt = B.node_mat("Eye_" + colour)
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = img
            b = nt.nodes["Principled BSDF"]
            nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
            b.inputs["Roughness"].default_value = 0.15
        self.eyes.data.materials.clear()
        self.eyes.data.materials.append(m)

    def image_of(self, obj):
        for n in obj.data.materials[0].node_tree.nodes:
            if n.bl_idname == "ShaderNodeTexImage" and n.image is not None:
                return n.image
        return None

    def tint(self, obj, col, emit=0.0):
        """recolour an asset that keeps its own texture and transparency (hair): texture light-and-dark x colour"""
        mat = obj.data.materials[0]
        nt = mat.node_tree
        b = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
        link = b.inputs["Base Color"].links[0]
        src = link.from_socket
        s = S(nt)
        lum = s.m("MINIMUM", s.m("ADD", 0.35, s.m("MULTIPLY", _lum(s, src), 3.0)), 1.4)
        mul = s.n("ShaderNodeMix")
        mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
        mul.inputs[0].default_value = 1.0
        mul.inputs[6].default_value = (*col, 1.0)
        s.link(lum, mul.inputs[7])
        s.link(mul.outputs[2], b.inputs["Base Color"])
        b.inputs["Roughness"].default_value = 0.6
        if emit:
            s.link(mul.outputs[2], b.inputs["Emission Color"])
            b.inputs["Emission Strength"].default_value = emit

    def wear(self, name):
        o = self._add("clothes", name, "Clothes")
        self._rest_attribute(o)
        return o

    # -------------------------------------------------------------- garments
    def garments(self, obj):
        """the separate pieces of an outfit (shirt, trousers, ...): a list of face-index arrays, biggest first, each
        with its height range. Cached on the object."""
        me = obj.data
        bm = bmesh.new()
        bm.from_mesh(me)
        label = np.full(len(bm.verts), -1, int)
        k = 0
        for v in bm.verts:
            if label[v.index] >= 0:
                continue
            stack = [v]
            label[v.index] = k
            while stack:
                x = stack.pop()
                for e in x.link_edges:
                    o = e.other_vert(x)
                    if label[o.index] < 0:
                        label[o.index] = k
                        stack.append(o)
            k += 1
        flab = np.array([label[f.verts[0].index] for f in bm.faces])
        zc = np.array([f.calc_center_median().z for f in bm.faces])
        xc = np.array([f.calc_center_median().x for f in bm.faces])
        bm.free()
        out = []
        for i in range(k):
            idx = np.nonzero(flab == i)[0]
            out.append(dict(faces=idx, n=len(idx), zmin=zc[idx].min(), zmax=zc[idx].max(), x=xc[idx].mean(), verts=np.nonzero(label == i)[0]))
        out.sort(key=lambda g: -g["n"])
        return out

    def dye(self, obj, mats):
        """mats: a list of (test, material); test(garment dict) picks the garments (first match wins), or a number =
        the n-th biggest garment, or None = everything left"""
        gs = self.garments(obj)
        image = self.image_of(obj)
        me = obj.data
        old = me.materials[0]
        me.materials.clear()
        index = np.zeros(len(me.polygons), np.int32)
        used = []
        for gi, g in enumerate(gs):
            for test, mat in mats:
                ok = test is None or (test == gi if isinstance(test, int) else test(g))
                if ok:
                    if mat == "keep":
                        mat = old
                    if mat not in used:
                        used.append(mat)
                    index[g["faces"]] = used.index(mat)
                    break
            else:
                if old not in used:
                    used.append(old)
                index[g["faces"]] = used.index(old)
        for m in used:
            me.materials.append(m)
        me.polygons.foreach_set("material_index", index)
        return image

    def split_faces(self, obj, test, mat):
        """give the faces whose centre passes test(x, y, z arrays) another material"""
        me = obj.data
        c = np.zeros(len(me.polygons) * 3, np.float32)
        me.polygons.foreach_get("center", c)
        c = c.reshape(-1, 3)
        idx = np.zeros(len(me.polygons), np.int32)
        me.polygons.foreach_get("material_index", idx)
        me.materials.append(mat)
        idx[test(c[:, 0], c[:, 1], c[:, 2])] = len(me.materials) - 1
        me.polygons.foreach_set("material_index", idx)

    def inflate(self, obj, amount, verts=None):
        """push an outfit's surface outwards (metres; a number or a function of the rest position arrays x, y, z)"""
        me = obj.data
        n = len(me.vertices)
        co = np.zeros(n * 3, np.float32)
        nr = np.zeros(n * 3, np.float32)
        me.vertices.foreach_get("co", co)
        me.vertices.foreach_get("normal", nr)
        co, nr = co.reshape(-1, 3), nr.reshape(-1, 3)
        a = amount(co[:, 0], co[:, 1], co[:, 2]) if callable(amount) else np.full(n, amount)
        if verts is not None:
            keep = np.zeros(n, bool)
            keep[verts] = True
            a = np.where(keep, a, 0.0)
        co += nr * np.asarray(a, np.float32)[:, None]
        me.vertices.foreach_set("co", co.ravel())
        me.update()

    def reshape(self, obj, fn):
        """move an outfit's vertices: fn(co [n, 3]) -> new co (big clown shoes)"""
        me = obj.data
        co = np.zeros(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        me.vertices.foreach_set("co", np.asarray(fn(co.reshape(-1, 3).copy()), np.float32).ravel())
        me.update()

    def copy_layer(self, obj, name, test, offset, mat):
        """a second layer over part of an outfit (a waistcoat over a shirt): the faces whose every corner passes
        test(x, y, z) are copied, pushed out by `offset` and given their own material. Skinned like the original."""
        me = obj.data
        new = obj.copy()
        new.data = me.copy()
        new.name = f"{self.name}_{name}"
        for c in obj.users_collection:
            c.objects.link(new)
        bm = bmesh.new()
        bm.from_mesh(new.data)
        co = np.array([v.co[:] for v in bm.verts])
        ok = test(co[:, 0], co[:, 1], co[:, 2])
        kill = [f for f in bm.faces if not all(ok[v.index] for v in f.verts)]
        bmesh.ops.delete(bm, geom=kill, context="FACES")
        bm.to_mesh(new.data)
        bm.free()
        new.data.materials.clear()
        new.data.materials.append(mat)
        self.inflate(new, offset)
        self.parts[name] = new
        return new

    # -------------------------------------------------------------- paint on the skin
    def paint(self, field, mat_args):
        """a layer of paint (or a skin-tight costume) on the body: field(x, y, z, fig) -> one number per vertex, shown
        where it is above zero. mat_args: dict(colour=pattern spec, rough, metal, sheen, sequins, emit). Later layers
        cover earlier ones."""
        me = self.body.data
        nm = f"paint{len(self._paints)}"
        co = self.co
        val = np.asarray(field(co[:, 0], co[:, 1], co[:, 2]), np.float32)
        me.attributes.new(nm, "FLOAT", "POINT").data.foreach_set("value", val)
        self._paints.append((nm, mat_args))

    def _skin_shader(self):
        """one surface whose colour, roughness, metal, glow and (for sequins) normal are mixed layer by layer"""
        nt = self.skin_mat.node_tree
        s = S(nt)
        b = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
        b.inputs["Subsurface Weight"].default_value = 0.0
        if not self._paints:
            b.inputs["Roughness"].default_value = 0.55
            return
        col = b.inputs["Base Color"].links[0].from_socket
        chan = {"rough": 0.55, "metal": 0.0, "sheen": 0.0, "emit": 0.0}
        nrm = None
        geo = s.n("ShaderNodeNewGeometry").outputs["Normal"]

        def fmix(mask, a, v):
            if not isinstance(a, bpy.types.NodeSocket) and abs(a - v) < 1e-6:
                return a
            n = s.n("ShaderNodeMix")
            n.data_type = "FLOAT"
            s.link(mask, n.inputs[0])
            s.link(a, n.inputs[2]) if isinstance(a, bpy.types.NodeSocket) else setattr(n.inputs[2], "default_value", a)
            n.inputs[3].default_value = v
            return n.outputs[0]

        for nm, a in self._paints:
            soft = a.get("soft", 0.0005)
            mask = M.ss(s, s.attr(nm), -soft, soft)
            col = M.mix(s, mask, col, pattern(s, a["colour"]))
            for k, default in (("rough", 0.6), ("metal", 0.0), ("sheen", 0.0), ("emit", 0.0)):
                chan[k] = fmix(mask, chan[k], a.get(k, default))
            if a.get("sequins"):
                vo = s.n("ShaderNodeTexVoronoi", Scale=110.0, Randomness=1.0)
                s.link(_rest(s), vo.inputs["Vector"])
                tilt = s.v("SCALE", s.v("SUBTRACT", vo.outputs["Color"], (0.5, 0.5, 0.5)), scale=s.m("MULTIPLY", mask, 0.9))
                nrm = s.v("ADD", nrm if nrm is not None else geo, tilt)
        s.link(col, b.inputs["Base Color"])
        s.link(col, b.inputs["Emission Color"])
        for k, sock in (("rough", "Roughness"), ("metal", "Metallic"), ("sheen", "Sheen Weight"), ("emit", "Emission Strength")):
            v = chan[k]
            s.link(v, b.inputs[sock]) if isinstance(v, bpy.types.NodeSocket) else setattr(b.inputs[sock], "default_value", v)
        if nrm is not None:
            s.link(s.v("NORMALIZE", nrm), b.inputs["Normal"])

    # -------------------------------------------------------------- rigid accessories
    def accessories(self):
        self._acc = Acc(self)
        return self._acc

    def weight(self, bone):
        """per-vertex weight of the body mesh to a bone (and the bones given with '+')"""
        w = np.zeros(len(self.body.data.vertices), np.float32)
        ids = {self.body.vertex_groups[MC.PFX + b].index for b in bone.split("+") if MC.PFX + b in self.body.vertex_groups}
        for v in self.body.data.vertices:
            for g in v.groups:
                if g.group in ids:
                    w[v.index] += g.weight
        return w

    def finish(self, coll, extras=True):
        self._skin_shader()
        # helper geometry (joint cubes, skirt and hair helpers) is no longer needed
        bm = bmesh.new()
        bm.from_mesh(self.body.data)
        kill = [v for v in bm.verts if not self.is_body[v.index]]
        bmesh.ops.delete(bm, geom=kill, context="VERTS")
        bm.to_mesh(self.body.data)
        bm.free()
        for m in list(self.body.modifiers):
            if m.type == "MASK" and m.vertex_group == "body":
                self.body.modifiers.remove(m)
        self.objects = [self.arm, self.body, *self.parts.values()]
        self.coll = coll
        self._collect(self.objects)
        self.rig = MC.Rig(self.arm)
        if self._acc is None:
            self.accessories()
        if extras:
            self.extras(coll)
        return self

    def _collect(self, objs):
        for o in objs:
            for c in list(o.users_collection):
                c.objects.unlink(o)
            self.coll.objects.link(o)
            for m in list(o.modifiers):
                if m.type == "SUBSURF":
                    o.modifiers.remove(m)

    def extras(self, coll=None):
        """make the object that holds the rigid costume pieces (call once, after the last piece is added)"""
        if self._acc is not None and self._acc.mb.V:
            o = self._acc.to_object()
            self._collect([o])
            self.objects.append(o)
        self._acc = None


class Acc:
    """rigid costume pieces. Everything is added in the figure's rest-pose space and follows one bone."""

    def __init__(self, fig):
        self.fig, self.mb, self.mats, self.names = fig, MB(), [], {}

    def mat(self, m):
        if isinstance(m, int):
            return m
        if m.name not in self.names:
            self.names[m.name] = len(self.mats)
            self.mats.append(m)
        return self.names[m.name]

    def piece(self, bone):
        """a mesh builder whose additions will follow `bone`"""
        return _Piece(self, bone)

    def to_object(self):
        fig = self.fig
        o = self.mb.to_object(fig.name + "_extras", self.mats)
        me = o.data
        bone_attr = np.zeros(len(me.vertices), np.float32)
        me.attributes["bone"].data.foreach_get("value", bone_attr)
        for i, b in enumerate(MC.BONES):
            idx = np.nonzero(np.round(bone_attr) == i)[0]
            if len(idx):
                o.vertex_groups.new(name=MC.PFX + b).add([int(j) for j in idx], 1.0, "REPLACE")
        me.attributes.remove(me.attributes["bone"])
        o.parent = fig.arm
        o.modifiers.new("Armature", "ARMATURE").object = fig.arm
        return o


class _Piece:
    def __init__(self, acc, bone):
        self.acc, self.bone = acc, float(MC.BONES.index(bone))

    def __getattr__(self, prim):
        fn = getattr(self.acc.mb, prim)

        def call(*a, mat=None, **k):
            if mat is not None:
                k["mat"] = self.acc.mat(mat)
            return fn(*a, bone=self.bone, **k)
        return call


# ------------------------------------------------------------------ shapes used by several costumes
def ruff(piece, centre, r0, r1, mat, pleats=22, depth=0.035, tilt=0.0):
    """a pleated clown collar: a ring whose surface zig-zags up and down"""
    n = pleats * 2
    a = np.arange(n + 1) * TAU / n
    zig = np.where(np.arange(n + 1) % 2 == 0, 1.0, -1.0)
    rings = []
    for r, amp in ((r0, 0.25), ((r0 + r1) / 2, 0.8), (r1, 1.0)):
        rings.append(np.stack([np.cos(a) * r, np.sin(a) * r, zig * depth * amp - tilt * np.sin(a) * r], -1) + np.asarray(centre))
    P = np.stack(rings, 1)                                       # [around, across, 3]
    piece.grid(P, mat=mat, smooth=False)
    P2 = P.copy()
    P2[:, :, 2] -= 0.006
    piece.grid(P2[:, ::-1], mat=mat, smooth=False)


def oval(piece, first, centre, k):
    """stretch the parts added to a piece since `first` (= len(piece.acc.mb.V) before they were added) front to back
    by k about the centre: heads are longer than they are wide, and so are the hats that fit them"""
    for a in piece.acc.mb.V[first:]:
        a[:, 1] = centre[1] + (a[:, 1] - centre[1]) * k


def top_hat(piece, centre, r, height, mat, band, brim=1.6, tilt=None, long=1.0):
    """long: front-to-back size over side-to-side size (see oval)"""
    c = np.asarray(centre, float)
    first = len(piece.acc.mb.V)
    prof = [(r * brim, 0.0), (r * brim, 0.012), (r * 1.02, 0.014), (r, 0.05), (r * 1.06, height), (0.0, height)]
    piece.lathe([(0.0, -0.002), (r * brim, 0.0)], c, 20, mat=mat)
    piece.lathe(prof[:3], c, 24, mat=mat)
    piece.lathe(prof[2:5], c, 24, mat=mat)
    piece.lathe(prof[4:], c, 24, mat=mat, smooth=False)
    piece.lathe([(r * 1.03, 0.014), (r * 1.025, 0.05)], c, 20, mat=band, smooth=False)
    oval(piece, first, c, long)


def bowler(piece, centre, r, mat, band, long=1.0):
    c = np.asarray(centre, float)
    first = len(piece.acc.mb.V)
    th = np.linspace(0, math.pi / 2, 7)
    dome = [(r * math.cos(t), 0.035 + r * 0.95 * math.sin(t)) for t in th]
    piece.lathe([(0.0, -0.002), (r * 1.42, 0.004), (r * 1.48, 0.02), (r * 1.4, 0.008), (r, 0.006), (r, 0.035)] + dome[1:], c, 20, mat=mat)
    piece.lathe([(r * 1.012, 0.008), (r * 1.012, 0.035)], c, 20, mat=band, smooth=False)
    oval(piece, first, c, long)


def cone_hat(piece, centre, r, height, mat, pom, lean=(0.0, 0.0)):
    c = np.asarray(centre, float)
    tip = c + [lean[0], lean[1], height]
    piece.cyl(c, tip, r, 0.004, 14, mat=mat, caps=False)
    piece.sphere(tip, r * 0.42, 10, 6, mat=pom)
