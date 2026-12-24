"""Close-ups and motion proof, all rendered from the reopened candidates."""
import json

import bpy

from lune.recipe.form import ease
from reed.stage import _world
from . import check, motion, studio


# Centre, sensor span, azimuth, elevation; focus offset in metres towards the lens.
DETAILS = {
    'Yueyue': [
        ('Horns', (0, -.04, 1.705, .747, 0, 2), .063),
        ('Portrait', (0, -.032, 1.636, .875, 34, 11), .098),
        ('Parting', (.134, 0, 1.861, .399, 44, 35), .016),
        ('Nape', (0, .04, 1.733, .79, -160, 17), .084)],
    'Rest': [('Hands', (0, -.208, .814, .746, -9, 31), .052)],
    'Read': [('Pages', (0, -.383, .787, .631, 16, 45), .004)],
    'Work': [
        ('Keys', (-.065, -.331, .803, .797, -12, 59), .005),
        ('Screen', (.01, -.512, 1.001, 1.69, -130, 28), 0.)],
}


def reopen(path, name=None):
    if bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False) != {'FINISHED'}:
        raise RuntimeError(f'无法打开 {path}')
    scene = bpy.context.scene
    assert scene.name == 'Vesper | '+(name or path.stem) and scene.camera.data.dof.use_dof
    assert not any(block.library for block in bpy.data.user_map())
    return scene


def video(scene, path, size):
    render = scene.render
    scene.cycles.samples = 10
    render.resolution_percentage = 75
    render.use_persistent_data = True
    render.image_settings.media_type = 'VIDEO'
    render.image_settings.file_format = 'FFMPEG'
    render.ffmpeg.format = 'MPEG4'
    render.ffmpeg.codec = 'H264'
    render.ffmpeg.constant_rate_factor = 'HIGH'
    render.use_file_extension = False
    render.filepath = str(path)
    if bpy.ops.render.render(animation=True) != {'FINISHED'}:
        raise RuntimeError(f'无法渲染 {path}')
    clip = bpy.data.movieclips.load(str(path))
    assert clip.frame_duration == scene.frame_end - scene.frame_start + 1
    assert clip.fps == render.fps and tuple(clip.size) == size
    return dict(file=path.name, size=list(clip.size), frames=clip.frame_duration, fps=clip.fps)


def follow(scene, ids):
    # Use the actual baked hand as the focal point. Leave the master
    # camera in Sit.blend fixed so the body-relative travel can be judged.
    scene.frame_start, scene.frame_end = motion.START+9, motion.START+motion.STEPS
    body = check.meshes()['BaseMesh']
    cam = scene.camera
    for at in range(scene.frame_start, scene.frame_end+1):
        scene.frame_set(at)
        t = ease(19, 55, at-motion.START)
        focus = _world(body)[ids].mean(0)*.001
        shot = (*focus, .87, 121-82*t, -6+29*t)
        studio.frame(scene, shot, 1280, 960, lens=125)
        cam.keyframe_insert('location', frame=at)
        cam.keyframe_insert('rotation_euler', frame=at)


def sequence(sit, hands, folder, report):
    scene = reopen(sit)
    follow(scene, hands[0])
    for offset, label in [(20, 'Reach'), (34, 'Carry'), (50, 'Thigh')]:
        scene.frame_set(motion.START+offset)
        report['stills'].append(studio.still(scene, folder, label, 24).name)
    report['detail'] = video(scene, folder / 'Sweep.mp4', (960, 720))
    report['video'] = video(reopen(sit), folder / 'Sit.mp4', (960, 1152))


def build(inputs, out):
    model = out / 'Yueyue.blend'
    studies = [out / 'Rest.blend', out / 'Read.blend', out / 'Work.blend']
    sit = out / 'Sit.blend'
    manifest = json.loads((out / 'props.json').read_bytes())
    stills = manifest['stills']
    hands, roots = check.crown(reopen(model))
    report = dict(units='mm', horn_last_ring_head_hair=roots, blender=bpy.app.version_string)
    for path in studies:
        scene = reopen(path)
        report[path.stem] = check.fitting(scene, path.stem.lower(), hands)
        if path.stem == 'Rest':
            rest = {n: _world(o) for n, o in check.meshes().items()}
    report['Sit'] = check.gesture(reopen(sit), hands, rest)
    folder = out.joinpath('preview')
    for path in [model, *studies]:
        scene = reopen(path)
        scene.render.use_persistent_data = True
        name = path.stem
        stills.append(studio.still(scene, folder, name, 32).name)
        for label, frame, focus in DETAILS[name]:
            studio.frame(scene, frame, 1440, 1440 if name == 'Yueyue' else 1050, focus=focus)
            stills.append(studio.still(scene, folder, label, 32).name)
    report['stills'] = stills
    assert all((folder / file).stat().st_size for file in report['stills'])
    sequence(sit, hands, folder, report)
    (out / 'vesper.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
