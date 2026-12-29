"""Small, absolute head movements on the existing 4D travel/Front mark."""
from copy import copy
import json
from math import radians

import bpy
import numpy as np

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

# One fixed border including a denoising halo. The top is the original
# transparent canvas edge; the camera, exposure and sole mark never move.
BORDER = (80, 0, 272, 288)
SLOT = (112, 0, 208, 240)


def schedule():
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
    # The authored Happy controls assume sealed lids. Enter/leave via the
    # existing neutral blink instead of blending the smile onto open eyes.
    tracks['EyeSmile'] = [(0., -2*t, -2.5*t, 0., 0., 1., t) for t in (.25, .5, .75, 1.)]
    clips, params = {}, []
    for name, frames in tracks.items():
        clips[name] = list(range(len(params), len(params)+len(frames)))
        params.extend(frames)
    return clips, params


def sprites(model, out):
    stage = prepare(model)
    scene = stage.scene
    front = stage.pose()
    cam = scene.camera
    cam.location.z += (GROUND-537)*cam.data.ortho_scale/576
    bpy.context.view_layer.update()
    screen = atlas.projection(scene)
    fit = Fit(stage)
    # Neck, loose hair and rigid head group (including the horns). Keep
    # both ends of every displaced vertex inside the replacement region.
    moving = {o: part for o, part in stage.parts.items() if o == stage.body or 'motion_group' in o}
    live = [o for o in scene.objects if o.type == 'MESH' and not o.hide_render
            and not o.name.startswith('Stage | ')]

    def vertices():
        return np.vstack([*(_world(o) for o in live),
                          *(read_points(m.vertices)*1000 for m, _ in moving.values())])

    neutral = vertices()
    x, y, w, h = SLOT
    left, _, width, height = BORDER
    r = scene.render
    r.border_min_x, r.border_max_x = (left+.01)/432, (left+width+.01)/432
    r.border_min_y, r.border_max_y = (576-height+.01)/576, 1.

    def draw(i, args, control=False):
        yaw, pitch, roll, gaze, up, blink, smile = args
        g = copy(front)
        g.head = _yaw(radians(yaw)) @ front.head @ _pitch(radians(pitch)) @ _roll(radians(roll))
        stage._look(g)
        for key in (*STUDIES['Happy'].channels(), TINT):
            stage.face[key] = smile
        stage.face[UP] = up*(1-blink)
        stage.face.update_tag()
        expression(scene, blink, gaze)
        for ob, (mesh, p) in moving.items():
            _put(mesh, stage._warp(g, ob, p))
        a, b = stage.seam.T
        body = read_points(moving[stage.body][0].vertices)*1000
        np.testing.assert_allclose(_world(stage.face)[a], body[b], atol=.001, rtol=0)
        fit.check(g)
        posed = vertices()
        moved = np.linalg.norm(posed-neutral, axis=1) > .001
        points = screen(np.vstack((neutral[moved], posed[moved])))
        if np.any(points < [x+4, y+4]) or np.any(points > [x+w-4, y+h-4]):
            raise ValueError(f'头部动区超出余量：{i} {points.min(0)}..{points.max(0)}')

        path = out / f'{i}.png'
        r.use_border = r.use_crop_to_border = not control
        r.filepath = str(path)
        if bpy.ops.render.render(write_still=True) != {'FINISHED'}:
            raise RuntimeError(f'未完成局部渲染：{path}')
        alpha = atlas._alpha(path, (432, 576) if control else (width, height))
        if not np.any(alpha) or np.any(alpha[0]) or np.any(alpha[:, [0, -1]]):
            raise ValueError(f'头部为空或裁到边缘：{i}')
        if not control:
            alpha = np.pad(alpha, ((0, 0), (left, 432-left-width)))
        # Use the same safe, inset pick strips as the body. Leave the waist
        # and legs to the original Front frame, not this local crop.
        boxes = atlas.bands(alpha, range(40, h, 20))
        return dict(boxes=boxes, border=BORDER, crop=SLOT)

    return *schedule(), draw


def sample(out, clips, params, draw, control):
    """Independent full controls and matching slots, never a resumable pack."""
    out.mkdir(parents=True)
    samples = {}
    for name, frames in clips.items():
        i = frames[5] if name in ('TiltLeft', 'TiltRight', 'RaiseChin') else frames[-1]
        samples[name] = dict(index=i, **draw(i, params[i], control))
    (out / 'samples.json').write_text(json.dumps(samples), encoding='utf-8')
