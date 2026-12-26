"""Shoulder-anchored grab study. Body and costume stay in local 4D space."""
from math import cos, radians, sin, tau

import numpy as np

from lune.recipe.form import ease
from reed.gait import _pitch, _yaw
from reed.gesture import Gesture, _roll
from reed.motion_check import Fit
from reed.stage import TIERS
from reed.surface import read_points
from .reaction_arms import _hinge, _rest
from .reaction_cues import DRAG_VIEW, FPS, SHOULDERS


def _stroke(frame, side, leg=False):
    # Unlocked clocks. An uneven recovery stroke keeps the hands and feet
    # from changing direction together, including after a second sudden tug.
    time = frame/FPS
    a = tau*time*(1.53 if leg else 1.23)
    a += side*.49*sin(.28*a)
    a += (1.3 if leg else .3) + (3.55 if side < 0 else 0.)
    return .5+.5*sin(a+.27*sin(.37*a)+.16*sin(2*a))


def _kick(leg, s, d):
    # Forward kinematics from Front: the sole is no longer an IK target.
    # Use the same ankle hinge and skin/stocking blends as on the ground.
    kick = _stroke(d.frame, s, True)
    tuck = _stroke(d.frame-3, s, True)
    hip = np.array([127*s, -13.8, 911.])
    a, w = d.air, d.effort
    forward = 3*a + (4+19*kick)*w
    back = 5*a + (2+44*tuck)*w
    angle = -s*(2.4*a + w*(1+8*kick))
    thigh = _roll(radians(angle-5*d.trail)) @ _pitch(radians(-forward))
    shin = _roll(radians(angle-8*d.fan)) @ _pitch(radians(back))
    foot = _yaw(radians(s*6*a)) @ _roll(radians(angle-10*d.fan))
    foot = foot @ _pitch(radians(back+12*a+4*d.bob))
    leg.knee = hip + thigh @ (leg.knee-hip)
    leg.ankle = leg.knee + shin @ (leg.ankle-leg.rest_knee)
    leg.thigh, leg.shin, leg.foot = thigh @ leg.thigh, shin @ leg.shin, foot
    leg.loaded = False


def _reach(s, d, rest):
    a, w = d.air, d.effort
    reach = _stroke(d.frame, s)
    follow = _stroke(d.frame-2, s)
    flick = _stroke(d.frame-3, s)
    raise_arm = 3.8*a + w*(10.2+46*reach)
    roll = s*raise_arm + 3.5*d.sway
    forward = a*2+w*(4+13*follow)
    # Independent arm, forearm and palm axes. Relax the elbow, drop the
    # fingertips, then take the remaining motion solely from the drag.
    upper = _roll(radians(-roll)) @ _pitch(radians(-forward))
    fore = _roll(radians(-s*(2*a+w*(9+86*follow))-6*d.trail))
    fore = fore @ _pitch(radians(8*a-w*(18+27*reach)))
    palm = _roll(radians(-s*(6*a+w*(12+85*flick))-10*d.trail))
    palm = palm @ _pitch(radians(13*a-w*(30+27*follow)+9*d.bob))
    return tuple(u @ v for u, v in zip((upper, fore, palm), rest))


class Suspended(Gesture):
    def __init__(self, soles, cue):
        super().__init__(soles, 'Front', 0, 0.)
        self.cue = d = cue
        self.step.yaw = -DRAG_VIEW
        a, w = d.air, d.effort
        nod = 11*a - w*(10+3*sin(.39*d.frame)) + 3*d.bob
        glance = 4*w*sin(.34*d.frame)+5*d.sway
        tilt = -3*a+4.5*d.trail+3*w*sin(.29*d.frame)
        self.head = _roll(radians(tilt)) @ _yaw(radians(glance)) @ _pitch(radians(nod)) @ self.head
        self.joints = {}
        for s, leg in self.step.legs.items():
            if a:
                _kick(leg, s, d)
                self.arms[s] = _reach(s, d, self.arms[s])
            h, e, wrist = _rest(s)
            u, v, _ = self.arms[s]
            elbow = h + u @ (e-h)
            self.joints[s] = h, elbow, elbow+v @ (wrist-e)

    def arm(self, p, side):
        q = super().arm(p, side)
        bend = _hinge(p, side, self.arms[side], self.cue.effort)
        return q + ease(155, 215, side*p[:, :1])*bend

    def warp(self, stage, ob, p):
        q = stage._warp(self, ob, p)
        d = self.cue
        z = p[:, 2]
        if ob.name in TIERS or 'Ribbon end' in ob.name:
            # One field on both sides of the three hems. Tilt from the
            # waistband so the fabric trails, never slides off the bodice.
            drop = ease(1030, 400, z)
            q[:, 0] += drop*84*d.trail
            q[:, 2] += drop*(18*d.bob+12*d.effort+.11*d.trail*p[:, 0])
            # The knee pushes the inside pleats before the toe straightens.
            for side, leg in self.step.legs.items():
                press = ease(130, 205, -leg.knee[1])*ease(-80, 80, side*p[:, 0])
                q[:, 1] -= 34*press*ease(930, 650, z)*ease(30, 170, -p[:, 1])
        lock = ob.get('motion_group')
        if lock in ('SL', 'SR'):
            q[:, 0] += 35*d.trail*ease(1490, 1030, z)
            q[:, 1] -= (32*d.air+15*d.effort)*ease(1440, 1180, z)
            q[:, 2] += 11*d.bob*ease(1350, 1000, z)
        elif lock:
            depth = ease(1450, 630, z)
            q[:, 0] += depth*134*d.fan
            q[:, 1] += (58*d.air+30*d.effort)*ease(1490, 1150, z)
            q[:, 2] += depth*(28*d.bob+18*d.effort+17*d.fan**2)
        return q


class AirFit(Fit):
    """Keep all original intersection, tier and 234 cut-ray checks."""
    def _support(self, g):
        if not g.cue.air:
            return super()._support(g)
        d = g.cue
        up = [cos(DRAG_VIEW)*sin(d.roll), sin(DRAG_VIEW)*sin(d.roll), cos(d.roll)]
        for s, meshes in self.treads.items():
            leg = g.step.legs[s]
            q = np.vstack([read_points(m.vertices) for m in meshes]).astype(float)*1000
            expected = (self.stage.soles[s]-leg.rest_ankle) @ leg.foot.T + leg.ankle
            np.testing.assert_allclose(q, expected, atol=.001, rtol=0)
            lowest = ((q-SHOULDERS) @ up).min() + SHOULDERS[2] + d.z
            assert lowest > self.stage.soles[s][:, 2].min(), ('离地', s)
