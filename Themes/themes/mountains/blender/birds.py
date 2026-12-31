"""A few large soaring birds for the Mountains backdrop (alpine vultures / eagles): a pair circling to the left
of the peak and a loose group of three further off to the right. All made here, nothing downloaded.

Each bird is one mesh: a body, a fanned tail and two wings in two parts (arm and hand, the hand ending in five
spread primary feathers). Its wing movement is two shape keys (wings up, wings down) on top of the gliding pose.

Flight: each bird follows a closed, level-ish circuit twice per loop, so it is in the same place at frame N as
at frame 0. It points along its path, banks into the turn by the angle its speed and turn radius call for
(tan(bank) = v^2 / (r g)), rises and sinks a few metres, and mostly glides: a few slow wingbeats (one beat = 24
frames, a whole number per loop) come in short bursts at set moments of the loop.
"""
import math

import bpy
import numpy as np
from mathutils import Matrix

TAU = 2 * math.pi
BEAT = 24                      # frames per wingbeat: 0.8 s, slow enough not to strobe at 30 fps without blur
SPAN = 2.9                     # wingspan, metres

# circuits: (ahead, to the right, up) of the camera in metres for the centre, then radius along / across the
# view, phase (turns), direction (+1 anticlockwise from above), height swing, and when it flaps (loop fractions)
BIRDS = [
    dict(c=(110.0, -27.0, 7.0), r=(36.0, 20.0), ph=0.00, turn=1, bob=2.5, flaps=(0.18, 0.71)),
    dict(c=(122.0, -20.0, 11.0), r=(32.0, 18.0), ph=0.45, turn=1, bob=2.0, flaps=(0.45,)),
    dict(c=(190.0, 70.0, 22.0), r=(42.0, 24.0), ph=0.10, turn=-1, bob=3.0, flaps=(0.30, 0.83)),
    dict(c=(202.0, 78.0, 29.0), r=(36.0, 21.0), ph=0.47, turn=-1, bob=2.5, flaps=(0.62,)),
    dict(c=(182.0, 64.0, 16.0), r=(46.0, 26.0), ph=0.78, turn=-1, bob=3.0, flaps=(0.05, 0.55)),
]
LAPS = 2                       # circuits per loop


def wing_points(a_arm, a_hand):
    """the left wing's outline stations for a pose: arm raised by a_arm, hand by a further a_hand (radians).
    Returns the vertices (x forward, y left, z up) and quads."""
    # spanwise stations: (y, leading edge x, trailing edge x)
    arm = [(0.10, 0.20, -0.30), (0.40, 0.25, -0.31), (0.72, 0.27, -0.27)]
    hand = [(0.72, 0.27, -0.27), (1.00, 0.22, -0.25), (1.18, 0.15, -0.21)]
    wrist_y = 0.72

    def place(y, x, part):
        if part == "arm":
            d = y - 0.10
            return (x, 0.10 + d * math.cos(a_arm), 0.05 + d * math.sin(a_arm))
        wy = 0.10 + (wrist_y - 0.10) * math.cos(a_arm)
        wz = 0.05 + (wrist_y - 0.10) * math.sin(a_arm)
        d = y - wrist_y
        return (x, wy + d * math.cos(a_arm + a_hand), wz + d * math.sin(a_arm + a_hand))

    verts, quads = [], []

    def strip(stations, part):
        base = len(verts)
        for y, lead, trail in stations:
            verts.append(place(y, lead, part))
            verts.append(place(y, trail, part))
        for i in range(len(stations) - 1):
            a = base + 2 * i
            quads.append((a, a + 1, a + 3, a + 2))

    strip(arm, "arm")
    strip(hand, "hand")
    # five primaries: narrow feathers fanned from the wing tip, with gaps between them
    for i in range(5):
        t = i / 4.0
        root_x = 0.13 - 0.33 * t                         # along the tip chord, front to back
        sweep = math.radians(8.0 - 34.0 * t)             # the front ones point forward a little, the rear ones back
        length = 0.30 - 0.07 * abs(t - 0.35)
        w = 0.030
        tip_y = 1.18 + length * math.cos(sweep)
        tip_x = root_x + length * math.sin(sweep)
        base = len(verts)
        verts.append(place(1.18, root_x + w, "hand"))
        verts.append(place(1.18, root_x - w, "hand"))
        verts.append(place(tip_y, tip_x - w * 0.7, "hand"))
        verts.append(place(tip_y, tip_x + w * 0.7, "hand"))
        quads.append((base, base + 1, base + 2, base + 3))
    return verts, quads


def bird_shape(a_arm, a_hand):
    """all vertices and faces of the bird in one pose"""
    verts, faces = [], []
    # body: a spindle from tail root to beak
    rings, seg = [(-0.42, 0.035), (-0.30, 0.085), (-0.10, 0.125), (0.12, 0.125), (0.28, 0.085), (0.36, 0.060),
                  (0.43, 0.050), (0.50, 0.012)], 8
    for x, r in rings:
        for k in range(seg):
            a = TAU * k / seg
            verts.append((x, r * math.cos(a), 0.9 * r * math.sin(a)))
    for i in range(len(rings) - 1):
        for k in range(seg):
            a, b = i * seg + k, i * seg + (k + 1) % seg
            faces.append((a, b, b + seg, a + seg))
    # tail: a fan
    base = len(verts)
    verts += [(-0.36, 0.07, 0.0), (-0.36, -0.07, 0.0), (-0.80, -0.24, -0.01), (-0.86, -0.08, -0.01),
              (-0.86, 0.08, -0.01), (-0.80, 0.24, -0.01)]
    faces += [(base, base + 1, base + 3, base + 4), (base + 1, base + 2, base + 3), (base, base + 4, base + 5)]
    # wings, left then mirrored
    wv, wq = wing_points(a_arm, a_hand)
    for side in (1.0, -1.0):
        base = len(verts)
        verts += [(x, side * y, z) for x, y, z in wv]
        faces += [tuple(base + i for i in (q if side > 0 else q[::-1])) for q in wq]
    scale = SPAN / (2 * 1.48)
    return [(x * scale, y * scale, z * scale) for x, y, z in verts], faces


