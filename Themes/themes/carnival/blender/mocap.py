"""Movement for the Carnival performers: reads the owner's Mixamo clips (FBX, motion only), re-targets them onto
MakeHuman figures that carry MPFB's Mixamo-compatible skeleton, and stores the result as keyframes.

Licence note: the Mixamo files stay in shared/assets/carnival/mixamo (never packaged). Only the joint rotations are
read; the Mixamo character mesh, armature and action are deleted again straight after sampling.

Everything is worked out with numpy in "armature space" (the figure stands at the origin, Z up, facing -Y):

    Clip            a sampled Mixamo clip: world rotation of every bone at every frame, hips position, rest pose
    Rig             the rest pose of a MakeHuman figure's skeleton
    retarget()      clip frames -> Pose (the wanted armature-space rotation of every bone + hips position)
    Pose            can be resampled in time, cross-faded, mirrored, edited (arms by direction), and turned into
                    joint positions (fk) or keyframes (write_keys)

Quaternions are numpy arrays [..., 4] in (w, x, y, z) order.
"""
import math
import os

import bpy
import numpy as np
from mathutils import Matrix

PFX = "mixamorig:"
# the bones that are keyed (fingers are left in their rest curl)
BONES = ["Hips", "Spine", "Spine1", "Spine2", "Neck", "Head",
         "LeftShoulder", "LeftArm", "LeftForeArm", "LeftHand", "RightShoulder", "RightArm", "RightForeArm", "RightHand",
         "LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase", "RightUpLeg", "RightLeg", "RightFoot", "RightToeBase"]
PARENT = {"Spine": "Hips", "Spine1": "Spine", "Spine2": "Spine1", "Neck": "Spine2", "Head": "Neck",
          "LeftShoulder": "Spine2", "LeftArm": "LeftShoulder", "LeftForeArm": "LeftArm", "LeftHand": "LeftForeArm",
          "RightShoulder": "Spine2", "RightArm": "RightShoulder", "RightForeArm": "RightArm", "RightHand": "RightForeArm",
          "LeftUpLeg": "Hips", "LeftLeg": "LeftUpLeg", "LeftFoot": "LeftLeg", "LeftToeBase": "LeftFoot",
          "RightUpLeg": "Hips", "RightLeg": "RightUpLeg", "RightFoot": "RightLeg", "RightToeBase": "RightFoot"}
# bones whose direction is matched to the clip's (the MakeHuman rest pose has the arms down and the legs apart,
# Mixamo's is a T pose); the others keep their own rest attitude and only take the clip's change of rotation
ALIGN = {"LeftArm", "LeftForeArm", "LeftHand", "RightArm", "RightForeArm", "RightHand",
         "LeftUpLeg", "LeftLeg", "RightUpLeg", "RightLeg"}


# ------------------------------------------------------------------ quaternions
def qmul(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    w1, x1, y1, z1 = np.moveaxis(a, -1, 0)
    w2, x2, y2, z2 = np.moveaxis(b, -1, 0)
    return np.stack([w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
                     w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2], -1)


def qinv(a):
    return np.asarray(a, float) * np.array([1.0, -1.0, -1.0, -1.0])


def qrot(q, v):
    q, v = np.asarray(q, float), np.asarray(v, float)
    u = q[..., 1:]
    w = q[..., :1]
    t = 2.0 * np.cross(u, v)
    return v + w * t + np.cross(u, t)


def qaxis(axis, angle):
    """rotation by angle (radians, may be an array) about an axis"""
    axis = np.asarray(axis, float)
    axis = axis / np.linalg.norm(axis)
    angle = np.asarray(angle, float)
    return np.concatenate([np.cos(angle / 2)[..., None], np.sin(angle / 2)[..., None] * axis], -1)


def qnorm(q):
    return q / np.maximum(np.linalg.norm(q, axis=-1, keepdims=True), 1e-12)


def qbetween(a, b):
    """the smallest rotation that turns direction a into direction b (arrays of vectors)"""
    a = np.asarray(a, float) / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-12)
    b = np.asarray(b, float) / np.maximum(np.linalg.norm(b, axis=-1, keepdims=True), 1e-12)
    a, b = np.broadcast_arrays(a, b)
    c = np.cross(a, b)
    d = np.sum(a * b, -1, keepdims=True)
    q = np.concatenate([1.0 + d, c], -1)
    bad = q[..., 0] < 1e-6                                   # opposite directions: turn about any perpendicular
    if np.any(bad):
        alt = np.cross(a, np.array([0.0, 0.0, 1.0]))
        alt2 = np.cross(a, np.array([1.0, 0.0, 0.0]))
        use = np.where(np.linalg.norm(alt, axis=-1, keepdims=True) > 1e-3, alt, alt2)
        q = np.where(bad[..., None], np.concatenate([np.zeros_like(d), use], -1), q)
    return qnorm(q)


