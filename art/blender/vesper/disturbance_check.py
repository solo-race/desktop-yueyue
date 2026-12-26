"""Measure the live 4D stage, including the source-action joins and material contacts."""
import ast
from collections import defaultdict

import numpy as np

from crescent.check import LIP_BOTTOM, LIP_TOP
from reed.gait import STRIDE, _unit
from reed.motion_check import Fit
from reed.snapshot import report
from reed.stage import TIERS, _world
from reed.surface import CAP, QUILLS
from reed.validation import bvh, expression, skin, tris
from .check import tree
from .desk_check import _faces, _gap, _keys, _page
from .disturbance import _step
from .disturbance_cues import COUNTS, KEYS, cue, travel
from .face_check import fit
from .face_eyes import RIM
from .faces import DOWN
from .reaction_arms import _rest
from .reaction_face import BORDER, pose
from .reaction_play import _snapshot
from .sitting import HAND
from .workbench import ITEMS, POSITIONS


def _travel(stage):
    """Follow a material point in WORLD space, not the ankle in the camera."""
    contacts, errors, launch = {}, [], []
    for i in range(4*(COUNTS['walk']-1)+1):
        f = i/4
        g = _step(stage, cue('walk', f))
        assert any(leg.loaded for leg in g.step.legs.values())
        if 51 <= f <= 90:
            assert all(leg.loaded for leg in g.step.legs.values())
        if 90 <= f <= 105:
            launch.append(STRIDE*travel(f)-np.array([g.step.shift[1], g.step.legs[-1].ankle[1]]))
        for s, leg in g.step.legs.items():
            if not leg.loaded:
                contacts.pop(s, None)
                continue
            world = leg.ankle-[0., STRIDE*travel(f), 0.]
            if s in contacts:
                old, foot = contacts[s]
                # The authored gait changes fulcrum only on the flat.
                pivot = leg.foot.T @ (leg.anchor-leg.ankle)
                slip = np.linalg.norm((world-old+(leg.foot-foot)@pivot)[:2])
                assert slip < .001, (f, s, slip)
                errors.append(slip)
            contacts[s] = world, leg.foot
    assert np.diff(launch, axis=0).min() > -.001, '重新起步时骨盆或前脚倒退'
    print('120 Hz · max support slip mm', max(errors), 'launch mm', launch[-1]-launch[0], flush=True)


def _joints(g, values):
    for s, (upper, fore, palm) in g.arms.items():
        h, e, w = _rest(s)
        a, b = upper @ (e-h), fore @ (w-e)
        np.testing.assert_allclose(np.linalg.norm([a, b], axis=1),
                                   np.linalg.norm([e-h, w-e], axis=1), atol=.001, rtol=0)
        if g.sit:
            np.testing.assert_allclose(g.chest(h+a+b), g.frames[s][0], atol=.001, rtol=0)
        bend = np.degrees(np.arccos(_unit(b) @ _unit(palm @ HAND[s][:, 0])))
        assert bend < 50, (s, bend)
        values['wrist_deg'].append(bend)
        leg = g.step.legs[s]
        hip = g.hips @ [127*s, -13.8, 911] + g.step.shift
        np.testing.assert_allclose(leg.knee-hip, leg.thigh @ (leg.rest_knee-[127*s, -13.8, 911]),
                                   atol=.001, rtol=0)
        np.testing.assert_allclose(leg.ankle-leg.knee, leg.shin @ (leg.rest_ankle-leg.rest_knee),
                                   atol=.001, rtol=0)


class DeskFit:
    def __init__(self, study):
        self.take = take = study.desk
        stage, table = take.stage, take.table
        self.names = ('Desk', 'Chair', *ITEMS[study.item])
        self.props = {n: tree([o for o in table.groups[n].objects if not o.hide_render])
                      for n in self.names}
        self.sleeves = [stage.scene.objects['Stage | '+o.name] for o in stage.sleeves]
        self.locks = [stage.scene.objects['Stage | '+o.name] for o in stage.parts if 'motion_group' in o]
        self.locks.extend(o for o in take.actor if not o.name.startswith('Stage | '))
        self.fixed = None
        mesh, rest = stage.parts[stage.body]
        t = _faces(mesh)
        self.arms = t[(abs(rest[t, 0]) > 169).all(1)]
        self.wrists = t[(abs(rest[t, 0]) > 300).all(1)]

    def check(self, g, c, live, values):
        take = self.take
        stage, table = take.stage, take.table
        for name in self.names:
            assert not table.groups[name].hide_render
            np.testing.assert_allclose(table.root(name).matrix_world.translation[:],
                                       np.array(POSITIONS[name])*.001, atol=.000001, rtol=0)
        if self.fixed is None:
            self.fixed = {n: p for n, p in live.items() if n.startswith('Lune | ') or n in TIERS}
            self.props['lap'] = tree([stage.scene.objects['Stage | '+n] for n in TIERS])
            legs = tree([stage.scene.objects['Stage | '+n] for n in self.fixed if n not in TIERS])
            for n in self.names:
                if n != 'Chair':
                    assert not (legs.overlap(self.props[n]) or self.props['lap'].overlap(self.props[n])), n
        for name, p in self.fixed.items():
            assert np.max(np.abs(live[name]-p)) < .001, name
        q = live[stage.body.name]
        pads = {k: q[v] for k, v in take.rig.pads.items()}
        surfaces = dict(self.props)
        if c.action == 'TurnPage':
            _page(take, c.tick, pads, surfaces, values)
            if c.tick in (0, 120):
                for side in (-1, 1):
                    d = _gap(surfaces['Book'], pads[side, 'ring'])
                    assert 0 < d < 1
                    values['spread'].append(d)
        elif c.action == 'Type':
            surfaces['Keyboard'] = tree(table.groups['Keyboard'].objects)
            _keys(take, g, c.tick, pads, surfaces['Keyboard'], values)
        else:
            # This Review looks away on purpose. Test clearance rather than
            # the unmodified Review:38 assertion that she faces the monitor.
            for pad in pads.values():
                d = _gap(surfaces['Keyboard'], pad)
                assert d > 8, ('误触', d)
                values['off_keys'].append(d)
            if 34 <= c.tick <= 50:
                for s in (-1, 1):
                    d = _gap(surfaces['Desk'], pads[s, 'middle'])
                    assert 0 < d < 1, ('收手撑桌', s, d)
                    values['desk'].append(d)
        # Check the moving head, horns and swept locks against the actual
        # high-backed chair and work surfaces too, not just the forearms.
        hair = tree(self.locks)
        for name, other in surfaces.items():
            assert not hair.overlap(other), ('head/hair', name)
        surfaces['hair'] = hair
        wrists = bvh(q, self.wrists)
        assert not wrists.overlap(wrists), '手腕自交'
        for part, mesh in [('arms', bvh(q, self.arms)), ('sleeves', tree(self.sleeves))]:
            for name, other in surfaces.items():
                assert not mesh.overlap(other), (part, name)


