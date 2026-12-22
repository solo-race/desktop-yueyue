"""Build a local GNOME Shell bundle. Never install it or include the Blender scene."""
import argparse
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED


DESKTOP = Path(__file__).resolve().parent
OUTPUT = DESKTOP.parent / "local/output"
BIN = DESKTOP / "bin/Release/net10.0"


def main():
    parser = argparse.ArgumentParser(description="打包本地月月 GNOME Shell 扩展，不安装或更改桌面设置。")
    parser.add_argument("--sprites", type=Path, default=OUTPUT / "reed-lune", help="Reed × Lune 姿态图所在目录")
    parser.add_argument("--out", type=Path, default=OUTPUT / "ubuntu-lune", help="local/output 下的新目录")
    args = parser.parse_args()
    sprites, out = args.sprites.resolve(), args.out.resolve()
    if not sprites.is_relative_to(OUTPUT) or not out.is_relative_to(OUTPUT) or out.exists():
        parser.error("请使用 local/output 下的表情目录和全新的输出目录")

    files = {name: DESKTOP / "gnome" / name for name in
             ("metadata.json", "extension.js", "pipe.js", "render.js", "tail.js")}
    faces = ["open", "blink", "left", "right"]
    for name in faces + [f"sit-{i}" for i in [*range(1, 8), *faces]]:
        files[f"sprites/{name}.png"] = sprites / f"{name}.png"
    for name in ("Desktop.dll", "Desktop.deps.json", "Desktop.runtimeconfig.json", "Yueyue.dll"):
        files[f"bin/{name}"] = BIN / name

    subprocess.run(["/usr/bin/dotnet", "build", DESKTOP, "-c", "Release"], check=True)
    for path in files.values():
        if not path.is_file() or path.is_symlink():
            parser.error(f"需要常规文件：{path}")
    subprocess.run(["gjs", "-m", DESKTOP / "tests/render.js", sprites], check=True)

    out.mkdir(parents=True)
    package = out / "yueyue@desktop.local.shell-extension.zip"
    with ZipFile(package, "x", ZIP_DEFLATED) as bundle:
        for name, path in files.items():
            bundle.write(path, name)
    print(f"本地扩展（含私有表情图）：{package}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"扩展打包失败：{exc}")
