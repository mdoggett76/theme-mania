"""Bubbles rising up the screen for depth: thin streams from vents in the reef, plus a scatter of single bubbles across
the scene. One small sphere copied onto points by geometry nodes. Each bubble rises a whole number of times per loop
(its height wraps with fract), wobbles sideways on whole-number cycles and grows a little as it rises, so the loop
joins. Built with bmesh and geometry nodes only (no operators: see scene.build)."""
import math

import bmesh
import bpy

import scene as S

N = S.N


def bubble_mesh():
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    me = bpy.data.meshes.new("Bubble")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new("BubbleTemplate", me)
    bpy.context.collection.objects.link(o)
    m, nt = S.node_mat("Bubble")
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.85, 0.95, 1.0, 1)
    b.inputs["Roughness"].default_value = 0.02
    b.inputs["Transmission Weight"].default_value = 1.0
    b.inputs["IOR"].default_value = 1.0 / 1.33                    # air in water
    lw = nt.nodes.new("ShaderNodeLayerWeight")                    # bright rim, clear middle
    lw.inputs["Blend"].default_value = 0.2
    S.link(nt, lw.outputs["Facing"], b.inputs["Alpha"])
    b.inputs["Emission Color"].default_value = (0.7, 0.9, 1.0, 1)
    S.link(nt, lw.outputs["Facing"], b.inputs["Emission Strength"])
    m.surface_render_method = "BLENDED"
    o.data.materials.append(m)
    o.hide_render = True                                          # only copied (the copies render)
    o.location = (0, -200, -50)
    return o


def bubble_group(template):
    g = bpy.data.node_groups.new("Bubbles", "GeometryNodeTree")
    io = g.interface
    io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for name in ("Count", "Seed", "SpreadX", "SpreadY", "Height", "Size", "MinLaps", "Wobble"):
        io.new_socket(name, in_out="INPUT", socket_type="NodeSocketFloat")
    io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n = g.nodes
    L = g.links.new
    gi, go = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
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

    def rnd(seed_off, lo=0.0, hi=1.0):
        r = n.new("FunctionNodeRandomValue")
        r.data_type = "FLOAT"
        fl = lambda socks, nm: next(x for x in socks if x.name == nm and x.type == "VALUE")   # noqa: E731
        fl(r.inputs, "Min").default_value = lo
        fl(r.inputs, "Max").default_value = hi
        s = n.new("FunctionNodeFloatToInt")
        L(m("ADD", gi.outputs["Seed"], float(seed_off)), s.inputs[0])
        L(s.outputs[0], r.inputs["Seed"])
        return fl(r.outputs, "Value")

    loop = m("DIVIDE", t.outputs["Frame"], float(N))             # 0..1 over the loop
    pts = n.new("GeometryNodePoints")
    cnt = n.new("FunctionNodeFloatToInt")
    L(gi.outputs["Count"], cnt.inputs[0])
    L(cnt.outputs[0], pts.inputs["Count"])
    # whole-number rises per loop: MinLaps + 0..2
    laps = m("ADD", gi.outputs["MinLaps"], m("FLOOR", rnd(1, 0.0, 2.999)))
    h = m("FRACT", m("ADD", rnd(2), m("MULTIPLY", laps, loop)))  # 0..1 up the column, wraps
    z = m("MULTIPLY", h, gi.outputs["Height"])
    wk = m("ADD", 2.0, m("FLOOR", rnd(3, 0.0, 3.999)))           # whole-number wobble cycles per loop
    wob = m("MULTIPLY", gi.outputs["Wobble"], m("SINE", m("ADD", m("MULTIPLY", m("MULTIPLY", wk, loop), 2 * math.pi),
                                                            m("MULTIPLY", rnd(4), 6.283))))
    x = m("ADD", m("MULTIPLY", rnd(5, -1.0, 1.0), gi.outputs["SpreadX"]), wob)
    y = m("MULTIPLY", rnd(6, -1.0, 1.0), gi.outputs["SpreadY"])
    pos = n.new("ShaderNodeCombineXYZ")
    L(x, pos.inputs[0]); L(y, pos.inputs[1]); L(z, pos.inputs[2])                   # noqa: E702
    setp = n.new("GeometryNodeSetPosition")
    L(pts.outputs[0], setp.inputs["Geometry"])
    L(pos.outputs[0], setp.inputs["Position"])
    oi = n.new("GeometryNodeObjectInfo")
    oi.inputs["Object"].default_value = template
    inst = n.new("GeometryNodeInstanceOnPoints")
    L(setp.outputs[0], inst.inputs["Points"])
    L(oi.outputs["Geometry"], inst.inputs["Instance"])
    # size: random, growing by half as it rises; flattened a little (rising bubbles are not round)
    sz = m("MULTIPLY", m("MULTIPLY", gi.outputs["Size"], rnd(7, 0.4, 1.0)), m("ADD", 1.0, m("MULTIPLY", h, 0.5)))
    scl = n.new("ShaderNodeCombineXYZ")
    L(sz, scl.inputs[0]); L(sz, scl.inputs[1]); L(m("MULTIPLY", sz, 0.8), scl.inputs[2])   # noqa: E702
    L(scl.outputs[0], inst.inputs["Scale"])
    L(inst.outputs[0], go.inputs["Geometry"])
    return g


def stream(name, group, x, y, z, **values):
    me = bpy.data.meshes.new(name)
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    o.location = (x, y, z)
    mod = o.modifiers.new("Bubbles", "NODES")
    mod.node_group = group
    S.set_inputs(mod, **{k: float(v) for k, v in values.items()})
    o.visible_shadow = False
    return o


def build():
    g = bubble_group(bubble_mesh())
    # vents in the reef: narrow streams that rise all the way up (x, y, z, count, seed)
    for i, (x, y, z, count, seed) in enumerate(((-5.9, 0.8, 0.9, 55, 3), (2.1, 1.2, 1.0, 50, 11), (6.0, 2.6, 0.9, 45, 19),
                                                (-2.2, 6.8, 1.0, 30, 27), (0.6, -1.0, 0.6, 26, 35))):
        stream(f"BubbleVent{i}", g, x, y, z, Count=count, Seed=seed, SpreadX=0.06, SpreadY=0.06, Height=16.0,
               Size=0.04, MinLaps=3, Wobble=0.08)
    # single bubbles drifting up across the whole scene, near and far
    stream("BubbleScatterNear", g, 0.0, -4.0, 0.3, Count=60, Seed=101, SpreadX=8.0, SpreadY=2.0, Height=9.0,
           Size=0.032, MinLaps=2, Wobble=0.12)
    stream("BubbleScatterFar", g, 0.0, 8.0, 0.5, Count=120, Seed=211, SpreadX=16.0, SpreadY=6.0, Height=16.0,
           Size=0.05, MinLaps=2, Wobble=0.15)
