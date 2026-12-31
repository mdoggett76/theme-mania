"""Frontier's drifting debris: bolts, struts, panels, foil scraps and small rocks crossing the view at different
depths and speeds, tumbling.

Each piece crosses k whole times per loop (bltools.loop) and tumbles a whole number of turns, so the loop is seamless.
The crossing wraps off-screen; the piece is shrunk to nothing right at the wrap so motion blur can't smear it
across the frame (the frames either side of a jump would otherwise be joined by a streak).
"""
import math
import random

import bpy

import bltools as B

R = random.Random(19)
HALF_FOV = math.tan(math.radians(27.2))    # 35 mm lens: visible half-width = distance * this
COUNT = 28


SPEED = max(1, round(B.N / 1200))     # loop multiples of 40 s: motions repeat SPEED times so they keep their pace


def mats():
    al = bpy.data.materials.get("Aluminium")
    if al is None:                                           # station not built (test switch): a plain metal
        al, nt = B.node_mat("Aluminium")
        p = nt.nodes["Principled BSDF"]
        p.inputs["Metallic"].default_value, p.inputs["Roughness"].default_value = 1.0, 0.32
    worn, nt = B.node_mat("DebrisMetal")                     # scuffed, so it catches the sun instead of mirroring black space
    p = nt.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.62, 0.62, 0.64, 1)
    p.inputs["Metallic"].default_value, p.inputs["Roughness"].default_value = 1.0, 0.55
    foil, nt = B.node_mat("FoilGold")
    p = nt.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.95, 0.66, 0.26, 1)
    p.inputs["Metallic"].default_value, p.inputs["Roughness"].default_value = 1.0, 0.22
    rock, nt = B.node_mat("Rock")
    p = nt.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.09, 0.085, 0.08, 1)
    p.inputs["Roughness"].default_value = 0.92
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value, n.inputs["Detail"].default_value = 9.0, 12.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.6
    nt.links.new(n.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    white = bpy.data.materials.get("BlanketPlain") or al
    return dict(al=worn, foil=foil, rock=rock, white=white)


def shape(kind, M):
    if kind == "bolt":
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.05, depth=0.42)
        o = bpy.context.object
        bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.1, depth=0.08, location=(0, 0, 0.23))
        head = bpy.context.object
        head.parent = o
        head.data.materials.append(M["al"])
        o.data.materials.append(M["al"])
    elif kind == "strut":
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.06, depth=R.uniform(0.6, 1.2))
        o = bpy.context.object
        o.data.materials.append(M["al"])
    elif kind == "panel":
        bpy.ops.mesh.primitive_cube_add(size=1)
        o = bpy.context.object
        o.scale = (R.uniform(0.8, 1.8), 0.05, R.uniform(0.5, 1.2))
        bpy.ops.object.transform_apply(scale=True)
        bev = o.modifiers.new("bevel", "BEVEL")
        bev.width, bev.segments = 0.02, 2
        o.data.materials.append(M["white"] if R.random() < 0.5 else M["al"])
    elif kind == "foil":
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=24, y_subdivisions=24, size=R.uniform(0.6, 1.3))
        o = bpy.context.object
        tex = bpy.data.textures.new(f"crumple{len(bpy.data.textures)}", "CLOUDS")
        tex.noise_scale = 0.18
        d = o.modifiers.new("crumple", "DISPLACE")
        d.texture, d.strength = tex, 0.22
        o.modifiers.new("thick", "SOLIDIFY").thickness = 0.01
        o.data.materials.append(M["foil"])
    else:                                                    # rock
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4, radius=1.0)
        o = bpy.context.object
        tex = bpy.data.textures.new(f"rock{len(bpy.data.textures)}", "CLOUDS")
        tex.noise_scale = 0.6
        d = o.modifiers.new("lumps", "DISPLACE")
        d.texture, d.strength = tex, 0.45
        o.scale = (R.uniform(0.7, 1.2), R.uniform(0.6, 1.0), R.uniform(0.5, 0.9))
        o.data.materials.append(M["rock"])
    bpy.ops.object.shade_smooth()
    return o


def build():
    M = mats()
    root = bpy.data.objects.new("Debris", None)
    bpy.context.scene.collection.objects.link(root)
    kinds = ["bolt"] * 7 + ["strut"] * 4 + ["panel"] * 8 + ["foil"] * 7 + ["rock"] * 2    # mostly man-made junk
    R.shuffle(kinds)
    for i, kind in enumerate(kinds[:COUNT]):
        near = kind in ("bolt", "strut")
        y = R.uniform(9, 40) if near else R.uniform(30, 260)
        size = {"bolt": 1.0, "strut": 1.0, "panel": 1.0, "foil": 1.0, "rock": R.uniform(0.3, 0.8)}[kind]
        size *= 1 + y / 120                                    # far pieces a little bigger so they still read
        o = shape(kind, M)
        o.name = f"Debris{i:02d}_{kind}"
        o.parent = root
        k = (1 if y > 60 else R.choice((1, 2))) * SPEED        # crossings per loop: nearer pieces are quicker
        phase = R.random()
        direction = R.choice((-1, 1))
        span = y * HALF_FOV * 1.5                              # starts and ends off-screen
        z0 = R.uniform(0.12 if near else -0.45, 0.5) * y * 0.56   # height in view (16:9); big near pieces stay
                                                               # above the Earth so they never slash across it
        slope = R.uniform(-0.15, 0.15)
        f = B.loop(k, phase)
        B.theta_driver(o, "location", f"{direction}*({-span} + {2 * span}*{f})", 0)
        o.location[1] = y
        B.theta_driver(o, "location", f"{z0} + {slope * span}*({f}-0.5)", 2)
        for axis in range(3):                                  # tumble: whole turns per loop
            turns = R.choice((0, 1, 1, 2, 3)) * R.choice((-1, 1)) * SPEED
            B.theta_driver(o, "rotation_euler", f"{R.uniform(0, 6.28)} + t*{turns}", axis)
        shrink = f"{size}*min(1, min({f}, 1-{f})*40)"          # zero at the wrap, full 2.5% later
        for axis in range(3):
            B.theta_driver(o, "scale", shrink, axis)
    return root
