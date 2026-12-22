# 月月 · Ubuntu GNOME Wayland

目标为 Ubuntu amd64 的 GNOME Shell 50 Wayland 用户会话。月月是 Shell 扩展，不是普通置顶窗口，不需要 XWayland、图层协议、辅助功能授权或联网。扩展在 Shell 进程内执行，只安装自己信任的本地构建。模拟进程需要 `/usr/bin/dotnet` 和 .NET 10 运行时。

## 从本地模型到扩展

在仓库根执行。准备好[私有输入和 Blender 5.3.x](art/build.md)，以及 .NET 10 SDK、Python 3、GJS 和 Gdk 4。前两步已有通过验证的本地输出时可以跳过。每步都要求**新的输出目录**；重建时显式指定 `--out`，并把新路径传给下一步。

```sh
python3 art/blender/build.py reed-shoulder --out local/output/reed-ubuntu
python3 art/blender/sprites.py --candidate local/output/reed-ubuntu --out local/output/reed-sprites
python3 Desktop/package.py --sprites local/output/reed-sprites --out local/output/ubuntu
```

打包时构建 C#、离屏验证表情，只收录扩展源码、元数据、四张 PNG 和四个 .NET 运行文件。ZIP 含私有贴图，留在 `local/output/`，不要上传。运行时不需要 Blender、模型、Python 或仓库。

## 安装与使用

在**希望运行桌宠的用户会话**里自行安装，不用 `sudo`。打包命令不会安装、启用或修改桌面设置。

```sh
gnome-extensions install local/output/ubuntu/yueyue@desktop.local.shell-extension.zip
# 保存工作，注销并重新登录 Wayland 后：
gnome-extensions enable yueyue@desktop.local
gnome-extensions info yueyue@desktop.local
```

月月出现在主屏幕工作区底部。左键轻点身体，或按住头、躯干、裙子中央拖动，松手放下或甩出。顶栏月亮菜单的「鼠标互动」关闭后整个人物可穿透；「显示月月」关闭后隐藏并暂停。概览、锁屏、主屏全屏或工作区过小时也会让出桌面。扩展停用会清理绘制、鼠标事件和模拟进程；开关状态不写入配置。

```sh
gnome-extensions disable yueyue@desktop.local
# 不再使用时：
gnome-extensions uninstall yueyue@desktop.local
```

## 帧与画面

GJS 用本机 `/usr/bin/dotnet` 启动[桌面模拟进程](desktop-protocol.md)。时间来自宿主单调时钟；至多一帧在途，拖动采样拥挤时优先丢弃旧移动点，暂停后取消旧手势、不追赶暂停时间。管道只传工作区与本次输入，不保存指针轨迹。

画面是从[本地 Reed 候选](art/build.md)离线渲染的四张透明图，不是实时 3D。脚底锚点 `(216,537)`，原图站高 503 像素对应 240 个桌面逻辑像素。Cairo 分开绘制衣裙和两腿，用模拟的步态、坐下和落地进度控制姿态。朝向不翻转眼神；心形尾巴直接取桌面空间的曲线。命中只取不透明身体内侧，不覆盖整张画布、发丝、手臂或尾巴。

## 不启动 Shell 的检查

在仓库根执行，渲染测试需要本地四张表情图和 Gdk 4。管道测试会故意发一次无效工作区，预期有一行拒绝提示。

```sh
dotnet build Desktop -c Release
python3 Desktop/test_protocol.py -v
gjs -m Desktop/tests/pipe.js Desktop/bin/Release/net10.0/Desktop.dll
gjs -m Desktop/tests/render.js local/output/reed-sprites
```

渲染测试可在最后追加一个新的 `local/output/` 子目录保存预览；它验证双向视线和眨眼，并逐像素核对不同动作的命中区不透明度和模拟身体边界。离屏检查不等于真实合成器中的输入与显示验收。
