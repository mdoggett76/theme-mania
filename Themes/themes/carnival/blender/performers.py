"""The Carnival performers: MakeHuman figures (costumes.py, figures.py) moved by the owner's Mixamo clips
(mocap.py) along the walk paths and at the performing spots of layout.py.

    build()         makes the whole cast, called from scene.py in place of the placeholder mannequins

Needs the MakeHuman add-on: set BLENDER_USER_EXTENSIONS=D:/Tools/Blender/extensions_tm before running run.py.
The Mixamo clips are read from shared/assets/carnival/mixamo at build time; only joint rotations are used.

How the loop stays seamless (N frames):
- every performer's pose and place is worked out for the whole frames 0..N-1 as a function of the frame alone, and
  keyed on every frame (linear), with frames -1 and N..N+1 repeating the other end;
- a walker crosses once per loop: it starts and ends out of the picture (or behind the cage wagon) and waits far
  below the ground in between. The two jumps are keyed 0.4 and 0.6 of a frame after a whole frame, so the
  180-degree shutter (which is open from -0.25 to +0.25) never sees one;
- walkers walk a whole number of walk cycles at the clip's own stride, so the feet do not slide;
- performers on the spot run a routine that is exactly N frames long and cross-fades from its end into its start;
- juggling runs on a beat that divides N (3 balls: 8 frames; 5 balls: 6 frames).

CV_CAST=name,name limits the cast (tests); CV_PEOPLE=placeholders gives the old mannequins instead (scene.py).
"""
import math
import os

import bpy
import numpy as np

import bltools as B
import costumes as C
import figures as F
import kit as K
import layout as L
import mocap as MC

N = B.N
TAU = 2 * math.pi
HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
MIX = os.path.join(LIB, "shared", "assets", "carnival", "mixamo")
PARK_Z = -60.0
G = 9.81


# ------------------------------------------------------------------ clips on a figure
def clip_pose(fig, name, in_place=True):
    c = MC.load_clip(MIX, name)
    if c is None:
        raise FileNotFoundError(f"Mixamo clip {name}.fbx is not in {MIX}")
    return MC.retarget(c, fig.rig, in_place=in_place)


def make_cyclic(p):
    """spread any difference between the last and first frame over the clip, so it loops exactly"""
    n = p.n
    t = np.arange(n) / (n - 1.0)
    rot = {}
    for b, v in p.rot.items():
        d = MC.qmul(v[0], MC.qinv(v[-1]))
        rot[b] = MC.qlerp(v, MC.qmul(d[None, :], v), t)
    return MC.Pose(rot, p.hips + (p.hips[0] - p.hips[-1])[None, :] * t[:, None])


class Track:
    """a stretch of movement: pose per frame (hips relative to the root) and how far the root has travelled"""

    def __init__(self, pose, s):
        self.pose, self.s = pose, np.asarray(s, float)

    @property
    def n(self):
        return self.pose.n


def walk(fig, clip, cycles, rate=1.0, speed=None, sole=0.0):
    """`cycles` whole cycles of an in-place walk clip. The root moves at the clip's own stride (x the figure's
    scale), so the planted foot stays put. speed (m/s) sets the playback rate instead of `rate`."""
    p = MC.ground(fig.rig, make_cyclic(clip_pose(fig, clip)), sole=sole)
    per = MC.stride_speed(fig.rig, p) * fig.scale                # metres of ground per clip frame
    if speed is not None:
        rate = speed / (per * L.FPS)
    length = p.n - 1
    n = int(round(cycles * length / rate))
    t = np.arange(n) * (cycles * length / n)
    return Track(p.sample(t, cyclic=True), t * per)


def stride(fig, clip):
    """(metres per cycle, frames per cycle at the clip's own rate)"""
    p = MC.ground(fig.rig, make_cyclic(clip_pose(fig, clip)))
    return MC.stride_speed(fig.rig, p) * fig.scale * (p.n - 1), p.n - 1


def travel(fig, clip, rate=1.0, sole=0.0):
    """a clip that carries the figure forward (cartwheel): the forward movement of the hips becomes root travel"""
    p = clip_pose(fig, clip, in_place=False)
    MC.ground(fig.rig, p, sole=sole)
    n = int(round((p.n - 1) / rate)) + 1
    p = p.sample(np.linspace(0, p.n - 1, n))
    y0 = p.hips[0, 1]
    s = np.maximum.accumulate(-(p.hips[:, 1] - y0))              # never backwards
    p.hips[:, 1] = p.hips[:, 1] - y0 + s                         # what is left over stays in the hips
    p.hips[:, 0] -= p.hips[0, 0]
    return Track(p, s * fig.scale)


def on_spot(fig, clip, first=0, last=None, rate=1.0, hold_air=False, sole=0.0):
    """part of a clip played on the spot. hold_air: take out the distance covered while both feet are off the
    ground (a flip then lands where it took off)."""
    p = clip_pose(fig, clip, in_place=False)
    last = p.n - 1 if last is None else last
    n = int(round((last - first) / rate)) + 1
    p = p.sample(np.linspace(first, last, n))
    if hold_air:
        pos = MC.fk(fig.rig, p)
        low = np.minimum(np.minimum(pos["LeftFoot"][:, 2], pos["RightFoot"][:, 2]), np.minimum(pos["LeftToe"][:, 2], pos["RightToe"][:, 2]))
        air = (low > fig.rig.ankle_h + 0.10).astype(float)
        if air.sum() > 0:
            frac = np.cumsum(air) / air.sum()
            p.hips[:, :2] -= (p.hips[-1, :2] - p.hips[0, :2])[None, :] * frac[:, None]
    p.hips[:, :2] -= p.hips[0, :2]
    return Track(p, np.zeros(n))


