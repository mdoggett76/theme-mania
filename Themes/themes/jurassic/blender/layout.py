"""Jurassic backdrop: the map. Where the ground is, where the water is, where every plant clump and every animal goes.

Pure Python + numpy (no bpy), so it can be imported by scene.py inside Blender, by a dinosaur-rigging script, or by
plain Python for checks (run it: `python layout.py` prints every animal's place and its size in the frame).

Coordinates: metres. The camera stands at x = y = 0 on a knoll and looks along +Y (x = right, z = up).
Headings are degrees anticlockwise from +X seen from above: 0 = facing screen-right, 90 = facing away from the
camera, 180 = facing screen-left, 270 = facing the camera.

What a dinosaur script needs
----------------------------
ground_h(x, y)                 ground height (floats or numpy arrays). Feet go here.
WATER_Z, water_depth(x, y)     the pool / river surface level and how deep the water is at a point (<= 0 on land)
CAMERA, SUN                    the fixed camera and the sun direction (for matching light on test renders)
STAND_TREES                    the tall araucarias the sauropods feed from (trunk position, crown base / top)
DIPLODOCUS                     six herd members: pose, where the feet are, heading, and for the reared ones the
                               point in the foliage their mouth reaches (feed_point) and its height
WALKS                          closed walking circuits for the Stegosaurus and Triceratops, see below
walk_pose(walk, frame, phase)  -> x, y, z, heading_deg, slope_deg for an animal on a circuit at a frame
SMALL_ANIMAL_SLOTS             optional: spots for a few small, distant animals
PTEROSAUR_SLOTS                optional: closed flight circuits high over the far meadow
screen(x, y, z)                -> (sx, sy, distance): where a point lands in the frame (0..1 from left / from bottom)

How the walkers loop without popping
------------------------------------
Each species walks a CLOSED circuit whose hidden end is out of sight (the Stegosaurus turn round beyond the left edge
of the frame, the Triceratops behind the forest wing on the right). A circuit takes `period_loops` whole loops of
the film to walk (3 or 4 x 1,200 frames), and carries exactly that many animals, spaced evenly (phase = i /
period_loops). After one loop every animal stands exactly where the next one stood at frame 0, so frame 1200 equals
frame 0 PROVIDED the animals on one circuit are identical (same model, same size, same markings) and their walk
cycle is tied to distance walked (walk_pose's `dist` output) rather than to time.
"""
import math

import numpy as np

N = 1200                       # frames per loop
FPS = 30
LOOP_SECONDS = N / FPS

# ------------------------------------------------------------------ camera and sun
EYE = 2.2                      # camera height above the knoll top
CAMERA = dict(x=0.0, y=0.0, z=None, pitch_deg=91.5, yaw_deg=0.0, lens=28.0, sensor=36.0, aspect=16 / 9)
SUN = dict(elevation_deg=24.0, azimuth_deg=196.0)        # where the sun IS, anticlockwise from +X: to the left, a little behind the camera, low
WATER_Z = -0.40


# ------------------------------------------------------------------ smooth noise (deterministic, numpy)
_LAT = {}


def _lattice(seed):
    if seed not in _LAT:
        _LAT[seed] = np.random.RandomState(1000 + seed).rand(128, 128)
    return _LAT[seed]


def vnoise(x, y, seed=0):
    """smooth value noise, 0..1, one lattice cell per unit"""
    lat = _lattice(seed)
    x, y = np.asarray(x, float), np.asarray(y, float)
    xi, yi = np.floor(x), np.floor(y)
    fx, fy = x - xi, y - yi
    fx, fy = fx * fx * fx * (fx * (fx * 6 - 15) + 10), fy * fy * fy * (fy * (fy * 6 - 15) + 10)
    xi, yi = xi.astype(np.int64) % 128, yi.astype(np.int64) % 128
    x1, y1 = (xi + 1) % 128, (yi + 1) % 128
    return (lat[xi, yi] * (1 - fx) * (1 - fy) + lat[x1, yi] * fx * (1 - fy)
            + lat[xi, y1] * (1 - fx) * fy + lat[x1, y1] * fx * fy)


