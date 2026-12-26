# Vesper｜抓起拖拽

这是基于[选定 4D](profile.md)的独立拖拽审片。左窗看光标、重心和四肢，右窗同步看脸；从原待机出发、回到原待机。用户认可拖拽的视觉效果，点击不满仍待修改。片中的次数、速度和时间是可重放的试拍输入，不是新的模拟规则。没有替换正式模型、动作或道具。

## 重建与审看

仓库根目录，按[离线约定](build.md)准备 Blender 5.3.x。只接受清单中的 `vesper-4d`，不要拿同名复建文件改写哈希。用新的输出目录；下面的两个步骤在同一个 Bash 会话中执行。

```sh
set -e
src=local/output/vesper-profile-20261225-0655/revision-4d/Vesper-Profile.blend
out=local/output/reaction-study
blender=/snap/blender/current/blender
python3 art/blender/check.py
python3 art/blender/build.py vesper-reactions --input "vesper-4d=$src" --out "$out/model" --blender "$blender"
study() {
  python3 art/blender/reactions.py "$@" --source "$src" --model "$out/model" --blender "$blender"
}
for clip in drag; do
  study check "$clip"
  study keys "$clip" --out "$out/keys-$clip"
done
```

配方生成 `model/Vesper-Reactions.blend`，第 21 帧仍是原中性脸。**动作不在文件时间线上**。[播放入口](../../art/blender/reactions.py)重新校验输入、重开候选，在内存中逐姿求值；不用另存舞台。若从 PATH 启动，改用 `blender=blender`。先看四对 PNG：全身 648 × 864、同帧 `-detail` 604 × 604，每张小于 1 MiB。帧号从 0 起，30 fps。

|片段|重点帧|看什么|
|---|---|---|
|drag|044、126、226、306|急拖时手脚错拍；匀缓移动时手垂下、眼变浅；再急拖时另一侧抬起；松手后合眼撤去空瞳。|

确认动作和造型后再输出对应片段。仅合成需小端主机 Python、NumPy、Pycairo、`fc-match`、Noto Serif / Sans CJK SC 和 GStreamer 1.0（含 `rawvideoparse`、`videoconvert`、`x264enc`、`mp4mux`、`qtdemux`、`avdec_h264`）。不用网络、Unity 或参考模型。

```sh
for clip in drag; do
  study frames "$clip" --out "$out/frames-$clip"
  python3 art/blender/reaction_movie.py "$clip" --frames "$out/frames-$clip" --out "$out/review-$clip"
done
```

同片完全相同的姿态只拍一次，两个机位各出 296 张，尾巴和光标仍逐帧计算。[合成](../../art/blender/reaction_movie.py)后按播放顺序解码，检查帧数、尺寸、帧率，并分别比较两窗与编码前的抽样颜色。通过后才命名为 `review-drag/Yueyue-drag.mp4`（345 帧，11.5 秒）。视频为 1920 × 1080、30 fps、H.264、无音轨，不生成正式图集。

## 触发与动作

[样片输入](../../art/blender/vesper/reaction_cues.py)独立于点击反应。未来仍由模拟决定是否触发、持续多久和何时恢复，宿主只表现当前回帧。以下是接口语义，不是修改[桌面协议](../desktop-protocol.md)。

- **实际抓起后的拖动**：不能只看 `Held`。按住尚未拎起时保留原姿，不把抓取进度当步态，更不能重启 `deskExit` 或 `unfold`。样片第 12 帧按下，第 20 帧位移已过 0.065 倍站高，才开始拎起。该距离对应原休息中断条件，不是剧烈度阈值。已抓起时可将拖动强度映射到平滑的主动量 `effort`（0–1），与悬空量 `air` 和实际位移分开。试拍两段主动量从 20、205 开始升高，95、257 开始减弱，111、273 归零。再次急拖沿用当前相位。第 296 帧松手，肩点从原位置下落，313 落地，不重放起手。
- [悬空姿态](../../art/blender/vesper/suspended.py)用不同频率和左右相位驱动手脚，肘腕、膝踝滞后。主动量为零时移走主动时钟的所有影响。对投影位移求速度，限幅并逐级低通，分别驱动倾斜、下垂的四肢、裙摆、鬓发和长发；根部固定，末端响应较慢。长距离缓拖换向一次，停住后回稳，不用循环挥手冒充惯性。
- [投影](../../art/blender/vesper/reaction_projection.py)沿用肩点 `(0,28,1307.2)` 与尾根 `(0,28,900)`，单位 mm。示范抓点正好在肩点；倾斜绕该点转，光标与全身使用同一次平移取整，松手后才分离。实际命中别处时应保留按下时的抓点偏移，不能改用每帧轮廓中心。16 节心尖尾在全身窗后方单独绘制，每节按站高的 0.61/16；悬空时只随速度滞后。它只是审片替身，正式宿主仍读 `pose.tail`，不能把尾巴或鼠标烘进人物。