def chain(tracks, blend=10):
    """join tracks end to start, cross-fading `blend` frames of pose and of walking speed"""
    out = tracks[0]
    for t in tracks[1:]:
        b = min(blend, out.n - 1, t.n - 1)
        w = MC.smooth((np.arange(b) + 1.0) / (b + 1.0))
        a = MC.Pose({k: v[-b:] for k, v in out.pose.rot.items()}, out.pose.hips[-b:])
        c = MC.Pose({k: v[:b] for k, v in t.pose.rot.items()}, t.pose.hips[:b])
        mid = a.blend(c, w)
        rot = {k: np.concatenate([out.pose.rot[k][:-b], mid.rot[k], t.pose.rot[k][b:]]) for k in out.pose.rot}
        hips = np.concatenate([out.pose.hips[:-b], mid.hips, t.pose.hips[b:]])
        d1 = np.diff(out.s, prepend=out.s[0])
        d2 = np.diff(t.s, prepend=t.s[0])
        d2[0] = d2[1]
        ds = np.concatenate([d1[:-b], d1[-b:] * (1 - w) + d2[:b] * w, d2[b:]])
        out = Track(MC.Pose(rot, hips), out.s[0] + np.cumsum(ds))
    return out


def carry(tracks):
    """for on-the-spot tracks: start each where the one before ended (the hips' place on the ground)"""
    off = np.zeros(2)
    out = []
    for t in tracks:
        p = t.pose.copy()
        p.hips[:, :2] += off - p.hips[0, :2]
        off = p.hips[-1, :2].copy()
        out.append(Track(p, t.s))
    return out


def loop_track(t, n=N, blend=14):
    """make a track of n + blend frames (or more) into an exact loop of n frames by fading its end into its start"""
    assert t.n >= n + blend, (t.n, n + blend)
    p = t.pose
    w = MC.smooth((np.arange(blend) + 0.5) / blend)
    head = MC.Pose({k: v[n:n + blend] for k, v in p.rot.items()}, p.hips[n:n + blend])
    first = MC.Pose({k: v[:blend] for k, v in p.rot.items()}, p.hips[:blend])
    mix = head.blend(first, w)
    rot = {k: np.concatenate([mix.rot[k], v[blend:n]]) for k, v in p.rot.items()}
    return Track(MC.Pose(rot, np.concatenate([mix.hips, p.hips[blend:n]])), np.zeros(n))


# ------------------------------------------------------------------ pose edits
def envelope(n, spans, ramp=12):
    """0..1 per frame: 1 inside the (first, last) spans, easing in and out over `ramp` frames"""
    f = np.arange(n, dtype=float)
    w = np.zeros(n)
    for a, b in spans:
        w = np.maximum(w, MC.smooth((f - a) / ramp) * MC.smooth((b - f) / ramp))
    return w


def overlay(pose, other, bones, w):
    """take the listed bones from another pose (same length), weight w per frame"""
    for b in bones:
        pose.rot[b] = MC.qlerp(pose.rot[b], other.rot[b], w)


ARM = {"Right": ["RightShoulder", "RightArm", "RightForeArm", "RightHand"],
       "Left": ["LeftShoulder", "LeftArm", "LeftForeArm", "LeftHand"]}


def reach(rig, pose, side, target, pole, w=None):
    """put a wrist at `target` [F, 3] (armature space) by turning the upper arm and forearm; `pole` is the side the
    elbow points to. w [F] fades it in over the present pose."""
    pos = MC.fk(rig, pose)
    sh = pos[side + "Arm"]
    l1, l2 = rig.len[side + "Arm"], rig.len[side + "ForeArm"]
    d = target - sh
    dist = np.linalg.norm(d, axis=1)
    dist_c = np.clip(dist, abs(l1 - l2) + 0.01, l1 + l2 - 0.004)
    dirn = d / np.maximum(dist, 1e-9)[:, None]
    a = (l1 * l1 - l2 * l2 + dist_c * dist_c) / (2 * dist_c)
    h = np.sqrt(np.maximum(l1 * l1 - a * a, 0.0))
    pole = np.broadcast_to(np.asarray(pole, float), d.shape)
    perp = pole - dirn * np.sum(pole * dirn, 1)[:, None]
    perp /= np.maximum(np.linalg.norm(perp, axis=1), 1e-9)[:, None]
    elbow = sh + dirn * a[:, None] + perp * h[:, None]
    wrist = sh + dirn * dist_c[:, None]
    pose.point_bone(rig, side + "Arm", elbow - sh, w)
    pose.point_bone(rig, side + "ForeArm", wrist - elbow, w)
    pose.point_bone(rig, side + "Hand", wrist - elbow, w)


def look(pose, angle, share=(("Neck", 0.35), ("Head", 0.65))):
    """turn the head by angle [F] (radians, + = to the figure's left) about the vertical"""
    for b, k in share:
        chain_ = ("Head",) if b == "Neck" else ()
        pose.turn_bone(b, (0, 0, 1), angle * k, chain_)


