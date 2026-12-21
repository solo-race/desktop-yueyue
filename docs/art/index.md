# 离线建模索引

这里只保存自有的 Blender 配方和轻量参数。它们与 .NET 工程无关。选定姿态和校验依据见[设计记忆](../memory/models.md)，输入哈希、步骤和输出文件名见[清单](../../art/blender/catalog.json)。

## 检查和重建

在仓库根目录用 Python 3.11+ 标准库执行：

```sh
python3 art/blender/check.py
python3 art/blender/build.py --help
```

[静态检查](../../art/blender/check.py)不导入配方，只检查语法、包内引用、入口与文件路径、清单、材质预设和色板。实际重建需要 Blender 5.3.0（含 Cycles、NumPy 和 Blender 的 Python 模块），不能用普通 Python 直接运行配方。

把获准使用的输入放在 Git 忽略的 `local/input/`，按下表的键命名为 `键.blend`，唯独 `inventory` 用 `inventory.json`。外链贴图与库须保持原相对布局；也可用 `--inputs 目录` 指定整套输入，或重复 `--input 键=路径` 指向原文件。示例：

```sh
python3 art/blender/build.py textiles
python3 art/blender/build.py contour --input st=local/input/ST.blend --out local/output/contour-01
python3 art/blender/build.py reed-shoulder
```

[启动器](../../art/blender/build.py)默认从 PATH 查找 Blender，也接受 `--blender 可执行文件`。每个步骤在独立后台进程中运行，默认写到新目录 `local/output/配方名/`。目录已存在时改用新 `--out`，不能覆盖。缺输入、哈希不符、依赖或检查失败即停止；检查失败时保留的中间文件不是有效结果。输出含私有几何、贴图或清单数据，全部仅供本地使用。

## 入口

| 配方名 | 用途和源码 | 所需私有输入 |
| --- | --- | --- |
| `contour` | [K1 Body C](../../art/blender/contour/__init__.py) · 体型与接缝 | `st` 及外链文件 |
| `crescent` | [Profile 05 / Crescent](../../art/blender/crescent/__init__.py) · 重放并核对 04、A、B、C、C+ 五个头型 | `profile04`、`crescent` |
| `voile` | [Moonfall-Voile](../../art/blender/voile/__init__.py) · 试戴及独立发型 | `profile04`、`moonfall` |
| `textiles` | [共享材质](../../art/blender/materials/recipe/__init__.py) · [预设](../../art/blender/materials/design/presets.json)与[独立色板](../../art/blender/materials/design/swatchbook.py) | 无 |
| `iris-t12` | [Iris](../../art/blender/iris/make.py) · 从 R12 生成 T12 裁片 | `r12` |
| `nocturne` | [Iris Nocturne](../../art/blender/iris/recipe/__init__.py) · 面料、纹理和整烫 | `t12` |
| `iris-fit` | [Nocturne 试装](../../art/blender/iris/fit.py) · 连衣裙和发型 | `t12`、`contour`（含外链）、`crescent`、`voile` |
| `lune-shoes` | [Lune](../../art/blender/lune/recipe/__init__.py) · 鞋袜与局部腿形 | `crescent` |
| `lune`、`lune-air`、`lune-smoke`、`lune-ink` | [Lune 全套试装](../../art/blender/lune/study.py) · 含 Nocturne，默认 veil，另有三种厚度 | 与 `iris-fit` 相同 |
| `reed-shoulder` | [Reed-Shoulder](../../art/blender/reed/__init__.py) · 头颈、发束、耳后着色和避肩修正 | `cove`、`inventory` |

[返回项目索引](../index.md)
