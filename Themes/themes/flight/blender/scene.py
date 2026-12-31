"""Flight backdrop in Blender: flying through clouds. A clear high sky, a low warm sun off to the left, a sea of clouds
below to the horizon, and towering cumulus and wisps that the camera flies between and through.

    python engine/blender/run.py flight build [--res 1280x720]     build + save the scene
    python engine/blender/run.py flight still 0 out.png            one frame;  ... check / anim / encode

Everything is made in code: Blender's physical sky, one sun lamp and one big cloud volume (Principled Volume whose
density is noise).

Seamless loop (N frames): the camera stays near the origin and the cloud field streams past it. The field repeats
along the flight direction every TILE metres (the noise is sampled on a circle in 4D: y -> (R cos, R sin) with
R = TILE / 2pi, so distances along y are kept), and it moves exactly one tile per loop. The bank, drift and bob are
whole-number sine cycles.

The gap in the clouds (27 Dec 2026): one tile of the cloud volume has a ragged hole in the deck, with the ground
far below it. It starts well ahead, passes under the camera and is out of sight behind by the end of the loop. A
gap in every tile would always be in view, so only one tile has it, which means frame 0 (gap ahead) is not the same
as frame N (gap behind). The first FADE frames are therefore also rendered without the gap (FL_GAP=0, see
preroll.py) and upscale.py fades from those into the frames with the gap: the gap seems to open far ahead.

Test switches (environment):  FL_SAMPLES=64  FL_DENSITY=1.0  FL_STEP=1.0 (volume step rate)  FL_GAP=0 (no gap)
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [HERE, os.path.join(LIB, "engine", "blender")]

import bpy  # noqa: E402
import numpy as np  # noqa: E402

import bltools as B  # noqa: E402
from gnkit import S  # noqa: E402

N = B.N
TAU = 2 * math.pi
TILE = 4000.0                 # metres of cloud field per loop: 100 m/s at 40 s
R = TILE / TAU
CAM_Z = 1350.0
SUN_EL, SUN_AZ = 20.0, 200.0  # degrees; azimuth from +x (the camera looks along +y): low, from the left
DENSITY = float(os.environ.get("FL_DENSITY", "1.0"))


VOX = float(os.environ.get("FL_VOX", "12.5"))   # voxel size, metres (must divide TILE and WIDE exactly, or the copies drift)
WIDE = 9000.0                 # the field also repeats sideways every WIDE metres (copies left and right)
HIGH = 2400.0
TILES_X, TILES_Y = 7, 14      # the cloud volume: tiles across, tiles deep (2 behind the camera)
HAZE_DIST = float(os.environ.get("FL_HAZE_KM", "14")) * 1000.0   # haze: light fades by 1/e every HAZE_DIST m
HAZE_TOP = 2700.0              # the haze fills the air up to here (above the highest cloud)
HAZE_RGB = (0.75, 0.83, 0.95, 1)
HAZE_GLOW = float(os.environ.get("FL_HAZE_GLOW", "1.5"))
HAZE_SPLIT = float(os.environ.get("FL_HAZE_SPLIT", "1500"))    # where the pale haze ends and the blue haze begins
HAZE_HIGH_RGB = (0.10, 0.27, 0.80, 1)
HAZE_HIGH_GLOW = float(os.environ.get("FL_HAZE_HIGH", "1.0"))
VIEW = 200000.0               # camera clip: far enough to see everything (the haze hides the far end)
GAP = os.environ.get("FL_GAP", "1") != "0"
GAP_COL, GAP_ROW = TILES_X // 2, 3            # the tile with the gap: under the flight path, the 2nd tile ahead
GAP_Y = 350.0                 # its centre, metres into that tile: 4.35 km ahead at frame 0, 0.35 km (below the view) at frame N
GAP_RX, GAP_RY = 1700.0, 1050.0   # half-width across and half-length along the flight path (ragged edge)
GROUND_Z = -1500.0            # the land seen through the gap
VDB = os.path.join(LIB, "build", "flight", "blender",       # bump the name when the field changes
                   f"clouds_{VOX:g}m_v14{'_gap3' if GAP else ''}.vdb")


def periodic_noise(rng, X, Y, Z, cell, per_x, per_y, cells_z):
    """smooth value noise at (X, Y, Z) with lattice size `cell`, repeating every per_x and per_y"""
    nx, ny = int(round(per_x / cell)), int(round(per_y / cell))
    lat = rng.random((nx, ny, cells_z + 2)).astype(np.float32)
    xs, ys, zs = X / cell, Y / cell, Z / cell
    xi, yi, zi = np.floor(xs).astype(np.int64), np.floor(ys).astype(np.int64), np.floor(zs).astype(np.int64)
    fx, fy, fz = xs - xi, ys - yi, zs - zi
    fx, fy, fz = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy), fz * fz * (3 - 2 * fz)
    out = 0.0
    for dx in (0, 1):
        wx = fx if dx else 1 - fx
        for dy in (0, 1):
            wy = fy if dy else 1 - fy
            for dz in (0, 1):
                wz = fz if dz else 1 - fz
                out = out + lat[(xi + dx) % nx, (yi + dy) % ny, np.clip(zi + dz, 0, cells_z + 1)] * wx * wy * wz
    return out


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def gap_mask(nx, ny):
    """what is kept of the clouds round the gap, on two tiles in a row along y (the GAP_ROW tile and the one before
    it, as the hole reaches a little over the tile's near edge): 0 inside the hole, 1 away from it"""
    xs = (np.arange(nx) + 0.5) * VOX
    ys = (np.arange(2 * ny) + 0.5) * VOX
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    Z = np.zeros_like(X)
    n1 = periodic_noise(np.random.default_rng(71), X, Y, Z, 500.0, WIDE, 2 * TILE, 1)
    n2 = periodic_noise(np.random.default_rng(72), X, Y, Z, 250.0, WIDE, 2 * TILE, 1)
    n3 = periodic_noise(np.random.default_rng(73), X, Y, Z, 125.0, WIDE, 2 * TILE, 1)
    d = np.sqrt(((X - WIDE / 2) / GAP_RX) ** 2 + ((Y - TILE - GAP_Y) / GAP_RY) ** 2)
    d = d + 0.55 * (n1 - 0.5) + 0.30 * (n2 - 0.5) + 0.15 * (n3 - 0.5)
    return smoothstep(0.80, 1.05, d).astype(np.float32)


def cumulus_list():
    """the cumulus of one tile, each a cluster of bulges: [(x, y, z, horizontal radius, vertical radius, base)].
    Most are fair-weather cumulus, wider than tall; a few are towers built up of bulges stacked and narrowing.
    Clouds near the flight path stay well below the camera; the towers stand off to the sides."""
    rng = np.random.default_rng(11)
    clouds, centres = [], []
    tries = 0
    while len(clouds) < 46 and tries < 5000:
        tries += 1
        x, y = rng.uniform(0, WIDE), rng.uniform(0, TILE)
        side = abs(x - WIDE / 2)
        tower = rng.random() < 0.3 and side > 700.0
        r = rng.uniform(420.0, 800.0) if tower else rng.uniform(150.0, 450.0)
        if any(((x - a + WIDE / 2) % WIDE - WIDE / 2) ** 2 + ((y - b + TILE / 2) % TILE - TILE / 2) ** 2 <
               (1.15 * (r + c)) ** 2 for a, b, c in centres):
            continue
        base = rng.uniform(440.0, 520.0)
        height = rng.uniform(900.0, 1700.0) if tower else r * rng.uniform(0.45, 0.9)
        if side < r + 400.0:                                   # under the flight path: keep it low
            height = min(height, CAM_Z - 450.0 - base)
        blobs = []
        nb = int(rng.integers(5, 9)) if not tower else int(rng.integers(14, 22))
        for b in range(nb):
            u = b / max(nb - 1, 1)
            if tower:                                          # stacked, narrowing, leaning a little downwind
                rr = r * (1.0 - 0.5 * u) * rng.uniform(0.7, 1.0)
                cz = base + u * (height - rr * 0.6) + rr * 0.35
                ox, oy = rng.normal(0, r * 0.25) + u * 80.0, rng.normal(0, r * 0.25)
            else:                                              # spread out, the middle highest
                ang, dist = rng.uniform(0, TAU), r * np.sqrt(rng.random()) * 0.7
                ox, oy = dist * np.cos(ang), dist * np.sin(ang)
                rr = r * rng.uniform(0.4, 0.7) * (1.0 - 0.4 * dist / r)
                cz = base + height * (0.35 + 0.5 * (1 - dist / (0.7 * r))) * rng.uniform(0.6, 1.0)
            blobs.append((x + ox, y + oy, cz, rr, rr * rng.uniform(0.75, 1.0), base))
        clouds.append(blobs)
        centres.append((x, y, r))
    print(f"{len(clouds)} clouds, {sum(len(c) for c in clouds)} bulges")
    return [b for c in clouds for b in c]


def make_vdb(path):
    """the cloud density of one tile (WIDE x TILE x HIGH), periodic in x and y, written as an OpenVDB grid:
    a deck of cloud far below, and cumulus made of bulges with flat bases, eroded by billowy noise"""
    import openvdb
    nx, ny, nz = int(WIDE / VOX), int(TILE / VOX), int(HIGH / VOX)
    print(f"cloud grid {nx} x {ny} x {nz} ({nx * ny * nz / 1e6:.0f}M voxels at {VOX} m)")
    dens = np.zeros((nx, ny, nz), np.float32)
    xs = (np.arange(nx) + 0.5) * VOX
    ys = (np.arange(ny) + 0.5) * VOX
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    octs = [1000.0, 500.0, 250.0, 125.0, 62.5, 31.25]
    blobs = cumulus_list()
    for k in range(nz):
        z = (k + 0.5) * VOX
        Z = np.full_like(X, z)
        n = [periodic_noise(np.random.default_rng(100 + i), X, Y, Z, cell, WIDE, TILE, int(HIGH / cell) + 1)
             for i, cell in enumerate(octs)]
        big, mid = n[0], 0.5 * (n[1] + n[2])
        puff = (1 - np.abs(2 * n[2] - 1)) * 0.35 + (1 - np.abs(2 * n[3] - 1)) * 0.35 + \
            (1 - np.abs(2 * n[4] - 1)) * 0.2 + (1 - np.abs(2 * n[5] - 1)) * 0.1
        # the sea of clouds below: its top rolls between about 120 and 300 m
        top = 120.0 + (0.8 * big + 0.6 * mid) * 130.0
        deck = smoothstep(0.0, 60.0, z) * (1 - smoothstep(-60.0, 20.0, z - top - 40.0 * puff))
        field = deck * (0.5 + 0.6 * puff)
        shape = np.full_like(X, -1.0)                   # empty air: well below zero
        for cx, cy, cz, rh, rv, zb in blobs:
            if not (cz - rv - 40 < z < cz + rv + 40) or z < zb - 20:
                continue
            i0, i1 = int((cx - rh * 1.4) // VOX), int((cx + rh * 1.4) // VOX) + 1
            j0, j1 = int((cy - rh * 1.4) // VOX), int((cy + rh * 1.4) // VOX) + 1
            ii, jj = np.arange(i0, i1) % nx, np.arange(j0, j1) % ny
            dx = (np.arange(i0, i1) + 0.5) * VOX - cx
            dy = (np.arange(j0, j1) + 0.5) * VOX - cy
            e = np.sqrt((dx[:, None] / rh) ** 2 + (dy[None, :] / rh) ** 2 + ((z - cz) / rv) ** 2)
            v = (1 - e) * smoothstep(zb - 10.0, zb + 30.0, z)          # flat base
            sub = np.ix_(ii, jj)
            shape[sub] = np.maximum(shape[sub], v)
        cloud = np.clip((shape + 0.5 * (puff - 0.6) + 0.15 * (mid - 0.5)) * 3.6, 0, 1)
        field = np.maximum(field, cloud)
        dens[:, :, k] = np.clip(field, 0, 1)
        if k % 25 == 0:
            print(f"  slice {k}/{nz}")
    grid = openvdb.FloatGrid()
    # one grid holding the whole 3 x 6 block of tiles (16 Dec 2026): separate overlapping copies of one tile left
    # thin bright slits where they met (Cycles does not add up overlapping volumes there); a single volume has no seams
    dens = dens.astype(np.float32)
    mask = gap_mask(nx, ny) if GAP else None
    for i in range(TILES_X):
        for j in range(TILES_Y):
            tile = dens
            if GAP and i == GAP_COL and j in (GAP_ROW - 1, GAP_ROW):
                k = j - (GAP_ROW - 1)
                tile = dens * mask[:, k * ny:(k + 1) * ny, None]
            grid.copyFromArray(tile, ijk=(i * nx, j * ny, 0), tolerance=0.004)
    grid.transform = openvdb.createLinearTransform(voxelSize=VOX)
    grid.gridClass = openvdb.GridClass.FOG_VOLUME
    grid.name = "density"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    openvdb.write(path, grids=[grid])
    print("wrote", path, f"{os.path.getsize(path) / 1e6:.0f} MB")


def cloud_material():
    m, nt = B.node_mat("Clouds")
    nt.nodes.clear()
    s = S(nt)
    out = s.n("ShaderNodeOutputMaterial")
    vol = s.n("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1)
    vol.inputs["Anisotropy"].default_value = 0.55               # strong forward scattering: bright silver linings
    # (fine detail in the shader looked better but cost 5x the render time: the detail lives in the grid instead)
    vol.inputs["Density Attribute"].default_value = "density"
    vol.inputs["Density"].default_value = 0.035 * DENSITY       # per metre at full density
    # (no distance haze in the shader: any shader maths on the volume made a frame take minutes; the haze is
    # added to the finished frames instead, see upscale.py)
    s.link(vol.outputs[0], out.inputs["Volume"])
    return m


def haze():
    """distance haze: a huge box of thin fog round the camera that only absorbs and glows (no scattering, so it
    costs little). Far clouds fade into the haze colour, which hides the tile pattern repeating every TILE metres
    and the cloud field's far end (16 Dec 2026). Without it the field showed rows of identical towers."""
    # Two layers (27 Dec 2026). The lower one, up to just above the camera, glows pale: the horizon. The upper one
    # glows sky blue: far cloud tops fade into the blue behind them, and looking up the camera sees blue, not a
    # pale veil (one pale layer up to HAZE_TOP washed the whole sky out).
    sigma = 1.0 / HAZE_DIST
    for name, z0, z1, rgb, glow in (("Haze", 0.0, HAZE_SPLIT, HAZE_RGB, HAZE_GLOW),
                                    ("HazeHigh", HAZE_SPLIT, HAZE_TOP, HAZE_HIGH_RGB, HAZE_HIGH_GLOW)):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, (z0 + z1) / 2))
        o = bpy.context.object
        o.name = name
        o.scale = (300000.0, 300000.0, z1 - z0)
        m, nt = B.node_mat(name)
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        ab = nt.nodes.new("ShaderNodeVolumeAbsorption")
        ab.inputs["Density"].default_value = sigma
        ab.inputs["Color"].default_value = (0, 0, 0, 1)            # absorbs every colour equally
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = rgb
        em.inputs["Strength"].default_value = sigma * glow           # far away the haze reaches glow x rgb
        add = nt.nodes.new("ShaderNodeAddShader")
        nt.links.new(ab.outputs[0], add.inputs[0])
        nt.links.new(em.outputs[0], add.inputs[1])
        nt.links.new(add.outputs[0], out.inputs["Volume"])
        o.data.materials.append(m)
        o.visible_shadow = False
        o.visible_diffuse = o.visible_glossy = False


def clouds():
    """one volume, TILES_X tiles across and TILES_Y deep (one behind the camera); it moves one tile towards the
    camera per loop, and as the field repeats every tile, the last frame matches the first"""
    if not os.path.exists(VDB):
        make_vdb(VDB)
    vol = bpy.data.volumes.new("Clouds")
    vol.filepath = VDB
    vol.materials.append(cloud_material())
    o = bpy.data.objects.new("Clouds", vol)
    bpy.context.collection.objects.link(o)
    ground(o)
    x0, y0 = -WIDE * TILES_X / 2, -2 * TILE
    o.animation_data_create()
    act = bpy.data.actions.new(o.name)
    o.animation_data.action = act
    slot = act.slots.new(id_type="OBJECT", name=o.name)
    o.animation_data.action_slot = slot
    bag = act.layers.new("Move").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    for idx, (a, b) in enumerate(((x0, x0), (y0, y0 - TILE), (0.0, 0.0))):
        fc = bag.fcurves.new("location", index=idx)
        fc.keyframe_points.add(2)
        fc.keyframe_points.foreach_set("co", [0, a, N, b])
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
        fc.extrapolation = "LINEAR"
        fc.update()


def ground(parent):
    """the land seen through the gap: farmland, woods and a river, dim and blue with distance as under an overcast.
    It rides along with the clouds (it is their child) and glows by itself: under the cloud deck almost no light
    arrives, and a lit surface would cost render time for nothing."""
    size = 60000.0
    bpy.ops.mesh.primitive_plane_add(size=size)
    o = bpy.context.object
    o.name = "Ground"
    o.parent = parent
    o.location = (GAP_COL * WIDE + WIDE / 2, GAP_ROW * TILE + GAP_Y, GROUND_Z)
    m, nt = B.node_mat("Ground")
    nt.nodes.clear()
    s = S(nt)
    out = s.n("ShaderNodeOutputMaterial")
    co = s.n("ShaderNodeTexCoord")
    P = co.outputs["Object"]

    def noise(scale, detail=4.0, rough=0.55, offset=(0.0, 0.0, 0.0)):
        mp = s.n("ShaderNodeMapping")
        mp.inputs["Location"].default_value = offset
        mp.inputs["Scale"].default_value = (scale, scale, scale)
        s.link(P, mp.inputs["Vector"])
        n = s.n("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = 1.0
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough
        s.link(mp.outputs[0], n.inputs["Vector"])
        return n.outputs["Fac"]

    def ramp(fac, stops):
        r = s.n("ShaderNodeValToRGB")
        el = r.color_ramp.elements
        while len(el) < len(stops):
            el.new(0.5)
        for e, (pos, col) in zip(el, stops):
            e.position = pos
            e.color = (*col, 1)
        s.link(fac, r.inputs["Fac"])
        return r.outputs["Color"]

    def mix(fac, a, b):
        mx = s.n("ShaderNodeMix")
        mx.data_type = "RGBA"
        for sock, v in ((mx.inputs[0], fac), (mx.inputs[6], a), (mx.inputs[7], b)):   # the colour sockets (by name gives the float ones)
            if isinstance(v, (int, float)):
                sock.default_value = v
            elif isinstance(v, tuple):
                sock.default_value = (*v, 1)
            else:
                s.link(v, sock)
        return mx.outputs[2]

    # fields: irregular plots, each its own crop colour, a little warped so the hedges are not ruler-straight
    warp = s.n("ShaderNodeMapping")
    warp.inputs["Scale"].default_value = (1 / 230.0, 1 / 160.0, 1.0)
    warp.inputs["Rotation"].default_value = (0.0, 0.0, 0.5)
    s.link(P, warp.inputs["Vector"])
    vor = s.n("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 1.0
    vor.inputs["Randomness"].default_value = 0.85
    s.link(warp.outputs[0], vor.inputs["Vector"])
    plot = s.n("ShaderNodeSeparateColor")
    s.link(vor.outputs["Color"], plot.inputs[0])
    fields = ramp(plot.outputs[0], [(0.0, (0.035, 0.15, 0.008)), (0.4, (0.07, 0.22, 0.012)), (0.68, (0.13, 0.21, 0.015)),
                                    (0.86, (0.26, 0.17, 0.03)), (1.0, (0.045, 0.17, 0.01))])
    edge = s.n("ShaderNodeTexVoronoi")                         # hedges and lanes: the plots' borders
    edge.feature = "DISTANCE_TO_EDGE"
    edge.inputs["Scale"].default_value = 1.0
    edge.inputs["Randomness"].default_value = 0.85
    s.link(warp.outputs[0], edge.inputs["Vector"])
    hedge = ramp(edge.outputs["Distance"], [(0.0, (1, 1, 1)), (0.03, (0, 0, 0))])
    land = mix(hedge, fields, (0.02, 0.07, 0.008))
    land = mix(0.35, land, mix(noise(1 / 900.0, 4.0, 0.6, (9.0, 2.0, 0.0)), (0.03, 0.13, 0.008), (0.16, 0.20, 0.02)))   # soften the patchwork
    # woods and moor: big soft patches
    woods = ramp(noise(1 / 2600.0, 5.0, 0.6), [(0.50, (0, 0, 0)), (0.58, (1, 1, 1))])
    land = mix(woods, land, mix(noise(1 / 300.0, 6.0, 0.7), (0.008, 0.05, 0.006), (0.02, 0.09, 0.01)))
    # a river: one winding band of a large noise, and a lake where another noise dips
    river = ramp(noise(1 / 11000.0, 1.0, 0.4, (3.1, 7.7, 0.0)), [(0.489, (0, 0, 0)), (0.496, (1, 1, 1)),
                                                                    (0.504, (1, 1, 1)), (0.511, (0, 0, 0))])
    land = mix(river, land, (0.02, 0.07, 0.22))
    # the air between: everything is dimmed and pulled towards blue-grey
    look = mix(float(os.environ.get("FL_GROUND_AIR", "0.0")), land, (0.20, 0.30, 0.46))
    em = s.n("ShaderNodeEmission")
    em.inputs["Strength"].default_value = float(os.environ.get("FL_GROUND", "1.6"))
    s.link(look, em.inputs["Color"])
    s.link(em.outputs[0], out.inputs["Surface"])
    o.data.materials.append(m)
    o.visible_shadow = False
    o.visible_diffuse = o.visible_glossy = o.visible_volume_scatter = False     # seen by the camera only


def sky():
    w = bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    sk = nt.nodes.new("ShaderNodeTexSky")
    for kind in ("MULTIPLE_SCATTERING", "NISHITA", "SINGLE_SCATTERING", "HOSEK_WILKIE"):
        try:
            sk.sky_type = kind
            break
        except TypeError:
            continue
    for attr, val in (("sun_disc", False), ("sun_elevation", math.radians(SUN_EL)),
                      ("sun_rotation", math.radians(SUN_AZ - 90.0)), ("altitude", 2500.0),
                      ("air_density", 1.0), ("dust_density", 1.4), ("ozone_density", 1.0)):
        if hasattr(sk, attr):
            setattr(sk, attr, val)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = float(os.environ.get("FL_SKY", "0.25"))
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(sk.outputs[0], bg.inputs["Color"])
    # What the camera sees of the sky is a painted gradient (27 Dec 2026: a deeper blue overhead, paler towards the
    # horizon); the physical sky above still lights the clouds. The frame's top edge is only about 17 degrees above
    # the horizon, where a real sky is still pale, so the blue has to deepen faster than it really does.
    co = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(co.outputs["Generated"], sep.inputs[0])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    stops = [(0.0, (0.42, 0.62, 0.95)),                         # the horizon and below it (the haze covers this)
             (float(os.environ.get("FL_SKY_MID", "0.10")), (0.16, 0.36, 0.85)),
             (float(os.environ.get("FL_SKY_TOP", "0.30")), (0.035, 0.14, 0.58)),      # sin(elevation): 0.30 = 17 degrees
             (1.0, (0.02, 0.07, 0.36))]
    el = ramp.color_ramp.elements
    while len(el) < len(stops):
        el.new(0.5)
    for e, (pos, col) in zip(el, stops):
        e.position = pos
        e.color = (*col, 1)
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    seen = nt.nodes.new("ShaderNodeBackground")
    seen.inputs["Strength"].default_value = float(os.environ.get("FL_SKY_SEEN", "1.0"))
    nt.links.new(ramp.outputs["Color"], seen.inputs["Color"])
    lp = nt.nodes.new("ShaderNodeLightPath")
    mixs = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mixs.inputs["Fac"])
    nt.links.new(bg.outputs[0], mixs.inputs[1])
    nt.links.new(seen.outputs[0], mixs.inputs[2])
    nt.links.new(mixs.outputs[0], out.inputs["Surface"])
    print("sky:", sk.sky_type)
    sun = bpy.data.lights.new("Sun", "SUN")
    sun.energy = float(os.environ.get("FL_SUN", "14.0"))
    sun.color = (1.0, 0.86, 0.68)                             # a low sun: warm
    sun.angle = math.radians(0.55)
    o = bpy.data.objects.new("Sun", sun)
    bpy.context.collection.objects.link(o)
    el, az = math.radians(SUN_EL), math.radians(SUN_AZ)
    from mathutils import Vector
    to_sun = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
    o.rotation_euler = to_sun.to_track_quat("Z", "Y").to_euler()


def flight(cam):
    """a gentle bank, drift and bob, whole cycles per loop, keyed on every frame (cyclic, for motion blur)"""
    cam.animation_data_create()
    act = bpy.data.actions.new("Flight")
    cam.animation_data.action = act
    slot = act.slots.new(id_type="OBJECT", name=cam.name)
    cam.animation_data.action_slot = slot
    bag = act.layers.new("Flight").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    chans = {}
    for k in range(N + 1):
        t = TAU * k / N
        roll = math.radians(6.0) * math.sin(2 * t + 0.6) + math.radians(2.5) * math.sin(3 * t)
        vals = {
            ("location", 0): 45.0 * math.sin(t) + 15.0 * math.sin(2 * t + 0.6),          # drift into the bank
            ("location", 2): CAM_Z + 14.0 * math.sin(2 * t + 1.9),
            ("rotation_euler", 0): math.radians(83.5 + 1.5 * math.sin(2 * t + 2.4)),
            ("rotation_euler", 1): -roll,
            ("rotation_euler", 2): math.radians(-4.0 * math.sin(t + 0.3)),
        }
        for ch, v in vals.items():
            chans.setdefault(ch, []).append((k, v))
    for (path, idx), kv in chans.items():
        fc = bag.fcurves.new(path, index=idx)
        fc.keyframe_points.add(len(kv))
        fc.keyframe_points.foreach_set("co", [a for pair in kv for a in pair])
        fc.modifiers.new("CYCLES")
        fc.update()


def build(res):
    B.clear()
    cam = B.camera((0.0, 0.0, CAM_Z), (85.5, 0, 0), lens=24, clip_end=VIEW)
    B.render_settings(res, engine="CYCLES", samples=int(os.environ.get("FL_SAMPLES", "64")),
                      exposure=float(os.environ.get("FL_EXPOSURE", "0.0")), look="AgX - Medium High Contrast",
                      motion_blur=True)
    c = bpy.context.scene.cycles
    c.volume_bounces = int(os.environ.get("FL_BOUNCES", "3"))
    c.max_bounces = 6
    if hasattr(c, "volume_step_rate"):
        c.volume_step_rate = float(os.environ.get("FL_STEP", "1.0"))
    if hasattr(c, "volume_max_steps"):
        c.volume_max_steps = 512
    sky()
    clouds()
    haze()
    flight(cam)


if __name__ == "__main__":
    B.main(build)
