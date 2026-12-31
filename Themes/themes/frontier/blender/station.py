"""Frontier's space station, built from code: pressurised modules in white insulation blankets with signal-red bands,
a lattice truss with rotary joints and equipment boxes, four pairs of two-blanket solar wings, segmented radiators,
a robotic arm, a dish and whip antennas, a windowed cupola, a docked crew capsule and blinking navigation lights.

Everything that moves is a whole number of cycles per loop (bltools.theta_driver), so the loop stays seamless.
No agency logos or markings (see shared/assets/ASSETS.md).
"""
import math

import bpy
from mathutils import Vector

import bltools as B

ROOT_LOC = Vector((14.0, 92.0, 7.5))        # upper right of frame, in front of the Earth
ROOT_ROT = (math.radians(8), math.radians(-6), math.radians(36))    # 3/4 view: modules read side-on
SCALE = 0.9
SPEED = max(1, round(B.N / 1200))     # loop multiples of 40 s: motions repeat SPEED times so they keep their pace


def link(nt, a, b):
    nt.links.new(a, b)


# ------------------------------------------------------------------ materials
def weathered(nt, base_socket_or_col, tc, scale=1.1, amount=0.7, grime=(0.30, 0.27, 0.21)):
    """years in orbit (16 Dec 2026: the station looked like a clean model pasted on): blotchy grime and staining from
    a large noise, finer scuffs, and every colour pulled a little towards a dull brown-grey. Returns a colour socket."""
    big = nt.nodes.new("ShaderNodeTexNoise")
    big.inputs["Scale"].default_value, big.inputs["Detail"].default_value = scale, 8.0
    big.inputs["Roughness"].default_value = 0.6
    link(nt, tc.outputs["Object"], big.inputs["Vector"])
    fine = nt.nodes.new("ShaderNodeTexNoise")
    fine.inputs["Scale"].default_value, fine.inputs["Detail"].default_value = scale * 14, 4.0
    link(nt, tc.outputs["Object"], fine.inputs["Vector"])
    stain = nt.nodes.new("ShaderNodeMapRange")
    stain.inputs["From Min"].default_value, stain.inputs["From Max"].default_value = 0.40, 0.70
    stain.inputs["To Max"].default_value = amount
    link(nt, big.outputs["Fac"], stain.inputs["Value"])
    scuff = nt.nodes.new("ShaderNodeMapRange")
    scuff.inputs["From Min"].default_value, scuff.inputs["From Max"].default_value = 0.6, 0.75
    scuff.inputs["To Max"].default_value = amount * 0.5
    link(nt, fine.outputs["Fac"], scuff.inputs["Value"])
    tot = nt.nodes.new("ShaderNodeMath")
    tot.operation = "ADD"
    tot.use_clamp = True
    link(nt, stain.outputs["Result"], tot.inputs[0])
    link(nt, scuff.outputs["Result"], tot.inputs[1])
    tot2 = nt.nodes.new("ShaderNodeMath")
    tot2.operation = "ADD"
    tot2.inputs[1].default_value = 0.2                                    # a little dulling everywhere
    tot2.use_clamp = True
    link(nt, tot.outputs[0], tot2.inputs[0])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    link(nt, tot2.outputs[0], mix.inputs[0])
    if isinstance(base_socket_or_col, bpy.types.NodeSocket):
        link(nt, base_socket_or_col, mix.inputs[6])
    else:
        mix.inputs[6].default_value = tuple(base_socket_or_col)[:3] + (1,)
    mix.inputs[7].default_value = grime + (1,)
    return mix.outputs[2]


def panel_tint(nt, base_socket, tc, scale=2.2):
    """panel variation: each quilted panel a slightly different shade (some newer and whiter, some sun-yellowed)"""
    br = nt.nodes.new("ShaderNodeTexBrick")
    br.inputs["Scale"].default_value = scale
    br.inputs["Mortar Size"].default_value = 0.0
    br.inputs["Color1"].default_value = (1.0, 0.97, 0.9, 1)
    br.inputs["Color2"].default_value = (0.78, 0.79, 0.80, 1)
    br.inputs["Bias"].default_value = 0.0
    link(nt, tc.outputs["UV"], br.inputs["Vector"])
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.inputs[0].default_value = 1.0
    link(nt, base_socket, mul.inputs[6])
    link(nt, br.outputs["Color"], mul.inputs[7])
    return mul.outputs[2]


