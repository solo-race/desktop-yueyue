"""Launch one offline recipe; never replace a reviewed model or a previous candidate."""
import argparse
import hashlib
import importlib
import json
from pathlib import Path
import shutil
import subprocess
import sys


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
LOCAL = PROJECT / "local"
CATALOG = json.loads((HERE / "catalog.json").read_bytes())
STAGES = CATALOG["stages"]
PINS = CATALOG["model_sha256"]
VERSION = tuple(map(int, CATALOG["blender"].split(".")))
VERSION_LABEL = ".".join(map(str, VERSION))


def check_inventory(path):
    # The embedded digest identifies C+, not the inventory file itself.
    try:
        data = json.loads(path.read_bytes())
        source = data["sha256"], data["frame"], data["mm_per_unit"]
        parts = data["objects"]["Gunner.Head"]["pieces"]
        if source == (PINS["crescent"], 21, 1000) and all(
                parts[k]["vertices"] for k in ("1053", "1159")):
            return
    except (ValueError, KeyError, TypeError):
        pass
    raise ValueError("inventory 需要第 21 帧 C+ 清单（1000 mm/单位，Gunner.Head 分片 1053 和 1159）")


def check_inputs(inputs):
    missing = [f"{key}={p}" for key, p in inputs.items() if not p.is_file()]
    if missing:
        raise FileNotFoundError("缺少私有输入：" + "，".join(missing))
    for key, path in inputs.items():
        if key == "inventory":
            check_inventory(path)
            continue
        with path.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        if digest != PINS[key]:
            raise ValueError(f"{key} 基准 SHA-256 不符：实际 {digest}，需要 {PINS[key]}")


def background_command(executable, script):
    blender = shutil.which(executable)
    if not blender:
        raise FileNotFoundError(f"找不到 Blender {VERSION_LABEL}.x：{executable}，可用 --blender 指定")
    return [Path(blender).absolute(), "--background", "--factory-startup", "--disable-autoexec",
            "--python-exit-code", "1", "--python", Path(script).resolve(), "--"]


def require_background():
    import bpy

    if (not __debug__ or not bpy.app.background or bpy.data.filepath
            or bpy.app.version[:len(VERSION)] != VERSION):
        raise RuntimeError(f"需要启用 Python 断言的 Blender {VERSION_LABEL}.x 空白后台会话，当前 {bpy.app.version}")


def worker(name, folder, *files):
    """Invoked by Blender, once in a fresh background process per stage."""
    require_background()
    inputs = dict(zip(STAGES[name]["inputs"], map(Path, files), strict=True))
    sys.path.insert(0, str(HERE))
    module, function = name.split(":")
    getattr(importlib.import_module(module), function)(inputs, Path(folder))


def main():
    parser = argparse.ArgumentParser(description=f"用 Blender {VERSION_LABEL}.x 重建本地候选，输出目录必须是新的。")
    parser.add_argument("recipe", choices=CATALOG["recipes"])
    parser.add_argument("--inputs", type=Path, default=LOCAL / "input", help="私有输入目录（默认 local/input）")
    parser.add_argument("--input", action="append", default=[], metavar="KEY=PATH", help="指定单个基准路径，可重复")
    parser.add_argument("--out", type=Path, help="新目录（默认 local/output/<recipe>）")
    parser.add_argument("--blender", default="blender", help="Blender 可执行文件路径")
    args = parser.parse_args()
    steps = CATALOG["recipes"][args.recipe]
    keys = dict.fromkeys(k for stage in steps for k in STAGES[stage]["inputs"])
    overrides = {}
    for spec in args.input:
        key, _, value = spec.partition("=")
        if key not in keys or not value or key in overrides:
            parser.error(f"无效或重复的 --input {spec}；本配方的输入：{', '.join(keys) or '无'}")
        overrides[key] = Path(value)
    inputs = {}
    for key in keys:
        filename = "inventory.json" if key == "inventory" else key + ".blend"
        inputs[key] = overrides.get(key, args.inputs / filename).resolve()
    check_inputs(inputs)

    out = (args.out or LOCAL / "output" / args.recipe).resolve()
    if out.exists():
        raise FileExistsError(f"不覆盖已有目录或文件，请另选 --out：{out}")
    if (out.is_relative_to(args.inputs.resolve())
            or out.is_relative_to(PROJECT) and not out.is_relative_to(LOCAL / "output")):
        raise ValueError("输出不能放进输入目录；仓库内请使用 local/output 下的新目录")
    command = background_command(args.blender, __file__)
    out.mkdir(parents=True)
    for name in steps:
        stage = STAGES[name]
        print(f"{args.recipe} · {name}", flush=True)
        files = [inputs[k] for k in stage["inputs"]]
        result = subprocess.run([*command, name, out, *files], cwd=out)
        if result.returncode:
            raise RuntimeError(f"{name} 失败，Blender 退出码 {result.returncode}")
        for filename in stage["outputs"]:
            path = out / filename
            if not path.is_file() or not path.stat().st_size:
                raise RuntimeError(f"{name} 未生成 {filename}")
    print(f"本地候选：{out}（仍需造型验收）")


if __name__ == "__main__":
    if "--python" in sys.argv and "--" in sys.argv:
        worker(*sys.argv[sys.argv.index("--") + 1:])
    else:
        try:
            main()
        except (OSError, ValueError, RuntimeError) as exc:
            sys.exit(f"重建失败：{exc}")
