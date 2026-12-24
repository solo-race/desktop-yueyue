"""A planted breath after rising. 60 Hz, in the selected standing mark."""
from math import pi, radians, sin

from mathutils import Matrix
import numpy as np

from lune.recipe.form import ease
from reed.gait import _pitch, _yaw
from reed.gesture import _roll
from . import gather, sitting


def _sweep(turn, ray, angle, forward):
    """Open away from the temple, with a second arc in front of the shoulder."""
    R = _roll(radians(angle)) @ np.array(turn.to_matrix())
    x, _, z = R @ ray
    return np.array(Matrix.Rotation(radians(forward), 3, (z, 0, -x))) @ R


class _Stretch(sitting.Seated):
    def __init__(self, rig, tick):
        super().__init__(rig.stage.soles, 'rest', 0.)
        rest = ((1, rig.point.left), (-1, rig.point.right))
        self.raise_by = {s: np.zeros(3) for s, _ in rest}
        self.arms = {s: tuple(np.asarray(q.to_matrix()) for q in turns) for s, turns in rest}
        # The outermost hip vertices are in the fringe of the fitted arm
        # weights. Preserve the standing solution beneath the waist ribbon.
        p = rig.point.skin
        self.hip = (abs(p[:, 0]) < 180) & (p[:, 2] < 1000)
        self.still = super().skin(p[self.hip])

        # A small dip on the inhalation, then lift the ribs and lean back.
        # The head arrives a little after the shoulders.
        arc = ease(9, 62, tick)*ease(177, 117, tick)
        lift = ease(16, 73, tick)*ease(166, 99, tick)
        self.rise = ease(12, 59, tick)*ease(163, 117, tick)
        dip = ease(0, 12, tick)*ease(34, 12, tick) + .6*ease(143, 163, tick)*ease(180, 163, tick)
        tilt = sin(pi*(tick-24)/76)*arc
        self.ribs = (_yaw(radians(-3*tilt)) @ _pitch(radians(2*dip-4*arc-3*lift))
                     @ _roll(radians(4*tilt)))
        self.head = _yaw(radians(-5*arc)) @ _pitch(radians(-4+3*dip-6*lift))
        for s, turns in rest:
            # Lead with one elbow, let the wrist follow on the exhale.
            def swing(start, end, lag=0):
                return ease(start, end, tick-2*s)*ease(180-start, 180-end+lag, tick+2*s)

            upper = swing(2, 58)
            elbow = swing(5, 46, 2)
            wrist = swing(7, 48, 4)
            curl = swing(3, 20)*(1-swing(22, 52))
            spread = swing(18, 58)
            self.raise_by[s] = np.array([20*s, -8, 50])*upper
            rig.fingers(s, gather.SLOPES, gather.FAN, spread*(.74+.13*lift+.09*s*tilt))
            self.arms[s] = (
                _sweep(turns[0], [99.8*s, -10.1, -178.7],
                       -s*(115*upper+7*lift+7*s*tilt), 13*upper),
                _sweep(turns[1], [89*s, -75, -164.5],
                       -s*(134*elbow+12*spread+4*lift), 34*curl-16*spread),
                _sweep(turns[2], [42*s, -48, -138],
                       -s*(141*wrist+19*spread+8*lift), 38*curl-17*spread))

    def skin(self, p):
        q = super().skin(p)
        q[self.hip] = self.still
        # Carry the soft inner fold with the deltoid. Let it taper to zero
        # beneath the rear binding instead of pulling the whole armhole up.
        x, y, z = p.T
        fold = self.rise*ease(137, 177, abs(x))*ease(205, 173, abs(x))
        fold *= ease(1288, 1246, z)*ease(1165, 1225, z)*ease(83, 47, y)
        q += np.column_stack((12*np.sign(x)*fold, np.zeros_like(fold), 28*fold)) @ self.ribs.T
        return q

    def arm(self, p, side):
        # The shoulder blade rotates upwards with the upper arm. Otherwise
        # the fixed pivot turns the deltoid back through its own root.
        return super().arm(p, side) + ease(155, 215, side*p[:, :1])*self.raise_by[side]


def stretch(rig, tick):
    rig.reset()
    if tick in (0, 180):
        sitting.pose(rig.stage, 'rest', 0.)
        rig.point.pose(0)
        return rig.point.g
    g = _Stretch(rig, tick)
    sitting.apply(rig.stage, g)
    return g
