"""Painted markings for the dinosaurs, done in the shader in the animal's REST space.

The owner's palette is light greens with reds and yellows, and the downloaded paint jobs are dark. Each marking here
is worked out from where a point of skin sits on the undeformed animal (metres, +X nose, +Y left, +Z up, the same
frame the loaders use), so it stays put on the skin while the animal moves. That position comes from the mesh's
"Generated" texture coordinate, which Cycles takes from the mesh before the armature bends it.
"""
import bpy
from mathutils import Vector

import dino_core as C


class Nodes:
    """small helpers for building shader maths"""

    def __init__(self, nt):
        self.nt = nt

    def _in(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.nt.links.new(v, sock)
        elif isinstance(v, (tuple, list)) and sock.type == "RGBA" and len(v) == 3:
            sock.default_value = (*v, 1.0)
        else:
            sock.default_value = v

    def math(self, op, a, b=0.0, c=0.0, clamp=False):
        n = self.nt.nodes.new("ShaderNodeMath")
        n.operation = op
        n.use_clamp = clamp
        for s, v in zip(n.inputs, (a, b, c)):
            self._in(s, v)
        return n.outputs[0]

    def ramp(self, v, a, b, smooth=True):
        """0 at a, 1 at b (either way round)"""
        n = self.nt.nodes.new("ShaderNodeMapRange")
        n.interpolation_type = "SMOOTHSTEP" if smooth else "LINEAR"
        self._in(n.inputs["Value"], v)
        if a < b:
            n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = a, b
        else:                                   # falling: swap the outputs instead (SMOOTHSTEP needs min < max)
            n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = b, a
            n.inputs["To Min"].default_value, n.inputs["To Max"].default_value = 1.0, 0.0
        return n.outputs["Result"]

    def mix(self, fac, a, b, blend="MIX"):
        n = self.nt.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = blend
        self._in(n.inputs[0], fac)
        self._in(n.inputs[6], a)
        self._in(n.inputs[7], b)
        return n.outputs[2]

    def xyz(self, v):
        n = self.nt.nodes.new("ShaderNodeSeparateXYZ")
        self.nt.links.new(v, n.inputs[0])
        return n.outputs

    def lum(self, col):
        n = self.nt.nodes.new("ShaderNodeRGBToBW")
        self.nt.links.new(col, n.inputs[0])
        return n.outputs[0]

    def noise(self, vec, scale, detail=2.0, rough=0.55):
        n = self.nt.nodes.new("ShaderNodeTexNoise")
        self.nt.links.new(vec, n.inputs["Vector"])
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough
        return n.outputs["Fac"]

    def curve(self, v, pts):
        """piecewise-linear y(x) through pts [(x, y), ...] in real units"""
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        y1 = y1 if y1 > y0 else y0 + 1e-3
        n = self.nt.nodes.new("ShaderNodeFloatCurve")
        cu = n.mapping.curves[0]
        pts = sorted(pts)
        while len(cu.points) < len(pts):
            cu.points.new(0.5, 0.5)
        for cp, (x, y) in zip(cu.points, pts):
            cp.location = ((x - x0) / (x1 - x0), (y - y0) / (y1 - y0))
            cp.handle_type = "VECTOR"
        n.mapping.update()
        self._in(n.inputs["Value"], self.ramp(v, x0, x1, smooth=False))
        return self.math("MULTIPLY_ADD", n.outputs[0], y1 - y0, y0)


def rest_position(nt, proto, mesh_obj):
    """socket: the shading point's place on the undeformed animal, in root space (metres at scale 1)"""
    M = proto.fit @ proto.mesh_world[mesh_obj.name]
    bb = [Vector(c) for c in mesh_obj.bound_box]
    lo = Vector((min(c.x for c in bb), min(c.y for c in bb), min(c.z for c in bb)))
    hi = Vector((max(c.x for c in bb), max(c.y for c in bb), max(c.z for c in bb)))
    loc, rot, scl = M.decompose()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.vector_type = "POINT"
    d = hi - lo
    mp.inputs["Scale"].default_value = (d.x * scl.x, d.y * scl.y, d.z * scl.z)
    mp.inputs["Rotation"].default_value = rot.to_euler("XYZ")
    mp.inputs["Location"].default_value = M @ lo
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    return mp.outputs["Vector"]


def mottle(nt, pos, cell=0.14, strength=0.3, rough=0.12, value=0.16):
    """scaly skin for models that look smooth close to: pebble bump, blotchy value and roughness"""
    k = Nodes(nt)
    p = nt.nodes["Principled BSDF"]
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 1.0 / cell
    nt.links.new(pos, vor.inputs["Vector"])
    h = k.math("ADD", k.ramp(vor.outputs["Distance"], 0.0, 0.25), k.math("MULTIPLY", k.noise(pos, 2.2 / cell, 3.0), 0.6))
    bn = nt.nodes.new("ShaderNodeBump")
    bn.inputs["Strength"].default_value = strength
    bn.inputs["Distance"].default_value = cell * 0.18
    nt.links.new(h, bn.inputs["Height"])
    old = p.inputs["Normal"].links[0].from_socket if p.inputs["Normal"].is_linked else None
    if old is not None:
        nt.links.new(old, bn.inputs["Normal"])
    nt.links.new(bn.outputs["Normal"], p.inputs["Normal"])
    blot = k.noise(pos, 0.9 / cell * 0.25, 3.0, 0.6)
    base = p.inputs["Base Color"].links[0].from_socket
    dark = k.mix(1.0, base, k.math("MULTIPLY_ADD", blot, 2 * value, 1.0 - value), "MULTIPLY")
    nt.links.new(dark, p.inputs["Base Color"])
    r0 = p.inputs["Roughness"].links[0].from_socket if p.inputs["Roughness"].is_linked else p.inputs["Roughness"].default_value
    nt.links.new(k.math("ADD", k.math("MULTIPLY_ADD", blot, 2 * rough, -rough), r0, clamp=True), p.inputs["Roughness"])


# ------------------------------------------------------------------ the sauropod
def sauropod(nt, proto, mesh_obj, centre, radius):
    """fresh olive green above, a pale cream-tan underside, rust-red bands down the neck, back and tail, an ochre
    line along the flank. centre / radius: [(x, body centre-line height or half depth), ...] from the skeleton."""
    k = Nodes(nt)
    p = nt.nodes["Principled BSDF"]
    base = p.inputs["Base Color"].links[0].from_socket
    pos = rest_position(nt, proto, mesh_obj)
    x, y, z = k.xyz(pos)
    lum = k.lum(base)
    tone = k.math("POWER", lum, 0.62)                                   # the paint's own light and dark, lifted
    green = k.mix(1.0, (0.68, 0.90, 0.29), tone, "MULTIPLY")
    green = k.mix(0.25, green, base)                                     # keep a little of the original
    t = k.math("DIVIDE", k.math("SUBTRACT", z, k.curve(x, centre)), k.curve(x, radius))     # -1 belly .. +1 back
    wob = k.math("MULTIPLY_ADD", k.noise(pos, 0.55, 3.0), 0.7, -0.35)
    tw = k.math("ADD", t, wob)
    # underside: pale between the flank and the tops of the legs, the legs themselves stay green-grey
    belly = k.math("MULTIPLY", k.ramp(tw, -0.05, -0.75), k.ramp(t, -3.2, -1.7))
    pale = k.mix(1.0, (0.92, 0.92, 0.50), k.math("POWER", lum, 0.5), "MULTIPLY")
    col = k.mix(k.math("MULTIPLY", belly, 0.68), green, pale)
    # rust bands across the back: irregular, strongest on the neck and the tail's base, fading on the flank
    wave = k.math("SINE", k.math("ADD", k.math("MULTIPLY", x, 6.2832 / 1.55), k.math("MULTIPLY", k.noise(pos, 0.35, 2.0), 5.0)))
    band = k.math("MULTIPLY", k.ramp(wave, 0.25, 0.8), k.ramp(tw, -0.25, 0.55))
    rust = k.mix(1.0, (1.45, 0.42, 0.18), tone, "MULTIPLY")
    col = k.mix(k.math("MULTIPLY", band, 0.62), col, rust)
    # an ochre flank line where the green meets the pale
    line = k.math("MULTIPLY", k.math("MULTIPLY", k.ramp(tw, -0.55, -0.2), k.ramp(tw, 0.15, -0.2)), k.ramp(k.noise(pos, 1.3, 2.0), 0.35, 0.6))
    ochre = k.mix(1.0, (1.6, 1.25, 0.32), tone, "MULTIPLY")
    col = k.mix(k.math("MULTIPLY", line, 0.5), col, ochre)
    nt.links.new(col, p.inputs["Base Color"])


# ------------------------------------------------------------------ the Triceratops frill
def trike_frill(nt, proto, mesh_obj, spots=((2.06, 0.50, 3.02), (2.06, -0.50, 3.02)), size=0.36):
    """a red flush towards the frill's rim and one eye-spot each side (dark centre, yellow ring, red surround):
    the display colours of the owner's palette. Rest space: the frill spans x 1.5-2.7, y +-1.05, z 2.1-3.76."""
    k = Nodes(nt)
    p = nt.nodes["Principled BSDF"]
    base = p.inputs["Base Color"].links[0].from_socket
    pos = rest_position(nt, proto, mesh_obj)
    x, y, z = k.xyz(pos)
    tone = k.math("POWER", k.lum(base), 0.55)
    on_frill = k.math("MULTIPLY", k.math("MULTIPLY", k.ramp(x, 1.35, 1.5), k.ramp(x, 2.85, 2.6)), k.ramp(z, 2.45, 2.75))
    # distance from the frill's base centre (2.4, 0, 2.5) in the y-z plane, squashed to the frill's outline
    r = k.math("SQRT", k.math("ADD", k.math("POWER", k.math("DIVIDE", y, 1.05), 2.0),
                              k.math("POWER", k.math("DIVIDE", k.math("SUBTRACT", z, 2.45), 1.31), 2.0)))
    rim = k.math("MULTIPLY", k.ramp(r, 0.55, 0.98), on_frill)
    red = k.mix(1.0, (1.45, 0.40, 0.17), tone, "MULTIPLY")
    col = k.mix(k.math("MULTIPLY", rim, 0.5), base, red)
    yellow = k.mix(1.0, (1.8, 1.4, 0.34), tone, "MULTIPLY")
    dark = k.mix(1.0, (0.30, 0.10, 0.07), tone, "MULTIPLY")
    for sx, sy, sz in spots:
        d = k.math("SQRT", k.math("ADD", k.math("POWER", k.math("SUBTRACT", y, sy), 2.0), k.math("POWER", k.math("SUBTRACT", z, sz), 2.0)))
        d = k.math("ADD", d, k.math("MULTIPLY_ADD", k.noise(pos, 6.0, 1.0), 0.05, -0.025))
        col = k.mix(k.math("MULTIPLY", k.ramp(d, size, size * 0.8), on_frill), col, red)
        col = k.mix(k.math("MULTIPLY", k.ramp(d, size * 0.72, size * 0.62), on_frill), col, yellow)
        col = k.mix(k.math("MULTIPLY", k.ramp(d, size * 0.38, size * 0.30), on_frill), col, dark)
    nt.links.new(col, p.inputs["Base Color"])
    return pos
