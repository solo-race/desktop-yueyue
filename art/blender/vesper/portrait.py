"""Local gestures on the existing 4D travel marks. Never move the camera or feet."""
from copy import copy
import json
from math import radians
import shutil

import bpy
import numpy as np

from build import PINS
from crescent.check import LIP_BOTTOM, LIP_TOP
from reed import atlas
from reed.gait import _pitch, _yaw
from reed.gesture import _roll
from reed.motion_check import Fit
from reed.stage import _put, _world
from reed.surface import read_points
from reed.validation import expression
from .desktop import GROUND, prepare
from .face_forms import TINT
from .faces import STUDIES, UP
from .study import Rig
from .wave import LIFT, SWEEP, Wave

# The outer rectangle includes a denoising halo. The slot keeps whole
# 20px picking bands, including the space vacated by the dropped sleeve.
HEAD = (80, 0, 272, 288), (112, 0, 208, 240)
# The side-on hair casts light on the sleeve one band below the Front slot.
GLANCE = HEAD[0], (112, 0, 208, 260)
ARM = (80, 80, 352, 336), (128, 120, 256, 240)


def schedule(travel):
    # The gaze leads on the ordinary eye patch. As the head catches up,
    # bring the pupil back from the corner. At rest retain two blink keys.
    tracks = {}
    for side, name in ((-1, 'TiltLeft'), (1, 'TiltRight'), (0, 'RaiseChin')):
        frames = tracks[name] = []
        for n in range(1, 9):
            t = min(6, n)/6
            blink = {7: .55, 8: 1.}.get(n, 0.)
            frames.append((10*side*t, (-2 if side else -7)*t, (4*side if side else 1.5)*t,
                           side*(1-.3*t), (0 if side else .8)*t, blink, 0.))
    tracks['Bow'] = [(0., 10*i/8, 0., 0., 0., blink, 0.)
                     for i, blink in enumerate((0., 0., 0., .1, .25, .55, .85, 1.), 1)]
    # The Calm mouth curls the joined lips, unlike Happy's open vowel.
    # A blink at the held pose must leave both corners where they are.
    tracks['SoftSmile'] = []
    for n in range(1, 11):
        t = min(n, 8)/8
        blink = {9: .55, 10: 1.}.get(n, STUDIES['Calm'].blink*t)
        tracks['SoftSmile'].append((1.5*t, -2*t, -3*t, -.08*t, .12*t, blink, t))
    tracks['Wave'] = range(1, LIFT+SWEEP+1)
    clips, params = {}, []
    for name, frames in tracks.items():
        clips[name] = list(range(len(params), len(params)+len(frames)))
        params.extend((0, f) for f in frames)

    # Exactly the same side-on marks as travel, including sub-ticks on
    # entry/exit. Only the neck turns; do not borrow LookBack's braking feet.
    for side in (-1, 1):
        step = travel[str(side)]
        marks = {i for clip in ('Lift', 'Stride', 'PlantLeft', 'PlantRight') for i in step[clip]}
        for mark in sorted(marks):
            clips[f'Glance:{mark}'] = list(range(len(params), len(params)+5))
            for n in range(1, 6):
                t = n/5
                params.append((mark, (-side*24*t, -2.5*t, -side*1.2*t,
                                      -side*(1-.24*t), .25*t, .015*t, 0.)))
    return clips, params


def _reuse_front(folder, clips):
    """Only the unchanged four Front tracks. Never inherit a smile by index."""
    data = json.loads((folder / 'motion.json').read_bytes())
    records = (folder / 'progress.jsonl').read_bytes().splitlines()[1:]
    if data['sources'] != {'vesper-4d': PINS['vesper-4d']} or len(records) != len(data['poses']):
        raise ValueError('正面动作基准不符或导出记录不完整')
    keys = {}
    for name in ('TiltLeft', 'TiltRight', 'RaiseChin', 'Bow'):
        if data['clips'][name] != clips[name]:
            raise ValueError(f'正面片段帧序不符：{name}')
        for i in clips[name]:
            pose, seal = json.loads(records[i])
            if (pose != data['poses'][i] or set(pose) != {'boxes', 'crop', 'border'}
                    or (tuple(pose['border']), tuple(pose['crop'])) != HEAD
                    or seal != atlas._seal(folder, i, pose)):
                raise ValueError(f'正面姿态校验失败：{i}')
            keys[i] = pose, seal
    return keys


