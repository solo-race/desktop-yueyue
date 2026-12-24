# 月月 · Ubuntu GNOME Wayland

目标为 Ubuntu amd64 的 GNOME Shell 50 Wayland 用户会话。月月是 Shell 扩展，不是普通置顶窗口，不需要 XWayland、图层协议、辅助功能授权或联网。扩展在 Shell 进程内执行，只安装自己信任的本地构建。模拟进程需要 `/usr/bin/dotnet` 和 .NET 10 运行时。

## 从本地模型到扩展

在仓库根执行。打包需要 .NET 10 SDK、Python 3.11+、GJS 和 Gdk 4。已有完整的 Vesper `travel`、`rest`、`gesture`、`desk` 四组导出时，直接把它们的父目录传给 `--sprites`，无需 Blender。若只缺桌前动作，复制前三组完整目录到新的父目录，只导出 `desk`，不要覆盖原片源。

从模型导出时，准备好 [Blender 5.3.x 和私有输入](art/build.md#导出-vesper-桌宠姿态)。将选定的 Vesper 人物、顺裙动画、桌椅、开合两本书和电脑四件放在 `local/input/` 下。可先运行 `check-desk` 检查手部接触、避让和动作接缝，不生成图层。各组导出和打包都要求**新的输出目录**；下例采用默认导出位置，改用 `--out` 时请同步调整后续路径。

```sh
python3 art/blender/vesper_sprites.py check-desk
python3 art/blender/vesper_sprites.py travel
python3 art/blender/vesper_sprites.py rest
python3 art/blender/vesper_sprites.py gesture
python3 art/blender/vesper_sprites.py desk
python3 Desktop/package.py --sprites local/output/vesper-motion --unpacked --out local/output/ubuntu-motion
```

动作导出在 CPU 上可能需要数小时，可按[导出说明](art/build.md#导出-vesper-桌宠姿态)用 `--reuse` 续算到新目录。各组都须有完整的 `progress.jsonl` 和最终的 `motion.json`，来源须与选定基准一致。构建时逐个核对姿态坐标、身体图、眼部与接触裁片的导出记录，另核对椅子、空桌及两种桌前组合图。旧版 Reed 试装图集不能混用。

上面的 `--unpacked` 生成可离屏测试的扩展目录，不创建 ZIP。构建过程编译 C#，离线解码裁切姿态并验证实际回帧。仅保留扩展脚本和元数据、四个 .NET 运行文件、`sprites/motion.json` 和 `sprites/pixels.rgba`。扩展只读映射像素文件，不在 Shell 内解码 PNG 或加载 GTK，也不需要 Blender、模型、Python 或仓库。目录和压缩包均含私有贴图，留在 `local/output/`，不要上传。扩展运行时不要修改或截短所映射的文件。

## 安装与使用

如需安装，再从同一批姿态构建 ZIP。仅在**希望运行桌宠的用户会话**里自行安装，不用 `sudo`。打包命令不会安装、启用或修改桌面设置。

```sh
python3 Desktop/package.py --sprites local/output/vesper-motion --out local/output/ubuntu-install
gnome-extensions install local/output/ubuntu-install/yueyue@desktop.local.shell-extension.zip
# 保存工作，注销并重新登录 Wayland 后：
gnome-extensions enable yueyue@desktop.local
gnome-extensions info yueyue@desktop.local
```

月月出现在主屏幕工作区底部。左键轻点身体，或按住头、躯干、裙子中央拖动，松手放下或甩出。坐在桌前时请从桌面上方抓住她，点击桌具或被桌具挡住的部分会穿透。顶栏月亮菜单的「鼠标互动」关闭后整个人物可穿透；「显示月月」关闭后隐藏并暂停。扩展停用会清理绘制、鼠标事件和模拟进程；开关状态不写入配置。

概览、锁屏、主屏全屏或工作区宽不足 264、高不足 276 逻辑像素时，月月会隐藏并暂停。鞋底下方预留 12 逻辑像素给近侧桌脚。布桌至少需要 278.4 逻辑像素宽；靠边时她会先往里走一到三步。放不下或无法整步就位时，她会改做空间允许的其他活动。

```sh
gnome-extensions disable yueyue@desktop.local
# 不再使用时：
gnome-extensions uninstall yueyue@desktop.local
```

## 帧与画面

GJS 用本机 `/usr/bin/dotnet` 启动[桌面模拟进程](desktop-protocol.md)。时间来自宿主单调时钟；至多一帧在途，拖动采样拥挤时优先丢弃旧移动点，暂停后取消旧手势、不追赶暂停时间。管道只传工作区与本次输入，不保存指针轨迹。

扩展启用本地[办公提示](desktop-protocol.md#办公提示)：在桌前活动和走动休息之外，模拟进程低频检查是否有 VS Code 或 Codex 的进程短名，不查看窗口或用户文档，不保存进程清单。即使后台常驻也只提高办公机会；没有这些程序或无法读取时，月月仍会自己选择阅读或办公。

画面来自[本地 Vesper 资产](art/build.md#导出-vesper-桌宠姿态)，不是实时 3D。模拟按 60 Hz 固定步推进；宿主约每 33 ms 请求一次，按回帧中的行走、起坐、桌前或中断姿态选图，不计渲染帧数。行走时左右各自转至 75°，换重心起步，匀速时一圈 72 拍走两步，按支撑脚收步后转回。每个方向另有 33 个起停姿态，按 `StrideTicks` 中的实际位移取样，避免脚停稳了、上身却顿一下再跳走。手腕、裙摆、鬓发和长发有不同的跟随延迟，均来自离线变形。每种姿态均可平视、半闭、闭眼或看向屏幕左、右，不镜像。

鞋底锚点 `(216,562)`，原图站高 510 像素对应 240 个桌面逻辑像素。一个完整步态周期移动约 117.326 逻辑像素。挪动后若步态落在两张图之间，先匹配落地的脚，再选最近的姿态。绘制时补偿选帧的位移差及父节点的整数坐标取整，不改变模拟位置。

月月[决定休息](desktop-protocol.md#自主休息与起坐)时，若太靠边会先往里走一步。她换脚站定，抬手让几颗光点凝成暗红的 Token，再用食指轻点。Token 飞到身后，银线从椅脚沿坐面织到靠背。召唤历时 1.8 秒，无需点击。余光消散后才以 24 fps 播放 90 帧顺裙落座；坐稳休息 5 至 10 秒，再逆序起身、收椅、转回正面。

[阅读或办公](desk-activities.md)时，Token 从椅冠飞向桌脚，银线再织出桌子和书或电脑。桌子先让出裙摆的位置，随她落座逐渐靠近，等她抬腕后才移到手边。读书时右手夹住页角翻过书脊，左手让开再扶稳；办公时双手交替敲键，停下来抬眼看屏幕。接近半小时时她收手，桌子退开，她起身伸腰、放下双臂，先撤桌再收椅，走一程再决定是否继续。

椅子在身体后方，桌具在前方。手靠近书页或键盘时，用同一姿态的接触裁片替换桌具局部，露出手指、翻动的纸页和按下的键帽。Token、银线和显形边缘由宿主按当前事件和投影坐标绘制，不播放特效影片。按住时保留当下的动作和魔法，原地松开继续。拖离则马上移除整组道具和魔法，身体用不超过半秒收手或伸腿、转正。打断侧走时仍使用正面抓取姿态；原处放回后可继续未走完的路。

尾巴从当前姿态投影的骨盆处伸出，不烘焙在身体贴图上。模拟实时计算 [16 节摆动](desktop-protocol.md#程序摆尾)：站立、坐下和被拎起时也会轻摆，随心情改变节奏、幅度和高度。休息时尾巴偶尔从裙后换到另一侧。开启鼠标互动，把指针停在月月的左肩或右肩上：平静时尾巴会跟过来，不满时则躲开。行走时尾巴跟在身后，停下后仍有余摆。靠近工作区侧边时，尾巴向纵深收拢。Cairo 沿关节画出由粗到细的黑尾，心形凹口接在末节上，随切线转动。

身体使用原生纹理，换姿态或表情时才重新上传。平视直接读取文件映射切片，其他表情只在当前帧的副本上替换眼区。检查内存时要区分可回收的文件映射和进程私有分配。命中取不透明内侧与模拟身体区域的交集，不覆盖整张画布、桌椅、书、电脑、魔法或尾巴。

## 不启动 Shell 的检查

在仓库根执行，渲染测试需要上面构建的未压缩目录和 Gdk 4。管道测试会故意发一次无效工作区，预期有一行拒绝提示。

```sh
dotnet build Desktop -c Release
python3 Desktop/test_protocol.py -v
gjs -m Desktop/tests/pipe.js Desktop/bin/Release/net10.0/Desktop.dll
gjs -m Desktop/tests/desk.js local/output/ubuntu-motion
gjs -m Desktop/tests/render.js local/output/ubuntu-motion local/output/ubuntu-motion-preview
```

最后的预览目录可省略；指定时必须用新目录。测试使用未压缩目录内的绘制模块与模拟进程在负数、非整数原点回放双向行程及抓放，检查支撑点、鞋底、手动打断后的着地、换脚接缝、指尖接触、椅子逐段显形和顺裙起坐双向各 90 帧。1×、2× 渲染核对眼神、眨眼、魔法可见性、命中透明度和模拟边界；变更请求频率后，同一模拟步的召唤画面应相同。

`desk.js` 用合成办公提示与无提示两路管道快进到半小时后，在内存中核对 296 个桌前姿态的投影、接触裁片和 1×、2× 命中区。另检查正反编织、翻页、交替触键、抬眼、伸腰、按住和拖离，以及走动后的续读或重选。它与 `render.js` 同为打包检查，不需要真实应用或 Shell。

看 `TurnOut-1-0.5@2x.png` 和 `Stride--1-0.25@2x.png` 对照摆臂和鞋袜。对照 `Summon-0-Raise@2x.png`、`Summon-38-Tap@2x.png` 和 `Summon-92-Back@2x.png`，检查右臂随左手点触轻摆、再放松垂下。看 `SittingDown-1@2x.png`、`SittingDown-4@2x.png` 和 `SittingDown-7@2x.png` 确认椅子完整后双手才逐渐伸向裙侧；第 41 帧和 `Seated-90@2x.png` 可对照顺裙和落座。这些是离屏回帧，不是桌面截图。

测试还会在左右两侧的起步和两种收步处检查近侧手掌。过脚时前后两张原图的手掌中心横移应小于 2 个图像像素（约 0.94 个桌面逻辑像素）。若旧图在此处报错，请按当前配方重新导出到新目录，不要修改图号或混用两批图片。

### 连续动作预览

另需 PangoCairo、中文字体、GStreamer 1.0 的 `gst-launch-1.0`、`rawvideoparse`、`videoconvert`、`x264enc` 和 `mp4mux`。从仓库根按需执行，预览放在 `local/output/` 直属的新目录，取样率为模拟的 60 Hz，不代表 Shell 的显示帧率。

```sh
gjs -m Desktop/tests/reel.js local/output/ubuntu-motion local/output/desk-draft desk
gjs -m Desktop/tests/reel.js local/output/ubuntu-motion local/output/rest-draft rest
gjs -m Desktop/tests/reel.js local/output/ubuntu-motion local/output/motion-draft
```

- **桌前**：`Vesper-desk.mp4` 左边阅读、右边办公，以坐稳时刻对齐。上栏看 2× 全身或手部特写，下栏看 1× 桌面大小。20–25 秒半速对照夹页过脊与双手敲键，随后跳至坐稳后 29:57，看收手、起立、伸腰、撤物、走动和复归。最后 4 秒另看翻页和敲键中途的抓放。
- **休息**：`Vesper-rest.mp4` 前 20 秒是自主休息全过程，左右同帧，可对照放大与桌面大小。20 秒起以四分之一速度细看点触、飞行和编织。28–32 秒对照编织时与坐稳后按住、拎起和放下，圆点标出输入位置。
- **行走**：`Vesper-motion.mp4` 前 15 秒固定机位，原速看左右两段完整行程；15 秒起慢放左转、起步，22 秒起慢放右行、收步与转回。跟拍时右栏给尾梢留空。地面每小格 10 个逻辑像素，方便比对鞋底和支撑面。

每段视频都附同名的 PNG 对照图，桌前 15 帧，休息和行走各 10 帧，编号是各自行程的模拟步号。预览只保留在本地。

## Wayland 实机验收

离屏测试不能证明 Shell 已加载扩展或正确派发鼠标事件。请在 Ubuntu amd64 的 GNOME 50 Wayland 会话中单独核对：

1. `gnome-extensions info yueyue@desktop.local` 显示已运行；顶栏只有一个月亮菜单。主屏工作区下沿能看到透明背景、双脚和心形尾巴，角色会自主活动。
2. 在月月下方放一个可点击的窗口。点击尾巴、Token、椅背和透明空白，应由下层窗口接收；轻点身体或快速拖出原位置后松手，应能抓住、放下，松手后不再跟手。关闭「鼠标互动」后点击身体也应穿透。
3. 抓起时打开概览再返回，不能残留抓取；切换主屏全屏、锁屏再解锁、切换「显示月月」，核对隐藏与恢复。切换主屏或改变工作区后，脚底应重新落在可用区域内。
4. 在可用的整数和分数缩放下，分别检查轮廓、脚底和鼠标命中对齐。观察转出和收步的换脚、站走交界是否闪回正面、摆臂是否穿裙、长发能否自然收势。对着静止的桌面标记观察承重脚是否打滑。
5. 等待自主休息。核对指尖点中 Token 才闪光、椅背织完且光点退尽再顺裙、坐稳后鞋底和座面不漂移、起身后才收椅。分别在换脚、点触、编织、落座、坐稳、起身时轻点和拖走，确认不会留下空椅或光点。
6. 分别观察读书和办公：桌椅及物品完整出现后才落座，桌沿不穿裙，桌脚不被裁切。核对翻页时纸跟手、两手轮流敲键、抬头看屏幕后复位。坐满半小时后应先收手再起身，双臂伸展、放下后撤桌椅，走动后续做或重选。VS Code 或 Codex 常驻也不应强行续做。
7. 点击遮住身体的桌面，下层窗口应能收到点击。翻页、敲键和伸腰时按住上身，原地松手继续，拎走立即清场；向右上角拖动时检查落臂是否连贯。暂停后不补时。
8. 停用后确认人物、菜单和对应的 `Desktop.dll` 进程均消失；重新启用不应出现重复实例。异常时先停用扩展，不要强制重启 Shell。
