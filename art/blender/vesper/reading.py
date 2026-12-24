"""Lift a corner, carry the sewn leaf through the gutter, and let it unroll."""
from math import atan2, cos, pi, radians, sin

import bpy
from mathutils import Matrix, Quaternion, Vector
import numpy as np

from lune.recipe.form import ease
from reed.gait import _unit
from reed.stage import _put
from reed.surface import read_points
from . import sitting
from .study import AtDesk
from .workbench import POSITIONS


class Leaf:
    def __init__(self, table):
        group = table.groups['Book']
        source = group.objects['Vesper | Book / Leaves']
        # Take another sheet of the same stock. The loose top section has
        # 81 stations but no interior rows: subdivide to roll a diagonal curl.
        original = read_points(source.data.vertices)[-324:].astype(float).reshape(81, 4, 3)*1000
        self.radius = -original[:, 2, 0]
        self.profile = original[:, 2, 2]
        u, v, d = np.meshgrid(self.radius, np.linspace(*original[0, :2, 1], 49), [-1, 1])
        self.paper = np.column_stack((u.ravel(), v.ravel(), d.ravel()))
        n = u.shape[1]*2
        faces = []
        for i in range(0, self.paper.shape[0], 2):
            if i%n < n-2:
                if i+n < len(self.paper):
                    faces.extend([(i, i+2, i+n+2, i+n), (i+1, i+n+1, i+n+3, i+3)])
                if i < n:
                    faces.append((i, i+1, i+3, i+2))
                if i+n >= len(self.paper):
                    faces.append((i, i+2, i+3, i+1))
            if i+n < len(self.paper):
                if i%n == 0:
                    faces.append((i, i+n, i+n+1, i+1))
                if i%n == n-2:
                    faces.append((i, i+1, i+n+1, i+n))
        self.sheet = bpy.data.meshes.new('Sewn leaf')
        self.sheet.from_pydata(self.paper*.001, [], faces)
        self.sheet.materials.append(source.data.materials[0])
        self.ob = bpy.data.objects.new('Vesper | Book / Turning', self.sheet)
        self.ob.parent = table.root('Book')
        group.objects.link(self.ob)
        # Reuse the printing on both sides of the spread. No world-space
        # decal or rigid text is left hovering above the curling paper.
        self.ink = []
        graph = bpy.context.evaluated_depsgraph_get()
        for ob in list(group.objects):
            key = ob.name.partition(' / ')[2].partition('.')[0]
            if key not in ('Hairline', 'Chapter', 'Running heads', 'Story', 'Line plate'):
                continue
            mesh = bpy.data.meshes.new_from_object(ob.evaluated_get(graph), depsgraph=graph)
            uv = read_points(mesh.vertices).astype(float)*1000
            side = -np.sign(uv[:, 0])
            uv[:, 0] *= -side
            uv[:, 2] = side*(2.4+np.clip(uv[:, 2]-np.interp(
                uv[:, 0], self.radius, self.profile), -.49, .49)*1.5)
            stamp = bpy.data.objects.new('Turn / '+key, mesh)
            stamp.parent = self.ob
            group.objects.link(stamp)
            self.ink.append((stamp, uv))
        self.pickup = self.pose(24)
        self.setdown = self.pose(96)
        self.pose(0)

    def curve(self, xyz):
        u, v, side = xyz.T
        # In a moving frame about the spine, wrap the near corner around
        # a diagonal cylinder. Its straight lip lies between the finger pads.
        out = np.array([-cos(self.angle), 0, sin(self.angle)])
        along = np.array([0, 1, 0])
        up = np.array([sin(self.angle), 0, cos(self.angle)])
        direction = cos(self.tilt)*out + sin(self.tilt)*along
        depth = np.maximum(0, (u-77)*cos(self.tilt)+(v-106)*sin(self.tilt))
        sweep = np.minimum(depth, 39.)
        t = self.curl*sweep/39.
        scale = np.sinc(t/pi)
        run = sweep*scale + (depth-sweep)*np.cos(t)
        rise = .5*sweep*t*np.sinc(t/(2*pi))**2 + (depth-sweep)*np.sin(t)
        base = np.interp(u, self.radius, self.profile)
        relief = (base-16)*cos(self.angle) + side*.11
        point = (u[:, None]*out + v[:, None]*along + [0, 0, 17.2] +
                 (run-depth)[:, None]*direction + rise[:, None]*up)
        normal = np.cos(t)[:, None]*up - np.sin(t)[:, None]*direction
        return point + relief[:, None]*normal

    def pose(self, tick):
        lift = ease(14, 24, tick)*ease(106, 96, tick)
        self.angle = pi*ease(24, 76, tick)
        self.tilt = radians(6+37*ease(28, 44, tick)-5*ease(60, 84, tick))
        self.curl = radians(57-97*ease(27, 51, tick)-21.8*ease(55, 84, tick))*lift
        self.ob.hide_render = not lift
        _put(self.sheet, self.curve(self.paper))
        for stamp, uv in self.ink:
            stamp.hide_render = not lift
            _put(stamp.data, self.curve(uv))
        corners = self.curve(np.array([[144, 102, 0], [144.1, 102, 0], [144, 102.1, 0]]))
        p, a, b = corners
        return p+POSITIONS['Book'], _unit(np.cross(b-p, a-p))


