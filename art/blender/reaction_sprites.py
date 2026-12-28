"""Build phase-addressable 4D reactions for the desktop atlas, not movie frames."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


PARTS = ('fold', 'walk', 'read', 'work', 'drag')


def props(part):
    from disturbance import props as study_props
    return study_props('type' if part == 'work' else part) if part in ('read', 'work') else ()


def worker(part, source, model, out, reuse, samples, mode, *paths):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from build import PINS, require_background
    require_background()
    import bpy
    from reed import atlas
    from vesper.desk import _contact
    from vesper.reaction_face import MODEL, verify
    from vesper.reaction_play import _still
    if part in ('read', 'work'):
        from vesper.desk_reactions import prepare, work_holds
    elif part == 'walk':
        from vesper.walk_reactions import prepare
    else:
        from vesper.grip_reactions import prepare

    model = Path(model)
    verify({'vesper-4d': Path(source)}, model)
    inputs = dict(zip(props(part), map(Path, paths), strict=True))
    sources = {k: PINS[k] for k in ('vesper-4d', *inputs)}
    with (model / MODEL).open('rb') as f:
        rig = hashlib.file_digest(f, 'sha256').hexdigest()
    stage, tracks, evaluate = prepare(part, model / MODEL, inputs)
    # Hold the exact same pixels for a held pose. A contact, arm or foot change
    # is part of the key, even when two poses share the very same face.
    ids = {}
    clips = {key: [ids.setdefault(p, len(ids)) for p in poses] for key, poses in tracks.items()}
    params = list(ids)
    print(f'{part} · {len(params)} poses · { {k: len(v) for k, v in clips.items()} }', flush=True)
    if not out:
        for i, p in enumerate(params):
            if not i % 10:
                print(f'{part} {i}/{len(params)} · {p}', flush=True)
            evaluate(p)
        return

    folder = Path(out)
    scene = stage.scene
    if samples in ('slots', 'control'):
        from vesper.read_layers import sample
        sample(folder, stage, clips, params, evaluate, rig, samples == 'control')
        return

    def draw(i, p, hold=None):
        g, contact, phase = evaluate(p)
        scene.render.use_border = scene.render.use_crop_to_border = False
        bpy.context.view_layer.update()
        assert abs(scene.camera.data.ortho_scale - 2.12) < 1e-6
        # Do not use atlas.capture here: the eyes, lids and ink already belong
        # to this absolute head angle. Never bake the host tail or desk plate.
        path = folder / f'{i}.png'
        alpha = atlas._alpha(path, (432, 576)) if hold else _still(scene, path, 432, 576, 8, True, True)
        pose = atlas.anchors(atlas.projection(scene), g, alpha, part == 'walk',
                             192 if part in ('read', 'work') else 216)
        if contact is not None and not hold:
            _contact(contact, folder / f'{i}-contact.png')
        return dict(pose, contact=contact is not None, phase=phase)

    if samples == 'holds':
        atlas.sample_holds(folder, params, draw, work_holds(params), mode == 'full')
        return
    if samples:
        folder.mkdir(parents=True)
        selected = set()
        for key, j in json.loads(samples):
            i = clips[key][int(j)]
            print(f'{key} [{j}] = {i} · {params[i]}', flush=True)
            if i not in selected:
                print(draw(i, params[i]), flush=True)
                selected.add(i)
        return
    signature = atlas.signature_for(json.dumps([part, sources, rig, mode], sort_keys=True))
    atlas.export(folder, signature, Path(reuse) if reuse else None, clips, params, draw,
                 sources=sources, rig=rig,
                 holds=work_holds(params) if part == 'work' and mode == 'holds' else None)


def main():
    from build import LOCAL, background_command, check_inputs

    parser = argparse.ArgumentParser(description='在 4D 实模上采样桌宠反应；不保存场景。')
    parser.add_argument('part', choices=PARTS)
    parser.add_argument('--source', type=Path, required=True, help='已选的 4D 基准')
    parser.add_argument('--model', type=Path, required=True, help='该基准生成的 vesper-reactions 目录')
    parser.add_argument('--inputs', type=Path, default=LOCAL / 'input')
    parser.add_argument('--out', type=Path, help='local/output 下的新目录；省略时只检查实模')
    parser.add_argument('--reuse', type=Path, help='同一配方中断后，逐姿核验、复制到新目录再继续')
    parser.add_argument('--no-holds', action='store_true', help='保持段也逐张独立渲染，供 4D 对照')
    parser.add_argument('--sample-holds', action='store_true', help='仅导出保持段及其来源，不能打包或续算')
    parser.add_argument('--sample-layers', choices=('slots', 'control'),
                        help='仅阅读分层试验：肩袖局部或同姿独立对照，不能打包或续算')
    parser.add_argument('--sample', nargs=2, action='append', metavar=('CLIP', 'INDEX'),
                        help='只渲染指定的姿态供检查，不写入可打包的清单')
    parser.add_argument('--blender', default='blender')
    args = parser.parse_args()
    src, model = args.source.resolve(), args.model.resolve()
    inputs = {k: (args.inputs / (k+'.blend')).resolve() for k in props(args.part)}
    check_inputs({'vesper-4d': src, **inputs})
    root = LOCAL / 'output'
    out = args.out and args.out.resolve()
    reuse = args.reuse and args.reuse.resolve()
    if (not model.is_relative_to(root) or out and (out.exists() or not out.is_relative_to(root)
            or any(out.is_relative_to(d) for d in (src.parent, model, args.inputs.resolve())))):
        parser.error('请使用 local/output 下的反应模型和独立的新输出目录')
    if args.sample and not out:
        parser.error('--sample 需要 --out')
    if args.sample_holds and (args.part != 'work' or not out or args.sample or reuse):
        parser.error('--sample-holds 需要 work 及独立 --out，不支持续算或另行选样')
    if args.sample_layers and (args.part != 'read' or not out or args.sample or reuse or args.no_holds):
        parser.error('--sample-layers 需要 read 及独立 --out，不能与其他抽样或续算选项并用')
    if reuse and (not out or args.sample or not reuse.is_relative_to(root) or out.is_relative_to(reuse)
                  or not (reuse / 'progress.jsonl').is_file()):
        parser.error('完整导出才能从 local/output 下独立的进度目录复用')
    cmd = background_command(args.blender, __file__)
    samples = json.dumps(args.sample) if args.sample else 'holds' if args.sample_holds else args.sample_layers or ''
    subprocess.run([*cmd, args.part, src, model, out or '', reuse or '', samples,
                    'full' if args.no_holds else 'holds', *inputs.values()], check=True)


if __name__ == '__main__':
    if '--python' in sys.argv and '--' in sys.argv:
        worker(*sys.argv[sys.argv.index('--')+1:])
    else:
        try:
            main()
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            sys.exit(f'反应导出失败：{exc}')
