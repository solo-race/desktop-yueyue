"""Render desktop poses from a verified local Reed candidate; never save the scene."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def render(candidate, lune, out, reuse=None):
    import bpy

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from build import require_background
    require_background()
    from lune.check import check_standalone
    from lune.recipe import knit
    from lune.study import append_lune, mask_legs, studio_bounce
    from reed import NAME, opened
    from reed.atlas import bake
    from reed.stage import Stage

    model = candidate / NAME
    report = json.loads((candidate / "check.json").read_bytes())
    with model.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if not isinstance(report, dict) or report.get("sha256") != digest:
        raise ValueError(f"{NAME} 与本次重开验证的 check.json 不符")
    check_standalone(opened(lune))
    scene = opened(model)
    append_lune(scene, lune, knit.DEFAULT_GRADE)
    mask_legs(scene.objects['BaseMesh'])
    studio_bounce(scene)
    scene.camera = scene.objects["Study · fixed orthographic"]
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = 432, 576, 100
    r.film_transparent = True
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA"
    r.image_settings.color_depth = "8"
    r.use_persistent_data = True
    bake(Stage(scene), out, digest, lune, reuse)


def main():
    from build import LOCAL, background_command

    root = LOCAL / "output"
    parser = argparse.ArgumentParser(description="为 Reed-Shoulder 试穿 Lune 鞋袜，导出侧步、转身、坐姿和独立表情。")
    parser.add_argument("--candidate", type=Path, default=root / "reed-ubuntu", help="候选目录（默认 local/output/reed-ubuntu）")
    parser.add_argument("--lune", type=Path, default=root / "lune-shoes/Lune-shoes.blend", help="lune-shoes 配方生成的独立鞋袜文件")
    parser.add_argument("--out", type=Path, default=root / "reed-motion", help="新目录（默认 local/output/reed-motion）")
    parser.add_argument("--reuse", type=Path, help="从中断的同配方导出中核验并复制完整姿态（仍需新的 --out）")
    parser.add_argument("--blender", default="blender", help="Blender 可执行文件路径")
    args = parser.parse_args()
    candidate, lune, out = args.candidate.resolve(), args.lune.resolve(), args.out.resolve()
    if out.exists() or out.is_relative_to(candidate) or out.is_relative_to(lune.parent) or not out.is_relative_to(root):
        parser.error("请用 --out 指定 local/output 下、候选目录以外的新目录")
    command = [*background_command(args.blender, __file__), candidate, lune, out]
    if args.reuse:
        reuse = args.reuse.resolve()
        if not reuse.is_relative_to(root) or out.is_relative_to(reuse) or not (reuse / "progress.jsonl").is_file():
            parser.error("请用 --reuse 指定 local/output 下包含进度记录的独立目录")
        command.append(reuse)
    result = subprocess.run(command)
    if result.returncode:
        sys.exit(f"动作导出失败，Blender 退出码 {result.returncode}")
    print(f"本地桌宠动作：{out}")


if __name__ == "__main__":
    if "--python" in sys.argv and "--" in sys.argv:
        render(*map(Path, sys.argv[sys.argv.index("--") + 1:]))
    else:
        try:
            main()
        except OSError as exc:
            sys.exit(f"动作导出失败：{exc}")