def nod(pose, angle):
    """tip the head back (+) or forward (-) by angle [F]"""
    pose.turn_bone("Head", (1, 0, 0), -angle)


# ------------------------------------------------------------------ a performer's whole loop
class Act:
    """everything keyed for one figure: pose, root place and heading for frames 0..N-1, whether it is in play,
    and any props (name -> [N, 3] positions in the figure's own space)"""

    def __init__(self, fig):
        self.fig = fig
        self.pose = None
        self.loc = np.zeros((N, 3))
        self.rotz = np.zeros(N)
        self.active = np.ones(N, bool)
        self.props = {}

    def write(self):
        fig = self.fig
        base = np.arange(-1, N + 2)
        idx = list(base % N)
        frames = list(base.astype(float))
        act = self.active
        for f in range(-1, N + 1):                              # a change between f and f + 1: jump keys
            if act[f % N] != act[(f + 1) % N]:
                frames += [f + 0.4, f + 0.6]
                idx += [f % N, (f + 1) % N]
        order = np.argsort(frames)
        frames = np.array(frames)[order]
        idx = np.array(idx)[order]
        loc = self.loc.copy()
        loc[~act] = (self.loc[act][0][0], self.loc[act][0][1], PARK_Z) if act.any() else (0, 0, PARK_Z)
        pose = MC.Pose({b: v[idx] for b, v in self.pose.rot.items()}, self.pose.hips[idx])
        MC.write_keys(fig.rig, pose, frames, loc[idx], self.rotz[idx])
        for name, (obj, p) in self.props.items():
            bag = MC.new_action(obj, obj.name + "Move")
            for i in range(3):
                MC.put(bag, "location", i, frames, p[idx][:, i])


def walker(fig, track, path, start, lateral=0.0, u0=None):
    """an Act that walks `track` along a path from just out of sight, entering at frame `start`"""
    act = Act(fig)
    total = L.path_length(path)
    if u0 is None:
        u0 = entry_u(path)
    n = track.n
    f = np.arange(N)
    tau = (f - start) % N
    on = tau < n
    ti = np.minimum(tau, n - 1)
    act.pose = MC.Pose({b: v[ti] for b, v in track.pose.rot.items()}, track.pose.hips[ti])
    u = u0 + track.s[ti] / total
    for i in range(N):
        x, y, z, hd = L.path_point(path, min(u[i], 1.0))
        if u[i] > 1.0:                                           # walked off the end of the path: carry straight on
            over = (u[i] - 1.0) * total
            x, y = x + math.cos(hd) * over, y + math.sin(hd) * over
        if lateral:
            x, y = x - math.sin(hd) * lateral, y + math.cos(hd) * lateral
        act.loc[i] = (x, y, L.ground_height(x, y))
        act.rotz[i] = hd + math.pi / 2
    act.active = on
    act.rotz = np.unwrap(act.rotz)
    return act


def in_view(x, y, margin=0.9):
    """is any part of a figure standing at (x, y) in the picture?"""
    for dx in (-margin, margin):
        p = L.frame_xy(x + dx, y, L.ground_height(x, y) + 1.0)
        if p is not None and -0.01 < p[0] < 1.01:
            return True
    return False


def entry_u(path):
    """how far along a path a walker can start without being seen (the last hidden point before it shows)"""
    us = np.linspace(0, 1, 801)
    vis = [in_view(*L.path_point(path, u)[:2]) for u in us]
    first = next((i for i, v in enumerate(vis) if v), 0)
    return float(us[max(first - 1, 0)])


def exit_len(path, u0):
    """metres from u0 to where a walker on the path is out of the picture for good"""
    us = np.linspace(0, 1, 801)
    vis = [in_view(*L.path_point(path, u)[:2]) for u in us]
    last = max(i for i, v in enumerate(vis) if v)
    return (float(us[min(last + 1, 800)]) - u0) * L.path_length(path) + 0.3


def spot(fig, track, x, y, facing):
    """an Act performed at one place: track is an exact loop of N frames; facing = heading of the figure's front
    (radians from +X; -pi/2 looks at the camera)"""
    act = Act(fig)
    act.pose = track.pose
    act.loc[:] = (x, y, L.ground_height(x, y))
    act.rotz[:] = facing + math.pi / 2
    return act


