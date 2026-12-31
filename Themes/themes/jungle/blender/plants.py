"""Jungle plants, built from code. Units: metres (the full scene is metric; the macro small-life set is in cm).

Every leaf comes from one builder, leaf_mesh(): a grid laid out along +X from the stalk, shaped by an outline,
folded along the midrib, drooping toward the tip, with rows of the grid deleted for splits and tears (banana tears,
monstera slits run along grid rows, so their edges stay clean; holes are small blocks with smoothed rims).
Materials read the grid's UV (u = along the leaf, v = across), so veins and colour follow the leaf's own shape.

Plants:   monstera, banana, heliconia (with red lobster-claw flower spikes), palm, bromeliad, liana (with leaves),
          jungle_tree (buttress roots, limbs, a leafy crown, epiphytes and lianas)
Motion:   every leaf / frond / vine sways in the breeze; whole cycles per loop, so the loop stays seamless.
Test set: lineup() and tree_test(), picked in scene.py with JUNGLE_SET=plants / tree.
"""
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

import bltools as B
import smalllife as S

SPEED = S.SPEED
Z = Vector((0, 0, 1))


# ------------------------------------------------------------------ leaf geometry
def leaf_mesh(name, L, W, outline, nx=40, ny=16, fold=0.1, droop=0.2, curl=0.0, sweep=0.0, back=0.0, ripple=0.0,
              cut=None, seed=0, gaps=None):
    """a leaf along +X from its stalk (origin). outline(u) -> half-width 0..1 at u (0 = base, 1 = tip).
    fold: V-fold up from the midrib; droop: tip bends down; curl: edges roll down; sweep: edges pushed toward the tip
    (side veins angled forward); back: share of the length behind the stalk (heart-shaped bases).
    cut(i, j, u, v) -> True deletes grid face (row i, column j), u/v at the face centre, v in -1..1.
    gaps: {(side, row): (depth, width)} tears along a grid row from the edge in to |v| = depth, opening to `width`
    (metres) at the edge, the leaf on either side bending apart like real torn banana / split monstera leaves."""
    gaps = gaps or {}
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    rp = random.Random(seed).uniform(0, 6.283)
    V, UV, rim = {}, {}, set()
    for i in range(nx + 1):
        u = i / nx
        half = W / 2 * outline(u)
        for j in range(ny + 1):
            v = j / ny * 2 - 1
            y = v * half
            x = L * (u - back) + sweep * abs(y)
            for (gs, gr), (gd, gw) in gaps.items():                   # spread the leaf apart either side of a gap
                if gs * v > gd:
                    f = (abs(v) - gd) / (1 - gd)
                    if i <= gr:
                        x -= gw * 0.5 * f * max(0.0, 1 - (gr - i) / 5)
                    else:
                        x += gw * 0.5 * f * max(0.0, 1 - (i - gr - 1) / 5)
            z = fold * abs(y) - curl * y * y / (W / 2) - droop * L * u * u + ripple * abs(v) * math.sin(u * 23 + rp) * W * 0.06
            vt = bm.verts.new((x, y, z))
            V[i, j] = vt
            UV[vt] = (u, (v + 1) / 2)
            if j in (0, ny) or i in (0, nx):
                rim.add(vt)
    for i in range(nx):
        for j in range(ny):
            u, v = (i + 0.5) / nx, (j + 0.5) / ny * 2 - 1
            if cut and cut(i, j, u, v):
                continue
            g = gaps.get((1 if v > 0 else -1, i))
            if g and abs(v) > g[0]:
                continue
            f = bm.faces.new((V[i, j], V[i + 1, j], V[i + 1, j + 1], V[i, j + 1]))
            for lp in f.loops:
                lp[uvl].uv = UV[lp.vert]
    if gaps:                                                          # gap sides are cut edges, not rims to round off
        rim |= {vt for (i, j), vt in V.items() if (1, i) in gaps or (-1, i) in gaps or (1, i - 1) in gaps or (-1, i - 1) in gaps}
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    if cut:                                                           # round off the stair-steps of cut rims
        for _ in range(3):
            inner = [v for v in bm.verts if v.is_boundary and v not in rim]
            bmesh.ops.smooth_vert(bm, verts=inner, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)           # pinched base and tip
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me


def place_leaf(me, mat, loc, heading, pitch, roll=0.0, parent=None, name="Leaf"):
    """a leaf object at loc, pointing along heading (around Z), tip tilted up by pitch (radians)"""
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    if mat and not me.materials:
        me.materials.append(mat)
    o.rotation_mode = "XYZ"
    o.rotation_euler = (roll, -pitch, heading)
    o.location = loc
    if parent:
        o.parent = parent
    return o


def sway(o, amp, rnd, k=None):
    """gentle breeze on an object's own rotation (keeps its rest angles); whole cycles per loop"""
    k = (k or rnd.randint(7, 12)) * SPEED
    base = tuple(o.rotation_euler)
    for idx, a in ((0, amp), (1, amp * 0.7)):
        ph = rnd.uniform(0, 6.283)
        B.theta_driver(o, "rotation_euler", f"{base[idx]:.4f}+{a:.4f}*sin(t*{k}+{ph:.3f})", idx)


