"""Small helpers for building geometry-node groups and shader node trees in code (used by the Reactor, Lava and
Glacial scenes). Inside Blender only.

    G = GN("Name")          a geometry-node group with Geometry in/out, plus G.f (0..1 over the loop) and G.th (theta)
    G.m("ADD", a, b)        Math node (numbers or sockets)
    G.a("attr")             a float named attribute
    G.wave(amp, ph, k)      amp * sin(ph + k*theta) from three per-point attributes
    point_cloud(name, cols) an object of loose vertices / polylines carrying per-point float attributes

Shader side: S(nt) wraps a node tree with the same m()/v() helpers and a driven loop value.
"""
import math
import os

import bpy

N = int(os.environ.get("BACKDROP_FRAMES", "1200"))
TAU = 2 * math.pi


def _set(links, sock, v):
    if isinstance(v, bpy.types.NodeSocket):
        links.new(v, sock)
    else:
        sock.default_value = v


class GN:
    def __init__(self, name):
        self.g = bpy.data.node_groups.new(name, "GeometryNodeTree")
        io = self.g.interface
        io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        self.n, self.L = self.g.nodes, self.g.links.new
        self.gi, self.go = self.n.new("NodeGroupInput"), self.n.new("NodeGroupOutput")
        t = self.n.new("GeometryNodeInputSceneTime")
        self.f = self.m("DIVIDE", t.outputs["Frame"], float(N))         # 0..1 over the loop
        self.th = self.m("MULTIPLY", self.f, TAU)

    def node(self, kind, **inputs):
        nd = self.n.new(kind)
        for k, v in inputs.items():
            _set(self.g.links, nd.inputs[k], v)
        return nd

    def m(self, op, a, b=0.0, c=None, clamp=False):
        nd = self.n.new("ShaderNodeMath")
        nd.operation = op
        nd.use_clamp = clamp
        for k, x in enumerate((a, b) if c is None else (a, b, c)):
            _set(self.g.links, nd.inputs[k], x)
        return nd.outputs[0]

    def a(self, name):
        nd = self.n.new("GeometryNodeInputNamedAttribute")
        nd.data_type = "FLOAT"
        nd.inputs["Name"].default_value = name
        return nd.outputs["Attribute"]

    def wave(self, amp, ph, k):
        return self.m("MULTIPLY", self.m("SINE", self.m("ADD", self.a(ph), self.m("MULTIPLY", self.a(k), self.th))), self.a(amp))

    def xyz(self, x, y, z):
        return self.node("ShaderNodeCombineXYZ", X=x, Y=y, Z=z).outputs[0]

    def pos(self):
        s = self.n.new("ShaderNodeSeparateXYZ")
        self.L(self.n.new("GeometryNodeInputPosition").outputs[0], s.inputs[0])
        return s.outputs[0], s.outputs[1], s.outputs[2]

    def store(self, geo, name, value, domain="POINT"):
        nd = self.n.new("GeometryNodeStoreNamedAttribute")
        nd.data_type, nd.domain = "FLOAT", domain
        self.L(geo, nd.inputs["Geometry"])
        nd.inputs["Name"].default_value = name
        _set(self.g.links, nd.inputs["Value"], value)
        return nd.outputs[0]

    def material(self, geo, mat):
        nd = self.node("GeometryNodeSetMaterial")
        self.L(geo, nd.inputs["Geometry"])
        nd.inputs["Material"].default_value = mat
        return nd.outputs[0]

    def out(self, geo):
        self.L(geo, self.go.inputs[0])
        return self.g


def point_cloud(name, cols):
    """an object made of loose vertices (or polylines, with 'edges') carrying per-point float attributes"""
    me = bpy.data.meshes.new(name)
    me.from_pydata(cols.pop("co"), cols.pop("edges", []), [])
    for k, vals in cols.items():
        at = me.attributes.new(k, "FLOAT", "POINT")
        at.data.foreach_set("value", [float(v) for v in vals])
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    return o


class S:
    """shader node-tree helper: s.m (Math), s.v (Vector Math), s.n(kind, **inputs), s.f (0..1 loop value)"""

    def __init__(self, nt):
        self.nt = nt
        self._f = None

    def n(self, kind, **inputs):
        nd = self.nt.nodes.new(kind)
        for k, v in inputs.items():
            _set(self.nt.links, nd.inputs[k], v)
        return nd

    def m(self, op, a, b=0.0, c=None, clamp=False):
        nd = self.nt.nodes.new("ShaderNodeMath")
        nd.operation = op
        nd.use_clamp = clamp
        for k, x in enumerate((a, b) if c is None else (a, b, c)):
            _set(self.nt.links, nd.inputs[k], x)
        return nd.outputs[0]

    def v(self, op, a, b=None, scale=None):
        nd = self.nt.nodes.new("ShaderNodeVectorMath")
        nd.operation = op
        _set(self.nt.links, nd.inputs[0], a)
        if b is not None:
            _set(self.nt.links, nd.inputs[1], b)
        if scale is not None:
            _set(self.nt.links, nd.inputs["Scale"], scale)
        return nd.outputs["Value"] if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else nd.outputs["Vector"]

    def link(self, a, b):
        self.nt.links.new(a, b)

    @property
    def f(self):
        """0..1 over the loop (a Value node driven by the frame)"""
        if self._f is None:
            nd = self.nt.nodes.new("ShaderNodeValue")
            fc = nd.outputs[0].driver_add("default_value")
            fc.driver.type = "SCRIPTED"
            fc.driver.expression = f"frame/{N}"
            self._f = nd.outputs[0]
        return self._f

    def pos(self):
        return self.n("ShaderNodeNewGeometry").outputs["Position"]

    def xyz(self, x, y, z):
        return self.n("ShaderNodeCombineXYZ", X=x, Y=y, Z=z).outputs[0]

    def sep(self, vec):
        s = self.n("ShaderNodeSeparateXYZ")
        self.link(vec, s.inputs[0])
        return s.outputs[0], s.outputs[1], s.outputs[2]

    def attr(self, name, kind="GEOMETRY"):
        a = self.nt.nodes.new("ShaderNodeAttribute")
        a.attribute_type, a.attribute_name = kind, name
        return a.outputs["Fac"]

    def flow(self, sample, p, direction, speed, cycles):
        """a pattern drifting along `direction` that loops: two copies offset half a cycle and cross-faded
        (flow-map trick). sample(vector) -> float socket. Moves speed units per cycle, cycles whole per loop."""
        ph1 = self.m("FRACT", self.m("MULTIPLY", self.f, float(cycles)))
        ph2 = self.m("FRACT", self.m("ADD", ph1, 0.5))
        a = sample(self.v("SUBTRACT", p, self.v("SCALE", direction, scale=self.m("MULTIPLY", ph1, speed))))
        b = sample(self.v("ADD", self.v("SUBTRACT", p, self.v("SCALE", direction, scale=self.m("MULTIPLY", ph2, speed))),
                          (17.3, 9.1, 4.7)))
        w = self.m("ABSOLUTE", self.m("SUBTRACT", self.m("MULTIPLY", ph1, 2.0), 1.0))   # 1 when ph1 resets, 0 mid-cycle
        return self.m("ADD", self.m("MULTIPLY", a, self.m("SUBTRACT", 1.0, w)), self.m("MULTIPLY", b, w))