def blanket_material(name, base=(0.82, 0.81, 0.78), stripes=True):
    """multi-layer insulation: off-white fabric, soft wrinkles, quilting seams, optional signal-red bands"""
    m, nt = B.node_mat(name)
    p = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    p.inputs["Roughness"].default_value = 0.62
    p.inputs["Sheen Weight"].default_value = 0.15
    wr = nt.nodes.new("ShaderNodeTexNoise")
    wr.inputs["Scale"].default_value, wr.inputs["Detail"].default_value = 3.5, 12.0
    link(nt, tc.outputs["Object"], wr.inputs["Vector"])
    quilt = nt.nodes.new("ShaderNodeTexBrick")
    quilt.inputs["Scale"].default_value = 2.2
    quilt.inputs["Mortar Size"].default_value = 0.012
    link(nt, tc.outputs["UV"], quilt.inputs["Vector"])
    h = nt.nodes.new("ShaderNodeMath")
    h.operation = "ADD"
    link(nt, wr.outputs["Fac"], h.inputs[0])
    link(nt, quilt.outputs["Fac"], h.inputs[1])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.02
    link(nt, h.outputs[0], bump.inputs["Height"])
    link(nt, bump.outputs["Normal"], p.inputs["Normal"])
    col = base + (1,)
    if stripes:
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        link(nt, tc.outputs["Object"], sep.inputs["Vector"])
        wave = nt.nodes.new("ShaderNodeMath")
        wave.operation = "PINGPONG"
        wave.inputs[1].default_value = 1.6
        link(nt, sep.outputs["Z"], wave.inputs[0])
        band = nt.nodes.new("ShaderNodeMapRange")
        band.inputs["From Min"].default_value, band.inputs["From Max"].default_value = 1.38, 1.42
        link(nt, wave.outputs[0], band.inputs["Value"])
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs[6].default_value = col
        mix.inputs[7].default_value = (0.6, 0.03, 0.03, 1)
        link(nt, band.outputs["Result"], mix.inputs[0])
        colour = mix.outputs[2]
    else:
        rgb = nt.nodes.new("ShaderNodeRGB")
        rgb.outputs[0].default_value = col
        colour = rgb.outputs[0]
    link(nt, weathered(nt, panel_tint(nt, colour, tc), tc), p.inputs["Base Color"])
    return m


def metal_material(name, base=(0.62, 0.63, 0.66), rough=0.32):
    m, nt = B.node_mat(name)
    p = nt.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = base + (1,)
    p.inputs["Metallic"].default_value = 1.0
    p.inputs["Roughness"].default_value = rough
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 30.0
    r = nt.nodes.new("ShaderNodeMapRange")
    r.inputs["To Min"].default_value, r.inputs["To Max"].default_value = rough * 0.7, rough * 1.4
    link(nt, n.outputs["Fac"], r.inputs["Value"])
    link(nt, r.outputs["Result"], p.inputs["Roughness"])
    tc = nt.nodes.new("ShaderNodeTexCoord")
    link(nt, weathered(nt, base, tc, scale=2.5, amount=0.35, grime=(0.28, 0.26, 0.22)), p.inputs["Base Color"])
    return m


def solar_material():
    """solar cells: deep blue-black glass in a fine grid with silver bus lines, a coated sheen that catches the sun"""
    m, nt = B.node_mat("SolarCells")
    p = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    br = nt.nodes.new("ShaderNodeTexBrick")
    br.offset = 0.0
    br.inputs["Scale"].default_value = 9.0
    br.inputs["Mortar Size"].default_value = 0.03
    br.inputs["Color1"].default_value = (0.012, 0.018, 0.045, 1)
    br.inputs["Color2"].default_value = (0.02, 0.026, 0.06, 1)
    br.inputs["Mortar"].default_value = (0.55, 0.55, 0.58, 1)
    br.inputs["Row Height"].default_value = 0.5
    br.inputs["Brick Width"].default_value = 0.5
    link(nt, tc.outputs["UV"], br.inputs["Vector"])
    link(nt, br.outputs["Color"], p.inputs["Base Color"])
    r = nt.nodes.new("ShaderNodeMapRange")
    r.inputs["To Min"].default_value, r.inputs["To Max"].default_value = 0.16, 0.45
    link(nt, br.outputs["Fac"], r.inputs["Value"])
    link(nt, r.outputs["Result"], p.inputs["Roughness"])
    p.inputs["Metallic"].default_value = 0.35
    p.inputs["Coat Weight"].default_value = 0.6
    p.inputs["Coat Roughness"].default_value = 0.05
    return m


