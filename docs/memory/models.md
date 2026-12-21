# 造型选择与验证依据

基准是[清单](../../art/blender/catalog.json)指定的私有文件，不是同名候选。重存后的字节可能不同；不要为迁就候选改动基准哈希。不同用途的定稿不能互相替代。

- **体型与脸型**：C Contour 用第 1 帧验证骨架、权重、足底与[颈部接缝](../../art/blender/contour/verify.py)。试装以第 21 帧的 C+ 为准，两项微收均为 0.75，眼廓前送为 5/6。切换头型用[整组预设](../../art/blender/crescent/orbit.py)，不可只切单个控件。重放由 Profile 04 开始，以选定 C+ 的拓扑、驱动和求值位置交叉验证。
- **头发与服装**：Moonfall-Voile 在 Profile 04 上造型，独立发型有[语义指纹](../../art/blender/voile/signature.py)。试装用选定的 Voile 与 T12，而非刚生成的文件。Nocturne 要保留[裁片、UV 和着色图](../../art/blender/iris/check_fabric.py)。Lune 在同一 C+ 姿态试装，收紧 3%，[厚度](../../art/blender/lune/recipe/knit.py)默认 veil；air、smoke 和 ink 保留为变体。
- **头颈与避肩**：选定 Reed-Shoulder，基于 Cove，保留第 21 帧与 12–17 号控件全开。私有清单的 `sha256` 标识 C+ 模型而非清单文件；单位为每单位 1000 mm，需要 `Gunner.Head` 分片 1053、1159 的顶点索引。保存后重开，[验证](../../art/blender/reed/validation.py)包括撤回到基准、颈线、眨眼、发束和避肩姿态。不可把采样姿态保存回去。

以上为建模与试装约束，不代表动作或桌面显示已验收。视觉复核需查看重建结果；输出和基准都不随运行时分发。

[配方入口](../art/index.md) · [返回设计记忆索引](index.md)
