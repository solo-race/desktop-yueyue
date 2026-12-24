"""Both arms on the standing mark, before the selected skirt sweep."""
from math import radians

import bpy
from mathutils import Matrix, Quaternion, Vector
import numpy as np

from lune.recipe.form import ease
from reed.gesture import Gesture
from reed.stage import _put, _world
from . import sitting


# Absolute curl changes of the three phalanges, in the fitted palm frame.
# Relax the other fingers into the palm; uncurl just the index for the tap.
CURL = {'index': (2, 6, 12), 'middle': (39, 64, 83),
        'ring': (41, 60, 72), 'pinky': (42, 57, 64), 'thumb': (3, 18, 33)}
POINT = (-3, -31, -51)


def _offset(turns, side, angles):
    # Absolute pitch, abduction and roll offsets from the standing fit.
    return tuple(Quaternion((1, 0, 0), radians(pitch))
                 @ Quaternion((0, 1, 0), radians(-side*width))
                 @ Quaternion((0, 0, 1), radians(side*roll))
                 @ Matrix(m).to_quaternion()
                 for m, (pitch, width, roll) in zip(turns[side], angles, strict=True))


class Point:
    def __init__(self, stage):
        self.stage = stage
        sitting.pose(stage, 'rest', 0.)
        self.g = sitting.Seated(stage.soles, 'rest', 0.)
        # Use the take's feet, not its spread elbows ready to catch the skirt.
        self.sweep = {s: [Matrix(m).to_quaternion() for m in turns] for s, turns in self.g.arms.items()}
        front = Gesture(stage.soles, 'Front', 0, 0.).arms
        self.left = _offset(front, 1, [(1, 3, 0), (-3, -3, 0), (3, 0, 5)])
        self.right = _offset(front, -1, [(-3, 2, 0), (-3, -2, 0), (1, 0, 7)])
        self.counter = _offset(front, -1, [(2, 4, 0), (5, 0, 0), (5, 0, 2)])
        self.bones = stage.rig.pose.bones
        self.arms = {s: [self.bones[name+suffix] for name in ('upperarm', 'forearm', 'hand')]
                     for s, suffix in ((1, '.l'), (-1, '.r'))}
        self.basis = {b: (stage.root @ b.matrix).to_quaternion() for b in self.bones}
        self.bind = {b: b.rotation_quaternion.copy() for b in self.bones}
        self.up = self._targets([128, -106, -162], [44, -143, 123], [.07, -.58, .81], [.23, 1, .46],
                                roll=(-37, -50), swivel=5)
        self.tap = self._targets([101, -136, -152], [55, -132, 147], [.36, -.58, .72], [.35, 1, .45],
                                 roll=(-41, -60), swivel=17)

        self.skin = _world(stage.body)-self.g.step.shift
        mesh, p = stage.parts[stage.body]
        self.palm = ease(960, 910, p[:, 2:3])*ease(260, 320, p[:, :1])
        # A material point on the distal pad, not the wrist or bone origin.
        index = self.bones['index3.l']
        group = stage.body.vertex_groups[index.name].index
        ids = [v.index for v in mesh.vertices if any(w.group == group and w.weight > .7 for w in v.groups)]
        self.tip = ids[(self.skin[ids] @ np.array(stage.root.to_3x3() @ (index.tail-index.head))).argmax()]

    def _targets(self, upper, fore, axis, thumb, *, roll, swivel):
        # Share pronation between the two bones. Swivel the elbow about the
        # shoulder-to-wrist axis to clear the locks without moving the tap.
        a, b = [self.stage.root.to_3x3() @ (bone.tail-bone.head) for bone in self.arms[1][:2]]
        u, v = self.sweep[1][:2]
        u = (u @ a).rotation_difference(Vector(upper)) @ u @ Quaternion(a, radians(roll[0]))
        v = (v @ b).rotation_difference(Vector(fore)) @ v @ Quaternion(b, radians(roll[1]))
        pole = Quaternion((u @ a)+(v @ b), radians(swivel))
        return (pole @ u, pole @ v, Matrix(sitting._basis(axis, thumb) @ sitting.HAND[1].T).to_quaternion())

    def _turn(self, bone, parent, rotation):
        # Convert world turns to pose channels relative to the parent's turn.
        basis = self.basis[bone]
        bone.rotation_quaternion = self.bind[bone] @ basis.inverted() @ parent.inverted() @ rotation @ basis

    def pose(self, frame, *, reach=1):
        stage = self.stage
        lift = ease(2, 15, frame)*ease(32, 21, frame)
        tap = ease(15, 19, frame)*ease(24, 20, frame)
        # Ease the puff past the side lock in both directions. The near
        # arm counter-swings a little later, with the wrist following last.
        arc = ease(0, 4, frame)*ease(12, 5, frame) + ease(21, 27, frame)*ease(32, 28, frame)
        for side, bones in self.arms.items():
            parent = Quaternion()
            for i, bone in enumerate(bones):
                lower = ease(31+i*.5, 21+i*.5, frame)
                if side == 1:
                    t = ease(i*.45, 12+i*.65, frame)*lower
                    rotation = self.left[i].slerp(self.up[i], t).slerp(self.tap[i], tap)
                    if i == 0:
                        rotation = Quaternion((0, 1, 0), radians(-9*arc)) @ rotation
                else:
                    t = ease(1+i, 15+i, frame)*lower
                    rotation = self.right[i].slerp(self.counter[i], t)
                # Once the chair is there, lead with the elbows, then the
                # wrists. The untouched Reach key takes over at Sit frame 7.
                if reach > 1:
                    rotation = rotation.slerp(self.sweep[side][i], ease(1+i*.35, 6.5+i*.25, reach))
                self._turn(bone, parent, rotation)
                parent = rotation
        for name, curl in CURL.items():
            last = Quaternion()
            for i, angle in enumerate(curl):
                bend = angle*lift + ((POINT[i]-angle)*tap if name == 'index' else 0)
                turn = Quaternion(Vector(sitting.HAND[1][:, 1]), radians(-bend))
                if name == 'thumb':
                    turn = Quaternion(Vector(sitting.HAND[1][:, 2]), radians(-18*lift)) @ turn
                self._turn(self.bones[f'{name}{i+1}.l'], last, turn)
                last = turn
        bpy.context.view_layer.update()
        # Skin and lace need the same elbow blend. Cross to the live finger
        # weights inside the cuff, not a delta from the old reach pose.
        for side, bones in self.arms.items():
            self.g.arms[side] = tuple(np.asarray(((stage.root @ b.matrix).to_quaternion()
                                                 @ self.basis[b].inverted()).to_matrix()) for b in bones)
        q = self.g.skin(self.skin)
        q += (1-ease(1.7, 7, reach))*self.palm*(_world(stage.body)-q)
        _put(stage.parts[stage.body][0], q)
        for ob, side in stage.sleeves.items():
            mesh, p = stage.parts[ob]
            _put(mesh, self.g.sleeve(ob.name, p, side))
        return q[self.tip]
