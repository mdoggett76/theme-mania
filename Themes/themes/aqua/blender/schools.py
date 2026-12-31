"""Schools of small fish: one swimming sardine copied onto a cloud of points by geometry nodes. The cloud breathes
(stretches and bunches) and every fish drifts a little, all on whole-number cycles per loop."""
import math

import bpy

import creatures as C
import scene as S

N = S.N


def school_group(fish):
    g = bpy.data.node_groups.new("School", "GeometryNodeTree")
    io = g.interface
    io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for name in ("Count", "SpreadX", "SpreadY", "SpreadZ", "Seed", "Jitter"):
        io.new_socket(name, in_out="INPUT", socket_type="NodeSocketFloat")
    io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n = g.nodes
    L = g.links.new
    gi, go = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
    t = n.new("GeometryNodeInputSceneTime")

    def m(op, a, b):
        node = n.new("ShaderNodeMath")
        node.operation = op
        for k, x in enumerate((a, b)):
            if isinstance(x, (int, float)):
                node.inputs[k].default_value = x
            else:
                L(x, node.inputs[k])
        return node.outputs[0]
    theta = m("MULTIPLY", m("DIVIDE", t.outputs["Frame"], float(N)), 2 * math.pi)

    pts = n.new("GeometryNodePoints")
    toint = n.new("FunctionNodeFloatToInt")
    L(gi.outputs["Count"], toint.inputs[0])
    L(toint.outputs[0], pts.inputs["Count"])
    rnd = n.new("FunctionNodeRandomValue")
    rnd.data_type = "FLOAT_VECTOR"
    rnd.inputs["Min"].default_value = (-1, -1, -1)
    rnd.inputs["Max"].default_value = (1, 1, 1)
    seed = n.new("FunctionNodeFloatToInt")
    L(gi.outputs["Seed"], seed.inputs[0])
    L(seed.outputs[0], rnd.inputs["Seed"])
    # breathing cloud: x stretches while y/z bunch, twice per loop
    breath = m("ADD", 1.0, m("MULTIPLY", 0.2, m("SINE", m("MULTIPLY", theta, 2.0), 0)))
    sx = m("MULTIPLY", gi.outputs["SpreadX"], breath)
    inv = m("DIVIDE", 1.0, breath)
    sy = m("MULTIPLY", gi.outputs["SpreadY"], inv)
    sz = m("MULTIPLY", gi.outputs["SpreadZ"], inv)
    scl = n.new("ShaderNodeCombineXYZ")
    L(sx, scl.inputs[0]); L(sy, scl.inputs[1]); L(sz, scl.inputs[2])                  # noqa: E702
    mul = n.new("ShaderNodeVectorMath")
    mul.operation = "MULTIPLY"
    L(rnd.outputs["Value"], mul.inputs[0])
    L(scl.outputs[0], mul.inputs[1])
    # each fish drifts: noise sampled at its home position + a point circling once per loop
    circ = n.new("ShaderNodeCombineXYZ")
    L(m("MULTIPLY", 1.5, m("COSINE", theta, 0)), circ.inputs[0])
    L(m("MULTIPLY", 1.5, m("SINE", theta, 0)), circ.inputs[1])
    addc = n.new("ShaderNodeVectorMath")
    addc.operation = "ADD"
    L(rnd.outputs["Value"], addc.inputs[0])
    L(circ.outputs[0], addc.inputs[1])
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.8
    L(addc.outputs[0], noise.inputs["Vector"])
    centre = n.new("ShaderNodeVectorMath")
    centre.operation = "SUBTRACT"
    L(noise.outputs["Color"], centre.inputs[0])
    centre.inputs[1].default_value = (0.5, 0.5, 0.5)
    jit = n.new("ShaderNodeVectorMath")
    jit.operation = "SCALE"
    L(centre.outputs[0], jit.inputs[0])
    L(gi.outputs["Jitter"], jit.inputs["Scale"])
    pos = n.new("ShaderNodeVectorMath")
    pos.operation = "ADD"
    L(mul.outputs[0], pos.inputs[0])
    L(jit.outputs[0], pos.inputs[1])
    setp = n.new("GeometryNodeSetPosition")
    L(pts.outputs[0], setp.inputs["Geometry"])
    L(pos.outputs[0], setp.inputs["Position"])
    oi = n.new("GeometryNodeObjectInfo")
    oi.inputs["Object"].default_value = fish            # set on the node: a modifier object input hangs Blender 5.3
    inst = n.new("GeometryNodeInstanceOnPoints")
    L(setp.outputs[0], inst.inputs["Points"])
    L(oi.outputs["Geometry"], inst.inputs["Instance"])
    rrot = n.new("FunctionNodeRandomValue")                  # small heading differences
    rrot.data_type = "FLOAT_VECTOR"
    rrot.inputs["Min"].default_value = (-0.08, -0.12, -0.15)
    rrot.inputs["Max"].default_value = (0.08, 0.12, 0.15)
    L(rrot.outputs["Value"], inst.inputs["Rotation"])
    rsc = n.new("FunctionNodeRandomValue")
    rsc.data_type = "FLOAT"
    rsc.inputs["Min"].default_value = 0.85
    rsc.inputs["Max"].default_value = 1.15
    L(rsc.outputs["Value"], inst.inputs["Scale"])
    L(inst.outputs[0], go.inputs["Geometry"])
    return g


def school(name, fish, count, spread, seed, jitter=0.4):
    me = bpy.data.meshes.new(name)
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    mod = o.modifiers.new("School", "NODES")
    mod.node_group = bpy.data.node_groups.get("School") or school_group(fish)
    S.set_inputs(mod, Count=float(count), SpreadX=spread[0], SpreadY=spread[1], SpreadZ=spread[2],
                 Seed=float(seed), Jitter=jitter)
    return o


def build(span):
    fish, L = C.make_fish("sardine", "SardineTemplate", 2.0)
    C.add_swim(fish, amp=L * 0.12, length=L, waves=0.9, beats=180)
    fish.hide_render = True
    fish.location = (0, -200, -50)                                         # out of sight; only copied
    # name, count, spread (x, y, z m), seed, x0, laps, direction, y, z
    for i, (count, spread, seed, x0, laps, d, y, z) in enumerate((
            (90, (2.4, 0.9, 0.7), 3, 0.15, 2, -1, 3.5, 4.2),
            (70, (2.0, 0.8, 0.6), 7, 0.6, 1, 1, 8.0, 6.4),
            (120, (3.5, 1.4, 1.0), 11, 0.35, 1, 1, 18.0, 5.5),
            (60, (1.6, 0.6, 0.5), 17, 0.8, 1, -1, -2.0, 3.4),
            (150, (4.5, 1.6, 1.2), 23, 0.05, 1, -1, 11.0, 3.0))):
        o = school(f"School{i}", fish, count, spread, seed)
        o.visible_shadow = False                                          # a whole school's shadow is a dark blot
        C.cross(o, span + 2 * spread[0], x0, laps, d, y, z, bob=0.5, bob_k=1, bob_ph=x0 * 6)
