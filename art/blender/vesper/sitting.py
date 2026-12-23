"""Seated fittings and a continuous hem-gathering gesture on a temporary Reed stage (mm)."""
from math import pi, radians, sin, sqrt

import bpy
import numpy as np

from lune.recipe.form import ease
from reed.drape import hair
from reed.gait import Leg, _aim, _pitch, _unit, _yaw
from reed.gesture import Gesture
from reed.stage import Stage, TIERS, _put, _world
from reed.validation import expression


def _basis(axis, thumb):
    a = _unit(axis)
    c = _unit(np.cross(a, thumb))
    return np.column_stack((a, np.cross(c, a), c))


class Seated(Gesture):
    def __init__(self, soles, activity, phase):
        super().__init__(soles, 'Front', 0, 0., 1.)
        self.activity = activity
        self.phase = phase
        self.sit = self.lower = b = ease(.1, .855, phase)
        self.step.shift = np.array([0., -448+432*b, 11-367*b])
        bend = ease(.02, .44, phase)*ease(.94, .54, phase)
        self.ribs = _pitch(radians(19*bend))
        self.head = _yaw(radians(-9*ease(.67, 1., phase))) @ _pitch(radians(-4+8*bend))
        if activity != 'rest':
            self.ribs = _pitch(radians(11 if activity == 'read' else 5))
            self.head = _pitch(radians(24 if activity == 'read' else 6))
        for s, sole in soles.items():
            foot = np.array([98*s, -457+29*s, 0])
            self.step.legs[s] = Leg(self.step, s, sole, np.array([76.6*s, -5, 116]),
                                    foot, -sole[:, 2].min(), radians(8*s), 0.)
            self.arms[s] = self._reach(s)

    def _palm(self, s):
        # Wrist, forefinger direction and roll towards the thumb. Fit the
        # pads, not the palm centre, to each surface in layout.LAYOUT.
        if self.activity == 'read':
            return [180*s, -226.5+5.5*s, 815.2+.25*s], [-.4*s, -1., -.44], [-s, 0, -.38]
        if self.activity == 'work':
            if s > 0:
                return [162., -230, 811.2], [-.45, -1., -.35], [-1, 0, -.44]
            return [-291., -231, 799.], [0, -1., -.20], [1, 0, -.50]
        # Reach back before pulling the folds forward. Turn palm down only
        # when the hem is clear of the back edge of the cushion.
        t = self.phase
        back = ease(0, .23, t)
        brush = ease(.23, .68, t)
        turn = ease(.55, .84, t)
        rest = ease(.70, 1., t)
        side = [s*(337-102*back+85*brush), -38+171*back-350*brush, 966+126*brush]
        wrist = self.step.shift + side
        wrist += rest*(np.array([164*s, -238+7*s, 706.9])-wrist)
        axis = np.array([-.27*s, -.07-.47*brush, -1.])
        axis += turn*(np.array([-.65*s, -1., -.30])-axis)
        thumb = [-s*turn, turn-1, 0]
        return wrist, axis, thumb

    def _reach(self, s):
        h = np.array([190.5*s, 27.9, 1307.2])
        e = np.array([290.3*s, 17.8, 1128.5])
        w = np.array([379.3*s, -57.2, 964.])
        wrist, axis, thumb = self._palm(s)
        # Intersect reach spheres in the plane of the elbow pole. Take
        # the answer back to the original rib cage for Gesture.arm().
        v = (wrist-self.chest(h)) @ self.ribs
        u = _unit(v)
        pole = np.array([s*.98, .5, -1.])
        a = ((e-h)@(e-h) - (w-e)@(w-e) + v@v)/(2*np.linalg.norm(v))
        upper = a*u + sqrt((e-h)@(e-h) - a*a)*_unit(pole-(pole@u)*u)
        hand = _basis(axis, thumb) @ _basis([42*s, -48, -138], [0, -1, 0]).T
        return (_aim(e-h, upper, 0), _aim(w-e, v-upper, radians(-28*s)), self.ribs.T @ hand)

    def skin(self, p):
        q = self.trunk(p)
        for s, leg in self.step.legs.items():
            thigh = (s*p[:, 0] > 0) & (s*p[:, 0] < 185) & (p[:, 2] < 950)
            q[thigh] += ease(950, 830, p[thigh, 2:3])*(leg.apply(p[thigh])-q[thigh])
            arm = (s*p[:, 0] > 155) & (p[:, 2] > 810)
            q[arm] += ease(155, 190, s*p[arm, :1])*(self.chest(self.arm(p[arm], s))-q[arm])
        q[:, 2] = np.maximum(q[:, 2], 466.)
        return q

    def skirt(self, p):
        x, y, z = p.T
        d = np.clip((1084-z)/699, 0, 1)
        aft = (y+22)/np.hypot(x, y+22)
        # Follow the longer cut at the back (Iris.fall). Each row passes
        # down the back of the hip, under the thigh, then over the front roll.
        t = np.clip((1052-z)/(532+132*(.5+.5*aft)**1.45), 0, 1.02)
        back = ease(-.52, .79, aft)
        front = ease(.22, .83, -y/np.hypot(x, y))
        q = p.copy()
        q[:, 0] *= 1+.13*d-.21*t*ease(-.78, .25, aft)
        q[:, 1] -= front*(384*d-111*d**5)
        trail = 128 - 473*ease(.2, 1.07, t) + (y-130-213*t)*.16
        side = y*(1-.85*t) - 495*t**1.3
        contour = side + back*(trail-side)
        q[:, 1] += (1-front)*ease(.045, .30, t)*(contour-y)
        q[:, 2] += front*(530*d-452*d**5)
        side_z = 1084-318*d-54*d**4
        press = ease(.27, .44, t)
        rear_z = z + press*(811.8 - z - .045*(y-130-213*t) - 41*ease(.9, 1., t))
        q[:, 2] += (1-front)*(side_z + back*(rear_z-side_z) - z)
        q[:, 2] -= front*34*ease(153, 224, -q[:, 1])*(1-ease(255, 408, -q[:, 1]))
        cushion = 810.08 - 180*ease(320, 434, abs(q[:, 0])) - 90*ease(267, 383, -q[:, 1])
        q[:, 2] = np.maximum(q[:, 2], cushion)
        b = self.lower
        sweep = ease(.19, .70, self.phase)
        blend = b*front + sweep*(1-front)
        q = p + blend[:, None]*(q-p)
        q[:, 1] -= 85*sin(pi*b)*front*ease(.12, .58, d)
        q += self.step.shift
        tuck = ease(.37, .58, self.phase)*ease(.84, .7, self.phase)
        q[:, 2] -= tuck*back*98*ease(.26, .5, t)
        # Check the advance of the back edge against the nearer calf.
        calf = ease(.54, .65, self.phase)*ease(.84, .71, self.phase)
        q[:, 1] += 61*calf*back*ease(.65, .97, t)
        # Compress the pleats in a shallow arc beneath the passing fingers.
        if .04 < self.phase < .61:
            tips = np.array([[422., -103., 830.], [408., -83., 835.],
                             [400., -61., 851.], [399., -133., 882.]])
            cap = np.minimum.reduce([
                u-8.7 + ((q[:, 1]-v)**2 + (q[:, 2]-w)**2)/205
                for u, v, w in self.chest(self.arm(tips, 1))])
            press = ease(.04, .086, self.phase)*ease(.61, .52, self.phase)
            q[:, 0] -= press*np.sign(x)*np.logaddexp(0, (abs(q[:, 0])-cap)/3)*2.91
        # As the cloth crosses the rolled edge it cannot drop through the seat.
        support = 455-220*ease(320, 434, abs(q[:, 0]))-190*ease(310, 420, -q[:, 1])
        q[:, 2] = np.maximum(q[:, 2], support)
        return q

    def locks(self, p, bent, group):
        if group in ('SL', 'SR'):
            q = hair(self, p, bent, group)
            if self.activity != 'rest':
                d = ease(1340, 1030, p[:, 2])
                q[:, 0] *= 1-.31*d
                q[:, 2] += (104 if self.activity == 'read' else 81)*d
                if self.activity == 'read':
                    q[:, 1] -= 30*d
            return q
        x, y, z = p.T
        q = bent + ease(1590, 1250, p[:, 2:3])*(p-bent)
        # Sweep the train to one side before it reaches the cushion.
        d = ease(1480, 840, z)
        q[:, 1] += d*(88-138*ease(120, 365, y))
        q[:, 1] += 91*d*ease(165, 245, y)*ease(.44, .20, self.phase)
        trail = ease(1170, 635, z)
        q[:, 0] -= self.lower*trail*290*ease(45, 222, y)
        q[:, 2] += self.lower*np.maximum(0, 1020-z)**2*.00133
        carried = self.chest(q)
        return carried + ease(1400, 890, p[:, 2:3])*(q+self.step.shift-carried)