def light_material(name, colour):
    m, nt = B.node_mat(name)
    p = nt.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = colour + (1,)
    p.inputs["Emission Color"].default_value = colour + (1,)
    return m, p


# ------------------------------------------------------------------ parts
def parented(o, root):
    o.parent = root
    return o


def module(root, loc, length, radius, mat, axis="X"):
    rot = {"X": (0, math.radians(90), 0), "Y": (math.radians(90), 0, 0), "Z": (0, 0, 0)}[axis]
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=radius, depth=length, location=loc, rotation=rot)
    o = bpy.context.object
    bpy.ops.object.shade_smooth()
    bev = o.modifiers.new("bevel", "BEVEL")
    bev.width, bev.segments = radius * 0.18, 4
    o.data.materials.append(mat)
    for sgn in (-1, 1):                                       # end rings (berthing mechanisms)
        off = Vector((0, 0, sgn * length / 2))
        off.rotate(o.rotation_euler)
        bpy.ops.mesh.primitive_torus_add(major_radius=radius * 0.72, minor_radius=radius * 0.07, location=Vector(loc) + off,
                                         rotation=rot)
        r = bpy.context.object
        r.data.materials.append(bpy.data.materials["Aluminium"])
        parented(r, root)
    return parented(o, root)


def truss(root, length, width):
    """a lattice beam: a segmented box mesh, triangulated (diagonals) and turned into struts by Wireframe"""
    import bmesh
    n = max(2, int(length / width))
    bm = bmesh.new()
    rings = []
    for i in range(n + 1):
        x = -length / 2 + length * i / n
        rings.append([bm.verts.new((x, y * width / 2, z * width / 2)) for y, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    for a, b in zip(rings, rings[1:]):
        for k in range(4):
            bm.faces.new((a[k], a[(k + 1) % 4], b[(k + 1) % 4], b[k]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    me = bpy.data.meshes.new("Truss")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new("Truss", me)
    bpy.context.scene.collection.objects.link(o)
    o.modifiers.new("tri", "TRIANGULATE")
    wf = o.modifiers.new("struts", "WIREFRAME")
    wf.thickness = width * 0.06
    wf.use_even_offset = True
    o.data.materials.append(bpy.data.materials["Aluminium"])
    return parented(o, root)


def solar_wing(root, x, side, length=14.0, width=3.4, phase=0.0):
    """one wing: a mast and a thin cell blanket, swaying a little (one gentle cycle per loop)"""
    pivot = bpy.data.objects.new(f"WingPivot{x:+.0f}{side:+d}", None)
    bpy.context.scene.collection.objects.link(pivot)
    pivot.location = (x, 0, 0)
    parented(pivot, root)
    B.theta_driver(pivot, "rotation_euler", f"0.06*sin(t*{SPEED}+{phase})", 0)
    half = width / 2 - 0.12
    for dx in (-1, 1):                                        # two blankets either side of the mast
        bpy.ops.mesh.primitive_plane_add(size=1, location=(dx * (half / 2 + 0.12), 0, side * (length / 2 + 1.2)))
        w = bpy.context.object                                # plane in XZ: width along the truss, length outwards
        w.scale = (half, length, 1)
        w.rotation_euler = (math.radians(90), 0, 0)
        bpy.ops.object.transform_apply(scale=True, rotation=True)
        sol = w.modifiers.new("thick", "SOLIDIFY")
        sol.thickness = 0.04
        w.data.materials.append(bpy.data.materials["SolarCells"])
        w.parent = pivot
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.09, depth=length + 1.4,
                                        location=(0, 0, side * (length / 2 + 1.0)))
    mast = bpy.context.object
    mast.data.materials.append(bpy.data.materials["Aluminium"])
    mast.parent = pivot
    for z, size in ((side * 1.0, (width + 0.2, 0.5, 0.45)), (side * (length + 1.55), (width + 0.1, 0.3, 0.25))):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, z))      # stowage box at the base, tension bar at the tip
        b = bpy.context.object
        b.scale = size
        b.data.materials.append(bpy.data.materials["BlanketGrey"])
        b.parent = pivot
    return pivot


def radiator(root, loc, size=(2.6, 7.0), panels=6):
    """a deployed radiator: a row of white panels hinged on a centre beam (straight down, below the truss)"""
    gap = 0.12
    ph = (size[1] - gap * (panels - 1)) / panels
    for i in range(panels):
        z = loc[2] - size[1] / 2 + ph / 2 + i * (ph + gap)
        bpy.ops.mesh.primitive_cube_add(size=1, location=(loc[0], loc[1], z))
        r = bpy.context.object
        r.scale = (size[0], 0.06, ph)                        # faces the sun (and the camera), so it reads white
        r.data.materials.append(bpy.data.materials["Radiator"])
        parented(r, root)
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.07, depth=size[1] + 0.4, location=loc)
    beam = bpy.context.object
    beam.data.materials.append(bpy.data.materials["Aluminium"])
    return parented(beam, root)


