"""Animate the live left arm on the mark, in the camera of the selected take."""
from math import radians

import bpy
from mathutils import Matrix, Quaternion, Vector
import numpy as np

from lune.recipe.form import ease
from reed.stage import _put, _world
from reed.surface import read_points
from . import sitting


# Absolute curl changes of the three phalanges, in the fitted palm frame.
# Relax the other fingers into the palm; uncurl just the index for the tap.
CURL = {'index': (2, 6, 12), 'middle': (39, 64, 83),
        'ring': (41, 60, 72), 'pinky': (42, 57, 64), 'thumb': (4, 12, 21)}
POINT = (-3, -31, -51)


class Point:
    def __init__(self, stage):
        self.stage = stage
        sitting.pose(stage, 'rest', 0.)
        self.g = sitting.Seated(stage.soles, 'rest', 0.)
        self.idle = [Matrix(m).to_quaternion() for m in self.g.arms[1]]
        self.bones = stage.rig.pose.bones
        self.arm = [self.bones[name+'.l'] for name in ('upperarm', 'forearm', 'hand')]
        self.basis = {b: (stage.root @ b.matrix).to_quaternion() for b in self.bones}
        self.bind = {b: b.rotation_quaternion.copy() for b in self.bones}
        self.up = self._targets([128, -106, -162], [44, -143, 123], [.07, -.58, .81], [.23, 1, .46])
        self.tap = self._targets([101, -136, -152], [55, -132, 147], [.36, -.58, .72], [.35, 1, .45])

        mesh, _ = stage.parts[stage.body]
        self.start = read_points(mesh.vertices).astype(float)*1000
        self.rest = self._pose(0)
        # A material point on the distal pad, not the wrist or bone origin.
        index = self.bones['index3.l']
        group = stage.body.vertex_groups[index.name].index
        ids = [v.index for v in mesh.vertices if any(w.group == group and w.weight > .7 for w in v.groups)]
        self.tip = ids[(self.rest[ids] @ np.array(stage.root.to_3x3() @ (index.tail-index.head))).argmax()]

    def _targets(self, upper, fore, axis, thumb):
        # Author the elbow and wrist arcs separately; the thumb controls roll.
        a, b = [self.idle[i] @ (self.stage.root.to_3x3() @ (bone.tail-bone.head))
                for i, bone in enumerate(self.arm[:2])]
        return (a.rotation_difference(Vector(upper)) @ self.idle[0],
                b.rotation_difference(Vector(fore)) @ self.idle[1],
                Matrix(sitting._basis(axis, thumb) @ sitting.HAND[1].T).to_quaternion())

    def _turn(self, bone, parent, rotation):
        # Convert world turns to pose channels relative to the parent's turn.
        basis = self.basis[bone]
        bone.rotation_quaternion = self.bind[bone] @ basis.inverted() @ parent.inverted() @ rotation @ basis

    def _pose(self, frame):
        lift = ease(2, 15, frame)*ease(32, 21, frame)
        tap = ease(15, 19, frame)*ease(24, 20, frame)
        parent = Quaternion()
        for i, bone in enumerate(self.arm):
            t = ease(i*.5, 11+i, frame)*ease(31+i*.5, 21+i*.5, frame)
            rotation = self.idle[i].slerp(self.up[i], t).slerp(self.tap[i], tap)
            self._turn(bone, parent, rotation)
            parent = rotation
        for name, curl in CURL.items():
            last = Quaternion()
            for i, angle in enumerate(curl):
                bend = angle*lift + ((POINT[i]-angle)*tap if name == 'index' else 0)
                turn = Quaternion(Vector(sitting.HAND[1][:, 1]), radians(-bend))
                self._turn(self.bones[f'{name}{i+1}.l'], last, turn)
                last = turn
        bpy.context.view_layer.update()
        return _world(self.stage.body)

    def pose(self, frame):
        stage = self.stage
        body = self._pose(frame)
        # Carry the original shoulder fitting through the join. The skin and
        # fingertips come from the evaluated armature, not a screen-space warp.
        q = self.start + body - self.rest
        _put(stage.parts[stage.body][0], q)
        # Dress the same animated bones with the existing puff and lace.
        self.g.arms[1] = tuple(np.asarray(((stage.root @ b.matrix).to_quaternion()
                                          @ self.basis[b].inverted()).to_matrix()) for b in self.arm)
        for ob, side in stage.sleeves.items():
            if side == 1:
                mesh, p = stage.parts[ob]
                _put(mesh, self.g.sleeve(ob.name, p, side))
        return q[self.tip]
