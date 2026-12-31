"""Lightning backdrop: the bolts (randomised fractal channels with side forks) and the timetable of the loop.

No Blender here: bolt() returns polylines with radii, EVENTS and SHEETS say what happens when. scene.py turns them
into curve objects, point lights and keyframes.

Each strike is a few return strokes down the same channel (the forks light on the first stroke only), each stroke a
bright frame followed by a decay that the next stroke interrupts, and an afterglow after the last one (strokes()).
Everything lies well inside frames 1..N-1, so frame 0 and frame N are both quiet and the loop is exact.
"""
import math

import numpy as np


def jag(rng, a, b, rough, min_len, flat=0.45):
    """a jagged path from a to b: midpoint displacement, repeated until every piece is shorter than min_len"""
    pts = [np.asarray(a, float), np.asarray(b, float)]
    squash = np.array([1.0, 1.0, flat])
    while True:
        longest = max(np.linalg.norm(q - p) for p, q in zip(pts, pts[1:]))
        if longest < min_len:
            return np.array(pts)
        new = [pts[0]]
        for p, q in zip(pts, pts[1:]):
            ln = np.linalg.norm(q - p)
            if ln > min_len:
                new.append((p + q) / 2 + rng.normal(0, 1, 3) * squash * rough * ln)
            new.append(q)
        pts = new


def bolt(seed, top, ground, radius, forks=7, crawler=False, floor=None, dip=None, fine=0):
    """-> (main, branches): lists of (points Nx3, radii N). `floor(x, y)` is the ground height (forks stop above it).
    A crawler with `dip` leaves the cloud at `top`, runs along under the cloud base at height `dip` and goes back up
    into the cloud at `ground`; its forks spread out level under the base. `fine` adds a further level of thin side forks."""
    rng = np.random.default_rng(seed)
    top, ground = np.asarray(top, float), np.asarray(ground, float)
    seg = max(8.0, np.linalg.norm(ground - top) / 110.0)
    if crawler and dip is not None:
        m1, m2 = top + (ground - top) * 0.07, top + (ground - top) * 0.93
        m1[2] = m2[2] = dip
        parts = [jag(rng, top, m1, 0.2, seg, 0.5), jag(rng, m1, m2, 0.2, seg, 0.12), jag(rng, m2, ground, 0.2, seg, 0.5)]
        main = np.concatenate([parts[0], parts[1][1:], parts[2][1:]])
    else:
        main = jag(rng, top, ground, 0.16 if not crawler else 0.22, seg, 0.45 if not crawler else 0.8)
    branches = []

    def grow(path, r, depth, count):
        n = len(path)
        total = np.linalg.norm(np.diff(path, axis=0), axis=1).sum()
        for _ in range(count):
            i = int(rng.uniform(0.12 if crawler or depth else 0.3, 0.9) * n)
            i = min(max(i, 3), n - 4)
            tangent = path[min(i + 4, n - 1)] - path[max(i - 4, 0)]
            tangent /= np.linalg.norm(tangent) + 1e-9
            d = tangent + rng.normal(0, 0.6, 3) * np.array([1.0, 1.0, 0.35 if crawler else 0.3])
            if not crawler and d[2] > -0.15:
                d[2] = -0.15 - abs(d[2]) * 0.3                    # forks of a ground strike keep heading down
            if crawler and dip is not None:
                d[2] = -abs(d[2]) * 0.25 - 0.03                   # a crawler's forks spread out level, in the clear air under the base
            d /= np.linalg.norm(d)
            ln = total * (1 - i / n if not crawler else 0.3) * rng.uniform(0.15, 0.5)
            if depth:
                ln = total * rng.uniform(0.2, 0.5)
            end = path[i] + d * ln
            if floor is not None:
                lowest = floor(end[0], end[1]) + rng.uniform(25.0, 160.0)
                if end[2] < lowest:
                    end = path[i] + (end - path[i]) * max(0.15, (path[i][2] - lowest) / max(path[i][2] - end[2], 1e-6))
            sub = jag(rng, path[i], end, 0.18, max(seg * 0.8, 6.0), 0.45 if not crawler else 0.8)
            rr = np.linspace(r * 0.42, r * 0.10, len(sub))
            branches.append((sub, rr))
            if depth < 1 + fine and len(sub) > 12:
                grow(sub, r * 0.5, depth + 1, int(rng.integers(0, 3)) + (fine if depth == 0 else 0))

    grow(main, radius, 0, forks)
    radii = np.full(len(main), radius)
    radii[:3] = radius * 0.6
    return (main, radii), branches


GLOW_DECAY = 0.62        # how much of the light is left one frame later (between strokes and in the afterglow)
GLOW_END = 0.012         # the afterglow is cut off (to exactly 0) once it is below this