# ------------------------------------------------------------------ detail
def box(root, loc, size, mat, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.object
    o.scale = size
    bev = o.modifiers.new("bevel", "BEVEL")
    bev.width, bev.segments = min(size) * 0.12, 2
    o.data.materials.append(mat)
    return parented(o, root)


def rod(root, a, b, r, mat, verts=12):
    """a cylinder from point a to point b"""
    a, b = Vector(a), Vector(b)
    d = b - a
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=d.length, location=(a + b) / 2)
    o = bpy.context.object
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = d.to_track_quat("Z", "Y")
    o.data.materials.append(mat)
    return parented(o, root)


def handrails(root, centre, length, radius, axis_vec, angles, mat):
    """thin rails along a module's skin on short stand-offs"""
    ax = Vector(axis_vec).normalized()
    side = ax.orthogonal().normalized()
    for ang in angles:
        q = side.copy()
        q.rotate(__import__("mathutils").Quaternion(ax, math.radians(ang)))
        off = q * (radius + 0.12)
        a = Vector(centre) + off - ax * (length * 0.42)
        b = Vector(centre) + off + ax * (length * 0.42)
        rod(root, a, b, 0.025, mat, verts=6)


def dish(root, loc, radius=1.2, depth=0.35, aim=(0.4, -0.5, 1.0)):
    """a parabolic antenna on a short mast"""
    import bmesh
    bm = bmesh.new()
    rings, seg = 8, 32
    centre = bm.verts.new((0, 0, 0))
    prev = None
    for i in range(1, rings + 1):
        r = radius * i / rings
        ring = [bm.verts.new((r * math.cos(2 * math.pi * k / seg), r * math.sin(2 * math.pi * k / seg),
                              depth * (r / radius) ** 2)) for k in range(seg)]
        for k in range(seg):
            if prev is None:
                bm.faces.new((centre, ring[k], ring[(k + 1) % seg]))
            else:
                bm.faces.new((prev[k], ring[k], ring[(k + 1) % seg], prev[(k + 1) % seg]))
        prev = ring
    me = bpy.data.meshes.new("Dish")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new("Dish", me)
    bpy.context.scene.collection.objects.link(o)
    o.location = Vector(loc) + Vector((0, 0, 1.4))
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = Vector(aim).normalized().to_track_quat("Z", "Y")
    o.modifiers.new("thick", "SOLIDIFY").thickness = 0.04
    for p in o.data.polygons:
        p.use_smooth = True
    o.data.materials.append(bpy.data.materials["Radiator"])
    parented(o, root)
    rod(root, loc, Vector(loc) + Vector((0, 0, 1.4)), 0.08, bpy.data.materials["Aluminium"])
    rod(root, o.location, o.location + Vector(aim).normalized() * depth * 1.6, 0.03, bpy.data.materials["Aluminium"], 6)


