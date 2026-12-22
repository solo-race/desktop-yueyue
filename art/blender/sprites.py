"""Render desktop poses from a verified local Reed candidate; never save the scene."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def render(candidate, lune, out):
    import bpy

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from build import require_background
    require_background()
    from lune.check import check_standalone
    from lune.recipe import knit
    from lune.study import append_lune, mask_legs, studio_bounce
    from reed import NAME, opened
    from reed.motion_check import Fit, check_joins
    from reed.stage import Stage
    from reed.validation import expression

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
    stage = Stage(scene)
    check_joins(stage)
    fit = Fit(stage)
    out.mkdir(parents=True)

    def draw(name, blink=0, gaze=0):
        expression(scene, blink, gaze)
        path = out / f"{name}.png"
        r.filepath = str(path)
        if bpy.ops.render.render(write_still=True) != {"FINISHED"} or not path.stat().st_size:
            raise RuntimeError(f"未完成渲染：{path}")

    fit.check(stage.pose())
    faces = (("open", 0, 0), ("blink", 1, 0), ("left", 0, -1), ("right", 0, 1))
    for name, blink, gaze in faces:
        draw(name, blink, gaze)
    expression(scene)
    for step in range(1, 9):
        fit.check(stage.pose(sit=step/8))
        if step < 8:
            draw(f"sit-{step}")
    for name, blink, gaze in faces:
        draw(f"sit-{name}", blink, gaze)


def main():
    from build import LOCAL, background_command

    root = LOCAL / "output"
    parser = argparse.ArgumentParser(description="为 Reed-Shoulder 试穿 Lune 鞋袜，导出站姿、坐姿和过渡表情。")
    parser.add_argument("--candidate", type=Path, default=root / "reed-ubuntu", help="候选目录（默认 local/output/reed-ubuntu）")
    parser.add_argument("--lune", type=Path, default=root / "lune-shoes/Lune-shoes.blend", help="lune-shoes 配方生成的独立鞋袜文件")
    parser.add_argument("--out", type=Path, default=root / "reed-lune", help="新目录（默认 local/output/reed-lune）")
    parser.add_argument("--blender", default="blender", help="Blender 可执行文件路径")
    args = parser.parse_args()
    candidate, lune, out = args.candidate.resolve(), args.lune.resolve(), args.out.resolve()
    if out.exists() or out.is_relative_to(candidate) or out.is_relative_to(lune.parent) or not out.is_relative_to(root):
        parser.error("请用 --out 指定 local/output 下、候选目录以外的新目录")
    command = background_command(args.blender, __file__)
    result = subprocess.run([*command, candidate, lune, out])
    if result.returncode:
        sys.exit(f"表情导出失败，Blender 退出码 {result.returncode}")
    print(f"本地桌宠表情：{out}")


if __name__ == "__main__":
    if "--python" in sys.argv and "--" in sys.argv:
        render(*map(Path, sys.argv[sys.argv.index("--") + 1:]))
    else:
        try:
            main()
        except OSError as exc:
            sys.exit(f"表情导出失败：{exc}")
