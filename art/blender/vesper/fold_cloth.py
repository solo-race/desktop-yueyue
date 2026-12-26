"""Fit the two walls of the click-study sleeves against the posed surfaces (mm)."""
from math import pi

import numpy as np

from lune.recipe.form import ease
from reed.gait import _unit
from reed.validation import bvh
from .desk_check import _faces


def _smooth(x, count):
    for _ in range(count):
        for axis in (0, 1):
            x = (np.roll(x, -1, axis) + np.roll(x, 1, axis) + 2*x)*.25
    return x


class Pressure:
    """A radial clearance map in planes normal to the elbow bisector.

    One map for the whole sleeve, including its piping, pearls and lace.
    Distance to the other *bare* arm limits both sleeves. Beyond its cuff
    there's only one fabric between hand and arm, so keep more of the loft.
    """
    step, count = 4, 80

    def __init__(self, g, s, arms, vest):
        h, self.elbow, w = g.joints[s]
        a, b = _unit(self.elbow-h), _unit(w-self.elbow)
        self.u, self.v = _unit(a+b), _unit(b-a)
        self.k = np.cross(self.u, self.v)
        self.bend = (self.v @ b)/(a @ self.u)
        self.s = s
        self.amount = g.amount
        own = arms[s][0]
        other, cuff = arms[-s]
        phi = np.arange(self.count)*(2*pi/self.count)
        rays = np.cos(phi)[:, None]*self.v+np.sin(phi)[:, None]*self.k
        # Padding at each end is outside the pressure window. A ray can
        # leave the arm at the open shoulder, or miss beyond the bent wrist.
        rows = []
        for origin in self._axis(np.arange(-160, 204, self.step)):
            row = []
            for d in rays:
                p, normal, _, radius = own.ray_cast(origin, d, 140)
                if p is None or np.asarray(normal) @ d < 0:
                    row.append((0., 200.))
                    continue
                gap = min((.79 if s > 0 else .555)*other.find_nearest(p)[3],
                          .46*cuff.find_nearest(p)[3], .31*vest.find_nearest(p)[3])
                row.append((radius, gap))
            rows.append(row)
        radius, gap = np.asarray(rows).transpose(2, 0, 1)
        self.map = np.stack((_smooth(radius, 1)+.1, _smooth(gap, 2)), axis=2)

    def _axis(self, t):
        # Round off the corner of the two rays inside the elbow.
        t = t[:, None]
        return self.elbow+t*self.u+(np.sqrt(t*t+81)-2)*self.v*self.bend

    def press(self, q):
        t = (q-self.elbow) @ self.u
        delta = q-self._axis(t)
        r = np.linalg.norm(delta, axis=1)
        n = delta/r[:, None]
        # Bilinear coordinates, wrapping only the angle. Preserve the
        # relief of the existing pleats instead of snapping to the skin.
        angle = np.arctan2(delta @ self.k, delta @ self.v)*self.count/(2*pi)
        h = np.clip((t+160)/self.step, 0, len(self.map)-1.001)
        i, j = np.floor(h).astype(int), np.floor(angle).astype(int)
        v, u = (h-i)[:, None], (angle-j)[:, None]
        a, b = j % self.count, (j+1) % self.count
        radius, gap = ((1-v)*((1-u)*self.map[i, a]+u*self.map[i, b])
                       + v*((1-u)*self.map[i+1, a]+u*self.map[i+1, b])).T

        # The garter is firmer than the bishop fold. Keep a pocket of
        # air facing away from the contact, not along the finger pads.
        if self.s > 0:
            gap *= 1-.48*ease(-5, 24, t)*ease(80, 48, t)
            gap *= 1+.49*ease(4, -20, t)*ease(-84, -54, t)
            outer = -n[:, 1]+.65*n[:, 2]+.3*n[:, 0]
        else:
            gap *= 1-.16*ease(15, 57, t)
            gap *= 1+.135*ease(-22, 4, t)*ease(20, 12, t)
            outer = -.54*n[:, 1]-.89*n[:, 2]-.54*n[:, 0]
        ratio = gap/(50+40*ease(-24, 36, t)*ease(147, 70, t))
        loft = .018+.982*ratio/(1+ratio**6)**(1/6)
        slack = ease(.12, .93, outer)*ease(-110, -47, t)*ease(139, 94, t)*ease(6, 26, gap)
        if self.s < 0:
            slack *= 1-ease(30, 75, t)*ease(-.38, .07, n[:, 2])
        loft += .76*slack*(1-loft)
        weight = ease(.5, .68, self.amount)*ease(-139, -80, t)*ease(179, 134, t)
        q += n*((loft-1)*(r-radius)*weight)[:, None]
        if self.s < 0:
            # Turn the far edge of the lace over the waist bow and
            # tuck its front lip behind the higher sleeve.
            x, y, z = q.T
            z += 3.55*ease(.74, .91, self.amount)*ease(17, 46, x)*ease(91, 75, x)*np.logaddexp(0, (1107-z)/5)
            y += 4*ease(.78, .94, self.amount)*ease(10, 45, x)*ease(100, 76, x)*np.logaddexp(0, (-243-y)/6)


def underfold(mesh, q, amount):
    # At the crook the two walls can slide across each other when mapped
    # independently. Re-seat them about the mid-surface in compressed folds.
    n = len(q)//2
    a, b = q[:n], q[n:]
    mid = (a+b)*.5
    tris = _faces(mesh)
    i, j, k = tris[(tris < n).all(1)].T
    faces = np.cross(mid[j]-mid[i], mid[k]-mid[i])
    normal = np.zeros_like(mid)
    for ids in (i, j, k):
        np.add.at(normal, ids, faces)
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    depth = np.sum(normal*(a-b), axis=1)
    weight = ease(.66, .885, amount)*ease(.55, .18, depth)
    shift = (.28*normal-(a-b))*(weight[:, None]*.5)
    a += shift
    b -= shift


def fit(g, stage, skin):
    mesh, p = stage.parts[stage.body]
    tris = _faces(mesh)
    arms = {}
    for s in g.phase:
        mask = (s*p[:, 0] > 125) & (p[:, 2] < 1360)
        faces = tris[mask[tris].all(1)]
        arms[s] = bvh(skin, faces), bvh(skin, faces[p[faces, 2].min(1) > 924])
    front = ('torso ·', 'Neck |', 'Fan pleats.', 'Princess seam.', 'Centre fold.',
             'Sweetheart', 'Placket', 'Pearl button', 'pelvis_skirt ·', 'Waist |')
    points, faces, offset = [], [], 0
    for ob, (mesh, p) in stage.parts.items():
        if ob.name.startswith(front) and p[:, 1].min() < -90 and p[:, 2].max() > 1000:
            points.append(g.warp(stage, ob, p))
            faces.append(_faces(mesh)+offset)
            offset += len(p)
    vest = bvh(np.vstack(points), np.vstack(faces))
    return {s: Pressure(g, s, arms, vest) for s in g.phase}
