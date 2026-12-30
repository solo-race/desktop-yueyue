"""Export private desktop layers from the selected Vesper files, never save a scene."""
import argparse
import json
from pathlib import Path
import subprocess
import sys


DESK = ('vesper-yueyue', 'vesper-chair', 'vesper-sit', 'vesper-desk', 'vesper-book',
        'vesper-volume', 'vesper-keyboard', 'vesper-monitor', 'vesper-tower', 'vesper-mouse')
INPUTS = {
    'travel': ('vesper-yueyue',),
    'rest': ('vesper-yueyue', 'vesper-chair', 'vesper-sit'),
    'gesture': ('vesper-yueyue',),
    'portrait': ('vesper-yueyue',),
    'check-desk': DESK,
    'desk': DESK,
}


def holds(part, clips, params):
    # Only Point's arms move. The six bridge frames lead into the first
    # absolute key (Sit 7); don't extend this through the skirt sweep.
    if part == 'gesture':
        return {i: (0, 'eyes') for i in range(1, len(params))}
    if part == 'rest':
        return {i: (clips['Sit'][6], 'eyes') for i in clips['Sit'][:6]}
    if part == 'desk':
        # The page and fingertip pinch stop together. Review's glance,
        # wrist pause and chest lift are all flat only on the second span.
        result = {}
        for clip, start, stop in [('TurnPage', 84, 90), ('Review', 38, 50)]:
            source = params.index((clip, start))
            for i, (name, tick) in enumerate(params):
                if name == clip and start < tick <= stop:
                    result[i] = source, 'pose'
        return result
    return {}


def render(part, out, reuse, carry, actor, mode, sample, *paths):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from build import PINS, require_background
    require_background()
    from reed import atlas
    from vesper import desktop

    inputs = dict(zip((actor, *INPUTS[part][1:]), map(Path, paths), strict=True))
    sources = {key: PINS[key] for key in inputs}
    # Both pinned characters use the same live Vesper stage. Never label
    # the original atlas as 4D, including during partial reuse.
    inputs['vesper-yueyue'] = inputs.pop(actor)
    if part == 'check-desk':
        from vesper.desk_check import check
        print(json.dumps(check(inputs)), flush=True)
        return
    carried = Path(carry) if carry else None
    # A resumed partial export must use the same set of carried-over keys.
    records = [carried / 'progress.jsonl', carried / 'motion.json'] if carried else []
    signature = atlas.signature_for(json.dumps([part, sources, mode], sort_keys=True), *records)
    layers = None
    if part == 'rest':
        clips, params, draw, layers = desktop.rest(inputs, Path(out), carried)
    elif part == 'desk':
        from vesper.desk import sprites
        clips, params, draw, layers = sprites(inputs, Path(out))
    elif part == 'gesture':
        clips, params, draw = desktop.gesture(inputs, Path(out))
    elif part == 'portrait':
        from vesper import portrait
        clips, params, draw = portrait.sprites(inputs['vesper-yueyue'], Path(out), carried)
        if sample:
            portrait.sample(Path(out), clips, params, draw, sample == 'control')
            return
    else:
        clips, params, draw = desktop.travel(inputs, Path(out))
    if sample:
        atlas.sample_holds(Path(out), params, draw, holds(part, clips, params), mode == 'full')
        return
    atlas.export(Path(out), signature, Path(reuse) if reuse else None,
                 clips, params, draw, layers=layers, sources=sources,
                 holds=holds(part, clips, params) if mode == 'holds' else None)


