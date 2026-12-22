# 离线检查与重建

在仓库根目录用 Python 3.11+ 标准库执行：

```sh
python3 art/blender/check.py
python3 art/blender/build.py --help
```

[静态检查](../../art/blender/check.py)不导入配方，只检查语法、包内引用、入口与文件路径、清单、材质预设和色板。实际重建需要 Blender 5.3.x（含 Cycles、NumPy 和 Blender 的 Python 模块），不能用普通 Python 直接运行配方。

把获准使用的输入放在 Git 忽略的 `local/input/`，按[配方索引](index.yaml)中对应的 `private_inputs` 键命名为 `键.blend`，唯独 `inventory` 用 `inventory.json`。外链贴图与库须保持原相对布局；也可用 `--inputs 目录` 指定整套输入，或重复 `--input 键=路径` 指向原文件。示例：

```sh
python3 art/blender/build.py textiles
python3 art/blender/build.py contour --input st=local/input/ST.blend --out local/output/contour-01
python3 art/blender/build.py reed-shoulder
```

统一用[启动器](../../art/blender/build.py)重建，不单独运行配方步骤。它默认从 PATH 查找 Blender，也接受 `--blender 可执行文件`。启动前只校验一次各基准的哈希及所需清单，重建期间请保持输入不变。

每个步骤在独立后台进程中运行，默认写到新目录 `local/output/配方名/`。目录已存在时改用新 `--out`，不能覆盖。缺输入、哈希不符、依赖或检查失败即停止；检查失败时保留的中间文件不是有效结果。输出含私有几何、贴图或清单数据，全部仅供本地使用。

[配方清单](../../art/blender/catalog.json)指定各阶段的输入、校验哈希与输出。造型选项和验收依据见[建模约定](../memory/models.yaml)。

## 在 Ubuntu 重建 Reed-Shoulder

准备 `local/input/cove.blend` 和第 21 帧 C+ 的 `local/input/inventory.json`，执行：

```sh
python3 art/blender/build.py reed-shoulder --out local/output/reed-ubuntu
```

Cove 中本地追加的对象会保留来源路径（可能含 Windows 盘符），不需要在 Ubuntu 上重建这些目录。配方按文件中保存的路径及出现次数核对来源，仍拒绝缺失数据、实际链接的对象、额外外链及未打包贴图。

成功时第二个后台进程会重开 `Crescent-Arc-Reed-Shoulder.blend`，比对保存前签名并写出 `check.json`。可核对其中的 `sha256` 与本次输出、颈缝误差、眨眼、发束扫掠及 117 组避肩采样；采样姿态不写回文件。这个摘要标识本次候选，不替代清单中已选版本的哈希或人工造型验收。

## 导出 Reed × Lune 桌宠姿态

Reed 配方只负责头颈和发束，不能把赤脚的候选直接当成完整造型。另需已校验的 `local/input/crescent.blend`。在仓库根执行：

```sh
python3 art/blender/build.py lune-shoes
python3 art/blender/sprites.py --candidate local/output/reed-ubuntu \
  --lune local/output/lune-shoes/Lune-shoes.blend --out local/output/reed-lune
```

[导出器](../../art/blender/sprites.py)默认使用上述路径，也接受 `--blender 可执行文件`。它核对 Reed 候选和同目录 `check.json` 的 SHA-256，重开检查独立的 Lune 鞋袜，再在第 21 帧试穿。保留选定的 `veil` 厚度和 3% 收口。输出必须是 `local/output/` 下、候选目录以外的新目录。失败时不得使用残留文件。

Lune 重开检查直接读取求值网格的面角、边和三角形，不在 Blender 5.3.1 后台把整套试装转为 BMesh。检查仍包括面面积、共边方向、袜口边界、鞋件有向体积和鞋带孔洞。

[坐地试姿](../../art/blender/reed/seated.py)只处理内存里的求值副本：膝踝分段屈曲，鞋与足部一起转动，双腿并拢偏向一侧，三层裙摆向两边铺开，袖口、手和长发随之调整。正交相机略微俯视，按鞋底投影对齐地面。这是桌宠正面试姿，不保存场景，不替代静态试装或原模型验收。

15 张本地 PNG 均为 432 × 576、8 位 RGBA，身体中线和地面锚点为 (216, 537)（左上角为原点）。站姿 `open.png` 平视，`blink.png` 闭眼，`left.png` 和 `right.png` 按屏幕左右命名；坐姿加 `sit-` 前缀。中间七张 `sit-1.png` 至 `sit-7.png` 按坐下顺序播放，起身时逆放。不要把坐姿切开或纵向压短。仅在本机使用这些图片，不提交、分发模型或贴图；桌面运行不需要 Blender 或 Python。
