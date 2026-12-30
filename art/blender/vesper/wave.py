"""Front-facing wave. Articulate the left arm only, with the thumb pointing in."""
from math import radians

from mathutils import Matrix, Quaternion, Vector
import numpy as np

from lune.recipe.form import ease
from reed.gesture import Gesture, _roll
from . import gather, sitting
from .reaction_arms import _hinge, _rest, check_arms

LIFT, SWEEP = 32, 16
FAN = {'index': (12, 10, 8), 'middle': (2, 1, 0),
       'ring': (-9, -8, -6), 'pinky': (-21, -18, -17)}


def _aim(bone, axis, roll):
    return Vector(bone).rotation_difference(Vector(axis)) @ Quaternion(Vector(bone), radians(roll))


class Wave(Gesture):
    def __init__(self, rig, frame):
        super().__init__(rig.stage.soles, 'Front', 0, 0.)
        rig.reset()
        # The hand rises to the inside of the arc. Both sweeps and the
        # withdrawal retrace that same curve; no splice to the chair cue.
        self.lift = lift = min(frame/LIFT, 1.)
        swing = -1 + 2*max(frame-LIFT, 0)/SWEEP
        rig.fingers(1, gather.SLOPES, FAN, ease(0, .85, lift))
        h, e, w = _rest(1)
        upper = _aim(e-h, [148, -90, -107], -15)
        fore = _aim(w-e, [83+29*swing, -114, 149-4*swing], 8)
        palm = sitting._basis([.12+.4*swing, -.22, 1], [-1, 0, 0])
        turns = upper, fore, Matrix(palm @ sitting.HAND[1].T).to_quaternion()
        a, b, c = (np.asarray(Matrix(start).to_quaternion().slerp(end, lift).to_matrix())
                   for start, end in zip(self.arms[1], turns, strict=True))
        # The puff passes outside the side curl before the elbow flexes.
        arc = ease(0, 6, frame)*ease(18, 8, frame)
        self.arms[1] = _roll(radians(-6*arc)) @ a, b, c
        self.joints = {}
        for s, (upper, fore, _) in self.arms.items():
            h, e, w = _rest(s)
            elbow = h+upper @ (e-h)
            self.joints[s] = h, elbow, elbow+fore @ (w-e)

    def arm(self, p, side):
        q = super().arm(p, side)
        if side == 1:
            # Distribute the turn along both bones, including the cuff.
            q += ease(155, 215, p[:, :1])*_hinge(p, side, self.arms[side], self.lift)
            _, elbow, hand = self.arms[side]
            v = p-_rest(side)[2]
            along = v @ sitting.HAND[side][:, :1]
            weight = ease(-38, 38, along)-ease(980, 930, p[:, 2:3])
            q += self.lift*ease(260, 320, p[:, :1])*weight*(v @ (hand-elbow).T)
        return q

    def check(self, rig, screen, body):
        check_arms(rig.stage, self)
        # Measure the distal skin on the actual Front projection, not the
        # wrist pivot. Even the highest pad stays below the eye line.
        pads = [screen(body[rig.pads[1, name]]) for name in (*FAN, 'thumb')]
        if min(p[:, 1].min() for p in pads) < 136:
            raise ValueError('挥手指尖抬得过高')
        if self.lift == 1:
            normal = self.arms[1][2] @ sitting.HAND[1][:, 2]
            tips = np.array([p.mean(0) for p in pads[:4]])
            if normal[1] > -.95 or np.linalg.norm(np.diff(tips, axis=0), axis=1).min() < 6:
                raise ValueError('挥手须手掌朝前、四指舒展')
