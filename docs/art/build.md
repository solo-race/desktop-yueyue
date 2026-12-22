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

## 导出 Reed 桌宠表情

上一步成功后，在仓库根执行：

```sh
python3 art/blender/sprites.py --candidate local/output/reed-ubuntu --out local/output/reed-sprites
```

[导出器](../../art/blender/sprites.py)默认使用上述两个目录，也接受 `--blender 可执行文件`。它将候选文件的 SHA-256 与同目录的 `check.json` 核对，匹配后用第 21 帧的正面正交相机，在内存中采样已检查过的眨眼和视线，不保存场景。输出必须是 `local/output/` 下、候选目录以外的新目录。失败时不得使用残留文件。

四张私有 PNG 均为 432 × 576、8 位 RGBA，共用同一构图，脚底中心约在 (216, 537)（左上角为原点）。`open.png` 平视，`blink.png` 闭眼，`left.png` 和 `right.png` 按屏幕左右命名。仅在本机使用这些图片，不提交、分发模型或贴图；桌面运行不需要 Blender 或 Python。
