"""The active theme's palette (see theme.py). Tools import colours from here:  from palette import GREEN, BG_1"""
import theme as _theme

globals().update(vars(_theme.T))


def hexs(c):
    return "#%02X%02X%02X" % c[:3]


def _lum(c):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(x) for x in c[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)
