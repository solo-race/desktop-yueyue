"""Check, proof or render one independent activity. Never save the live scene."""
import argparse
from pathlib import Path
import subprocess
import sys


def props(clip):
    from vesper_sprites import DESK
    if clip == 'walk':
        return ()
    return tuple(k for k in DESK if k not in ('vesper-yueyue', 'vesper-sit'))


def worker(mode, clip, source, model, out, *paths):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from build import require_background
    require_background()
    from vesper.disturbance import Study
    from vesper.disturbance_check import check
    from vesper.disturbance_cues import cue, frames
    from vesper.reaction_face import MODEL, verify

    verify({'vesper-4d': Path(source)}, Path(model))
    inputs = dict(zip(props(clip), map(Path, paths), strict=True))
    study = Study(Path(model) / MODEL, inputs, clip)
    if mode == 'frames':
        for i in sorted(set(frames(clip))):
            print(f'{clip} · {i:03d}', flush=True)
            study.set(cue(clip, i))
            study.shoot(Path(out), i, False)
    else:
        check(study, proofs=Path(out) if mode == 'keys' else None)


def main():
    from build import LOCAL, background_command, check_inputs
    from vesper.disturbance_cues import COUNTS

    parser = argparse.ArgumentParser(description='4D 受扰研究：检查、关键图或完整双机位。')
    parser.add_argument('mode', choices=('check', 'keys', 'frames'))
    parser.add_argument('clip', choices=COUNTS)
    parser.add_argument('--source', type=Path, required=True, help='选定的 4D 头部基准')
    parser.add_argument('--model', type=Path, required=True, help='新建的 vesper-reactions 目录')
    parser.add_argument('--inputs', type=Path, default=LOCAL / 'input')
    parser.add_argument('--out', type=Path, help='local/output 下的新目录')
    parser.add_argument('--blender', default='blender')
    args = parser.parse_args()
    src, model = args.source.resolve(), args.model.resolve()
    inputs = {k: (args.inputs / (k+'.blend')).resolve() for k in props(args.clip)}
    check_inputs({'vesper-4d': src, **inputs})
    cmd = background_command(args.blender, __file__)
    out = args.out and args.out.resolve()
    if (args.mode == 'check') != (out is None):
        parser.error('check 不输出；keys / frames 需要 --out')
    if out:
        if not out.is_relative_to(LOCAL / 'output') or any(
                out.is_relative_to(d) for d in (src.parent, model, args.inputs.resolve())):
            parser.error('请使用 local/output 下、与私有输入和候选分开的新目录')
        out.mkdir(parents=True)
    subprocess.run([*cmd, args.mode, args.clip, src, model, out or '', *inputs.values()], check=True)


if __name__ == '__main__':
    if '--python' in sys.argv and '--' in sys.argv:
        worker(*sys.argv[sys.argv.index('--')+1:])
    else:
        try:
            main()
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            sys.exit(f'受扰试拍失败：{exc}')
