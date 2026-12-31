"""The sauropod's own motion, built on the Paluxysaurus skeleton: standing idle and the rear-up-and-feed cycle.

The download has one clip (a walk) and a bind pose on tiptoe, so everything here is worked out in plain Python on a
copy of the skeleton (dino_core.Skeleton: forward kinematics, no scene updates) and baked to keyframes on every
frame. Nothing uses constraints or drivers, so an animal is just an armature with an action.

How a pose is made (pose()):
  * standing base: each leg takes its joint angles from the walk clip at the moment that foot is flat and under the
    body (mid-stance), so the feet are flat on the walk's ground level;
  * the pelvis (j_hips, parent of legs, spine and tail) is moved and pitched; three spine bones add more curve;
  * the shoulder girdle (j_neckBase is a separate root in this rig) is carried rigidly by the last spine bone;
  * hind feet stay planted: analytic two-bone IK from hip to the fixed ankle, the foot kept flat;
  * fore feet: IK to their planted spots, or to a hanging point under the shoulders once they have lifted off;
  * the tail is laid out bone by bone: it follows the pelvis down until it meets the ground, then lies along it
    (the third support), keeping the model's own curve when the animal stands;
  * neck, head and jaw get the browsing motion, with a delay growing towards the head (follow-through).

The rear-up cycle over one loop (u = 0..1, shifted by `phase` per animal), see timeline():
  0.00-0.08  stands, head lowish, looking about     0.30-0.68  feeding at full height: reaches, tugs, chews, sways
  0.08-0.17  gathers: sinks back onto the hind legs 0.68-0.81  lets itself down, slowly then faster
  0.13-0.31  rises; fore feet leave one at a time    0.81-0.90  fore feet land one at a time, chest dips, neck and
             tail meets the ground and takes weight              tail follow through; then stands again
"""
import math

from mathutils import Matrix, Quaternion, Vector

import dino_core as C

N = C.N
PRE = "ANIM_P:j_"
HIPS = PRE + "hips"
SPINE = [PRE + f"spine_0{i}_bind" for i in (1, 2, 3)]
SPINE_END = PRE + "spine_04"
NECKBASE = PRE + "neckBase"
NECK = [PRE + f"neck_0{i}_bind" for i in range(1, 8)]
HEAD, MOUTH, JAW = PRE + "head_01_bind", PRE + "head_02", PRE + "jaw_01_bind"
TAIL = [PRE + f"tail_{i:02d}_bind" for i in range(1, 11)]
TAIL_END = PRE + "tail_11"
HIND = {s: [PRE + f"{s}_hip_bind", PRE + f"{s}_thigh_bind", PRE + f"{s}_knee_bind", PRE + f"{s}_ankle_bind",
            PRE + f"{s}_ball_bind"] for s in ("left", "right")}
FORE = {s: [PRE + f"{s}_clavical_bind", PRE + f"{s}_shoulder_bind", PRE + f"{s}_elbo_bind",
            PRE + f"{s}_ankle_bind.001"] for s in ("left", "right")}
TAU = math.tau


def bump(a, m, b, x):
    """0 at a, 1 at m, 0 at b, smooth"""
    if x <= a or x >= b:
        return 0.0
    return C.smooth(a, m, x) if x < m else 1.0 - C.smooth(m, b, x)


clip_curves, clip_pose = C.clip_curves, C.clip_pose          # (the walk clip, read in Python)