def main():
    from build import LOCAL, background_command, check_inputs

    root = LOCAL / 'output'
    parser = argparse.ArgumentParser(description='按基准哈希导出 Vesper 桌宠图层，不保存场景。')
    parser.add_argument('part', choices=INPUTS)
    parser.add_argument('--inputs', type=Path, default=LOCAL / 'input')
    parser.add_argument('--profile', type=Path, help='使用已选的 4D 人物，不混用旧版图层')
    parser.add_argument('--out', type=Path, help='local/output 下的新目录')
    parser.add_argument('--reuse', type=Path, help='同配方中断后，从原目录核验并复制完整姿态')
    parser.add_argument('--reuse-sit', type=Path, help='仅 rest：从完整起坐目录核验复用椅子和第 7–79 帧')
    parser.add_argument('--reuse-front', type=Path, help='仅 portrait：复用完整 4D 局部目录中的歪头、抬头和点头')
    parser.add_argument('--no-holds', action='store_true', help='保持段也逐张独立渲染，供 4D 对照')
    parser.add_argument('--sample-holds', action='store_true', help='仅导出保持段及其来源，不能打包或续算')
    parser.add_argument('--sample-portrait', choices=('slots', 'control'), help='仅导出浅笑、挥手和回头的局部或整幅对照')
    parser.add_argument('--blender', default='blender')
    args = parser.parse_args()
    if args.part == 'portrait' and (not args.profile or args.no_holds):
        parser.error('portrait 只补拍 4D 局部，需要 --profile，不设保持段')
    if args.reuse_front and (args.part != 'portrait' or args.sample_portrait):
        parser.error('--reuse-front 只适用于正式 portrait')
    if args.sample_portrait and (args.part != 'portrait' or not args.out or args.reuse):
        parser.error('--sample-portrait 需要 portrait 和独立 --out，不支持续算')
    if args.sample_holds and (args.part not in ('gesture', 'rest', 'desk') or not args.profile
                              or not args.out or args.reuse or args.reuse_sit):
        parser.error('--sample-holds 需要 4D gesture、rest 或 desk 及独立 --out，不支持续算')
    inputs = {key: (args.inputs / (key+'.blend')).resolve() for key in INPUTS[args.part]}
    actor = 'vesper-4d' if args.profile else 'vesper-yueyue'
    if args.profile:
        if args.reuse_sit:
            parser.error('4D 不能沿用原人物的顺裙像素')
        inputs = {actor: args.profile.resolve(), **{k: inputs[k] for k in INPUTS[args.part][1:]}}
    check_inputs(inputs)
    cmd = background_command(args.blender, __file__)
    mode = 'holds' if args.profile and not args.no_holds else 'full'
    if args.part == 'check-desk':
        if args.out or args.reuse or args.reuse_sit:
            parser.error('check-desk 只测量几何，不导出图层或复用历史输出')
        subprocess.run([*cmd, args.part, '', '', '', actor, mode, '', *inputs.values()], check=True)
        return
    out = (args.out or root / 'vesper-motion' / args.part).resolve()
    if (out.exists() or not out.is_relative_to(root) or out.is_relative_to(args.inputs.resolve())
            or args.profile and out.is_relative_to(inputs[actor].parent)):
        parser.error('请使用 local/output 下、输入目录以外的新目录')
    if args.reuse_sit and args.part != 'rest':
        parser.error('--reuse-sit 只适用于 rest')
    reuse = args.reuse and args.reuse.resolve()
    carry = (args.reuse_sit or args.reuse_front)
    carry = carry and carry.resolve()
    for path in (reuse, carry):
        if not path:
            continue
        if (not path.is_relative_to(root) or out.is_relative_to(path)
                or not (path / 'progress.jsonl').is_file() or (path / 'progress.jsonl').is_symlink()):
            parser.error('请从 local/output 下独立的、包含进度记录的目录复用')
    if carry:
        for name in (('motion.json', 'chair.png') if args.reuse_sit else ('motion.json',)):
            path = carry / name
            if not path.is_file() or path.is_symlink():
                parser.error(f'局部复用需要常规文件：{path}')
    subprocess.run([*cmd, args.part, out, reuse or '', carry or '', actor, mode,
                    'sample' if args.sample_holds else args.sample_portrait or '', *inputs.values()], check=True)
    print(f'本地桌宠动作：{out}')


if __name__ == '__main__':
    if '--python' in sys.argv and '--' in sys.argv:
        render(*sys.argv[sys.argv.index('--') + 1:])
    else:
        try:
            main()
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            sys.exit(f'动作导出失败：{exc}')
