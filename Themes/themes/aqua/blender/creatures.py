"""Sea life for the Blender backdrop, modelled from code.

Fish (reef fish, sharks, school fish) are one mesh each: a body lofted from elliptical rings, tail and fins as thin
plates, and small eyes. A geometry-nodes 'Swim' modifier bends the body with a wave that runs to the tail; it beats a
whole number of times per loop. Creatures cross the scene on paths that wrap a whole number of times per loop.
Coordinates: fish built along +X (nose at +X), up = +Z; the camera looks along +Y.
"""
import math
import random

import bmesh
import bpy
from mathutils import Vector

import scene as S

R = random.Random(9)
N = S.N


def smooth_interp(s, pts):
    """smooth piecewise curve through (s, value) control points (cosine easing between points)"""
    for (s0, v0), (s1, v1) in zip(pts, pts[1:]):
        if s0 <= s <= s1:
            u = (s - s0) / max(s1 - s0, 1e-9)
            u = (1 - math.cos(math.pi * u)) / 2
            return v0 + (v1 - v0) * u
    return pts[-1][1]


# ------------------------------------------------------------------ swim (geometry nodes)
def swim_group():
    """Swim: lateral wave travelling nose->tail. offset_y = Amp * s^2 * sin(2pi*(Beats*frame/N) - 2pi*Waves*s + Phase),
    s = 0 at the nose, 1 at the tail base (the tail fin continues past 1). Plus a flap for vertices in 'pect'."""
    if "Swim" in bpy.data.node_groups:
        return bpy.data.node_groups["Swim"]
    g = bpy.data.node_groups.new("Swim", "GeometryNodeTree")
    io = g.interface
    io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for name in ("Amp", "Length", "Waves", "Beats", "Phase"):
        io.new_socket(name, in_out="INPUT", socket_type="NodeSocketFloat")
    io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n = g.nodes
    L = g.links.new
    gi, go = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
    pos = n.new("GeometryNodeInputPosition")
    sep = n.new("ShaderNodeSeparateXYZ")
    L(pos.outputs[0], sep.inputs[0])
    t = n.new("GeometryNodeInputSceneTime")

    def m(op, a, b=None, val=None):
        node = n.new("ShaderNodeMath")
        node.operation = op
        L(a, node.inputs[0]) if not isinstance(a, (int, float)) else node.inputs.__getitem__(0).__setattr__("default_value", a)
        if b is not None:
            if isinstance(b, (int, float)):
                node.inputs[1].default_value = b
            else:
                L(b, node.inputs[1])
        return node.outputs[0]
    half = m("MULTIPLY", gi.outputs["Length"], 0.5)
    s = m("DIVIDE", m("SUBTRACT", half, sep.outputs["X"]), gi.outputs["Length"])          # 0 nose .. 1 tail
    s_pos = m("MAXIMUM", s, 0.0)
    phase_t = m("MULTIPLY", m("DIVIDE", m("MULTIPLY", t.outputs["Frame"], gi.outputs["Beats"]), float(N)), 2 * math.pi)
    wave = m("SINE", m("ADD", m("SUBTRACT", phase_t, m("MULTIPLY", s_pos, m("MULTIPLY", gi.outputs["Waves"], 2 * math.pi))),
                       gi.outputs["Phase"]))
    off = m("MULTIPLY", m("MULTIPLY", gi.outputs["Amp"], m("MULTIPLY", s_pos, s_pos)), wave)
    # pectoral flap: vertices weighted by the 'pect' group move up/down twice per beat
    pect = n.new("GeometryNodeInputNamedAttribute")
    pect.data_type = "FLOAT"
    pect.inputs["Name"].default_value = "pect"
    flap = m("MULTIPLY", m("MULTIPLY", pect.outputs["Attribute"], m("SINE", m("MULTIPLY", phase_t, 2.0))),
             m("MULTIPLY", gi.outputs["Length"], 0.04))
    comb = n.new("ShaderNodeCombineXYZ")
    L(off, comb.inputs["Y"])
    L(flap, comb.inputs["Z"])
    sp = n.new("GeometryNodeSetPosition")
    L(gi.outputs["Geometry"], sp.inputs["Geometry"])
    L(comb.outputs[0], sp.inputs["Offset"])
    L(sp.outputs[0], go.inputs["Geometry"])
    return g


