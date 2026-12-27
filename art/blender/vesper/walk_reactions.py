"""The approved shoulder glance, indexed by the actual brake and launch ticks."""
from dataclasses import replace
from math import atan2, cos, degrees, pi, radians, sin

import bpy
import numpy as np

from reed.gesture import Gesture, _roll
from reed.motion_check import Fit
from reed.stage import _put, _world
from reed.surface import CAP, read_points
from reed.validation import bvh, skin, tris
from .desktop import GROUND
from .disturbance import Study
from .disturbance_check import _travel
from .disturbance_cues import cue
from .refusal import refusal


def _track(arrived):
    # The transition to two loaded soles and back is sampled at 60 Hz.
    # Never hold a moving shoe for an extra tick to save a render.
    for tick in range(120 if arrived else 138):
        f = 36 + (tick//2 if arrived or 30 <= tick < 108 else tick/2)
        c = cue('walk', f)
        if arrived:
            # Both terminal plants join the very same side-on pose. Do not
            # take the diagonal step or lift again at the end of a route.
            c = replace(c, action='PlantLeft', tick=1., lead=0.)
        yield c


def _set(study, direction, c):
    if direction == 1:
        return study.set(c)

    # The study faced right. Reverse the glance, not the suit, hair part or
    # loaded leg. Get the directional chin lead from the real walking rig.
    stage = study.stage
    left, right = (Gesture(stage.soles, c.action, d, c.tick) for d in (-1, 1))
    turn = left.head @ right.head.T
    lead = degrees(atan2(turn[1, 0], turn[0, 0]))
    # The eyelid returns aren't symmetric. As her eyes lead the turn back,
    # arc over the inner corner (under 1 mm), then ease into the level gaze.
    x, y = c.gaze
    g = study.set(replace(c, yaw=lead-c.yaw, roll=-c.roll, ribs=-c.ribs,
                          gaze=(-x, y-3*max(x, 0.)**2)))
    g.step.yaw = left.step.yaw
    if c.ribs:
        # The bell sleeve nearest the flounce is now on the other arm.
        g.arms = left.arms
        carry = _roll(radians(-.26*c.ribs))
        g.arms[-1] = tuple(carry @ r for r in g.arms[-1])
        for ob in (stage.body, *stage.sleeves):
            mesh, p = stage.parts[ob]
            _put(mesh, stage._warp(g, ob, p))
    return g


def prepare(part, model, inputs):
    study = Study(model, inputs, part)
    stage = study.stage
    _travel(stage)
    fit = Fit(stage)
    tracks = {}
    for name in ('LookBack', 'Arrived'):
        poses = list(_track(name == 'Arrived'))
        shake = list(refusal(poses[58], -29, -2))
        for d in (-1, 1):
            tracks[f'{name}:{d}'] = [(d, c) for c in poses]
            tracks[f'{name}:{d}:Shake'] = [(d, c) for c in shake]

    cap = stage.scene.objects[CAP]
    faces = tris(stage.face)
    low, high = faces.min(1), faces.max(1)
    eyes = faces[((low >= 1053) & (high < 1273)) | ((low >= 3471) & (high < 3761))]
    surface, lining = skin(stage.face), tris(cap)
    a, b = stage.seam.T
    floor = min(sole[:, 2].min() for sole in stage.soles.values())*.001

    def evaluate(param):
        direction, c = param
        g = _set(study, direction, c)
        fit.check(g)
        face = _world(stage.face)
        body = read_points(stage.parts[stage.body][0].vertices).astype(float)*1000
        assert np.linalg.norm(face[a]-body[b], axis=1).max() < .001, c
        inserts = bvh(face, eyes)
        assert not inserts.overlap(bvh(face, surface)), ('眼与脸', c)
        assert not inserts.overlap(bvh(_world(cap), lining)), ('眼与睑缘', c)
        yaw = g.step.yaw
        cam = stage.scene.camera
        cam.rotation_euler = (pi/2, 0, -yaw)
        cam.location = (-5*sin(yaw), -5*cos(yaw), floor+(GROUND-288)*cam.data.ortho_scale/576)
        bpy.context.view_layer.update()
        return g, None, c.tick if c.action == 'Stride' else None

    return stage, tracks, evaluate
