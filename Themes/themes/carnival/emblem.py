"""Carnival's Start emblem: a striped big top with a pennant (engine/generate.py emblem() calls draw()).

The roof is five swooping panels, big-top yellow and red in turn, with a scalloped valance; the walls carry the
stripes on the other way round, with a dark doorway in the middle. Normal / hover / pressed use the palette's
plain / _HI / _LO yellows and reds, as the other themes' emblems do.
"""
import palette as P

W = (255, 255, 255, 255)
N = 5                      # roof panels
TOP, EAVE, FOOT = -0.5, 0.2, 0.9
HALF, WALL = 0.98, 0.8     # half-width of the roof at the eave, and of the walls


def _a(col, a):
    return tuple(col[:3]) + (int(a),)


def draw(c, cx, cy, r, state, ring_w=2.2):
    yel_hi, yel, red_hi, red = {
        "pressed": (P.GREEN, P.GREEN_LO, P.GRAD_END, P.GRAD_END_LO),
        "hover": ((255, 240, 176), P.GREEN_HI, P.GRAD_END_HI, P.GRAD_END),
    }.get(state, (P.GREEN_HI, P.GREEN, P.GRAD_END_HI, P.GRAD_END))
    s = r * 1.04
    X = lambda x: cx + x * s                      # noqa: E731
    Y = lambda y: cy + y * s                      # noqa: E731

    def seam(k, steps=8):
        """the seam between roof panels k-1 and k, apex to eave: steep at the top, flaring out to the eave"""
        xe = -HALF + 2 * HALF * k / N
        return [(X(xe * t ** 1.5), Y(TOP + (EAVE - TOP) * t)) for t in (i / steps for i in range(steps + 1))]

    roof = seam(0) + list(reversed(seam(N)))
    walls = [(X(-WALL), Y(EAVE)), (X(WALL), Y(EAVE)), (X(WALL), Y(FOOT)), (X(-WALL), Y(FOOT))]
    pole = [(X(0), Y(TOP + 0.02)), (X(0), Y(-1.0))]
    flag = [(X(0.02), Y(-1.0)), (X(0.52), Y(-0.86)), (X(0.02), Y(-0.7))]
    scallop = 2 * HALF / N / 2                    # half the width of one panel at the eave

    def body(m, grow=0.0):
        m.polygon(roof, fill=W, outline=W, width=1 + grow)
        m.polygon(walls, fill=W, outline=W, width=1 + grow)
        m.polygon(flag, fill=W, outline=W, width=0.6 + grow)
        m.line(pole, W, s * 0.05 + grow)
        for k in range(N):
            x = -HALF + scallop * (2 * k + 1)
            m.ellipse(X(x - scallop) - grow / 2, Y(EAVE - scallop * 0.5) - grow / 2, X(x + scallop) + grow / 2,
                      Y(EAVE + scallop * 0.5) + grow / 2, fill=W)

    c.grad_shape(lambda m: body(m, ring_w * 1.5), (14, 5, 4), (14, 5, 4), "v", opacity=175)        # soft dark outline

    box = (cx - s, Y(EAVE), cx + s, Y(FOOT))
    for k in range(N):                                                                          # walls: stripes swapped
        x0, x1 = -WALL + 2 * WALL * k / N, -WALL + 2 * WALL * (k + 1) / N
        top, bot = (red, P.GRAD_END_LO) if k % 2 == 0 else (yel, P.GREEN_LO)
        c.grad_shape(lambda m, x0=x0, x1=x1: m.polygon([(X(x0), Y(EAVE)), (X(x1), Y(EAVE)), (X(x1), Y(FOOT)), (X(x0), Y(FOOT))],
                                                       fill=W), top, bot, "v", bbox=box)
    d = 2 * WALL / N / 2 * 0.86                                                                 # the doorway
    dark = _a(P.BG_0, 240)
    c.polygon([(X(-d), Y(FOOT)), (X(-d), Y(EAVE + 0.36)), (X(d), Y(EAVE + 0.36)), (X(d), Y(FOOT))], fill=dark)
    c.ellipse(X(-d), Y(EAVE + 0.2), X(d), Y(EAVE + 0.52), fill=dark)                              # its arched top

    box = (cx - s, Y(TOP), cx + s, Y(EAVE + scallop))
    for k in range(N):                                                                          # roof panels + valance
        hi, lo = (yel_hi, yel) if k % 2 == 0 else (red_hi, red)
        panel = seam(k) + list(reversed(seam(k + 1)))
        x = -HALF + scallop * (2 * k + 1)

        def piece(m, panel=panel, x=x):
            m.polygon(panel, fill=W)
            m.ellipse(X(x - scallop), Y(EAVE - scallop * 0.5), X(x + scallop), Y(EAVE + scallop * 0.5), fill=W)
        c.grad_shape(piece, hi, lo, "v", bbox=box)
    c.line(pole, _a(P.TEXT, 255), max(0.8, s * 0.045))                                           # king pole
    c.grad_shape(lambda m: m.polygon(flag, fill=W), red_hi, red, "h", bbox=(X(0), Y(-1.0), X(0.52), Y(-0.7)))   # pennant
    k = s * 0.07                                                                               # finial where the panels meet
    c.ellipse(X(0) - k, Y(TOP) - k, X(0) + k, Y(TOP) + k, fill=_a(P.TEXT, 255))
