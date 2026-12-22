# 月月 · Ubuntu GNOME Wayland

目标为 Ubuntu amd64 的 GNOME Shell 50 Wayland 用户会话。月月是 Shell 扩展，不是普通置顶窗口，不需要 XWayland、图层协议、辅助功能授权或联网。扩展在 Shell 进程内执行，只安装自己信任的本地构建。模拟进程需要 `/usr/bin/dotnet` 和 .NET 10 运行时。

## 从本地模型到扩展

在仓库根执行。准备好[私有输入和 Blender 5.3.x](art/build.md)，以及 .NET 10 SDK、Python 3、GJS 和 Gdk 4。模型需要 `cove.blend`、`inventory.json` 和用于 Lune 鞋袜的 `crescent.blend`。已有通过验证的本地输出时可跳过对应步骤。每步都要求**新的输出目录**；重建时显式指定 `--out`，并把新路径传给下一步。

```sh
python3 art/blender/build.py reed-shoulder --out local/output/reed-ubuntu
python3 art/blender/build.py lune-shoes
python3 art/blender/sprites.py --candidate local/output/reed-ubuntu \
  --lune local/output/lune-shoes/Lune-shoes.blend --out local/output/reed-lune
python3 Desktop/package.py --sprites local/output/reed-lune --out local/output/ubuntu-lune
```

打包时构建 C#、离屏验证表情及实际回帧，只收录扩展源码、元数据、15 张 PNG 和四个 .NET 运行文件。ZIP 含私有贴图，留在 `local/output/`，不要上传。运行时不需要 Blender、模型、Python 或仓库。

## 安装与使用

在**希望运行桌宠的用户会话**里自行安装，不用 `sudo`。打包命令不会安装、启用或修改桌面设置。

```sh
gnome-extensions install local/output/ubuntu-lune/yueyue@desktop.local.shell-extension.zip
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

画面来自[本地 Reed 候选与 Lune 鞋袜](art/build.md)，不是实时 3D。鞋底锚点 `(216,537)`，原图站高 510 像素对应 240 个桌面逻辑像素。只有站立步态和落地使用分层变换；屈膝坐下、侧收双脚和起身按进度正放或逆放完整姿态。站、坐各有平视、闭眼、左看、右看四张图，朝向不翻转眼神。

尾巴从裙后骨盆伸出，模拟输出 16 节的桌面投影。Cairo 沿关节画出由粗到细的黑尾，心形凹口接在末节上，随动作下垂、勾起或回弹。命中只取当前姿态的不透明身体内侧，不覆盖整张画布、发丝、手臂或尾巴。

## 不启动 Shell 的检查

在仓库根执行，渲染测试需要上述完整的姿态图和 Gdk 4。管道测试会故意发一次无效工作区，预期有一行拒绝提示。

```sh
dotnet build Desktop -c Release
python3 Desktop/test_protocol.py -v
gjs -m Desktop/tests/pipe.js Desktop/bin/Release/net10.0/Desktop.dll
gjs -m Desktop/tests/render.js local/output/reed-lune
```

渲染测试可在最后追加一个新的 `local/output/` 子目录保存预览。它核对双向视线、眨眼、命中区像素与模拟身体边界，用实际进程在负原点工作区回放拎起、放下、着地、休息和起身，在 1× 和 2× 像素密度绘制。可对照 `drag-0-Idle@2x.png`、`SittingDown-4@2x.png`、`Seated-8@2x.png` 和 `StandingUp-4@2x.png` 检查鞋底、裙摆与尾巴。这些是离屏回帧，不是桌面截图。

## Wayland 实机验收

离屏测试不能证明 Shell 已加载扩展或正确派发鼠标事件。请在 Ubuntu amd64 的 GNOME 50 Wayland 会话中单独核对：

1. `gnome-extensions info yueyue@desktop.local` 显示已运行；顶栏只有一个月亮菜单。主屏工作区下沿能看到透明背景、双脚和心形尾巴，角色会自主活动。
2. 在月月下方放一个可点击的窗口。点击尾巴和透明空白，应由下层窗口接收；轻点身体或快速拖出原位置后松手，应能抓住、放下，松手后不再跟手。关闭「鼠标互动」后点击身体也应穿透。
3. 抓起时打开概览再返回，不能残留抓取；切换主屏全屏、锁屏再解锁、切换「显示月月」，核对隐藏与恢复。切换主屏或改变工作区后，脚底应重新落在可用区域内。
4. 在可用的整数和分数缩放下，分别检查轮廓、脚底和鼠标命中对齐。停用后确认人物、菜单和对应的 `Desktop.dll` 进程均消失；重新启用不应出现重复实例。异常时先停用扩展，不要强制重启 Shell。
