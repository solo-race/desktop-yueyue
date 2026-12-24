"""Export private desktop layers from the selected Vesper files, never save a scene."""
import argparse
import json
from pathlib import Path
import subprocess
import sys


INPUTS = {
    'travel': ('vesper-yueyue',),
    'rest': ('vesper-yueyue', 'vesper-chair', 'vesper-sit'),
    'gesture': ('vesper-yueyue',),
}


def render(part, out, reuse, *paths):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from build import PINS, require_background
    require_background()
    from reed import atlas
    from vesper import desktop

    inputs = dict(zip(INPUTS[part], map(Path, paths), strict=True))
    sources = {key: PINS[key] for key in inputs}
    signature = atlas.signature_for(json.dumps([part, sources], sort_keys=True))
    layers = None
    if part == 'rest':
        clips, params, draw, layers = desktop.rest(inputs, Path(out))
    elif part == 'gesture':
        clips, params, draw = desktop.gesture(inputs, Path(out))
    else:
        clips, params, draw = desktop.travel(inputs, Path(out))
    atlas.export(Path(out), signature, Path(reuse) if reuse else None,
                 clips, params, draw, layers=layers, sources=sources)


def main():
    from build import LOCAL, background_command, check_inputs

    root = LOCAL / 'output'
    parser = argparse.ArgumentParser(description='按基准哈希导出 Vesper 桌宠图层，不保存场景。')
    parser.add_argument('part', choices=INPUTS)
    parser.add_argument('--inputs', type=Path, default=LOCAL / 'input')
    parser.add_argument('--out', type=Path, help='local/output 下的新目录')
    parser.add_argument('--reuse', type=Path, help='同配方中断后，从原目录核验并复制完整姿态')
    parser.add_argument('--blender', default='blender')
    args = parser.parse_args()
    inputs = {key: (args.inputs / (key+'.blend')).resolve() for key in INPUTS[args.part]}
    check_inputs(inputs)
    out = (args.out or root / 'vesper-motion' / args.part).resolve()
    if out.exists() or not out.is_relative_to(root) or out.is_relative_to(args.inputs.resolve()):
        parser.error('请使用 local/output 下、输入目录以外的新目录')
    reuse = args.reuse and args.reuse.resolve()
    if reuse and (not reuse.is_relative_to(root) or out.is_relative_to(reuse)
                  or not (reuse / 'progress.jsonl').is_file()):
        parser.error('请从 local/output 下独立的、包含进度记录的目录复用')
    cmd = background_command(args.blender, __file__)
    subprocess.run([*cmd, args.part, out, reuse or '', *inputs.values()], check=True)
    print(f'本地桌宠动作：{out}')


if __name__ == '__main__':
    if '--python' in sys.argv and '--' in sys.argv:
        render(*sys.argv[sys.argv.index('--') + 1:])
    else:
        try:
            main()
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            sys.exit(f'动作导出失败：{exc}')
