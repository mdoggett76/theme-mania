"""Sea turtle, manta ray and jellyfish for the Blender backdrop, modelled from code, all moving on whole-number
cycles per loop."""
import math

import bmesh
import bpy
from mathutils import Vector

import creatures as C
import reef as RF
import scene as S

N = S.N


# ------------------------------------------------------------------ helpers
def ellipsoid(name, size, loc, mat, segs=48):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segs, ring_count=segs // 2, radius=1, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = size
    o.data.materials.append(mat)
    bpy.ops.object.shade_smooth()
    return o


def parent(child, par):
    child.parent = par
    child.matrix_parent_inverse = par.matrix_world.inverted()


def flipper(name, length, width, mat, sweep=0.35):
    """a flat tapered paddle along +X, rooted at the origin"""
    bm = bmesh.new()
    outline = []
    for k in range(13):
        u = k / 12
        w = width * (0.55 + 0.6 * math.sin(math.pi * min(1, u * 1.1)) ** 0.8) * (1 - u) ** 0.4
        bend = -sweep * length * u * u
        outline.append((u * length, bend + w * 0.5))
    for k in range(12, -1, -1):
        u = k / 12
        w = width * (0.55 + 0.6 * math.sin(math.pi * min(1, u * 1.1)) ** 0.8) * (1 - u) ** 0.4
        bend = -sweep * length * u * u
        outline.append((u * length, bend - w * 0.5))
    vs = [bm.verts.new((x, y, 0)) for x, y in outline]
    bm.faces.new(vs)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    sol = o.modifiers.new("thick", "SOLIDIFY")
    sol.thickness = width * 0.18
    sub = o.modifiers.new("smooth", "SUBSURF")
    sub.levels = 2
    sub.render_levels = 2
    o.data.materials.append(mat)
    for p in o.data.polygons:
        p.use_smooth = True
    return o


