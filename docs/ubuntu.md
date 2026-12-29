# 月月 · Ubuntu GNOME Wayland

目标为 Ubuntu amd64 的 GNOME Shell 50 Wayland 用户会话。月月是 Shell 扩展，不是普通置顶窗口，不需要 XWayland、图层协议、辅助功能授权或联网。扩展在 Shell 进程内执行，只安装自己信任的本地构建。模拟进程需要 `/usr/bin/dotnet` 和 .NET 10 运行时。

## 从本地模型到扩展

在仓库根执行。打包需要 .NET 10 SDK、Python 3.11+、GJS 和 Gdk 4。先按[导出 Vesper 桌宠姿态](art/build.md#导出-vesper-桌宠姿态)用 Blender 5.3.x 和选定的私有输入检查接触并导出。示例以 `local/output/vesper-motion` 为新目录，`model/` 存放反应模型，`layers/` 下须有九组完整动作：

- `travel`、`rest`、`gesture`、`desk`：选定的 4D 头部配原步态、起坐、点触和桌前动作。
- `fold`、`walk`、`read`、`work`、`drag`：从同一份 4D 反应模型导出，包含阅读微笑、工作点头、四种受扰动作及抓取反应。

已有完整九组就不需要 Blender。将 **`layers` 目录**传给 `--sprites`，不要传模型或上一级目录。打包和预览分别使用新的输出目录。

```sh
python3 Desktop/package.py --sprites local/output/vesper-motion/layers --unpacked --out local/output/ubuntu-motion
```

动作导出在 CPU 上可能需要数小时，可按[导出说明](art/build.md#导出-vesper-桌宠姿态)用 `--reuse` 续算到新目录。各组都须有完整的 `progress.jsonl` 和最终的 `motion.json`，来源须与选定基准一致。构建时逐个核对姿态坐标、身体图、眼部与接触裁片的导出记录，另核对椅子、空桌及两种桌前组合图。不能混用旧版 Vesper、Reed 试装图集或独立审片。

上面的 `--unpacked` 生成可离屏测试的扩展目录，不创建 ZIP。构建过程编译 C#，离线解码裁切姿态并验证实际回帧。包内仅有扩展脚本和元数据、四个 .NET 运行文件及 `sprites/` 下的清单和像素数据：

- 默认按 `motion.json` 选取编号的 `.block` 文件，按需读取身体和眼片。只读映射 `pixels.rgba`、`reactions.rgba` 中的家具与接触片。启用时核对动作块类型和长度，播放时异步读取，顺播和倒放至多预读相邻一块。
- 要退回整幅映射和上传，用**同一批原图**另打整包。例如 `python3 Desktop/package.py --sprites local/output/vesper-motion/layers --raw --unpacked --out local/output/ubuntu-raw`。此时两份 `.rgba` 也包含身体与眼片，不需要动作块。省略 `--unpacked` 可在另一个新目录生成回退 ZIP。`--raw` 不重绘原图；若需恢复 Blender 逐张渲染，另见 [`--no-holds`](art/build.md#4d-保持段与逐张对照)。

两种包都不在 Shell 内解码 PNG 或加载 GTK，也不需要 Blender、模型、Python 或仓库。目录和压缩包均含私有贴图，留在 `local/output/`，不要上传。不要混用两包的脚本、清单或像素文件，不要在运行时替换或截短文件。若读取失败，请停用扩展、核对完整包，不要用别的姿态补缺。

## 安装与使用

如需安装，再从同一批姿态构建 ZIP。仅在**希望运行桌宠的用户会话**里自行安装，不用 `sudo`。打包命令不会安装、启用或修改桌面设置。

```sh
python3 Desktop/package.py --sprites local/output/vesper-motion/layers --out local/output/ubuntu-install
gnome-extensions install local/output/ubuntu-install/yueyue@desktop.local.shell-extension.zip
# 保存工作，注销并重新登录 Wayland 后：
gnome-extensions enable yueyue@desktop.local
gnome-extensions info yueyue@desktop.local
```

月月出现在主屏幕工作区底部。左键轻点身体，或按住头、躯干、裙子中央拖动，松手放下或甩出。抓住后可以直接快速移出身体范围，甩出后也可以在半空接住。坐在桌前时请从桌面上方抓住她，点击桌具或被桌具挡住的部分会穿透。顶栏月亮菜单的「鼠标互动」关闭后取消当前抓取、整个人物可穿透；重新开启后可直接抓取。「显示月月」关闭后隐藏并暂停。扩展停用会清理绘制、鼠标事件和模拟进程；开关状态不写入配置。

想看[阅读时的微笑和工作结束时的点头](desk-activities.md#阅读与办公的反应)，让她专心做自己的事就好，不是每次都有。想看她[被打扰时的反应](desktop-protocol.md#情绪与打扰)，在站定、走路、看书或打字时快速轻点三下，每次跟着她的位置点，不要按住拖走。警告刚开始时再追点两下，她会摇头。让她恢复几秒再试。

概览、锁屏、主屏全屏或工作区宽或高不足 264 逻辑像素时，月月会隐藏并暂停。鞋底、椅脚和近侧桌脚共用工作区底边。布桌至少需要 278.4 逻辑像素宽；靠边时她会先往里走一到三步。放不下或无法整步就位时，她会改做空间允许的其他活动。

```sh
gnome-extensions disable yueyue@desktop.local
# 不再使用时：
gnome-extensions uninstall yueyue@desktop.local
```

## 帧与画面

GJS 用本机 `/usr/bin/dotnet` 启动[桌面模拟进程](desktop-protocol.md)，传入 `--detect-work --live`。动作时间来自宿主单调时钟；至多一帧在途，拖动采样拥挤时优先丢弃旧移动点，暂停后取消旧手势、不追赶暂停时间。

按下时用原始坐标检查拾取栈，进入或离开身体不是松手。仅在抓取期间用合成器的指针位置和左键状态补齐跨窗口漏掉的移动与松手，不申请模态抓取。重新开启互动会刷新拾取区域。松手后立刻再抓，或接住下落、滑行中的月月时，按[已显示的帧](desktop-protocol.md#请求)检查身体命中。

[日常记忆](routine.md)保存在 `$XDG_DATA_HOME/yueyue/memory.json`（通常是 `~/.local/share/yueyue/memory.json`），保存习惯、体力、睡意及可续接的活动，不保存指针轨迹。锁屏期间睡眠仍计时，解锁时不追帧；轻点身体可以叫醒月月。要从初见重新开始，先停用扩展，再移走此文件。

扩展启用本地[办公提示](desktop-protocol.md#办公提示)：在桌前活动和走动休息之外，模拟进程低频检查是否有 VS Code 或 Codex 的进程短名，不查看窗口或用户文档，不保存进程清单。即使后台常驻也只提高办公机会；没有这些程序或无法读取时，月月仍会自己选择阅读或办公。

画面来自[本地 Vesper 资产](art/build.md#导出-vesper-桌宠姿态)，不是实时 3D。模拟按 60 Hz 固定步推进；宿主约每 33 ms 请求一次，按回帧中的行走、起坐、桌前或中断姿态选图，不计渲染帧数。行走时左右各自转至 75°，换重心起步，匀速时一圈 72 拍走两步，按支撑脚收步后转回。每个方向另有 33 个起停姿态，按 `StrideTicks` 中的实际位移取样，避免脚停稳了、上身却顿一下再跳走。手腕、裙摆、鬓发和长发有不同的跟随延迟，均来自离线变形。

鞋底锚点 `(216,562)`，原图站高 510 像素对应 240 个桌面逻辑像素。一个完整步态周期移动约 117.326 逻辑像素。挪动后若步态落在两张图之间，先匹配落地的脚，再选最近的姿态。绘制时补偿选帧的位移差及父节点的整数坐标取整，不改变模拟位置。

月月[决定休息](desktop-protocol.md#自主休息与起坐)时，若太靠边会先往里走一步。她换脚站定，抬手让几颗光点凝成暗红的 Token，再用食指轻点。Token 飞到身后，银线从椅脚沿坐面织到靠背。召唤历时 1.8 秒，无需点击。余光消散后才以 24 fps 播放 90 帧顺裙落座。坐稳休息 5 至 10 秒后，若决定在原处阅读或办公，她会坐着直接织桌；若起身，空椅在最后半秒化成光点，随后她转回正面。

[阅读或办公](desk-activities.md)时，她先顺裙坐稳，Token 才从椅冠飞向桌脚，银线在手边织出桌子和书或台式电脑。读书时右手夹住页角翻过书脊，左手让开再扶稳；办公时双手交替敲键，停下来抬眼看屏幕。每段结束，她合上书或停键核对，收回双手，坐着抬头再决定续做、换桌具或离桌。离桌前，桌子连同书或电脑在原位化为光点，约半秒后她才起身。伸腰时空椅也在半秒内消散。她先走动休息，再自由活动至少 45 秒才重新考虑坐到桌前。

椅子在身体后方，桌具在前方。手靠近书页或键盘时，用同一姿态的接触裁片替换桌具局部，露出手指、翻动的纸页和按下的键帽。Token、银线和显形边缘由宿主按当前事件和投影坐标绘制，不播放特效影片。按住时保留当下的动作和魔法，原地松开继续。拎走时身体立即跟手，已显形的桌椅留在原地，半秒内散成光点。从书页或键盘前拎起时，她会收手、眨眼、伸腿转正，身体随拖动轻摆。打断侧走时仍使用正面抓取姿态；原处放回后可继续未走完的路。

尾巴从当前姿态投影的骨盆处伸出，不烘焙在身体贴图上。模拟实时计算 [16 节摆动](desktop-protocol.md#程序摆尾)：站立、坐下和被拎起时也会轻摆，随心情改变节奏、幅度和高度。休息时尾巴偶尔从裙后换到另一侧。开启鼠标互动，把指针停在月月的左肩或右肩上：平静时尾巴会跟过来，不满时则躲开。行走时尾巴跟在身后，停下后仍有余摆。靠近工作区侧边时，尾巴向纵深收拢。Cairo 沿关节画出由粗到细的黑尾，心形凹口接在末节上，随切线转动。

默认包中，身体不动时眨眼或转动眼神，只改原生纹理上的眼区；恢复平视时从原底图写回。同一桌具上的手部接触也只局部替换。两者都直接写入 RGBA，包括透明处，不是把新图盖到旧图上。换身体仍需整幅写入，尺寸相同可复用纹理。微笑、点头、受扰和挣扎等姿态已带有随头转动的眼睛，不再叠眼片。猛拽后身体绕肩倾斜，尾根和命中区一起变换。命中取不透明内侧与模拟身体区域的交集，不覆盖整张画布、桌椅、书、电脑、魔法或尾巴。

## 不启动 Shell 的检查

在仓库根执行，渲染测试需要上面构建的未压缩目录和 Gdk 4。管道测试会故意发一次无效工作区，预期有一行拒绝提示。

```sh
dotnet build Desktop -c Release
python3 Desktop/test_protocol.py -v
gjs -m Desktop/tests/pipe.js Desktop/bin/Release/net10.0/Desktop.dll
gjs -m Desktop/tests/desk.js local/output/ubuntu-motion
gjs -m Desktop/tests/reactions.js local/output/ubuntu-motion
gjs -m Desktop/tests/render.js local/output/ubuntu-motion local/output/ubuntu-motion-preview
```

最后的预览目录可省略；指定时必须用新目录。测试使用未压缩目录内的绘制模块与模拟进程在负数、非整数原点回放双向行程及抓放，检查支撑点、鞋底、手动打断后的着地、换脚接缝、指尖接触、椅子逐段显形和顺裙起坐双向各 90 帧。1×、2× 渲染核对眼神、眨眼、魔法可见性、命中透明度和模拟边界；变更请求频率后，同一模拟步的召唤画面应相同。

`desk.js` 用合成办公提示与无提示两路管道快进到半小时后，在内存中核对 296 个桌前姿态的投影、接触裁片和 1×、2× 命中区。另检查坐稳后原地编织、翻页和合书、交替触键、抬眼、桌具和空椅分别消散、伸腰、按住和拖离，以及走动后的续做或重选。

另可用 Ubuntu 的 Mutter 50（libmutter-18）、St 和软件渲染在隔离环境检查快速拖出、松手丢失、开关重置和点击穿透。使用虚拟指针，不连接当前会话；会出现无法连接总线的提示。

```sh
python3 -B - <<'PY'
from Desktop.tests.profile import environment
import subprocess, tempfile
with tempfile.TemporaryDirectory() as tmp:
    subprocess.run(['gjs', '-m', 'Desktop/tests/pointer.js'], env=environment(tmp), check=True, timeout=15)
PY
```

`reactions.js` 用[固定种子与鼠标输入](../Desktop/tests/encounters.js)检查微笑和点头不延长原活动、受扰后从原步态或页角和键位继续、追点升级而不重播、猛拽后脱力和半空再抓。还会核对支撑脚、桌具遮挡、尾根、1× 头脸变化和 1×、2× 拾取。它与 `desk.js`、`render.js` 都在打包时执行，不需要真实应用或 Shell。

若已按上文生成两份未压缩目录，用 `gjs -m Desktop/tests/atlas.js local/output/ubuntu-raw local/output/ubuntu-motion` 逐层核对解码像素与投影。完整的 1×、2× 对照、原生离屏纹理检查和长时测量见[同输入资源对照](performance.md)。默认包减少了映射驻留和上传量，但频繁换姿时会多用私有内存和 CPU；仅凭包大小无法判断是否更流畅。

看 `TurnOut-1-0.5@2x.png` 和 `Stride--1-0.25@2x.png` 对照摆臂和鞋袜。对照 `Summon-0-Raise@2x.png`、`Summon-38-Tap@2x.png` 和 `Summon-92-Back@2x.png`，检查右臂随左手点触轻摆、再放松垂下。看 `SittingDown-1@2x.png`、`SittingDown-4@2x.png` 和 `SittingDown-7@2x.png` 确认椅子完整后双手才逐渐伸向裙侧；第 41 帧和 `Seated-90@2x.png` 可对照顺裙和落座。这些是离屏回帧，不是桌面截图。

测试还会在左右两侧的起步和两种收步处检查近侧手掌。过脚时前后两张原图的手掌中心横移应小于 2 个图像像素（约 0.94 个桌面逻辑像素）。若旧图在此处报错，请按当前配方重新导出到新目录，不要修改图号或混用两批图片。

### 连续动作预览

另需 PangoCairo、中文字体、GStreamer 1.0 的 `gst-launch-1.0`、`rawvideoparse`、`videoconvert`、`x264enc` 和 `mp4mux`。从仓库根按需执行，预览放在 `local/output/` 直属的新目录，取样率为模拟的 60 Hz，不代表 Shell 的显示帧率。

```sh
gjs -m Desktop/tests/reel.js local/output/ubuntu-motion local/output/reactions-draft reactions
gjs -m Desktop/tests/reel.js local/output/ubuntu-motion local/output/desk-sample desk sample
gjs -m Desktop/tests/reel.js local/output/ubuntu-motion local/output/desk-draft desk
gjs -m Desktop/tests/reel.js local/output/ubuntu-motion local/output/rest-draft rest
gjs -m Desktop/tests/reel.js local/output/ubuntu-motion local/output/motion-draft
```

- **情绪与互动**：`Vesper-reactions.mp4` 共 102.5 秒。每章从同一种子重新推进，章内原速连续播放；左栏放大，圆环标出按下和拖动的位置，右栏保留 240 逻辑像素的桌面站高。开头看阅读微笑、工作收尾点头；18.5 秒起看抱胸、收步回望、夹页停读、松键扶桌；44.5 秒起看追点摇头、轻提与急缓拖动、放手后半空再抓；69.5 秒起从读书 29:58 看到收手、桌具消散、起身、空椅消散、走动和续读。
- **桌前**：先用 `desk sample` 看 6 秒试片，检查坐姿编织、收手和两次消散。完整的 `desk` 生成 37 秒 `Vesper-desk.mp4`，左边阅读、右边办公，以开始伸手为零拍。上栏看 2× 全身或手部特写，下栏看 1× 桌面大小。前 12 秒从召椅看到使用；12–16 秒半速对照翻页与敲键；16–30 秒从 29:56.5 原速看到合书或停键、收手、桌具消散、起身、空椅消散和走动。随后 3 秒回看收尾特写，最后 4 秒看翻页和敲键中途的抓放。
- **休息**：`Vesper-rest.mp4` 前 20 秒是自主休息全过程，左右同帧，可对照放大与桌面大小。20 秒起以四分之一速度细看点触、飞行和编织。28–32 秒对照编织时与坐稳后按住、拎起和放下，圆点标出输入位置。
- **行走**：`Vesper-motion.mp4` 前 13 秒固定机位，原速看左右两段完整行程；13 秒起慢放左转、起步，20 秒起慢放右行、收步与转回。跟拍时右栏给尾梢留空。地面每小格 10 个逻辑像素，方便比对鞋底和支撑面。

视频均为无声离屏回放，使用打包后的模拟进程和绘制模块，不是桌面录屏。每段附同名 PNG；情绪与互动图按章节列出九个 1× 画面。桌前图含 16 个 1× 画面，另附 `Vesper-desk-hands.png` 六帧手部特写；这两张和情绪图均各小于 1 MiB。休息和行走各 10 帧。桌前、休息、行走图上的编号是各自行程的模拟步号。预览只写入本地私有目录。

## Wayland 实机验收

离屏测试不能证明 Shell 已加载扩展或正确派发鼠标事件。请在 Ubuntu amd64 的 GNOME 50 Wayland 会话中单独核对：

1. `gnome-extensions info yueyue@desktop.local` 显示已运行；顶栏只有一个月亮菜单。主屏工作区下沿能看到透明背景、双脚和心形尾巴，角色会自主活动。
2. 在月月下方放一个可点击的窗口。点击尾巴、Token、椅背和透明空白，应由下层窗口接收；在身体上按下即快速拖到下层窗口，途中不脱手，松手后可立即再抓。关闭「鼠标互动」后点击身体也应穿透，重新开启或停用再启用后无需先点别处即可抓取。
3. 抓起时打开概览再返回，不能残留抓取；切换主屏全屏、锁屏再解锁、切换「显示月月」，核对隐藏与恢复。切换主屏或改变工作区后，脚底应重新落在可用区域内。
4. 在可用的整数和分数缩放下，分别检查轮廓、脚底和鼠标命中对齐。观察转出和收步的换脚、站走交界是否闪回正面、摆臂是否穿裙、长发能否自然收势。对着静止的桌面标记观察承重脚是否打滑。
5. 等待自主休息。核对指尖点中 Token 才闪光、椅背织完且光点退尽再顺裙、坐稳后鞋底和座面不漂移。短休接桌前活动时不先起身再坐下。分别在换脚、点触、编织、落座、坐稳、起身时轻点和拖走，确认光点散尽后没有残影。
6. 分别观察读书和办公：椅子完整后顺裙落座，坐稳才织桌，桌沿不穿裙、桌脚不滑动或被裁切。核对翻页时纸跟手、两手轮流敲键、抬头看屏幕后复位。段末应合书或停键，再收手；坐着续做时不重织桌具，换桌具时保留椅子，离桌时桌具完全消散后才起身，离椅后空椅才消散。两次消散中分别按住、取消或拖离，不能重放特效或留下家具。VS Code 或 Codex 常驻也不应强行续做。
7. 点击遮住身体的桌面，下层窗口应能收到点击。翻页、敲键和伸腰时按住上身，原地松手继续，快拖到远处时桌椅应在原处消散；检查收手伸腿、向右上角拖动时的落臂是否连贯。暂停后不补时。
8. 从左右两边分别连点站立的月月，观察她是否朝反方向别过头、抱胸闭眼。走动、翻页和打字时也各试一次，观察停步和重新起步、指腹夹页、松键扶桌与看回屏幕。警告时继续追点应出现空洞眼和摇头，而不是每点一次就重新开始。
9. 对比轻提与快速来回拖拽。轻提不吃惊；猛拽时闭眼挣扎，放慢后四肢放松、眼神放空，裙摆仍随拖动。反应途中松手、半空再抓或拖到边缘，检查下落、落地、拾取和尾根位置。
10. 观察眨眼和移开视线时能否恢复平视，翻页、松键后是否残留指尖或上一页。首次走动或切换活动时快速隐藏再显示，不应闪回旧姿态或带回旧手势。若仅首次经过某段出现停顿，再走同一段与热缓存比较。
11. 停用后确认人物、菜单和对应的 `Desktop.dll` 进程均消失；重新启用不应出现重复实例。异常时先停用扩展，不要强制重启 Shell。