def strokes(seed, n_strokes):
    """light per frame of one strike: n_strokes return strokes down the same channel. Each stroke rises in one frame
    (at 30 fps a real stroke's rise is far shorter than a frame) and then decays by GLOW_DECAY a frame; the next
    stroke arrives before the light is gone, so the scene never drops back to dark between strokes, and after the
    last one the afterglow runs on for about nine frames. (Until 30 Dec 2026 each stroke fell to a quarter in one
    frame and to about 5% between strokes: on the town that read as the picture blinking, not as lightning.)
    The strokes fall on the same frames and have the same peaks as before (the same random draws).
    -> (list of floats, list of 0/1: is this the first stroke (forks lit))"""
    rng = np.random.default_rng(seed)
    starts, peaks = [], []
    t = 0
    for s in range(n_strokes):
        peak = 1.0 if s == 0 else rng.uniform(0.45, 0.9)
        gap = int(rng.integers(2, 5))                        # frames from this stroke to the next one
        if s == n_strokes - 1:
            gap = int(rng.integers(4, 7))
        rng.uniform(0.22, 0.4, gap)                          # (draws the old decay used: keeps the timetable the same)
        starts.append(t)
        peaks.append(peak)
        t += gap
    out, first = [], []
    f = 0
    while True:
        v = max(p * GLOW_DECAY ** (f - s0) for s0, p in zip(starts, peaks) if s0 <= f)
        if f > starts[-1] and v < GLOW_END:
            break
        out.append(v)
        first.append(1 if (n_strokes == 1 or f < starts[1]) else 0)
        f += 1
    return out, first


def channel(vals):
    """brightness of the visible channel for the light values of strokes(): it fades faster than the light it gives
    (a hot core that cools), so each stroke still shows as a distinct bright frame of the bolt itself"""
    return [v ** 1.6 for v in vals]


# The strikes of the loop: frame, kind, where the channel starts (inside the cloud) and where it ends,
# number of return strokes, relative power. Positions in metres; the camera looks along +y from y = -100.
#   cg  ground strike. scene.py moves the start to the centre of the nearest cloud bulge, so the channel always comes
#       out of the cloud. The two with big=True (300, 790) leave the flank of a near tower high up and land just
#       beyond the town, so the fork spans most of the sky; 1076 is a middle-distance one; 62, 520 and 872 fall
#       from the base in the rain, in front of the rain core.
#   cc  crawler: leaves the cloud, threads along just under the cloud base from `top` to `end` (x, y only) and goes
#       back up into it.
EVENTS = [
    dict(frame=62,   kind="cg", top=(-2300, 4250, 900),  end=(-2400, 4100), strokes=3, power=0.9,  forks=4),
    dict(frame=205,  kind="cc", top=(2300, 2950),        end=(-300, 3000),  strokes=2, power=0.6,  forks=7),
    dict(frame=300,  kind="cg", top=(1450, 2700, 1900),  end=(750, 1650),   strokes=4, power=1.0,  forks=9, big=True),
    dict(frame=520,  kind="cg", top=(-500, 4350, 900),   end=(-400, 4200),  strokes=2, power=0.9,  forks=4),
    dict(frame=612,  kind="cc", top=(-3000, 2900),       end=(-700, 3000),  strokes=3, power=0.6,  forks=7),
    dict(frame=790,  kind="cg", top=(-1200, 3200, 1900), end=(-650, 1550),  strokes=3, power=1.0,  forks=9, big=True),
    dict(frame=872,  kind="cg", top=(2400, 4300, 900),   end=(2500, 4150),  strokes=2, power=0.8,  forks=4),
    dict(frame=1076, kind="cg", top=(300, 3400, 1600),   end=(250, 2400),   strokes=4, power=0.9,  forks=6),
]

# Sheet lightning: soft glows inside the storm between the strikes. frame, position, flicker (brightness per frame)
_F1 = [0.25, 0.7, 0.45, 1.0, 0.6, 0.3, 0.5, 0.18, 0.07, 0.02]
_F2 = [0.5, 1.0, 0.35, 0.15, 0.6, 0.8, 0.3, 0.1, 0.03]
_F3 = [0.2, 0.5, 1.0, 0.7, 0.3, 0.12, 0.3, 0.1, 0.03]
# (x, how far behind the storm's leading edge, height): scene.py puts each light in the gaps behind the front rank
# of towers, so the towers stand dark against the glow
SHEETS = [
    dict(frame=128,  pos=(700, 1000, 1500),   flicker=_F1, power=1.0),
    dict(frame=171,  pos=(-1900, 900, 1900),  flicker=_F3, power=0.7),
    dict(frame=396,  pos=(-3300, 1100, 1700), flicker=_F2, power=0.9),
    dict(frame=447,  pos=(2600, 900, 2100),   flicker=_F1, power=0.8),
    dict(frame=571,  pos=(-300, 1400, 2400),  flicker=_F3, power=1.0),
    dict(frame=702,  pos=(1900, 800, 1400),   flicker=_F2, power=0.6),
    dict(frame=738,  pos=(-900, 1200, 2000),  flicker=_F1, power=0.9),
    dict(frame=955,  pos=(-2600, 1000, 1500), flicker=_F2, power=0.8),
    dict(frame=1003, pos=(3400, 1200, 1800),  flicker=_F3, power=0.9),
    dict(frame=1148, pos=(-1100, 900, 2300),  flicker=_F1, power=0.7),
]


def timetable(n_frames):
    """check the timetable: every event inside the loop, none overlapping the wrap"""
    for i, e in enumerate(EVENTS):
        s, _ = strokes(1000 + i, e["strokes"])
        assert 2 <= e["frame"] and e["frame"] + len(s) + 2 < n_frames, e
    for e in SHEETS:
        assert 2 <= e["frame"] and e["frame"] + len(e["flicker"]) + 2 < n_frames, e
    return True


if __name__ == "__main__":
    timetable(1200)
    for i, e in enumerate(EVENTS):
        s, f = strokes(1000 + i, e["strokes"])
        print(e["frame"], e["kind"], [round(v, 2) for v in s], f)
    assert not math.isnan(sum(len(b[0]) for b in bolt(1, (0, 0, 1000), (100, 0, 0), 2.0)[1]))
