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
from . import gather


def _basis(axis, thumb):
    a = _unit(axis)
    c = _unit(np.cross(a, thumb))
    return np.column_stack((a, np.cross(c, a), c))


HAND = {s: _basis([42*s, -48, -138], [0, -1, 0]) for s in (1, -1)}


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
        self.load = gather.press(phase)
        self.frames = {}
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
        wrist, axis, thumb = gather.palm(self.phase, s)
        return wrist+self.step.shift, axis, thumb

    def _reach(self, s, palm=None, pole=None):
        h = np.array([190.5*s, 27.9, 1307.2])
        e = np.array([290.3*s, 17.8, 1128.5])
        w = np.array([379.3*s, -57.2, 964.])
        wrist, axis, thumb = self._palm(s) if palm is None else palm
        # Intersect reach spheres in the plane of the elbow pole. Take
        # the answer back to the original rib cage for Gesture.arm().
        v = (wrist-self.chest(h)) @ self.ribs
        u = _unit(v)
        back = ease(.41, .30, self.phase)
        # The elbow starts its arc before the palm loads and relaxes
        # after the fingers release, not on the pressure clock.
        open_out = ease(.05, .215, self.phase)*ease(.93, .705, self.phase)
        if pole is None:
            pole = np.array([s*(.98+.47*open_out), .5+.79*back*open_out,
                             -1.+1.56*ease(.43, .65, self.phase)*open_out])
        a = ((e-h)@(e-h) - (w-e)@(w-e) + v@v)/(2*np.linalg.norm(v))
        upper = a*u + sqrt((e-h)@(e-h) - a*a)*_unit(pole-(pole@u)*u)
        self.frames[s] = wrist, _basis(axis, thumb)*[1, 1, s]
        hand = _basis(axis, thumb) @ HAND[s].T
        return (_aim(e-h, upper, 0), _aim(w-e, v-upper, radians(-28*s)), self.ribs.T @ hand)

    def arm(self, p, side):
        q = super().arm(p, side)
        # At the deepest reach the palm rotates across the forearm.
        # Widen the wrist blend along the hand instead of shearing the
        # inside of the wrist along horizontal cuts through the cuff.
        wrap = ease(.125, .205, self.phase)*ease(.425, .325, self.phase)
        if wrap:
            _, elbow, hand = self.arms[side]
            v = p-[379.3*side, -57.2, 964.]
            along = v @ HAND[side][:, :1]
            weight = ease(-38, 38, along)-ease(980, 930, p[:, 2:3])
            q += wrap*ease(260, 320, side*p[:, :1])*weight*(v @ (hand-elbow).T)
        return q

    def skin(self, p):
        q = self.trunk(p)
        for s, leg in self.step.legs.items():
            thigh = (s*p[:, 0] > 0) & (s*p[:, 0] < 185) & (p[:, 2] < 950)
            q[thigh] += ease(950, 830, p[thigh, 2:3])*(leg.apply(p[thigh])-q[thigh])
            arm = (s*p[:, 0] > 155) & (p[:, 2] > 810)
            q[arm] += ease(155, 190, s*p[arm, :1])*(self.chest(self.arm(p[arm], s))-q[arm])
        q[:, 2] = np.maximum(q[:, 2], 466.)
        return q

    def skirt(self, p, layer=0):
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
        if self.load:
            for frame in self.frames.values():
                q = gather.smooth(q, frame, self.load, layer)
        # As the cloth crosses the rolled edge it cannot drop through the seat.
        support = 455-220*ease(320, 434, abs(q[:, 0]))-190*ease(310, 420, -q[:, 1])
        q[:, 2] = np.maximum(q[:, 2], support)
        return q

    def sleeve(self, name, p, side):
        q = self.chest(self.arm(p, side))
        if self.load:
            wrist, frame = self.frames[side]
            u, _, depth = ((q-wrist) @ frame).T
            if name.startswith('Wrist frill'):
                fold = 24 + .004*(u-15)**2
                q -= (self.load*ease(10, 35, depth)*ease(-23, 48, u)*40)[:, None]*frame[:, 0]
                q -= (self.load*3*np.logaddexp(0, (depth-fold)/3))[:, None]*frame[:, 2]
            if name.startswith('Bias bishop'):
                limit = 28+.004*(u+73)**2
                q -= (self.load*5*np.logaddexp(0, (depth-limit)/5))[:, None]*frame[:, 2]
        if self.activity == 'rest' and name.startswith('Bias bishop'):
            # The inside of the puff rests against the first flounce.
            top = 1045-70*ease(159, 240, abs(q[:, 0]))+self.step.shift[2]
            press = ease(.58, .68, self.phase)*ease(.86, .81, self.phase)
            q[:, 2] += press*4*np.logaddexp(0, (top-q[:, 2])/4)
            support = 713-68*ease(156, 248, abs(q[:, 0]))
            q[:, 2] += ease(.82, .91, self.phase)*5*np.logaddexp(0, (support-q[:, 2])/5)
        if name.startswith('Wrist frill'):
            if self.activity == 'rest':
                q[:, 2] += np.maximum(708 - q[:, 2], 0)*.75*(1-self.load)
            else:
                q[:, 2] += 4*np.logaddexp(0, (738-q[:, 2])/4)
        return q

    def knot(self, p):
        q = self.trunk(p)
        load = ease(.15, .24, self.phase)*ease(.42, .32, self.phase)
        q[:, 0] *= 1-.48*load*ease(14, 128, abs(p[:, 0]))
        q[:, 1] -= load*ease(110, 200, p[:, 1])*48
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
        # The retreating elbows cast the long locks behind the hands.
        lift = ease(-.015, .14, self.phase)*ease(.53, .29, self.phase)
        cast = ease(1450, 1150, z)*lift
        q[:, 1] += cast*(75+81*ease(110, 260, abs(x)))
        q[:, 2] += cast*ease(1190, 840, z)*84
        trail = ease(1170, 635, z)
        q[:, 0] -= self.lower*trail*290*ease(45, 222, y)
        q[:, 2] += self.lower*np.maximum(0, 1020-z)**2*.00133
        carried = self.chest(q)
        return carried + ease(1400, 890, p[:, 2:3])*(q+self.step.shift-carried)


def pose(stage, activity, phase=1.):
    g = Seated(stage.soles, activity, phase)
    if g.load or hasattr(stage, 'knuckles'):
        # Relax the fingers more slowly than the cloth springs back.
        gather.fingers(stage, HAND, ease(.12, .215, phase)*ease(.94, .745, phase))
    apply(stage, g)


def apply(stage, g):
    """Use the same neck, leg, cloth and cuff warps on both sides of Sit:90."""
    stage.lining.hide_render = True
    stage.cut.show_render = False
    phase = g.phase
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
            q = g.sleeve(ob.name, p, stage.sleeves[ob])
        elif ob.name.startswith('pelvis_skirt · R02.Bow'):
            q = g.knot(p)
        elif ob.name in TIERS or 'Ribbon end' in ob.name:
            q = g.skirt(p, TIERS.index(ob.name) if ob.name in TIERS else 0)
            if ob.name.startswith('pelvis_skirt'):
                # The tails fold towards the centre before the fingers
                # meet on either side, then fan out again behind the palms.
                q[:, 0] *= 1-.76*ease(.105, .19, phase)*ease(.465, .345, phase)
        else:
            q = g.trunk(p)
        _put(mesh, q)
    bpy.context.view_layer.update()


def sit(scene, activity):
    stage = Stage(scene)
    pose(stage, activity)
    return stage