def sprites(model, out, reuse_front=None):
    travel, steps = atlas.schedule(front_steps=0)
    clips, params = schedule(travel)
    keys = _reuse_front(reuse_front, clips) if reuse_front else {}
    stage = prepare(model)
    scene = stage.scene
    rig = Rig(stage)
    cam = scene.camera
    fit = Fit(stage)
    # Neck, loose hair and rigid head group (including the horns). Keep
    # both ends of every displaced vertex inside the replacement region.
    moving = {o: part for o, part in stage.parts.items()
              if o == stage.body or 'motion_group' in o or stage.sleeves.get(o) == 1}
    live = [o for o in scene.objects if o.type == 'MESH' and not o.hide_render
            and not o.name.startswith('Stage | ')]

    def vertices():
        return np.vstack([*(_world(o) for o in live),
                          *(read_points(m.vertices)*1000 for m, _ in moving.values())])

    r = scene.render
    current = base = neutral = screen = None

    def expression_at(blink=0., gaze=0., up=0., smile=0.):
        for key in (*STUDIES['Calm'].channels(), TINT):
            stage.face[key] = smile
        stage.face[UP] = up*(1-blink)
        stage.face.update_tag()
        expression(scene, blink, gaze)

    def draw(i, param, control=False):
        nonlocal current, base, neutral, screen
        if i in keys:
            pose, seal = keys[i]
            shutil.copyfile(reuse_front / f'{i}.png', out / f'{i}.png')
            if atlas._seal(out, i, pose) != seal:
                raise ValueError(f'复用正面图已变更：{i}')
            return pose
        mark, args = param
        rig.reset()
        if current != mark:
            # Save the exact neutral geometry and projection for the five
            # rotations on this step, not the previous rotated frame.
            expression_at()
            base = stage.pose(*steps[mark])
            cam.location.z += (GROUND-537)*cam.data.ortho_scale/576
            bpy.context.view_layer.update()
            screen, neutral, current = atlas.projection(scene), vertices(), mark
        if isinstance(args, int):
            border, slot = ARM
            g = Wave(rig, args)
            gaze = up = blink = smile = 0.
        else:
            border, slot = GLANCE if mark else HEAD
            yaw, pitch, roll, gaze, up, blink, smile = args
            g = copy(base)
            g.head = _yaw(radians(yaw)) @ base.head @ _pitch(radians(pitch)) @ _roll(radians(roll))
        stage._look(g)
        expression_at(blink, gaze, up, smile)
        for ob, (mesh, p) in moving.items():
            _put(mesh, stage._warp(g, ob, p))
        a, b = stage.seam.T
        body = read_points(moving[stage.body][0].vertices)*1000
        face = _world(stage.face)
        np.testing.assert_allclose(face[a], body[b], atol=.001, rtol=0)
        np.testing.assert_allclose(face[list(LIP_TOP)], face[list(LIP_BOTTOM)], atol=.001, rtol=0)
        fit.check(g)
        if isinstance(g, Wave):
            g.check(rig, screen, body)
        posed = vertices()
        moved = np.linalg.norm(posed-neutral, axis=1) > .001
        points = screen(np.vstack((neutral[moved], posed[moved])))
        x, y, w, h = slot
        if np.any(points < [x+4, y+4]) or np.any(points > [x+w-4, y+h-4]):
            raise ValueError(f'动作超出局部余量：{i} {points.min(0)}..{points.max(0)}')

        path = out / f'{i}.png'
        left, top, width, height = border
        r.border_min_x, r.border_max_x = (left+.01)/432, (left+width+.01)/432
        r.border_min_y = (576-top-height+.01)/576
        r.border_max_y = (576-top+.01)/576
        r.use_border = r.use_crop_to_border = not control
        r.filepath = str(path)
        if bpy.ops.render.render(write_still=True) != {'FINISHED'}:
            raise RuntimeError(f'未完成局部渲染：{path}')
        alpha = atlas._alpha(path, (432, 576) if control else (width, height))
        if not np.any(alpha) or (not top and np.any(alpha[0])) or np.any(alpha[:, [0, -1]]):
            raise ValueError(f'局部片为空或裁到边缘：{i}')
        if not control:
            alpha = np.pad(alpha, ((top, 0), (left, 432-left-width)))
        boxes = atlas.bands(alpha, range(max(40, y), y+h, 20))
        return dict(boxes=boxes, border=border, crop=slot)

    return clips, params, draw


def sample(out, clips, params, draw, control):
    """Independent full controls and matching slots, never a resumable pack."""
    out.mkdir(parents=True)
    samples = {}
    for name, frames in clips.items():
        if name.startswith('Glance:'):
            # Two opposite passing steps, plus lift and terminal plant.
            if params[frames[0]][0] in (46, 81, 310, 413):
                i = frames[-1]
                samples[name] = dict(index=i, **draw(i, params[i], control))
        elif name == 'Wave':
            for frame in (LIFT//2, LIFT, LIFT+SWEEP):
                i = frames[frame-1]
                samples[f'Wave:{frame}'] = dict(index=i, **draw(i, params[i], control))
        elif name == 'SoftSmile':
            for frame in (8, 10):
                i = frames[frame-1]
                samples[f'SoftSmile:{frame}'] = dict(index=i, **draw(i, params[i], control))
    (out / 'samples.json').write_text(json.dumps(samples), encoding='utf-8')
