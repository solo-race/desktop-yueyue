"""Build a private GNOME Shell bundle. Never install it or include the Blender scene."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED


DESKTOP = Path(__file__).resolve().parent
OUTPUT = DESKTOP.parent / "local/output"
BIN = DESKTOP / "bin/Release/net10.0"
EXTENSION = ("metadata.json", "extension.js", "pipe.js", "pointer.js", "scene.js", "render.js", "tail.js",
             "atlas.js", "blocks.js", "spell.js", "desk.js")
RUNTIME = ("Desktop.dll", "Desktop.deps.json", "Desktop.runtimeconfig.json", "Yueyue.dll")
ACTOR = ("vesper-4d",)
PROPS = ("vesper-chair", "vesper-desk", "vesper-book", "vesper-volume",
         "vesper-keyboard", "vesper-monitor", "vesper-tower", "vesper-mouse")
REACTIONS = {
    "fold": (345, ACTOR),
    "walk": (662, ACTOR),
    "read": (1116, ACTOR + PROPS),
    "work": (320, ACTOR + PROPS),
    "drag": (508, ACTOR),
}
PARTS = {
    "travel": (459, ACTOR),
    "rest": (90, ACTOR + ("vesper-chair", "vesper-sit")),
    "gesture": (29, ACTOR),
    "desk": (296, ACTOR + PROPS + ("vesper-sit",)),
    **REACTIONS,
    "portrait": (1600, ACTOR),
}


def regular(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"需要常规文件：{path}")
    return path


def verify_layer(path, expected):
    with regular(path).open("rb") as layer:
        if hashlib.file_digest(layer, "sha256").hexdigest() != expected:
            raise ValueError(f"图层与导出记录不符：{path}")


def verify(sprites, portrait=None):
    pins = json.loads(regular(DESKTOP.parent / "art/blender/catalog.json").read_bytes())["model_sha256"]
    rig = None
    for name, (count, keys) in PARTS.items():
        folder = portrait if name == "portrait" and portrait else sprites / name
        if folder.is_symlink():
            raise ValueError(f"动作目录不能是符号链接：{folder}")
        manifest = json.loads(regular(folder / "motion.json").read_bytes())
        if manifest["sources"] != {key: pins[key] for key in keys}:
            raise ValueError(f"{name} 与选定的 Vesper 基准不符")
        clips = manifest["clips"]
        fields = {"clips", "poses", "sources"}
        if name in REACTIONS:
            # The five performances must share one verified 4D rig. Its .blend
            # hash can change between builds; the pinned source hash cannot.
            fields.add("rig")
            if not re.fullmatch("[0-9a-f]{64}", manifest["rig"]) or rig not in (None, manifest["rig"]):
                raise ValueError(f"{name} 的反应模型与其余片段不符")
            rig = manifest["rig"]
        elif name == "travel":
            if (set(clips) != {"Front", "StrideTicks", "-1", "1"}
                    or any(set(clips[side]) != {"TurnIn", "TurnOut", "Lift", "Stride", "PlantLeft", "PlantRight"}
                           for side in ("-1", "1"))):
                raise ValueError("步态片段不符")
            walking = {i for side in ("-1", "1") for clip in ("Lift", "Stride", "PlantLeft", "PlantRight")
                       for i in clips[side][clip]}
        elif name == "rest":
            fields.add("chair")
            if set(clips) != {"Align", "Sit"}:
                raise ValueError("起坐片段不符")
            if set(manifest["chair"]) != {"sha256", "legs", "seat", "back", "crown"}:
                raise ValueError("椅子投影字段不符")
            verify_layer(folder / "chair.png", manifest["chair"]["sha256"])
        elif name == "desk":
            fields.add("desk")
            if set(clips) != {"BookReach", "ComputerReach", "TurnPage", "Type", "Review", "Stretch"}:
                raise ValueError("桌前片段不符")
            desk = manifest["desk"]
            if (set(desk) != {"sha256", "slide", "legs", "rail", "top", "book", "computer"}
                    or set(desk["sha256"]) != {"Desk", "Book", "Computer"}):
                raise ValueError("桌具投影字段不符")
            for plate, digest in desk["sha256"].items():
                verify_layer(folder / f"{plate}.png", digest)
        elif name == "portrait":
            if set(clips) != {"TiltLeft", "TiltRight", "RaiseChin", "Bow", "SoftSmile", "Wave",
                              *(f"Glance:{i}" for i in walking)}:
                raise ValueError("局部动作与站姿或行走步相不符")
        elif set(clips) != {"Summon"}:
            raise ValueError("点触片段不符")
        if set(manifest) != fields or len(manifest["poses"]) != count:
            raise ValueError(f"{name} 需要 {count} 组完整动作")
        verify_poses(name, folder, manifest["poses"])


def verify_poses(name, sprites, poses):
    # Same order as reed.atlas._seal. Reactions have authored eyes in the
    # body and only HandsOff supplies a replacement contact patch.
    fields = {"shoulders", "tail", "soles", "boxes"}
    fields.update({"phase", "contact"} if name in REACTIONS else {"eye"})
    if name == "portrait":
        fields = {"boxes", "border", "crop"}
    if name == "gesture":
        fields.add("tip")
    if name == "desk":
        fields.add("contact")
    with regular(sprites / "progress.jsonl").open(encoding="utf-8") as f:
        json.loads(f.readline())  # The recipe fingerprint is for Blender reuse only.
        for i, pose in enumerate(poses):
            record, seal = json.loads(f.readline())
            if set(pose) != fields or ("contact" in fields and not isinstance(pose["contact"], bool)):
                raise ValueError(f"第 {i} 组动作坐标字段不符")
            if name == "portrait":
                # 站姿头部 42 张、挥手 48 张，之后每个行走底图各五档转头。
                if 42 <= i < 90:
                    border, crop = [80, 80, 352, 336], [128, 120, 256, 240]
                else:
                    border, crop = [80, 0, 272, 288], [112, 0, 208, 240 if i < 42 else 260]
                if pose["border"] != border or pose["crop"] != crop:
                    raise ValueError(f"第 {i} 组局部片或余量不符")
            digest = hashlib.sha256(json.dumps([i, pose], sort_keys=True).encode())
            suffixes = [""] if "eye" not in fields else ["", "-half", "-blink", "-left", "-right"]
            if pose.get("contact"):
                suffixes.append("-contact")
            for suffix in suffixes:
                path = regular(sprites / f"{i}{suffix}.png")
                with path.open("rb") as image:
                    digest.update(hashlib.file_digest(image, "sha256").digest())
            if record != pose or digest.hexdigest() != seal:
                raise ValueError(f"第 {i} 组动作图或坐标与导出记录不符")
        if f.readline():
            raise ValueError("动作导出记录过长")


def main():
    parser = argparse.ArgumentParser(description="构建本地月月 GNOME Shell 扩展，不安装或更改桌面设置。")
    parser.add_argument("--sprites", type=Path, default=OUTPUT / "vesper-motion/layers",
                        help="4D 导出：travel、rest、gesture、desk、fold、walk、read、work、drag、portrait")
    parser.add_argument("--portrait", type=Path, help="独立补拍的头部和挥手目录，默认使用 --sprites 下的 portrait")
    parser.add_argument("--out", type=Path, default=OUTPUT / "ubuntu-motion", help="local/output 下的新目录")
    parser.add_argument("--unpacked", action="store_true", help="直接生成扩展目录，不创建 ZIP")
    parser.add_argument("--raw", action="store_true", help="回退到完整 RGBA 映射和整幅纹理上传")
    args = parser.parse_args()
    sprites, out = args.sprites.resolve(), args.out.resolve()
    portrait = args.portrait or sprites / "portrait"
    if (not sprites.is_relative_to(OUTPUT) or not out.is_relative_to(OUTPUT)
            or not portrait.resolve().is_relative_to(OUTPUT) or out.is_relative_to(portrait.resolve())
            or out.is_relative_to(sprites) or out.exists()):
        parser.error("请使用 local/output 下的动作目录和独立的新输出目录")
    verify(sprites, portrait)
    subprocess.run(["/usr/bin/dotnet", "build", DESKTOP, "-c", "Release"], check=True)
    with tempfile.TemporaryDirectory(dir=OUTPUT) as tmp:
        root = Path(tmp)
        (root / "bin").mkdir()
        (root / "sprites").mkdir()
        for name in EXTENSION:
            shutil.copyfile(regular(DESKTOP / "gnome" / name), root / name)
        for name in RUNTIME:
            shutil.copyfile(regular(BIN / name), root / "bin" / name)
        pack = ["gjs", "-m", DESKTOP / "pack.js", sprites, root / "sprites", portrait]
        subprocess.run(pack + (["--raw"] if args.raw else []), check=True)
        subprocess.run(["gjs", "-m", DESKTOP / "tests/render.js", root], check=True)
        subprocess.run(["gjs", "-m", DESKTOP / "tests/desk.js", root], check=True)
        subprocess.run(["gjs", "-m", DESKTOP / "tests/reactions.js", root], check=True)

        files = [*EXTENSION, *(f"bin/{n}" for n in RUNTIME), "sprites/motion.json",
                 "sprites/pixels.rgba", "sprites/reactions.rgba"]
        if not args.raw:
            blocks = json.loads((root / "sprites/motion.json").read_bytes())["blocks"]
            files.extend(f"sprites/{i}.block" for i in range(len(blocks)))
        out.mkdir(parents=True)
        if args.unpacked:
            for name in files:
                (out / name).parent.mkdir(exist_ok=True)
                regular(root / name).rename(out / name)
            print(f"本地扩展目录（含私有动作）：{out}")
        else:
            package = out / "yueyue@desktop.local.shell-extension.zip"
            with ZipFile(package, "x", ZIP_DEFLATED) as bundle:
                for name in files:
                    bundle.write(regular(root / name), name)
            print(f"本地扩展（含私有动作）：{package}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, TypeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"扩展构建失败：{exc}")