# ------------------------------------------------------------------ turtle
def turtle_materials():
    # shell (carapace): large plates (scutes), each its own shade of amber, olive and brown with dark streaks
    # radiating across it, separated by pale seams; the plates are slightly raised
    shell, nt = S.node_mat("TurtleShell")
    b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 2.4
    vor.inputs["Randomness"].default_value = 0.6
    S.link(nt, tc.outputs["Object"], vor.inputs["Vector"])
    edge = nt.nodes.new("ShaderNodeTexVoronoi")
    edge.feature = "DISTANCE_TO_EDGE"
    edge.inputs["Scale"].default_value = 2.4
    edge.inputs["Randomness"].default_value = 0.6
    S.link(nt, tc.outputs["Object"], edge.inputs["Vector"])
    plate = C.ramp_colour(nt, nt.nodes.new("ShaderNodeSeparateColor").outputs["Red"], [(0, (0, 0, 0)), (1, (1, 1, 1))])
    sepc = [x for x in nt.nodes if x.bl_idname == "ShaderNodeSeparateColor"][0]
    S.link(nt, vor.outputs["Color"], sepc.inputs[0])
    plate_col = C.ramp_colour(nt, sepc.outputs["Red"], [(0.0, (0.16, 0.09, 0.03)), (0.35, (0.42, 0.24, 0.07)),
                                                         (0.7, (0.3, 0.28, 0.1)), (1.0, (0.5, 0.33, 0.12))])
    streak = nt.nodes.new("ShaderNodeTexWave")                   # streaks fanning across each plate
    streak.wave_type = "RINGS"
    streak.inputs["Scale"].default_value = 6
    streak.inputs["Distortion"].default_value = 9
    streak.inputs["Detail"].default_value = 4
    S.link(nt, tc.outputs["Object"], streak.inputs["Vector"])
    dark = nt.nodes.new("ShaderNodeMix")
    dark.data_type = "RGBA"
    dark.blend_type = "MULTIPLY"
    sk = nt.nodes.new("ShaderNodeMapRange")
    sk.inputs["From Min"].default_value = 0.55
    sk.inputs["From Max"].default_value = 1.0
    sk.inputs["To Max"].default_value = 0.55
    S.link(nt, streak.outputs["Fac"], sk.inputs["Value"])
    S.link(nt, sk.outputs[0], dark.inputs["Factor"])
    S.link(nt, plate_col, dark.inputs[6])
    dark.inputs[7].default_value = (0.08, 0.05, 0.02, 1)
    seam = nt.nodes.new("ShaderNodeMapRange")
    seam.inputs["From Min"].default_value = 0.0
    seam.inputs["From Max"].default_value = 0.04
    S.link(nt, edge.outputs["Distance"], seam.inputs["Value"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    S.link(nt, seam.outputs[0], mix.inputs["Factor"])
    mix.inputs[6].default_value = (0.62, 0.55, 0.38, 1)          # pale seams between plates
    S.link(nt, dark.outputs[2], mix.inputs[7])
    S.link(nt, mix.outputs[2], b.inputs["Base Color"])
    rough = nt.nodes.new("ShaderNodeTexNoise")
    rough.inputs["Scale"].default_value = 30
    rough.inputs["Detail"].default_value = 8
    bsum = nt.nodes.new("ShaderNodeMath")
    bsum.operation = "ADD"
    S.link(nt, seam.outputs[0], bsum.inputs[0])
    S.link(nt, rough.outputs["Fac"], bsum.inputs[1])
    bn = nt.nodes.new("ShaderNodeBump")
    bn.inputs["Strength"].default_value = 0.35
    S.link(nt, bsum.outputs[0], bn.inputs["Height"])
    S.link(nt, bn.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = 0.42
    b.inputs["Coat Weight"].default_value = 0.5
    b.inputs["Coat Roughness"].default_value = 0.15
    # skin (head, neck, flippers): dark olive-brown scales outlined in pale cream, like a green sea turtle
    skin, nt = S.node_mat("TurtleSkin")
    b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 14
    S.link(nt, tc.outputs["Object"], vor.inputs["Vector"])
    cellc = nt.nodes.new("ShaderNodeTexVoronoi")
    cellc.inputs["Scale"].default_value = 14
    S.link(nt, tc.outputs["Object"], cellc.inputs["Vector"])
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    S.link(nt, cellc.outputs["Color"], sep.inputs[0])
    cell_col = C.ramp_colour(nt, sep.outputs["Green"], [(0.0, (0.1, 0.07, 0.03)), (1.0, (0.24, 0.17, 0.06))])
    rim = nt.nodes.new("ShaderNodeMapRange")
    rim.inputs["From Min"].default_value = 0.0
    rim.inputs["From Max"].default_value = 0.09
    S.link(nt, vor.outputs["Distance"], rim.inputs["Value"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    S.link(nt, rim.outputs[0], mix.inputs["Factor"])
    mix.inputs[6].default_value = (0.7, 0.62, 0.42, 1)
    S.link(nt, cell_col, mix.inputs[7])
    S.link(nt, mix.outputs[2], b.inputs["Base Color"])
    bn = nt.nodes.new("ShaderNodeBump")
    bn.inputs["Strength"].default_value = 0.5
    S.link(nt, rim.outputs[0], bn.inputs["Height"])
    S.link(nt, bn.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = 0.45
    b.inputs["Coat Weight"].default_value = 0.3
    b.inputs["Subsurface Weight"].default_value = 0.15
    belly = S.lit_material("TurtleBelly", (0.55, 0.5, 0.33), rough=0.55, caustic=0)
    return shell, skin, belly


def turtle(name, L, strokes):
    shell_m, skin_m, belly_m = turtle_materials()
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    shell = ellipsoid(name + "_shell", (L * 0.5, L * 0.4, L * 0.17), (0, 0, L * 0.03), shell_m)
    belly = ellipsoid(name + "_belly", (L * 0.46, L * 0.36, L * 0.07), (0, 0, -L * 0.03), belly_m)
    head = ellipsoid(name + "_head", (L * 0.13, L * 0.085, L * 0.08), (L * 0.6, 0, L * 0.02), skin_m, 32)
    neck = ellipsoid(name + "_neck", (L * 0.12, L * 0.08, L * 0.06), (L * 0.47, 0, 0), skin_m, 24)
    eyes = []
    lid = S.lit_material("TurtleEyelid", (0.55, 0.48, 0.32), rough=0.5, caustic=0)
    for side in (1, -1):
        e = ellipsoid(name + "_eye", (L * 0.026, L * 0.022, L * 0.024), (L * 0.655, side * L * 0.068, L * 0.042),
                      C.eye_material(), 24)
        rim = ellipsoid(name + "_lid", (L * 0.031, L * 0.026, L * 0.029), (L * 0.651, side * L * 0.064, L * 0.042), lid, 24)
        eyes += [e, rim]
    for part in [shell, belly, head, neck] + eyes:
        parent(part, root)
    # flippers: pivots (Empties) at the shoulders and hips, flapping on whole-number strokes per loop
    parts = []
    for side in (1, -1):
        for (pos, length, width, base_rot, amp, k_mul, sweep) in (
                ((L * 0.27, side * L * 0.33, -L * 0.03), L * 0.62, L * 0.2, (0, 0, side * math.radians(55)), 0.45, 1, 0.45),
                ((-L * 0.36, side * L * 0.27, -L * 0.04), L * 0.22, L * 0.12, (0, 0, side * math.radians(140)), 0.2, 1, 0.1)):
            piv = bpy.data.objects.new(name + "_pivot", None)
            bpy.context.collection.objects.link(piv)
            piv.location = pos
            piv.rotation_euler = base_rot
            parent(piv, root)
            f = flipper(name + "_flipper", length, width, skin_m, sweep)
            f.scale.y = -side                                     # the curve trails backwards on both sides
            parent(f, piv)
            # stroke: the flipper beats down and up about its root (local y axis), and sweeps back a little on the
            # down-stroke (z); it stays outside the shell throughout
            S.theta_driver(piv, "rotation_euler", f"{amp}*sin({strokes * k_mul}*t)", 1)
            S.theta_driver(piv, "rotation_euler", f"{base_rot[2]} - {side * amp * 0.35}*cos({strokes * k_mul}*t)", 2)
            parts.append(f)
    return root


# ------------------------------------------------------------------ manta
def manta_group():
    g = bpy.data.node_groups.new("MantaFlap", "GeometryNodeTree")
    io = g.interface
    io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for nm in ("Amp", "Half", "Beats"):
        io.new_socket(nm, in_out="INPUT", socket_type="NodeSocketFloat")
    io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n = g.nodes
    L = g.links.new
    gi, go = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
    pos = n.new("GeometryNodeInputPosition")
    sep = n.new("ShaderNodeSeparateXYZ")
    L(pos.outputs[0], sep.inputs[0])
    t = n.new("GeometryNodeInputSceneTime")

    def m(op, a, b=0.0):
        node = n.new("ShaderNodeMath")
        node.operation = op
        for k, x in enumerate((a, b)):
            if isinstance(x, (int, float)):
                node.inputs[k].default_value = x
            else:
                L(x, node.inputs[k])
        return node.outputs[0]
    span = m("DIVIDE", m("ABSOLUTE", sep.outputs["Y"]), gi.outputs["Half"])           # 0 centre .. 1 wingtip
    ph = m("MULTIPLY", m("DIVIDE", m("MULTIPLY", t.outputs["Frame"], gi.outputs["Beats"]), float(N)), 2 * math.pi)
    wave = m("SINE", m("SUBTRACT", ph, m("MULTIPLY", span, 1.4)))
    dz = m("MULTIPLY", m("MULTIPLY", gi.outputs["Amp"], m("POWER", span, 1.8)), wave)
    comb = n.new("ShaderNodeCombineXYZ")
    L(dz, comb.inputs["Z"])
    sp = n.new("GeometryNodeSetPosition")
    L(gi.outputs["Geometry"], sp.inputs["Geometry"])
    L(comb.outputs[0], sp.inputs["Offset"])
    L(sp.outputs[0], go.inputs["Geometry"])
    return g


def manta(name, span_m, beats):
    """planform: a broad diamond with swept, pointed wings, thicker in the middle; seen from below"""
    import scans                                                     # noqa: E402
    if scans.available("manta"):                                     # realistic downloaded model (CC BY)
        o = scans.place("manta", name, span_m)                       # wingspan 1 in its own units
        mod = o.modifiers.new("Flap", "NODES")
        mod.node_group = manta_group()
        S.set_inputs(mod, Amp=0.16, Half=0.5, Beats=float(beats))
        return o
    half = span_m / 2
    bm = bmesh.new()
    nx, ny = 40, 80
    grid = {}
    for i in range(nx + 1):
        x = -0.55 * half + 1.1 * half * i / nx                        # body length about half the span
        for j in range(ny + 1):
            y = -half + span_m * j / ny
            u = abs(y) / half
            # leading edge (front) and trailing edge (back) of the wing at this span position
            front = 0.42 * half * (1 - u ** 1.6) + 0.05 * half
            back = -0.5 * half * (1 - u) ** 0.7 + 0.18 * half * u ** 3
            if back <= x <= front:
                thick = 0.07 * half * (1 - u) ** 1.5 * math.sin(math.pi * (x - back) / max(front - back, 1e-6))
                grid[(i, j)] = (bm.verts.new((x, y, thick)), bm.verts.new((x, y, -thick * 0.6)))
    for i in range(nx):
        for j in range(ny):
            q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            if all(k in grid for k in q):
                bm.faces.new([grid[k][0] for k in q])
                bm.faces.new([grid[k][1] for k in reversed(q)])
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    # head lobes and tail
    for side in (1, -1):
        res = bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=0.06 * half)
        for v in res["verts"]:
            v.co = Vector((v.co.x * 2.2 + 0.5 * half, v.co.y + side * 0.12 * half, v.co.z * 0.7 - 0.02 * half))
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.015 * half, radius2=0.002, depth=0.9 * half)
    for v in res["verts"]:
        v.co = Vector((v.co.z - 0.95 * half, v.co.y, v.co.x))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    o.modifiers.new("smooth", "SUBSURF").levels = 1
    mod = o.modifiers.new("Flap", "NODES")
    mod.node_group = manta_group()
    S.set_inputs(mod, Amp=0.32 * half, Half=half, Beats=float(beats))
    m, nt = S.node_mat("Manta")
    b = nt.nodes["Principled BSDF"]
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    S.link(nt, geo.outputs["Normal"], sep.inputs[0])
    col = C.ramp_colour(nt, sep.outputs["Z"], [(0.35, (0.75, 0.77, 0.78)), (0.55, (0.05, 0.06, 0.08))])   # white belly, black back
    S.link(nt, col, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.4
    b.inputs["Subsurface Weight"].default_value = 0.1
    o.data.materials.append(m)
    return o


# ------------------------------------------------------------------ jellyfish
def jelly(name, d, tint, pulses):
    m, nt = S.node_mat(name + "_mat")
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*tint, 1)
    b.inputs["Roughness"].default_value = 0.1
    b.inputs["Transmission Weight"].default_value = 0.6
    b.inputs["Alpha"].default_value = 0.4
    lw = nt.nodes.new("ShaderNodeLayerWeight")                  # glowing rim, glassy middle
    lw.inputs["Blend"].default_value = 0.35
    S.link(nt, lw.outputs["Facing"], b.inputs["Emission Strength"])
    b.inputs["Emission Color"].default_value = (*[min(1, c * 1.3) for c in tint], 1)
    m.surface_render_method = "BLENDED"
    m.use_backface_culling = False
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=d / 2)
    bell = bpy.context.object
    bell.name = name
    import bmesh as _bm
    bm = _bm.new()
    bm.from_mesh(bell.data)
    _bm.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < -d * 0.02], context="VERTS")
    bm.to_mesh(bell.data)
    bm.free()
    bell.scale.z = 0.72
    for v in bell.data.vertices:                                 # flare the rim outwards a little
        if v.co.z < d * 0.12:
            k = 1 + 0.12 * (1 - v.co.z / (d * 0.12))
            v.co.x *= k
            v.co.y *= k
    bell.data.materials.append(m)
    bpy.ops.object.shade_smooth()
    # bell pulse: wider and flatter, then narrower and taller
    S.theta_driver(bell, "scale", f"1 + 0.12*sin({pulses}*t)", 0)
    S.theta_driver(bell, "scale", f"1 + 0.12*sin({pulses}*t)", 1)
    S.theta_driver(bell, "scale", f"0.8 - 0.12*sin({pulses}*t)", 2)
    tm, _ = S.node_mat(name + "_tent")
    tb = tm.node_tree.nodes["Principled BSDF"]
    tb.inputs["Base Color"].default_value = (*tint, 1)
    tb.inputs["Alpha"].default_value = 0.35
    tb.inputs["Emission Color"].default_value = (*tint, 1)
    tb.inputs["Emission Strength"].default_value = 0.3
    tm.surface_render_method = "BLENDED"
    sway = RF.sway_driver_empty(name + "_sway", 0.6, 2, 0.4)
    tents = []
    for k in range(28):                                          # fine marginal tentacles: curled, varied lengths
        a = 2 * math.pi * k / 28
        r = d * 0.47
        x0, y0 = r * math.cos(a), r * math.sin(a)
        ln = d * (1.6 + 1.6 * ((k * 7) % 9) / 8)
        ph = (k * 2.399) % (2 * math.pi)
        pts = []
        for i in range(8):
            u = i / 7
            spread = 1 + 0.35 * u                                # drift outwards a little as they hang
            curl = d * 0.12 * u * math.sin(u * 7 + ph)           # a gentle S-curve, different on each
            pts.append((x0 * spread + curl * -math.sin(a), y0 * spread + curl * math.cos(a), -u * ln))
        radii = [d * (0.006 - 0.0045 * i / 7) for i in range(8)]
        tents.append(RF.tube(pts, radii, tm, "tentacle", res=6))
    meshes = [RF.to_mesh(t_) for t_ in tents]
    # oral arms: four frilly, translucent ribbons that spiral down from the centre and ruffle along their edges
    am, ant = S.node_mat(name + "_arms")
    ab = ant.nodes["Principled BSDF"]
    ab.inputs["Base Color"].default_value = (*[min(1, c * 1.1) for c in tint], 1)
    ab.inputs["Alpha"].default_value = 0.42
    ab.inputs["Roughness"].default_value = 0.2
    ab.inputs["Subsurface Weight"].default_value = 0.5
    lw2 = ant.nodes.new("ShaderNodeLayerWeight")                 # edges catch the light, faces stay glassy
    lw2.inputs["Blend"].default_value = 0.5
    S.link(ant, lw2.outputs["Facing"], ab.inputs["Emission Strength"])
    ab.inputs["Emission Color"].default_value = (*tint, 1)
    am.surface_render_method = "BLENDED"
    am.use_backface_culling = False
    bm = bmesh.new()
    rows, cols = 40, 7
    for k in range(4):
        a0 = 2 * math.pi * k / 4 + 0.4
        grid = []
        for i in range(rows + 1):
            u = i / rows
            ang = a0 + 1.6 * u                                   # spirals about half a turn going down
            rad = d * (0.06 + 0.1 * u)
            cx, cy, cz = rad * math.cos(ang), rad * math.sin(ang), -u * d * 1.5 - d * 0.05
            width = d * (0.16 * (1 - u) ** 0.7 + 0.02)
            tx, ty = -math.sin(ang), math.cos(ang)               # ribbon spans sideways round the spiral
            row = []
            for j in range(cols + 1):
                w = j / cols - 0.5
                edge = abs(w) * 2
                ruffle = d * 0.05 * edge ** 2 * math.sin(u * 38 + j * 0.9 + k)   # frilled edges
                ox = math.cos(ang) * ruffle
                oy = math.sin(ang) * ruffle
                row.append(bm.verts.new((cx + tx * w * width + ox, cy + ty * w * width + oy, cz + ruffle * 0.4)))
            grid.append(row)
        for i in range(rows):
            for j in range(cols):
                f = bm.faces.new((grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j]))
                f.smooth = True
    arms_me = bpy.data.meshes.new(name + "_arms")
    bm.to_mesh(arms_me)
    bm.free()
    arms = bpy.data.objects.new(name + "_arms", arms_me)
    bpy.context.collection.objects.link(arms)
    arms.data.materials.append(am)
    arms.location = bell.location
    meshes.append(arms)
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    for m_ in meshes:
        m_.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.join()
    tent = bpy.context.object
    # sway weighted towards the tips (lowest points)
    vg = tent.vertex_groups.new(name="sway")
    for v in tent.data.vertices:
        vg.add([v.index], min(1.0, -v.co.z / (d * 3.2)), "REPLACE")
    tex = bpy.data.textures.new(name + "_swaytex", "CLOUDS")
    tex.noise_scale = d * 2
    for axis in ("X", "Y"):
        dm = tent.modifiers.new("sway" + axis, "DISPLACE")
        dm.texture = tex
        dm.texture_coords = "OBJECT"
        dm.texture_coords_object = sway
        dm.direction = axis
        dm.strength = d * 0.8
        dm.vertex_group = "sway"
    parent(tent, bell)
    # gonads: four faint horseshoe rings seen through the bell (moon-jelly style)
    gm, gnt = S.node_mat(name + "_gonad")
    gb = gnt.nodes["Principled BSDF"]
    gb.inputs["Base Color"].default_value = (*[min(1, c * 1.2) for c in (tint[0], tint[1] * 0.8, tint[2])], 1)
    gb.inputs["Alpha"].default_value = 0.55
    gb.inputs["Emission Color"].default_value = (*tint, 1)
    gb.inputs["Emission Strength"].default_value = 0.6
    gm.surface_render_method = "BLENDED"
    for k in range(4):
        a = 2 * math.pi * k / 4 + 0.4
        bpy.ops.mesh.primitive_torus_add(major_radius=d * 0.09, minor_radius=d * 0.018, major_segments=24,
                                         minor_segments=8, location=(d * 0.16 * math.cos(a), d * 0.16 * math.sin(a), d * 0.12))
        g = bpy.context.object
        g.scale.z = 0.5
        g.rotation_euler.z = a
        g.data.materials.append(gm)
        bpy.ops.object.shade_smooth()
        parent(g, bell)
    return bell


