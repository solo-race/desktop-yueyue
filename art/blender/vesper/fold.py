"""A rotation-only, two-arm weave on the live, temporary 4D rig. World mm."""
from math import pi, radians, sin, sqrt

import bpy
from mathutils import Matrix, Quaternion, Vector
import numpy as np

from lune.recipe.form import ease
from reed.gait import _aim, _pitch, _yaw
from reed.gesture import Gesture, _roll
from . import fold_cloth, fold_fit
from .sitting import HAND, _basis


SIDES = ((1, '.l'), (-1, '.r'))
DIGITS = ('index', 'middle', 'ring', 'pinky', 'thumb')
# Adduction at the knuckle and absolute bends of the three phalanges
# relative to the fitted palm. The tucked fingers extend under the elbow.
GRIP = {
    1: ((-3, 21, 36, 50), (.5, 18, 30, 41), (4, 2, 7, 11), (8, -44, -45, -44), (-12, 0, -3, -4)),
    -1: ((-13, -1, 5, 11), (-5, -7, -10, -12), (-2, -23, -26, -26),
         (6, -25, -27, -27), (-13, -5, -9, -10)),
}


class FoldRig:
    """Two girdle pivots, not two independent shoulder translations."""

    def __init__(self, stage):
        # The head's neck ring also has shoulder weights. Keep that ring
        # and its shading guide on the original rig, even during protraction.
        rig = stage.rig.copy()
        self.body = stage.body.copy()
        self.body.parent = rig
        self.body.modifiers['Armature'].object = rig
        for ob in (rig, self.body):
            stage.scene.collection.objects.link(ob)
        bpy.context.view_layer.update()
        self.patch = fold_fit.shoulder_patch(stage)
        # Extend the same porcelain wash across the normally covered skin,
        # only on the click study copy. No material or source rig edits.
        mesh, p = stage.parts[stage.body]
        paint = mesh.attributes['Vesper / arms'].data
        fade = np.empty(len(p), dtype='f')
        paint.foreach_get('value', fade)
        fill = .75*ease(165, 202, abs(p[:, 0]))*ease(923, 998, p[:, 2])
        paint.foreach_set('value', np.maximum(fade, fill).astype('f'))
        mesh.update()
        self.bones = rig.pose.bones
        self.bind = {b: b.rotation_quaternion.copy() for b in self.bones}
        self.basis = {b: (stage.root @ b.matrix).to_quaternion() for b in self.bones}
        self.chain, self.rest, self.pivot, self.parents = {}, {}, {}, {}
        for s, tag in SIDES:
            chain = tuple(self.bones[name+tag] for name in ('shoulder', 'upperarm', 'forearm', 'hand'))
            self.chain[s] = chain
            self.rest[s] = tuple(np.array(stage.root @ b.head)*1000 for b in chain)
            # Shoulder bones begin on the back of the chest, not at the
            # sternum. Carry their entire bind frame around the front pivot;
            # the disconnected upper arm retains its original socket offset.
            self.pivot[s] = np.array([26*s, -36., 1340.])
            control = bpy.data.objects.new('Fold | girdle'+tag, None)
            stage.scene.collection.objects.link(control)
            control.location = self.pivot[s]*.001
            control.rotation_mode = 'QUATERNION'
            parent = chain[0].constraints.new('CHILD_OF')
            parent.target = control
            parent.inverse_matrix = Matrix.Translation(-control.location) @ stage.root
            parent.influence = 0.
            self.parents[s] = parent

    def _turn(self, bone, parent, turn):
        basis = self.basis[bone]
        bone.rotation_quaternion = self.bind[bone] @ basis.inverted() @ parent.inverted() @ turn @ basis

    def drive(self, g):
        for s, tag in SIDES:
            chain = self.chain[s]
            parent = self.parents[s]
            parent.influence = float(g.amount > 0)
            if not g.amount:
                for b in chain[1:] + tuple(chain[-1].children_recursive):
                    b.rotation_quaternion = self.bind[b]
                continue
            last = Matrix(g.girdle[s]).to_quaternion()
            parent.target.rotation_quaternion = last
            for bone, motion in zip(chain[1:], g.arms[s], strict=True):
                turn = Matrix(motion).to_quaternion()
                self._turn(bone, last, turn)
                last = turn
            grip = ease(.55, .98, g.phase[s])
            if s > 0:
                # Cup the metacarpals inside the other elbow. Straighten
                # the little finger first so the ring finger can pass it.
                axis = last.inverted() @ Vector((.35, 1, 0))
                turn = Quaternion(axis, radians(-5*grip))
                for j in range(1, 5):
                    self._turn(self.bones[f'palm{j}.l'], Quaternion(), turn)
            for digit, (spread, *angles) in zip(DIGITS, GRIP[s], strict=True):
                if s > 0 and digit == 'pinky':
                    spread -= 16*(1-grip)
                last = Quaternion()
                close = Quaternion(Vector(HAND[s][:, 2]), radians(spread*grip))
                for i, angle in enumerate(angles, 1):
                    turn = close @ Quaternion(Vector(HAND[s][:, 1]), radians(-s*angle*grip))
                    self._turn(self.bones[f'{digit}{i}{tag}'], last, turn)
                    last = turn


def _swing(a, b, t):
    start = Matrix(a).to_quaternion()
    return np.asarray(start.slerp(Matrix(b).to_quaternion(), t).to_matrix())