def tube(name, pts, radii, mat, res=3, parent=None):
    """a smooth round stem through pts (world, or parent-local if parent given), radius per point"""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = 1.0, res, True
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for p, a, r in zip(sp.points, pts, radii):
        p.co = (*a, 1)
        p.radius = r
    o = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(o)
    cu.materials.append(mat)
    if parent:
        o.parent = parent
    return o


def arc(p0, p1, p2, n=10):
    """points along a quadratic curve p0 -> p2 bent toward p1"""
    p0, p1, p2 = Vector(p0), Vector(p1), Vector(p2)
    return [(1 - s) ** 2 * p0 + 2 * s * (1 - s) * p1 + s * s * p2 for s in (k / n for k in range(n + 1))]


def heading_of(d):
    return math.atan2(d.y, d.x)


# ------------------------------------------------------------------ materials
def _mix(nt, fac, a, b):
    m = nt.nodes.new("ShaderNodeMix")
    m.data_type = "RGBA"
    for slot, val in ((6, a), (7, b)):
        if isinstance(val, tuple):
            m.inputs[slot].default_value = val + (1,) if len(val) == 3 else val
        else:
            nt.links.new(val, m.inputs[slot])
    if isinstance(fac, float):
        m.inputs[0].default_value = fac
    else:
        nt.links.new(fac, m.inputs[0])
    return m.outputs[2]


def _range(nt, val, a, b):
    r = S.node(nt, "ShaderNodeMapRange")
    r.inputs["From Min"].default_value, r.inputs["From Max"].default_value = a, b
    nt.links.new(val, r.inputs["Value"])
    return r.outputs["Result"]


def _math(nt, op, a, b=None):
    m = S.node(nt, "ShaderNodeMath")
    m.operation = op
    for slot, val in ((0, a), (1, b)):
        if val is None:
            continue
        if isinstance(val, (int, float)):
            m.inputs[slot].default_value = val
        else:
            nt.links.new(val, m.inputs[slot])
    return m.outputs[0]


