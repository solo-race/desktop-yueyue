"""Absolute, seated 4D performances, on the same clock as the desk contact plates."""
import ast
from collections import defaultdict
from copy import copy
from dataclasses import dataclass, replace
from math import asin, atan2, degrees, radians

import numpy as np

from crescent.check import LIP_BOTTOM, LIP_TOP
from reed.gait import _pitch, _yaw
from reed.gesture import _roll
from reed.snapshot import report
from reed.surface import CAP, QUILLS, read_points
from reed.validation import bvh, expression, skin, tris
from . import sitting
from .disturbance import Study, _release
from .disturbance_check import DeskFit, _joints
from .disturbance_cues import Cue, _page, cue
from .face_eyes import RIM
from .face_forms import PRESS, TINT
from .faces import DOWN, STUDIES, UP
from .reaction_cues import Face, ease, window
from .reaction_face import ALIGN, BORDER, _align, pose
from .reaction_play import _snapshot
from .refusal import refusal


@dataclass(frozen=True)
class Shot:
    c: Cue
    start: int = 0       # which key just rebounded, or 38 for mid-Review
    smile: str = ''
    weight: float = 0.


def _smile(f):
    # This opportunity always starts twelve ticks into a line, after the
    # illustration. The printed line keeps moving under the softened gaze.
    w = window(0, 14, 28, 47, f)
    gaze = (.21-.46*(12+2*f)/116, .49+.05*w)
    c = Cue('TurnPage', 0, gaze, Face(blink=STUDIES['Calm'].blink*w),
            yaw=-5*window(8, 23, 31, 47, f), nod=-5.2*window(2, 18, 22, 44, f),
            roll=1.7*window(6, 20, 24, 42, f))
    return Shot(c, smile='Calm', weight=w)


def _nod(f):
    # The last ordinary Review, not the planted hands of the interruption.
    # Catch the display with the eyes first, check, dip once, then release.
    screen = window(0, 8, 32, 40, f)
    w = window(7, 17, 26, 39, f)
    gaze = (.06+.46*screen-.28*window(6, 13, 27, 33, f), .42-.34*screen)
    nod = -3.2*window(8, 16, 18, 24, f)+4.5*window(19, 25, 25, 33, f)
    return Shot(Cue('Review', 2*f, gaze, Face(), nod=nod), smile='Smug', weight=w)


def _bookmark(tick, side, yaw, pitch):
    for f in range(35, 97):
        c = cue('read', f)
        turn = window(40, 57, 78, 96, f)
        # Look towards the actual tap first. Both sides then settle into
        # the same challenge before any prolonged hollow-eyed refusal.
        lead = side*window(35, 41, 52, 65, f)
        target = (-.35+.17*turn+.10*lead, -.5+.35*turn)
        # Lift first: a horizontal sweep at eye level from the near
        # corner of the book would graze the return behind the left lid.
        x, _ = _page(tick, window(36, 40, 74, 81, f), target)
        _, y = _page(tick, window(35, 38, 74, 81, f), target)
        yield Shot(replace(c, tick=tick, gaze=(x, y),
                           yaw=c.yaw+(yaw+8*lead)*turn, nod=c.nod+pitch*turn))


def _reading(take):
    def heading(tick):
        g = take.pose('TurnPage', tick)
        x, y, z = g.ribs @ g.head @ [0, -1, 0]
        return np.array([degrees(atan2(x, -y)), degrees(asin(-z))])

    tracks = {'Smile': [_smile(f) for f in range(48)]}
    # Retain the selected 44-tick glance even when the chest is twisted
    # over the far page. Never substitute tick 44 for another hand pose.
    focus = heading(44)
    for tick in (0, 24, 44, 64, 84, 104):
        yaw, pitch = focus-heading(tick)
        for side in (-1, 1):
            name = f'Bookmark:{tick}:{side}'
            shots = tracks[name] = list(_bookmark(tick, side, yaw, pitch))
            hold = shots[33].c
            tracks[name+':Shake'] = [Shot(c) for c in refusal(hold, yaw-25, pitch-29)]
    return tracks


def _hands(start):
    for i in range(94):
        # Include the eye lead after *this* key has rebounded. Recover the
        # five frames from the off-key dwell, never the hand trajectories.
        f = 43+i
        f += 5*ease(99, 114, f)
        c = cue('type', f)
        tick = 0 if f < 48 else c.tick
        edge = min(tick, 84-tick)
        if start == 38 and not 16 <= tick <= 64:
            # Already studying the screen: don't look down at the keyboard
            # or bend over it again before raising both hands.
            u = window(43, 49, 91, 98, f)
            turn = window(48, 68, 95, 115, f)
            c = replace(c, gaze=(.52+(-.72+.035*turn)*u, .08-.2*u))
        origin = start if edge < (38 if start == 38 else 16) else 0
        yield Shot(replace(c, action='Review', tick=tick), start=origin)


def _working():
    tracks = {'Nod': [_nod(f) for f in range(42)]}
    for start in (0, 24, 48, 72, 38):
        name = f'HandsOff:{start}'
        shots = tracks[name] = list(_hands(start))
        hold = shots[40].c
        assert hold.tick == 38
        tracks[name+':Shake'] = [Shot(c) for c in refusal(hold, -48, -12)]
    return tracks