## 眼形与嘴形

按[本地参考读法](expressions.md#参考的读法)对照 Yumeka 的 `Body` 和包内预设。挤眼对应 `eye_> <`：眼线退去，内尖粗笔画接手。白眼对应 `White_Eye` 的 `option_white_eye`，不是仍有眼色的 `option_dead_eye`；浅色、深边和撤高光与半闭眼是不同控制。只取这些观察，不复制网格、图片或曲线。

在头骨摆好后调用 [reaction_face.pose](../../art/blender/vesper/reaction_face.py)，四个参数为绝对量，不向骨骼写入表情。回到旧六组之前先 `pose(scene)` 清掉试作层，再用 `pose_face(scene, name)`。原中性是 `None`，不是轻笑的 Calm。

|状态|pout|blink|squeeze|blank|
|---|---:|---:|---:|---:|
|原中性|0|0|0|0|
|急拖挤眼|1|1|1|0|
|放缓脱力|0|0.5|0|1|

Pout 的眉、唇、颊保持，睑形随原生闭眼退出。闭合末段收紧内眼角，回片和整簇睫毛同步贴回，眉片按闭眼脸皮重新贴合。[挤眼](../../art/blender/vesper/reaction_ink.py)先接住闭眼弧，再分成深色内尖的 `> <`，不直接叠两对眼。空瞳在月月原虹膜区替换包括绘制反光在内的全部颜色，同时隐去独立高光片。两种眼形在全闭时交接，随后只开一半，嘴回原中性；松手时借一次眨眼还原。

## 检查读数与边界

Blender 5.3.1 重开，核对中性、六组表情、14 组原生闭眼与注视和 16 个新组合，检查唇点、半睁比例、闭眼漏光与材质驱动。另以同机位比对原版与清空新控制后的七张脸，8 位通道最大差 1 级。[逐帧检查](../../art/blender/vesper/reaction_play.py)覆盖两轮急缓变化，首尾与同一 Front 逐点一致。下表为世界空间峰值，非画面像素。

|片段|38 对颈缝 / 48 点眼缘 / 睫根（mm）|肘弯 / 腕偏（°）|相邻姿态局部最大位移（mm）|
|---|---|---|---:|
|抓起|0.000059 / 0.000740 / 0.000626|21.6–67.0 / 3.9–28.3|110.32|


两轮急拖的左右腕、左右踝最高点分别在 58/62/44/71、226/236/237/229 帧。脱力时把主动时钟单独拨快 9 帧，四肢端点和头姿不变。第 126、161 帧左右反向缓拖，裙尖横移 −42、+36 mm，长发尖 −66、+51 mm，至 205 帧余差不足 1 mm。全身原图的 284 个按下帧中，抓点始终是人物上的同一像素 (396, 384)；松开当帧投影不跳，随后 4 帧肩点依次向下 1、4、5、8 像素。

沿用裙层、发束、衣袖与 234 条腿袜遮挡射线检查，补测双肩臂、上衣、袖子自交及左右互穿。地面仍检查承重；仅悬空时改查两鞋刚性与投影离地。结果仅覆盖样片输入、采样帧和所看机位，不保证任意速度、极端视角或任意表情叠加。没有在 Windows 或 Ubuntu 宿主实测交互；拖拽影片已于 2026-12-26 获用户视觉认可；尚未接入正式运行时，不作为上线依据。