def leaf_mat(name, dark, light, veins=14, rough=0.4, coat=0.3, glow=0.45, edge=None, base=None, tip=None, spots=0.0):
    """leaf surface from the leaf's UV: side veins (rows), a midrib, mottling, optional coloured edge / base / tip,
    and a translucent part so leaves glow green when the sun is behind them"""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, nt = B.node_mat(name)
    p = nt.nodes["Principled BSDF"]
    uvn = nt.nodes.new("ShaderNodeUVMap")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(uvn.outputs["UV"], sep.inputs["Vector"])
    u = sep.outputs["X"]
    av = _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", _math(nt, "MULTIPLY", sep.outputs["Y"], 2.0), 1.0))   # |v| 0..1
    mid = _range(nt, av, 0.045, 0.0)
    if veins:
        side = _math(nt, "PINGPONG", _math(nt, "MULTIPLY", u, float(veins)), 0.5)
        vein = _math(nt, "MULTIPLY", _range(nt, side, 0.035, 0.0), _range(nt, av, 0.02, 0.12))
        vv = _math(nt, "MAXIMUM", mid, _math(nt, "MULTIPLY", vein, 0.45))
    else:
        vv = mid
    mott = S.node(nt, "ShaderNodeTexNoise", Scale=6.0, Detail=6.0)
    nt.links.new(uvn.outputs["UV"], mott.inputs["Vector"])
    col = _mix(nt, _range(nt, mott.outputs["Fac"], 0.3, 0.75), dark, light)
    col = _mix(nt, _math(nt, "MULTIPLY", vv, 0.6), col, tuple(min(1, c * 1.5 + 0.015) for c in light))
    if base:                                                           # (colour, fraction of the length)
        col = _mix(nt, _range(nt, u, base[1], base[1] * 0.4), col, base[0])
    if tip:
        col = _mix(nt, _range(nt, u, tip[1], min(1.0, tip[1] + 0.2)), col, tip[0])
    if edge:                                                           # dried / coloured margin, ragged
        en = S.node(nt, "ShaderNodeTexNoise", Scale=14.0, Detail=4.0)
        nt.links.new(uvn.outputs["UV"], en.inputs["Vector"])
        e = _math(nt, "ADD", av, _math(nt, "MULTIPLY", en.outputs["Fac"], 0.25))
        col = _mix(nt, _range(nt, e, edge[1], edge[1] + 0.06), col, edge[0])
    if spots:                                                          # age / fungal spots
        sp = S.node(nt, "ShaderNodeTexVoronoi", Scale=30.0)
        nt.links.new(uvn.outputs["UV"], sp.inputs["Vector"])
        col = _mix(nt, _math(nt, "MULTIPLY", _range(nt, sp.outputs["Distance"], 0.09, 0.05), spots), col, (0.12, 0.09, 0.03))
    nt.links.new(col, p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = rough
    p.inputs["Coat Weight"].default_value = coat
    p.inputs["Coat Roughness"].default_value = 0.2
    p.inputs["Subsurface Weight"].default_value = 0.15
    bump = S.node(nt, "ShaderNodeBump", Strength=0.35, Distance=0.002)
    bump.invert = True
    nt.links.new(vv, bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
    nt.links.new(_mix(nt, 0.55, col, (0.32, 0.62, 0.05)), tr.inputs["Color"])
    nt.links.new(bump.outputs["Normal"], tr.inputs["Normal"])
    both = nt.nodes.new("ShaderNodeMixShader")
    both.inputs[0].default_value = glow
    nt.links.new(p.outputs[0], both.inputs[1])
    nt.links.new(tr.outputs[0], both.inputs[2])
    nt.links.new(both.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    return m


def stem_mat(name, a, b, rough=0.55, scale=8.0):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, nt = B.node_mat(name)
    p = nt.nodes["Principled BSDF"]
    n = S.node(nt, "ShaderNodeTexNoise", Scale=scale, Detail=6.0)
    nt.links.new(_mix(nt, _range(nt, n.outputs["Fac"], 0.35, 0.7), a, b), p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = rough
    return m


def bark(name="RainforestBark", scale=1.0):
    """pale grey-brown rainforest bark (metres): vertical grain, lichen patches, moss creeping up from the ground"""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, nt = B.node_mat(name)
    p = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    st = nt.nodes.new("ShaderNodeVectorMath")
    st.operation = "MULTIPLY"
    st.inputs[1].default_value = (scale, scale, scale * 0.15)
    nt.links.new(tc.outputs["Object"], st.inputs[0])
    grain = S.node(nt, "ShaderNodeTexNoise", Scale=9.0, Detail=12.0, Roughness=0.65)
    nt.links.new(st.outputs["Vector"], grain.inputs["Vector"])
    fine = S.node(nt, "ShaderNodeTexNoise", Scale=40.0 * scale, Detail=8.0)
    nt.links.new(tc.outputs["Object"], fine.inputs["Vector"])
    col = _mix(nt, _range(nt, grain.outputs["Fac"], 0.3, 0.7), (0.09, 0.075, 0.055), (0.27, 0.24, 0.19))
    lic = S.node(nt, "ShaderNodeTexNoise", Scale=2.2 * scale, Detail=5.0)
    nt.links.new(tc.outputs["Object"], lic.inputs["Vector"])
    col = _mix(nt, _math(nt, "MULTIPLY", _range(nt, lic.outputs["Fac"], 0.55, 0.7), 0.45), col, (0.3, 0.31, 0.26))   # lichen
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
    mn = S.node(nt, "ShaderNodeTexNoise", Scale=1.3 * scale, Detail=6.0)
    nt.links.new(tc.outputs["Object"], mn.inputs["Vector"])
    moss = _math(nt, "MULTIPLY", _range(nt, sep.outputs["Z"], 5.0, 0.5), _range(nt, mn.outputs["Fac"], 0.42, 0.62))
    col = _mix(nt, _math(nt, "MULTIPLY", moss, 0.85), col, (0.035, 0.075, 0.015))                                                  # moss patches, low down
    nt.links.new(col, p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 0.88
    h = _math(nt, "ADD", grain.outputs["Fac"], _math(nt, "MULTIPLY", fine.outputs["Fac"], 0.4))
    bump = S.node(nt, "ShaderNodeBump", Strength=0.8, Distance=0.03)
    nt.links.new(h, bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    return m


def palm_trunk_mat():
    m = bpy.data.materials.get("PalmTrunk")
    if m:
        return m
    m, nt = B.node_mat("PalmTrunk")
    p = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    w = S.node(nt, "ShaderNodeTexWave", Scale=1.1, Distortion=2.0, Detail=4.0)
    w.bands_direction = "Z"
    nt.links.new(tc.outputs["Object"], w.inputs["Vector"])
    n = S.node(nt, "ShaderNodeTexNoise", Scale=18.0, Detail=8.0)
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
    col = _mix(nt, _range(nt, n.outputs["Fac"], 0.3, 0.7), (0.13, 0.11, 0.085), (0.3, 0.27, 0.22))
    col = _mix(nt, _math(nt, "MULTIPLY", _range(nt, w.outputs["Fac"], 0.85, 1.0), 0.7), col, (0.05, 0.04, 0.03))   # leaf-scar rings
    nt.links.new(col, p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 0.85
    bump = S.node(nt, "ShaderNodeBump", Strength=0.6, Distance=0.02)
    nt.links.new(_math(nt, "ADD", w.outputs["Fac"], n.outputs["Fac"]), bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    return m


def materials():
    M = dict(
        monstera=leaf_mat("MonsteraLeaf", (0.012, 0.055, 0.01), (0.04, 0.12, 0.025), veins=11, rough=0.3, coat=0.45),
        banana=leaf_mat("BananaLeaf", (0.07, 0.17, 0.025), (0.15, 0.27, 0.05), veins=60, rough=0.5, coat=0.15,
                        edge=((0.22, 0.17, 0.06), 0.93), spots=0.4),
        banana_old=leaf_mat("BananaLeafOld", (0.13, 0.14, 0.03), (0.3, 0.24, 0.07), veins=60, rough=0.6, coat=0.05,
                            edge=((0.16, 0.1, 0.04), 0.7), spots=1.0),
        heliconia=leaf_mat("HeliconiaLeaf", (0.03, 0.1, 0.015), (0.09, 0.2, 0.035), veins=50, rough=0.45, coat=0.2,
                           edge=((0.2, 0.16, 0.05), 0.95)),
        bract=leaf_mat("HeliconiaBract", (0.55, 0.02, 0.015), (0.8, 0.05, 0.02), veins=0, rough=0.35, coat=0.5, glow=0.25,
                       tip=((0.95, 0.65, 0.05), 0.72), edge=((0.45, 0.6, 0.08), 0.86)),
        palm=leaf_mat("PalmLeaflet", (0.03, 0.09, 0.015), (0.1, 0.19, 0.04), veins=0, rough=0.45, coat=0.25),
        palm_dead=leaf_mat("PalmDead", (0.17, 0.11, 0.05), (0.32, 0.22, 0.1), veins=0, rough=0.8, coat=0.0, glow=0.2),
        brom=leaf_mat("BromeliadLeaf", (0.04, 0.11, 0.02), (0.12, 0.22, 0.04), veins=0, rough=0.35, coat=0.4,
                      base=((0.3, 0.04, 0.05), 0.35)),
        brom_red=leaf_mat("BromeliadRed", (0.45, 0.02, 0.03), (0.75, 0.06, 0.05), veins=0, rough=0.3, coat=0.5, glow=0.3),
        vine=leaf_mat("VineLeaf", (0.02, 0.08, 0.012), (0.07, 0.17, 0.03), veins=7, rough=0.35, coat=0.35),
        canopy=leaf_mat("CanopyLeaf", (0.025, 0.08, 0.015), (0.09, 0.19, 0.035), veins=8, rough=0.45, coat=0.2, glow=0.5),
        stem=stem_mat("GreenStem", (0.05, 0.13, 0.025), (0.12, 0.2, 0.05)),
        banana_stem=stem_mat("BananaStem", (0.09, 0.16, 0.04), (0.22, 0.17, 0.08), scale=3.0),
        rachis=stem_mat("BractStem", (0.55, 0.08, 0.02), (0.75, 0.2, 0.03)),
        liana=stem_mat("Liana", (0.07, 0.055, 0.035), (0.16, 0.13, 0.08), rough=0.85, scale=4.0),
        bark=bark(),
        palm_trunk=palm_trunk_mat(),
    )
    return M


# ------------------------------------------------------------------ plants
def monstera_leaf(L, rnd, mature=True):
    nx, ny = 72, 44
    ns = rnd.randint(4, 6)
    slits = {}
    for side in (-1, 1):
        for k in range(ns):
            i = int(nx * (0.22 + 0.6 * k / (ns - 1))) + rnd.randint(-2, 2)
            slits[side, i] = (rnd.uniform(0.4, 0.68), L * rnd.uniform(0.025, 0.045))
    rows = sorted({i for _, i in slits})
    holes = set()
    for side in (-1, 1):
        for a, b in zip(rows, rows[1:]):
            if rnd.random() < 0.75:
                holes.add((side, (a + b) // 2))

    def cut(i, j, u, v):
        if u < 0.1 and abs(v) < 0.32 * (1 - u / 0.1):                   # the notch where the stalk joins
            return True
        if not mature:
            return False
        s = 1 if v > 0 else -1
        for r in (i, i + 1):
            if (s, r) in holes and 0.13 < abs(v) < 0.27:
                return True
        return False
    return leaf_mesh("Monstera", L, 0.92 * L, lambda u: math.sin(math.pi * u) ** 0.55 * (1 - 0.18 * u), nx, ny,
                     fold=0.1, droop=0.08, curl=0.08, sweep=0.55, back=0.1, cut=cut, seed=rnd.random(),
                     gaps=slits if mature else None)


def monstera(loc, size=1.0, seed=0, n=11, M=None):
    rnd = random.Random(seed)
    loc = Vector(loc)
    root = S.empty(f"Monstera{seed}", loc=loc)
    for k in range(n):
        az = k * 2.4 + rnd.uniform(-0.3, 0.3)
        d = Vector((math.cos(az), math.sin(az), 0))
        reach, rise = size * rnd.uniform(0.15, 0.45), size * rnd.uniform(0.35, 0.95)
        end = d * reach + Z * rise
        tube("Petiole", arc((0, 0, 0), d * reach * 0.2 + Z * rise * 0.9, end, 8), [0.014 * size] * 3 + [0.01 * size] * 6,
             M["stem"], parent=root)
        L = size * rnd.uniform(0.38, 0.65)
        me = monstera_leaf(L, rnd, mature=L > 0.4 * size)
        o = place_leaf(me, M["monstera"], end, az + rnd.uniform(-0.35, 0.35), -math.radians(rnd.uniform(20, 50)),
                       rnd.uniform(-0.5, 0.5), parent=root, name="MonsteraLeaf")
        sway(o, 0.04, rnd)
    return root


def paddle_leaf(name, L, W, rnd, tears, nx=110, ny=24, droop=0.25, ripple=0.5):
    """banana / heliconia blade: oblong, pointed, torn along the side veins"""
    gaps = {}
    for _ in range(tears):
        i, s = rnd.randint(int(nx * 0.08), int(nx * 0.93)), rnd.choice((-1, 1))
        gaps[s, i] = (1 - rnd.uniform(0.15, 0.95), W * rnd.uniform(0.03, 0.12))
    return leaf_mesh(name, L, W, lambda u: min(1, u / 0.07) ** 0.6 * min(1, (1 - u) / 0.14) ** 0.7, nx, ny,
                     fold=0.08, droop=droop, curl=0.05, sweep=0.12, ripple=ripple, seed=rnd.random(), gaps=gaps)


def banana(loc, height=4.5, seed=0, n=10, M=None):
    rnd = random.Random(seed)
    loc = Vector(loc)
    root = S.empty(f"Banana{seed}", loc=loc)
    top = Z * height * 0.5
    tube("Pseudostem", [Z * (top.z * s) for s in (0, 0.3, 0.7, 1.0)], [0.15, 0.12, 0.1, 0.085], M["banana_stem"], parent=root)
    tube("Furled", [top, top + Z * 0.45 + Vector((0.05, 0, 0)), top + Z * 0.8 + Vector((0.12, 0.02, 0))], [0.05, 0.035, 0.008],
         M["stem"], parent=root)
    sc = height / 4.5
    for k in range(n):
        old = k >= n - 2
        az = k * 2.4 + rnd.uniform(-0.25, 0.25)
        d = Vector((math.cos(az), math.sin(az), 0))
        pet = [top - Z * 0.05 * k, top - Z * 0.05 * k + d * 0.12 + Z * 0.35, top - Z * 0.05 * k + d * 0.3 + Z * 0.5]
        tube("BananaPetiole", pet, [0.04, 0.03, 0.022], M["banana_stem"], parent=root)
        L = sc * rnd.uniform(1.8, 2.4)
        me = paddle_leaf("BananaLeaf", L, L * rnd.uniform(0.36, 0.42), rnd, rnd.randint(5, 12) + (8 if old else 0),
                         droop=0.45 if old else rnd.uniform(0.18, 0.3))
        pitch = math.radians(rnd.uniform(-35, -15) if old else 55 - 45 * k / n + rnd.uniform(-8, 8))
        o = place_leaf(me, M["banana_old" if old else "banana"], pet[-1], az, pitch, rnd.uniform(-0.3, 0.3), root, "BananaLeaf")
        sway(o, 0.05, rnd)
    return root


def heliconia(loc, seed=0, stems=4, flowers=2, M=None):
    rnd = random.Random(seed)
    loc = Vector(loc)
    root = S.empty(f"Heliconia{seed}", loc=loc)
    for s in range(stems):
        base = Vector((rnd.uniform(-0.25, 0.25), rnd.uniform(-0.25, 0.25), 0))
        h = rnd.uniform(1.3, 2.1)
        lean = Vector((rnd.uniform(-0.12, 0.12), rnd.uniform(-0.12, 0.12), 0))
        top = base + Z * h + lean
        tube("HeliconiaStem", [base, base + Z * h * 0.5 + lean * 0.3, top], [0.022, 0.018, 0.013], M["stem"], parent=root)
        for k in range(rnd.randint(3, 4)):
            f = rnd.uniform(0.3, 0.85)
            at = base.lerp(top, f)
            az = rnd.uniform(0, 6.283)
            L = rnd.uniform(0.75, 1.05)
            me = paddle_leaf("HeliconiaLeaf", L, L * 0.27, rnd, rnd.randint(0, 4), nx=80, droop=rnd.uniform(0.15, 0.3), ripple=0.3)
            o = place_leaf(me, M["heliconia"], at, az, math.radians(rnd.uniform(35, 70)), rnd.uniform(-0.3, 0.3), root, "HeliconiaLeaf")
            sway(o, 0.05, rnd)
        if s < flowers:                                                # an upright spike of red boat-shaped bracts
            spike = S.empty("HeliconiaSpike", parent=root, loc=top)
            pl = rnd.uniform(0, 6.283)
            pd = Vector((math.cos(pl), math.sin(pl), 0))
            nb = 7
            pts = [Z * 0.0]
            for b in range(nb):
                zz = 0.06 + b * 0.07
                pts.append(Z * zz + pd * (0.012 if b % 2 else -0.012))
            tube("Rachis", pts, [0.009] * len(pts), M["rachis"], parent=spike)
            for b in range(nb):
                side = 1 if b % 2 else -1
                Lb = 0.22 * (1 - b / (nb + 2))
                me = leaf_mesh("Bract", Lb, 0.085, lambda u: math.sin(math.pi * min(1, u * 1.05)) ** 0.8, 24, 10, fold=0.9,
                               droop=-0.25, seed=b)
                o = place_leaf(me, M["bract"], pts[b + 1], pl + side * math.pi / 2, math.radians(30 + b * 3), 0, spike, "Bract")
            sway(spike, 0.04, rnd)
    return root


def frond_mesh(name, L, elev, droop, rnd, dead=False):
    """a feather palm frond in its own frame: rachis rising along +X at `elev`, leaflets in a V on both sides"""
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    ns = 64

    def rach(s):
        return Vector((L * s * math.cos(elev), 0, L * s * math.sin(elev) - droop * L * s * s))
    pts = [rach(k / ns) for k in range(ns + 1)]
    for k in range(int(ns * 0.12), ns):
        s = k / ns
        p = pts[k]
        tan = (pts[k + 1] - p).normalized()
        ll = 0.32 * L * math.sin(math.pi * min(1, (s - 0.08) / 0.95)) ** 0.7
        for side in (-1, 1):
            if rnd.random() < (0.2 if dead else 0.04):                   # a few missing / broken leaflets
                continue
            sidev = tan.cross(Z).normalized() * side
            fw = math.radians(rnd.uniform(28, 42))
            dv = (sidev * math.cos(fw) + tan * math.sin(fw) + Z * (0.15 if not dead else -0.6)).normalized()
            wv = dv.cross(Z).normalized()
            w = 0.022 * L / 3
            prev = None
            for q in range(6):
                t = q / 5
                c = p + dv * ll * t - Z * (0.35 * ll * t * t)
                ww = w * math.sin(math.pi * min(1, 0.15 + t * 0.9)) ** 0.6
                row = (bm.verts.new(c - wv * ww + Z * 0.0), bm.verts.new(c + Z * ww * 0.5), bm.verts.new(c + wv * ww))
                if prev:
                    for a in range(2):
                        f = bm.faces.new((prev[a], row[a], row[a + 1], prev[a + 1]))
                        for lp in f.loops:
                            idx = row.index(lp.vert) if lp.vert in row else prev.index(lp.vert)
                            tt = t if lp.vert in row else (q - 1) / 5
                            lp[uvl].uv = (tt, idx / 2)
                prev = row
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me, pts


def palm(loc, height=7.0, seed=0, fronds=14, M=None):
    rnd = random.Random(seed)
    loc = Vector(loc)
    root = S.empty(f"Palm{seed}", loc=loc)
    la = rnd.uniform(0, 6.283)
    lean = Vector((math.cos(la), math.sin(la), 0)) * rnd.uniform(0.3, 0.9)
    tp = [Z * height * s + lean * s * s for s in (k / 8 for k in range(9))]
    tube("PalmTrunk", tp, [0.2, 0.16, 0.15, 0.145, 0.14, 0.135, 0.13, 0.13, 0.13], M["palm_trunk"], res=4, parent=root)
    crown = tp[-1]
    tube("Crownshaft", [crown - Z * 0.1, crown + Z * 0.7], [0.15, 0.12], M["stem"], parent=root)
    ctop = crown + Z * 0.7
    sc = height / 7
    for k in range(fronds + 2):
        dead = k >= fronds
        az = k * 2.4 + rnd.uniform(-0.2, 0.2)
        if dead:
            elev, L, droop = math.radians(rnd.uniform(-75, -60)), sc * 2.4, 0.05
        else:
            age = k / fronds                                            # 0 = newest, upright
            elev = math.radians(78 - 85 * age + rnd.uniform(-6, 6))
            L, droop = sc * rnd.uniform(2.6, 3.3), 0.25 + 0.35 * age
        me, pts = frond_mesh("Frond", L, elev, droop, rnd, dead)
        o = place_leaf(me, M["palm_dead" if dead else "palm"], ctop - Z * (0.25 if dead else 0.05 * (k % 4)), az, 0, 0, root, "Frond")
        tube("RachisPalm", pts[::4] + [pts[-1]], [0.03 * sc * (1 - 0.85 * i / (len(pts[::4]))) for i in range(len(pts[::4]) + 1)],
             M["palm_dead" if dead else "stem"], parent=o)
        sway(o, 0.035, rnd, k=rnd.randint(5, 9))
    return root


def bromeliad(loc, up=(0, 0, 1), size=0.35, seed=0, M=None, parent=None):
    rnd = random.Random(seed)
    up = Vector(up).normalized()
    root = S.empty(f"Bromeliad{seed}", parent=parent)
    root.matrix_world = Matrix.Translation(Vector(loc)) @ up.to_track_quat("Z", "Y").to_matrix().to_4x4()
    n = 18
    for k in range(n):
        f = k / (n - 1)                                                 # 0 = inner
        L = size * (0.35 + 0.65 * f) * rnd.uniform(0.85, 1.1)
        me = leaf_mesh("BromLeaf", L, L * 0.16, lambda u: (1 - u ** 2.5) ** 0.8 * (0.75 + 0.25 * min(1, u * 5)), 26, 6,
                       fold=0.45, droop=0.35 + 0.3 * f, seed=k)
        mat = M["brom_red"] if f < 0.3 else M["brom"]
        o = place_leaf(me, mat, (0, 0, 0.02 * (1 - f)), k * 2.4, math.radians(80 - 50 * f), 0, root, "BromLeaf")
        if f > 0.5:
            sway(o, 0.03, rnd)
    return root


def heart_leaf(name, L, seed=0):
    return leaf_mesh(name, L, L * 0.75, lambda u: math.sin(math.pi * u) ** 0.5 * (1 - 0.3 * u), 18, 10, fold=0.1, droop=0.15,
                     curl=0.1, sweep=0.3, back=0.12, cut=lambda i, j, u, v: u < 0.1 and abs(v) < 0.25 * (1 - u / 0.1), seed=seed)


def liana(top, length, seed=0, thick=0.03, leaves=True, M=None):
    """a vine hanging from `top`, swaying from that point, with heart-shaped leaves along its lower part"""
    rnd = random.Random(seed)
    root = S.empty(f"Liana{seed}", loc=Vector(top))
    ph, a = rnd.uniform(0, 6.283), rnd.uniform(0.1, 0.35)
    n = max(6, int(length * 3))
    pts = [Vector((a * math.sin(s * 5 + ph) * s, a * math.cos(s * 3.3 + ph) * s * 0.6, -length * s)) for s in (k / n for k in range(n + 1))]
    tube("Liana", pts, [thick * (1 - 0.4 * k / n) for k in range(n + 1)], M["liana"], parent=root)
    if leaves:
        me = heart_leaf("VineLeaf", 0.14, seed)
        for k in range(int(length * 5)):
            s = rnd.uniform(0.25, 1.0)
            i = min(n - 1, int(s * n))
            p = pts[i].lerp(pts[i + 1], s * n - i)
            o = place_leaf(me, M["vine"], p, rnd.uniform(0, 6.283), -math.radians(rnd.uniform(30, 70)), rnd.uniform(-0.4, 0.4), root, "VineLeaf")
            o.scale = (rnd.uniform(0.7, 1.3),) * 3
    sway(root, 0.025, rnd, k=rnd.randint(3, 6))
    return root


# ------------------------------------------------------------------ rainforest tree
_CLUMP = {}


def leaf_clump(M):
    """a twig's worth of small leaves, instanced thousands of times over a tree crown"""
    if "c" in _CLUMP:
        return _CLUMP["c"]
    rnd = random.Random(7)
    me = leaf_mesh("CanopyLeaf", 0.2, 0.08, lambda u: math.sin(math.pi * u) ** 0.7, 10, 4, fold=0.15, droop=0.2, seed=1)
    objs = []
    for k in range(14):
        d = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-0.2, 1))).normalized()
        o = place_leaf(me.copy(), M["canopy"], d * rnd.uniform(0.05, 0.3), heading_of(d), math.asin(max(-1, min(1, d.z))) - 0.4,
                       rnd.uniform(-0.5, 0.5))
        objs.append(o)
    c = S.join(objs, "LeafClump")
    c.hide_render = True
    c.location = (0, 0, -500)
    _CLUMP["c"] = c
    return c


def crown_blob(name, centre, radius, count, M, parent, seed):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=radius, location=centre)
    e = bpy.context.object
    e.name = name
    e.scale = (1, 1, 0.55)
    rnd = random.Random(seed)
    for v in e.data.vertices:                                         # lumpy, not a ball
        v.co *= 1 + 0.45 * noise.noise(v.co * 0.5 + Vector((seed, 0, 0)))
    ps = e.modifiers.new("leaves", "PARTICLE_SYSTEM").particle_system
    st = ps.settings
    st.type = "HAIR"
    st.count = count
    st.use_advanced_hair = True
    st.render_type = "OBJECT"
    st.instance_object = leaf_clump(M)
    st.particle_size, st.size_random = 1.1, 0.7
    st.use_rotations, st.rotation_mode, st.rotation_factor_random = True, "NOR", 0.6
    st.emit_from = "FACE"
    st.use_emit_random = True
    ps.seed = rnd.randint(0, 9999)
    e.show_instancer_for_render = False
    e.parent = parent
    return e


def buttress(name, R, A, h, angle, rnd, mat, parent):
    """one plate-like buttress root running out from the trunk and down into the ground"""
    bm = bmesh.new()
    ns, nz = 26, 10
    ph = rnd.uniform(0, 6.283)
    grid = {}
    for i in range(ns + 1):
        s = i / ns
        r = R * 0.55 + s * (A + R * 0.45)
        y = 0.35 * math.sin(s * 3.2 + ph) * s
        top = h * (1 - s) ** 1.8 + 0.12
        for j in range(nz + 1):
            z = -0.3 + (top + 0.3) * j / nz
            wob = 0.22 * noise.noise(Vector((r * 0.5, z * 0.5, ph))) * min(1, s * 4)
            grid[i, j] = bm.verts.new((r, y + wob, z))
    for i in range(ns):
        for j in range(nz):
            bm.faces.new((grid[i, j], grid[i + 1, j], grid[i + 1, j + 1], grid[i, j + 1]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    o.data.materials.append(mat)
    o.rotation_euler = (0, 0, angle)
    vg = o.vertex_groups.new(name="thick")
    for v in me.vertices:                                             # thick where it meets the trunk, thin at the tip
        s = (v.co.x - R * 0.55) / (A + R * 0.45)
        vg.add([v.index], max(0.0, 1 - 0.75 * s) ** 1.5, "REPLACE")
    so = o.modifiers.new("thick", "SOLIDIFY")
    so.thickness, so.offset = rnd.uniform(0.35, 0.5), 0.0
    so.vertex_group, so.thickness_vertex_group = "thick", 0.25
    sub = o.modifiers.new("smooth", "SUBSURF")
    sub.levels = sub.render_levels = 2
    for p in o.data.polygons:
        p.use_smooth = True
    o.parent = parent
    return o


def jungle_tree(loc, height=30.0, R=0.7, seed=0, M=None, crown=True, roots=5, epiphytes=True, vines=4, leaf_count=5000):
    rnd = random.Random(seed)
    loc = Vector(loc)
    root = S.empty(f"Tree{seed}", loc=loc)
    # trunk: rings of lumpy bark, flaring at the foot, a slight wander
    bm = bmesh.new()
    na, nz = 40, 48
    rings = []
    off = Vector((seed * 3.1, seed * 1.7, 0))
    for k in range(nz + 1):
        z = -0.3 + (height + 0.3) * (k / nz) ** 1.25
        c = Vector((0.5 * math.sin(z * 0.11 + seed), 0.4 * math.sin(z * 0.08 + seed * 2), z))
        rz = R * (1 - 0.4 * z / height) * (1 + 0.55 * math.exp(-max(z, 0) / 1.3))
        ring = []
        for a in range(na):
            th = a / na * 6.283
            d = Vector((math.cos(th), math.sin(th), 0))
            lump = 1 + 0.08 * noise.noise(d * 1.5 + Vector((0, 0, z * 0.4)) + off)
            ring.append(bm.verts.new(c + d * rz * lump))
        rings.append(ring)
    for k in range(nz):
        for a in range(na):
            b = (a + 1) % na
            bm.faces.new((rings[k][a], rings[k][b], rings[k + 1][b], rings[k + 1][a]))
    bm.faces.new(list(reversed(rings[-1])))
    me = bpy.data.meshes.new("Trunk")
    bm.to_mesh(me)
    bm.free()
    trunk = bpy.data.objects.new("Trunk", me)
    bpy.context.scene.collection.objects.link(trunk)
    trunk.data.materials.append(M["bark"])
    for p in me.polygons:
        p.use_smooth = True
    trunk.parent = root
    for i in range(roots):
        th = i / roots * 6.283 + rnd.uniform(-0.4, 0.4)
        buttress("Buttress", R, rnd.uniform(2.0, 3.6) * R / 0.7, rnd.uniform(3.0, 5.5) * R / 0.7, th, rnd, M["bark"], root)
    top = Vector((0.5 * math.sin(height * 0.11 + seed), 0.4 * math.sin(height * 0.08 + seed * 2), height))
    ends = [top + Z * 1.5]
    limbs = []
    if crown:
        for i in range(rnd.randint(5, 7)):
            az = i * 2.4 + rnd.uniform(-0.3, 0.3)
            el = math.radians(rnd.uniform(18, 40))
            Lm = rnd.uniform(0.28, 0.42) * height
            start = top - Z * rnd.uniform(0, 0.15 * height)
            d = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)))
            mid = start + d * Lm * 0.5 + Z * Lm * 0.1
            end = start + d * Lm
            tube("Limb", arc(start, mid, end, 6), [R * 0.45 * (1 - 0.75 * k / 6) for k in range(7)], M["bark"], res=3, parent=root)
            ends.append(end)
            limbs.append((start, end))
        cs = height / 30
        blobs = []
        for e in ends:
            for _ in range(3):
                o = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-0.3, 0.5))) * 3.5 * cs
                blobs.append((e + Z * 0.8 * cs + o, rnd.uniform(2.2, 3.8) * cs))
        for n, (c, rad) in enumerate(blobs):
            crown_blob("Crown", c, rad, int(leaf_count / len(blobs)), M, root, seed * 10 + n)
    if epiphytes:
        for k in range(rnd.randint(3, 5)):                            # bromeliads on the trunk and in limb crotches
            z = rnd.uniform(2.5, min(12, height * 0.6))
            th = rnd.uniform(0, 6.283)
            d = Vector((math.cos(th), math.sin(th), 0))
            c = Vector((0.5 * math.sin(z * 0.11 + seed), 0.4 * math.sin(z * 0.08 + seed * 2), z))
            rz = R * (1 - 0.4 * z / height)
            bromeliad(loc + c + d * rz * 0.95, d + Z * 0.9, rnd.uniform(0.3, 0.5), seed * 100 + k, M)
    for k in range(vines if limbs else 0):
        s, e = limbs[k % len(limbs)]
        p = s.lerp(e, rnd.uniform(0.4, 0.9))
        liana(loc + p, rnd.uniform(0.5, 0.9) * p.z, seed * 50 + k, rnd.uniform(0.02, 0.04), M=M)
    return root


# ------------------------------------------------------------------ test sets
def ground(size=200):
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, 0))
    g = bpy.context.object
    m, nt = B.node_mat("ForestFloor")
    p = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    n = S.node(nt, "ShaderNodeTexNoise", Scale=0.6, Detail=10.0)
    v = S.node(nt, "ShaderNodeTexVoronoi", Scale=9.0)
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], v.inputs["Vector"])
    col = _mix(nt, _range(nt, n.outputs["Fac"], 0.35, 0.7), (0.04, 0.025, 0.012), (0.12, 0.08, 0.035))
    col = _mix(nt, _math(nt, "MULTIPLY", _range(nt, v.outputs["Distance"], 0.5, 0.2), 0.35), col, (0.16, 0.1, 0.04))   # litter
    nt.links.new(col, p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 0.9
    bump = S.node(nt, "ShaderNodeBump", Strength=0.6, Distance=0.05)
    nt.links.new(_math(nt, "ADD", n.outputs["Fac"], v.outputs["Distance"]), bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    g.data.materials.append(m)
    return g


def test_light():
    bpy.ops.object.light_add(type="SUN", rotation=(math.radians(48), math.radians(-10), math.radians(-30)))
    sun = bpy.context.object
    sun.data.energy, sun.data.color, sun.data.angle = 4.0, (1.0, 0.92, 0.78), math.radians(2)
    w = bpy.data.worlds.new("Sky")
    bpy.context.scene.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.32, 0.42, 0.36, 1)
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.8


def lineup():
    """each plant side by side on a forest floor (camera 14 m back)"""
    M = materials()
    ground()
    test_light()
    bromeliad((-6.3, 0, 0.0), size=0.4, seed=3, M=M)
    monstera((-4.6, 0.3, 0), size=1.3, seed=1, M=M)
    heliconia((-2.0, 0.6, 0), seed=2, M=M)
    banana((0.8, 1.0, 0), seed=4, M=M)
    palm((4.6, 2.5, 0), seed=5, M=M)
    liana((-7.5, -1.5, 6.0), 5.0, seed=6, M=M)
    return M


def tree_test():
    M = materials()
    ground(400)
    test_light()
    jungle_tree((0, 0, 0), 30, 0.75, seed=1, M=M)
    monstera((3.5, -2.5, 0), 1.2, seed=8, M=M)
    return M
