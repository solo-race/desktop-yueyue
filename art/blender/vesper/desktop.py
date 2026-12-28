"""Transparent desktop sprites at the existing gait's physical scale."""
from contextlib import contextmanager
from hashlib import sha256
import json
from math import cos, pi, radians, sin
import shutil

import bpy
import numpy as np

from build import PINS
from lune.recipe.form import ease
from reed import atlas, opened
from reed.gait import Leg, _pitch
from reed.motion_check import Fit, check_joins
from reed.stage import TREAD, _put, _world
from reed.surface import read_points
from reed.validation import expression
from .fitting import stage_for
from .point import Point
from .sitting import Seated


# The horns extend above the original hair silhouette. Move the floor, not
# the scale: the projected distance of a loaded shoe is part of the protocol.
GROUND = 562


@contextmanager
def sit_reference(stage):
    """Compare to the pre-profile Sit keys only. Render the selected profile."""
    from .profile import DEPTH, TONE

    head = stage.face
    if DEPTH not in head:
        yield
        return
    assert head[DEPTH] == head[TONE] == 1.
    try:
        head[DEPTH] = head[TONE] = 0.
        head.update_tag()
        bpy.context.view_layer.update()
        yield
    finally:
        head[DEPTH] = head[TONE] = 1.
        head.update_tag()
        bpy.context.view_layer.update()


def prepare(model):
    scene = opened(model)
    scene.camera = scene.objects['Study · fixed orthographic']
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = 432, 576, 100
    r.film_transparent = r.use_persistent_data = True
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGBA'
    r.image_settings.color_depth = '8'
    scene.cycles.samples = 16
    return stage_for(scene)


def travel(inputs, out):
    stage = prepare(inputs['vesper-yueyue'])
    check_joins(stage)
    fit = Fit(stage)

    def draw(index, args):
        g = stage.pose(*args)
        fit.check(g)
        cam = stage.scene.camera
        cam.location.z += (GROUND-537)*cam.data.ortho_scale/576
        bpy.context.view_layer.update()
        return atlas.capture(stage, g, out, index, walking=True)

    return *atlas.schedule(front_steps=0), draw


# Three-quarter view keeps the near hand, seat edge and rear leg distinct.
# Pivot between the planted shoes and the chair, not on the moving pelvis.
YAW, SLOPE, PIVOT_Y = radians(-30), radians(4), -248
ALIGN = 12


def rest_camera(stage, t=1.):
    cam = stage.scene.camera
    cam.rotation_euler = (pi/2-SLOPE*t, 0, YAW*t)
    basis = np.asarray(cam.rotation_euler.to_matrix())
    x = PIVOT_Y*t*basis[1, 0]
    floor = min((read_points(mesh.vertices) @ basis[:, 1]).min()
                for ob, (mesh, _) in stage.parts.items() if ob.name.startswith(TREAD))
    cam.location = basis @ [x*.001, floor+(GROUND-288)*cam.data.ortho_scale/576, 5]
    bpy.context.view_layer.update()


def gesture(inputs, out):
    stage = prepare(inputs['vesper-yueyue'])
    hand = Point(stage)
    rest_camera(stage)
    screen = atlas.projection(stage.scene)

    def draw(index, frame, hold=None):
        tip = screen(hand.pose(frame))
        pose = atlas.capture(stage, hand.g, out, index, walking=False, hold=hold)
        return dict(pose, tip=tip.round(3).tolist())

    # 30 fps: hold the tap for two frames, ease back through the same
    # pose. Both neutral endpoints come from the first frame of Sit.
    frames = [*range(1, 20), *range(22, 32)]
    clips = dict(Summon=[*range(19), 18, 17, *range(19, 29)])
    return clips, frames, draw


def _scene(path, name):
    with bpy.data.libraries.load(str(path), link=False) as (_, assets):
        assets.scenes = ['Vesper | '+name]
    return assets.scenes[0]