def qlerp(a, b, t):
    """normalised lerp along the short way; t may be an array [F] or a number"""
    a, b = np.asarray(a, float), np.asarray(b, float)
    sgn = np.where(np.sum(a * b, -1, keepdims=True) < 0, -1.0, 1.0)
    t = np.asarray(t, float)
    if t.ndim:
        t = t[..., None]
    return qnorm(a * (1 - t) + b * sgn * t)


def qcontinuous(q):
    """flip signs so neighbouring keys are on the same side (no spin the long way round between keys)"""
    q = np.array(q, float)
    d = np.sum(q[1:] * q[:-1], -1)
    s = np.cumprod(np.where(d < 0, -1.0, 1.0))
    q[1:] *= s[:, None]
    return q


def mat_q(m):
    q = Matrix(m).to_3x3().normalized().to_quaternion()
    return np.array([q.w, q.x, q.y, q.z])


def smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ clips
class Clip:
    """rot[bone] = [F, 4] world rotation, hips = [F, 3] world position of the hips joint (metres), rest[bone] = the
    rest world rotation, rdir[bone] = rest direction of the bone, hip_h = height of the hips joint when standing"""
    pass


_CLIPS = {}


def clip_path(folder, name):
    for f in os.listdir(folder):
        if f.lower() == name.lower() + ".fbx":
            return os.path.join(folder, f)
    return None


def load_clip(folder, name):
    """sample a Mixamo FBX; the imported objects are removed again (nothing of the file stays in the scene)"""
    if name in _CLIPS:
        return _CLIPS[name]
    path = clip_path(folder, name)
    if path is None:
        _CLIPS[name] = None
        return None
    before = {k: set(getattr(bpy.data, k)) for k in ("objects", "meshes", "armatures", "actions", "materials", "images")}
    bpy.ops.import_scene.fbx(filepath=path, use_anim=True, ignore_leaf_bones=True, automatic_bone_orientation=False)
    arm = next(o for o in bpy.data.objects if o not in before["objects"] and o.type == "ARMATURE")
    for o in bpy.data.objects:                           # the Mixamo mesh is not needed: drop it before evaluating
        if o not in before["objects"] and o.type == "MESH":
            bpy.data.objects.remove(o)
    act = arm.animation_data.action
    f0, f1 = (int(round(v)) for v in act.frame_range)
    sc = bpy.context.scene
    keep = sc.frame_current
    c = Clip()
    c.name = name
    c.frames = f1 - f0 + 1
    mw = arm.matrix_world.copy()
    c.rest, c.rdir, c.rhead = {}, {}, {}
    for b in BONES:
        bone = arm.data.bones[PFX + b]
        m = mw @ bone.matrix_local
        c.rest[b] = mat_q(m)
        c.rdir[b] = np.array((mw @ bone.tail_local) - (mw @ bone.head_local))
        c.rhead[b] = np.array(mw @ bone.head_local)
    rot = {b: [] for b in BONES}
    hips = []
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        for b in BONES:
            pb = arm.pose.bones[PFX + b]
            rot[b].append(mat_q(mw @ pb.matrix))
        hips.append(np.array((mw @ arm.pose.bones[PFX + "Hips"].matrix).translation))
    sc.frame_set(keep)
    c.rot = {b: qcontinuous(np.array(v)) for b, v in rot.items()}
    c.hips = np.array(hips)
    c.hip_h = c.rhead["Hips"][2]
    for k, old in before.items():                           # leave nothing of the FBX behind
        coll = getattr(bpy.data, k)
        for d in list(coll):
            if d not in old:
                coll.remove(d)
    _CLIPS[name] = c
    return c


