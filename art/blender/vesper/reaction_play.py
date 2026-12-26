"""Play the drag study through the same fitted geometry and independent face."""
import ast
from dataclasses import replace
from math import pi

import bpy
from mathutils import Matrix
import numpy as np

from crescent.check import LIP_BOTTOM, LIP_TOP
from reed.atlas import _alpha
from reed.snapshot import report
from reed.stage import TIERS, _put, _world
from reed.surface import CAP, QUILLS, read_points
from .desktop import prepare
from .face_eyes import RIM
from .reaction_arms import check_arms
from .reaction_cues import (DOWN, DRAG_VIEW, DROP, KEYS, ROOT, SHOULDERS, SPAN, UP,
                            Face, frames, sequence)
from .reaction_face import BORDER, pose
from .suspended import AirFit, Suspended


def _set(stage, cue):
    g = Suspended(stage.soles, cue)
    stage._look(g)
    pose(stage.scene, **vars(cue.face))
    for ob, (mesh, p) in stage.parts.items():
        _put(mesh, g.warp(stage, ob, p))
    bpy.context.view_layer.update()
    return g


def _camera(scene, g, detail=False):
    cam = scene.camera
    yaw, roll = DRAG_VIEW, g.cue.roll
    view = Matrix.Rotation(yaw, 3, 'Z') @ Matrix.Rotation(pi/2, 3, 'X')
    view @= Matrix.Rotation(-roll, 3, 'Z')
    cam.rotation_euler = view.to_euler()
    # Both cameras share the exact shoulder pivot, not the image bounds.
    offset = 214 if detail else -DROP
    height = 615 if detail else SPAN
    cam.data.ortho_scale = height*.001
    cam.location = .001*np.array(SHOULDERS) + np.array(view) @ [0., .001*offset, 5.]
    bpy.context.view_layer.update()
    inv = np.array(cam.matrix_world.inverted())
    anchor = g.chest(np.array(SHOULDERS))
    at = inv[:2, :3] @ anchor + 1000*inv[:2, 3]
    np.testing.assert_allclose(at, [0., -offset], atol=.001, rtol=0)
    tail = g.trunk(np.array([ROOT]))[0]
    np.testing.assert_allclose(inv[:2, :3] @ (tail-anchor),
                               (ROOT[2]-SHOULDERS[2])*np.array([-np.sin(roll), np.cos(roll)]),
                               atol=.001, rtol=0)


def _measure(stage, g, fit):
    fit.check(g)
    joints = check_arms(stage, g)
    cap, tuft = (stage.scene.objects[n] for n in (CAP, QUILLS))
    p = _world(stage.face)
    a, b = stage.seam.T
    body = read_points(stage.parts[stage.body][0].vertices).astype(float)*1000
    neck = np.linalg.norm(p[a]-body[b], axis=1).max()
    edge = np.linalg.norm(p[list(cap[BORDER])]-_world(cap)[RIM], axis=1).max()
    roots = report(stage.scene, ast.literal_eval(tuft['Root map']))
    lips = np.linalg.norm(p[list(LIP_TOP)]-p[list(LIP_BOTTOM)], axis=1).max()
    corners = np.linalg.norm(p[[619, 566]]-p[[2245, 2157]], axis=1).max()
    assert len(a) == 38 and max(neck, edge, roots, lips, corners) < .001, (
        neck, edge, roots, lips, corners)
    return [neck, edge, roots, lips, corners], joints


def _snapshot(stage):
    data = {ob.name: read_points(mesh.vertices).astype(float)*1000
            for ob, (mesh, _) in stage.parts.items()}
    for ob in (stage.face, stage.scene.objects[CAP], stage.scene.objects[QUILLS]):
        data[ob.name] = _world(ob)
    return data


def _controls(i, cue):
    face = cue.face
    if face.squeeze:
        assert face.blink == 1 and not face.blank
    if face.blank and face.blink < 1:
        assert face.blank == 1 and not face.squeeze
    if i in (44, 226):
        assert cue.effort == 1 and face == Face(1, 1, 1)
    if 114 <= i <= 205 or 276 <= i <= UP:
        assert not cue.effort and face == Face(0, .5, 0, 1)


