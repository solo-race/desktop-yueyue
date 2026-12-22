"""Re-pose the verified, fitted scene in memory. Never save it or advance frame 21."""
from math import cos, pi, sin

import bpy
from mathutils import Matrix, Vector
import numpy as np

from . import drape, seated
from .gesture import Gesture
from .surface import CAP, HEAD, QUILLS, SOCKETS, read_points
from .validation import matches

TIERS = ('I • pressed sunray', 'II • tucked cascade', 'III • petal hem')
TREAD = ('Lune | lift.', 'Lune | waist.')


def _world(ob):
    live = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = np.asarray(live.matrix_world)
    return (read_points(live.data.vertices) @ m[:3, :3].T + m[:3, 3])*1000


def _put(mesh, mm):
    mesh.vertices.foreach_set('co', (mm*.001).astype('f').ravel())
    mesh.update()


class Stage:
    def __init__(self, scene):
        self.scene = scene
        self.face = scene.objects[HEAD]
        self.body = scene.objects['BaseMesh']
        self.rig = self.face.parent
        self.root = self.rig.matrix_world.copy()
        self.head = self.rig.pose.bones['head']
        self.base = self.root @ self.head.matrix
        self.sockets = {scene.objects[n]: scene.objects[n].matrix_world.copy() for n in SOCKETS}
        self.lights = {o: o.location.copy() for o in bpy.data.collections['Lune | bounce'].objects}
        self.sleeves = {o: s for s, label in ((1, 'L'), (-1, 'R'))
                        for o in bpy.data.collections['Iris | sleeve.'+label].objects}
        graph = bpy.context.evaluated_depsgraph_get()
        self.parts = {}
        # Keep the face, lashes and crown live for independent expressions.
        # Work in world space on evaluated copies of the remaining fabrics,
        # including both faces of every solidified hem and the bodice piping.
        for ob in list(scene.objects):
            if ob.type not in ('MESH', 'CURVE') or ob.hide_render:
                continue
            if ob.name in (HEAD, CAP, QUILLS) or ob.get('motion_group') in ('UP', 'BN'):
                continue
            mesh = bpy.data.meshes.new_from_object(ob.evaluated_get(graph),
                                                   preserve_all_data_layers=True, depsgraph=graph)
            mesh.transform(ob.matrix_world)
            p = read_points(mesh.vertices).astype(float)*1000
            self.parts[ob] = mesh, p
            ob.hide_render = True
            posed = bpy.data.objects.new('Stage | '+ob.name, mesh)
            scene.collection.objects.link(posed)
            if ob == self.body:
                self.cut = seated.mask(posed, p)
            if ob.name == TIERS[-1]:
                self.lining = bpy.data.objects.new('Stage | lining', mesh.copy())
                scene.collection.objects.link(self.lining)

        self.soles = {s: np.vstack([self.parts[scene.objects[k+c]][1] for k in TREAD])
                      for s, c in ((1, 'L'), (-1, 'R'))}
        _, _, self.seam = next(matches({self.face: _world(self.face), self.body: self.parts[self.body][1]}))
        bpy.context.view_layer.update()

    def _look(self, g):
        # Preserve the original drivers, the two hair roots and the neck seam.
        pivot = self.base.to_translation()
        turn = Matrix.Translation(pivot) @ Matrix(g.head).to_4x4() @ Matrix.Translation(-pivot)
        chest = Matrix(g.ribs).to_4x4()
        chest.translation = Vector(g.chest(np.zeros(3))*.001)
        self.rig.matrix_world = chest @ self.root
        self.head.matrix = self.root.inverted() @ turn @ self.base
        for ob, original in self.sockets.items():
            ob.matrix_world = chest @ turn @ original
        bpy.context.view_layer.update()

    def _warp(self, g, ob, p):
        n = ob.name
        if ob == self.body or 'motion_group' in ob:
            bent = (_world(ob)-g.chest(np.zeros(3))) @ g.ribs
            if ob == self.body:
                return g.skin(bent)
            return drape.hair(g, p, bent, ob['motion_group'])
        if n.startswith('Lune | '):
            side = 1 if n.endswith('.L') else -1
            if g.sit:
                return seated.leg(p*.001, g.sit, side)*1000
            return g.step.legs[side].apply(p)
        if ob in self.sleeves:
            return g.chest(g.arm(p, self.sleeves[ob]))
        if n in TIERS or ('Ribbon end' in n and not g.sit):
            return drape.skirt(g, p)
        return g.trunk(p)

    def pose(self, clip='Front', direction=0, phase=0., sit=0.):
        g = Gesture(self.soles, clip, direction, phase, sit)
        self._look(g)
        self.lining.hide_render = not sit
        self.cut.show_render = bool(sit)
        angle = .146*sit
        up = np.array([0, sin(angle), cos(angle)])
        floor = np.inf
        for ob, (mesh, p) in self.parts.items():
            q = self._warp(g, ob, p)
            if ob.name.startswith(TREAD):
                floor = min(floor, (q @ up).min())
            if ob == self.body:
                a, b = self.seam.T
                np.testing.assert_allclose(_world(self.face)[a], q[b], atol=.001, rtol=0)
            if ob.name == TIERS[-1] and sit:
                _put(self.lining.data, seated.lining(p*.001, sit)*1000)
            _put(mesh, q)
        for ob, origin in self.lights.items():
            ob.location = origin + Vector((.129, -.691, .743))*sit
        # Fixed projection throughout the orbit; never recenter on the silhouette.
        cam = self.scene.camera
        yaw = g.step.yaw
        height = floor*.001 + (537-288)*cam.data.ortho_scale/576
        cam.rotation_euler = (pi/2-angle, 0, -yaw)
        cam.location = (-5*sin(yaw), -5*cos(yaw)*cos(angle)+height*sin(angle),
                        5*sin(angle)+height*cos(angle))
        bpy.context.view_layer.update()
        return g