def _source(study, c):
    """Unmodified activity at the matching phase, with the same reading gaze."""
    stage = study.stage
    assert not (c.yaw or c.roll or c.nod or c.ribs or c.lead or any(vars(c.face).values()))
    if study.desk:
        study.desk.pose(c.action, c.tick)
    else:
        stage.pose('Stride', 1, c.tick)
    pose(stage.scene)
    stage.face[DOWN] = float(c.gaze[1])
    stage.face.update_tag()
    expression(stage.scene, 0., c.gaze[0])
    return _snapshot(stage)


def _face_reference(stage):
    scene = stage.scene
    brush, cap = (scene.objects[k] for k in (QUILLS, CAP))
    native = _world(stage.face), _world(brush)
    fringe = [tree([o]) for o in scene.objects if o.type == 'MESH' and not o.hide_render
              and o.name.removeprefix('Stage | ').startswith(('MF | 02', 'MF | 03', 'MF | 04', 'MF | 05'))]
    assert fringe
    return native, list(cap[BORDER]), fringe


def check(study, *, proofs=None):
    clip, stage = study.clip, study.stage
    if not study.desk:
        _travel(stage)
    audit = DeskFit(study) if study.desk else Fit(stage)
    mesh, rest = stage.parts[stage.body]
    t = _faces(mesh)
    shoulder = t[((abs(rest[t, 0]) > 128) & (rest[t, 2] > 1185)).all(1)]
    cap, brush = (stage.scene.objects[k] for k in (CAP, QUILLS))
    links = ast.literal_eval(brush['Root map'])
    triangles = tris(stage.face)
    lo, hi = triangles.min(1), triangles.max(1)
    eyes = triangles[((lo >= 1053) & (hi < 1273)) | ((lo >= 3471) & (hi < 3761))]
    surface, lining, lashes = skin(stage.face), tris(cap), tris(brush)
    a, b = stage.seam.T
    assert len(a) == 38
    previous = None
    values = defaultdict(list)
    ids = KEYS[clip] if proofs else range(COUNTS[clip])
    for i in ids:
        c = cue(clip, i)
        if i % 10 == 0 or i in KEYS[clip]:
            print(f'{clip} {i:03d} · {c.action} {c.tick:.4f}', flush=True)
        ref = _source(study, c) if i in (0, COUNTS[clip]-1) else None
        g = study.set(c)
        if i in KEYS[clip]:
            pose(stage.scene, blink=c.face.blink)
            native, border, fringe = _face_reference(stage)
            g = study.set(c)
            fit(stage.scene, 'Pout', native, border, fringe)
        live = _snapshot(stage)
        p, q = live[stage.face.name], live[stage.body.name]
        inserts, tufts = bvh(p, eyes), bvh(live[QUILLS], lashes)
        assert not inserts.overlap(bvh(live[CAP], lining)), ('眼与睑缘', i, c)
        assert not inserts.overlap(bvh(p, surface)), ('眼与脸', i, c)
        assert not tufts.overlap(tufts), ('睫毛自交', i)
        exposed = bvh(q, shoulder)
        assert not exposed.overlap(exposed), ('肩部自交', i)
        _joints(g, values)
        seams = [np.linalg.norm(p[a]-q[b], axis=1).max(),
                 np.linalg.norm(p[list(cap[BORDER])]-live[CAP][RIM], axis=1).max(),
                 report(stage.scene, links),
                 np.linalg.norm(p[list(LIP_TOP)]-p[list(LIP_BOTTOM)], axis=1).max(),
                 np.linalg.norm(p[[619, 566]]-p[[2245, 2157]], axis=1).max()]
        assert max(seams) < .001, (i, seams)
        values['seam'].append(max(seams))
        if study.desk:
            audit.check(g, c, live, values)
        else:
            audit.check(g)
        if ref:
            error, name = max((np.abs(p-ref[k]).max(), k) for k, p in live.items())
            assert error < .001, (i, name, error)
            values['join'].append(error)
        if proofs:
            study.shoot(proofs, i, True)
        elif previous:
            step, name = max((np.linalg.norm(p-previous[k], axis=1).max(), k) for k, p in live.items())
            assert step < (65 if study.desk else 110), (i, name, step)
            values['step'].append(step)
        previous = live
    for name, series in values.items():
        print(clip, name, len(series), 'min/max', min(series), max(series), flush=True)