def _check_drag(stage, cues):
    def limbs(g):
        return [g.joints[s][2] for s in (1, -1)] + [g.step.legs[s].ankle for s in (1, -1)]

    poses = [Suspended(stage.soles, d) for d in cues]
    points = np.array([limbs(g) for g in poses])
    for a, b in ((34, 96), (217, 258)):
        z = points[a:b, :, 2]
        peaks = z.argmax(0)+a
        assert np.all(np.ptp(z, axis=0) > [235, 235, 65, 65])
        assert all(abs(i-j) > 1 for i, j in peaks.reshape(2, 2))
        print('Wrist / ankle strokes mm', np.ptp(z, axis=0), 'peaks', peaks)
    for a, b in ((111, 206), (273, UP+1)):
        for d in cues[a:b]:
            # With the identical input, advancing the struggle clock alone
            # must leave both pairs of extremities and the head at rest.
            assert d.air == 1 and d.effort == 0
            later = Suspended(stage.soles, replace(d, frame=d.frame+9))
            np.testing.assert_array_equal(limbs(later), points[d.frame])
            np.testing.assert_array_equal(later.head, poses[d.frame].head)
    assert not any(d.x or d.z or d.air for d in cues[:DOWN+1])
    assert cues[UP-1].x == cues[UP].x == 0 and cues[UP-1].z == cues[UP].z > 0
    assert all(d.z >= e.z for d, e in zip(cues[UP:], cues[UP+1:]))
    assert np.linalg.norm(np.diff(points[UP-1:UP+2], axis=0), axis=2).max() < 2
    # Compare at the actual hem and tips of a temple lock and long hair.
    tips = []
    for key in (TIERS[-1], 'SL', 'LO'):
        mesh, p = min((part for o, part in stage.parts.items()
                       if o.name == key or o.get('motion_group') == key),
                      key=lambda part: part[1][:, 2].min())
        j = p[:, 2].argmin()
        tips.append((mesh, j, p[j, 0]))
    for i in (126, 161, 205):
        _set(stage, cues[i])
        drift = [mesh.vertices[int(j)].co.x*1000-x for mesh, j, x in tips]
        lag = np.r_[points[i, :, 0]-points[205, :, 0], drift]
        print(f'Passive {i} · wrist/ankle/hem/side/back lag mm', lag)
        if i == 205:
            assert abs(lag).max() < 1.1
        else:
            assert np.all(lag*(cues[i].x-cues[i-1].x) < 0)


def _check(stage, clip, cues, fit):
    # Front already inclines the head by 4.6°. Resolve its floating-point
    # rim/root offsets too before comparing exact loop and recovery endpoints.
    pose(stage.scene)
    start = prev = _snapshot(stage)
    _check_drag(stage, cues)
    errors, elbows, wrists, steps = [], [], [], []
    for i, cue in enumerate(cues):
        _controls(i, cue)
        g = _set(stage, cue)
        _camera(stage.scene, g)
        readings, arms = _measure(stage, g, fit)
        errors.append(readings)
        elbows.extend(arms['elbow'])
        wrists.extend(arms['wrist'])
        live = _snapshot(stage)
        endpoint = i in (0, len(cues)-1)
        for name, q in live.items():
            if endpoint:
                np.testing.assert_array_equal(q, start[name], err_msg=f'{i}: {name}')
        step, part = max((np.linalg.norm(q-prev[name], axis=1).max(), name)
                         for name, q in live.items())
        assert step < 210, (i, part, step)
        steps.append(step)
        prev = live
        if not i % 15 or i in KEYS[clip]:
            print(f'{clip} {i:03d} · step {step:.2f} mm {part} · {arms}', flush=True)
    print(f'{clip} · {len(errors)} poses · peaks mm [neck rim roots lips corners]',
          np.max(errors, axis=0), 'step mm', max(steps), 'elbow °', (min(elbows), max(elbows)),
          'wrist °', (min(wrists), max(wrists)), flush=True)


def _shoot(scene, g, folder, i, proof):
    r = scene.render
    for detail in (False, True):
        _camera(scene, g, detail)
        if detail:
            w = h = 604 if proof else 800
        else:
            w, h = (648, 864) if proof else (792, 1056)
        r.resolution_x, r.resolution_y = w, h
        scene.cycles.samples = 8
        path = folder / f'{i:03d}{"-detail" if detail else ""}.png'
        r.filepath = str(path)
        if bpy.ops.render.render(write_still=True) != {'FINISHED'}:
            raise RuntimeError(f'渲染中断：{path}')
        alpha = _alpha(path, (w, h))
        assert alpha.max() == 1. and (detail or not (
            alpha[[0, -1]].any() or alpha[:, [0, -1]].any())), path
        if proof and path.stat().st_size >= 1024**2:
            raise ValueError(f'关键图过大：{path}')


def play(model, mode, clip, out):
    stage = prepare(model)
    stage.pose()
    cues = sequence(clip)
    fit = AirFit(stage)
    if mode == 'check':
        _check(stage, clip, cues, fit)
        return
    proof = mode == 'keys'
    ids = KEYS[clip] if proof else sorted(set(frames(clip)))
    for i in ids:
        _controls(i, cues[i])
        g = _set(stage, cues[i])
        _measure(stage, g, fit)
        print(f'{clip} · {i:03d}', flush=True)
        _shoot(stage.scene, g, out, i, proof)
