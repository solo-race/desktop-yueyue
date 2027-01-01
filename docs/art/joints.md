# 肩肘候选（离线，Blender 5.3.x）

## J2-2：肘部基线

仓库根执行，变量指向获准的本地文件，输出目录必须不存在：

```sh
python3 art/blender/build.py arm-j2 --input vesper-4d="$PROFILE_4D" --out local/output/new-j2
```

唯一输入为第 21 帧的 Vesper-Profile.blend（4D，SHA-256
`658d4f6db0374564f7814f8e3e4e00fefd4e7426e694b6fa36e02c8dd5df7d75`）。
catalog 校验失败即停止。A1、Yumeka 和照片仅供历史本地对照；这里不复现参考图或比较测量。

`joints/build.py` 从 4D 局部加线，建立肩带基线、肘窝连续修形、腕与前伸驱动。
用 upperarm.l/.r、forearm.l/.r 四元数 FK，不手调辅助骨。保存并重载
Yueyue-arm-J2-2.blend，检查保护区、骨长、驱动及 A、13.3/90/117°、
屈肘 45/84/110°、左右交叉抱胸（双手中指和无名指距对侧臂面 0–1 mm）。
5.3.1 实测八姿 22,357 点与审图件坐标差为零；不要求 blend 字节相同。
原研究另测左肘 42–120° 每 3° 无跳变，本入口不重跑密集扫描。

## 全身诊断

保存的是局部相机预览，不是人体缺件。仅在副本中保留第 21 帧自然 A 姿，
退出相机视图，关闭 BaseMesh 全部 MASK 的视口与渲染开关（包括
`J2 | arm window`、`J2 | below frame`、`J2 | near arm only` 和肘部隔离），
在大纲视图恢复所需头、发等对象的视口、眼睛及渲染可见性，重新框选全身。
不要应用修改器或回存基准；局部材质覆盖也不是最终外观。

## S3：替代 J2-2 的旧肩部方案

```sh
python3 art/blender/build.py shoulder-s3 --input vesper-4d="$PROFILE_4D" \
  --input arm-j2-review="$J2_REVIEW" --out local/output/new-s3
```

4D 提供保护区和骨长基准。第二项必须是获准的本地 J2-2 审图件，SHA-256
`02a1d1dcd5c9cb3769b55380e789cb3e7ff7e5186c2836b8ffa8dd84503b90f5`。
新建 J2 即使姿态相同也不能替代该固定输入。缺件时停止，不改 catalog 哈希。

`joints/s3.py` 调整双肩肩带节律、局部加线和修形、旋转分配与前伸联动，
保留 J2-2 肘部，不改头、躯干和下身。输出 Yueyue-shoulder-S3.blend 与
build.json。按上节解除预览遮罩后，原网格与求值网格均为 23,796 点。
5.3.1 重载 19 姿最大差 0 mm，含 A、117°、前伸、屈肘和交叉抱胸；
build.json 的 evaluated_mm_hashes 与历史 S3 审图记录逐姿一致
（审图件 SHA-256 `31e73a34e85f7367181f3769569fc0f3843fcdbe55ff9843f419989ffad297be`）。
历史记录仅用于本地复核，不是构建输入。

初审认为肩根斜沟减轻。此候选不代表全身比例验收，躯干侧厚另行评估；
不切换运行时模型、图集或动作。
