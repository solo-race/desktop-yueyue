"""An absolute upper-body pose in the same millimetre frame as the soles."""

from math import cos, pi, radians, sin, tau

from mathutils import Matrix, Vector
import numpy as np

from lune.recipe.form import ease
from .gait import _pitch, _yaw, solve


def _roll(a):
    return np.array([[cos(a), 0, sin(a)], [0, 1, 0], [-sin(a), 0, cos(a)]])


class Gesture:
    def __init__(self, soles, clip, direction, phase, sit=0.):
        self.step = solve(soles, clip, direction, phase)
        self.sit = sit
        # Carry the wrists through the passing position on entry and exit,
        # without advancing either foot during the change of support.
        turning = clip in ('TurnOut', 'TurnIn')
        self.turn = direction * (1 if clip == 'TurnOut' else -1) if turning else 0
        self.progress = phase
        self.flare = sin(pi*phase)**2 if turning else 0.
        self.weight = 0.
        self.cycle = 0.
        if clip == 'Stride':
            self.cycle, self.weight = tau*phase, 1.
        elif clip in ('Lift', 'PlantLeft', 'PlantRight'):
            entering = clip == 'Lift'
            self.weight = ease(0, 1, phase if entering else 1 - phase)
            self.cycle = pi if clip == 'PlantRight' else 0.
            sway = sin(pi*phase) * sin(.5*pi*(1 - phase if entering else phase))
            self.cycle += (-.25 if entering else .46) * sway

        a, w = self.cycle, self.weight
        # The chin leads the sternum, which in turn leads the hips. Reduce
        # the turn lead before the last foot comes down, not on the next pose.
        lead = self.turn * self.flare * (1 + .86*cos(pi*phase))
        lean = 2.4*w + 1.3*self.flare
        chest = 5*lead - 4.4*w*sin(a - .05)
        self.ribs = _yaw(radians(chest)) @ _pitch(radians(lean)) @ _roll(radians(-w*cos(a)))
        self.hips = _yaw(self.step.twist)
        nod = .85*w*cos(2*a - .7) + .85*self.flare
        look = 11*lead + w*(3.5*sin(a - .2) - 2.5*direction)
        self.head = _yaw(radians(look)) @ _pitch(radians(-4.6 - lean + nod - 2*sit))
        self.swing = w*sin(a) - .28*self.turn*self.flare*sin(tau*phase)
        self.arms = {s: self._angles(s) for s in (1, -1)}

    def _angles(self, s):
        # Absolute rotations, not a single pendulum. The fitted forearm
        # already has a bend. Add flexion at rest and delay the hand by 50 ms.
        a, w, t = self.cycle, self.weight, ease(0, 1, self.sit)
        open_out = self.flare + w*(.8 + .2*ease(.1, .92, abs(sin(a))))
        shoulder = 4 - s + 2.5*w - 15*s*self.swing
        counter = s*self.turn*self.flare
        elbow = -10 - 3*s + w*(7 - 20*s*sin(a - .16)) + 5*counter*sin(tau*self.progress - .3)
        wrist = -6 - 2*s + w*(8 - 23*s*sin(a - .26)) + 7*counter*sin(tau*self.progress - .5)
        # Turn about the bones' own axes to lay the palms on the lap.
        fore = Matrix.Rotation(radians(11.88*s*t), 3, Vector((89*s, -75, -164.6)))
        palm = Matrix.Rotation(radians(66*s*t), 3, Vector((40*s, -47, -135)))
        return (
            _pitch(radians(shoulder*(1-t) - 16*t)) @ _roll(radians(s*(17 - 3*open_out - 12*t))),
            _yaw(radians(-14*s*t)) @ _pitch(radians(elbow*(1-t) - 96*t))
            @ _roll(radians(s*(8 - 1.5*open_out + 3*t))) @ np.asarray(fore),
            _yaw(radians(-23*s*t)) @ _pitch(radians(wrist*(1-t) - (62-1.25*s)*t))
            @ _roll(radians(s*(18 + 10*t))) @ np.asarray(palm),
        )

    def arm(self, p, side):
        """One shoulder, elbow and wrist warp for skin, puff, braid and lace."""
        h = np.array([190.5*side, 27.9, 1307.2])
        e = np.array([290.3*side, 17.8, 1128.5])
        w = np.array([379.3*side, -57.2, 964.])
        shoulder, elbow, hand = self.arms[side]
        z = p[:, 2:3]
        q = (p-h) @ shoulder.T + h
        q += ease(1170, 1085, z)*((p-e) @ (elbow-shoulder).T)
        q += ease(980, 930, z)*((p-w) @ (hand-elbow).T)
        return p + ease(155, 215, side*p[:, :1])*(q-p)

    def chest(self, p):
        return (p - [0, 0, 1060]) @ self.ribs.T + [0, 0, 1060] + self.step.shift

    def trunk(self, p):
        # Blend on the bodice, above the fitted belt. Keep all sleeve pieces
        # in chest space even where a long cuff hangs below the waist.
        pelvis = p @ self.hips.T + self.step.shift
        return pelvis + ease(1050, 1225, p[:, 2:3])*(self.chest(p)-pelvis)

    def skin(self, p):
        q = self.trunk(p)
        for s, leg in self.step.legs.items():
            i = (s*p[:, 0] > 0) & (s*p[:, 0] < 170) & (p[:, 2] < 908)
            q[i] += ease(908, 808, p[i, 2:3])*(leg.apply(p[i])-q[i])
            i = (s*p[:, 0] > 155) & (p[:, 2] > 810)
            q[i] += ease(155, 190, s*p[i, :1])*(self.chest(self.arm(p[i], s))-q[i])
        return q
