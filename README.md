# Yueyue · 月月

离线的银发小恶魔桌宠。月月会自己散步、张望，累了就抬手轻点 Token，等银线织出椅子再顺裙坐下。按住她会停下手头的动作，原地松开就继续，拎走时道具和魔法一起消失。

她也会召出桌子[看书或办公](docs/desk-activities.md)。看书时一手扶书，一手捏着页角翻过去；办公时双手交替敲键，偶尔抬头看屏幕。每坐满半小时，她就起身伸个懒腰，收起桌椅走一走，再决定是否继续。

Ubuntu GNOME Shell 50 Wayland 用户可按[桌面版说明](docs/ubuntu.md)从本地 Vesper 模型与动作导出姿态、[离屏预览](docs/ubuntu.md#连续动作预览)或构建扩展。顶栏月亮菜单可暂停或关闭鼠标互动。

## 无图形演示

终端里快进模拟，不需要图形环境、Blender、模型或网络服务。使用 .NET 10 SDK；手机上在 Linux ARM64 用户空间（如 Debian）中运行。

在仓库根目录执行，想直接看月月活动只需第二条：

```sh
dotnet run --project Check -c Release -- test
dotnet run --project Check -c Release -- demo --seed 27
```

时间线从无人干预开始，显示模拟秒数、脚下坐标、动作、目标与改变主意的原因。月月会散步、张望和休息，也会注意停留的指针。轻点、缓提和甩放有不同反馈；空中能再抓住她，站稳后她会判断要不要继续原来的路。换个整数种子可以看另一段活动。演示不保存输入。

终端演示使用合成输入，不创建窗口，不能替代桌面上的显示与交互验收。

[项目索引](docs/index.yaml) · [离线建模索引](docs/art/index.yaml) · [设计记忆索引](docs/memory/index.yaml)
