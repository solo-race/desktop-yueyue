"""Pose-driven cloth and locks in mm. Always start at the fitted rest mesh."""

from math import cos, pi, radians, sin

import numpy as np

from lune.recipe.form import ease
from . import seated


def _trail(g):
    # Signed angular drag. The second step arrests the turn; the free ends
    # catch up and overshoot before the foot is flat, even on the return.
    return g.turn * g.flare * (1.5*cos(pi*g.progress) + .43)


def skirt(g, p):
    if g.sit:
        return seated.drape(p*.001, g.sit)*1000
    # All three tiers, their backs and the loose belt ends share the same
    # spatial field. Independent pivots split the seams at the nested hems.
    x, y, z = p.T
    a, w = g.cycle, g.weight
    q = p.copy()
    front = ease(970, 610, z)*ease(0, 180, -y)
    for side, leg in g.step.legs.items():
        knee = (leg.knee - g.step.shift) @ g.hips
        press = ease(110, 210, -knee[1])*ease(-120, 20, side*x)*front
        q[:, 1] -= 46*press
        q[:, 2] += 18*press

    d = ease(1035, 415, z)
    free = d*(1 - .67*ease(0, 240, -y))
    delayed = a - .71*d  # 135 ms at the lower edge of a 1.2 s step pair.
    twist = radians(4)*w*(np.sin(delayed)-sin(a)) - radians(7)*_trail(g)
    angle = free*twist
    u, v = q[:, 0].copy(), q[:, 1].copy()
    q[:, 0] = u*np.cos(angle) - v*np.sin(angle) + free*w*34*np.cos(delayed)
    q[:, 1] = u*np.sin(angle) + v*np.cos(angle) + free*w*(7+11*np.sin(2*delayed))
    ripple = np.sin(3*np.arctan2(y, x) - 2*delayed)
    q[:, 2] += free*(w*(5*ripple-11*np.cos(2*delayed)) + 11*g.flare)
    return g.trunk(q)


def _temple(g, p, q, side):
    _, y, z = p.T
    # Keep the face contour, but let the long ends drop in chest space.
    q += ease(1450, 1275, p[:, 2:3])*(p-q)
    a, w, t = g.cycle, g.weight, g.sit
    d = ease(1360, 1030, z)
    wave = a - .89*d
    q[:, 0] += d*(w*13*np.cos(wave) - 14*_trail(g))
    q[:, 1] -= d*w*(6 + 6*np.sin(2*wave))
    q[:, 2] += d*(w*6*np.sin(2*wave) + g.flare*6)

    # The advancing sleeve carries the locks inward. Fold forward over
    # the forearm as the palms turn onto the lap.
    reach = ease(1340, 1110, z)*ease(-10, -105, y)*ease(.03, .47, g.swing*side)
    lap = ease(1370, 1130, z)*ease(36, -88, y)*ease(0, .5, t)
    curl = np.maximum(1310-z, 0)**2/320*t
    q[:, 0] -= side*(30*reach + 38*lap)
    q[:, 1] -= 23*reach + 36*lap + .48*curl
    q[:, 2] += .76*curl
    return q


def hair(g, p, bent, group):
    """bent is the evaluated rig + sockets before the chest transform."""
    if group in ('SL', 'SR'):
        return g.chest(_temple(g, p, bent, 1 if group == 'SL' else -1))
    x, y, z = p.T
    q = bent + ease(1590, 1250, p[:, 2:3])*(p-bent)
    a, w, t = g.cycle, g.weight, g.sit
    # Short flyaways can be rooted on a longer strand: inherit its sweep
    # even where the shorter lock starts. Vary the crosswind across the fan, not
    # by object: neighbouring folded strands can be less than a mm apart.
    d = ease(1490, 620, z)
    wave = a - 1.41*d
    ripple = 2*wave + x/122 - y/190
    drift = d*(w*(42*np.cos(wave) - 28*cos(a)) + 58*_trail(g))
    q[:, 0] += drift + d*w*9*np.sin(ripple)
    q[:, 2] += d*(w*(11-13*np.cos(2*a+.62)+6*np.cos(2*wave)) + 13*g.flare)
    cuff = ease(1430, 1170, z)*ease(120, 285, abs(x))*ease(210, 80, y)
    q[:, 1] += cuff*2*np.maximum(0, 4 + 3*w - 15*g.swing*np.sign(x))*(1-t)
    q[:, 1] += ease(1530, 1140, z)*(44 + 88*t + 13*sin(pi*t))
    q[:, 1] += d*(w*(39 + 18*np.sin(2*wave) + 9*np.cos(ripple)) + 29*g.flare)
    if t:
        q = seated.gather(q*.001, t)*1000
    return g.chest(q)