# ------------------------------------------------------------------ juggling
def juggle(act, balls, beat, dwell, mats, radius=0.036, spread=0.20, inner=0.085, height=0.12, forward=0.30,
           phase=0, w=None, bob=1.0):
    """a cascade with an odd number of balls: on every beat one hand (right, left, right ...) throws the ball it
    holds across to the other, which catches it `balls - dwell` beats later and carries it down and inwards for
    `dwell` beats before throwing it again. Hands, forearms and head follow; the balls are parented to the figure.
    beat and dwell * beat must be whole frames, and 2 * balls * beat must divide N."""
    fig, rig = act.fig, act.fig.rig
    assert N % (2 * balls * beat) == 0 and abs(dwell * beat - round(dwell * beat)) < 1e-9 and balls % 2 == 1
    hold = int(round(dwell * beat))
    flight = balls * beat - hold
    f = np.arange(N)
    pose = act.pose
    pos = MC.fk(rig, pose)
    hip = pos["Hips"]
    base = np.stack([np.zeros(N), hip[:, 1] * 0.5 - forward, hip[:, 2] * bob + (1 - bob) * hip[:, 2].mean() + height], 1)
    base[:, 0] = hip[:, 0] * 0.5
    targets = {}
    for side, sgn, off in (("Right", -1.0, 0), ("Left", 1.0, beat)):
        # this hand throws at frames phase + off + 2 * beat * j; it caught `hold` frames earlier
        t = (f - phase - off) % (2 * beat)                       # frames since this hand's last throw
        empty = 2 * beat - hold
        e_empty = np.clip(t / empty, 0, 1)                       # throw -> catch (going out and up a little)
        e_hold = np.clip((t - empty) / hold, 0, 1)               # catch -> throw (scooping down and in)
        e1, e2 = MC.smooth(e_empty), e_hold
        holding = t >= empty
        x = np.where(holding, spread + (inner - spread) * MC.smooth(e2), inner + (spread - inner) * e1)
        z = np.where(holding, -0.085 * np.sin(math.pi * e2 ** 0.8) + 0.035 * e2 ** 3, 0.035 * (1 - e1) + 0.02 * np.sin(math.pi * e1))
        tgt = base + np.stack([sgn * x, np.zeros(N), z], 1)
        targets[side] = tgt
        reach(rig, pose, side, tgt, (sgn * 1.0, 0.45, -0.75), w)
    # the head watches the top of the pattern
    nod(pose, (0.16 if balls == 3 else 0.30) * (1.0 if w is None else w))
    look(pose, 0.07 * np.sin(TAU * (f - phase) / (2 * beat)) * (1.0 if w is None else w))
    palm = MC.fk(rig, pose)
    out = []
    for b in range(balls):
        p = np.zeros((N, 3))
        # ball b is thrown at beats b, b + balls, b + 2 * balls ...: by the right hand on even beats
        for k in range(b - 2 * balls, N // beat + 2 * balls, balls):
            t0 = phase + k * beat                                 # thrown
            t1 = t0 + flight                                      # caught by the other hand
            t2 = t0 + balls * beat                                # thrown again
            a_side, b_side = ("Right", "Left") if k % 2 == 0 else ("Left", "Right")
            pa = palm[a_side + "Palm"][t0 % N] + [0, 0, radius * 0.6]
            pb = palm[b_side + "Palm"][t1 % N] + [0, 0, radius * 0.6]
            h = G * (flight / L.FPS) ** 2 / 8.0 / fig.scale
            for fr in range(max(t0, 0), min(t1, N)):
                e = (fr - t0) / flight
                p[fr] = pa + (pb - pa) * e + [0, 0, 4 * h * e * (1 - e)]
            for fr in range(max(t1, 0), min(t2, N)):
                p[fr] = palm[b_side + "Palm"][fr % N] + [0, 0, radius * 0.6]
        if w is not None:                                         # not juggling: the ball rests in a hand
            rest = palm[("Right" if b % 2 == 0 else "Left") + "Palm"] + [0, 0, radius * 0.6]
            p = rest * (1 - w[:, None]) + p * w[:, None]
        out.append(p)
    mb = None
    for b, p in enumerate(out):
        from meshkit import MB
        mb = MB()
        mb.sphere((0, 0, 0), radius, 12, 8, 0)
        o = mb.to_object(f"{fig.name}_ball{b}", [mats[b % len(mats)]], collection=fig.arm.users_collection[0])
        o.parent = fig.arm
        act.props[o.name] = (o, p)
    return act


# ------------------------------------------------------------------ the cast and what each one does
def ball_mats(cols):
    return [F.plain(f"JuggleBall{i}", c, rough=0.25, emit=0.25) for i, c in enumerate(cols)]


def cross(fig, clip, path, **kw):
    """enough whole cycles of a walk clip to cross the picture on a path"""
    u0 = entry_u(path)
    per_cycle, _ = stride(fig, clip)
    cycles = int(math.ceil(exit_len(path, u0) / per_cycle))
    return walk(fig, clip, cycles, **kw), u0


def toward_camera(act):
    """per frame, the angle the head would turn through to face the camera (clamped to what a neck can do)"""
    d = np.array(L.CAM)[None, :2] - act.loc[:, :2]
    world = np.arctan2(d[:, 1], d[:, 0])
    facing = act.rotz - math.pi / 2
    a = (world - facing + math.pi) % TAU - math.pi
    return np.clip(a, -1.1, 1.1)


def wave_arm(fig, pose, w, side="Right"):
    """the waving arm of the wave clip laid over a pose, weight w per frame"""
    wv = make_cyclic(clip_pose(fig, "wave"))
    src = wv.sample(np.arange(pose.n) * 1.0, cyclic=True)
    if side == "Left":
        src = src.mirrored()
    overlay(pose, src, ARM[side], w)


def act_bobo(fig):
    """near lane: the big clown ambles across with the silly walk, waving to the camera as he passes the middle"""
    tr, u0 = cross(fig, "walk_silly", "near", sole=0.01)
    act = walker(fig, tr, "near", START["Bobo"], u0=u0)
    on = np.nonzero(act.active)[0]
    mid = [f for f in on if abs(act.loc[f, 0]) < 3.0]
    w = envelope(N, [(mid[0], mid[-1])], ramp=18)
    wave_arm(fig, act.pose, w)
    look(act.pose, toward_camera(act) * w * 0.8)
    return act


def act_jack(fig):
    """near lane (the far side of it): walks across juggling three balls"""
    tr, u0 = cross(fig, "walk_normal", "near_back")
    act = walker(fig, tr, "near_back", START["Jack"], u0=u0)
    return juggle(act, 3, 8, 1.25, ball_mats([C.SCARLET, C.YELLOW, C.WHITE]))


def clearance(act, others):
    """the closest this act comes to any of the others while both are in play (metres)"""
    best = 99.0
    for o in others:
        both = act.active & o.active
        if both.any():
            best = min(best, float(np.linalg.norm(act.loc[both][:, :2] - o.loc[both][:, :2], axis=1).min()))
    return best


def act_mei(fig, others=()):
    """wagon path: comes out from behind the cage wagon juggling three balls and leaves to the left. Her entry is
    timed so that she passes the couple on the back path where the two paths are furthest apart."""
    per_cycle, _ = stride(fig, "walk_normal")
    tr = walk(fig, "walk_normal", int(math.ceil(exit_len("wagon", 0.0) / per_cycle)))
    start = max(range(START['Mei'], START['Mei'] + 220, 15), key=lambda st: clearance(walker(fig, tr, "wagon", st, u0=0.0), others))
    act = walker(fig, tr, "wagon", start, u0=0.0)
    return juggle(act, 3, 8, 1.25, ball_mats([C.ORANGE, C.WHITE, C.TEAL]), spread=0.17, inner=0.07, phase=3)


def act_ringmaster(fig):
    """near lane (the far side of it): struts across with his cane, tipping his top hat to the camera twice"""
    tr, u0 = cross(fig, "walk_strut", "near_back", sole=0.02)
    act = walker(fig, tr, "near_back", START["Ringmaster"], u0=u0)
    rig, pose = fig.rig, act.pose
    on = np.nonzero(act.active)[0]
    spans = []
    for cx in (2.8, -2.4):
        near = [f for f in on if abs(act.loc[f, 0] - cx) < 1.25]
        spans.append((near[0], near[-1]))
    w = envelope(N, spans, ramp=16)
    pos = MC.fk(rig, pose)
    brim = pos["Head"] + MC.qrot(MC.qmul(pose.rot["Head"], rig.rest_inv["Head"]), np.asarray(fig.marks["brim"]) - rig.head["Head"])
    reach(rig, pose, "Right", brim, (-1.0, 0.2, -0.5), w)
    nod(pose, -0.22 * w)
    look(pose, toward_camera(act) * w * 0.7)
    return act


def act_lena(fig):
    """near lane: struts, turns a cartwheel, struts on, and again. The length of the first strut is chosen so
    that one cartwheel is turned in the middle of the picture."""
    u0 = entry_u("near")
    need = exit_len("near", u0)
    best = None
    for first in (1, 2, 3, 4):
        parts, wheels, dist, k = [], [], 0.0, 0
        while dist < need:
            if k % 2 == 0:
                t = walk(fig, "walk_strut", 3 if k else first, rate=1.05)
            else:
                t = travel(fig, "cartwheel")
                wheels.append(dist + t.s[-1] / 2)
            parts.append(t)
            dist += t.s[-1]
            k += 1
        if k % 2 == 0:                                           # do not leave in mid-air: finish on a walk
            parts.append(walk(fig, "walk_strut", 2, rate=1.05))
        xs = [L.path_point("near", min(u0 + d / L.path_length("near"), 1.0))[0] for d in wheels]
        score = -min(abs(x) for x in xs)                         # one cartwheel as near the middle of the picture as can be
        if best is None or score > best[0]:
            best = (score, parts, xs)
    print("  Lena's cartwheels at x =", [round(x, 1) for x in best[2]])
    return walker(fig, chain(best[1], blend=9), "near", START["Lena"], u0=u0)


def act_pip(fig):
    """front path: the little clown bounces across with the happy walk, waving with her right hand"""
    tr, u0 = cross(fig, "walk_happy", "front", rate=1.0, sole=0.01)
    act = walker(fig, tr, "front", START["Pip"], u0=u0)
    on = np.nonzero(act.active)[0]
    spans = []
    for cx in (-7.0, 6.5):
        near = [f for f in on if abs(act.loc[f, 0] - cx) < 2.6]
        spans.append((near[0], near[-1]))
    w = envelope(N, spans, ramp=14)
    wave_arm(fig, act.pose, w, side="Right")
    look(act.pose, toward_camera(act) * w * 0.8)
    return act


def act_stretch(fig):
    """middle path: the tall clown lopes across"""
    tr, u0 = cross(fig, "walk_happy", "middle", rate=0.9, sole=0.01)
    act = walker(fig, tr, "middle", START["Stretch"], u0=u0)
    on = np.nonzero(act.active)[0]
    near = [f for f in on if abs(act.loc[f, 0] - 4.0) < 3.0]
    w = envelope(N, [(near[0], near[-1])], ramp=16)
    wave_arm(fig, act.pose, w)
    look(act.pose, toward_camera(act) * w * 0.8)
    return act


def act_visitors(tom, ann):
    """back path: a couple strolling side by side, looking about"""
    acts = []
    per, frames = stride(tom, "walk_normal")
    v = per / frames * L.FPS * 0.94
    for fig, lat, ph, late in ((tom, 0.55, 0.0, 0), (ann, -0.35, 1.3, 26)):      # she walks a pace behind and nearer the camera
        tr, u0 = cross(fig, "walk_normal", "back", speed=v)
        act = walker(fig, tr, "back", START["Visitors"] + late, lateral=lat, u0=u0)
        f = np.arange(N)
        look(act.pose, 0.35 * np.sin(TAU * 5 * f / N + ph) - 0.25 * np.sign(lat) + toward_camera(act) * 0.0)
        acts.append(act)
    return acts


def routine(fig, plan):
    """an on-the-spot routine of exactly N frames from (clip, first, last, options) entries; it is repeated from the
    top until long enough, then looped"""
    parts, n, i = [], 0, 0
    while n < N + 40:
        clip, first, last, opt = plan[i % len(plan)]
        t = on_spot(fig, clip, first, last, **opt)
        parts.append(t)
        n += t.n - 12
        i += 1
    tr = chain(carry(parts), blend=12)
    tr = loop_track(tr)
    drift = tr.pose.hips[-1, :2] - tr.pose.hips[0, :2]
    return tr


def settle(tr):
    """take any slow wander of the hips out of a looped routine, and stand it on the ground"""
    h = tr.pose.hips
    k = 121
    pad = np.concatenate([h[-k:], h, h[:k]])
    ker = np.ones(2 * k + 1) / (2 * k + 1)
    for i in range(2):
        h[:, i] -= np.convolve(pad[:, i], ker, mode="valid")[:len(h)]
    return tr


def flips(tr):
    """the frames at which a routine's flips are at their highest"""
    z = tr.pose.hips[:, 2]
    hi = z > np.median(z) + 0.12
    out, f = [], 0
    while f < len(z):
        if hi[f]:
            g = f
            while g < len(z) and hi[g]:
                g += 1
            out.append(f + int(np.argmax(z[f:g])))
            f = g
        f += 1
    return out


def present(fig, pose, w, sides=("Left", "Right"), lift=0.52, out=0.42):
    """arms flung up and out in a V (ta-da), weight w per frame"""
    pos = MC.fk(fig.rig, pose)
    for side in sides:
        sgn = 1.0 if side == "Left" else -1.0
        tgt = pos[side + "Arm"] + np.array([sgn * out, -0.06, lift])
        reach(fig.rig, pose, side, tgt, (sgn * 0.3, 0.8, -0.6), w)
    nod(pose, 0.12 * w)


def liven(fig, act, busy=()):
    """between the flips: a wave to the camera, then a stretch with both arms overhead; the head looks about"""
    f = np.arange(N)
    gap = np.ones(N, bool)
    for c in act.flips:
        gap[(np.arange(c - 150, c + 190)) % N] = False
    for a, b in busy:
        gap[(np.arange(a, b)) % N] = False
    spans, i = [], 0
    while i < N:
        if gap[i]:
            j = i
            while j < N and gap[j]:
                j += 1
            if j - i > 60:
                spans.append((i, j))
            i = j
        i += 1
    waves = [(a + 8, min(a + 110, b - 8)) for a, b in spans]
    stretch = [(a + 135, min(a + 215, b - 8)) for a, b in spans if b - a > 190]
    w = envelope(N, waves, ramp=12)
    wave_arm(fig, act.pose, w, side="Right" if fig.name == "Kenji" else "Left")
    present(fig, act.pose, envelope(N, stretch, ramp=22), lift=0.80, out=0.14)
    look(act.pose, toward_camera(act) * w + 0.3 * np.sin(TAU * 4 * f / N + (1.0 if fig.name == "Rosa" else 0.0)) * (1 - w))


def act_kenji(fig, x, y):
    """acrobats' spot: stands, turns a back flip and throws his arms up, bows, another flip"""
    plan = [("idle", 0, 90, {}), ("flip", 0, None, dict(hold_air=True)), ("idle", 60, 150, {}), ("bow", 0, None, {}),
            ("walk_happy", 0, None, {}), ("walk_happy", 0, None, {}), ("idle", 150, 250, {}), ("flip", 0, None, dict(hold_air=True)),
            ("idle", 10, 130, {}), ("walk_happy", 0, None, {}), ("walk_happy", 0, None, {}), ("idle", 120, 298, {})]
    tr = settle(routine(fig, plan))
    MC.ground(fig.rig, tr.pose, per_frame=False)
    act = spot(fig, tr, x, y, -math.pi / 2 + 0.12)
    act.flips = flips(tr)
    print(f"  {fig.name} flips at frames", act.flips)
    present(fig, act.pose, envelope(N, [(f + 48, f + 135) for f in act.flips], ramp=14))
    liven(fig, act)
    return act


def act_rosa(fig, x, y, partner=()):
    """acrobats' spot: presents her partner with a raised arm when he lands, bows, turns her own flip"""
    plan = [("idle", 100, 220, {}), ("bow", 0, None, {}), ("walk_happy", 0, None, {}), ("walk_happy", 0, None, {}), ("idle", 30, 130, {}),
            ("flip", 0, None, dict(hold_air=True)), ("idle", 130, 250, {}), ("walk_happy", 0, None, {}), ("walk_happy", 0, None, {}),
            ("idle", 20, 160, {}), ("idle", 180, 298, {})]
    tr = settle(routine(fig, plan))
    MC.ground(fig.rig, tr.pose, per_frame=False)
    act = spot(fig, tr, x, y, -math.pi / 2 - 0.15)
    act.flips = flips(tr)
    print(f"  {fig.name} flips at frames", act.flips)
    present(fig, act.pose, envelope(N, [(f + 48, f + 135) for f in act.flips], ramp=14))
    # one arm out towards her partner (on her right) as he lands
    mine = envelope(N, [(f - 60, f + 150) for f in act.flips], ramp=1)
    w = envelope(N, [(f + 40, f + 130) for f in partner], ramp=14) * (1 - mine)
    present(fig, act.pose, w, sides=("Right",), lift=0.25, out=0.55)
    liven(fig, act, busy=[(f + 20, f + 150) for f in partner])
    return act


def act_otto(fig, x, y):
    """the old juggler stands in front of the arch keeping five balls in the air"""
    plan = [("idle", 0, 298, {}), ("idle", 0, 298, {})]
    tr = settle(routine(fig, plan))
    act = spot(fig, tr, x, y, -math.pi / 2 + 0.2)
    return juggle(act, 5, 6, 1.0, ball_mats([C.SCARLET, C.YELLOW, C.WHITE, C.ORANGE, C.GOLD]), spread=0.25, inner=0.10,
                  height=0.10, forward=0.33, bob=0.3)


OTTO_AT = (-5.6, 10.8)                 # on the slope of the bank, left of the tent entrance in the picture
ACROBATS_AT = (4.4, 10.8)              # the pair stands right of centre

# the frame each walker comes into play. The four on the near lane take turns: never more than two in the picture.
START = dict(Bobo=1086, Ringmaster=440, Lena=640, Jack=965, Pip=200, Stretch=60, Visitors=760, Mei=250)


def cane(fig, act):
    """the ringmaster's cane, gripped in his left hand: modelled where the hand is in a walking pose"""
    rig = fig.rig
    i = int(np.nonzero(act.active)[0][0])
    one = MC.Pose({b: v[i:i + 1] for b, v in act.pose.rot.items()}, act.pose.hips[i:i + 1])
    pos = MC.fk(rig, one)
    head, palm, rot = pos["LeftHand"][0], pos["LeftPalm"][0], one.rot["LeftHand"][0]

    def rest(p):
        return rig.head["LeftHand"] + MC.qrot(MC.qmul(rig.rest["LeftHand"], MC.qinv(rot)), np.asarray(p, float) - head)
    top, tip = palm + [0.0, 0.03, 0.10], palm + [0.0, -0.16, -0.62]
    acc = fig._acc
    p = acc.piece("LeftHand")
    p.cyl(rest(top), rest(tip), 0.011, 0.008, 8, mat=F.plain("CaneBlack", C.BLACK, rough=0.25))
    p.sphere(rest(top), 0.024, 10, 6, mat=F.plain("RingGold", C.GOLD, rough=0.3, metal=0.9, emit=0.02))
    p.sphere(rest(tip), 0.011, 8, 5, mat=F.plain("RingGold", C.GOLD, rough=0.3, metal=0.9, emit=0.02))


def near_wear(x, y):
    """how trodden the crest of the bank is (0 grass .. 1 bare earth): two worn lanes where the nearest performers walk"""
    x, y = np.asarray(x, float), np.asarray(y, float)
    wob = 0.25 * np.sin(x * 0.9 + 1.0) + 0.15 * np.sin(x * 2.3)
    w = 0.0
    for lane, half in ((6.75, 0.55), (7.95, 0.5)):
        t = np.clip((np.abs(y + wob - lane) - half) / 0.7, 0, 1)
        w = np.maximum(w, 0.8 * (1 - t * t * (3 - 2 * t)))
    edge = np.clip((11.0 - np.abs(x)) / 2.0, 0, 1)
    return w * edge * (0.75 + 0.25 * np.sin(x * 1.7 + y * 2.1))


def dress_near_ground():
    """grass, two trodden lanes and straw on the bank right in front of the camera (the showground's own grass and
    wear stop at y = 8.6, which used to be below the picture)"""
    import props
    from meshkit import MB
    import mats as M
    rnd = np.random.default_rng(77)
    # the worn lanes: a skin just above the ground carrying the same 'wear' attribute the ground's material reads
    xs, ys = np.linspace(-12, 12, 121), np.linspace(5.2, 9.4, 29)
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    Z = np.vectorize(L.ground_height)(X, Y) + 0.012
    mb = MB()
    mb.grid(np.stack([X, Y, Z], -1), 0, True, wear=near_wear(X, Y))
    o = mb.to_object("NearLanes", [bpy.data.materials.get("Ground") or M.ground("Ground")])
    o.visible_shadow = False
    # tufts
    pal, mb = props.Pal(), MB()
    n = 120000
    x, y = rnd.uniform(-11, 11, n), rnd.uniform(3.6, 8.8, n)
    w = near_wear(x, y)
    keep = rnd.random(n) < np.clip(1.0 - w / 0.5, 0, 1) ** 1.2
    x, y, w = x[keep], y[keep], w[keep]
    m, nb = len(x), 5
    z = np.array([L.ground_height(a, b) for a, b in zip(x, y)])
    ang = rnd.random((m, nb)) * TAU
    lean = rnd.uniform(0.02, 0.11, (m, nb))
    hgt = rnd.uniform(0.04, 0.15, (m, nb)) * (1.0 - 0.9 * w[:, None]) * rnd.uniform(0.6, 1.2, (m, 1))
    wid = rnd.uniform(0.008, 0.015, (m, nb))
    rx, ry = x[:, None] + rnd.normal(0, 0.06, (m, nb)), y[:, None] + rnd.normal(0, 0.06, (m, nb))
    ca, sa = np.cos(ang), np.sin(ang)
    V = np.zeros((m, nb, 3, 3))
    V[..., 0, 0], V[..., 0, 1], V[..., 0, 2] = rx - sa * wid, ry + ca * wid, z[:, None]
    V[..., 1, 0], V[..., 1, 1], V[..., 1, 2] = rx + sa * wid, ry - ca * wid, z[:, None]
    V[..., 2, 0], V[..., 2, 1], V[..., 2, 2] = rx + ca * lean, ry + sa * lean, z[:, None] + hgt
    kind = rnd.random(m)
    for sel, mat in ((kind < 0.45, "grass_green"), ((kind >= 0.45) & (kind < 0.8), "grass_mid"), (kind >= 0.8, "grass_dry")):
        Vs = V[sel].reshape(-1, 3)
        mb.add(Vs, np.arange(len(Vs)).reshape(-1, 3), pal(mat))
    # straw on the lanes
    ns = 5000
    x, y = rnd.uniform(-10, 10, ns), rnd.uniform(5.6, 9.0, ns)
    ok = rnd.random(ns) < near_wear(x, y)
    x, y = x[ok], y[ok]
    k = len(x)
    z = np.array([L.ground_height(a, b) for a, b in zip(x, y)]) + 0.02
    a = rnd.random(k) * TAU
    ln, wd = rnd.uniform(0.05, 0.2, k), rnd.uniform(0.004, 0.008, k)
    dx, dy, ox, oy = np.cos(a) * ln / 2, np.sin(a) * ln / 2, -np.sin(a) * wd, np.cos(a) * wd
    Q = np.stack([np.stack([x - dx - ox, y - dy - oy, z], 1), np.stack([x + dx - ox, y + dy - oy, z + 0.01], 1),
                  np.stack([x + dx + ox, y + dy + oy, z + 0.004], 1), np.stack([x - dx + ox, y - dy + oy, z], 1)], 1).reshape(-1, 3)
    mb.add(Q, np.arange(len(Q)).reshape(-1, 4), pal("straw"))
    o = mb.to_object("NearGrass", pal.mats)
    o.visible_shadow = False
    print(f"near ground: {m} tufts, {k} straws")


def build():
    coll = K.collection("Performers")
    dress_near_ground()
    want = [n for n in os.environ.get("CV_CAST", "").split(",") if n] or list(C.CAST)
    figs = {n: C.CAST[n]().finish(coll, extras=False) for n in want}
    acts = []
    if "Tom" in figs and "Ann" in figs:
        acts += act_visitors(figs["Tom"], figs["Ann"])
    single = dict(Bobo=act_bobo, Jack=act_jack, Mei=lambda f: act_mei(f, list(acts)), Ringmaster=act_ringmaster, Lena=act_lena,
                  Pip=act_pip, Stretch=act_stretch)
    for n, fn in single.items():
        if n in figs:
            acts.append(fn(figs[n]))
            if n == "Ringmaster":
                cane(figs[n], acts[-1])
    ax, ay = ACROBATS_AT
    partner = ()
    if "Kenji" in figs:
        acts.append(act_kenji(figs["Kenji"], ax - 1.1, ay + 0.1))
        partner = acts[-1].flips
    if "Rosa" in figs:
        acts.append(act_rosa(figs["Rosa"], ax + 1.1, ay - 0.1, partner=partner))
    if "Otto" in figs:
        acts.append(act_otto(figs["Otto"], *OTTO_AT))
    for a in acts:
        a.fig.extras(coll)
        a.write()
    report(acts)
    return acts


def report(acts):
    """who is in the picture when, and the closest any two come to each other or to a light pole"""
    import props
    print("performers:")
    for a in acts:
        on = np.nonzero(a.active)[0]
        if len(on) == N:
            print(f"  {a.fig.name:11s} on the spot at ({a.loc[0, 0]:.1f}, {a.loc[0, 1]:.1f})")
            continue
        first = next(f for f in range(N) if a.active[f] and not a.active[f - 1])
        last = next(f for f in range(N) if a.active[f] and not a.active[(f + 1) % N])
        seen = [f for f in on if in_view(a.loc[f, 0], a.loc[f, 1], 0.3)]
        d = np.linalg.norm(np.diff(a.loc[on][:, :2], axis=0), axis=1)
        d = d[d < 1.0]
        print(f"  {a.fig.name:11s} enters {first:4d} leaves {last:4d}  in view {len(seen) / L.FPS:4.1f} s  {d.mean() * L.FPS:.2f} m/s")
    worst = []
    for i, a in enumerate(acts):
        for b in acts[i + 1:]:
            both = a.active & b.active
            if both.any():
                d = np.linalg.norm(a.loc[both][:, :2] - b.loc[both][:, :2], axis=1)
                worst.append((d.min(), a.fig.name, b.fig.name, int(np.nonzero(both)[0][d.argmin()])))
        for px, py in props.POLES:
            d = np.linalg.norm(a.loc[a.active][:, :2] - [px, py], axis=1)
            worst.append((d.min(), a.fig.name, f"pole({px},{py})", int(np.nonzero(a.active)[0][d.argmin()])))
    for d, n1, n2, f in sorted(worst)[:8]:
        print(f"  closest: {n1} - {n2} {d:.2f} m at frame {f}")
