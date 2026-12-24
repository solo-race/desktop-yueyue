"""Four alternating home-row strokes and a glance at the display (mm, 60 Hz)."""
from math import sin, tau

import numpy as np

from lune.recipe.form import ease
from reed.surface import read_points
from . import sitting
from .study import AtDesk
from .workbench import POSITIONS


FAN = {'index': (3, 1, 0), 'middle': (-1, 0, 1), 'ring': (-7, -4, 1),
       'pinky': (-12, -8, -1), 'thumb': (24, 4, -10)}
CURVE = {'palm': (-7, -6, -7, -10), 'index': (7, 27, 45), 'middle': (8, 29, 47),
         'ring': (8, 28, 42), 'pinky': (8, 27, 41), 'thumb': (-1, 8, 18)}
STRIKE = {'index': (22, 44, 61), 'middle': (22, 43, 58)}


class Keyboard:
    """Move each selected cap, letter and finger guide together from rest."""

    def __init__(self, table):
        group = table.groups['Keyboard']
        self.keys = {}
        self.guides = {}
        for side, label in ((1, 'F'), (-1, 'J')):
            marker, = (ob for ob in group.objects if ob.get('contact') == 'key.'+label)
            pos = np.array(marker.location)*1000
            locator, = (ob for ob in group.objects if ' / Locator' in ob.name
                        and abs(ob.location.x-marker.location.x) < .001)
            key = side, 'index'
            self.keys[key] = pos
            self.guides[key] = [(ob, ob.location.z) for ob in (marker, locator)]
            self.keys[side, 'middle'] = pos+[18*side, 0, 0]  # D / K
        # The four caps share one bank. Select complete keys in keyboard
        # space (18 mm pitch); their legends are a separate joined mesh.
        self.parts = []
        for name in ('Caps', 'Legends'):
            mesh = group.objects[group.name+' / '+name].data
            points = read_points(mesh.vertices)
            regions = {key: (np.abs(points[:, :2]*1000-pos[:2]) < 9).all(axis=1)
                       for key, pos in self.keys.items()}
            for ids in regions.values():
                assert ids.sum() == 80 if name == 'Caps' else ids.any()
            self.parts.append((mesh, points, regions))

    def press(self, key, depth):
        for mesh, rest, regions in self.parts:
            points = rest.copy()
            points[regions[key], 2] -= depth*.001
            mesh.vertices.foreach_set('co', points.ravel())
            mesh.update()
        for name, guides in self.guides.items():
            for ob, z in guides:
                ob.location.z = z - (depth*.001 if key == name else 0.)


class Typing:
    def __init__(self, rig, table):
        self.rig = rig
        self.board = Keyboard(table)
        self.touches = {}
        rig.reset()
        for (s, digit), target in self.board.keys.items():
            # Fit the actual low point of each pad to the sloped, printed
            # land, slightly ahead of the raised F and J guides.
            rig.fingers(s, {**CURVE, digit: STRIKE[digit]}, FAN)
            pad = rig.pads_at(s, [-.56*s, -1, -.10], [-s, 0, -.13])[digit]
            tip = pad[np.argmin(pad[:, 2]+.065*pad[:, 1])]
            self.touches[s, digit] = POSITIONS['Keyboard']+target+[0, -1.5, .22]-tip
        rig.reset()

    def pose(self, tick, reach=60):
        """Three 96-tick phrases then Review; both ends use the same hover."""
        beat = tick % 96 if tick < 288 else 0
        review = tick-288
        glance = ease(0, 26, review)*ease(82, 56, review)
        lift = ease(4, 37, review)*ease(84, 50, review)
        breath = sin(tau*beat/96)
        g = AtDesk(self.rig, reach, 9+.6*breath-4*lift, 19+1.4*sin(tau*beat/48)-15*glance,
                   1+2*breath+16*glance, 3*lift)
        # The hanging side curls ride over the advancing cuffs before
        # settling above the keyboard. Don't wait for the chin to dip.
        g.incline = 1.55*ease(0, 21, reach)-.42*ease(48, 60, reach)

        # F, J, D, K. Contact at tick 8, bottom out at 11, then rise
        # with the switch before parting. Each hand prepares its next
        # stroke while the other finishes (local clock -12 through 35).
        active = (1 if beat % 48 < 24 else -1, 'index' if beat < 48 else 'middle')
        t = beat % 24
        depth = 3*ease(8, 11, t)*ease(14, 11, t)
        self.board.press(active, depth)
        for s in (1, -1):
            phase = (beat - (0 if s == 1 else 24) + 12) % 96
            digit = 'index' if phase < 48 else 'middle'
            local = phase % 48 - 12
            settle = ease(-9, 8, local)*ease(27, 14, local)
            curl = ease(0, 8, local)*ease(22, 14, local)
            recoil = ease(15, 23, local)*ease(35, 23, local)
            pause = ease(1, 21+s*4, review)*ease(84, 59+s*4, review)
            settle *= 1-pause
            recoil *= 1-pause
            rest = np.array([s*(117+4*s+9*pause), -235+4*s+10*pause,
                             812-s+11*recoil-7*pause])
            wrist = rest+settle*(self.touches[s, digit]-rest)
            if (s, digit) == active:
                wrist[2] -= depth
            angles = np.array(CURVE[digit])
            # Ring and little finger trail the striking pair, most on
            # the D/K strokes. Neither knuckle has to push a key.
            follow = ease(2, 12, local)*ease(28, 14, local)*(1 if digit == 'middle' else .45)
            slopes = {**CURVE, digit: angles+curl*(STRIKE[digit]-angles),
                      'ring': CURVE['ring']+np.array([4, 6, 7])*follow,
                      'pinky': CURVE['pinky']+np.array([2, 4, 5])*follow}
            self.rig.fingers(s, slopes, FAN, g.opening(s))
            # Approach from outside the two locks. Lead the turn with
            # the elbow, then unroll the wrist and bring the fingers in.
            arc = ease(5+s*2, 21+s*2, reach)*ease(60, 44+s*2, reach)
            wrist += arc*np.array([102*s, -32, 0])
            turn = ease(3, 16, reach)*ease(60, 38, reach)
            axis = [-(.56+.12*arc)*s, -1, -.10+.035*recoil+.19*turn]
            g.place(s, wrist, axis, [-s, 0, -.13])
        sitting.apply(self.rig.stage, g)
        return g
