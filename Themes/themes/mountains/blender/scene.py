"""Mountains backdrop in Blender: a high Alpine range in low side light, cloud lying in the valleys, a few
separate cloud banks drifting across in front of the range, and five birds soaring.

    python engine/blender/run.py mountains build [--res 1280x720]     build + save the scene
    python engine/blender/run.py mountains still 0 out.png            one frame;  ... check / preview

Everything is made in code:
  * terrain.py   the heightfield (numpy): ridged multifractal ranges, 60 lesser horns, the highest peak built from
                 several horns (hero_peak), droplet erosion. Here it becomes a mesh with per-vertex snow / forest /
                 grass amounts (height, slope, aspect, hollows, glacier tongues where the erosion's water ran);
                 the shader breaks their edges up along rock bands and cracks.
  * the valley cloud (cloud_sea): three OpenVDB grids of one field that repeats every DRIFT metres along the
                 wind, held low (tops near 2,000 m). Its top is still: no shader noise.
  * the drifting clouds (make_drift, drift_clouds): CL_BANKS, a handful of cloud banks baked once into one plain
                 density grid that repeats every CL_PERIOD metres along x. Nothing in them changes with time: the
                 whole grid slides. No cloud is higher than CL_Z[1] (3,100 m).
  * birds.py     five birds on closed circuits, with banking and short bursts of slow wingbeats.
  * banner.py    a banner cloud off the summit: switched OFF; MT_BANNER=1 at build time brings it back. It also
                 holds the old rising level curve (MT_RISE=1 brings the rising cloud sea back; not recommended:
                 it shimmered in the finished video).
  * sky: Blender's physical sky lights the scene, the camera sees a painted gradient; one sun lamp; a thin box of
    fog gives the blue distance haze.

Why the clouds are rigid: the old sea filled the picture with thick cloud whose fine detail came from shader
noise. At a few samples a pixel the denoiser has to guess that detail, and it guesses differently in every
frame, which showed as cloud that boiled. Baked shapes that only slide, covering a small part of the picture,
keep that small (see BRIEF.md for the measurements).

Seamless loop (N frames):
  * the valley cloud slides exactly one DRIFT period, the drifting clouds exactly one CL_PERIOD, along +x per
    loop; both fields repeat exactly with those periods;
  * each grid shows only inside a fixed part of the world (sea_share; the x window in drift_clouds), so clouds
    appear and vanish out of the picture and the grids' own edges do not matter;
  * the birds fly LAPS whole circuits per loop, and their wingbeat bursts lie wholly inside the loop;
  * the camera and the sun do not move.

Render: Cycles (OptiX, denoised), 8 samples, 2 volume bounces, 2560x1440, no motion blur, persistent data. The
generated data (terrain cache, cloud grids) is kept in build/mountains/blender and made again only when missing;
bump the version names (SEA_VERSION, CL_VERSION, terrain.VERSION) when the code that makes them changes.
Test switches (environment):  MT_SAMPLES=8  MT_BOUNCES=2  MT_VOX=31.25 (valley cloud voxel, m)  MT_CLOUDS=0
MT_DRIFT=0 (no drifting clouds)  MT_DRIFT_DENSITY=0.07  MT_DRIFT_MESH=1 (drifting clouds as a surface: tried, looked
like snow, not used)  MT_BIRDS=0  MT_RISE=1 and MT_SEA_DETAIL=3.2 (the old rising, churning sea)
MT_BANNER=1 (banner cloud on)
MT_CELL=16 (terrain cell, m)  MT_YAW / MT_PITCH / MT_LENS (camera)  MT_SUN_EL / MT_SUN_AZ  MT_CIRRUS=0.4
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [HERE, os.path.join(LIB, "engine", "blender")]

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402

import bltools as B  # noqa: E402
import terrain as T  # noqa: E402
import banner as BN  # noqa: E402

N = B.N
TAU = 2 * math.pi
WORK = os.path.join(LIB, "build", "mountains", "blender")
ENV = os.environ.get

# ---- camera: on a high shoulder, looking across the valley at the horn, which sits right of centre
CAM = (0.0, 0.0, 4800.0)
CAM_YAW = float(ENV("MT_YAW", "-9.0"))        # degrees, negative = to the right
CAM_PITCH = float(ENV("MT_PITCH", "85.0"))    # 90 = level
LENS = float(ENV("MT_LENS", "35"))
VIEW = 400000.0

# ---- light: a low early sun from the left and a little behind the camera: long blue shadows
SUN_EL, SUN_AZ = float(ENV("MT_SUN_EL", "15")), float(ENV("MT_SUN_AZ", "172"))   # azimuth from +x, anticlockwise

# ---- snow and plants
SNOWLINE = 2250.0
TREELINE = 1950.0

# ---- cloud sea
VOX = float(ENV("MT_VOX", "31.25"))    # must divide DRIFT and SEA_WIDE exactly, or the loop does not close
WIND = (1.0, 0.0)              # the way the clouds move: across the picture, left to right
DRIFT = 5000.0                 # metres the sea moves per loop = its period along the wind
SEA_WIDE = 20000.0             # its period across the wind
SEA_HIGH = 2000.0              # thickness of the slab (its top rolls round SEA_TOP)
SEA_TOP = 1050.0
SEA_VERSION = "v16"
SEA_BAND = 260.0               # the grid holds the height below the cloud top, over +- this many metres
SEA_CHURN = 520.0              # how far the moving noise in the shader pushes the cloud top up and down
SEA_REACH = 180.0              # ... and keeps nothing higher than this above the still cloud top
SEA_TURNS = float(ENV("MT_TURNS", "1.5"))    # how many times the big billows change shape per loop
SEA_BOX = (-12000.0, 15000.0, -3000.0, 15000.0)        # the fine, churning grid covers this (x0, x1, y0, y1) ...
MID_VOX = 39.0625             # = DRIFT / 128. The sea slides one period per loop, and that must be a whole number of
                               # 8-voxel blocks (how OpenVDB stores a grid): with 50 m (100 voxels, 12.5 blocks) frame N
                               # did not match frame 0 in the middle grid, even at 256 samples
MID_BOX = (-24000.0, 24000.0, 13500.0, 38000.0)        # ... a plain one carries on from there ...
FAR_VOX = 125.0
FAR_BOX = (-95000.0, 95000.0, 25000.0, 150000.0)       # ... and a coarse one to the horizon


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


RISE = ENV("MT_RISE", "0") != "0"       # the old design: the cloud sea rises over the range and sinks again


def level(k):
    """height of the valley cloud's tops at frame k: it stays low, unless MT_RISE=1 brings the old rise back"""
    return BN.level(k) if RISE else BN.LEVEL_LOW


# ---- drifting clouds: a few separate banks crossing the picture (see drift_clouds)
CL_VOX = 25.0
CL_PERIOD = 10000.0            # the pattern repeats this far along the wind, and moves exactly this far per loop
CL_Y = (4600.0, 21400.0)       # how far from the camera the banks lie (world y)
CL_Z = (2200.0, 3100.0)        # nothing is higher than CL_Z[1]: the owner's limit, low on the main peak
CL_X = (-10000.0, 19000.0)     # they show between these world x (both ends are outside the picture)
CL_VERSION = "c2"


