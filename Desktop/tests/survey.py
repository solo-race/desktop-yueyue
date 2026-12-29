"""只读分析旧版或 --raw 的解包目录。仅供离线实验，需 NumPy。"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import zlib

import numpy as np


def records(root):
    data = json.loads((root / "motion.json").read_bytes())
    if "blocks" in data:
        raise ValueError("需要未分块的 --raw 对照包")
    c, r = data["clips"], data["reactions"]["clips"]
    # 跳过连接片共用的第一个姿态，按打包顺序分组。
    for filename, poses, starts in (
        ("pixels.rgba", data["poses"],
         {"travel": 0, "rest": c["Align"][1], "gesture": c["Summon"][1], "desk": c["BookReach"][1]}),
        ("reactions.rgba", data["reactions"]["poses"],
         {"fold": 0, "walk": r["LookBack:-1"][0], "read": r["Smile"][0], "work": r["Nod"][0], "drag": r["Tug"][0]}),
    ):
        if filename == "reactions.rgba" and "TiltLeft" in r:
            starts["portrait"] = r["TiltLeft"][0]
        pixels = np.memmap(root / filename, "<u4", "r")
        offset = contacts = 0

        def take(w, h):
            nonlocal offset
            offset += w * h
            return np.asarray(pixels[offset - w*h:offset]).reshape(h, w)

        for group, end in zip(starts, [*list(starts.values())[1:], len(poses)], strict=True):
            for i, pose in enumerate(poses[starts[group]:end]):
                yield "body", group, i, pose, take(*pose["crop"][2:])
                if "eye" in pose:
                    contacts += bool(pose.get("contact"))
                    for _ in range(4):
                        yield "eye", group, i, pose, take(128, 80)
                elif pose.get("contact"):
                    yield "contact", group, i, pose, take(208, 80)
        if filename == "pixels.rgba":
            take(*data["chair"]["crop"][2:])
            for _ in range(3):
                take(*data["desk"]["crop"][2:])
            for i in range(contacts):
                yield "contact", "desk", i, None, take(208, 80)
        if offset != pixels.size:
            raise ValueError(f"图层长度不符：{filename}")


def bounds(mask):
    y, x = np.nonzero(mask)
    if not len(x):
        return 0, 0, 0, 0
    return x.min(), y.min(), np.ptp(x) + 1, np.ptp(y) + 1


def duplicates(root):
    seen = defaultdict(dict)
    counts, stats = Counter(), Counter()
    for kind, group, i, pose, img in records(root):
        counts[kind] += 1
        key = img.shape, sha256(img).digest()
        if not np.array_equal(seen[kind].setdefault(key, img), img):
            raise ValueError("摘要相同但像素不一致")
        if kind == "body" and "eye" in pose:
            x, y = (a - b for a, b in zip(pose["eye"], pose["crop"]))
            base = img[y:y+80, x:x+128]
            masks = []
        elif kind == "eye":
            different = img != base
            masks.append(different)
            a, b = img >> 24, base >> 24
            # 8 位四舍五入时，source-over 会额外加上 round(b*(255-a)/255) 的 alpha。
            over = b * (255 - a) >= 128
            stats["over_wrong_alpha"] += int(over.sum())
            stats["over_wrong_patches"] += int(over.any())
            stats["changed"] += int(different.sum())
            stats["alpha_changed"] += int((a != b).sum())
            stats["nonopaque_changed"] += int((different & ((a < 255) | (b < 255))).sum())
            _, _, w, h = bounds(different)
            stats["individual_B"] += int(4 * w * h)
            if len(masks) == 4:
                x, y, w, h = bounds(np.any(masks, axis=0))
                stats["union_B"] += int(16 * w * h)
                if not i and group == "travel":
                    print("front", x, y, w, h, "changes", *(m.sum() for m in masks))
    for name, items in seen.items():
        print(name, counts[name], "unique", len(items), "unique_B", sum(a.nbytes for a in items.values()))
    print(dict(stats))


def storage(root, t):
    # 各组独立字典，按原始画布对齐，边缘补零。全零块只存哨兵索引。
    total = Counter()
    for kind, group, i, pose, img in records(root):
        if kind != "body":
            continue
        if not i:
            tiles = set()
        x, y, w, h = pose["crop"]
        l, u = x % t, y % t
        padded = np.pad(img, ((u, (-u-h) % t), (l, (-l-w) % t)))
        rows, cols = padded.shape
        for block in padded.reshape(rows//t, t, cols//t, t).transpose(0, 2, 1, 3).reshape(-1, t, t):
            total["map_B"] += 4
            if block.any():
                total["nonempty"] += 1
                data = block.tobytes()
                if data not in tiles:
                    tiles.add(data)
                    total["unique"] += 1
                    total["tiles_B"] += len(data)
                    if t == 32:
                        total["tiles_zlib1_B"] += len(zlib.compress(data, 1))
        # 与逐帧独立压缩对比：每 8 张用首张作锚，只在相交范围 XOR，不串链。
        if t == 32:
            total["independent_zlib1_B"] += len(zlib.compress(img, 1))
            if not i % 8:
                anchor = np.zeros((576, 432), "<u4")
                anchor[y:y+h, x:x+w] = img
                diff = img
            else:
                diff = img ^ anchor[y:y+h, x:x+w]
            total["xor_zlib1_B"] += len(zlib.compress(diff, 1))
    print(t, dict(total))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("--tiles", type=int, choices=[16, 32, 64], nargs="+", default=[])
    args = parser.parse_args()
    duplicates(args.raw / "sprites")
    for side in args.tiles:
        storage(args.raw / "sprites", side)