def _pinch(rig, part, squeeze=1.):
    rig.fingers(-1, {
        'palm': (-7, -12, -12, -12), 'index': (58, 122, 149), 'thumb': (27, 29, 32),
        'middle': (8, 29, 52), 'ring': (13, 36, 59), 'pinky': (14, 38, 61),
    }, {'thumb': (21+11*(1-squeeze), 1, -20), 'index': (10, 6, 0)}, part)


class _Reader(AtDesk):
    def arm(self, p, side):
        q = super().arm(p, side)
        if side < 0:
            # Let the deltoid and sleeve roll forward as the elbow crosses
            # the breast. The shoulder fold stays outside the bodice.
            z = p[:, 2]
            roll = ease(165, 219, -p[:, 0])*ease(1125, 1255, z)*ease(1420, 1310, z)
            q += (self.crossing*roll[:, None])*[-18, -6, -8]
        return q

    def locks(self, p, bent, group):
        q = super().locks(p, bent, group)
        if group in ('SL', 'SR'):
            # The leading sleeve carries the temple locks over its frill.
            # Keep their roots on the head, and let them settle behind it.
            lift = self.locks_up + (self.sleeve_lift if group == 'SR' else 0)
            d = lift*ease(1450, 1130, p[:, 2])
            q[:, 1] -= 22*d
            q[:, 2] += 72*d
        return q

    def sleeve(self, name, p, side):
        q = super().sleeve(name, p, side)
        if side < 0 and name.startswith('Bias bishop'):
            # The inner puff gives against the bodice during the long reach;
            # only the folds between elbow and wrist take this pressure.
            wall = -187+.0039*(q[:, 0]+42)**2
            q[:, 1] -= self.crossing*7*np.logaddexp(0, (q[:, 1]-wall)/7)
        return q

    def turn_wrist(self, amount):
        # Split axial roll with the forearm rather than twisting the
        # entire wrist seam. The material finger contacts stay fixed.
        upper, fore, hand = self.arms[-1]
        rot = Matrix(fore.T @ hand).to_quaternion()
        axis = Vector((-89., -75., -164.5)).normalized()
        angle = 2*atan2(rot.axis.dot(axis)*sin(rot.angle*.5), rot.w)
        self.arms[-1] = upper, fore @ np.array(Quaternion(axis, amount*angle).to_matrix()), hand


