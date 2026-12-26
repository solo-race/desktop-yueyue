# 月月 · Ubuntu GNOME Wayland

目标为 Ubuntu amd64 的 GNOME Shell 50 Wayland 用户会话。月月是 Shell 扩展，不是普通置顶窗口，不需要 XWayland、图层协议、辅助功能授权或联网。扩展在 Shell 进程内执行，只安装自己信任的本地构建。模拟进程需要 `/usr/bin/dotnet` 和 .NET 10 运行时。

## 从本地模型到扩展

在仓库根执行。准备好[私有输入和 Blender 5.3.x](art/build.md)，以及 .NET 10 SDK、Python 3、GJS 和 Gdk 4。模型需要 `cove.blend`、`inventory.json` 和用于 Lune 鞋袜的 `crescent.blend`。已有通过验证的本地输出时可跳过对应步骤。每步都要求**新的输出目录**；重建时显式指定 `--out`，并把新路径传给下一步。

```sh
python3 art/blender/build.py reed-shoulder --out local/output/reed-ubuntu
python3 art/blender/build.py lune-shoes
python3 art/blender/sprites.py --candidate local/output/reed-ubuntu \
  --lune local/output/lune-shoes/Lune-shoes.blend --out local/output/reed-motion
python3 Desktop/package.py --sprites local/output/reed-motion --unpacked --out local/output/ubuntu-motion
```

