# 月月开发约定

月月是离线自主活动、能被鼠标拎起的银发小恶魔桌宠。保持独立实现，不引入其他桌宠工程、兼容层或外部源码链接。用英文 Conventional Commits 提交。

- `Yueyue/` 是纯 C# 模拟。由 `Check/` 和桌面宿主提供时间、工作区与输入，消费行为和姿态输出。逻辑不调用系统时钟、鼠标或窗口 API，不依赖绘制、美术工具或网络。
- `art/blender/` 的 Python 只用于离线建模，不进入运行时构建或发布。项目、美术、设计记忆分别索引于 `docs/index.yaml`、`docs/art/index.yaml`、`docs/memory/index.yaml`。路径相对仓库根；保持结构化，不在本文件或 README 记进度。

## 在仓库根验证

修改模拟或验证入口，用 .NET 10 执行：

```sh
dotnet build Check -c Release
dotnet run --project Check -c Release -- test
dotnet run --project Check -c Release -- demo --seed 27
```

仅改建模时运行 `python3 art/blender/check.py`。有 Blender 5.3.x 及获准输入时，再按 `docs/art/build.md` 重建受影响配方。静态检查不能替代重建和造型验收。手机只验证无图形逻辑；桌面交互与显示须在 Windows x64 和 Ubuntu amd64 分别实测。报告实际执行结果，注明未执行项。

## 私有输入与基准

美术仅跟踪可公开的自有配方、必要源码与轻量参数。基准按 `art/blender/catalog.json` 放入 `local/input/`，保留外链相对布局；也可给 `build.py` 传 `--inputs 目录` 或 `--input 键=路径`。输出另存到 `local/output/` 下的新目录。缺输入或校验失败须明确报错并停止。不得覆盖选定基准、擅改哈希、姿态或参数，或把候选结果当作已验收版本。