def cupola(root, loc):
    """a seven-window observation dome pointing down (towards the camera, which looks up at the station)"""
    glass, nt = B.node_mat("Window")
    p = nt.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.01, 0.012, 0.02, 1)
    p.inputs["Roughness"].default_value = 0.03
    p.inputs["Coat Weight"].default_value = 1.0
    frame = bpy.data.materials["Aluminium"]
    bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=1.0, depth=0.7, location=loc)
    body = bpy.context.object
    body.data.materials.append(frame)
    body.data.materials.append(glass)
    for poly in body.data.polygons:                           # side faces glass, frame left at the edges by an inset
        poly.material_index = 1 if abs(poly.normal.z) < 0.5 else 0
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.55, depth=0.08, location=Vector(loc) + Vector((0, 0, -0.39)))
    top = bpy.context.object
    top.data.materials.append(glass)
    parented(top, root)
    return parented(body, root)


def robot_arm(root, base, reach=7.0):
    """a two-boom arm on the truss: shoulder yaw and elbow bend sway slowly (whole cycles per loop)"""
    white = bpy.data.materials["BlanketPlain"]
    al = bpy.data.materials["Aluminium"]

    def joint(name, parent, loc):
        e = bpy.data.objects.new(name, None)
        bpy.context.scene.collection.objects.link(e)
        e.parent = parent
        e.location = loc
        return e
    yaw = joint("ArmBase", root, base)
    B.theta_driver(yaw, "rotation_euler", f"0.15+0.3*sin(t*{SPEED})", 2)
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.32, depth=0.6, location=(0, 0, 0.3))
    o = bpy.context.object; o.data.materials.append(al); o.parent = yaw
    sh = joint("ArmShoulder", yaw, (0, 0, 0.7))
    B.theta_driver(sh, "rotation_euler", f"1.05+0.12*sin(t*{SPEED}+1.2)", 1)
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.2, depth=reach, location=(0, 0, reach / 2))
    o = bpy.context.object; o.data.materials.append(white); o.parent = sh
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.34, location=(0, 0, 0))
    o = bpy.context.object; o.data.materials.append(al); o.parent = sh
    el = joint("ArmElbow", sh, (0, 0, reach))
    B.theta_driver(el, "rotation_euler", f"-2.2+0.18*sin(t*{SPEED}+2.4)", 1)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.3, location=(0, 0, 0))
    o = bpy.context.object; o.data.materials.append(al); o.parent = el
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.18, depth=reach * 0.9, location=(0, 0, reach * 0.45))
    o = bpy.context.object; o.data.materials.append(white); o.parent = el
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.26, depth=0.7, location=(0, 0, reach * 0.9 + 0.3))
    o = bpy.context.object; o.data.materials.append(al); o.parent = el
    return yaw


def capsule(root, port, direction=(0, -1, 0)):
    """a generic crew ferry docked at a port: orbital sphere, bell-shaped re-entry module, service module, two wings"""
    d = Vector(direction).normalized()
    hull, nt = B.node_mat("CapsuleHull")                     # smooth olive-grey paint (quilting twists on the curves)
    hp = nt.nodes["Principled BSDF"]
    hp.inputs["Base Color"].default_value = (0.30, 0.34, 0.27, 1)
    hp.inputs["Roughness"].default_value = 0.55
    al = bpy.data.materials["Aluminium"]
    port = Vector(port)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1.05, location=port + d * 1.1)
    o = bpy.context.object; bpy.ops.object.shade_auto_smooth(angle=math.radians(35)); o.data.materials.append(hull); parented(o, root)
    q = d.to_track_quat("Z", "Y")
    bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=0.75, radius2=1.25, depth=1.7, location=port + d * 2.85)
    o = bpy.context.object; o.rotation_mode = "QUATERNION"; o.rotation_quaternion = q
    bpy.ops.object.shade_auto_smooth(angle=math.radians(35)); o.data.materials.append(hull); parented(o, root)
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=1.25, depth=2.3, location=port + d * 4.85)
    o = bpy.context.object; o.rotation_mode = "QUATERNION"; o.rotation_quaternion = q
    bpy.ops.object.shade_auto_smooth(angle=math.radians(35)); o.data.materials.append(hull); parented(o, root)
    bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.6, radius2=0.35, depth=0.5, location=port + d * 6.2)
    o = bpy.context.object; o.rotation_mode = "QUATERNION"; o.rotation_quaternion = q   # engine bell
    o.data.materials.append(al); parented(o, root)
    side = d.cross(Vector((0, 0, 1))).normalized()
    for sgn in (-1, 1):
        c = port + d * 4.85 + side * sgn * (1.25 + 2.0)
        bpy.ops.mesh.primitive_cube_add(size=1, location=c)
        w = bpy.context.object
        w.rotation_mode = "QUATERNION"; w.rotation_quaternion = side.to_track_quat("X", "Z")
        w.scale = (3.6, 1.3, 0.03)
        w.data.materials.append(bpy.data.materials["SolarCells"]); parented(w, root)
    rod(root, port, port + d * 0.2, 0.7, al, 24)


