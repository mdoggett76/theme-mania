"""Carnival backdrop: the plan of the showground, as plain Python (no Blender, no numpy), in metres, Z up.

Import this from anywhere (inside or outside Blender) to put things on the ground or on the performers' walk paths.

The camera stands at CAM looking along +Y (into the showground), tilted up CAM_PITCH_UP degrees.

    x < 0 left, x > 0 right, y = distance into the picture.

Depth layers
    bank        y = 4 .. 14.6   a low grassy bank rising towards the camera (0.95 m at its crest): the nearest walking
                                lanes ("near", "near_back") run along the crest and the acts on the spot stand on its slope
    promenade   y = 12 .. 20    trodden sawdust path crossing the frame left to right: THE PERFORMERS WALK HERE
    forecourt   y = 20 .. 29    open ground with light poles, popcorn cart (left), ticket wagon, cage wagon (right)
    entrance    y = 28 .. 35    marquee arch with the CIRCUS sign (y = 28.5), porch, then the big top's front wall
    big top     centre TENT_C   38 m x 24 m, canvas 16 m high at the king poles
    midway      x = 12 .. 35, y = 30 .. 75   stalls in echelon on the right, leading to the carousel
    funfair     y = 60 .. 180   carousel, swing ride, helter-skelter, roller coaster, Ferris wheel, drop tower

Performers
    WALK_PATHS  looping walk paths. A walker's place at a frame is  walker_position(path, frame, phase):
                it moves at constant speed along the waypoints, `loops` times per N frames, and jumps from the last
                waypoint back to the first. Both ends are out of sight (off-frame or behind a wagon), so nothing pops.
    SPOTS       good places for somebody performing on the spot (juggler, acrobat, stilt walker).
    ground_height(x, y)  the height of the ground anywhere (it is the same function the ground mesh is built from).
    frame_xy(x, y, z)    where a point lands in the picture (0..1 across, 0..1 up), to check that something is in view.
"""
import math

N = 1200                      # frames per loop (40 s at 30 fps)
FPS = 30

# ------------------------------------------------------------------ camera
CAM = (0.0, -2.0, 2.6)
CAM_PITCH_UP = 7.0            # degrees above horizontal
CAM_LENS = 28.0               # mm on a 36 mm sensor, 16:9
SENSOR_W = 36.0

# ------------------------------------------------------------------ the big top
TENT_C = (-9.0, 47.0)         # centre of the tent
TENT_L = 14.0                 # length of the ridge (the four king poles stand along it, parallel to X)
TENT_R = 12.0                 # from the ridge out to the wall
TENT_EAVE = 4.6               # height of the wall
TENT_PEAK = 16.0              # height of the canvas at a king pole
ENTRANCE_X = TENT_C[0]        # the entrance is in the middle of the front wall
ENTRANCE_Y = TENT_C[1] - TENT_R          # y of the front wall (35.0)
ARCH_Y = 28.5                 # the free-standing marquee arch with the CIRCUS sign

# ------------------------------------------------------------------ the funfair (centres of the rides, on the ground)
CAROUSEL = (15.5, 66.0)
SWING_RIDE = (44.0, 90.0)
HELTER_SKELTER = (24.0, 104.0)
FERRIS_WHEEL = (-46.0, 150.0)
DROP_TOWER = (-74.0, 128.0)
COASTER_Y = (122.0, 144.0)    # the roller coaster: x = -33 .. 109, lift hill rising to the right, 54 m high

# ------------------------------------------------------------------ promenade
PROMENADE_Y = 16.0            # centre line of the performers' path
PROMENADE_HALF = 4.2          # half its width
PERFORMER_HEIGHT = 1.75


# ------------------------------------------------------------------ ground
def ground_height(x, y):
    """Height of the ground (m). Nearly level: a showground on a meadow, with shallow undulations that die away on
    the promenade so feet sit flat there."""
    h = (0.16 * math.sin(x * 0.083 + 0.6) * math.sin(y * 0.071 + 1.1)
         + 0.07 * math.sin(x * 0.21 + y * 0.17 + 2.0)
         + 0.03 * math.sin(x * 0.55 - y * 0.47))
    calm = min(1.0, abs(y - PROMENADE_Y) / 9.0)
    return h * (0.25 + 0.75 * calm) + bank_height(y)


