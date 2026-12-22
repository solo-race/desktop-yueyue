"""Transient floor sit for the front orthographic sprite, in metres at frame 21."""

from math import cos, pi, sin

from mathutils import Matrix
import numpy as np

from lune.recipe.form import ease


def leg(p, t, side):
    # The shoe and the stocking share one ankle and one knee. Keep the solid
    # heel and toe rigid; feather only over the two joints of the fitted leg.
    ankle = np.array([side*.077, .024, .070])
    knee = np.array([side*.083, -.019, .477])
    yaw = Matrix.Rotation(.615*t, 3, 'Z')
    shoe = np.array(yaw @ Matrix.Rotation(-.23*t, 3, 'X'))
    shin = np.array(yaw @ Matrix.Rotation(-.99*t, 3, 'X'))
    thigh = np.array(Matrix.Rotation(.24*t, 3, 'Z') @ Matrix.Rotation(-2.08*t, 3, 'X'))
    v = p - ankle
    q = v @ shoe.T + ankle + [.129*t, -.691*t, .743*t + .06*sin(.23*t)]
    q += ease(.11, .175, p[:, 2:3]) * ((v - [0, -.029, .046]) @ (shin-shoe).T)
    q += ease(.417, .538, p[:, 2:3]) * ((p-knee) @ (thigh-shin).T)
    return q


def drape(p, t):
    # Spread the three tiers at the sides, lift the front over the knees,
    # and let the scalloped lower edge fall back towards the shoes.
    x, y, z = p.T
    d = np.clip((1.084-z)/.699, 0, 1)
    front = ease(.23, .78, -y/np.hypot(x, y))
    q = p.copy()
    q[:, 0] = x*(1+.31*d) - .032*d*front
    q[:, 1] = y*(1+(.38+.89*front)*d)
    q[:, 2] = 1.084-.357*d + front*(.287*d+.135*np.sin(pi*d)-.178*d**5)
    return p + t*(q-p)


def lining(p, t):
    # A return cut from the same petal hem keeps the space behind the shins covered.
    x, y, z = p.T
    d = (.737-z)/.355
    return np.column_stack((x*.945, y*.56-.332*t*t, .737+.33*t-d*(.355-.036*t)))


def gather(p, t):
    return p + np.maximum(0, .99-p[:, 2:3])*t*t*[0, .31, .68]


def mask(body, p):
    # The folded Lune leg replaces the last section of the standing thigh.
    group = body.vertex_groups.new(name='Beneath lap')
    group.add(list(range(len(p))), 0., 'REPLACE')
    hidden = np.flatnonzero((p[:, 2] < 825) & (abs(p[:, 0]) < 220))
    group.add(hidden.tolist(), 1., 'REPLACE')
    cut = body.modifiers.new('Folded thigh', 'MASK')
    cut.vertex_group = group.name
    cut.invert_vertex_group = True
    cut.show_viewport = False
    return cut