def add_swim(o, amp, length, waves, beats, phase=0.0):
    mod = o.modifiers.new("Swim", "NODES")
    mod.node_group = swim_group()
    S.set_inputs(mod, Amp=amp, Length=length, Waves=waves, Beats=float(beats), Phase=phase)
    return mod


# ------------------------------------------------------------------ fish mesh
def fish_mesh(name, L, top, bot, width, tail="fork", dorsal=None, anal=None, pect=0.16, eye=0.018, eye_s=0.12,
              tail_len=0.3, tail_h=0.42, shark=False, rings=48, seg=24):
    """build a fish: L = length (m). top/bot/width: control points (s, fraction of L) for the half-height above and
    below the centreline and the half-width. Materials: 0 body, 1 fins, 2 eye."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    s_attr = bm.verts.layers.float.new("s")
    v_attr = bm.verts.layers.float.new("v")
    ring_verts = []
    for i in range(rings + 1):
        s = (i / rings) ** 1.15
        x = L / 2 - s * L
        ht, hb, hw = (smooth_interp(s, top) * L, smooth_interp(s, bot) * L, smooth_interp(s, width) * L)
        nose_round = math.sin(min(1.0, s / 0.06) * math.pi / 2) ** 0.6            # rounded snout
        ht, hb, hw = ht * nose_round + 1e-4, hb * nose_round + 1e-4, hw * nose_round + 1e-4
        ring = []
        for j in range(seg):
            a = 2 * math.pi * j / seg
            ca, sa = math.cos(a), math.sin(a)
            z = (ht if sa > 0 else hb) * sa
            y = hw * ca * (1 - 0.15 * abs(sa))                                     # slightly flattened sides
            v = bm.verts.new((x, y, z))
            v[s_attr] = s
            v[v_attr] = 0.5 - 0.5 * sa                                              # 0 back .. 1 belly
            ring.append(v)
        ring_verts.append(ring)
    for i in range(rings):
        for j in range(seg):
            a, b = ring_verts[i][j], ring_verts[i][(j + 1) % seg]
            c, d = ring_verts[i + 1][(j + 1) % seg], ring_verts[i + 1][j]
            f = bm.faces.new((a, b, c, d))
            f.material_index = 0
            f.smooth = True
    bm.faces.new(list(reversed(ring_verts[0]))).material_index = 0
    bm.faces.new(ring_verts[-1]).material_index = 0

    def plate(outline, thickness, mat=1, weight_name=None):
        """a thin fin plate from an outline in the XZ plane (y = 0), as a closed slab"""
        vs_f = [bm.verts.new((x, thickness / 2, z)) for x, z in outline]
        vs_b = [bm.verts.new((x, -thickness / 2, z)) for x, z in outline]
        for v in vs_f + vs_b:
            v[s_attr] = (L / 2 - v.co.x) / L
            v[v_attr] = 0.5
        f1 = bm.faces.new(vs_f)
        f2 = bm.faces.new(list(reversed(vs_b)))
        for f in (f1, f2):
            f.material_index = mat
            f.smooth = True
        for k in range(len(outline)):
            q = bm.faces.new((vs_f[k], vs_f[(k + 1) % len(outline)], vs_b[(k + 1) % len(outline)], vs_b[k]))
            q.material_index = mat
        return vs_f + vs_b

    th = L * 0.006
    # tail fin, attached at the tail base
    xb = -L / 2 + L * 0.01
    tl, thh = L * tail_len, L * tail_h
    if tail == "fork":
        o = [(0, 0.05), (0.85, 0.95), (1.0, 1.0), (0.45, 0.0), (1.0, -1.0), (0.85, -0.95), (0, -0.05)]
    elif tail == "lunate":
        o = [(0, 0.06), (0.6, 0.8), (1.0, 1.05), (0.75, 0.0), (1.0, -1.05), (0.6, -0.8), (0, -0.06)]
    elif tail == "round":
        o = [(0, 0.12)] + [(0.5 + 0.5 * math.cos(a), 0.9 * math.sin(a)) for a in [x * 0.15 for x in range(10, -11, -1)]] + [(0, -0.12)]
    else:  # shark: long upper lobe
        o = [(0, 0.08), (0.55, 0.6), (1.0, 1.25), (0.82, 0.72), (0.42, 0.06), (0.62, -0.5), (0.48, -0.6), (0, -0.08)]
    plate([(xb - u * tl, v * thh / 2) for u, v in o], th)
    # dorsal / anal fins along the back / belly
    for fin, sign, prof in ((dorsal, 1, top), (anal, -1, bot)):
        if not fin:
            continue
        a, b, h = fin
        pts = []
        steps = 10
        for k in range(steps + 1):
            s = a + (b - a) * k / steps
            pts.append((L / 2 - s * L, sign * smooth_interp(s, prof) * L * 0.92))
        for k in range(steps, -1, -1):
            s = a + (b - a) * k / steps
            u = k / steps
            rise = h * L * math.sin(math.pi * u ** 0.75) ** 0.6 * (1 + 0.5 * u)
            pts.append((L / 2 - s * L - L * 0.04 * u, sign * (smooth_interp(s, prof) * L * 0.92 + rise)))
        plate(pts, th)
    # pectoral fins (both sides), weighted for the flap
    if pect:
        for side in (1, -1):
            s0 = 0.26
            x0 = L / 2 - s0 * L
            y0 = side * smooth_interp(s0, width) * L * 0.95
            z0 = -smooth_interp(s0, bot) * L * 0.25
            pl = L * pect
            outline = [(0, 0), (-pl * 0.55, -pl * 0.35), (-pl, -pl * 0.2), (-pl * 0.7, 0.04 * L), (-0.03 * L, 0.03 * L)]
            vs = [bm.verts.new((x0 + px, y0 + side * abs(pz) * 0.6, z0 + pz)) for px, pz in outline]
            for v in vs:
                v[s_attr] = s0
                v[v_attr] = 0.6
            f = bm.faces.new(vs if side > 0 else list(reversed(vs)))
            f.material_index = 1
    # eyes: small glossy spheres just proud of the head
    se = eye_s
    xe = L / 2 - se * L
    ze = smooth_interp(se, top) * L * (0.25 if not shark else 0.15)
    ye = smooth_interp(se, width) * L * 0.82
    for side in (1, -1):
        res = bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=eye * L)
        for v in res["verts"]:
            v.co += Vector((xe, side * ye, ze))
            v[s_attr] = se
            v[v_attr] = 0.3
        for f in {f for v in res["verts"] for f in v.link_faces}:
            f.material_index = 2
            f.smooth = True
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    # pectoral flap weights (by attribute 'v' == 0.6 marker: pectoral verts) as a vertex group named 'pect'
    vg = o.vertex_groups.new(name="pect")
    vattr = me.attributes["v"].data
    idx = [i for i, d in enumerate(vattr) if abs(d.value - 0.6) < 1e-4]
    if idx:
        vg.add(idx, 1.0, "REPLACE")
    return o


# ------------------------------------------------------------------ fish materials
def attr(nt, name):
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_name = name
    return a.outputs["Fac"]


def ramp_colour(nt, fac, stops):
    """ColorRamp from (pos, (r,g,b)) stops"""
    cr = nt.nodes.new("ShaderNodeValToRGB")
    el = cr.color_ramp.elements
    el[0].position, el[0].color = stops[0][0], (*stops[0][1], 1)
    el[1].position, el[1].color = stops[-1][0], (*stops[-1][1], 1)
    for p, c in stops[1:-1]:
        e = el.new(p)
        e.color = (*c, 1)
    S.link(nt, fac, cr.inputs["Fac"])
    return cr.outputs["Color"]


def skin(name, back, belly, pattern=None, rough=0.38, sheen_spec=0.6):
    """body: counter-shaded (darker back, pale belly), optional pattern on 's' (length) / 'v' (height), wet sheen"""
    m, nt = S.node_mat(name)
    b = nt.nodes["Principled BSDF"]
    v = attr(nt, "v")
    base = ramp_colour(nt, v, [(0.25, back), (0.62, belly)] if not pattern or pattern[0] != "shark"
                       else [(0.45, back), (0.55, belly)])
    if pattern:
        kind = pattern[0]
        s = attr(nt, "s")
        if kind == "bands":                                   # vertical bands at s positions: (pos, width, colour)
            for pos, w, col in pattern[1]:
                d = nt.nodes.new("ShaderNodeMapRange")
                d.inputs["From Min"].default_value = pos - w
                d.inputs["From Max"].default_value = pos - w * 0.6
                d.clamp = True
                S.link(nt, s, d.inputs["Value"])
                e = nt.nodes.new("ShaderNodeMapRange")
                e.inputs["From Min"].default_value = pos + w * 0.6
                e.inputs["From Max"].default_value = pos + w
                e.inputs["To Min"].default_value = 1
                e.inputs["To Max"].default_value = 0
                e.clamp = True
                S.link(nt, s, e.inputs["Value"])
                mn = nt.nodes.new("ShaderNodeMath")
                mn.operation = "MINIMUM"
                S.link(nt, d.outputs[0], mn.inputs[0])
                S.link(nt, e.outputs[0], mn.inputs[1])
                mix = nt.nodes.new("ShaderNodeMix")
                mix.data_type = "RGBA"
                S.link(nt, mn.outputs[0], mix.inputs["Factor"])
                S.link(nt, base, mix.inputs[6])
                mix.inputs[7].default_value = (*col, 1)
                base = mix.outputs[2]
        elif kind == "scales":
            vor = nt.nodes.new("ShaderNodeTexVoronoi")
            vor.inputs["Scale"].default_value = pattern[1]
            vor.feature = "DISTANCE_TO_EDGE"
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["From Min"].default_value = 0.0
            mr.inputs["From Max"].default_value = 0.08
            mr.inputs["To Min"].default_value = 1
            mr.inputs["To Max"].default_value = 0
            S.link(nt, vor.outputs["Distance"], mr.inputs["Value"])
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.inputs["Factor"].default_value = 0.0
            mm = nt.nodes.new("ShaderNodeMath")
            mm.operation = "MULTIPLY"
            mm.inputs[1].default_value = 0.35
            S.link(nt, mr.outputs[0], mm.inputs[0])
            S.link(nt, mm.outputs[0], mix.inputs["Factor"])
            S.link(nt, base, mix.inputs[6])
            mix.inputs[7].default_value = (*pattern[2], 1)
            base = mix.outputs[2]
    S.link(nt, base, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    b.inputs["Specular IOR Level"].default_value = sheen_spec
    b.inputs["Coat Weight"].default_value = 0.25                   # thin wet layer
    b.inputs["Subsurface Weight"].default_value = 0.15
    b.inputs["Subsurface Radius"].default_value = (0.3, 0.2, 0.15)
    b.inputs["Subsurface Scale"].default_value = 0.02
    return m


def fin_material(name, col, alpha=0.8):
    m, nt = S.node_mat(name)
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Roughness"].default_value = 0.45
    b.inputs["Subsurface Weight"].default_value = 0.6
    b.inputs["Subsurface Scale"].default_value = 0.02
    b.inputs["Alpha"].default_value = alpha
    wave = nt.nodes.new("ShaderNodeTexWave")                    # fin rays
    wave.inputs["Scale"].default_value = 30
    wave.wave_profile = "SIN"
    bn = nt.nodes.new("ShaderNodeBump")
    bn.inputs["Strength"].default_value = 0.25
    S.link(nt, wave.outputs["Fac"], bn.inputs["Height"])
    S.link(nt, bn.outputs["Normal"], b.inputs["Normal"])
    m.surface_render_method = "BLENDED" if alpha < 1 else "DITHERED"
    m.use_backface_culling = False
    return m


def eye_material():
    if "Eye" in bpy.data.materials:
        return bpy.data.materials["Eye"]
    m, nt = S.node_mat("Eye")
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.01, 0.01, 0.012, 1)
    b.inputs["Roughness"].default_value = 0.05
    b.inputs["Coat Weight"].default_value = 1.0
    b.inputs["Coat Roughness"].default_value = 0.02
    return m


def finish(o, body, fins):
    for mat in (body, fins, eye_material()):
        o.data.materials.append(mat)


# ------------------------------------------------------------------ species
SPECIES = {
    "tang": dict(L=0.32, top=[(0, 0.02), (0.15, 0.17), (0.45, 0.26), (0.8, 0.16), (1, 0.05)],
                 bot=[(0, 0.02), (0.15, 0.14), (0.5, 0.24), (0.85, 0.13), (1, 0.05)],
                 width=[(0, 0.02), (0.2, 0.07), (0.5, 0.07), (1, 0.02)], tail="lunate", dorsal=(0.18, 0.85, 0.06),
                 anal=(0.45, 0.85, 0.05), skin=("Tang", (0.02, 0.08, 0.45), (0.06, 0.25, 0.75),
                                                  ("bands", [(0.95, 0.05, (0.9, 0.7, 0.05))])), fin=(0.02, 0.06, 0.35)),
    "angel": dict(L=0.3, top=[(0, 0.03), (0.15, 0.24), (0.45, 0.34), (0.8, 0.24), (1, 0.06)],
                  bot=[(0, 0.03), (0.15, 0.22), (0.5, 0.33), (0.85, 0.22), (1, 0.06)],
                  width=[(0, 0.02), (0.2, 0.05), (0.5, 0.05), (1, 0.02)], tail="round", dorsal=(0.25, 0.95, 0.24),
                  anal=(0.35, 0.95, 0.22), skin=("Angel", (0.75, 0.55, 0.05), (0.95, 0.85, 0.35),
                                                   ("bands", [(0.16, 0.03, (0.03, 0.03, 0.03)), (0.45, 0.02, (0.15, 0.3, 0.6)),
                                                              (0.62, 0.02, (0.15, 0.3, 0.6))])), fin=(0.8, 0.6, 0.1)),
    "clown": dict(L=0.11, top=[(0, 0.04), (0.15, 0.17), (0.45, 0.21), (0.8, 0.14), (1, 0.07)],
                  bot=[(0, 0.04), (0.15, 0.15), (0.5, 0.19), (0.85, 0.12), (1, 0.07)],
                  width=[(0, 0.03), (0.2, 0.09), (0.6, 0.08), (1, 0.03)], tail="round", dorsal=(0.22, 0.8, 0.08),
                  anal=(0.5, 0.82, 0.06), skin=("Clown", (0.85, 0.25, 0.02), (0.95, 0.4, 0.05),
                                                  ("bands", [(0.2, 0.05, (0.97, 0.97, 0.95)), (0.52, 0.06, (0.97, 0.97, 0.95)),
                                                             (0.92, 0.04, (0.97, 0.97, 0.95))])), fin=(0.85, 0.3, 0.03)),
    "parrot": dict(L=0.5, top=[(0, 0.04), (0.12, 0.15), (0.4, 0.2), (0.8, 0.14), (1, 0.06)],
                   bot=[(0, 0.05), (0.15, 0.13), (0.45, 0.19), (0.85, 0.12), (1, 0.06)],
                   width=[(0, 0.03), (0.2, 0.09), (0.6, 0.08), (1, 0.03)], tail="lunate", dorsal=(0.18, 0.86, 0.045),
                   anal=(0.55, 0.88, 0.04), skin=("Parrot", (0.04, 0.35, 0.3), (0.35, 0.7, 0.55), ("scales", 70, (0.75, 0.3, 0.5))),
                   fin=(0.6, 0.2, 0.4)),
    "damsel": dict(L=0.08, top=[(0, 0.04), (0.15, 0.16), (0.45, 0.21), (0.8, 0.14), (1, 0.06)],
                   bot=[(0, 0.04), (0.15, 0.14), (0.5, 0.18), (0.85, 0.11), (1, 0.06)],
                   width=[(0, 0.03), (0.2, 0.08), (0.6, 0.07), (1, 0.03)], tail="fork", dorsal=(0.22, 0.85, 0.06),
                   anal=(0.5, 0.85, 0.05), skin=("Damsel", (0.05, 0.15, 0.7), (0.2, 0.4, 0.95), None), fin=(0.9, 0.8, 0.1)),
    "sardine": dict(L=0.18, top=[(0, 0.03), (0.12, 0.09), (0.4, 0.11), (0.8, 0.07), (1, 0.035)],
                    bot=[(0, 0.03), (0.12, 0.08), (0.45, 0.1), (0.85, 0.06), (1, 0.035)],
                    width=[(0, 0.02), (0.2, 0.06), (0.6, 0.05), (1, 0.02)], tail="fork", dorsal=(0.4, 0.6, 0.05),
                    anal=(0.62, 0.78, 0.03), pect=0.1, eye=0.024, skin=("Sardine", (0.06, 0.16, 0.25), (0.75, 0.82, 0.88), None),
                    fin=(0.5, 0.6, 0.7), rings=24, seg=12),
    "butterfly": dict(L=0.16, top=[(0, 0.04), (0.15, 0.24), (0.45, 0.32), (0.8, 0.22), (1, 0.06)],
                      bot=[(0, 0.04), (0.15, 0.2), (0.5, 0.3), (0.85, 0.2), (1, 0.06)],
                      width=[(0, 0.02), (0.2, 0.05), (0.5, 0.05), (1, 0.02)], tail="round", dorsal=(0.22, 0.9, 0.12),
                      anal=(0.45, 0.9, 0.1), skin=("Butterfly", (0.95, 0.78, 0.08), (0.98, 0.95, 0.75),
                                                   ("bands", [(0.14, 0.035, (0.02, 0.02, 0.02)), (0.92, 0.03, (0.02, 0.02, 0.02))])),
                      fin=(0.95, 0.8, 0.1)),
    "idol": dict(L=0.2, top=[(0, 0.05), (0.15, 0.28), (0.45, 0.36), (0.8, 0.22), (1, 0.06)],
                 bot=[(0, 0.05), (0.15, 0.22), (0.5, 0.3), (0.85, 0.18), (1, 0.06)],
                 width=[(0, 0.02), (0.2, 0.05), (0.5, 0.05), (1, 0.02)], tail="fork", dorsal=(0.2, 0.5, 0.75),
                 anal=(0.45, 0.8, 0.12), skin=("Idol", (0.92, 0.9, 0.82), (0.97, 0.95, 0.9),
                                               ("bands", [(0.2, 0.07, (0.03, 0.03, 0.03)), (0.55, 0.1, (0.03, 0.03, 0.03)),
                                                          (0.78, 0.06, (0.95, 0.75, 0.1))])), fin=(0.9, 0.88, 0.8)),
    "wrasse": dict(L=0.3, top=[(0, 0.03), (0.12, 0.1), (0.4, 0.12), (0.8, 0.09), (1, 0.05)],
                   bot=[(0, 0.03), (0.15, 0.09), (0.45, 0.11), (0.85, 0.08), (1, 0.05)],
                   width=[(0, 0.02), (0.2, 0.06), (0.6, 0.05), (1, 0.02)], tail="lunate", dorsal=(0.18, 0.88, 0.04),
                   anal=(0.5, 0.88, 0.035), skin=("Wrasse", (0.1, 0.55, 0.45), (0.85, 0.5, 0.65),
                                                  ("bands", [(0.3, 0.02, (0.9, 0.35, 0.6)), (0.5, 0.02, (0.9, 0.35, 0.6))])),
                   fin=(0.3, 0.6, 0.7)),
    "yellowtang": dict(L=0.2, top=[(0, 0.03), (0.15, 0.2), (0.45, 0.3), (0.8, 0.19), (1, 0.05)],
                       bot=[(0, 0.03), (0.15, 0.17), (0.5, 0.28), (0.85, 0.16), (1, 0.05)],
                       width=[(0, 0.02), (0.2, 0.06), (0.5, 0.06), (1, 0.02)], tail="lunate", dorsal=(0.18, 0.88, 0.09),
                       anal=(0.45, 0.88, 0.08), skin=("YellowTang", (0.95, 0.8, 0.02), (1.0, 0.9, 0.2), None),
                       fin=(1.0, 0.85, 0.05)),
    "grouper": dict(L=0.9, top=[(0, 0.04), (0.12, 0.12), (0.4, 0.15), (0.8, 0.1), (1, 0.06)],
                    bot=[(0, 0.06), (0.15, 0.12), (0.45, 0.15), (0.85, 0.09), (1, 0.06)],
                    width=[(0, 0.03), (0.2, 0.1), (0.6, 0.09), (1, 0.03)], tail="round", dorsal=(0.2, 0.85, 0.06),
                    anal=(0.6, 0.85, 0.05), eye=0.014, skin=("Grouper", (0.28, 0.2, 0.12), (0.6, 0.5, 0.38),
                                                            ("scales", 18, (0.12, 0.08, 0.05))), fin=(0.35, 0.25, 0.15)),
    "shark": dict(L=2.6, top=[(0, 0.012), (0.06, 0.04), (0.2, 0.075), (0.42, 0.08), (0.7, 0.045), (1, 0.017)],
                  bot=[(0, 0.012), (0.06, 0.035), (0.25, 0.07), (0.5, 0.065), (0.75, 0.036), (1, 0.016)],
                  width=[(0, 0.01), (0.12, 0.05), (0.4, 0.068), (0.75, 0.032), (1, 0.012)], tail="shark", tail_len=0.34,
                  tail_h=0.5, dorsal=(0.33, 0.5, 0.15), anal=(0.74, 0.8, 0.04), pect=0.2, eye=0.007, eye_s=0.07,
                  shark=True, skin=("Shark", (0.22, 0.27, 0.31), (0.78, 0.8, 0.8), ("shark",)), fin=(0.2, 0.25, 0.29)),
}


def make_fish(kind, name, scale=1.0):
    sp = SPECIES[kind]
    L = sp["L"] * scale
    import scans                                                     # noqa: E402
    if scans.available(kind):          # realistic downloaded model (CC BY); its length includes the tail
        return scans.place(kind, name, L * 1.25), L
    o = fish_mesh(name, L, sp["top"], sp["bot"], sp["width"], tail=sp["tail"], dorsal=sp.get("dorsal"),
                  anal=sp.get("anal"), pect=sp.get("pect", 0.16), eye=sp.get("eye", 0.016), eye_s=sp.get("eye_s", 0.12),
                  tail_len=sp.get("tail_len", 0.3), tail_h=sp.get("tail_h", 0.42), shark=sp.get("shark", False),
                  rings=sp.get("rings", 48), seg=sp.get("seg", 24))
    sk = sp["skin"]
    body_key = f"skin_{kind}"
    body = bpy.data.materials.get(body_key) or skin(body_key, sk[1], sk[2], sk[3])
    fins = bpy.data.materials.get(f"fin_{kind}") or fin_material(f"fin_{kind}", sp["fin"], 1.0 if kind == "shark" else 0.85)
    finish(o, body, fins)
    return o, L


# ------------------------------------------------------------------ motion
def cross(o, span, x0, laps, direction, y, z, bob=0.0, bob_k=1, bob_ph=0.0):
    """swim across the scene: x wraps a whole number of times per loop; facing the way it goes"""
    u = f"({x0} + {direction * laps}*frame/{N})"
    S.theta_driver(o, "location", f"{span}*({u} - floor({u})) - {span / 2}", 0)
    o.location.y = y
    if bob:
        S.theta_driver(o, "location", f"{z} + {bob}*sin({bob_k}*t + {bob_ph})", 2)
    else:
        o.location.z = z
    o.rotation_euler.z = 0 if direction > 0 else math.pi


def hover(o, cx, y, z, rx, rz, kx, kz, ph):
    """drift round a closed loop near home (whole-number cycles), turning to face the way it moves"""
    S.theta_driver(o, "location", f"{cx} + {rx}*sin({kx}*t + {ph})", 0)
    o.location.y = y
    S.theta_driver(o, "location", f"{z} + {rz}*sin({kz}*t + {ph * 1.7})", 2)
    # turn to face the way it moves. It turns round smoothly (a U-turn through facing away from the camera) while it
    # slows at each end of its drift, instead of flipping from left to right in one frame
    S.theta_driver(o, "rotation_euler", f"pi*(0.5 - 0.5*max(-1, min(1, 4*cos({kx}*t + {ph}))))", 2)


def build():
    import os
    parts = set((os.environ.get("AQUA_PARTS") or "big,fish,hover,schools,bubbles").split(","))
    span = 44.0
    # the turtle, manta and jellyfish are modelled with Blender operators: build them before any swimming fish exist
    # (an operator run after the geometry-nodes fish are in the scene hangs Blender 5.3 in background mode)
    import bigcreatures                                                      # noqa: E402
    if "big" in parts:
        bigcreatures.build(span)
    # crossing swimmers: kind, scale, x0, laps, direction, y, z, bob, beats per loop
    swimmers = [
        ("shark", 1.3, 0.82, 1, 1, 1.5, 4.3, 0.25, 42),        # above the staghorn
        ("shark", 1.0, 0.15, 1, -1, 16.0, 5.5, 0.3, 48),
        ("parrot", 1.7, 0.2, 1, -1, -3.5, 1.5, 0.08, 90),
        ("parrot", 1.7, 0.7, 1, 1, -1.0, 2.3, 0.08, 84),
        ("tang", 1.7, 0.05, 2, 1, -5.0, 1.1, 0.05, 135),
        ("tang", 1.7, 0.12, 2, 1, -4.6, 1.4, 0.05, 141),
        ("tang", 1.7, 0.48, 2, -1, -2.0, 3.0, 0.05, 138),
        ("angel", 1.7, 0.62, 1, -1, -5.4, 1.15, 0.05, 75),
        ("angel", 1.7, 0.4, 1, 1, -1.5, 2.4, 0.05, 78),        # above the sea fans
        # more fish in front, more kinds (added for the 1-minute loop)
        ("butterfly", 1.8, 0.33, 2, 1, -5.6, 1.75, 0.06, 150),
        ("butterfly", 1.8, 0.37, 2, 1, -5.3, 1.95, 0.06, 156),
        ("idol", 1.8, 0.9, 1, -1, -5.8, 2.35, 0.07, 96),
        ("wrasse", 1.7, 0.55, 2, 1, -6.2, 0.95, 0.05, 162),
        ("yellowtang", 1.8, 0.08, 1, -1, -6.4, 1.35, 0.06, 105),
        ("yellowtang", 1.8, 0.11, 1, -1, -6.0, 1.5, 0.06, 111),
        ("yellowtang", 1.8, 0.14, 1, -1, -6.6, 1.25, 0.06, 99),
        ("grouper", 1.4, 0.45, 1, 1, -4.25, 0.95, 0.04, 54),   # open sand in front of the reef
        ("wrasse", 1.6, 0.78, 1, -1, -4.0, 2.6, 0.06, 120),
        ("idol", 1.7, 0.25, 1, 1, -2.5, 2.9, 0.07, 90),
        ("butterfly", 1.7, 0.66, 1, -1, -3.2, 2.4, 0.05, 102),
    ]
    for i, (kind, sc, x0, laps, d, y, z, bob, beats) in enumerate(swimmers if "fish" in parts else []):
        o, L = make_fish(kind, f"{kind}{i}", sc)
        if o.get("scan"):              # length 1 in its own units, tail tip at s = 1
            add_swim(o, amp=0.06 if kind == "shark" else 0.09, length=1.0, waves=0.8, beats=beats, phase=x0 * 6)
        else:
            add_swim(o, amp=L * (0.08 if kind == "shark" else 0.12), length=L, waves=0.8, beats=beats, phase=x0 * 6)
        cross(o, span, x0, laps, d, y, z, bob, 2, x0 * 6)
    # hovering reef fish near the anemone and coral; spots and heights clear of the reef (route_check.py)
    for i, (kind, cx, y, z, rx, rz, kx, kz, ph) in enumerate([
            ("clown", 0.15, -1.65, 0.8, 0.45, 0.1, 3, 5, 0.0), ("clown", 0.35, -1.45, 1.15, 0.36, 0.1, 4, 7, 2.1),
            ("damsel", -2.5, 1.4, 1.25, 0.6, 0.12, 2, 3, 0.7), ("damsel", -2.3, 1.6, 1.7, 0.5, 0.15, 3, 4, 2.9),
            ("damsel", 3.2, 2.4, 1.6, 0.6, 0.15, 2, 5, 1.4), ("damsel", 1.4, -1.0, 1.55, 0.5, 0.15, 4, 3, 5.1)] if "hover" in parts else []):
        o, L = make_fish(kind, f"{kind}h{i}", 1.8)
        add_swim(o, amp=L * 0.12, length=L, waves=0.8, beats=kx * 45, phase=ph)
        hover(o, cx, y, z, rx, rz, kx, kz, ph)
    import schools                                                           # noqa: E402
    if "schools" in parts:
        schools.build(span)
    import bubbles                                                           # noqa: E402
    if "bubbles" in parts:
        bubbles.build()