def pose(stage, activity, phase=1.):
    stage.lining.hide_render = True
    stage.cut.show_render = False
    g = Seated(stage.soles, activity, phase)
    stage._look(g)
    expression(stage.scene, ease(.665, .715, phase)*ease(.78, .725, phase))
    for ob, (mesh, p) in stage.parts.items():
        if ob == stage.body or 'motion_group' in ob:
            bent = (_world(ob)-g.chest(np.zeros(3))) @ g.ribs
            if ob == stage.body:
                q = g.skin(bent)
                a, b = stage.seam.T
                np.testing.assert_allclose(_world(stage.face)[a], q[b], atol=.001, rtol=0)
            else:
                q = g.locks(p, bent, ob['motion_group'])
        elif ob.name.startswith('Lune | '):
            q = g.step.legs[1 if ob.name.endswith('.L') else -1].apply(p)
            q[:, 2] += ease(535, 625, p[:, 2])*np.maximum(466 - q[:, 2], 0)
        elif ob in stage.sleeves:
            q = g.chest(g.arm(p, stage.sleeves[ob]))
            if activity == 'rest' and ob.name.startswith('Bias bishop'):
                # The inside of the puff rests against the first flounce.
                support = 713-68*ease(156, 248, abs(q[:, 0]))
                q[:, 2] += ease(.82, .91, phase)*5*np.logaddexp(0, (support-q[:, 2])/5)
            if ob.name.startswith("Wrist frill"):
                if activity == 'rest':
                    q[:, 2] += np.maximum(708 - q[:, 2], 0)*.75
                else:
                    q[:, 2] += 4*np.logaddexp(0, (738-q[:, 2])/4)
        elif ob.name in TIERS or 'Ribbon end' in ob.name:
            q = g.skirt(p)
        else:
            q = g.trunk(p)
        _put(mesh, q)
    bpy.context.view_layer.update()


def sit(scene, activity):
    stage = Stage(scene)
    pose(stage, activity)
    return stage
