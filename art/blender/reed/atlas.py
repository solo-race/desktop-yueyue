"""Bake complete poses and independent eye patches in a single camera frame."""
import hashlib
import json
from pathlib import Path
import shutil

import bpy
import numpy as np

from .motion_check import Fit, check_joins
from .stage import _world
from .validation import expression

EYES = {'half': (.55, 0), 'blink': (1, 0), 'left': (0, -1), 'right': (0, 1)}


def schedule(front_steps=32):
    """Shared endpoints use the very same pixels, including both passing feet."""
    poses = [('Front', 0, 0., 0.)]
    poses.extend(('Front', 0, 0., i/front_steps) for i in range(1, front_steps+1))
    # Units of 1/24 of a cruise tick. A 12-tick linear acceleration integrates
    # to i²/24 ticks; brake towards either passing foot on the same curve.
    cycle = 72 * 24
    ticks = list(range(0, cycle, 24))
    for i in range(1, 12):
        ticks.extend((i*i, cycle//2 - i*i, cycle - i*i))
    ticks.sort()
    clips = {'Front': list(range(len(poses))), 'StrideTicks': ticks}
    for sign in (-1, 1):
        def sample(clip, ticks, end=False):
            first = len(poses)
            poses.extend((clip, sign, i/ticks, 0.) for i in range(1, ticks+int(end)))
            return list(range(first, len(poses)))

        turn = [0, *sample('TurnOut', 40, True)]
        side = turn[-1]
        lift = [side, *sample('Lift', 12)]
        first = len(poses)
        poses.extend(('Stride', sign, tick/cycle, 0.) for tick in ticks)
        stride = list(range(first, len(poses)))
        clips[str(sign)] = {
            'TurnOut': turn, 'Lift': [*lift, stride[0]], 'Stride': stride,
            'PlantLeft': [stride[0], *sample('PlantLeft', 18), side],
            'PlantRight': [stride[ticks.index(cycle//2)], *sample('PlantRight', 18), side],
            'TurnIn': [side, *sample('TurnIn', 40), 0],
        }
    return clips, poses


def _alpha(path, size):
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        if tuple(image.size) != size or image.channels != 4:
            raise ValueError(f'渲染尺寸或通道不符：{path}')
        raw = np.empty(size[0]*size[1]*4, 'f')
        image.pixels.foreach_get(raw)
        return raw.reshape(size[1], size[0], 4)[::-1, :, 3].copy()
    finally:
        bpy.data.images.remove(image)


def bands(alpha, rows):
    # Opaque even with closed eyes. Leave room for filtering and keep holes
    # between the two moving legs instead of claiming the whole rectangle.
    opaque = alpha >= .985
    boxes = []
    for top in rows:
        solid = opaque[top-4:top+24].all(axis=0)
        runs = np.flatnonzero(np.diff(np.r_[False, solid, False])).reshape(-1, 2)
        for x, end in runs.tolist():
            if end-x >= 17 and x < 300 and end > 132:
                boxes.append([x+4, top, end-x-8, 20])
    return boxes


def _boxes(alpha, waist_x):
    boxes = bands(alpha, range(40, 520, 20))
    if not any(x <= waist_x < x+w and y == 280 for x, y, w, _ in boxes):
        raise ValueError('腰部不透明命中断开')
    return boxes


def _draw(scene, path, blink=0, gaze=0, crop=False):
    expression(scene, blink, gaze)
    scene.render.use_border = scene.render.use_crop_to_border = crop
    scene.render.filepath = str(path)
    if bpy.ops.render.render(write_still=True) != {'FINISHED'}:
        raise RuntimeError(f'未完成渲染：{path}')
    return _alpha(path, (128, 80) if crop else (432, 576))


def projection(scene):
    m = np.asarray(scene.camera.matrix_world.inverted())

    def screen(p):
        return (p @ m[:2, :3].T + 1000*m[:2, 3])*[576/2120, -576/2120] + [216, 288]
    return screen


def capture(stage, g, out, index, *, walking, waist_x=216, hold=None):
    scene = stage.scene
    screen = projection(scene)
    path = out / f'{index}.png'
    if hold == 'pose':
        expression(scene)
        body = _alpha(path, (432, 576))
    else:
        body = _draw(scene, path)
    if np.any(body[[0, -1]]) or np.any(body[:, [0, -1]]):
        raise ValueError(f'身体超出画布：{index}')
    base = _world(stage.face)
    expression(scene, 1)
    closed = _world(stage.face)
    moved = np.linalg.norm(closed-base, axis=1) > .01
    eyes = screen(np.vstack([base[moved], closed[moved]]))
    center = np.rint((eyes.max(0)+eyes.min(0))/2).astype(int)
    if np.any(np.abs(eyes-center) > [56, 32]):
        raise ValueError(f'眼部裁片不足：{index}')
    x, y = (center-[64, 40]).tolist()
    # Blender floors both limits after conversion to single precision.
    r = scene.render
    r.border_min_x, r.border_max_x = (x+.01)/432, (x+128+.01)/432
    r.border_min_y, r.border_max_y = (576-y-80+.01)/576, (576-y+.01)/576
    patch = body[y:y+80, x:x+128]
    for face, values in EYES.items():
        path = out / f'{index}-{face}.png'
        alpha = _alpha(path, (128, 80)) if hold else _draw(scene, path, *values, crop=True)
        np.minimum(patch, alpha, out=patch)
    expression(scene)
    return dict(eye=[x, y], **anchors(screen, g, body, walking, waist_x))


def anchors(screen, g, body, walking, waist_x):
    """Use the rendered pose, never a neighbouring frame or idle silhouette."""
    shoulders = screen(g.chest(np.array([0, 28, 1307.2])))
    tail = screen(g.trunk(np.array([[0, 28, 900.]]))[0])
    soles = [] if not walking else [
        [*screen(leg.anchor).round(5).tolist(), round(leg.lift, 4)]
        for leg in g.step.legs.values()]
    return dict(shoulders=shoulders.round(3).tolist(), tail=tail.round(3).tolist(),
                soles=soles, boxes=_boxes(body, waist_x))


def signature_for(model_hash, *inputs):
    root = Path(__file__).resolve().parents[1]
    digest = hashlib.sha256(model_hash.encode() + bpy.app.build_hash)
    for path in [*inputs, *sorted(root.rglob('*.py'))]:
        with path.open('rb') as f:
            digest.update(hashlib.file_digest(f, 'sha256').digest())
    return digest.hexdigest()


def _seal(folder, index, pose):
    digest = hashlib.sha256(json.dumps([index, pose], sort_keys=True).encode())
    for name in _names(index, pose):
        path = folder / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f'动作图不是常规文件：{path}')
        with path.open('rb') as f:
            digest.update(hashlib.file_digest(f, 'sha256').digest())
    return digest.hexdigest()


def _names(index, pose=None):
    names = [f'{index}.png']
    if pose is None or 'eye' in pose:
        names.extend(f'{index}-{key}.png' for key in EYES)
    if pose and pose.get('contact'):
        names.append(f'{index}-contact.png')
    return names


def bake(stage, out, model_hash, lune, reuse):
    """A completed pose can be verified and copied into a new run, never overwritten."""
    check_joins(stage)
    fit = Fit(stage)
    clips, params = schedule()
    signature = signature_for(model_hash, lune)

    def draw(i, args):
        g = stage.pose(*args)
        fit.check(g)
        return capture(stage, g, out, i, walking=not g.sit)

    export(out, signature, reuse, clips, params, draw)


def _hold(out, i, args, draw, source, kind, original, seal):
    # Reuse only a sealed sample from this take. Still evaluate the rig,
    # project the anchors and read back alpha for the new hit boxes.
    if _seal(out, source, original) != seal:
        raise ValueError(f'保持帧已变更：{source}')
    if kind == 'eyes':
        for key in EYES:
            shutil.copyfile(out / f'{source}-{key}.png', out / f'{i}-{key}.png')
    else:
        for src, dst in zip(_names(source, original), _names(i, original), strict=True):
            shutil.copyfile(out / src, out / dst)
    print(f'图片 {i} · {kind} ← {source}', flush=True)
    pose = draw(i, args, hold=kind)
    same = pose['eye'] == original['eye'] if kind == 'eyes' else pose == original
    if not same:
        raise ValueError(f'保持帧投影不符：{i} ← {source}')
    return pose


def sample_holds(out, params, draw, holds, independent):
    """Only the held samples and their sources. Not a resumable atlas."""
    out.mkdir(parents=True)
    poses, seals = {}, {}
    for i in sorted(set(holds) | {source for source, _ in holds.values()}):
        if independent or i not in holds:
            poses[i] = draw(i, params[i])
        else:
            source, kind = holds[i]
            poses[i] = _hold(out, i, params[i], draw, source, kind, poses[source], seals[source])
        seals[i] = _seal(out, i, poses[i])
    (out / 'samples.json').write_text(json.dumps(poses, separators=(',', ':')), encoding='utf-8')


def export(out, signature, reuse, clips, params, draw, *, layers=None, holds=None, **metadata):
    poses, seals = [], []
    if reuse:
        progress = reuse / 'progress.jsonl'
        if progress.is_symlink():
            raise ValueError('需要常规进度文件')
        with progress.open(encoding='utf-8') as f:
            if json.loads(f.readline()) != signature:
                raise ValueError('复用目录的模型、Blender 或配方不一致')
            for i, line in enumerate(f):
                pose, seal = json.loads(line)
                if i >= len(params) or _seal(reuse, i, pose) != seal:
                    raise ValueError(f'复用姿态校验失败：{i}')
                poses.append(pose)
                seals.append(seal)
    out.mkdir(parents=True)
    if layers:
        metadata.update(layers())
    with (out / 'progress.jsonl').open('x', encoding='utf-8') as f:
        print(json.dumps(signature), file=f, flush=True)
        for i, args in enumerate(params):
            if i < len(poses):
                for name in _names(i, poses[i]):
                    shutil.copyfile(reuse / name, out / name)
            elif holds and i in holds:
                source, kind = holds[i]
                poses.append(_hold(out, i, args, draw, source, kind, poses[source], seals[source]))
            else:
                print(f'姿态 {i+1}/{len(params)}：{args}', flush=True)
                poses.append(draw(i, args))
            seal = _seal(out, i, poses[i])
            if i < len(seals) and seal != seals[i]:
                raise ValueError(f'复用姿态已变更：{i}')
            if i == len(seals):
                seals.append(seal)
            print(json.dumps([poses[i], seal]), file=f, flush=True)
    manifest = dict(clips=clips, poses=poses, **metadata)
    (out / 'motion.json').write_text(json.dumps(manifest, separators=(',', ':')), encoding='utf-8')