def fbm(x, y, wavelength, octaves=3, seed=0, gain=0.5):
    """fractal noise, about 0..1, coarsest wavelength in metres"""
    x, y = np.asarray(x, float), np.asarray(y, float)
    out, amp, tot, wl = 0.0, 1.0, 0.0, float(wavelength)
    for o in range(octaves):
        out = out + amp * vnoise(x / wl + 17.3 * o, y / wl - 9.1 * o, seed + o)
        tot += amp
        amp *= gain
        wl /= 2.03
    return out / tot


def smoothstep(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ polylines
def _dense(points, closed, step=0.5):
    """Catmull-Rom spline through the waypoints, resampled every `step` metres. Returns (xy[n,2], cumulative s[n])."""
    p = np.asarray(points, float)
    n = len(p)
    out = []
    segs = n if closed else n - 1
    for i in range(segs):
        if closed:
            p0, p1, p2, p3 = p[(i - 1) % n], p[i], p[(i + 1) % n], p[(i + 2) % n]
        else:
            p0, p1, p2, p3 = p[max(i - 1, 0)], p[i], p[i + 1], p[min(i + 2, n - 1)]
        t = np.linspace(0, 1, 24, endpoint=False)[:, None]
        out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                          + (-p0 + 3 * p1 - 3 * p2 + p3) * t * t * t))
    q = np.vstack(out + [p[0:1] if closed else p[-1:]])
    d = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(q, axis=0).T))])
    s = np.arange(0.0, d[-1], step)
    xy = np.stack([np.interp(s, d, q[:, 0]), np.interp(s, d, q[:, 1])], axis=1)
    return xy, s, d[-1]


def dist_to(xy_line, x, y, chunk=20000):
    """distance from points (x, y) to a dense polyline; also returns the index of the nearest polyline point"""
    x, y = np.atleast_1d(np.asarray(x, float)), np.atleast_1d(np.asarray(y, float))
    shape = x.shape
    x, y = x.ravel(), y.ravel()
    dmin, imin = np.empty(x.size), np.empty(x.size, np.int64)
    for a in range(0, x.size, chunk):
        d2 = (x[a:a + chunk, None] - xy_line[None, :, 0]) ** 2 + (y[a:a + chunk, None] - xy_line[None, :, 1]) ** 2
        i = d2.argmin(axis=1)
        imin[a:a + chunk] = i
        dmin[a:a + chunk] = np.sqrt(d2[np.arange(i.size), i])
    return dmin.reshape(shape), imin.reshape(shape)


# ------------------------------------------------------------------ water: a pool in the right foreground, fed by a river
RIVER = [(78, 6), (50, 19), (31, 29), (21, 36), (24, 46), (34, 58), (41, 72), (47, 86), (54, 100), (64, 118), (76, 138)]
RIVER_HALF_WIDTH = 2.3
POOL = dict(x=12.5, y=36.0, rx=14.0, ry=7.4, turn_deg=6.0)
_RIVER_XY, _RIVER_S, _RIVER_LEN = _dense(RIVER, False, 1.0)


def _pool_r(x, y):
    """elliptical radius: < 1 inside the pool"""
    a = math.radians(POOL["turn_deg"])
    dx, dy = np.asarray(x, float) - POOL["x"], np.asarray(y, float) - POOL["y"]
    u, v = dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) + dy * math.cos(a)
    return np.sqrt((u / POOL["rx"]) ** 2 + (v / POOL["ry"]) ** 2)


def water_edge_dist(x, y):
    """metres to the nominal water's edge: negative inside the pool / river, positive on land (approximate)"""
    x, y = np.asarray(x, float), np.asarray(y, float)
    x, y = np.broadcast_arrays(x, y)
    d = dist_to(_RIVER_XY, x, y)[0].reshape(x.shape)
    wob = 1.0 + 0.9 * (fbm(x, y, 9.0, 2, 31) - 0.5)                 # banks wander
    river = d - RIVER_HALF_WIDTH * wob
    pool = (_pool_r(x, y) - 1.0 * (0.92 + 0.3 * (fbm(x, y, 7.0, 2, 33) - 0.5))) * 0.5 * (POOL["rx"] + POOL["ry"]) * 0.7
    e = np.minimum(river, pool)
    return e if e.ndim else float(e)