def window_material():
    """a lived-in station: warm cabin light behind small square windows"""
    m, p = light_material("CabinWindow", (1.0, 0.78, 0.48))
    p.inputs["Emission Strength"].default_value = 9.0
    p.inputs["Roughness"].default_value = 0.08
    return m


def windows(root, centre, length, radius, axis, towards, count, mat, size=0.34):
    """`count` small lit windows along a module, on the side facing `towards` (a direction in station space)"""
    ax = Vector(axis).normalized()
    side = (Vector(towards) - Vector(towards).dot(ax) * ax).normalized()
    for i in range(count):
        t = (i + 0.5) / count - 0.5
        loc = Vector(centre) + ax * (t * length * 0.7) + side * (radius + 0.015)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
        o = bpy.context.object
        o.scale = (size, size, 0.03)
        o.rotation_euler = side.to_track_quat("Z", "Y").to_euler()
        o.data.materials.append(mat)
        o.visible_shadow = False
        parented(o, root)


def marker_light(root, loc, colour, strength=40.0):
    """a small steady work light"""
    mat, p = light_material(f"Marker{len(bpy.data.materials)}", colour)
    p.inputs["Emission Strength"].default_value = strength
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.07, location=loc)
    o = bpy.context.object
    o.data.materials.append(mat)
    o.visible_shadow = False
    return parented(o, root)


def nav_light(root, loc, colour, blinks, phase):
    """a small lamp that flashes `blinks` times per loop"""
    mat, p = light_material(f"Nav{len(bpy.data.materials)}", colour)
    B.theta_driver(p.inputs["Emission Strength"], "default_value", f"max(0, sin(t*{blinks * SPEED}+{phase})-0.92)*600")
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.12, location=loc)
    o = bpy.context.object
    o.data.materials.append(mat)
    return parented(o, root)