def _chair(stage, source, out):
    scene = _scene(source, 'Chair')
    # Blender adds a numeric suffix when appending another studio.
    ground, = (ob for ob in scene.objects if ob.name.partition('.')[0] == 'Ground')
    ground.hide_render = True
    scene.camera.data = stage.scene.camera.data
    scene.camera.matrix_world = stage.scene.camera.matrix_world
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = 432, 576, 100
    r.film_transparent = True
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGBA'
    r.image_settings.color_depth = '8'
    path = out / 'chair.png'
    r.filepath = str(path)
    if bpy.ops.render.render(scene=scene.name, write_still=True) != {'FINISHED'}:
        raise RuntimeError('椅子未完成渲染')
    return _chair_record(stage, path)


def _chair_record(stage, path):
    alpha = atlas._alpha(path, (432, 576))
    if np.any(alpha[[0, -1]]) or np.any(alpha[:, [0, -1]]) or not np.any(alpha):
        raise ValueError('椅子为空或超出画布')
    screen = atlas.projection(stage.scene)

    def xy(points):
        return screen(np.array(points)).round(3).tolist()

    # Corresponding feet and rails: front pair, then rear pair. The spires
    # and the jewel follow the rake of the carved back (furniture._back).
    return dict(sha256=sha256(path.read_bytes()).hexdigest(),
                legs=xy([(x, y, 0) for y in (-293, 316) for x in (-307, 307)]),
                seat=xy([(x, y, 360) for y in (-277, 262) for x in (-287, 287)]),
                back=xy([(x, 359+(1261-360)*.13, 1261) for x in (-305, 305)]),
                crown=xy([0, 359+(1409-360)*.13-24, 1409]))


def _reuse_sit(folder, stage, inputs, clips):
    # Only the selected absolute keys are independent of the arm recipe.
    # Their indices stay fixed, so verify the original seals without rebasing.
    data = json.loads((folder / 'motion.json').read_bytes())
    if (data['sources'] != {key: PINS[key] for key in inputs}
            or data['clips']['Sit'][6:] != clips['Sit'][6:]
            or data['chair'] != _chair_record(stage, folder / 'chair.png')):
        raise ValueError('顺裙基准、帧序或椅子投影不符')
    records = (folder / 'progress.jsonl').read_bytes().splitlines()[1:]
    if len(records) != len(data['poses']):
        raise ValueError('顺裙导出记录不完整')
    keys = {}
    for i in clips['Sit'][6:79]:
        pose, seal = json.loads(records[i])
        if pose != data['poses'][i] or seal != atlas._seal(folder, i, pose):
            raise ValueError(f'顺裙复用姿态校验失败：{i}')
        keys[i] = pose, seal
    return data['chair'], keys


def _key(mesh, i):
    # The selected Sit meshes are in world space, with absolute keys every
    # frame from Reach through Rest. Stationary shoe hardware has no keys.
    keys = mesh.shape_keys
    return read_points(keys.key_blocks[i].data if keys else mesh.vertices)


def _align(stage, front, start, frame):
    # Step to the mark one shoe at a time. Keep one material point of the
    # planted shoe locked in projection, even as the camera turns.
    u = frame/ALIGN
    t = ease(0, 1, u)
    lift = sin(2*pi*u)**2
    sway = np.array([(-22 if u < .5 else 22)*lift, 0, -9*lift])
    g = Seated(stage.soles, 'rest', 0.)
    g.step.shift = g.step.shift*t+sway
    g.head = _pitch(radians(-4.6+.6*t))
    stage._look(g)
    right = np.array([cos(YAW*t), sin(YAW*t), 0])
    legs = {}
    for side, sole in stage.soles.items():
        pivot = sole[sole[:, 2].argmin()]
        end = g.step.legs[side].apply(pivot[None, :])[0]
        target = pivot+t*(end-pivot)
        dest = end[0]*cos(YAW)+(end[1]-PIVOT_Y)*sin(YAW)
        carry = ease(0, 1, 2*u-(side < 0))
        x = pivot[0]+carry*(dest-pivot[0])
        target += (x-(target @ right-PIVOT_Y*t*right[1]))*right
        height = (36*lift if 0 < carry < 1 else 0)-t*pivot[2]
        legs[side] = Leg(g.step, side, sole, pivot, target, height, radians(side*8*t), 0.)
    for ob, (mesh, p) in stage.parts.items():
        a, b = front[ob.name], start[ob.name]
        q = a+t*(b-a)+sway
        if ob.name.startswith('Lune | '):
            q = legs[1 if ob.name.endswith('.L') else -1].apply(p)
        elif ob == stage.body:
            for side, leg in legs.items():
                i = (side*p[:, 0] > 0) & (abs(p[:, 0]) < 170) & (p[:, 2] < 908)
                # Add only the difference from a straight tween, leaving the
                # two fitted skin endpoints (including the stocking seam) intact.
                rest = g.step.legs[side].apply(p[i])
                delta = leg.apply(p[i])-(p[i]+t*(rest-p[i])+sway)
                q[i] += ease(908, 808, p[i, 2:3])*delta
        _put(mesh, q)
    g.step.legs = legs
    rest_camera(stage, t)
    return g