def stand_pose(proto, sk):
    """the standing base pose: each leg's joints from the walk clip at that foot's mid-stance. Cached per species."""
    if "stand" in proto.extra:
        return proto.extra["stand"]
    act, a0, a1 = proto.clips["walk"]
    curves = clip_curves(act)
    pose = {}
    for chains in (HIND, FORE):
        for side, chain in chains.items():
            ankle = chain[3]
            bones = list(chain) + [b.name for b in sk.arm.data.bones[ankle].children_recursive]
            track = []
            for f in range(int(a0), int(a1)):
                p = clip_pose(curves, f, bones)
                m = sk.solve(p, [ankle])
                track.append((f, sk.head(m, ankle), p))
            zs = [t[1].z for t in track]
            low = [t for t in track if t[1].z < min(zs) + 0.15 * (max(zs) - min(zs))]
            xs = sorted(t[1].x for t in low)
            mid = xs[len(xs) // 2]
            f, pos, p = min(low, key=lambda t: abs(t[1].x - mid))
            pose.update(p)
    proto.extra["stand"] = pose
    return pose


# ------------------------------------------------------------------ the rig
class Rig:
    def __init__(self, animal):
        self.a = animal
        arm = animal.arm
        self.sk = sk = C.Skeleton(arm, animal.fit.matrix_basis @ arm.matrix_basis)
        self.m = animal.scale                                   # one design metre, in root units
        self.base = dict(stand_pose(animal.proto, sk))
        mats = sk.solve(self.base)
        self.rest_mats = mats
        # planted feet: ankle position and orientation (armature space) in the standing pose
        self.planted = {}
        for chains in (HIND, FORE):
            for side, chain in chains.items():
                ankle = chain[3]
                self.planted[ankle] = (mats[ankle].translation.copy(), mats[ankle].to_quaternion())
        self.hind_mid = sum((sk.head(mats, HIND[s][3]) for s in HIND), Vector()) / 2
        self.fore_mid = sum((sk.head(mats, FORE[s][3]) for s in FORE), Vector()) / 2
        self.hip0 = sk.head(mats, HIPS)
        # tail: bone lengths and rest elevations (tip-up positive), root space
        pts = [sk.head(mats, b) for b in TAIL + [TAIL_END]]
        self.tail_len = [(pts[i + 1] - pts[i]).length for i in range(len(TAIL))]
        self.tail_elev = [math.atan2(pts[i + 1].z - pts[i].z, -(pts[i + 1].x - pts[i].x)) for i in range(len(TAIL))]
        n = len(TAIL)
        self.tail_rad = [self.m * max(0.24, 0.80 * (1 - i / (n + 0.5)) ** 1.25 + 0.05) for i in range(n + 1)]
        self.nb_rel = sk.rest[SPINE_END].inverted() @ sk.rest[NECKBASE]
        self.fore_len = {}
        for side, chain in FORE.items():
            self.fore_len[side] = (mats[chain[2]].translation - mats[chain[1]].translation).length + \
                                  (mats[chain[3]].translation - mats[chain[2]].translation).length

    # -- helpers
    def _set_world_rot(self, pose, bone, q_world):
        self.sk.set_world_rot(pose, bone, q_world)

    def _ik(self, pose, upper, lower, end, target, pole_root):
        self.sk.ik2(pose, upper, lower, end, target, pole_root)

    # -- one pose
    def pose(self, c):
        """c: control values (see controls()). Returns {bone: (quaternion, location)}"""
        sk, m = self.sk, self.m
        pose = dict(self.base)
        rot = sk.rot
        # pelvis and spine
        pose[HIPS] = (rot(HIPS, c["hip_pitch"], c["hip_yaw"], c["hip_roll"]),
                      sk.loc(HIPS, (c["hip_x"] * m, c["hip_y"] * m, c["hip_z"] * m)))
        for i, b in enumerate(SPINE):
            pose[b] = (rot(b, c["spine_pitch"][i], c["spine_yaw"][i], c["spine_roll"][i]), None)
        # the shoulder girdle rides on the last spine bone
        M4 = sk.solve(pose, [SPINE_END])[SPINE_END]
        want = M4 @ self.nb_rel
        basis = sk.rest[NECKBASE].inverted() @ want
        drop = sk.loc(NECKBASE, (0, 0, c["chest_drop"] * m))                 # fore-leg compression on landing
        pose[NECKBASE] = (basis.to_quaternion(), basis.translation + drop)
        # neck, head, jaw
        for i, b in enumerate(NECK):
            pose[b] = (rot(b, c["neck_pitch"][i], c["neck_yaw"][i], c["neck_roll"][i]), None)
        pose[HEAD] = (rot(HEAD, c["head_pitch"], c["head_yaw"], c["head_roll"]), None)
        pose[JAW] = (rot(JAW, -c["jaw"]), None)
        # tail: laid out from the pelvis to the ground
        tw = c["tail_brace"]
        mt = sk.solve(pose, [TAIL[0]])
        z = sk.head(mt, TAIL[0]).z
        prev = -c["hip_pitch"]                          # elevation change inherited from the pelvis
        for i, b in enumerate(TAIL):
            e_rigid = self.tail_elev[i] + prev          # where this bone would point with no bend of its own
            want_e = e_rigid
            if tw > 0:
                # approach the ground like a hanging rope: each bone takes up a share of the height that is left,
                # so the tail meets the ground gently and then lies along it (never through it)
                clear = z - self.tail_rad[i + 1]
                share = 1.0 - math.exp(-self.tail_len[i] / (2.4 * m))
                lay = -math.asin(max(-0.35, min(0.97, clear * (share if clear > 0 else 1.0) / self.tail_len[i])))
                bend = lay - e_rigid
                lim = math.radians((15.0, 21.0, 27.0, 33.0, 38.0)[min(i, 4)])     # no kink at the tail's base
                bend = max(-lim, min(lim, bend))
                want_e = e_rigid + tw * bend
            want_e += c["tail_pitch"][i]
            floor_e = math.asin(max(-1.0, min(1.0, (self.tail_rad[i + 1] * 0.9 - z) / self.tail_len[i])))
            if tw > 0 and want_e < floor_e:              # never through the ground
                want_e = e_rigid + (1 - tw) * (want_e - e_rigid) + tw * (floor_e - e_rigid) if tw < 1 else floor_e
            d = want_e - e_rigid                        # elevation change wanted at this joint
            pose[b] = (rot(b, -d, c["tail_yaw"][i], 0.0), None)
            prev += d
            z += self.tail_len[i] * math.sin(want_e)
        # hind legs: planted, feet flat
        for side, chain in HIND.items():
            pos, q = self.planted[chain[3]]
            self._ik(pose, chain[1], chain[2], chain[3], pos, (1, 0, 0.2))
            self._set_world_rot(pose, chain[3], q)
        # fore legs: planted, or hanging under the shoulders
        for side, chain in FORE.items():
            g = c["fore_lift"][side]
            pos, q = self.planted[chain[3]]
            if g > 0:
                ms = sk.solve(pose, [chain[1]])
                S = sk.head(ms, chain[1])
                hx, hz = c["fore_hang"][side]
                hang = Vector((S.x + hx * m, S.y * 0.92, S.z - self.fore_len[side] * sk.scale * hz))
                hang.z = max(hang.z, (sk.to_root @ pos).z)
                step = Vector((0, 0, c["fore_step"][side] * m))
                tgt_root = (sk.to_root @ pos).lerp(hang, g) + step
                tgt = sk.inv_root @ tgt_root
            else:
                tgt = pos
            self._ik(pose, chain[1], chain[2], chain[3], tgt, (-1, 0, 0.1))
            if g < 1:
                q_hang = sk.solve(pose, [chain[3]])[chain[3]].to_quaternion()
                self._set_world_rot(pose, chain[3], q if g <= 0 else q.slerp(q_hang, g))
            if g > 0:                                    # the hand droops from the wrist
                qa, la = pose[chain[3]]
                pose[chain[3]] = (qa @ rot(chain[3], -c["wrist_droop"] * g), la)
        return pose

    def mouth(self, pose):
        return self.sk.head(self.sk.solve(pose, [MOUTH]), MOUTH)

    # -- keyframes
    def bake(self, control_fn):
        """control_fn(frame) -> controls; keys every posed bone on every frame"""
        arm = self.a.arm
        C.clear_anim(arm)
        rows = {}
        last = {}
        for f in C.FRAMES:
            p = self.pose(control_fn(f))
            for b, (q, l) in p.items():
                if q is None:
                    q = Quaternion()
                if b in last and last[b].dot(q) < 0:
                    q = -q
                last[b] = q
                r = rows.setdefault(b, ([], []))
                r[0].append(tuple(q))
                r[1].append(tuple(l) if l is not None else (0.0, 0.0, 0.0))
        for b, (qs, ls) in rows.items():
            pb = arm.pose.bones[b]
            pb.rotation_mode = "QUATERNION"
            C.key_vector(pb, "rotation_quaternion", qs)
            if any(abs(v) > 1e-7 for l in ls for v in l):
                C.key_vector(pb, "location", ls)

    def apply(self, pose):
        """set a pose directly (static tests)"""
        for b, (q, l) in pose.items():
            pb = self.a.arm.pose.bones[b]
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = q if q is not None else Quaternion()
            pb.location = l if l is not None else (0, 0, 0)


def controls():
    """neutral control values (the standing base pose)"""
    return dict(hip_x=0.0, hip_y=0.0, hip_z=0.0, hip_pitch=0.0, hip_yaw=0.0, hip_roll=0.0,
                spine_pitch=[0.0] * 3, spine_yaw=[0.0] * 3, spine_roll=[0.0] * 3, chest_drop=0.0,
                neck_pitch=[0.0] * 7, neck_yaw=[0.0] * 7, neck_roll=[0.0] * 7,
                head_pitch=0.0, head_yaw=0.0, head_roll=0.0, jaw=0.0,
                tail_brace=0.0, tail_pitch=[0.0] * 10, tail_yaw=[0.0] * 10,
                fore_lift={"left": 0.0, "right": 0.0}, fore_hang={"left": (0.9, 0.93), "right": (0.9, 0.93)},
                fore_step={"left": 0.0, "right": 0.0}, wrist_droop=math.radians(30))


R = math.radians
NECK_SHARE = [0.26, 0.21, 0.17, 0.13, 0.10, 0.08, 0.05]          # how a neck bend is spread, base to head
NECK_SHARE_TOP = [0.04, 0.07, 0.11, 0.15, 0.19, 0.21, 0.23]       # a bend carried mostly by the upper neck
NECK_ARC = [0.08, 0.13, 0.17, 0.19, 0.18, 0.15, 0.10]             # the reaching arc: an even curve, stiff at the base


def rear_controls(u, amp=1.0, bend=R(40), seed=0.0, neck_rest=R(-14), side=1.0):
    """the rear-up cycle at loop position u (0..1). amp scales how far it rears; seed varies the small motions;
    side = +1 / -1 mirrors which fore foot leaves first and which way it sways."""
    c = controls()
    u = C.frac(u)
    s1 = seed * TAU

    def w_at(x):
        x = C.frac(x)
        up = C.smoother(0.13, 0.31, x) + 0.035 * bump(0.27, 0.315, 0.38, x)
        t = min(1.0, max(0.0, (x - 0.68) / 0.13))
        down = 0.55 * (t * t * t * (t * (6 * t - 15) + 10)) + 0.45 * t * t
        return up * (1.0 - down) if x >= 0.68 else up

    def land_at(x):                                  # the bounce after the fore feet land
        x = C.frac(x)
        d = x - 0.808
        if d < 0 and x < 0.2:
            d = x + 1 - 0.808
        if d < 0:
            return 0.0
        return math.exp(-d / 0.022) * math.sin(TAU * d / 0.062)

    w = w_at(u)
    crouch = bump(0.075, 0.125, 0.20, u) + 0.35 * bump(0.64, 0.69, 0.74, u)
    feed = C.smooth(0.31, 0.37, u) * (1 - C.smooth(0.64, 0.69, u))          # 1 while browsing at the top
    low = 1.0 - C.smooth(0.07, 0.16, u) + C.smooth(0.84, 0.93, u)             # 1 while standing
    land = land_at(u)
    # --- pelvis: back and down onto the hind legs, then pitched up
    c["hip_pitch"] = amp * R(39) * w - R(2.0) * crouch * (1 - w) + R(0.5) * math.sin(TAU * 9 * u + s1) * feed
    c["hip_x"] = -0.50 * crouch * (1 - w) - 0.95 * w * amp
    c["hip_z"] = -0.38 * crouch * (1 - 0.5 * w) - 0.55 * w * amp - 0.05 * land
    c["hip_y"] = side * (0.10 * math.sin(TAU * 3 * u + s1) * (0.4 + 0.6 * feed) + 0.06 * math.sin(TAU * 2 * u))
    c["hip_roll"] = side * R(1.2) * math.sin(TAU * 3 * u + s1 + 0.6) * feed
    c["hip_yaw"] = side * R(1.5) * math.sin(TAU * 2 * u + s1) * feed
    sp = [R(5.5), R(7.0), R(7.5)]
    breath = math.sin(TAU * 11 * u + s1)
    for i in range(3):
        c["spine_pitch"][i] = amp * sp[i] * w_at(u - 0.004 * (i + 1)) - R(1.5) * crouch * (1 - w) \
            + R(0.35) * breath * (i == 1) - R(2.2) * land * (i > 0)
        c["spine_yaw"][i] = side * R(1.6) * math.sin(TAU * 3 * u + s1 + 0.5 * i) * feed
    c["chest_drop"] = -0.20 * max(0.0, land) - 0.07 * land
    # --- neck: at rest it rises 45 deg from the back; reared, it arcs forward (by `bend`) over to the foliage
    tug_t = C.frac(12 * u + seed)
    tugp = feed * (math.sin(math.pi * min(1.0, tug_t / 0.55)) ** 2 if tug_t < 0.55 else 0.0)
    for i in range(7):
        wl = w_at(u - 0.0035 * (i + 2))                                       # follow-through: later towards the head
        wd = wl - w
        reach = -bend * NECK_ARC[i] * wl
        rest = neck_rest * NECK_SHARE[i] * (1 - wl)
        lowb = R(-26) * NECK_SHARE[i] * low * (0.55 + 0.45 * math.sin(TAU * 2 * u + s1))
        gather = R(-16) * NECK_SHARE[i] * crouch * (1 - w)
        lag = R(55) * NECK_SHARE_TOP[i] * wd                                 # the head lags the body both ways
        nod = -R(16) * NECK_SHARE_TOP[i] * land_at(u - 0.006 * (i + 1))
        pull = R(13) * NECK_SHARE_TOP[i] * tugp                              # pulls back to strip a branch
        wander = feed * (R(9) * math.sin(TAU * 4 * u + s1) + R(5) * math.sin(TAU * 7 * u + 1.3 + s1)) * NECK_SHARE_TOP[i]
        c["neck_pitch"][i] = reach + rest + lowb + gather + lag + nod + pull + wander
        yaw = feed * (R(30) * math.sin(TAU * 3 * u + s1 + 0.4) + R(12) * math.sin(TAU * 5 * u + s1)) \
            + low * (R(34) * math.sin(TAU * 2 * u + s1 + 1.0) + R(10) * math.sin(TAU * 5 * u + s1))
        c["neck_yaw"][i] = side * yaw * NECK_SHARE_TOP[i]
    # the head is held steady in space (as animals do) while the body turns under it, with a little lag
    carried = c["hip_pitch"] + sum(c["spine_pitch"]) + sum(c["neck_pitch"])
    carried_lag = amp * R(39 + 20) * w_at(u - 0.03) - bend * w_at(u - 0.035)
    want = R(-16) * low + R(-20) * feed + R(-8) * (1 - low) * (1 - feed) - R(15) * tugp \
        + R(6) * feed * math.sin(TAU * 7 * u + s1) - R(10) * land_at(u - 0.05)
    c["head_pitch"] = want - (0.8 * carried + 0.2 * (carried_lag + carried - (amp * R(59) * w - bend * w)))
    c["head_yaw"] = side * (R(10) * math.sin(TAU * 5 * u + s1 + 0.8) * feed + R(12) * low * math.sin(TAU * 3 * u + s1))
    c["head_roll"] = side * R(7) * math.sin(TAU * 4 * u + s1) * feed
    chew = (0.5 + 0.5 * math.sin(TAU * 96 * u)) * (feed * (1 - tugp) * 0.9 + 0.5 * low * max(0.0, math.sin(TAU * 3 * u + s1)))
    c["jaw"] = R(5) * chew + R(12) * tugp * (1 if tug_t < 0.2 else 0.3)
    # --- tail: down to the ground as the weight goes back, sways gently when free
    c["tail_brace"] = min(1.0, C.smooth(0.0, 0.5, crouch) * 0.55 + C.smooth(0.02, 0.35, w) + 0.0)
    free = 1.0 - 0.8 * C.smooth(0.05, 0.4, w)
    for i in range(10):
        ph = TAU * 3 * (u - 0.012 * i) + s1
        c["tail_yaw"][i] = side * (R(2.2 + 0.5 * i) * math.sin(ph) * free + R(0.8) * math.sin(TAU * 5 * u - 0.5 * i) * (1 - free))
        c["tail_pitch"][i] = R(0.5 + 0.25 * i) * math.sin(TAU * 4 * (u - 0.01 * i) + s1) * free \
            + R(1.6) * land_at(u - 0.004 * i) * (i > 1) + R(1.5) * (i / 9) * (w_at(u - 0.02) - w) * 6 * free
    # --- fore feet: one leaves, then the other; they hang, paddle a little, and land one at a time
    order = ("left", "right") if side > 0 else ("right", "left")
    for k, sname in enumerate(order):
        off, on = 0.150 + 0.022 * k, 0.792 + 0.018 * k
        g = C.smooth(off, off + 0.05, u) * (1 - C.smooth(on - 0.045, on, u))
        c["fore_lift"][sname] = g
        swing = 0.10 * math.sin(TAU * 5 * u + s1 + k * 2.4) * feed
        c["fore_hang"][sname] = (0.02 + 0.10 * w + 0.22 * k + swing,          # nearly plumb under the shoulder: heavy limbs
                                 0.988 - 0.03 * k - 0.03 * feed * (0.5 + 0.5 * math.sin(TAU * 4 * u + k * 1.7 + s1)))
        c["fore_step"][sname] = 0.35 * bump(off, off + 0.03, off + 0.07, u) + 0.25 * bump(on - 0.06, on - 0.03, on, u)
    c["wrist_droop"] = R(20)
    return c


def idle_controls(u, seed=0.0, neck=0.0, look=R(28), browse_low=0.0, side=1.0):
    """standing: weight shifts, breathing, tail sway, slow head turns. neck = extra neck angle (radians; negative
    lowers it), look = how far the head swings side to side, browse_low 0..1 = dips the head to low plants and
    back twice a loop."""
    c = controls()
    u = C.frac(u)
    s1 = seed * TAU
    sway = math.sin(TAU * 2 * u + s1)
    c["hip_y"] = side * 0.16 * sway
    c["hip_roll"] = side * R(1.0) * math.sin(TAU * 2 * u + s1 + 0.5)
    c["hip_z"] = -0.05 - 0.04 * math.sin(TAU * 4 * u + s1) ** 2
    c["hip_x"] = 0.08 * math.sin(TAU * 1 * u + s1)
    c["hip_pitch"] = R(0.7) * math.sin(TAU * 3 * u + s1)
    breath = math.sin(TAU * 11 * u + s1)
    c["spine_pitch"][1] = R(0.4) * breath
    for i in range(3):
        c["spine_yaw"][i] = side * R(2.0) * math.sin(TAU * 2 * u + s1 + 0.4 * i + 0.8)
    dip = browse_low * (0.5 - 0.5 * math.cos(TAU * 2 * u + s1 * 0.5)) ** 1.5
    for i in range(7):
        ph = u - 0.006 * i
        c["neck_pitch"][i] = neck * NECK_SHARE[i] + R(-62) * dip * NECK_SHARE[i] \
            + R(5) * math.sin(TAU * 3 * ph + s1) * NECK_SHARE_TOP[i] + R(3) * math.sin(TAU * 7 * ph + s1) * NECK_SHARE_TOP[i]
        c["neck_yaw"][i] = side * (look * math.sin(TAU * 2 * ph + s1 + 1.0) + 0.35 * look * math.sin(TAU * 5 * ph + s1)) * NECK_SHARE_TOP[i]
    c["head_pitch"] = R(-8) + R(-30) * dip * 0.4 + R(5) * math.sin(TAU * 5 * u + s1)
    c["head_yaw"] = side * 0.3 * look * math.sin(TAU * 3 * u + s1 + 0.5)
    c["head_roll"] = side * R(4) * math.sin(TAU * 3 * u + s1)
    c["jaw"] = R(4.5) * (0.5 + 0.5 * math.sin(TAU * 96 * u)) * max(0.0, math.sin(TAU * 4 * u + s1)) * (0.4 + 0.6 * dip)
    for i in range(10):
        ph = TAU * 3 * (u - 0.014 * i) + s1
        c["tail_yaw"][i] = side * R(2.6 + 0.6 * i) * math.sin(ph)
        c["tail_pitch"][i] = R(0.5 + 0.3 * i) * math.sin(TAU * 2 * (u - 0.012 * i) + s1 + 1.0)
    return c


def solve_reach(rig, foliage_height, reach=None, amp=1.0, seed=0.0, neck_rest=R(-14)):
    """find how far the neck arcs forward (bend) so the mouth's middle browsing height is foliage_height (metres
    above the feet). With `reach` (metres the mouth should be ahead of the hind feet) the amount of rearing (amp) is
    solved too; otherwise amp stays as given. Returns (amp, bend, mouth position)."""
    us = (0.40, 0.46, 0.52, 0.58)

    def mouth(amp, bend):
        ps = [rig.mouth(rig.pose(rear_controls(u, amp, bend, seed, neck_rest))) for u in us]
        return sum(ps, Vector()) / len(ps)

    def bend_for(amp):
        lo, hi = R(-25), R(125)
        for _ in range(13):
            mid = (lo + hi) / 2
            if mouth(amp, mid).z > foliage_height:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    if reach is not None:
        lo, hi = 0.45, 1.3
        for _ in range(9):                               # more rearing -> the mouth comes back towards the feet
            mid = (lo + hi) / 2
            if mouth(mid, bend_for(mid)).x - rig.hind_mid.x > reach:
                lo = mid
            else:
                hi = mid
        amp = (lo + hi) / 2
    bend = bend_for(amp)
    return amp, bend, mouth(amp, bend)
