# Yueyue · 月月

离线的银发小恶魔桌宠。当前版本在终端里快进模拟，不需要图形环境、Blender、模型或网络服务。使用 .NET 10 SDK；手机上在 Linux ARM64 用户空间（如 Debian）中运行。

在仓库根目录执行，想直接看月月活动只需第二条：

```sh
dotnet run --project Check -c Release -- test
dotnet run --project Check -c Release -- demo --seed 27
```

时间线从无人干预开始，显示模拟秒数、脚下坐标、动作、目标与改变主意的原因。月月会散步、张望和休息，也会注意停留的指针。轻点、缓提和甩放有不同反馈；空中能再抓住她，站稳后她会判断要不要继续原来的路。换个整数种子可以看另一段活动。演示不保存输入。

本版用合成身体区域验证交互，不创建窗口。透明显示、真实鼠标捕获和穿透、缩放及资源对齐需在 Windows x64 和 Ubuntu amd64 分别实机验证。

[项目索引](docs/index.yaml) · [离线建模索引](docs/art/index.yaml) · [设计记忆索引](docs/memory/index.yaml)