动作烘焙在 CPU 上可能需要数小时。中断时按[导出说明](art/build.md#导出-reed--lune-桌宠姿态)用 `--reuse` 续算到新目录。只有最终生成 `motion.json`，且 491 组坐标与 2,455 张 PNG 均与导出记录一致，才可构建。不要混用早期的站姿表情图。

上面的 `--unpacked` 生成可离屏测试的扩展目录，不创建 ZIP。构建过程编译 C#，离线解码裁切姿态并验证实际回帧。仅保留扩展脚本和元数据、四个 .NET 运行文件、`sprites/motion.json` 和 `sprites/pixels.rgba`。扩展只读映射像素文件，不在 Shell 内解码 PNG 或加载 GTK，也不需要 Blender、模型、Python 或仓库。目录和压缩包均含私有贴图，留在 `local/output/`，不要上传。扩展运行时不要修改或截短所映射的文件。

## 安装与使用

如需安装，再从同一批姿态构建 ZIP。仅在**希望运行桌宠的用户会话**里自行安装，不用 `sudo`。打包命令不会安装、启用或修改桌面设置。

```sh
python3 Desktop/package.py --sprites local/output/reed-motion --out local/output/ubuntu-install
gnome-extensions install local/output/ubuntu-install/yueyue@desktop.local.shell-extension.zip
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

GJS 用本机 `/usr/bin/dotnet` 启动[桌面模拟进程](desktop-protocol.md)，默认传入 `--live`。动作时间来自宿主单调时钟；至多一帧在途，拖动采样拥挤时优先丢弃旧移动点，暂停后取消旧手势、不追赶暂停时间。

[日常记忆](routine.md)保存在 `$XDG_DATA_HOME/yueyue/memory.json`（通常是 `~/.local/share/yueyue/memory.json`），保存习惯、体力、睡意及可续接的活动，不保存指针轨迹。锁屏期间睡眠仍计时，解锁时不追帧；轻点身体可以叫醒月月。要从初见重新开始，先停用扩展，再移走此文件。

画面来自[本地 Reed 候选与 Lune 鞋袜](art/build.md)，不是实时 3D。模拟按 60 Hz 固定步推进；宿主约每 33 ms 请求一次，按 `pose.travel` 选取完整身体，不计渲染帧数。正面从站立到坐下共 33 档，左右各自转至 75°，换重心起步，匀速时一圈 72 拍走两步，按支撑脚收步后转回。每个方向另有 33 个起停姿态，按 `StrideTicks` 中的实际位移取样，避免脚停稳了、上身却顿一下再跳走。手腕、裙摆、鬓发和长发有不同的跟随延迟，均来自离线变形。每种姿态均可平视、半闭、闭眼或看向屏幕左、右，不镜像。

鞋底锚点 `(216,537)`，原图站高 510 像素对应 240 个桌面逻辑像素。一个完整步态周期移动约 117.326 逻辑像素。挪动后若步态落在两张图之间，先匹配落地的脚，再选最近的姿态。绘制时补偿选帧的位移差及父节点的整数坐标取整，不改变模拟位置。

轻点期间保持按下时的转向、脚步或屈身量，不闪回站姿。真正拎起、下落、落地使用正面姿态，打断侧走时并非另有一套侧身抓取过渡；原处放回后可继续未走完的路。

尾巴从当前姿态投影的骨盆处伸出，不烘焙在身体贴图上。模拟实时计算 [16 节摆动](desktop-protocol.md#程序摆尾)：站立、坐下和被拎起时也会轻摆，随心情改变节奏、幅度和高度。休息时尾巴偶尔从裙后换到另一侧。开启鼠标互动，把指针停在月月的左肩或右肩上：平静时尾巴会跟过来，不满时则躲开。行走时尾巴跟在身后，停下后仍有余摆。靠近工作区侧边时，尾巴向纵深收拢。Cairo 沿关节画出由粗到细的黑尾，心形凹口接在末节上，随切线转动。

身体使用原生纹理，换姿态或表情时才重新上传。平视直接读取文件映射切片，其他表情只在当前帧的副本上替换眼区。检查内存时要区分可回收的文件映射和进程私有分配。命中取不透明内侧与模拟身体区域的交集，不覆盖整张画布或尾巴。

## 不启动 Shell 的检查

在仓库根执行，渲染测试需要上面构建的未压缩目录和 Gdk 4。管道测试会故意发一次无效工作区，预期有一行拒绝提示。

```sh
dotnet build Desktop -c Release
python3 Desktop/test_protocol.py -v
gjs -m Desktop/tests/pipe.js Desktop/bin/Release/net10.0/Desktop.dll
gjs -m Desktop/tests/render.js local/output/ubuntu-motion local/output/ubuntu-motion-preview
```

最后的预览目录可省略；指定时必须用新目录。测试用未压缩目录内的模拟进程在负数、非整数原点回放双向行程及抓放，检查支撑点、鞋底、手动打断后的着地、坐下和起身，并在 1×、2× 像素密度下绘制各姿态，核对眼神、眨眼、命中透明度和模拟边界。对照 `TurnOut-1-0.5@2x.png`、`Stride--1-0.25@2x.png`、`Stride--1-0.75@2x.png` 和 `Seated-32@2x.png` 看摆臂、衣发与鞋袜。这些是离屏回帧，不是桌面截图。

测试还会在左右两侧的起步和两种收步处检查近侧手掌。过脚时前后两张原图的手掌中心横移应小于 2 个图像像素（约 0.94 个桌面逻辑像素）。若旧图在此处报错，请按当前配方重新导出到新目录，不要修改图号或混用两批图片。

### 连续动作预览

如需逐帧看转身和步态，再准备 PangoCairo、中文字体、GStreamer 1.0 的 `gst-launch-1.0`、`rawvideoparse`、`videoconvert`、`x264enc` 和 `mp4mux`。从仓库根执行：

```sh
gjs -m Desktop/tests/reel.js local/output/ubuntu-motion local/output/motion-draft
```

新目录里有十帧对照图 `Reed-motion.png` 和 30 秒的 `Reed-motion.mp4`。图上编号是模拟步号。视频前 15 秒固定机位，原速看左右两段完整行程；15 秒起慢放左转、起步，22 秒起慢放右行、收步与转回。跟拍的两栏是同一帧：左栏看全身，右栏给身后留空，可检查尾梢能否先下兜再回挑、收步时是否突然停住。地面每小格 10 个逻辑像素，方便比对鞋底和支撑面。取样率为模拟的 60 Hz，不代表 Shell 的显示帧率。预览只保留在本地。

## Wayland 实机验收

离屏测试不能证明 Shell 已加载扩展或正确派发鼠标事件。请在 Ubuntu amd64 的 GNOME 50 Wayland 会话中单独核对：

1. `gnome-extensions info yueyue@desktop.local` 显示已运行；顶栏只有一个月亮菜单。主屏工作区下沿能看到透明背景、双脚和心形尾巴，角色会自主活动。
2. 在月月下方放一个可点击的窗口。点击尾巴和透明空白，应由下层窗口接收；轻点身体或快速拖出原位置后松手，应能抓住、放下，松手后不再跟手。关闭「鼠标互动」后点击身体也应穿透。
3. 抓起时打开概览再返回，不能残留抓取；切换主屏全屏、锁屏再解锁、切换「显示月月」，核对隐藏与恢复。切换主屏或改变工作区后，脚底应重新落在可用区域内。
4. 在可用的整数和分数缩放下，分别检查轮廓、脚底和鼠标命中对齐。观察转出和收步的换脚、站走交界是否闪回正面、摆臂是否穿裙、长发能否自然收势。对着静止的桌面标记观察承重脚是否打滑。
5. 停用后确认人物、菜单和对应的 `Desktop.dll` 进程均消失；重新启用不应出现重复实例。异常时先停用扩展，不要强制重启 Shell。
