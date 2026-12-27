# Vesper｜月月的面部表情试作

这里记录六组表情的独立试作，不替换[已选人物](../memory/models.yaml)。研究的问题不是能否再添几个嘴形，而是眼睛只剩几个像素时，眼睑、眉头和嘴角能否给出一致的信号。

[4D 桌宠](build.md#导出-vesper-桌宠姿态)默认用原中性脸。下表是美术控制名，不是模拟枚举：[阅读与办公](../desk-activities.md#阅读与办公的反应)分别用 Calm 的闭口微笑和 Smug 的得意，Happy 大笑与 Surprise 吃惊保留备用。

## 参考的读法

仅在本地研究获准自用的 Yumeka。逐件核对原始字节数和 SHA-256 后，以 Blender 5.3.1 禁用自动执行打开 `model/Blender/Yumeka.blend`（29,908,943 字节，`cf9e6009542efbf459092899d1c1d6f9d962fc6ef9fea7cbc5dab6351746db42`）。相对路径 `//../../texture/PNG/` 的四张图齐全，没有缺失链接；脸、发、衣与内嵌图相同，身体的外部图与内嵌版本不同，未替换。按随包英、日文 VN3 条款（A、J–N），自用研究，不分发原件或修改件。下述观察不需要把参考设为建模输入。

**分层而非整脸切换。** `Body` 才是脸，原网格 7,272 点、7,014 面。按边求连通分量得 95 岛；皮肤之外，眉与影、上下眼线、睫毛、眼色、高光和口内件分开。每眼有 590 点由眼骨与头骨各分一半权重。微笑可只动脸皮；圆口还牵动牙、舌，不能只拉开一对唇线。

**键数不是情绪数。** 含 Basis 共 447 项，去掉 18 个 VRC 项和 9 个分隔项，按区段为眼形 86、睑 41、睫 26、眼选项 43、口 72、眉 54、轮廓 29、特效 20、MMD 48。存在重复位移，例如普通闭眼有三种命名。相对 Basis 的键保存时归零。对象的 `mio3sk.ext_data` 有 90 项组合记录，对应眼形 21 对、眼睑 9 对、眉 15 对的左右拆分；并非 90 种完整预设，左右相加也不总能还原双侧键。未见自动播放这些表情的 Blender 驱动、动作、NLA 或骨约束。

**可复查的组合实验。** 在未施加修改器的网格上，用 `key.data[i].co - key.relative_key.data[i].co` 取位移，按对象变换换算为毫米，长度大于 0.2 mm 计入活动集。对活动集求交；再按岛看竖向均值，区分眼色移动与眼睑响应：

- `eye_joy`、`brow_joy`、`mouth_smile_1` 分别影响 3,105、124、314 点，三者互不重叠；`eye_close` 与 `eye_up` 却重合 1,096 点。注视要随合眼收回，不能把两项直接叠满。
- `eye_up/down` 各动 1,114 个眼骨加权点；对应的 `vrc.looking_up/down` 改动 620/690 点，却不动这组点。虹膜与主高光同向同行程。右半图上、下眼线的平均竖移，普通闭眼为 −13.13/+2.32 mm，笑眼为 −13.59/+3.41，困倦为 −3.92/+2.28。困倦不是普通闭眼乘一个系数。生气眉的眉头向下、尾部向上，吃惊则整眉抬起。

### 从实际预设量神态

样图用于核对读感，权重另从同包 `Yumeka_v1.0.4.unitypackage`（69,277,600 字节，SHA-256 `c5f99ce36f7baa8dcc568f4c96ab307d282fbfbe1a6823eddd9912ca9abe9c7c`）读取。可用标准库 `tarfile` 只读打开 gzip 包，按同一目录的 `pathname` 定位 `asset`，不解包、不执行脚本。查 `Facial/Main_Facial/Joy.anim` 和 `Facial/Sub_Facial/` 下的 `Basis_Facial`、`Doya`、`Puku-`、`Surprise`、`Sleepy`。每份文本的 `AnimationClip.m_FloatCurves` 含 231 条曲线，每条只有时间 0 处一个值。按路径 `Body` 去掉属性前缀 `blendShape.`，将 `curve.m_Curve[0].value / 100` 赋给对应键。每次先清零；基准全零。以 Basis 加上各键的加权位移复算，和 Blender 求值逐点相差不到 0.0002 mm。

关键发现是得意和不满**用同一组眉**，分别配轻压的眼与对称闭口笑、外侧上扬的眼与抿成 H 形的嘴和红晕。惊讶并未缩小虹膜，张口也不是圆形。困倦在放松眉与睡眼上再混入约六成压眉、七成压睑及不到四成的负嘴角，因此不能把嘴拉成大八字。开心的抬眉、笑眼、展口和颊色也与样图相符。以上是静态组合，不推断绑定或播放行为。

用正面投影在正 X 侧瞳心附近量上下缘间距，相对于**各自**中性脸归一。参考在 X = 32.7 mm 取上眼线岛（74 点）与下缘岛（17 点）相向边界；月月在 X = 68.87 mm 对 `LIDS` 上下两条边链线性插值。两者拓扑和眼线厚度不同，此比值用于定形，不是像素级匹配。另量唇缝中点到嘴角的高差与口宽之比。用月月自己的曲面复现这些关系，不移植网格、曲线或贴图。

|月月 / 对照|参考眼裂|月月眼裂|保留或调整的信号|
|---|---:|---:|---|
|Calm 平静 / 原貌|—|93.2%|轻收上睑，略低视，细小闭口笑，保留温和感。|
|Happy 开心 / Joy|闭|闭|保留弯起的双眼与展开的笑口，不为贴合参考重做笑容。|
|Smug 得意 / Doya|88%|88.4%|眉头低、眼内侧略压。左右嘴角各高 5.43 mm，约为口宽的 14%，不歪嘴。|
|Surprise 吃惊 / Surprise|120%|120.0%|保持原虹膜大小，微上望 2 mm；口形上缘收平、下方稍展开，约 25.4 × 29.5 mm。|
|Pout 不满 / Puku-|101%|100.3%|与得意共眉，眼尾略上挑；颊红连到鼻梁，闭唇两端收紧，不露口内。|
|Sleepy 困倦 / Sleepy|59%|58.7%|眉线低而平，上睑垂、下缘起，视线下移 2.8 mm；闭口近水平。|

## 月月为什么不能直接调旧键

基准是第 21 帧有驱动的 `vesper-yueyue`，不是去掉驱动的试姿。`Gunner.Head` 有 4,626 点、110 项形态键和 48 条驱动。C+ 的眼距、眼形、面中和眼眶前送与闭眼保护联动；[原有核验](../../art/blender/reed/validation.py)主要覆盖双闭与水平注视。虹膜和高光分岛，睑缘另有回片，实体睫簇又锚在眼线上。刘海遮住部分细眉，眉尾的小变化尤其容易消失。

从中性脸固定[48 个眼缘点](../../art/blender/crescent/check.py)到回片的一一对应，再分别单开旧键、更新依赖图、量对应点最大距离。双闭 0.55 和全闭均在 0.001 mm 内；旧眼键 Angry、Joy、Surprised 各取 0.7 则分别错开约 4.48、14.48、4.16 mm。旧眉 Angry/Sorrow 各取 0.75 穿入脸皮；旧嘴 Fun 取 0.8 上下唇反向约 1.4 mm。整脸旧键还会通过保护驱动改变选定的脸型。故以月月自己的眼缘、睫根、唇缝与口内为约束，保留正常闭眼链，不靠把旧表情混到满值来扩大差异。

## 重建与单张审片

只需已选的 `local/input/vesper-yueyue.blend`。在仓库根目录按[离线约定](build.md)使用 Blender 5.3.x，输出目录须为新的：

```sh
python3 art/blender/check.py
python3 art/blender/build.py vesper-expressions --out local/output/face-study
```

生成 `Vesper-Expressions.blend`，以平静打开。第二个进程[重开检查](../../art/blender/vesper/face_check.py)六种组合及复原，不渲染。调形改 [STUDIES](../../art/blender/vesper/faces.py)，再换新目录重建。试摆时用 `pose_face(scene, 'Smug')` 一次设齐整组，传 `None` 还原。只在候选上操作，不将试摆写回基准。

- `Gunner.Head` 的 `笺 · 睑 / 眉 / 口` 每区单选，配合同组的 `blink` 与 `gaze`。原双闭保留对水平注视的衰减；`rise` 是实际毫米数，正负分别驱动上望、下望，虹膜与高光一起走，全闭归零。[眼缘变形](../../art/blender/vesper/face_eyes.py)同步约束回片和六簇睫根。
- [眉唇](../../art/blender/vesper/face_forms.py)按眉头、峰、尾调高并沿脸重贴。笑口与张口只用原生 Joy、O 的口周和口内位移，再一起调宽度与弧度。眉唇底色、抿唇和晕红沿用原材质的透明路径。

如需复看，以下只出一张 `preview/Pout-3Q.png`，已有同名图会停止。按需换成上表标签；正面用 `quarter=False`。核对原貌时用 `label = "Vesper"`，仍指向已核验的原人物。

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python-expr '
import sys
from pathlib import Path
sys.path.insert(0, str(Path("art/blender").resolve()))
from build import check_inputs, require_background
require_background()
from vesper.faces import MODEL
from vesper.face_review import portrait
base = Path("local/input/vesper-yueyue.blend").resolve()
check_inputs({"vesper-yueyue": base})
folder = Path("local/output/face-study").resolve()
label = "Pout"
portrait(base if label == "Vesper" else folder / MODEL, folder / "preview", label, quarter=True)
'
```

## 看图结论与边界

[单张机位](../../art/blender/vesper/face_review.py)使用原光照、固定姿势、正交正面或 −30° 方位与 4° 俯角。Cycles 24 采样，头肩窗 1080 × 1440 透明 PNG。按[原投影](build.md)的 950 mm 步幅、75° 侧向、117.326 逻辑像素反算，1× 是每毫米约 0.12786 像素，即 576 / 2120 再乘 8 / 17。用同一原图等比缩到 **72 × 96** 和 **144 × 192**，不按脸的包围盒重新放大。细节另取 720 × 720 方窗（左上原点，顶边 501，正面中心 X 540、斜侧 590），缩至 216 × 216。对照用 Lanczos 缩放后铺在 `#e6dfe6` 上，按 100% 看。

正面对照原貌和六种表情；斜侧只对照原貌、开心和不满。开心闭眼与吃惊张口最醒目，不满靠眉眼和红晕、困倦靠上下睑间距，在 1× 仍能辨认。平静与得意最接近，小图先看眉头与眼内侧，不能只看嘴角。修正了闭眼笑露出的亮缝，以及不满时斜侧嘴角露出的口内浅色块。修正后两个方向未见明显穿插或漏光。

重开后核对原键、驱动、法线、UV、内嵌图及其他网格；眼缘对位、睫根和嘴角误差均小于 0.001 mm。另检 15 对上下唇、实体与皮肤接触、相对同等闭眼量的翻面，以及闭眼两机位的 0.2 mm 采样射线。原眼线透明片本就会穿过皮肤；全闭时回片中心扇面仍有折叠，依赖原透明遮罩，不适用于不透明替代材质。结论仅限这六组静态值和所看角度，不保证任意叠加、极限注视或其他视角；小图是按实际比例离线审片，不是桌面实测。