def _folded(rig, s, lift):
    # Choose the two axes by elevation and span. The third component
    # follows from each *measured* length. Only rotations go to the rig.
    _, h, e, w = rig.rest[s]
    if s > 0:
        yaw, dip, span, z, depth, rise = 42., 8., 158., 1169., -268., 25.
        hand = _basis([-1, .866, -.407], [0, 2.9, 1])
    else:
        yaw, dip, span, z, depth, rise = 42., 9., 165., 1134., -207., 1.
        hand = _basis([1, -.044, .86], [0, .34, 1])
    pivot = rig.pivot[s]
    girdle = _yaw(radians(-s*yaw)) @ _roll(radians(s*(dip-4*lift)))
    shoulder = pivot+girdle @ (h-pivot)
    dx, dz = s*span-shoulder[0], z+22*lift-shoulder[2]
    dy = -sqrt((e-h) @ (e-h)-dx*dx-dz*dz)
    u = np.array([dx, dy, dz])
    forward = depth-11*lift-shoulder[1]-dy
    v = np.array([-s*sqrt((w-e) @ (w-e)-forward*forward-rise*rise), forward, rise])
    # Point the elbow hinge into the bend plane; turn the radius/ulna
    # before bending the wrist, rather than asking the wrist to roll.
    upper = _basis(u, v) @ _basis(e-h, w-e).T
    palm = hand @ HAND[s].T
    fore = _aim(palm @ (w-e), v, 0.) @ palm
    return girdle, (upper, fore, palm)


class Fold(Gesture):
    """The right forearm goes underneath first. The left hand slips into its crook."""

    def __init__(self, stage, cue):
        super().__init__(stage.soles, 'Front', 0, 0.)
        self.rig = stage.fold
        self.amount = a = cue.fold
        self.lift = cue.lift
        self.head = _yaw(radians(cue.yaw)) @ _pitch(radians(cue.nod)) @ self.head
        self.phase = {s: a-s*.08*sin(pi*a) for s, _ in SIDES}
        self.girdle = {}
        self.upper = {}
        self.joints = {}
        for s, t in self.phase.items():
            girdle, target = _folded(self.rig, s, cue.lift)
            self.girdle[s] = _swing(np.eye(3), girdle, t)
            if a:
                # Swing up outside the skirt. Leave the wrist off the ribs until it clears the bow.
                wave = sin(pi*t)
                arc = _roll(radians(-18*s*wave*(1-t)**1.45))
                arc = _pitch(radians((-18 if s > 0 else -28)*wave)) @ arc
                upper, fore, palm = (arc @ _swing(x, y, t) for x, y in zip(self.arms[s], target))
                sweep = ease(.2, .72, a)*sin(pi*(1-a)/.8)
                if s > 0:
                    # Clear the rising fingers, then settle from above.
                    tuck = ease(.66, .89, t)*sin((1-t)*pi/.34)
                    move = _roll(radians(13*sweep+16*tuck)) @ _yaw(radians(10*sweep))
                else:
                    seat = min(1., (1-t)*6)*ease(.55, .88, a)
                    turn = (.33+.67*cue.lift)*ease(.795, .91, a)*ease(1, .965, a)
                    move = _yaw(radians(10*sweep+11*seat+turn))
                    gather = ease(.61, .81, a)*sin((1-a)*pi/.39)
                    upper = _yaw(radians(6*gather)) @ upper
                self.arms[s] = upper, move @ fore, move @ palm
        self.rig.drive(self)

    def read(self, stage):
        # Read back the actual evaluated chain, including the two socket
        # offsets. Use it for both walls of the cloth as well as the skin.
        for s, _ in SIDES:
            _, h, e, w = self.rig.rest[s]
            if self.amount:
                bones = self.rig.chain[s][1:]
                self.joints[s] = tuple(np.array(stage.root @ b.head)*1000 for b in bones)
                self.arms[s] = tuple(np.asarray(((stage.root @ b.matrix).to_quaternion()
                                      @ self.rig.basis[b].inverted()).to_matrix()) for b in bones)
            else:
                upper, fore, _ = self.arms[s]
                elbow = h+upper @ (e-h)
                self.joints[s] = h, elbow, elbow+fore @ (w-e)

            # The deltoid and loose upper band ride the swing. Let the
            # humerus turn inside them instead of winding up the armhole.
            girdle = self.girdle[s]
            socket, elbow, _ = self.joints[s]
            swing = _aim(girdle @ (e-h), elbow-socket, 0.) @ girdle
            self.upper[s] = _swing(swing, self.arms[s][0], .04)

        self.body = fold_fit.skin(self, stage, stage.parts[stage.body][1])
        self.pressure = fold_cloth.fit(self, stage, self.body) if self.amount > .5 else None

    def warp(self, stage, ob, p):
        if ob == stage.body:
            return self.body
        if self.amount:
            if ob in stage.sleeves:
                side = stage.sleeves[ob]
                q = fold_fit.sleeve(self, ob, p, side)
                if self.pressure:
                    self.pressure[side].press(q)
                    if ob.name == 'Bias bishop.R' and self.amount > .66:
                        fold_cloth.underfold(stage.parts[ob][0], q, self.amount)
                return q
            if ob.name.startswith(('torso ·', 'Silk binding', 'Fan pleats.', 'Sweetheart',
                                   'Princess seam.', 'Centre fold.')):
                return fold_fit.bodice(self, p)
        q = stage._warp(self, ob, p)
        if ob.get('motion_group') in ('SL', 'SR'):
            outer = ob['motion_group'] == 'SL'
            t = self.phase[1 if outer else -1]
            x = 135*ease(0, .38, t)+44*ease(.22, .52, t)*ease(.97, .64, t)
            y = 40*ease(0, .22, t)
            cast = (2460 if outer else 2260)*t*(1-t)**4
            z = p[:, 2]
            q[:, 0] += np.sign(p[:, 0])*x*ease(1480, 1160, z)
            q[:, 1] -= y*ease(1470, 1300, z)+cast*ease(1410, 1095, z)
            q[:, 2] += (x*x+(y+cast)**2)/500*ease(1450, 1030, z)
        return q