# ------------------------------------------------------------------ the ground
def _land(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    r = np.hypot(x, y)
    far = smoothstep(160.0, 700.0, r)
    und = 2.4 * (fbm(x, y, 70.0, 3, 1) - 0.5) + 0.5 * (fbm(x, y, 17.0, 2, 4) - 0.5)       # gentle swells
    h = und * (1.0 + 2.5 * far)
    h = h + 3.0 * np.exp(-(x * x + (y + 3.0) ** 2) / (2 * 12.0 ** 2))                      # the camera's knoll
    h = h + 0.9 * np.exp(-((x + 16.0) ** 2 + (y - 80.0) ** 2) / (2 * 28.0 ** 2))          # the feeding stand's rise
    h = h + 1.6 * np.exp(-((x + 46.0) ** 2 + (y - 120.0) ** 2) / (2 * 40.0 ** 2))         # a swell, left middle distance
    # the meadow's far side: a terrace rising to the wooded ridge, then hills
    edge = y + 60.0 * (fbm(x, y, 260.0, 2, 6) - 0.5) - 0.12 * np.abs(x)
    h = h + 4.0 * smoothstep(270.0, 400.0, edge) + 12.0 * smoothstep(400.0, 800.0, edge)
    hills = smoothstep(600.0, 2600.0, r)
    h = h + hills * (10.0 + 200.0 * fbm(x, y, 1100.0, 4, 8) ** 1.6)
    return h


def ground_h(x, y):
    """ground height in metres at (x, y); floats or numpy arrays"""
    x, y = np.asarray(x, float), np.asarray(y, float)
    h = _land(x, y)
    e = water_edge_dist(x, y)
    live = smoothstep(118.0, 104.0, y) * smoothstep(-20.0, 0.0, y)              # the river ends inside the forest wing
    near = smoothstep(26.0, 4.0, e) * live                                       # flatten the land towards the banks
    h = h * (1 - near) + near * (WATER_Z + 0.42 + 0.35 * (fbm(x, y, 13.0, 2, 12) - 0.3))
    bed = smoothstep(2.2, -1.6, e) * live                                        # the bank slopes into the bed
    h = h * (1 - bed) + bed * (WATER_Z - 0.55)
    return h if h.ndim else float(h)


def water_depth(x, y):
    """depth of water at a point (metres, positive = under water)"""
    d = WATER_Z - np.asarray(ground_h(x, y))
    return d if d.ndim else float(d)


CAMERA["z"] = ground_h(0.0, 0.0) + EYE


# ------------------------------------------------------------------ the frame
def screen(x, y, z):
    """(sx, sy, distance): sx 0..1 from the left edge, sy 0..1 from the bottom edge; outside 0..1 = out of frame"""
    c = CAMERA
    dx, dy, dz = np.asarray(x, float) - c["x"], np.asarray(y, float) - c["y"], np.asarray(z, float) - c["z"]
    p = math.radians(c["pitch_deg"] - 90.0)                 # camera tilted up by p
    fwd = dy * math.cos(p) + dz * math.sin(p)
    up = -dy * math.sin(p) + dz * math.cos(p)
    k = c["lens"] / c["sensor"]                              # tan(half width) = 0.5 / k
    sx = 0.5 + k * dx / fwd
    sy = 0.5 + k * c["aspect"] * up / fwd
    return sx, sy, np.sqrt(dx * dx + dy * dy + dz * dz)


def frame_size(height_m, length_m, dist):
    """(share of frame height, share of frame width) of something height_m tall and length_m long, side on, at dist"""
    k = CAMERA["lens"] / CAMERA["sensor"]
    return height_m * k * CAMERA["aspect"] / dist, length_m * k / dist


# ------------------------------------------------------------------ the feeding stand: very tall araucarias
# crown_base = lowest foliage; the reared sauropods' mouths reach 12.5 - 14 m, inside the lower crown
STAND_TREES = [
    dict(name="A1", kind="araucaria", x=-22.0, y=75.0, height=23.0, crown_base=11.5, crown_radius=5.2, seed=1),
    dict(name="A2", kind="araucaria", x=-7.0, y=73.5, height=25.5, crown_base=12.2, crown_radius=5.6, seed=2),
    dict(name="A3", kind="araucaria", x=-14.0, y=84.0, height=27.0, crown_base=12.8, crown_radius=5.8, seed=3),
    dict(name="A4", kind="umbrella", x=-29.0, y=87.0, height=21.0, crown_base=15.0, crown_radius=5.0, seed=4),
    dict(name="A5", kind="umbrella", x=-2.5, y=89.0, height=23.0, crown_base=16.5, crown_radius=5.5, seed=5),
    dict(name="A6", kind="araucaria", x=-36.0, y=97.0, height=24.0, crown_base=12.0, crown_radius=5.2, seed=6),
    dict(name="A7", kind="araucaria", x=38.0, y=140.0, height=25.0, crown_base=12.2, crown_radius=5.4, seed=7),   # D3's tree: far right, clear of the volcano
]
for _t in STAND_TREES:
    _t["z"] = ground_h(_t["x"], _t["y"])

# ------------------------------------------------------------------ the Diplodocus herd
# Sizes: adult 26 m nose to tail, 4.5 m at the hip. Reared: hind feet and tail on the ground, body raised about 50
# degrees, neck up; the mouth is REAR_REACH ahead of the hind feet (horizontally) and 12.5 - 14.5 m up.
# For "reared", (x, y) is the midpoint between the HIND FEET. For "standing", (x, y) is the middle of the body (hips
# to shoulders). feed_point is where the mouth goes (world x, y, z); feed_height is its height above the ground.
REAR_REACH = 8.8          # was 6.3 for the stand-ins; the real model rears less steeply, so its mouth is further forward


def _reared(name, x, y, heading, tree, feed_h, note, reach=REAR_REACH):
    """x, y, heading as first laid out for a 6.3 m reach: the feed point stays there and the animal steps back"""
    a = math.radians(heading)
    fx, fy = x + 6.3 * math.cos(a), y + 6.3 * math.sin(a)
    x, y = fx - reach * math.cos(a), fy - reach * math.sin(a)
    g = ground_h(x, y)
    return dict(name=name, species="diplodocus", pose="reared", x=x, y=y, z=g, heading_deg=heading, scale=1.0, reach=reach,
                feeds_from=tree, feed_point=(fx, fy, ground_h(fx, fy) + feed_h), feed_height=feed_h, note=note)


def _standing(name, x, y, heading, scale, neck, note):
    return dict(name=name, species="diplodocus", pose="standing", x=x, y=y, z=ground_h(x, y), heading_deg=heading,
                scale=scale, neck=neck, note=note)


DIPLODOCUS = [
    _reared("D1", -30.5, 74.5, 5.0, "A1", 14.3, "left of the stand, side on, facing right; fore feet against A1's trunk"),
    _reared("D2", 1.5, 72.5, 178.0, "A2", 13.6, "right of the stand, side on, facing left; mirrors D1"),
    _reared("D3", 42.25, 147.36, 240.0, "A7", 13.6, "far right, beyond the Triceratops lanes and in front of the forest wing, facing"
            " left and towards the camera; placed so that its tree stands clear of the volcano's right flank"),
    _standing("D4", -62.0, 114.0, 192.0, 1.0, "raised 35 deg, swinging slowly", "far left and well behind D1, seen over D1's tail"
              " (keep it on the spot or within 2 m: it does not leave the frame)"),
    _standing("D5", 14.0, 120.0, 170.0, 0.92, "low, browsing tree ferns", "behind and right of the stand, below the volcano"),
    _standing("D6", -11.0, 65.0, 35.0, 0.55, "raised 55 deg, looking up at the adults", "a juvenile in front of the stand"),
]

# ------------------------------------------------------------------ walking circuits
# waypoints are (x, y); the circuit is closed (the last point joins the first) and smoothed with a spline.
# direction: the order of the waypoints. period_loops: whole film loops for one lap. animals: evenly spaced phases.
WALKS = {
    "stegosaurus": dict(
        species="stegosaurus", length_m_animal=8.0, height_m_animal=3.5, period_loops=3,
        waypoints=[(-60, 38), (-30, 34), (-14, 34.5), (-6.5, 40), (-6, 49), (-12, 55.5), (-26, 57), (-46, 56),
                   (-62, 52), (-68, 45)],
        animals=[dict(name="S1", phase=0.05), dict(name="S2", phase=0.05 + 1 / 3), dict(name="S3", phase=0.05 + 2 / 3)],
        hidden="the turn at the left (x < -45) is beyond the left edge of the frame",
        note="in from the left along the near lane (35 m from the camera), round in front of the herd, back out to "
             "the left along the far lane (56 m)"),
    "triceratops": dict(
        species="triceratops", length_m_animal=8.5, height_m_animal=3.0, period_loops=4,
        waypoints=[(50, 123), (40, 115), (31, 104), (24, 88), (20, 71), (14, 58), (8.5, 51), (12.5, 47.6), (18.5, 49.5),
                   (23, 56), (28, 67), (33, 84), (38, 99), (48, 113), (63, 119), (71, 124), (63, 128)],
        animals=[dict(name="T1", phase=0.02), dict(name="T2", phase=0.27), dict(name="T3", phase=0.52),
                 dict(name="T4", phase=0.77)],
        hidden="the turn at the far end (x > 45, y > 108) is behind the forest wing on the right",
        note="out from behind the forest wing, down between the herd and the river to the pool's edge, round, and "
             "back up beside the river"),
}
for _w in WALKS.values():
    _w["xy"], _w["s"], _w["length_m"] = _dense(_w["waypoints"], True, 0.25)
    _w["speed_mps"] = _w["length_m"] / (_w["period_loops"] * LOOP_SECONDS)


def walk_pose(walk, frame, phase=0.0, ahead=0.0):
    """Place an animal on a circuit. walk: a WALKS entry (or its key). Returns a dict: x, y, z (ground under the
    middle of the animal), heading_deg, slope_deg (nose up positive), dist (metres walked along the lap, for the
    walk cycle), lap (0..1). `ahead` shifts the sample point along the path in metres (for placing feet)."""
    w = WALKS[walk] if isinstance(walk, str) else walk
    L = w["length_m"]
    lap = (phase + frame / (N * w["period_loops"])) % 1.0
    d = (lap * L + ahead) % L
    xy, s = w["xy"], w["s"]

    def at(dd):
        dd = dd % L
        return (float(np.interp(dd, s, xy[:, 0], period=L)), float(np.interp(dd, s, xy[:, 1], period=L)))
    x, y = at(d)
    half = 0.5 * w["length_m_animal"] * 0.5
    (xa, ya), (xb, yb) = at(d - half), at(d + half)
    za, zb = ground_h(xa, ya), ground_h(xb, yb)
    heading = math.degrees(math.atan2(yb - ya, xb - xa))
    slope = math.degrees(math.atan2(zb - za, math.hypot(xb - xa, yb - ya)))
    return dict(x=x, y=y, z=0.5 * (za + zb), heading_deg=heading, slope_deg=slope, dist=d, lap=lap)


# ------------------------------------------------------------------ optional extras
SMALL_ANIMAL_SLOTS = [          # small bipeds (1 - 3 m long) grazing far out on the meadow; standing, heads bobbing
    dict(name="far_herd_a", x=-64.0, y=176.0, heading_deg=20.0, count=5, spread_m=14.0),
    dict(name="far_herd_b", x=22.0, y=205.0, heading_deg=200.0, count=4, spread_m=12.0),
    dict(name="by_the_river", x=58.0, y=152.0, heading_deg=250.0, count=3, spread_m=8.0),
]
for _s in SMALL_ANIMAL_SLOTS:
    _s["z"] = ground_h(_s["x"], _s["y"])

PTEROSAUR_SLOTS = [             # closed gliding circuits (ellipses): centre, radii, height above sea level 0, laps per loop
    dict(name="circling_left", cx=-90.0, cy=420.0, cz=95.0, rx=170.0, ry=90.0, laps_per_loop=1, phase=0.1, clockwise=False),
    dict(name="circling_right", cx=160.0, cy=620.0, cz=150.0, rx=210.0, ry=110.0, laps_per_loop=1, phase=0.6, clockwise=True),
    dict(name="high_far", cx=20.0, cy=1100.0, cz=330.0, rx=320.0, ry=160.0, laps_per_loop=1, phase=0.35, clockwise=False),
]


def pterosaur_pose(slot, frame):
    a = 2 * math.pi * (slot["phase"] + slot["laps_per_loop"] * frame / N) * (-1 if slot["clockwise"] else 1)
    x, y = slot["cx"] + slot["rx"] * math.cos(a), slot["cy"] + slot["ry"] * math.sin(a)
    dx, dy = -slot["rx"] * math.sin(a), slot["ry"] * math.cos(a)
    if slot["clockwise"]:
        dx, dy = -dx, -dy
    return dict(x=x, y=y, z=slot["cz"], heading_deg=math.degrees(math.atan2(dy, dx)))


# ------------------------------------------------------------------ worn trails (where the walkers walk) and clumps
EXTRA_TRAILS = [[(-3, 9), (-6, 20), (-10, 29), (-13, 35)], [(-12, 55.5), (-13, 62), (-16, 70)]]
_TRAIL_XY = np.vstack([w["xy"][::4] for w in WALKS.values()] + [_dense(t, False, 1.0)[0] for t in EXTRA_TRAILS])


def trail(x, y):
    """0..1: how worn the ground is (1 = bare trodden soil in the middle of a trail)"""
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
    d = dist_to(_TRAIL_XY, x, y)[0].reshape(x.shape)
    wob = 0.55 + 0.9 * fbm(x, y, 6.0, 2, 21)
    t = smoothstep(1.5 * wob, 0.3 * wob, d) * (0.2 + 0.8 * smoothstep(0.3, 0.62, fbm(x, y, 19.0, 2, 22) + 0.2))
    return t if np.ndim(t) else float(t)


# Forest: the wing on the right that hides the Triceratops' turn (and the river's far end), a wing on the left in the
# middle distance, and the wooded ridge across the back. Each is (x0, x1, y0, y1, trees).
FOREST_BLOCKS = [
    dict(name="right_wing", x0=41.0, x1=150.0, y0=90.0, y1=112.0, trees=190, understory=True),
    dict(name="right_wing_back", x0=56.0, x1=190.0, y0=112.0, y1=160.0, trees=170, understory=False),
    dict(name="left_wing", x0=-190.0, x1=-78.0, y0=136.0, y1=170.0, trees=85, understory=True),
    dict(name="ridge", x0=-600.0, x1=600.0, y0=340.0, y1=600.0, trees=0, understory=False),
]
# plant clumps in the open: (x, y, radius, what)
CLUMPS = [
    dict(name="near_left", x=-10.5, y=12.5, r=3.2, kind="frame"),         # tree fern + cycads at the left edge, close
    dict(name="pool_reeds", x=27.5, y=40.5, r=4.0, kind="horsetails"),
    dict(name="pool_left", x=-2.5, y=33.5, r=2.2, kind="horsetails"),
    dict(name="mid_left", x=-47.0, y=70.0, r=7.0, kind="ferns_cycads"),
    dict(name="stand_under", x=-17.0, y=81.0, r=12.0, kind="understory"),
    dict(name="mid_right", x=33.0, y=75.0, r=4.0, kind="ferns_cycads"),
    dict(name="far_mid", x=-6.0, y=150.0, r=9.0, kind="grove"),
    dict(name="far_right", x=30.0, y=176.0, r=10.0, kind="grove"),
    dict(name="far_left", x=-118.0, y=205.0, r=11.0, kind="grove"),
    dict(name="far_a", x=64.0, y=250.0, r=12.0, kind="grove"),
    dict(name="far_b", x=-40.0, y=285.0, r=14.0, kind="grove"),
    dict(name="far_c", x=150.0, y=300.0, r=14.0, kind="grove"),
    dict(name="far_d", x=-190.0, y=300.0, r=14.0, kind="grove"),
]


def herd_dist(x, y):
    """metres from (x, y) to the nearest sauropod's line on the ground (body, and the tail of a rearing one)"""
    x, y = np.atleast_1d(np.asarray(x, float)), np.atleast_1d(np.asarray(y, float))
    d = np.full(x.shape, 1e9)
    for a in DIPLODOCUS:
        ang = math.radians(a["heading_deg"])
        sc = a.get("scale", 1.0)
        for k in np.arange(-4.0, 5.1, 1.5) if a["pose"] == "standing" else np.arange(-13.0, 4.1, 1.5):
            d = np.minimum(d, np.hypot(x - (a["x"] + k * sc * math.cos(ang)), y - (a["y"] + k * sc * math.sin(ang))))
    return d


def trample(x, y):
    """0..1: how flattened the grass is where the herd stands and shuffles (1 = trodden short)"""
    return smoothstep(3.6, 1.2, herd_dist(x, y) + 1.6 * (fbm(x, y, 5.0, 2, 33) - 0.5))


def keep_clear(x, y):
    """metres to the nearest thing plants must not grow on: the walkers' lanes, the herd, the water (>= 0)"""
    x, y = np.atleast_1d(np.asarray(x, float)), np.atleast_1d(np.asarray(y, float))
    d = np.full(x.shape, 1e9)
    for w in WALKS.values():
        d = np.minimum(d, dist_to(w["xy"][::4], x, y)[0] - 2.8)
    for a in DIPLODOCUS:
        ang = math.radians(a["heading_deg"])
        for k in (-13.0, -8.0, -3.0, 2.0, 7.0) if a["pose"] == "standing" else (-12.0, -8.0, -4.0, 0.0, 4.0):
            cx, cy = a["x"] + k * a.get("scale", 1.0) * math.cos(ang), a["y"] + k * a.get("scale", 1.0) * math.sin(ang)
            d = np.minimum(d, np.hypot(x - cx, y - cy) - 3.0)
    d = np.minimum(d, np.asarray(water_edge_dist(x, y)) - 0.3)
    return np.maximum(d, 0.0)


# ------------------------------------------------------------------ report
def report():
    c = CAMERA
    print(f"camera at (0, 0, {c['z']:.2f}), lens {c['lens']} mm, pitch {c['pitch_deg']} (90 = level); sun elevation "
          f"{SUN['elevation_deg']}, azimuth {SUN['azimuth_deg']}; water level {WATER_Z}")
    print("\nDiplodocus herd:")
    for a in DIPLODOCUS:
        top = a.get("feed_height", 4.5 * a["scale"] + 1.5)
        sx, sy, dist = screen(a["x"], a["y"], a["z"])
        tx, ty, _ = screen(a["x"], a["y"], a["z"] + top)
        fh, fw = frame_size(top, 26.0 * a["scale"] * (0.55 if a["pose"] == "reared" else 1.0), dist)
        print(f"  {a['name']} {a['pose']:8s} at ({a['x']:6.1f}, {a['y']:6.1f}) heading {a['heading_deg']:5.1f}  "
              f"{dist:5.1f} m away  screen x {sx:4.2f}, feet y {sy:4.2f}, top y {ty:4.2f}  "
              f"{fh * 100:4.1f}% of frame height ({fh * 1440:.0f} px at 1440p)"
              + (f"  mouth at {tuple(round(v, 1) for v in a['feed_point'])} in {a['feeds_from']}" if a["pose"] == "reared" else ""))
    for key, w in WALKS.items():
        print(f"\n{key}: lap {w['length_m']:.0f} m in {w['period_loops']} loops = {w['speed_mps']:.2f} m/s, "
              f"{len(w['animals'])} animals {w['length_m'] / len(w['animals']):.0f} m apart")
        vis = []
        for f in range(0, N * w["period_loops"], 10):
            p = walk_pose(w, f, 0.0)
            sx, sy, dist = screen(p["x"], p["y"], p["z"] + 1.5)
            if -0.02 < sx < 1.02:
                vis.append(dist)
        fh, fw = frame_size(w["height_m_animal"], w["length_m_animal"], min(vis))
        fh2, fw2 = frame_size(w["height_m_animal"], w["length_m_animal"], max(vis))
        print(f"  inside the frame's width for {len(vis) * 10 / (N * w['period_loops']) * 100:.0f}% of a lap; nearest "
              f"{min(vis):.0f} m ({fw * 100:.0f}% of frame width, {fh * 100:.0f}% of height), farthest {max(vis):.0f} m "
              f"({fw2 * 100:.0f}% x {fh2 * 100:.0f}%)")
    # closest approach between the two circuits and to the water
    a, b = WALKS["stegosaurus"]["xy"], WALKS["triceratops"]["xy"]
    d = np.sqrt(((a[::4, None, :] - b[None, ::4, :]) ** 2).sum(-1)).min()
    print(f"\nclosest the two circuits come to each other: {d:.1f} m")
    for key, w in WALKS.items():
        print(f"{key}: deepest water on the lane {max(0.0, float(np.max(water_depth(w['xy'][:, 0], w['xy'][:, 1])))):.2f} m; "
              f"steepest slope {max(abs(walk_pose(w, f)['slope_deg']) for f in range(0, N * w['period_loops'], 20)):.1f} deg")


if __name__ == "__main__":
    report()
