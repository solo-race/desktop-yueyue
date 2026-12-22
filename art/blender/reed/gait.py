"""Reed × Lune footwork in world mm. +X is L, −Y forward; orbit about Z."""

from dataclasses import dataclass
from math import cos, pi, radians, sin, sqrt, tau

import numpy as np

from lune.recipe.form import ease


PROFILE = radians(75)
STRIDE = 950.


def _yaw(a):
    return np.array([[cos(a), -sin(a), 0], [sin(a), cos(a), 0], [0, 0, 1]])


def _pitch(a):
    return np.array([[1, 0, 0], [0, cos(a), -sin(a)], [0, sin(a), cos(a)]])


def _unit(v):
    return v / np.linalg.norm(v)


def _aim(bone, target, twist):
    # Apply axial twist first, then the shortest rotation between the two axes.
    rot = _yaw(twist)
    a, b = rot @ _unit(bone), _unit(target)
    cross = np.outer(b, a) - np.outer(a, b)
    return (np.eye(3) + cross + cross @ cross / (1 + a @ b)) @ rot


@dataclass
class State:
    yaw: float
    shift: np.ndarray
    twist: float
    legs: dict[int, "Leg"]


class Leg:
    def __init__(self, state, side, sole, pivot, target, lift, angle, pitch):
        h = np.array([127.*side, -13.8, 911.])
        k = self.rest_knee = np.array([83.*side, -19., 477.])
        # Flex above the shoe tongue rather than through the fitted leather.
        a = self.rest_ankle = np.array([76.6*side, -5., 116.])

        # A real point of the loaded sole is locked horizontally. Height is
        # determined by the entire tread (including the curved toe), not the IK.
        self.loaded = lift < 1e-9  # Round-off at the inclusive end of double support.
        self.lift = 0. if self.loaded else lift
        self.foot = _yaw(angle) @ _pitch(pitch)
        offset = target - self.foot @ pivot
        offset[2] = sole[:, 2].min() - (sole @ self.foot[2]).min() + self.lift
        self.anchor = self.foot @ pivot + offset
        hip = _yaw(state.twist) @ h + state.shift
        self.ankle = self.foot @ a + offset

        # Intersect the two reach spheres. Keep the fitted medial displacement,
        # not the rest bend angle: a fixed oblique pole drives bent knees together.
        reach = self.ankle - hip
        length = np.linalg.norm(reach)
        axis = reach / length
        upper2, lower2 = (k-h) @ (k-h), (a-k) @ (a-k)
        along = (upper2 - lower2 + length**2) / (2*length)
        forward = _yaw(.5*angle) @ [0, -1, 0]
        inward = _unit(np.cross(axis, forward)) * side
        medial = (k-h) @ _unit(np.cross(a-h, [0, -1, 0])) * side
        bend = sqrt(upper2 - along**2 - medial**2)
        self.knee = hip + along*axis + medial*inward + bend*np.cross(inward, axis)*side
        self.thigh = _aim(k-h, self.knee-hip, state.twist)
        self.shin = _aim(a-k, self.ankle-self.knee, .5*angle)

    def apply(self, p):
        # One shared warp for thigh, hose, trim and shoe. All shoe leather is
        # below the first blend, so the sole remains a single rigid object.
        z = p[:, 2:3]
        v = p - self.rest_ankle
        q = v @ self.foot.T + self.ankle
        q += ease(110, 175, z) * (v @ (self.shin - self.foot).T)
        q += ease(417, 538, z) * ((p - self.rest_knee) @ (self.thigh - self.shin).T)
        return q


def _tread(sole, degrees):
    return sole[(sole @ _pitch(radians(degrees))[2]).argmin()]


def _turn(soles, direction, phase, out):
    progress = phase if out else 1 - phase
    first = progress < .5
    u = 2*progress if first else 2*progress - 1
    step = ease(0, 1, u)
    pulse = sin(pi*u)**2 if 0 < u < 1 else 0.
    middle = sin(pi*progress)**2
    target = direction*PROFILE
    yaw = target*ease(0, 1, progress)
    # Start the lateral transfer before the shoe lifts. A softer vertical
    # take-off also eases the nearly straight knee out of its fitted angle.
    shift = np.array([direction*(-42 if first else 42)*pulse, 18*middle, -12*pulse**2 - 8*middle])
    state = State(yaw, shift, radians(-3 if out else 3)*direction*pulse, {})
    for side, sole in soles.items():
        # The loaded shoe pivots 15° about its ball while the other carries
        # the remaining 60° in the air. Exchange roles at double support.
        opening = side == direction
        moving = first == opening
        carry = step if moving else float(opening)
        pivot = _tread(sole, 2)
        pos = pivot + carry*(_yaw(target) @ pivot - pivot)
        arc = pulse if moving else 0.
        pos[0] += side*(35 if out else 26)*arc
        angle = target*(.8*carry + .2*(step if not moving else float(not first)))
        lift = (36 if first == out else 41)*arc**2
        pitch = radians((6 if out else -5)*(1 - 2*u) if moving else 2)*pulse
        state.legs[side] = Leg(state, side, sole, pivot, _yaw(-yaw) @ pos,
                               lift, angle - yaw, pitch)
    return state


def _step(soles, direction, phase, weight, entering):
    cycle = tau*phase
    # Lower the pelvis as the opposite heel touches down. This takes up the
    # long reach at both ends of the stride without stretching either leg.
    shift = np.array([28*cos(cycle)*weight, 0, -(5 + 33*sin(cycle + .05*tau)**2)*weight**2])
    state = State(direction*PROFILE, shift, radians(4)*sin(cycle)*weight, {})
    for side, sole in soles.items():
        t = (phase + (.30 if side == 1 else .80)) % 1
        air = max(0, (t - .60)/.40)
        lift = 35*sin(pi*air)**2 * weight**2
        pitch = radians(-8*ease(.12, 0, t) + 24*ease(.41, .66, t) - 32*ease(.66, .96, t))
        # Change fulcrum only on the flat part of stance. Blend back to the
        # heel in flight. The stance retreats exactly one stride per cycle.
        if .18 <= t <= .36 or not weight:
            pivot = _tread(sole, 2)
        elif t < .18:
            pivot = _tread(sole, -8)
        else:
            toe, heel = _tread(sole, 24), _tread(sole, -8)
            pivot = toe + (heel - toe)*ease(.70, .90, t)
        travel = STRIDE*(t - .30 - ease(.60, 1, t))*weight
        if air:
            travel += (18 if entering else -18)*sin(pi*weight)**2
        state.legs[side] = Leg(state, side, sole, pivot, pivot + [0, travel, 0],
                               lift, 0, pitch*weight)
    return state


def solve(soles, clip, direction, phase):
    """Solve an absolute frame. The two closing clips start on opposite supports."""
    if clip in ('TurnOut', 'TurnIn', 'Front'):
        return _turn(soles, direction, phase, clip != 'TurnIn')
    if clip == 'Stride':
        return _step(soles, direction, phase, 1., False)
    passing = {'Lift': 0., 'PlantLeft': 0., 'PlantRight': .5}[clip]
    entering = clip == 'Lift'
    weight = ease(0, 1, phase if entering else 1 - phase)
    return _step(soles, direction, passing, weight, entering)