# ------------------------------------------------------------------ the figure's skeleton
class Rig:
    def __init__(self, arm):
        self.arm = arm
        self.rest, self.head, self.rdir, self.len = {}, {}, {}, {}
        for b in BONES:
            bone = arm.data.bones[PFX + b]
            self.rest[b] = mat_q(bone.matrix_local)
            self.head[b] = np.array(bone.head_local)
            self.rdir[b] = np.array(bone.tail_local - bone.head_local)
            self.len[b] = float(np.linalg.norm(self.rdir[b]))
        # offsets of each joint from its parent's joint, in the parent's rest frame
        self.off = {b: qrot(qinv(self.rest[p]), self.head[b] - self.head[p]) for b, p in PARENT.items()}
        leg = self.len["LeftUpLeg"] + self.len["LeftLeg"]
        self.ankle_h = self.head["LeftFoot"][2]
        # height of the hips joint when the legs hang straight down (the clips' legs do)
        self.hip_h = self.ankle_h + leg + (self.head["Hips"][2] - self.head["LeftUpLeg"][2])
        self.rest_inv = {b: qinv(self.rest[b]) for b in BONES}
        self.local_rest_inv = {b: qinv(qmul(qinv(self.rest[p]), self.rest[b])) for b, p in PARENT.items()}
        self.hand_tip = {}
        for side in ("Left", "Right"):
            # where the palm is, in the hand bone's rest frame (a ball sits here)
            mid = arm.data.bones.get(PFX + side + "HandMiddle1")
            p = np.array(mid.head_local) if mid else self.head[side + "Hand"] + self.rdir[side + "Hand"]
            self.hand_tip[side] = qrot(qinv(self.rest[side + "Hand"]), p - self.head[side + "Hand"])


class Pose:
    """rot[bone] = [F, 4] wanted armature-space rotation; hips = [F, 3] position of the hips joint"""

    def __init__(self, rot, hips):
        self.rot, self.hips = rot, hips

    @property
    def n(self):
        return len(self.hips)

    def copy(self):
        return Pose({b: v.copy() for b, v in self.rot.items()}, self.hips.copy())

    def sample(self, t, cyclic=False):
        """the pose at fractional frame numbers t (array). cyclic: the last frame equals the first (a loop)"""
        t = np.asarray(t, float)
        n = self.n
        if cyclic:
            t = np.mod(t, n - 1)
        t = np.clip(t, 0, n - 1)
        i0 = np.minimum(np.floor(t).astype(int), n - 2)
        fr = t - i0
        return Pose({b: qlerp(v[i0], v[i0 + 1], fr) for b, v in self.rot.items()},
                    self.hips[i0] * (1 - fr[:, None]) + self.hips[i0 + 1] * fr[:, None])

    def blend(self, other, w):
        """cross-fade to another pose of the same length: w [F] = 0 keeps this one, 1 gives the other"""
        w = np.asarray(w, float)
        return Pose({b: qlerp(v, other.rot[b], w) for b, v in self.rot.items()},
                    self.hips * (1 - w[:, None]) + other.hips * w[:, None])

    def mirrored(self):
        """left and right swapped (reflected in the figure's middle plane)"""
        def other(b):
            return b.replace("Left", "#").replace("Right", "Left").replace("#", "Right")
        return Pose({other(b): v * np.array([1.0, 1.0, -1.0, -1.0]) for b, v in self.rot.items()},
                    self.hips * np.array([-1.0, 1.0, 1.0]))

    def turned(self, angle):
        """the whole figure turned about the vertical through the origin (angle: number or [F])"""
        q = qaxis((0, 0, 1), np.broadcast_to(np.asarray(angle, float), (self.n,)))
        return Pose({b: qmul(q, v) for b, v in self.rot.items()}, qrot(q, self.hips))

    def turn_bone(self, bone, axis, angle, chain=()):
        """turn a bone (and the listed bones hanging from it) about an armature-space axis through its joint"""
        q = qaxis(axis, np.broadcast_to(np.asarray(angle, float), (self.n,)))
        for b in (bone, *chain):
            self.rot[b] = qmul(q, self.rot[b])

    def point_bone(self, rig, bone, direction, w=None, roll_from=None):
        """aim a bone along an armature-space direction ([F, 3]); w [F] blends from the present pose"""
        cur = qrot(self.rot[bone], qrot(rig.rest_inv[bone], rig.rdir[bone]))
        new = qmul(qbetween(cur, direction), self.rot[bone])
        self.rot[bone] = new if w is None else qlerp(self.rot[bone], new, w)


