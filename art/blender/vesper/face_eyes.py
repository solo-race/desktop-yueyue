"""Vesper: sculpt a pair of lids in the existing blink, without baking it."""
import ast

import numpy as np

from crescent.check import LIDS
from crescent.profile import world_points
from reed.surface import CAP, HEAD, QUILLS, fade

IRIS = slice(1053, 1273)  # both painted discs and both glints
RIM = np.r_[0:24, 25:49]


def rim(p, cap):
    """Fix this correspondence when open; the loops fold onto each other at rest."""
    distance = np.linalg.norm(cap[RIM, None] - p[list(LIDS)], axis=2)
    ids = np.array(LIDS)[distance.argmin(axis=1)]
    assert set(ids) == set(LIDS) and distance.min(axis=1).max() < .001
    return ids


def contour(p, live, *, upper=0., lower=0., tilt=0., arch=0., inner=0., outer=0., seal=0.):
    """Common warp for the skin, lash cards and whites. Weights from open lids."""
    x, y, z = p.T
    r = abs(x)
    line = abs(live[:, 0])
    across = (line-74)/34
    slope = np.tanh(across*1.35)
    dome = np.exp(-1.18*across**2)
    top = fade(1538, 1566, z)
    lift = lower*(1-top) + upper*top
    dz = lift*(.18+.82*dome) + arch*dome + tilt*slope
    # Pitch the upper edge independently. Turning the whole socket also
    # pulls the lower edge up at the temples and makes a pout look angry.
    dz += top*(inner*fade(70, 36, line) + outer*fade(68, 104, line))
    fall = fade(6, 35, r)*fade(151, 114, r)*fade(-65, -104, y)
    fall *= fade(1493, 1533, z)*fade(1622, 1582, z)
    d = np.zeros_like(p)
    d[:, 2] = dz*fall
    if seal:
        # On a rising closed arc tuck the lower lid under the upper one.
        # Keep the inner fold separated in depth; soften the outer turn.
        band = fade(1499, 1533, z)*fade(1622, 1582, z)*fade(-65, -104, y)
        tuck = fade(34, 55, line)*fade(101, 83, line)*(1-top)
        d[:, 2] += band*(seal*tuck + 2*np.exp(-((line-95)/13)**2))
        d[:, 1] = 1.25*band*fade(35, 43, line)*fade(56, 47, line)*np.tanh((1555-z)/4)
    return d


def attach_tufts(brush, tufts, face):
    """Translate each solid tuft so its root stays on the painted triangle."""
    for link in ast.literal_eval(brush['Root map']):
        start = link['root']
        correction = link['w'] @ face[link['ids']] - tufts[start]
        tufts[start:start+98] += correction


def lids(scene, p, quills, border, *, recess=0., **curve):
    """The live head already includes Quiet, orbital lining and the blink."""
    live = world_points(scene.objects[HEAD])
    d = contour(p, live, **curve)
    d[:1273] = 0
    d[2999:3471] = 0  # ears
    d[3761:3811] = 0  # independent brow ribbons
    # Seat the eye behind the bend of the return, not flush with a closed lid.
    d[3471:3761, 1] += recess
    d[IRIS, 1] += .3*recess

    cap = np.zeros((50, 3))
    cap[RIM] = d[border]
    cap[24] = cap[:24].mean(axis=0)
    cap[49] = cap[25:49].mean(axis=0)
    brush = scene.objects[QUILLS]
    tufts = contour(quills, world_points(brush), **curve)
    attach_tufts(brush, tufts, d)
    return {HEAD: d, CAP: cap, QUILLS: tufts}


def look(p, dz):
    d = np.zeros_like(p)
    # Looking down also brings the discs back under the lower return.
    d[IRIS] = (0., max(0., -.15*dz), dz)
    return d