BANK_TOP = 0.95               # the camera looks over a low grassy bank: its flat crest is this high ...
BANK_CREST_Y = 7.6            # ... as far as here, then it falls evenly to nothing at BANK_FOOT_Y
BANK_FOOT_Y = 14.6


def bank_height(y):
    """A low bank in the foreground, rising towards the camera. Performers on it stand nearer the camera, and so
    larger in the picture, with their feet still above the bottom edge. Its slope (7.5 degrees) is shallower than any
    sight line from the camera, so it hides nothing behind it."""
    t = min(max((BANK_FOOT_Y - y) / (BANK_FOOT_Y - BANK_CREST_Y), 0.0), 1.0)
    near = min(max((y + 2.0) / 5.0, 0.0), 1.0)                    # dies away again behind the bottom of the picture
    return BANK_TOP * t * near


# ------------------------------------------------------------------ walk paths
# waypoints are (x, y) on the ground; direction is only a description (the waypoints are already in walking order)
WALK_PATHS = {
    # on the crest of the bank, right in front of the camera: figures 25-28% of the frame height, feet 6% up the frame.
    # The picture is only 11 m wide here, so a walker crosses in about ten seconds.
    "near": dict(
        points=[(-9.5, 6.75), (-3.0, 6.6), (3.0, 6.85), (9.5, 6.7)],
        direction="left to right", loops=1,
        hidden="both ends are off-frame (the frame is 11 m wide at this depth)"),
    "near_back": dict(
        points=[(10.5, 8.0), (3.5, 7.9), (-3.0, 8.1), (-10.5, 7.95)],
        direction="right to left", loops=1,
        hidden="both ends are off-frame (the frame is 12 m wide at this depth)"),
    # nearest the camera: figures about 17% of the frame height
    "front": dict(
        points=[(-24.0, 12.6), (-11.0, 13.2), (-2.0, 12.7), (8.0, 13.4), (24.0, 12.9)],
        direction="left to right", loops=1,
        hidden="both ends are off-frame (the frame is 20 m wide at this depth)"),
    # the middle of the promenade: figures about 14%
    "middle": dict(
        points=[(27.0, 16.6), (12.0, 16.1), (0.0, 16.9), (-12.0, 16.2), (-27.0, 16.7)],
        direction="right to left", loops=1,
        hidden="both ends are off-frame (the frame is 24 m wide at this depth)"),
    # the back of the promenade: figures about 12%
    "back": dict(
        points=[(-29.0, 19.9), (-14.0, 19.4), (-3.0, 20.1), (9.0, 19.5), (29.0, 20.0)],
        direction="left to right", loops=1,
        hidden="both ends are off-frame (the frame is 28 m wide at this depth)"),
    # out from behind the circus wagon on the right, across the forecourt and away to the left: 9% growing to 14%
    "wagon": dict(
        points=[(17.0, 29.8), (12.6, 29.4), (11.2, 26.0), (10.6, 21.8), (3.0, 19.0), (-6.0, 18.2), (-16.0, 17.6),
                (-28.0, 17.8)],
        direction="from behind the cage wagon (right), round its left end, then away to the left", loops=1,
        hidden="starts behind the cage wagon, ends off-frame on the left"),
}

# the walkers the placeholder mannequins stand in for: (path, phase 0..1). Phase is the fraction of the path already
# walked at frame 0. Real performers can use the same list or any other phases.
WALKERS = [
    ("front", 0.20), ("front", 0.62),
    ("middle", 0.05), ("middle", 0.47), ("middle", 0.78),
    ("back", 0.33), ("back", 0.71),
    ("wagon", 0.12), ("wagon", 0.58),
]

# places to perform on the spot: (name, x, y, what suits it)
SPOTS = [
    ("juggler_left", -5.6, 10.8, "juggler; 19% of the frame height; on the bank, left of the entrance in the picture"),
    ("acrobats_right", 4.4, 10.8, "a pair of acrobats; 19%; on the bank, right of centre"),
    ("stilt_walker_right", 9.0, 18.4, "stilt walker or clown with balloons; 12% (a stilt walker reads taller)"),
    ("barker_at_arch", -5.6, 26.6, "ringmaster / barker in front of the right-hand pylon of the arch; 9%"),
]


def _lengths(points):
    seg = [math.hypot(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1]) for i in range(len(points) - 1)]
    return seg, sum(seg)


def path_length(name):
    return _lengths(WALK_PATHS[name]["points"])[1]


