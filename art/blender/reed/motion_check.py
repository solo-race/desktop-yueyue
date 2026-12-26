"""Check the actual posed geometry, including the hidden hosiery joins."""

from itertools import combinations, product
from math import cos, sin

from mathutils import Vector
import numpy as np

from .stage import TIERS, TREAD, _world
from .surface import HEAD, read_points
from .validation import bvh, tris


def _cuts(p, faces):
    edges = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    edges, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    index = np.unique(edges[counts == 1])
    return index[(p[index, 2] > 580) & (p[index, 2] < 705)]


def _parts(stage):
    for ob, (mesh, p) in stage.parts.items():
        name = ob.name
        if name.startswith('Lune | ') and p[:, 2].max() < 350:
            continue  # Below the lowest hem; check the tread separately.
        indices = np.empty(len(mesh.loop_triangles)*3, 'i')
        mesh.loop_triangles.foreach_get('vertices', indices)
        f = indices.reshape(-1, 3)
        cut = None
        if ob == stage.body:
            arm = f[np.all((abs(p[f, 0]) > 169) & (p[f, 2] < 1300), axis=1)]
            yield 'arm', 'hands', mesh, arm, None
            cut = _cuts(p, f)
            f = f[(abs(p[f, 0]).max(1) < 173) & (p[f, 2].max(1) < 929)]
            group = 'thigh'
        elif ob in stage.sleeves:
            group = 'arm'
        elif 'motion_group' in ob:
            group = 'hair'
        elif name in TIERS:
            group = 'skirt'
        elif name.startswith('Lune | '):
            group = 'leg'
            if name.startswith('Lune | stocking.'):
                cut = _cuts(p, f)
            f = f[p[f, 2].max(1) > 345]
        else:
            group = 'bodice'
        yield group, name, mesh, f, cut


class Fit:
    def __init__(self, stage):
        self.stage = stage
        self.parts = list(_parts(stage))
        self.tiers = {n: f for group, n, _, f, _ in self.parts if group == 'skirt'}
        self.treads = {s: [stage.parts[stage.scene.objects[k+c]][0] for k in TREAD]
                       for s, c in ((1, 'L'), (-1, 'R'))}

    def check(self, g):
        groups = {}
        cuts = []
        for group, name, mesh, faces, cut in self.parts:
            if group == 'thigh' and g.sit:
                continue  # Masked for the folded-leg pose.
            q = read_points(mesh.vertices).astype(float)*1000
            if cut is not None:
                cuts.append(q[cut])
            groups.setdefault(group, {})[name] = bvh(q, faces)
        groups['head'] = {HEAD: bvh(_world(self.stage.face), tris(self.stage.face))}
        pairs = [('hair', 'head'), ('hair', 'arm'), ('hair', 'bodice'), ('hair', 'skirt'),
                 ('arm', 'bodice'), ('arm', 'skirt'), ('leg', 'skirt')]
        if not g.sit:
            pairs.append(('thigh', 'skirt'))
        for a, b in pairs:
            for (n, x), (m, y) in product(groups[a].items(), groups[b].items()):
                if x.overlap(y):
                    raise ValueError(f'试姿穿插：{n} / {m}')
        if not g.sit:
            self._walk(g, groups['skirt'], np.vstack(cuts))

    def _walk(self, g, tiers, cuts):
        # II and III start INSIDE the tier above. Exclude only the fitted
        # attachment rings, not intersecting fabric further down a pleat.
        limits = {(TIERS[0], TIERS[1]): 10, (TIERS[1], TIERS[2]): 8}
        for a, b in combinations(TIERS, 2):
            hits = tiers[a].overlap(tiers[b])
            if hits:
                indices = self.tiers[b][np.asarray(hits)[:, 1]]
                if (a, b) not in limits or ((indices % (61*432))//432).max() > limits[a, b]:
                    raise ValueError(f'裙层越过接缝：{a} / {b}')
        direction = Vector((-sin(g.step.yaw), -cos(g.step.yaw), 0))
        if len(cuts) != 234 or any(all(t.ray_cast(p, direction, 1600)[0] is None
                                       for t in tiers.values()) for p in cuts):
            raise ValueError('腿部截面或袜口未被裙层遮住')
        self._support(g)

    def _support(self, g):
        for s, meshes in self.treads.items():
            floor = min(read_points(m.vertices)[:, 2].min()*1000 for m in meshes)
            delta = floor - self.stage.soles[s][:, 2].min()
            if abs(delta-g.step.legs[s].lift) > .001:
                raise ValueError(f'鞋底高度异常：{s}, {delta} mm')
        if not any(leg.loaded for leg in g.step.legs.values()):
            raise ValueError('双脚均离地')


def check_joins(stage):
    """Every splice used in playback must have one interchangeable pose."""
    def snapshot(clip, direction, t):
        pose = stage.pose(clip, 0 if clip == 'Front' else direction, t)
        yield np.asarray(stage.scene.camera.matrix_world)
        yield _world(stage.face)
        for socket in stage.sockets:
            yield np.asarray(socket.matrix_world)
        for mesh, _ in stage.parts.values():
            yield read_points(mesh.vertices)*1000
        yield np.asarray([leg.loaded for leg in pose.step.legs.values()], int)

    joins = [(('Front', 0), ('TurnOut', 0), ('TurnIn', 1)),
             (('TurnOut', 1), ('Lift', 0), ('PlantLeft', 1), ('PlantRight', 1), ('TurnIn', 0)),
             (('Stride', 0), ('Lift', 1), ('Stride', 1), ('PlantLeft', 0)),
             (('Stride', .5), ('PlantRight', 0))]
    for d in (1, -1):
        for (clip, phase), *others in joins:
            reference = list(snapshot(clip, d, phase))
            for other, offset in others:
                for p, q in zip(reference, snapshot(other, d, offset), strict=True):
                    np.testing.assert_allclose(p, q, atol=.001, rtol=0,
                                               err_msg=f'{clip} → {other} ({d})')