def build():
    metal_material("Aluminium")
    metal_material("Radiator", (0.9, 0.9, 0.9), 0.45)
    solar_material()
    white = blanket_material("BlanketWhite")
    plain = blanket_material("BlanketPlain", stripes=False)
    grey = blanket_material("BlanketGrey", (0.45, 0.46, 0.48), stripes=False)
    root = bpy.data.objects.new("Station", None)
    bpy.context.scene.collection.objects.link(root)
    root.location, root.rotation_euler, root.scale = ROOT_LOC, ROOT_ROT, (SCALE,) * 3
    B.theta_driver(root, "rotation_euler", f"{ROOT_ROT[2]}+0.035*sin(t*{SPEED})", 2)          # slow drift, one cycle
    # the main truss across, modules hanging below its centre, a node with a docking ring
    truss(root, 44.0, 1.3)
    module(root, (0, 0, -2.6), 9.0, 1.9, white, axis="Y")
    module(root, (0, 6.2, -2.6), 7.0, 1.9, plain, axis="Y")
    module(root, (0, -6.0, -2.6), 6.0, 2.0, grey, axis="Y")
    module(root, (4.4, 0, -2.6), 6.5, 1.7, white, axis="X")
    module(root, (-4.4, 0, -2.6), 6.5, 1.7, white, axis="X")
    bpy.ops.mesh.primitive_torus_add(major_radius=1.1, minor_radius=0.16, location=(0, 10.0, -2.6),
                                     rotation=(math.radians(90), 0, 0))
    dock = parented(bpy.context.object, root)
    dock.data.materials.append(bpy.data.materials["Aluminium"])
    # four pairs of solar wings near the truss ends
    for i, x in enumerate((-19.5, -15.0, 15.0, 19.5)):
        for side in (-1, 1):
            solar_wing(root, x, side, phase=i * 0.7 + side * 0.3)
    radiator(root, (-8.0, 0, -4.4))
    radiator(root, (8.0, 0, -4.4))
    # --- detail
    for x in (-12.0, 12.0):                                       # rotary joints where the outer truss turns
        rod(root, (x - 0.6, 0, 0), (x + 0.6, 0, 0), 0.95, bpy.data.materials["Aluminium"], 32)
    for x, w in ((-9.6, 1.4), (-6.2, 1.0), (-2.4, 1.2), (2.6, 0.9), (6.0, 1.3), (9.8, 1.1)):
        box(root, (x, 0, -0.95), (w, 0.9, 0.55), grey if x < 0 else plain)          # equipment slung under the truss
    box(root, (3.8, 0.85, 0.2), (1.6, 0.4, 0.6), grey)
    al = bpy.data.materials["Aluminium"]
    handrails(root, (0, 0, -2.6), 9.0, 1.9, (0, 1, 0), (200, 250, 290, 340), al)
    handrails(root, (0, 6.2, -2.6), 7.0, 1.9, (0, 1, 0), (210, 260, 300), al)
    handrails(root, (4.4, 0, -2.6), 6.5, 1.7, (1, 0, 0), (60, 120, 200), al)
    handrails(root, (-4.4, 0, -2.6), 6.5, 1.7, (1, 0, 0), (60, 120, 200), al)
    for loc, size in (((1.2, 3.0, -4.55), (0.9, 1.1, 0.35)), ((-1.0, 6.8, -4.55), (0.7, 0.9, 0.3)),
                      ((5.6, 0.0, -4.3), (1.0, 0.8, 0.3)), ((-0.9, -6.4, -0.55), (1.0, 0.8, 0.35))):
        box(root, loc, size, grey)                                # experiment racks and boxes on the hull
    cupola(root, (0, 1.4, -4.85))
    dish(root, (-3.6, 0.2, 0.65))
    rod(root, (1.6, 0, 0.65), (1.6, 0, 4.2), 0.03, al, 6)        # whip antennas
    rod(root, (-0.8, 0.3, 0.65), (-0.8, 0.3, 2.9), 0.03, al, 6)
    robot_arm(root, (6.5, 0, 0.65))
    bpy.ops.mesh.primitive_torus_add(major_radius=1.1, minor_radius=0.16, location=(0, -9.05, -2.6),
                                     rotation=(math.radians(90), 0, 0))
    parented(bpy.context.object, root).data.materials.append(al)
    capsule(root, (0, -9.1, -2.6))
    # lived in (16 Dec 2026): lit windows on the side facing the camera, small steady work lights along the truss
    bpy.context.view_layer.update()
    cam = bpy.context.scene.camera
    to_cam = root.matrix_world.inverted() @ (cam.matrix_world.translation if cam else Vector((0, 0, 0)))
    win = window_material()
    for centre, length, radius, axis, count in (((0, 0, -2.6), 9.0, 1.9, (0, 1, 0), 4),
                                                ((0, 6.2, -2.6), 7.0, 1.9, (0, 1, 0), 3),
                                                ((0, -6.0, -2.6), 6.0, 2.0, (0, 1, 0), 2),
                                                ((4.4, 0, -2.6), 6.5, 1.7, (1, 0, 0), 2),
                                                ((-4.4, 0, -2.6), 6.5, 1.7, (1, 0, 0), 2)):
        windows(root, centre, length, radius, axis, to_cam - Vector(centre), count, win)
    for x in (-16.5, -10.5, -4.0, 4.0, 10.5, 16.5):
        marker_light(root, (x, -0.75, 0.75), (1.0, 0.86, 0.6))
    for loc in ((0, 9.6, -1.1), (2.2, -4.8, -1.0), (-2.2, 4.2, -1.0)):
        marker_light(root, loc, (1.0, 0.95, 0.9), 25.0)
    nav_light(root, (22.2, 0, 0), (1.0, 0.12, 0.08), 20, 0.0)          # red, port
    nav_light(root, (-22.2, 0, 0), (0.15, 1.0, 0.3), 20, 3.14)         # green, starboard
    nav_light(root, (0, 10.6, -2.6), (1.0, 1.0, 1.0), 30, 1.5)         # white strobe on the docking port
    return root