# ------------------------------------------------------------------ placement
def build(span):
    import turtle_scan                                                       # noqa: E402
    if turtle_scan.available():                                              # scanned real turtle (CC BY)
        t = turtle_scan.turtle("Turtle", 1.5, strokes=27)
    else:
        t = turtle("Turtle", 1.5, strokes=27)
    C.cross(t, span, 0.3, 1, -1, -1.0, 4.0, bob=0.3, bob_k=1, bob_ph=1.0)
    ma = manta("Manta", 4.5, beats=21)
    ma.visible_shadow = False                                        # high up: its shadow would be soft and faint
    C.cross(ma, span + 4, 0.55, 1, -1, 6.0, 7.6, bob=0.4, bob_k=1, bob_ph=2.0)
    # the second one's start in the loop keeps it well below the manta when the manta passes over it (route_check.py)
    # start spots: open sand with nothing overhead, hidden from the camera behind reef rock (ray-tested), so each
    # jellyfish appears from behind the rocks rather than out of them
    for i, (x, y, d, tint, pulses, y0) in enumerate(((-3.5, 10.0, 0.55, (0.65, 0.5, 0.9), 48, 0.1),
                                                      (4.5, 5.0, 0.45, (0.5, 0.7, 0.95), 54, 0.3),
                                                      (1.5, 4.0, 0.5, (0.7, 0.55, 0.85), 42, 0.8))):
        j = jelly(f"Jelly{i}", d, tint, pulses)
        # rise from the sand behind the reef to above the frame, once per loop, with a slight sideways drift
        u = f"({y0} + frame/{N})"
        S.theta_driver(j, "location", f"0.25 + 16*({u} - floor({u}))", 2)
        S.theta_driver(j, "location", f"{x} + 0.15*sin(t + {y0 * 6})", 0)
        j.location.y = y