def material():
    m = bpy.data.materials.new("Bird")
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.030, 0.024, 0.020, 1)
    bsdf.inputs["Roughness"].default_value = 1.0
    bsdf.inputs["Specular IOR Level"].default_value = 0.0      # no sun glints: at 8 samples they showed as white specks
    return m


def flap_amount(u, bursts):
    """-1..1 at loop fraction u: three slow beats in each burst, eased in and out; 0 (gliding) otherwise"""
    out = 0.0
    for b in bursts:
        d = (u - b + 0.5) % 1.0 - 0.5                    # loop fractions from the burst's middle
        frames = d * N_FRAMES
        half = 1.5 * BEAT                                # a burst is three beats long
        if abs(frames) < half:
            env = math.cos(0.5 * math.pi * frames / half) ** 2
            out += env * math.sin(TAU * frames / BEAT)
    return out


N_FRAMES = 1200


def make(cam, yaw_deg, pitch_deg, keyed, n):
    global N_FRAMES
    N_FRAMES = n
    yaw = math.radians(yaw_deg)
    ahead = np.array([-math.sin(yaw), math.cos(yaw), 0.0])       # the way the camera looks, on the level
    right = np.array([math.cos(yaw), math.sin(yaw), 0.0])
    up = np.array([0.0, 0.0, 1.0])
    mat = material()
    glide = (math.radians(7.0), math.radians(-3.0))              # set wings: a shallow V, tips level
    high = (math.radians(34.0), math.radians(8.0))
    low = (math.radians(-20.0), math.radians(-22.0))
    for i, b in enumerate(BIRDS):
        verts, faces = bird_shape(*glide)
        me = bpy.data.meshes.new(f"Bird{i}")
        me.from_pydata(verts, [], faces)
        me.update()
        me.materials.append(mat)
        o = bpy.data.objects.new(f"Bird{i}", me)
        bpy.context.collection.objects.link(o)
        o.shape_key_add(name="Basis")
        for name, pose in (("Up", high), ("Down", low)):
            k = o.shape_key_add(name=name)
            for v, co in zip(k.data, bird_shape(*pose)[0]):
                v.co = co
        o.rotation_mode = "QUATERNION"
        centre = np.array(cam) + b["c"][0] * ahead + b["c"][1] * right + b["c"][2] * up
        loc, quat, upk, downk = [], [], [], []
        prev = None

        def at(u):
            a = TAU * (LAPS * u + b["ph"]) * b["turn"]
            return centre + b["r"][0] * math.cos(a) * ahead + b["r"][1] * math.sin(a) * right + \
                b["bob"] * math.sin(TAU * (u + 0.3 * i)) * up

        for k in range(n + 1):
            u = (k % n) / n
            h = 0.5 / n
            p, p0, p1 = at(u), at(u - h), at(u + h)
            vel = (p1 - p0) / (2 * h) / (n / 30.0)               # metres per second
            acc = (p1 - 2 * p + p0) / (h * h) / (n / 30.0) ** 2
            speed = float(np.linalg.norm(vel))
            fwd = vel / speed
            left0 = np.cross(up, fwd)
            left0 /= np.linalg.norm(left0)
            up0 = np.cross(fwd, left0)
            sideways = float(np.dot(acc, left0))                 # >0: turning left
            bank = math.atan2(sideways, 9.81)
            left = math.cos(bank) * left0 - math.sin(bank) * up0
            upv = np.cross(fwd, left)
            q = Matrix(((fwd[0], left[0], upv[0]), (fwd[1], left[1], upv[1]), (fwd[2], left[2], upv[2]))).to_quaternion()
            if prev is not None and q.dot(prev) < 0:
                q.negate()
            prev = q.copy()
            loc.append(p)
            quat.append(q)
            f = flap_amount(u, b["flaps"])
            upk.append(max(f, 0.0))
            downk.append(max(-f, 0.0))
        if i == 0:
            a0 = at(0.0)
            print(f"birds: {len(BIRDS)}, wingspan {SPAN} m; bird 0 flies at "
                  f"{np.linalg.norm(at(0.001) - a0) / (0.001 * n / 30.0):.1f} m/s, {np.linalg.norm(a0 - np.array(cam)):.0f} m away")
        chans = {("location", j): [(k, float(loc[k][j])) for k in range(n + 1)] for j in range(3)}
        chans.update({("rotation_quaternion", j): [(k, float(quat[k][j])) for k in range(n + 1)] for j in range(4)})
        keyed(o, f"Bird{i}", chans)
        keyed(me.shape_keys, f"Bird{i}Wings", {('key_blocks["Up"].value', 0): [(k, upk[k]) for k in range(n + 1)],
                                                ('key_blocks["Down"].value', 1): [(k, downk[k]) for k in range(n + 1)]}, "KEY")