def work_holds(params):
    """Match the entire shot, not just the hands or the direction of gaze."""
    first, holds = {}, {}
    for i, shot in enumerate(params):
        c = shot.c
        if shot.smile or c.action != 'Review':
            continue
        if shot.start in (0, 38) and 38 <= c.tick <= 50:
            # Both Review and _release are stationary on this interval.
            key = replace(shot, c=replace(c, tick=38), start=0)
        elif shot.start == 38 and c.tick in (0, 80, 82):
            # _from_key keeps Review 38; neither wrist is displaced.
            key = replace(shot, c=replace(c, tick=0))
        else:
            continue
        source = first.setdefault(key, i)
        if source != i:
            holds[i] = source, 'pose'
    return holds


def _from_key(take, start, tick):
    # Review normally joins K -> F. Ease the other three hover poses into
    # that same arc using the real wrist targets and curled finger bones.
    if start == 38:
        return take.pose('Review', 38)
    old = take.pose('Type', start)
    if not tick:
        return old
    joints = {b: b.rotation_quaternion.copy() for side in take.rig.joints.values()
              for b, *_ in side}
    g = take.pose('Review', tick)
    t = ease(0, 16, min(tick, 84-tick))

    # AtDesk uses yaw then pitch. Keep both axes in double precision: a
    # float quaternion round-trip here can open the 0.001 mm neck seam.
    def angles(m):
        return np.array([atan2(m[1, 0], m[0, 0]), atan2(m[2, 1], m[2, 2])])

    def blend(a, b):
        turn, nod = (1-t)*angles(a)+t*angles(b)
        return _yaw(turn) @ _pitch(nod)

    g.ribs, g.head = blend(old.ribs, g.ribs), blend(old.head, g.head)
    for bone, rot in joints.items():
        bone.rotation_quaternion = rot.slerp(bone.rotation_quaternion, t)
    for s, (wrist, axes) in old.frames.items():
        end, frame = g.frames[s]
        basis = (1-t)*axes+t*frame
        g.place(s, wrist+t*(end-wrist), basis[:, 0], basis[:, 1])
    return g


def _set(study, shot, source):
    c = shot.c
    if source is None and not shot.start:
        return study.set(c)
    take, stage = study.desk, study.stage
    if source is None:
        g = _from_key(take, shot.start, c.tick)
        _release(g, c.tick)
    else:
        g = copy(source)
    g.head = _yaw(radians(c.yaw)) @ g.head @ _pitch(radians(c.nod)) @ _roll(radians(c.roll))
    sitting.apply(stage, g)
    pose(stage.scene, **vars(c.face))
    head = stage.face
    if shot.smile:
        # Blend the chosen closed-mouth controls only; no Happy / Surprise.
        for key in (*STUDIES[shot.smile].channels(), TINT):
            head[key] = shot.weight
        head[PRESS] = shot.weight if shot.smile == 'Smug' else 0.
        for name in (CAP, QUILLS):
            stage.scene.objects[name].data.shape_keys.key_blocks[ALIGN].value = 0.
    x, y = c.gaze
    head[UP], head[DOWN] = max(0., -y)*(1-c.face.blink), max(0., y)*(1-c.face.blink)
    head.update_tag()
    expression(stage.scene, c.face.blink, x)
    if shot.smile:
        _align(stage.scene)
    return g


def prepare(part, model, inputs):
    study = Study(model, inputs, {'read': 'read', 'work': 'type'}[part])
    take, stage = study.desk, study.stage
    fit = DeskFit(study)
    tracks = _reading(take) if part == 'read' else _working()
    cap, brush = (stage.scene.objects[k] for k in (CAP, QUILLS))
    links = ast.literal_eval(brush['Root map'])
    t = tris(stage.face)
    lo, hi = t.min(1), t.max(1)
    eyes = t[((lo >= 1053) & (hi < 1273)) | ((lo >= 3471) & (hi < 3761))]
    surface, lining = skin(stage.face), tris(cap)
    fingers = np.concatenate(list(take.rig.pads.values()))
    body = stage.parts[stage.body][0]
    held = None

    def evaluate(shot, *, book_plate=False):
        nonlocal held
        c = shot.c
        take.table.show(study.item, chair=True)
        # The book can stay pinched at one tick for hundreds of samples.
        # Reuse its unturned source, never the previous head transform.
        # Check all ten pads against the actual plate pose even on a seek.
        if part == 'read' or shot.smile:
            if held is None or held[0] != c.tick:
                original = take.pose(c.action, c.tick)
                held = c.tick, original, read_points(body.vertices)[fingers]*1000
        else:
            held = None
        g = _set(study, shot, held[1] if held else None)
        live = _snapshot(stage)
        if held:
            assert np.linalg.norm(live[stage.body.name][fingers]-held[2], axis=1).max() < .001
        p = live[stage.face.name]
        inserts = bvh(p, eyes)
        assert not inserts.overlap(bvh(p, surface)), ('眼与脸', shot)
        assert not inserts.overlap(bvh(live[CAP], lining)), ('眼与睑缘', shot)
        assert np.linalg.norm(p[list(cap[BORDER])]-live[CAP][RIM], axis=1).max() < .001
        assert report(stage.scene, links) < .001
        assert np.linalg.norm(p[list(LIP_TOP)]-p[list(LIP_BOTTOM)], axis=1).max() < .001
        values = defaultdict(list)
        _joints(g, values)
        # Ordinary Review uses the full Type clock, including its monitor
        # check. Only the separate withdrawal tests both pads on the desk.
        if shot.smile == 'Smug':
            fit.check(g, replace(c, action='Type', tick=288+c.tick), live, values)
            expression(stage.scene, c.face.blink, c.gaze[0])
        else:
            fit.check(g, c, live, values)
        take.table.show(None)
        plate = (part == 'work' and not shot.smile) or (part == 'read' and book_plate)
        return g, take if plate else None, None

    return stage, tracks, evaluate