class Reading:
    def __init__(self, rig, table):
        self.rig = rig
        self.leaf = Leaf(table)
        # The gripping plane is between actual distal skin vertices, not
        # the fingertip bones. Keep the material points on opposite faces.
        rig.reset()
        _pinch(rig, 1.)
        f = sitting.HAND[-1]*[1, 1, -1]
        pads = rig.pads_at(-1, f[:, 0], f[:, 1])
        a, b = pads['index'] @ f, pads['thumb'] @ f
        n = self.n = _unit(np.array([.10, .96, .26]))
        self.centre = (a[(a@n).argmax()]+b[(b@n).argmin()])*.5
        rig.reset()

    def pose(self, tick, reach=60):
        """Sample TurnPage in ticks. Use its resting seam for Scan and Reach."""
        t = tick%120
        sweep = ease(24, 84, t)
        lift = sin(pi*sweep)
        clear = ease(46, 69, t)*ease(118, 99, t)
        left = ease(36, 78, t)*ease(119, 90, t)
        right = ease(0, 23, t)*ease(68, 31, t)
        away = ease(21, 45, t)*ease(120, 105, t)
        g = _Reader(self.rig, reach, 11-14*away, 24+8*away-7*lift, -9*right+4*left, 14*left)
        g.crossing = ease(40, 49, t)*ease(118, 110, t)
        g.locks_up = ease(0, 18, reach)*ease(58, 44, reach)
        g.sleeve_lift = ease(0, 9, t)*ease(120, 111, t)
        # Steady the opposite page until the leaf rises past the spine,
        # then move just outside the boards and settle onto the desk.
        axis, thumb = [-.4, -1., -.44], [-1, 0, -.38]
        height = 815.45+25*sin(pi*clear)-16.45*clear
        g.place(1, [180+86*clear, -221+7*clear, height], axis, thumb)
        a = ease(5, 23, t)*ease(120, 100, t)
        close = ease(21, 24, t)*ease(98.6, 96, t)
        _pinch(self.rig, a, close)
        c, N = self.leaf.pose(t)
        if t < 24:
            c, N = self.leaf.pickup
        elif t > 96:
            c, N = self.leaf.setdown
        # Match the skin's pinching plane to the moving normal. The last
        # degree of freedom carries the wrist around the sheet's edge.
        d = np.array([.36+.54*sweep, -.88+.2*sweep, -.22+.15*sweep+.41*lift])
        u, v, w = self.n
        axis = u*N+(1-u*u)**.5*_unit(d-(d@N)*N)
        thumb = (v*(N-u*axis)+w*np.cross(axis, N))/(1-u*u)
        wrist = c - np.stack((axis, thumb, -np.cross(axis, thumb)), axis=1) @ self.centre
        start = np.array([-180, -232, 814.95])
        axis = np.array([.4, -1, -.44])*(1-a)+a*axis
        thumb = np.array([1., 0, -.38])*(1-a)+a*thumb
        if 0 < t < 24:
            # Hook the rim with the outermost pad before the thumb closes.
            edge = self.leaf.curve(np.array([[self.leaf.radius[-1], 101, 0]]))[0]
            skin = self.rig.pads_at(-1, axis, thumb)['index']
            catch = POSITIONS['Book']+edge-skin[skin[:, 0].argmax()]-[.6, 0, 0]
            wrist += ease(24, 20, t)*(catch-wrist)
            # Roll under the lip, leaving the top side for the thumb.
            wrist[0] -= 5.2*ease(20, 21.6, t)*ease(24, 21.65, t)
        hand = ease(1, 14, t)*ease(120, 96, t)
        arc = ease(0, 7, t)*ease(14, 7, t) + ease(96, 106, t)*ease(120, 108, t)
        # Open the pinch before pulling back: clear the corner first,
        # instead of tearing the thumb through the unrolling leaf.
        g.place(-1, start+hand*(wrist-start)+arc*np.array([-9*(1-sweep), -6*sweep, 36]) +
                ease(97, 99, t)*ease(105, 99, t)*np.array([12, 18, 0]),
                axis, thumb, [-.90, .5-.91*away-.51*g.crossing, -1.+.30*away+.2*g.crossing])
        g.turn_wrist(.34*g.crossing)
        sitting.apply(self.rig.stage, g)
        return g