def path_point(name, u):
    """Position on a path at u = 0..1 of its length: returns (x, y, z on the ground, heading in radians from +X)."""
    pts = WALK_PATHS[name]["points"]
    seg, total = _lengths(pts)
    u = min(max(u, 0.0), 1.0)
    d = u * total
    for i, s in enumerate(seg):
        if d <= s or i == len(seg) - 1:
            t = min(d / s, 1.0)
            # round the corners a little: blend the heading over the last/first 1.2 m of neighbouring legs
            x = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t
            y = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t
            h = math.atan2(pts[i + 1][1] - pts[i][1], pts[i + 1][0] - pts[i][0])
            for j, at_end in ((i + 1, True), (i - 1, False)):
                if 0 <= j < len(seg):
                    near = (s - d) if at_end else d
                    if near < 1.2:
                        h2 = math.atan2(pts[j + 1][1] - pts[j][1], pts[j + 1][0] - pts[j][0])
                        dh = (h2 - h + math.pi) % (2 * math.pi) - math.pi
                        h += dh * 0.5 * (1 - near / 1.2)
            return x, y, ground_height(x, y), h
        d -= s


def walker_u(name, frame, phase=0.0, n=N):
    """How far along its path (0..1) a walker is at a frame."""
    return (frame / n * WALK_PATHS[name]["loops"] + phase) % 1.0


def walker_position(name, frame, phase=0.0, n=N):
    """(x, y, z, heading) of a walker at a frame. It jumps back to the start when u wraps from 1 to 0."""
    return path_point(name, walker_u(name, frame, phase, n))


def safe_phase(name, phase, n=N):
    """The phase nudged (by less than one frame of walking) so that the jump back to the start falls exactly half way
    between two frames: with a 180-degree shutter no motion-blur sample can then straddle the jump. Use this for
    anything keyed or driven from walker_u."""
    k = WALK_PATHS[name]["loops"]
    f_wrap = math.floor((1.0 - phase % 1.0) * n / k) + 0.5
    return (1.0 - f_wrap * k / n) % 1.0


def wrap_frames(name, phase, n=N):
    """the frames (ending in .5 when the phase came from safe_phase) at which a walker jumps back to the start"""
    k = WALK_PATHS[name]["loops"]
    first = ((1.0 - phase % 1.0) * n / k) % (n / k)
    return [first + j * n / k for j in range(k)]


def walking_speed(name, n=N):
    """metres per second"""
    return path_length(name) * WALK_PATHS[name]["loops"] / (n / FPS)


# ------------------------------------------------------------------ the picture
def frame_xy(x, y, z, aspect=16 / 9):
    """Where a world point lands in the picture: (0..1 from the left, 0..1 from the bottom, distance). Outside 0..1 is
    off-frame."""
    dx, dy, dz = x - CAM[0], y - CAM[1], z - CAM[2]
    p = math.radians(CAM_PITCH_UP)
    depth = dy * math.cos(p) + dz * math.sin(p)
    up = -dy * math.sin(p) + dz * math.cos(p)
    if depth <= 0:
        return None
    half_w = SENSOR_W / 2 / CAM_LENS
    return 0.5 + dx / depth / (2 * half_w), 0.5 + up / depth / (2 * half_w / aspect), depth


def figure_fraction(x, y, height=PERFORMER_HEIGHT):
    """How tall a standing figure at (x, y) is, as a fraction of the frame height."""
    z = ground_height(x, y)
    a, b = frame_xy(x, y, z), frame_xy(x, y, z + height)
    return b[1] - a[1]


if __name__ == "__main__":
    for nm, p in WALK_PATHS.items():
        fr = [figure_fraction(x, y) for x, y in p["points"]]
        ends = [frame_xy(x, y, ground_height(x, y) + 0.9)[0] for x, y in (p["points"][0], p["points"][-1])]
        print(f"{nm:7s} {path_length(nm):5.1f} m  {walking_speed(nm):.2f} m/s  figure {min(fr) * 100:.0f}-{max(fr) * 100:.0f}% "
              f"of frame height; ends at frame x = {ends[0]:.2f}, {ends[1]:.2f}")
    for nm, x, y, _ in SPOTS:
        print(f"{nm:20s} figure {figure_fraction(x, y) * 100:.0f}%  frame {frame_xy(x, y, 0.9)[:2]}")