def retarget(clip, rig, in_place=True):
    """the clip's frames on this figure. in_place removes the clip's average sideways/forward drift of the hips."""
    rot = {}
    for b in BONES:
        d = qmul(clip.rot[b], qinv(clip.rest[b]))                       # the clip's change from its rest pose
        base = rig.rest[b]
        if b in ALIGN:
            base = qmul(qbetween(rig.rdir[b], clip.rdir[b]), base)
        rot[b] = qnorm(qmul(d, base))
    k = rig.hip_h / clip.hip_h
    hips = clip.hips * k
    if in_place:
        hips[:, :2] -= hips[:, :2].mean(0)
    return Pose(rot, hips)


def fk(rig, pose):
    """joint positions [F, 3] of every keyed bone, plus the palms ('LeftPalm', 'RightPalm') and toe tips"""
    pos = {"Hips": pose.hips}
    for b in BONES[1:]:
        p = PARENT[b]
        pos[b] = pos[p] + qrot(qmul(pose.rot[p], rig.rest_inv[p]), rig.head[b] - rig.head[p])
    for side in ("Left", "Right"):
        h = side + "Hand"
        pos[side + "Palm"] = pos[h] + qrot(pose.rot[h], rig.hand_tip[side])
        t = side + "ToeBase"
        pos[side + "Toe"] = pos[t] + qrot(qmul(pose.rot[t], rig.rest_inv[t]), rig.rdir[t])
    return pos


def ground(rig, pose, sole=0.0, per_frame=False):
    """lift or lower the hips so the lowest ankle over the clip stands at the rest ankle height (feet on the ground)"""
    pos = fk(rig, pose)
    low = np.minimum(pos["LeftFoot"][:, 2], pos["RightFoot"][:, 2])
    pose.hips[:, 2] += (rig.ankle_h + sole) - (low if per_frame else low.min())
    return pose


def stride_speed(rig, pose):
    """metres per clip frame the ground slides back under an in-place walk: the planted foot's backward speed"""
    pos = fk(rig, pose)
    v = []
    for a, b in (("LeftFoot", "RightFoot"), ("RightFoot", "LeftFoot")):
        planted = pos[a][:, 2] < pos[b][:, 2]
        dy = np.gradient(pos[a][:, 1])
        v.append(dy[planted & (dy > 0)])
    v = np.concatenate(v)
    return float(np.median(v)) if len(v) else 0.0


# ------------------------------------------------------------------ keyframes
def _lin():
    return bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items["LINEAR"].value


def new_action(idblock, name):
    act = bpy.data.actions.new(name)
    if idblock.animation_data is None:
        idblock.animation_data_create()
    idblock.animation_data.action = act
    slot = act.slots.new(id_type="OBJECT", name=idblock.name)
    idblock.animation_data.action_slot = slot
    strip = act.layers.new("Keys").strips.new(type="KEYFRAME")
    return strip.channelbag(slot, ensure=True)


def put(bag, path, index, frames, values, group=None):
    fc = bag.fcurves.new(path, index=index) if group is None else bag.fcurves.new(path, index=index, group_name=group)
    kp = fc.keyframe_points
    kp.add(len(frames))
    co = np.empty(len(frames) * 2, np.float32)
    co[0::2], co[1::2] = frames, values
    kp.foreach_set("co", co)
    kp.foreach_set("interpolation", np.full(len(frames), _lin(), np.int32))
    fc.update()


def write_keys(rig, pose, frames, root_loc, root_rotz, extra=None):
    """store a pose track on the armature: object location + heading, hips location and every keyed bone's rotation.
    frames [F] may hold fractional frames (the jump keys either side of a wrap)."""
    arm = rig.arm
    bag = new_action(arm, arm.name + "Move")
    arm.rotation_mode = "XYZ"
    for i in range(3):
        put(bag, "location", i, frames, root_loc[:, i])
    put(bag, "rotation_euler", 2, frames, root_rotz)
    world = {}
    for b in BONES:
        pb = arm.pose.bones[PFX + b]
        pb.rotation_mode = "QUATERNION"
        if b == "Hips":
            basis = qmul(rig.rest_inv[b], pose.rot[b])
            loc = qrot(rig.rest_inv[b], pose.hips - rig.head[b])
            for i in range(3):
                put(bag, f'pose.bones["{PFX + b}"].location', i, frames, loc[:, i], b)
        else:
            p = PARENT[b]
            basis = qmul(rig.local_rest_inv[b], qmul(qinv(pose.rot[p]), pose.rot[b]))
        basis = qcontinuous(qnorm(basis))
        for i in range(4):
            put(bag, f'pose.bones["{PFX + b}"].rotation_quaternion', i, frames, basis[:, i], b)
    return bag