# ------------------------------------------------------------------ small node helpers
class NT:
    def __init__(self, nt):
        self.nt = nt

    def n(self, kind, **props):
        nd = self.nt.nodes.new(kind)
        for k, v in props.items():
            setattr(nd, k, v)
        return nd

    def put(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.nt.links.new(v, sock)
        elif isinstance(v, tuple) and len(v) == 3 and sock.type == "RGBA":
            sock.default_value = (*v, 1)
        else:
            sock.default_value = v

    def math(self, op, a, b=0.0, c=None, clamp=False):
        nd = self.n("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, x in enumerate((a, b) if c is None else (a, b, c)):
            self.put(nd.inputs[i], x)
        return nd.outputs[0]

    def mix(self, fac, a, b):
        nd = self.n("ShaderNodeMix", data_type="RGBA")
        self.put(nd.inputs[0], fac)
        self.put(nd.inputs[6], a)
        self.put(nd.inputs[7], b)
        return nd.outputs[2]

    def step(self, x, lo, hi):
        nd = self.n("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        self.put(nd.inputs["Value"], x)
        nd.inputs["From Min"].default_value, nd.inputs["From Max"].default_value = lo, hi
        return nd.outputs["Result"]

    def attr(self, name):
        nd = self.n("ShaderNodeAttribute", attribute_name=name)
        return nd.outputs["Fac"]

    def noise(self, pos, size, detail=5.0, rough=0.55, stretch=(1, 1, 1), offset=(0, 0, 0)):
        mp = self.n("ShaderNodeMapping")
        mp.inputs["Location"].default_value = offset
        mp.inputs["Scale"].default_value = tuple(s / size for s in stretch)
        self.nt.links.new(pos, mp.inputs["Vector"])
        nd = self.n("ShaderNodeTexNoise")
        nd.inputs["Scale"].default_value = 1.0
        nd.inputs["Detail"].default_value = detail
        nd.inputs["Roughness"].default_value = rough
        self.nt.links.new(mp.outputs[0], nd.inputs["Vector"])
        return nd.outputs["Fac"]


# ------------------------------------------------------------------ terrain
def view_dir():
    a = math.radians(CAM_YAW)
    return -math.sin(a), math.cos(a)


def grid_mesh(name, xs, ys, h, keep, attrs):
    """a mesh from a heightfield; keep = which cells (ny-1, nx-1) to make faces for"""
    ny, nx = h.shape
    idx = np.arange(nx * ny, dtype=np.int64).reshape(ny, nx)
    quads = np.stack([idx[:-1, :-1][keep], idx[:-1, 1:][keep], idx[1:, 1:][keep], idx[1:, :-1][keep]], -1)
    used = np.zeros(nx * ny, bool)
    used[quads.ravel()] = True
    remap = np.cumsum(used) - 1
    X, Y = np.meshgrid(xs, ys)
    co = np.stack([X.ravel()[used], Y.ravel()[used], h.ravel()[used]], -1).astype(np.float32)
    quads = remap[quads].astype(np.int32)
    me = bpy.data.meshes.new(name)
    nf = len(quads)
    me.vertices.add(len(co))
    me.vertices.foreach_set("co", co.ravel())
    me.loops.add(nf * 4)
    me.loops.foreach_set("vertex_index", quads.ravel())
    me.polygons.add(nf)
    me.polygons.foreach_set("loop_start", np.arange(nf, dtype=np.int32) * 4)
    me.polygons.foreach_set("loop_total", np.full(nf, 4, np.int32))
    me.polygons.foreach_set("use_smooth", np.ones(nf, bool))
    me.update(calc_edges=True)
    for key, arr in attrs.items():
        a = me.attributes.new(key, "FLOAT", "POINT")
        a.data.foreach_set("value", arr.ravel()[used].astype(np.float32))
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    print(f"{name}: {len(co) / 1e6:.2f}M vertices, {nf / 1e6:.2f}M faces")
    return o


def cover_maps(h, cell, flow=None, xy=None):
    """Lays the snow: returns the heights with snow filling the gullies and hollows where it lies, and how much
    snow, forest and grass each vertex carries (0..1, soft: the shader sharpens them with noise)."""
    def slope_of(a):
        gy, gx = np.gradient(a, cell)
        return gx, gy, np.degrees(np.arctan(np.hypot(gx, gy)))

    el, az = math.radians(SUN_EL), math.radians(SUN_AZ)
    if xy is not None:                 # crags and ribs on the steep rock, finer than the erosion left
        steepness = smoothstep(30.0, 50.0, slope_of(T.blur(h, 2))[2])
        h = h + steepness * (150.0 * (T.ridged(xy[0], xy[1], 620.0, 5, 60, sharp=1.5) - 0.42) +
                             70.0 * (T.ridged(xy[0], xy[1], 270.0, 4, 61, sharp=1.4) - 0.42) +
                             20.0 * (T.ridged(xy[0], xy[1], 85.0, 3, 62, sharp=1.4) - 0.42))
    alt = (h - SNOWLINE) / 450.0
    # snow settles in what is hollow at two scales (rills, then gullies), where the broad slope is not a cliff
    n1, n2 = max(int(round(6 * (16.0 / cell) ** 2)), 1), max(int(round(40 * (16.0 / cell) ** 2)), 2)
    b1 = T.blur(h, n1)
    b2 = T.blur(b1, n2 - n1)
    _, _, broad = slope_of(b2)
    lies = smoothstep(-0.5, 0.6, alt) * (1 - smoothstep(50.0, 68.0, broad))
    fill = np.clip(b1 - h, 0, 22.0) + 0.5 * np.clip(b2 - h, 0, 50.0)
    h = (h + lies * fill).astype(np.float32)
    gx, gy, slope = slope_of(h)
    sunny = -(gx * math.cos(az) + gy * math.sin(az)) / np.sqrt(1 + gx * gx + gy * gy)     # >0 facing the sun
    hollow = np.clip((b2 - b1) / 25.0, -1, 1)                                 # >0 in gullies and bowls
    snow = np.clip(0.55 + alt, 0, 1.3) * (1 - smoothstep(44.0, 66.0, slope))
    snow = snow + 0.45 * hollow * (alt > -0.4) - 0.08 * sunny + 0.3 * lies * np.clip(fill / 30.0, 0, 1)
    snow = snow * smoothstep(-0.9, -0.2, alt)
    snow = np.maximum(snow, 0.30 * smoothstep(0.3, 1.6, alt))       # high up even the walls carry snow on their ledges
    tongue = 0.0
    if flow is not None:               # glacier tongues: ice follows the valley floors down below the snowline
        f = T.blur(np.log1p(flow.astype(np.float32)), 3)
        lo, hi = np.percentile(f[::4, ::4], [95.5, 99.2])
        tongue = smoothstep(lo, hi, f) * smoothstep(1800.0, 2100.0, h) * (1 - smoothstep(28.0, 42.0, slope))
        tongue = tongue * (1 - smoothstep(2800.0, 3200.0, h))        # valley floors only: not a white ribbon up a peak
        snow = np.maximum(snow, 1.2 * tongue)
    low = 1 - smoothstep(TREELINE - 250.0, TREELINE + 150.0, h + 150.0 * sunny)
    forest = low * (1 - smoothstep(34.0, 48.0, slope))
    grass = (1 - smoothstep(SNOWLINE - 250.0, SNOWLINE + 150.0, h)) * (1 - smoothstep(30.0, 46.0, slope))
    forest, grass = forest * (1 - tongue), grass * (1 - tongue)
    return h, dict(snow=np.clip(snow, 0, 1.5), forest=np.clip(forest, 0, 1), grass=np.clip(grass, 0, 1))


def terrain_material():
    m, nt = B.node_mat("Terrain")
    nt.nodes.clear()
    s = NT(nt)
    out = s.n("ShaderNodeOutputMaterial")
    bsdf = s.n("ShaderNodeBsdfPrincipled")
    pos = s.n("ShaderNodeNewGeometry").outputs["Position"]
    n_big = s.noise(pos, 700.0, 6.0, 0.6)
    n_mid = s.noise(pos, 90.0, 5.0, 0.6, offset=(3.3, 1.7, 0.4))
    n_fine = s.noise(pos, 14.0, 4.0, 0.65, offset=(7.1, 2.2, 5.0))
    # rock bands: two sets of dipping layers of different thickness, so their spacing is irregular
    tilt = s.n("ShaderNodeMapping")
    tilt.inputs["Rotation"].default_value = (math.radians(11.0), math.radians(-7.0), 0.0)
    nt.links.new(pos, tilt.inputs["Vector"])
    dip = tilt.outputs[0]
    strata = s.math("ADD", s.math("MULTIPLY", s.noise(dip, 340.0, 3.0, 0.5, stretch=(0.2, 0.2, 3.0), offset=(1.0, 9.0, 2.0)), 0.6),
                    s.math("MULTIPLY", s.noise(dip, 75.0, 3.0, 0.6, stretch=(0.15, 0.15, 3.0), offset=(5.0, 2.0, 7.0)), 0.4))
    cracks = s.noise(pos, 38.0, 3.0, 0.7, stretch=(1.0, 1.0, 0.12), offset=(2.0, 6.0, 3.0))      # upright cracks and stains

    def wobble(a, b, c):
        return s.math("ADD", s.math("ADD", s.math("MULTIPLY", s.math("SUBTRACT", n_big, 0.5), a),
                                    s.math("MULTIPLY", s.math("SUBTRACT", n_mid, 0.5), b)),
                      s.math("MULTIPLY", s.math("SUBTRACT", n_fine, 0.5), c))

    # snow lying on ledges (the ledges follow the rock bands) and in upright gullies
    snow_in = s.math("ADD", s.math("ADD", s.attr("snow"), wobble(0.16, 0.26, 0.22)),
                     s.math("ADD", s.math("MULTIPLY", s.math("SUBTRACT", strata, 0.5), 0.75),
                            s.math("MULTIPLY", s.math("SUBTRACT", cracks, 0.5), 0.35)))
    snow = s.step(snow_in, 0.44, 0.56)
    forest = s.step(s.math("ADD", s.attr("forest"), wobble(0.5, 0.35, 0.3)), 0.42, 0.58)
    grass = s.step(s.math("ADD", s.attr("grass"), wobble(0.5, 0.4, 0.3)), 0.40, 0.60)
    # rock: grey gneiss, banded, darker and lighter patches
    rock = s.mix(s.step(strata, 0.36, 0.62), (0.030, 0.027, 0.028), (0.135, 0.11, 0.09))
    rock = s.mix(s.math("MULTIPLY", n_fine, 0.6), rock, (0.07, 0.065, 0.062))
    rock = s.mix(s.step(n_big, 0.35, 0.75), rock, s.mix(0.5, rock, (0.17, 0.125, 0.085)))      # ochre, weathered faces
    rock = s.mix(s.step(cracks, 0.56, 0.70), rock, (0.012, 0.011, 0.012))                      # dark cracks, wet streaks
    meadow = s.mix(n_mid, (0.045, 0.075, 0.022), (0.10, 0.105, 0.04))
    wood = s.mix(n_fine, (0.006, 0.020, 0.012), (0.016, 0.042, 0.020))
    col = s.mix(grass, rock, meadow)
    col = s.mix(forest, col, wood)
    white = s.mix(n_big, (0.86, 0.90, 0.97), (0.93, 0.95, 0.98))
    col = s.mix(snow, col, white)
    s.put(bsdf.inputs["Base Color"], col)
    s.put(bsdf.inputs["Roughness"], s.math("SUBTRACT", 0.85, s.math("MULTIPLY", snow, 0.35)))
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.3
    # relief below the mesh's own detail: rough rock, smoother snow with wind ripples
    height = s.math("ADD", s.math("ADD", s.math("MULTIPLY", n_mid, 30.0), s.math("MULTIPLY", n_fine, 9.0)),
                    s.math("ADD", s.math("MULTIPLY", strata, 22.0), s.math("MULTIPLY", cracks, -10.0)))
    height = s.math("MULTIPLY", height, s.math("SUBTRACT", 1.0, s.math("MULTIPLY", snow, 0.8)))
    height = s.math("ADD", height, s.math("MULTIPLY", forest, s.math("MULTIPLY", n_fine, 12.0)))
    bump = s.n("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 1.0
    bump.inputs["Distance"].default_value = 1.0
    s.put(bump.inputs["Height"], height)
    s.put(bsdf.inputs["Normal"], bump.outputs[0])
    s.put(out.inputs["Surface"], bsdf.outputs[0])
    return m


def terrain():
    d = T.load(WORK)
    h, xs, ys = d["h"], d["xs"], d["ys"]
    cell = float(xs[1] - xs[0])
    fx, fy = view_dir()
    X, Y = np.meshgrid(0.5 * (xs[:-1] + xs[1:]), 0.5 * (ys[:-1] + ys[1:]))
    along, across = X * fx + Y * fy, X * fy - Y * fx
    half = math.tan(math.atan(18.0 / LENS))                    # half the view's width per metre of distance
    keep = (np.abs(across) < half * np.maximum(along, 0) * 1.12 + 3500.0) & (along > -1200.0)
    mat = terrain_material()
    h, XX, YY = T.final_heights(d)          # the horn a little taller, everything else kept under the cloud sea
    h, maps = cover_maps(h, cell, d["flow"], (XX, YY))
    o = grid_mesh("Terrain", xs, ys, h, keep, maps)
    o.data.materials.append(mat)
    # the far ranges: cheap noise mountains out to the horizon, under the haze
    step = 200.0
    fxs = np.arange(-90000.0, 90000.1, step, dtype=np.float32)
    fys = np.arange(-4000.0, 150000.1, step, dtype=np.float32)
    FX, FY = np.meshgrid(fxs, fys)
    fh = T.lowered(T.far_height(FX, FY)).astype(np.float32) - 25.0
    CX, CY = np.meshgrid(0.5 * (fxs[:-1] + fxs[1:]), 0.5 * (fys[:-1] + fys[1:]))
    inside = (CX > T.X0 + 2 * step) & (CX < T.X1 - 2 * step) & (CY < T.Y1 - 2 * step)
    al, ac = CX * fx + CY * fy, CX * fy - CY * fx
    keep = ~inside & (np.abs(ac) < half * np.maximum(al, 0) * 1.15 + 6000.0) & (al > 0)
    fh, maps = cover_maps(fh, step)
    f = grid_mesh("FarRanges", fxs, fys, fh, keep, maps)
    f.data.materials.append(mat)


# ------------------------------------------------------------------ the cloud sea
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


def sea_layout(box):
    """where a sea grid lies: it is turned so its y axis runs along the wind, and covers box = (x0, x1, y0, y1)
    (plus one DRIFT, as it slides that far). Returns (angle, origin at frame 0, tiles across, tiles along, wind)."""
    w = np.array(WIND) / np.hypot(*WIND)
    l = np.array([w[1], -w[0]])
    corners = np.array([[box[0], box[2]], [box[1], box[2]], [box[0], box[3]], [box[1], box[3]]])
    a, b = corners @ l, corners @ w
    tx = int(math.ceil((a.max() - a.min()) / SEA_WIDE))
    ty = int(math.ceil((b.max() - b.min() + DRIFT) / DRIFT))
    origin = l * a.min() + w * (b.min() - DRIFT)
    return math.atan2(-w[0], w[1]), origin, tx, ty, w


def sea_top(X, Y):
    """height of the cloud top in the slab, one period: long rolls, cauliflower heads, a few towers standing
    above the deck and troughs sunk into it"""
    zero = np.zeros_like(X)

    def nz(seed, cell):
        return periodic_noise(np.random.default_rng(seed), X, Y, zero, cell, SEA_WIDE, DRIFT, 1)

    def heads(n):
        return 1 - np.abs(2 * n - 1)            # round heads with sharp creases between them

    top = SEA_TOP + 90.0 * (2 * nz(40, 5000.0) - 1) + 70.0 * (2 * nz(41, 2500.0) - 1) + 40.0 * (2 * nz(42, 1250.0) - 1)
    puff = 0.5 * heads(nz(43, 1250.0)) + 0.32 * heads(nz(44, 625.0)) + 0.18 * heads(nz(45, 312.5))
    top = top + 230.0 * (puff - 0.5)
    top = top + 250.0 * smoothstep(0.64, 0.86, nz(46, 2500.0)) * (0.4 + 0.6 * puff)        # towers
    top = top - 170.0 * smoothstep(0.60, 0.88, nz(47, 2500.0))                             # troughs
    return np.maximum(top, SEA_TOP - 300.0)


def make_sea(path, VOX, box, plain=False):
    """One period of the cloud sea (SEA_WIDE x DRIFT x SEA_HIGH), copied side by side into one grid that covers
    box. The grid does not hold density but how far each point lies below the cloud top (0.5 = on it, 1 =
    SEA_BAND metres or more below, 0 = above): the shader adds its moving noise to that and makes the density."""
    import openvdb
    nx, ny, nz = int(round(SEA_WIDE / VOX)), int(round(DRIFT / VOX)), int(SEA_HIGH / VOX)
    if abs(nx * VOX - SEA_WIDE) > 1e-6 or abs(ny * VOX - DRIFT) > 1e-6:
        raise ValueError(f"cloud voxel {VOX} m does not divide the sea's period: the loop would not close")
    _, _, tx, ty, _ = sea_layout(box)
    print(f"cloud sea {nx} x {ny} x {nz} voxels of {VOX:g} m, {tx} x {ty} copies")
    X, Y = np.meshgrid((np.arange(nx) + 0.5) * SEA_WIDE / nx, (np.arange(ny) + 0.5) * DRIFT / ny, indexing="ij")
    top = sea_top(X, Y)
    z = (np.arange(nz) + 0.5) * VOX
    dens = np.clip((top[:, :, None] - z[None, None, :]) / (2 * SEA_BAND) + 0.5, 0, 1).astype(np.float32)
    if plain:       # the far grid: plain density with a soft top (its shader is the simple one, which is far quicker)
        dens = np.clip((top[:, :, None] - z[None, None, :]) / (1.5 * VOX), 0, 1).astype(np.float32)
    # nothing is kept more than SEA_REACH above the top: empty voxels the renderer must walk through cost time
    dens[dens < 0.5 - SEA_REACH / (2 * SEA_BAND)] = 0.0
    # Keep only the voxels that are inside the box at some moment of the loop. The tiles are laid out along the
    # wind, so without this each grid also reaches far outside its box, over the other grids' ground, where its
    # shader shows nothing but the renderer still has to walk through it (this cost about a third of the time).
    ang, origin, _, _, w = sea_layout(box)
    l = np.array([w[1], -w[0]])
    lx, ly = (np.arange(nx) + 0.5) * VOX, (np.arange(ny) + 0.5) * VOX
    LX, LY = np.meshgrid(lx, ly, indexing="ij")
    pad = 2.0 * VOX + 600.0
    grid = openvdb.FloatGrid()
    kept = 0
    for i in range(tx):
        for j in range(ty):
            ax, ay = LX + i * SEA_WIDE, LY + j * DRIFT
            wx0, wy0 = origin[0] + l[0] * ax + w[0] * ay, origin[1] + l[1] * ax + w[1] * ay
            inside = np.zeros(LX.shape, bool)
            for t in np.linspace(0.0, 1.0, 9):
                wx, wy = wx0 + w[0] * DRIFT * t, wy0 + w[1] * DRIFT * t
                inside |= (wx > box[0] - pad) & (wx < box[1] + pad) & (wy > box[2] - pad) & (wy < box[3] + pad)
            if inside.any():
                kept += int(inside.sum())
                grid.copyFromArray(dens * inside[:, :, None], ijk=(i * nx, j * ny, 0), tolerance=0.002)
    print(f"  kept {100.0 * kept / (tx * ty * nx * ny):.0f} % of the columns")
    grid.transform = openvdb.createLinearTransform(voxelSize=VOX)
    grid.gridClass = openvdb.GridClass.FOG_VOLUME
    grid.name = "density"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    openvdb.write(path, grids=[grid])
    print("wrote", path, f"{os.path.getsize(path) / 1e6:.0f} MB")


def cloud_material(name, density):
    m, nt = B.node_mat(name)
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1)
    vol.inputs["Anisotropy"].default_value = 0.5
    vol.inputs["Density Attribute"].default_value = "density"
    vol.inputs["Density"].default_value = density
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    return m


def sea_share(s, pos, which):
    """Which of the three sea grids shows where, as fixed places in the world (0..1, the three add up to 1 in
    view). The grids slide with the wind, so their edges are in different places at frame 0 and frame N; without
    this the picture at the loop join differs wherever two grids overlap or one ends."""
    xyz = s.n("ShaderNodeSeparateXYZ")
    s.put(xyz.inputs[0], pos)
    beyond_near = s.step(xyz.outputs["Y"], SEA_BOX[3] - 1000.0, SEA_BOX[3])
    beyond_mid = s.math("MAXIMUM", s.step(xyz.outputs["Y"], MID_BOX[3] - 1000.0, MID_BOX[3]),
                        s.step(s.math("ABSOLUTE", xyz.outputs["X"]), MID_BOX[1] - 2000.0, MID_BOX[1] - 500.0))
    if which == "CloudSea":
        return s.math("SUBTRACT", 1.0, beyond_near)
    if which == "CloudSeaMid":
        return s.math("MULTIPLY", beyond_near, s.math("SUBTRACT", 1.0, beyond_mid))
    return beyond_mid


SEA_NEAR_CRISP = float(ENV("MT_SEA_CRISP", "2500"))   # the near sea has its full density within this distance (m) ...
SEA_NEAR_THIN = float(ENV("MT_SEA_THIN", "0.3"))      # ... and thins with distance down to this share of it
MID_THIN, FAR_THIN = float(ENV("MT_MID_THIN", "0.3")), float(ENV("MT_FAR_THIN", "0.12"))
SEA_GLOW = float(ENV("MT_SEA_GLOW", "0.0"))          # stand-in sky light inside the cloud (see sea_output)


def sea_output(s, vol, out, amount):
    """Wires the cloud's density (amount, per metre) to the output. With SEA_GLOW > 0 the cloud also glows
    faintly blue-white in proportion to its density: a cheap stand-in for the sky light and the light scattered
    many times inside it, for use when those are switched off to save render time."""
    s.put(vol.inputs["Density"], amount)
    if SEA_GLOW <= 0:
        s.nt.links.new(vol.outputs[0], out.inputs["Volume"])
        return
    em = s.n("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.62, 0.76, 1.0, 1)
    s.put(em.inputs["Strength"], s.math("MULTIPLY", amount, SEA_GLOW))
    add = s.n("ShaderNodeAddShader")
    s.nt.links.new(vol.outputs[0], add.inputs[0])
    s.nt.links.new(em.outputs[0], add.inputs[1])
    s.nt.links.new(add.outputs[0], out.inputs["Volume"])


def plain_sea_material(name, density):
    m, nt = B.node_mat(name)
    nt.nodes.clear()
    s = NT(nt)
    out = s.n("ShaderNodeOutputMaterial")
    vol = s.n("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1)
    vol.inputs["Anisotropy"].default_value = 0.5
    vol.inputs["Density Attribute"].default_value = ""
    pos = s.n("ShaderNodeNewGeometry").outputs["Position"]
    held = s.n("ShaderNodeVolumeInfo").outputs["Density"]
    sea_output(s, vol, out, s.math("MULTIPLY", s.math("MULTIPLY", held, sea_share(s, pos, name)), density))
    # Smooth (cubic) reading of the grid. With the default linear reading the 50 m voxels of the middle grid
    # showed as a regular dotted pattern on flat, thin cloud seen at a low angle; more samples did not remove it.
    m.cycles.volume_interpolation = "CUBIC"
    return m


def sea_material(density):
    """The cloud sea's density = how far below the cloud top (from the grid) + noise that travels with the wind
    and changes shape as it goes, so the billows swell, turn over and sink while the sea drifts.
    The noise is 4D: its fourth coordinate is time. Two copies of it are cross-faded over the loop, the second
    one loop behind the first, so that what the first copy shows at frame 0 the second shows at frame N: the
    result is exactly periodic. (Dividing by the length of the two weights keeps the contrast steady.)"""
    m, nt = B.node_mat("CloudSea")
    nt.nodes.clear()
    s = NT(nt)
    out = s.n("ShaderNodeOutputMaterial")
    vol = s.n("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1)
    vol.inputs["Anisotropy"].default_value = 0.5
    vol.inputs["Density Attribute"].default_value = ""
    pos = s.n("ShaderNodeNewGeometry").outputs["Position"]
    f = s.n("ShaderNodeValue", name="F", label="loop phase 0..1").outputs[0]
    w = np.array(WIND) / np.hypot(*WIND)
    size = 520.0
    parts = []
    for copy in (0, 1):
        fc = s.math("SUBTRACT", f, float(copy))
        slide = s.n("ShaderNodeVectorMath", operation="SCALE")
        slide.inputs[0].default_value = (-w[0] * DRIFT, -w[1] * DRIFT, 0.0)
        s.put(slide.inputs["Scale"], fc)
        moved = s.n("ShaderNodeVectorMath", operation="ADD")
        s.put(moved.inputs[0], pos)
        s.put(moved.inputs[1], slide.outputs[0])
        mp = s.n("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (1 / size, 1 / size, 1.25 / size)
        s.put(mp.inputs["Vector"], moved.outputs[0])
        nd = s.n("ShaderNodeTexNoise", noise_dimensions="4D")
        nd.inputs["Scale"].default_value = 1.0
        nd.inputs["Detail"].default_value = max(float(ENV("MT_SEA_DETAIL", "-1")), 0.0)
        nd.inputs["Roughness"].default_value = 0.62
        nd.inputs["Lacunarity"].default_value = 2.3
        s.put(nd.inputs["Vector"], mp.outputs[0])
        s.put(nd.inputs["W"], s.math("MULTIPLY", fc, SEA_TURNS))
        parts.append(s.math("SUBTRACT", nd.outputs["Fac"], 0.5))
    wa = s.math("SUBTRACT", 1.0, f)
    mixed = s.math("ADD", s.math("MULTIPLY", parts[0], wa), s.math("MULTIPLY", parts[1], f))
    length = s.math("SQRT", s.math("ADD", s.math("MULTIPLY", wa, wa), s.math("MULTIPLY", f, f)))
    churn = s.math("DIVIDE", mixed, length)
    if float(ENV("MT_SEA_DETAIL", "-1")) < 0:          # -1: a still cloud top that only drifts and rises (quickest)
        churn = 0.0
    under = s.math("MULTIPLY", s.math("SUBTRACT", s.n("ShaderNodeVolumeInfo").outputs["Density"], 0.5), 2 * SEA_BAND)
    depth = s.math("ADD", under, s.math("MULTIPLY", churn, SEA_CHURN))
    dens = s.math("DIVIDE", depth, 28.0, clamp=True)
    # no cloud right round the camera: a tower drifting through it would white the picture out
    away = s.n("ShaderNodeVectorMath", operation="DISTANCE")
    s.put(away.inputs[0], pos)
    away.inputs[1].default_value = CAM
    dens = s.math("MULTIPLY", dens, s.step(away.outputs["Value"], 350.0, 900.0))
    dens = s.math("MULTIPLY", dens, sea_share(s, pos, "CloudSea"))
    # thinner with distance: far from the camera a crisp edge needs less density, and thin cloud renders quicker
    thin = s.math("DIVIDE", SEA_NEAR_CRISP, away.outputs["Value"])
    thin = s.math("MINIMUM", s.math("MAXIMUM", thin, SEA_NEAR_THIN), 1.0)
    sea_output(s, vol, out, s.math("MULTIPLY", s.math("MULTIPLY", dens, thin), density))
    keyed(nt, "SeaPhase", {('nodes["F"].outputs[0].default_value', 0): [(0, 0.0), (N, 1.0)]}, "NODETREE")
    return m


def keyed(o, name, channels, id_type="OBJECT"):
    """channels: {(path, index): [(frame, value), ...]}; two keys = a steady slide, more = one cycle per loop"""
    o.animation_data_create()
    act = bpy.data.actions.new(name)
    o.animation_data.action = act
    slot = act.slots.new(id_type=id_type, name=o.name)
    o.animation_data.action_slot = slot
    bag = act.layers.new(name).strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    for (path, idx), kv in channels.items():
        fc = bag.fcurves.new(path, index=idx) if id_type == "OBJECT" else bag.fcurves.new(path)
        fc.keyframe_points.add(len(kv))
        fc.keyframe_points.foreach_set("co", [a for pair in kv for a in pair])
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
        if len(kv) == 2:
            fc.extrapolation = "LINEAR"
        else:
            fc.modifiers.new("CYCLES")
        fc.update()


def cloud_sea():
    """Three grids of the same field, moving together: a fine one out to 15 km whose shader makes it churn, a
    plain one from there to 38 km and a coarse one to the horizon (without it the far edge of the sea shows, and
    jumps one DRIFT where the loop wraps). Only the near one churns: the moving noise is costly along the long
    grazing rays through the distant sea, and cannot be seen there."""
    dens = float(ENV("MT_SEA_DENSITY", "0.07"))
    # the distant grids are thinner: about one voxel of cloud is opaque, which is all that can be seen from here,
    # and the renderer's work in a volume goes with its density
    mats = {"CloudSea": sea_material(dens), "CloudSeaMid": plain_sea_material("CloudSeaMid", dens * MID_THIN),
            "CloudSeaFar": plain_sea_material("CloudSeaFar", dens * FAR_THIN)}
    for name, vox, box in (("CloudSea", VOX, SEA_BOX), ("CloudSeaMid", MID_VOX, MID_BOX), ("CloudSeaFar", FAR_VOX, FAR_BOX)):
        path = os.path.join(WORK, f"sea_{vox:g}m_{SEA_VERSION}.vdb")
        if not os.path.exists(path):
            make_sea(path, vox, box, plain=name != "CloudSea")
        ang, origin, _, _, w = sea_layout(box)
        vol = bpy.data.volumes.new(name)
        vol.filepath = path
        vol.materials.append(mats[name])
        o = bpy.data.objects.new(name, vol)
        bpy.context.collection.objects.link(o)
        o.rotation_euler = (0.0, 0.0, ang)
        end = origin + w * DRIFT
        keyed(o, name, {
            ("location", 0): [(0, float(origin[0])), (N, float(end[0]))],
            ("location", 1): [(0, float(origin[1])), (N, float(end[1]))],
            ("location", 2): [(k, level(k) - SEA_TOP) for k in range(N + 1)],
        })


# ------------------------------------------------------------------ drifting clouds
# (x0, y, length along the wind, width, base, top, number of puffs): one bank per lane, so clear air lies between
CL_BANKS = [(500.0, 5600.0, 3200.0, 1000.0, 2350.0, 2930.0, 14),
            (6200.0, 7400.0, 3600.0, 1200.0, 2400.0, 2960.0, 16),
            (2800.0, 9300.0, 3000.0, 1100.0, 2420.0, 2960.0, 14),
            (8000.0, 11500.0, 3800.0, 1400.0, 2400.0, 2960.0, 18),
            (4200.0, 14000.0, 4200.0, 1500.0, 2380.0, 2950.0, 20),
            (9000.0, 17000.0, 4400.0, 1600.0, 2420.0, 2960.0, 20),
            (1500.0, 20000.0, 4600.0, 1500.0, 2380.0, 2940.0, 20)]


def make_drift(path):
    """One period of the drifting clouds: a few banks, each a cluster of round puffs with a flat base and a
    cauliflower top, written as plain density. Everything repeats exactly every CL_PERIOD along x (the wind)."""
    import openvdb
    P = CL_PERIOD
    nx, ny, nz = int(round(P / CL_VOX)), int(round((CL_Y[1] - CL_Y[0]) / CL_VOX)), int(round((CL_Z[1] - CL_Z[0]) / CL_VOX))
    assert abs(nx * CL_VOX - P) < 1e-6
    x = (np.arange(nx) + 0.5) * CL_VOX
    y = CL_Y[0] + (np.arange(ny) + 0.5) * CL_VOX
    z = CL_Z[0] + (np.arange(nz) + 0.5) * CL_VOX
    X, Y, Z = np.meshgrid(x, y, z, indexing="ij")
    X, Y, Z = X.astype(np.float32), Y.astype(np.float32), Z.astype(np.float32)
    rng = np.random.default_rng(71)
    field = np.full(X.shape, -1.0, np.float32)
    floor = np.full(X.shape, 1e9, np.float32)                  # the base of the nearest bank
    for x0, yc, length, width, base, top, count in CL_BANKS:
        for i in range(count):
            u = (i + rng.uniform(0.2, 0.8)) / count
            px = x0 + u * length
            py = yc + rng.uniform(-0.5, 0.5) * width
            middle = 1.0 - (2 * u - 1) ** 2                    # taller in the middle of the bank
            ptop = base + (top - base) * (0.45 + 0.55 * middle * rng.uniform(0.75, 1.0))
            rh = rng.uniform(450.0, 800.0)
            rv = (ptop - base) * 0.75
            zc = base + (ptop - base) * 0.25
            dx = (X - px + P / 2) % P - P / 2
            sl = (np.abs(y - py) < rh * 1.3)
            if not sl.any():
                continue
            j0, j1 = np.argmax(sl), len(sl) - np.argmax(sl[::-1])
            d = 1.0 - np.sqrt((dx[:, j0:j1] / rh) ** 2 + ((Y[:, j0:j1] - py) / rh) ** 2 + ((Z[:, j0:j1] - zc) / rv) ** 2)
            better = d > field[:, j0:j1]
            field[:, j0:j1] = np.where(better, d, field[:, j0:j1])
            floor[:, j0:j1] = np.where(better, base, floor[:, j0:j1])
    # billows: the outline is pushed in and out by noise at four sizes (round heads, creases between)
    span_y = 16000.0 * math.ceil((CL_Y[1] - CL_Y[0]) / 16000.0)      # the noise lattice needs a whole number of cells
    push = np.zeros(X.shape, np.float32)
    for i, (cell, amp) in enumerate(((500.0, 0.42), (250.0, 0.30), (125.0, 0.18), (62.5, 0.09))):
        n = periodic_noise(np.random.default_rng(300 + i), X, Y - CL_Y[0], Z - CL_Z[0], cell, P, span_y,
                           int((CL_Z[1] - CL_Z[0]) / cell) + 1)
        push += amp * ((1 - np.abs(2 * n - 1)) - 0.5).astype(np.float32)
    dens = np.clip((field + push - 0.16) / 0.06, 0, 1)
    dens *= smoothstep(-40.0, 70.0, Z - floor)                               # flat base
    dens *= 1 - smoothstep(CL_Z[1] - 70.0, CL_Z[1] - 15.0, Z)               # and nothing above the limit
    dens = dens.astype(np.float32)
    tops = z[np.nonzero(dens.max(axis=(0, 1)) > 0.02)[0]]
    print(f"drifting clouds: {nx} x {ny} x {nz} voxels, {100.0 * (dens > 0.5).mean():.1f} % cloud, "
          f"highest cloud at {tops.max():.0f} m" if len(tops) else "drifting clouds: EMPTY")
    tiles = int(math.ceil((CL_X[1] - CL_X[0] + P) / P))
    grid = openvdb.FloatGrid()
    for i in range(tiles):
        grid.copyFromArray(dens, ijk=(i * nx, 0, 0), tolerance=0.01)
    grid.transform = openvdb.createLinearTransform(voxelSize=CL_VOX)
    grid.gridClass = openvdb.GridClass.FOG_VOLUME
    grid.name = "density"
    openvdb.write(path, grids=[grid])
    print("wrote", path, f"{os.path.getsize(path) / 1e6:.0f} MB")


def drift_clouds():
    """A few separate cloud banks that cross the picture from left to right as solid bodies: the grid slides
    exactly one period along x per loop and nothing inside it changes, so shapes carry over from frame to frame
    and frame N shows what frame 0 shows. The shader only cuts the field off at two fixed world x, both outside
    the picture (the grid's own ends are in different places at frame 0 and frame N)."""
    path = os.path.join(WORK, f"clouds_{CL_VOX:g}m_{CL_VERSION}.vdb")
    if not os.path.exists(path):
        make_drift(path)
    x0 = CL_X[0] - CL_PERIOD
    if ENV("MT_DRIFT_MESH", "0") != "0":
        drift_surface(path, x0)
        return
    m, nt = B.node_mat("Clouds")
    nt.nodes.clear()
    s = NT(nt)
    out = s.n("ShaderNodeOutputMaterial")
    vol = s.n("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1)
    vol.inputs["Anisotropy"].default_value = 0.5
    vol.inputs["Density Attribute"].default_value = ""
    xyz = s.n("ShaderNodeSeparateXYZ")
    s.put(xyz.inputs[0], s.n("ShaderNodeNewGeometry").outputs["Position"])
    shown = s.math("MULTIPLY", s.step(xyz.outputs["X"], CL_X[0], CL_X[0] + 800.0),
                   s.math("SUBTRACT", 1.0, s.step(xyz.outputs["X"], CL_X[1] - 800.0, CL_X[1])))
    held = s.n("ShaderNodeVolumeInfo").outputs["Density"]
    s.put(vol.inputs["Density"], s.math("MULTIPLY", s.math("MULTIPLY", held, shown), float(ENV("MT_DRIFT_DENSITY", "0.07"))))
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    v = bpy.data.volumes.new("Clouds")
    v.filepath = path
    v.materials.append(m)
    o = bpy.data.objects.new("Clouds", v)
    bpy.context.collection.objects.link(o)
    o.location = (x0, CL_Y[0], CL_Z[0])
    keyed(o, "Clouds", {("location", 0): [(0, x0), (N, x0 + CL_PERIOD)]})


def drift_surface(path, x0):
    """The drifting clouds as a surface: the outside of the cloud field as a mesh, shaded as soft white matter.
    A volume gives softer edges, but a moving volume is drawn with fresh sampling noise in every frame, and after
    denoising that shows as cloud that shimmers and re-forms (the fault of the old cloud sea). A surface is
    shaded the same way in every frame, so the clouds hold their shape exactly while they move."""
    v = bpy.data.volumes.new("CloudField")
    v.filepath = path
    src = bpy.data.objects.new("CloudField", v)
    bpy.context.collection.objects.link(src)
    me = bpy.data.meshes.new("Clouds")
    o = bpy.data.objects.new("Clouds", me)
    bpy.context.collection.objects.link(o)
    mod = o.modifiers.new("skin", "VOLUME_TO_MESH")
    mod.object = src
    mod.threshold = 0.5
    mod.resolution_mode = "GRID"
    mod.adaptivity = 0.0
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    made = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.remove(mod)
    o.data = made
    bpy.data.meshes.remove(me)
    bpy.data.objects.remove(src)
    made.polygons.foreach_set("use_smooth", np.ones(len(made.polygons), bool))
    made.update()
    print(f"cloud surface: {len(made.polygons) / 1e6:.2f}M faces")
    m, nt = B.node_mat("Clouds")
    nt.nodes.clear()
    s = NT(nt)
    out = s.n("ShaderNodeOutputMaterial")
    co = s.n("ShaderNodeTexCoord").outputs["Object"]          # moves with the clouds
    lumps = s.math("ADD", s.math("MULTIPLY", s.noise(co, 320.0, 3.0, 0.6), 1.0),
                   s.math("MULTIPLY", s.noise(co, 70.0, 3.0, 0.6, offset=(3.0, 7.0, 1.0)), 0.45))
    bump = s.n("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 1.0
    bump.inputs["Distance"].default_value = float(ENV("MT_DRIFT_BUMP", "60.0"))
    s.put(bump.inputs["Height"], lumps)
    white = (0.90, 0.92, 0.96, 1)
    diff = s.n("ShaderNodeBsdfDiffuse")
    diff.inputs["Color"].default_value = white
    s.put(diff.inputs["Normal"], bump.outputs[0])
    thru = s.n("ShaderNodeBsdfTranslucent")                   # light coming through: shadowed sides are not black
    thru.inputs["Color"].default_value = white
    s.put(thru.inputs["Normal"], bump.outputs[0])
    body = s.n("ShaderNodeMixShader")
    body.inputs["Fac"].default_value = float(ENV("MT_DRIFT_THRU", "0.35"))
    nt.links.new(diff.outputs[0], body.inputs[1])
    nt.links.new(thru.outputs[0], body.inputs[2])
    # soft outline: the cloud thins to nothing where it is seen edge-on; and it ends at two fixed world x
    lw = s.n("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    solid = s.math("SUBTRACT", 1.0, s.step(lw.outputs["Facing"], 0.72, 0.99))
    xyz = s.n("ShaderNodeSeparateXYZ")
    s.put(xyz.inputs[0], s.n("ShaderNodeNewGeometry").outputs["Position"])
    shown = s.math("MULTIPLY", s.step(xyz.outputs["X"], CL_X[0], CL_X[0] + 800.0),
                   s.math("SUBTRACT", 1.0, s.step(xyz.outputs["X"], CL_X[1] - 800.0, CL_X[1])))
    clear = s.n("ShaderNodeBsdfTransparent")
    mix = s.n("ShaderNodeMixShader")
    s.put(mix.inputs["Fac"], s.math("MULTIPLY", solid, shown))
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(body.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    made.materials.append(m)
    o.location = (x0, CL_Y[0], CL_Z[0])
    keyed(o, "Clouds", {("location", 0): [(0, x0), (N, x0 + CL_PERIOD)]})


# ------------------------------------------------------------------ banner cloud and wisps (a VDB per frame)
def banner():
    folder = BN.folder_for(WORK)
    only = ENV("MT_BANNER_FRAMES")                  # tests: "0,300,600" makes just those files
    need = [int(v) for v in only.split(",")] if only else list(range(N))
    missing = [k for k in need if not os.path.exists(BN.file_for(folder, k))]
    if missing:
        import subprocess
        jobs = int(ENV("MT_JOBS", "6"))
        script = os.path.join(HERE, "banner.py")
        if only:
            procs = [subprocess.Popen([bpy.app.binary_path, "-b", "--factory-startup", "--python", script, "--",
                                       WORK, str(k), str(k)], stdout=subprocess.DEVNULL) for k in missing]
        else:
            procs = [subprocess.Popen([bpy.app.binary_path, "-b", "--factory-startup", "--python", script, "--",
                                       WORK, str(j), str(N - 1), str(jobs)], stdout=subprocess.DEVNULL)
                     for j in range(jobs)]
        for p in procs:
            p.wait()
        print(f"banner: wrote {len(missing)} files to {folder}")
    vol = bpy.data.volumes.new("Banner")
    vol.filepath = BN.file_for(folder, need[0])
    if not only:
        vol.is_sequence = True
        vol.frame_duration = N
        vol.frame_start = 0
        vol.frame_offset = 0
        vol.sequence_mode = "REPEAT"
    vol.materials.append(cloud_material("Banner", float(ENV("MT_BANNER_DENSITY", "0.03"))))
    o = bpy.data.objects.new("Banner", vol)
    bpy.context.collection.objects.link(o)
    w, c = BN.axes()
    o.rotation_euler = (0.0, 0.0, math.atan2(w[1], w[0]))
    o.location = (T.HERO[0] + BN.A0 * w[0] + BN.C0 * c[0], T.HERO[1] + BN.A0 * w[1] + BN.C0 * c[1], BN.Z0)


# ------------------------------------------------------------------ sky, sun, haze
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
                      ("sun_rotation", math.radians(90.0 - SUN_AZ)), ("altitude", 4000.0),
                      ("air_density", 1.0), ("dust_density", 0.6), ("ozone_density", 1.5)):
        if hasattr(sk, attr):
            try:
                setattr(sk, attr, val)
            except Exception:  # noqa: BLE001
                pass
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = float(ENV("MT_SKY", "0.3"))
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(sk.outputs[0], bg.inputs["Color"])
    # What the camera sees is a painted gradient: deep alpine blue overhead, paler towards the horizon (the frame's
    # top edge is only some 13 degrees up, where a real sky is still pale). The physical sky still lights the scene.
    co = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(co.outputs["Generated"], sep.inputs[0])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    stops = [(0.0, (0.40, 0.58, 0.90)), (0.06, (0.16, 0.34, 0.80)), (0.17, (0.035, 0.12, 0.50)), (0.32, (0.012, 0.045, 0.27)), (1.0, (0.008, 0.03, 0.2))]
    el = ramp.color_ramp.elements
    while len(el) < len(stops):
        el.new(0.5)
    for e, (pos, col) in zip(el, stops):
        e.position = pos
        e.color = (*col, 1)
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    # optional thin cirrus streaks (off: MT_CIRRUS=0.4 turns them on; they looked drawn on)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(25.0))
    mp.inputs["Scale"].default_value = (1.6, 7.0, 34.0)
    nt.links.new(co.outputs["Generated"], mp.inputs["Vector"])
    cn = nt.nodes.new("ShaderNodeTexNoise")
    cn.inputs["Scale"].default_value = 1.0
    cn.inputs["Detail"].default_value = 7.0
    cn.inputs["Roughness"].default_value = 0.62
    cn.inputs["Distortion"].default_value = 1.1
    nt.links.new(mp.outputs[0], cn.inputs["Vector"])
    streak = nt.nodes.new("ShaderNodeMapRange")
    streak.interpolation_type = "SMOOTHSTEP"
    streak.inputs["From Min"].default_value, streak.inputs["From Max"].default_value = 0.52, 0.80
    streak.inputs["To Max"].default_value = float(ENV("MT_CIRRUS", "0.0"))
    nt.links.new(cn.outputs["Fac"], streak.inputs["Value"])
    where = nt.nodes.new("ShaderNodeMapRange")
    where.interpolation_type = "SMOOTHSTEP"
    where.inputs["From Min"].default_value, where.inputs["From Max"].default_value = 0.02, 0.12
    nt.links.new(sep.outputs["Z"], where.inputs["Value"])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(streak.outputs["Result"], mul.inputs[0])
    nt.links.new(where.outputs["Result"], mul.inputs[1])
    cir = nt.nodes.new("ShaderNodeMix")
    cir.data_type = "RGBA"
    nt.links.new(mul.outputs[0], cir.inputs[0])
    nt.links.new(ramp.outputs["Color"], cir.inputs[6])
    cir.inputs[7].default_value = (0.80, 0.88, 1.0, 1)
    seen = nt.nodes.new("ShaderNodeBackground")
    seen.inputs["Strength"].default_value = float(ENV("MT_SKY_SEEN", "1.0"))
    nt.links.new(cir.outputs[2], seen.inputs["Color"])
    lp = nt.nodes.new("ShaderNodeLightPath")
    mixs = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mixs.inputs["Fac"])
    nt.links.new(bg.outputs[0], mixs.inputs[1])
    nt.links.new(seen.outputs[0], mixs.inputs[2])
    nt.links.new(mixs.outputs[0], out.inputs["Surface"])
    print("sky:", sk.sky_type)
    sun = bpy.data.lights.new("Sun", "SUN")
    sun.energy = float(ENV("MT_SUN", "11.0"))
    sun.color = (1.0, 0.88, 0.74)
    sun.angle = math.radians(0.55)
    o = bpy.data.objects.new("Sun", sun)
    bpy.context.collection.objects.link(o)
    el, az = math.radians(SUN_EL), math.radians(SUN_AZ)
    to_sun = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
    o.rotation_euler = to_sun.to_track_quat("Z", "Y").to_euler()


def haze():
    """blue distance: a huge box of thin fog that only absorbs and glows (no scattering, so it costs little).
    Each rank of peaks is paler and bluer than the one in front; the far ranges melt into the horizon."""
    dist = float(ENV("MT_HAZE_KM", "60")) * 1000.0
    top = 5200.0
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, top / 2))
    o = bpy.context.object
    o.name = "Haze"
    o.scale = (700000.0, 700000.0, top)
    m, nt = B.node_mat("Haze")
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    ab = nt.nodes.new("ShaderNodeVolumeAbsorption")
    ab.inputs["Density"].default_value = 1.0 / dist
    ab.inputs["Color"].default_value = (0, 0, 0, 1)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.30, 0.50, 0.92, 1)
    em.inputs["Strength"].default_value = float(ENV("MT_HAZE_GLOW", "1.0")) / dist
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(ab.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Volume"])
    o.data.materials.append(m)
    o.visible_shadow = False
    o.visible_diffuse = o.visible_glossy = False


def build(res):
    B.clear()
    B.camera(CAM, (CAM_PITCH, 0, CAM_YAW), lens=LENS, clip_end=VIEW)
    bpy.context.scene.camera.data.clip_start = 5.0
    B.render_settings(res, engine="CYCLES", samples=int(ENV("MT_SAMPLES", "8")),
                      exposure=float(ENV("MT_EXPOSURE", "0.0")), look="AgX - Medium High Contrast",
                      motion_blur=False)
    c = bpy.context.scene.cycles
    c.volume_bounces = int(ENV("MT_BOUNCES", "2"))
    c.max_bounces = 6
    c.adaptive_threshold = float(ENV("MT_NOISE", "0.03"))
    bpy.context.scene.render.use_persistent_data = True      # keep the terrain and the cloud sea loaded between frames
    if hasattr(c, "volume_step_rate"):
        c.volume_step_rate = float(ENV("MT_STEP", "4.0"))
    if hasattr(c, "volume_max_steps"):
        c.volume_max_steps = 512
    sky()
    terrain()
    if ENV("MT_CLOUDS", "1") != "0":
        cloud_sea()
    if ENV("MT_DRIFT", "1") != "0":
        drift_clouds()
    if ENV("MT_BIRDS", "1") != "0":
        import birds
        birds.make(CAM, CAM_YAW, CAM_PITCH, keyed, N)
    if ENV("MT_BANNER", "0") != "0":      # off: the banner cloud and flank wisps did not look natural
        banner()
    haze()


if __name__ == "__main__":
    B.main(build)
