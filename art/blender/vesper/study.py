"""Same fitted fingers and elbow solve from either side of the seated seam (mm)."""
from math import cos, radians, sin

import bpy
from mathutils import Quaternion, Vector
import numpy as np

from lune.recipe.form import ease
from reed.gait import _pitch, _yaw
from reed.stage import _world
from . import gather, sitting
from .point import Point


class Rig:
    def __init__(self, stage):
        self.stage = stage
        self.point = Point(stage)
        self.joints = {}
        self.pads = {}
        mesh = stage.parts[stage.body][0]
        for s, suffix in ((1, '.l'), (-1, '.r')):
            self.joints[s] = []
            for name, chain in gather.SLOPES.items():
                for i in range(len(chain)):
                    b = self.point.bones[f'{name}{i+1}{suffix}']
                    ray = stage.root.to_3x3() @ (b.tail-b.head)
                    self.joints[s].append((b, name, i, ray))
                if name != 'palm':
                    group = stage.body.vertex_groups[b.name].index
                    self.pads[s, name] = np.array([v.index for v in mesh.vertices
                        if any(w.group == group and w.weight > .7 for w in v.groups)])

    def reset(self):
        # Each frame is absolute. In particular, no point or pinch curl
        # survives sampling the next action, even backwards or out of order.
        for s, bones in self.point.arms.items():
            for bone in [*bones, *(j[0] for j in self.joints[s])]:
                bone.rotation_quaternion = self.point.bind[bone]

    def fingers(self, s, slopes, fan=None, weight=1.):
        """Absolute pitch toward palm, fan toward thumb. Preserve unspecified rays."""
        turns = {}
        frame = sitting.HAND[s]*[1, 1, s]
        for bone, name, i, ray in self.joints[s]:
            if name in slopes:
                a = radians(slopes[name][i])
                if fan and name in fan:
                    b = radians(fan[name][i])
                else:
                    u, v, _ = np.array(ray) @ frame
                    b = np.arctan2(v, u)
                target = Vector(frame @ [cos(a)*cos(b), cos(a)*sin(b), sin(a)])
                turn = Quaternion().slerp(ray.rotation_difference(target), weight)
            else:
                turn = Quaternion()
            self.point._turn(bone, turns.get(bone.parent.name, Quaternion()), turn)
            turns[bone.name] = turn

    def pads_at(self, s, axis, thumb):
        """Evaluated distal skin, in the requested orientation relative to wrist."""
        bpy.context.view_layer.update()
        stage = self.stage
        m = np.asarray(stage.root @ stage.rig.matrix_world.inverted())
        q = _world(stage.body) @ m[:3, :3].T + m[:3, 3]*1000
        hand = sitting._basis(axis, thumb) @ sitting.HAND[s].T
        return {name: (q[ids]-[379.3*s, -57.2, 964.]) @ hand.T
                for (side, name), ids in self.pads.items() if side == s}


class AtDesk(sitting.Seated):
    """Reach from the lap in 60 ticks, or reverse the same poses to release."""
    def __init__(self, rig, reach, lean, nod, yaw, twist=0.):
        rig.reset()
        super().__init__(rig.stage.soles, 'rest', 1.)
        self.reach = reach
        self.incline = t = ease(3, 58, reach)
        self.ribs = _yaw(radians(twist*t)) @ _pitch(radians(lean*t))
        self.head = _yaw(radians(-9+(9+yaw)*t)) @ _pitch(radians(-4+(4+nod)*t))

    def opening(self, s):
        return ease(6+2*s, 40+2*s, self.reach)

    def place(self, s, wrist, axis, thumb, pole=None):
        p, a, b = self._palm(s)
        t = self.opening(s)
        # Pick up the whole forearm before bringing the work surface in.
        # The nearer arm leads; reverse the offsets on the way back.
        up = ease(2+s*2, 23+s*2, self.reach)
        down = ease(39+s*2, 60, self.reach)
        end = np.array(wrist)
        mid = end.copy()
        mid[2] = 859+7*s
        w = p + up*(mid-p) + down*(end-mid)
        w += up*(1-down)*np.array([22*s, 32, 0])
        if pole is not None:
            start = np.array([s*.98, .5, -1.])
            pole = start+t*(np.asarray(pole)-start)
        palm = w, a+t*(np.array(axis)-a), b+t*(np.array(thumb)-b)
        self.arms[s] = self._reach(s, palm, pole)

    def locks(self, p, bent, group):
        q = super().locks(p, bent, group)
        if group in ('SL', 'SR'):
            lift = self.incline*ease(1340, 1030, p[:, 2])
            q[:, 0] *= 1-.31*lift
            q[:, 2] += 104*lift
            q[:, 1] -= 30*lift
        return q