def rest(inputs, out, reuse_sit=None):
    stage = prepare(inputs['vesper-yueyue'])
    stage.pose()
    sit = _scene(inputs['vesper-sit'], 'Sit')
    if (sit.frame_start, sit.frame_end, sit.render.fps) != (1, 90, 24):
        raise ValueError('落座动画时序不符')
    baked = {o.name.removeprefix('Y / '): o.data for o in sit.objects
             if o.type == 'MESH' and o.name.startswith('Y / ')}
    live = {o.name: o for o in stage.scene.objects
            if o.type == 'MESH' and not o.hide_render and not o.name.startswith('Stage | ')}

    def snapshot():
        return {o.name: read_points(mesh.vertices).astype(float)*1000
                for o, (mesh, _) in stage.parts.items()}

    front = snapshot()
    if baked.keys() != front.keys() | live.keys():
        raise ValueError('落座网格与人物不对应')
    hand = Point(stage)
    hand.pose(0)
    start = snapshot()
    hand.pose(0, reach=7)
    for name, q in snapshot().items():
        np.testing.assert_allclose(q, _key(baked[name], 0)*1000, rtol=0, atol=.001, err_msg=name)

    def pose(i):
        # Copy the selected keys, never re-solve or re-bake the skirt sweep.
        # Retain only the live head group for independent gaze/blink patches;
        # compare its evaluated geometry with the take before changing the eyes.
        phase = i/72
        g = Seated(stage.soles, 'rest', phase)
        stage._look(g)
        expression(stage.scene, ease(.665, .715, phase)*ease(.78, .725, phase))
        with sit_reference(stage):
            for name, ob in live.items():
                np.testing.assert_allclose(_world(ob), _key(baked[name], i)*1000,
                                           rtol=0, atol=.001, err_msg=f'{name} @ {i+7}')
        for ob, (mesh, _) in stage.parts.items():
            mesh.vertices.foreach_set('co', _key(baked[ob.name], i).ravel())
            mesh.update()
        rest_camera(stage)
        return g

    def layers():
        if reuse_sit:
            path = out / 'chair.png'
            shutil.copyfile(reuse_sit / 'chair.png', path)
            if sha256(path.read_bytes()).hexdigest() != chair['sha256']:
                raise ValueError('复用椅子已变更')
            return {'chair': chair}
        pose(0)
        return {'chair': _chair(stage, inputs['vesper-chair'], out)}

    def draw(index, frame, hold=None):
        if reuse_sit and index in keys:
            pose_data, seal = keys[index]
            for name in atlas._names(index):
                shutil.copyfile(reuse_sit / name, out / name)
            if atlas._seal(out, index, pose_data) != seal:
                raise ValueError(f'复用顺裙图已变更：{index}')
            return pose_data
        if index < ALIGN-1:
            g = _align(stage, front, start, frame)
        elif frame < 7:
            g = pose(0)
            hand.pose(0, reach=frame)
        else:
            g = pose(frame-7)
        return atlas.capture(stage, g, out, index, walking=False, hold=hold)

    # Keep the indices (and seals) of the selected 73 keys. Use only the
    # six frames before Reach to move from the relaxed mark to the skirt.
    frames = [*range(1, ALIGN), *range(7, 80)]
    bridge = list(range(len(frames), len(frames)+6))
    clips = dict(Align=list(range(ALIGN-1)),
                 Sit=bridge+[ALIGN-1+min(79, f)-7 for f in range(7, 91)])
    if reuse_sit:
        rest_camera(stage)
        chair, keys = _reuse_sit(reuse_sit, stage, inputs, clips)
    return clips, [*frames, *range(1, 7)], draw, layers
