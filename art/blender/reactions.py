"""Inspect or film a private reaction study. Never save the temporary stage."""
import argparse
from pathlib import Path
import subprocess
import sys


def worker(mode, clip, source, model, out):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from build import require_background
    require_background()
    from vesper.reaction_face import MODEL, verify
    from vesper.reaction_play import play

    verify({'vesper-4d': Path(source)}, Path(model))
    play(Path(model) / MODEL, mode, clip, Path(out) if out else None)


def main():
    from build import LOCAL, background_command, check_inputs
    from vesper.reaction_cues import COUNTS

    parser = argparse.ArgumentParser(description='只读重开 4D 反应候选，检查播放或拍摄独立片段。')
    parser.add_argument('mode', choices=('check', 'keys', 'frames'))
    parser.add_argument('clip', choices=COUNTS)
    parser.add_argument('--source', type=Path, required=True, help='已选定的 4D 基准')
    parser.add_argument('--model', type=Path, required=True, help='vesper-reactions 的构建目录')
    parser.add_argument('--out', type=Path, help='keys / frames 使用 local/output 下的新目录')
    parser.add_argument('--blender', default='blender')
    args = parser.parse_args()
    src, model = args.source.resolve(), args.model.resolve()
    check_inputs({'vesper-4d': src})
    cmd = background_command(args.blender, __file__)
    out = args.out and args.out.resolve()
    if (args.mode == 'check') != (out is None):
        parser.error('check 不输出文件；keys 和 frames 需要 --out')
    if out:
        if not out.is_relative_to(LOCAL / 'output') or out.is_relative_to(model):
            parser.error('输出须在 local/output 下，且独立于候选目录')
        out.mkdir(parents=True)
    subprocess.run([*cmd, args.mode, args.clip, src, model, out or ''], check=True)


if __name__ == '__main__':
    if '--python' in sys.argv and '--' in sys.argv:
        worker(*sys.argv[sys.argv.index('--')+1:])
    else:
        try:
            main()
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            sys.exit(f'反应试拍失败：{exc}')
