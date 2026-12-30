# 离线检查与重建

在仓库根目录用 Python 3.11+ 标准库执行：

```sh
python3 art/blender/check.py
python3 art/blender/build.py --help
```

[静态检查](../../art/blender/check.py)不导入配方，只检查语法、包内引用、入口与文件路径、清单、材质预设和色板。实际重建需要 Blender 5.3.x（含 Cycles、NumPy 和 Blender 的 Python 模块），不能用普通 Python 直接运行配方。

把获准使用的输入放在 Git 忽略的 `local/input/`，按[配方索引](index.yaml)中对应的 `private_inputs` 键命名为 `键.blend`，唯独 `inventory` 用 `inventory.json`。外链贴图与库须保持原相对布局；也可用 `--inputs 目录` 指定整套输入，或重复 `--input 键=路径` 指向原文件。示例：

```sh
python3 art/blender/build.py textiles
python3 art/blender/build.py contour --input st=local/input/ST.blend --out local/output/contour-01
python3 art/blender/build.py reed-shoulder
```

统一用[启动器](../../art/blender/build.py)重建，不单独运行配方步骤。它默认从 PATH 查找 Blender，也接受 `--blender 可执行文件`。启动前只校验一次各基准的哈希及所需清单，重建期间请保持输入不变。

每个步骤在独立后台进程中运行，默认写到新目录 `local/output/配方名/`。目录已存在时改用新 `--out`，不能覆盖。缺输入、哈希不符、依赖或检查失败即停止；检查失败时保留的中间文件不是有效结果。输出含私有几何、贴图或清单数据，全部仅供本地使用。

[配方清单](../../art/blender/catalog.json)指定各阶段的输入、校验哈希与输出。造型选项和验收依据见[建模约定](../memory/models.yaml)。

## 在 Ubuntu 重建 Reed-Shoulder

准备 `local/input/cove.blend` 和第 21 帧 C+ 的 `local/input/inventory.json`，执行：

```sh
python3 art/blender/build.py reed-shoulder --out local/output/reed-ubuntu
```

Cove 中本地追加的对象会保留来源路径（可能含 Windows 盘符），不需要在 Ubuntu 上重建这些目录。配方按文件中保存的路径及出现次数核对来源，仍拒绝缺失数据、实际链接的对象、额外外链及未打包贴图。

成功时第二个后台进程会重开 `Crescent-Arc-Reed-Shoulder.blend`，比对保存前签名并写出 `check.json`。可核对其中的 `sha256` 与本次输出、颈缝误差、眨眼、发束扫掠及 117 组避肩采样；采样姿态不写回文件。这个摘要标识本次候选，不替代清单中已选版本的哈希或人工造型验收。

## Vesper｜恶魔角与书房试装

已选基线是 **Vesper 人物、8 件独立道具、3 个静态试姿和顺裙落座动画**，详见[选型记录](../memory/models.yaml)。私有副本按 `vesper-小写文件名.blend` 存放，例如 `local/input/vesper-yueyue.blend`。以清单中的 SHA-256 识别，不以重建目录或同名文件替换。

只试作人物表情时用 [vesper-expressions](expressions.md#重建与单张审片)；要独立重建 [4D 头部美术基线](profile.md)，用 `vesper-profile`。两者都只需已选人物，不运行完整试装。

试拍[连续点击与拖拽](reactions.md)用 `vesper-reactions`，输入是已选的 **4D 文件本身**。先重开、逐姿检查；连点先看同姿的无袖 / 有袖多角度小图，再单独出片；不走桌宠图集导出。

只需道具时运行第一条，无需人物输入。第二条是完整重建，**已包含**道具；另需 `cove.blend`、`inventory.json`、`crescent.blend` 和 Blender 的 H.264 编码支持。

```sh
python3 art/blender/build.py vesper-props
python3 art/blender/build.py vesper
```

- **单件**：从各自的 `.blend` 追加 `Collection → Vesper | 名称`，移动同名根物体，不必连摄影棚一起载入。`Chair`、`Desk` 落地，`Tower`、`Monitor`、`Keyboard`、`Mouse`、摊开的 `Book` 和合上的 `Volume` 放在承托面上。开合是两件独立模型，不是翻页动画。
- **家具材质**：用 Cycles 查看[胡桃木与黄铜](../../art/blender/vesper/joinery.py)。`preview/Top.png` 看桌面拼板、嵌线和皮面，`Stile.png` 看椅柱与绗缝，`Pull.png`、`Stone.png` 看拉环包浆和镶座中的石榴石。这四张近景在单件配方中也会生成，不改变保存的全景机位。
- **对位**：`props.json` 记录局部包围盒、接触空物体和[组合坐标](../../art/blender/vesper/layout.py)，单位 mm，写入 Blender 位置时除以 1000。月月面朝 −Y，左手在 +X；坐面高 454，桌根在椅前 625，桌面高 735。桌上物品正面朝向月月。以 `seat`、`top`、`page.L`、`key.F`、`palm` 等为动作参考点。
- **人物**：`Yueyue.blend` 保留第 21 帧的 Reed × Lune 试装。[暗红棕角](../../art/blender/vesper/horns.py)与顶发共用发座，根部重新分束。骨节和纵脊由几何塑形，细纹沿角的生长方向。手和肩在身体专用材质中混入与面部相近的绘制光，保留袖口与指间的阴影。不改写上游头颈、服装和鞋履基准。
- **静态试姿**：单椅 `Rest.blend`、阅读 `Read.blend` 和左手键盘、右手鼠标的 `Work.blend` 是独立模型，不是通用骨架，也不替换桌宠图集。
- **复核**：`preview/` 含单件、试装和细节 PNG。长焦后移控制透视，家具镜头用平移保持竖线平行，手部特写单独对焦。看 `Parting`、`Nape` 核对角根与发流，看 `Hands`、`Pages`、`Keys` 核对接触。完整配方在下述动作预览完成后才写 `vesper.json`，记录重开后的角根相交范围、裙边、手指间距、动作末帧误差及视频信息。

### 只重建顺裙落座

动作基线为 `068c3c7` 的独立配方成品 `local/input/vesper-sit.blend`，不是早期试装中的同名动画。重建只生成候选，不覆盖该基线。

准备已选的 `vesper-yueyue.blend`、`vesper-chair.blend` 和 `vesper-rest.blend`，使用带 H.264 编码支持的 Blender 运行：

```sh
python3 art/blender/build.py vesper-sit
```

独立配方从已选人物烘焙动作，只追加已选椅子集合，最后用已选单椅试姿核对末帧。完整 `vesper` 配方则使用同一次重建的人物、椅子和试姿。两者都另存 `Sit.blend`（24 fps，第 1–90 帧，7–79 帧为 73 个烘焙姿态）。

- 看 `preview/Sit.mp4` 的固定全身机位核对重心和落座先后。看 `preview/Sweep.mp4` 的跟手近景（原片第 16–79 帧），从侧后方转到大腿前方；跟拍不写回主相机。
- 对照 `Reach.png`（第 27 帧，双手探到臀后）、`Carry.png`（41，沿髋部向前带动裙料）、`Thigh.png`（57，掌心转向大腿上方）。检查手指是否向掌心微屈、手掌是否贴着裙面移动，以及松手后裙料如何回落。
- 第 23–59 帧双手应持续贴近裙面，相对腰部逐帧向前移动。重开后对 73 个姿态逐一检查手腕和手指的自交、双手与前后腰带飘带的穿插，以及三层裙料与手臂、坐面的穿插。
- 独立配方成功后写出 `sit.json`。其中 `Sit.finger_gap` 从第 7 帧起按左、右手记录每帧手部到三层裙面的最小距离（mm）。`press_frames` 是持续贴近区间，`travel_y` 为相对腰部的前移量，`near_span` 为此区间内距布面不足 6 mm 的手部顶点沿手长方向的跨度。`min_flexion_deg` 在烘焙前按四指关节屈向测量，`rest_delta` 比对末姿各网格顶点。采样检查不代替造型验收。

## 导出 Vesper 桌宠姿态

[桌面版](../ubuntu.md)需要**同一个[已选 4D](profile.md)原件**、顺裙落座和八件道具，见[索引](index.yaml)的 `desktop_sprites.inputs`。下面的 `src` 指向该原件；若已有同一文件的私有副本，可改为 `local/input/vesper-4d.blend`。其余九个输入按 `键.blend` 放入 `local/input/`。不要求原始人物、三个静态试姿、参考模型或审片视频。不要拿新存盘的复建模型代替指定哈希。

**已有完整九组的情况**：保留原目录。只需指定 `src` 和 `blender`，跳到[互动局部片](#互动局部片)，不用生成反应模型、重渲身体或接触片。

**先查接触，再审片。** 在仓库根用同一个 Bash 会话；`out` 必须是新目录，不在输入目录内。若从 PATH 启动，改用 `blender=blender`。

```sh
set -e
src=local/output/vesper-profile-20261225-0655/revision-4d/Vesper-Profile.blend
out=local/output/vesper-motion
blender=/snap/blender/current/blender
test ! -e "$out"
python3 art/blender/check.py
python3 art/blender/vesper_sprites.py check-desk --profile "$src" --blender "$blender"
python3 art/blender/build.py vesper-reactions --input "vesper-4d=$src" --out "$out/model" --blender "$blender"
```

`check-desk` 只在 Blender 后台[检查几何](../../art/blender/vesper/desk_check.py)，不渲染、不接受输出或复用目录。它核对原起坐与两种组合的净空、垂手和坐稳接缝、循环及倒序取样，再逐姿检查 296 个样本的鞋底、手腕、袖口、裙面和道具关系。夹页时两个指腹须在纸的两面；敲键时核对键位、压下与离键，并检查抬头朝向。输出距离单位 mm，腕角单位度。只测指定网格和采样拍，不保证所有表面在任意时刻都无自交。

单独复核原活动时，可用[同一套动作](../../art/blender/vesper/desk.py)低采样看关键帧和短回放。导出器校验 4D 后将它传入 `Take(inputs)` 的人物槽 `vesper-yueyue`，清单仍记 `vesper-4d`。按 60 Hz 的局部拍调用 `take.pose(clip, tick)`，再用 `take.table.show(item, take.away, chair=True)` 摆上整组。平时取 `item = take.item`；伸腰分别用 `Book` 和 `Computer`，先把翻页或敲键取到第 0 拍，再取伸腰姿态。退让时须扩幅，不能按人物画布裁掉桌脚。

看翻页第 24、52、96 拍的夹页、过脊和松指衔接；看 F、J、D、K 依次受力、双手回悬和抬头；从双侧看抬臂、停留与落臂，特别检查腋下、折腕、袖口、裙面、鬓发和角。

### 复用与导出

普通姿态直接用 `--profile` 指向 4D。反应使用同一原件 `--source` 和刚才生成并重开的 `--model` **目录**，其中 `Vesper-Reactions.blend` 保留中性待机、六组表情和特殊眼部控制。五组反应必须共用这一个文件，不能各自重建后拼接。两种导出器都支持 `--inputs 目录` 指定道具等输入。

```sh
for part in travel rest gesture desk portrait; do
  python3 art/blender/vesper_sprites.py "$part" --profile "$src" \
    --blender "$blender" --out "$out/layers/$part"
done
for part in fold walk read work drag; do
  python3 art/blender/reaction_sprites.py "$part" --source "$src" --model "$out/model" \
    --blender "$blender" --out "$out/layers/$part"
done
```

也可在完整导出前用[反应导出器](../../art/blender/reaction_sprites.py)单独复核：不传 `--out` 就逐姿求值检查、不渲染；要看小图可像下面这样按片名和从零起的片内索引抽样。终端打印对应的去重图片编号。抽样目录没有可用于打包或续算的记录。

```sh
python3 art/blender/reaction_sprites.py read --source "$src" --model "$out/model" \
  --blender "$blender" --out "$out/proof-read" \
  --sample Smile 21 --sample Bookmark:44:-1 14 --sample Bookmark:44:1:Shake 51
```

**中断后**，对中断的那一组沿用原参数，另加 `--reuse 原组目录`，把 `--out` 换成另一套新目录下的同名组。两种导出器都按 `progress.jsonl` 核验并复制已完成的姿态；组别、输入、Blender 构建、`art/blender/` 下全部 Python 源码以及反应组的模型哈希都须一致。椅子和桌具底图会重绘。其他已完成且匹配的组可原样复制到新父目录。校验失败就停止，不在原目录续写或修改校验记录。旧人物的像素不能混用；[普通导出器](../../art/blender/vesper_sprites.py)不带 `--profile` 的历史导出及 `rest --reuse-sit` 仅用于复核旧版。

### 互动局部片

[局部导出器](../../art/blender/vesper/portrait.py)在已选 4D 的原机位上只补变化区域，保留原脚印。共 1,600 张，不另出身体、眼片或手书接触片，不保存场景。坐姿的阅读微笑、办公点头和连点后的停步回望仍用原反应组。

|底图|补拍内容|替换区（左、上、宽、高）|
|---|---|---|
|正面站姿|左右歪头、抬头、点头各 8 姿；`SoftSmile` 用 `Calm` 闭口浅笑，8 档幅度加峰值半闭和全闭，眨眼不收回嘴角。|112, 0, 208, 240|
|正面站姿|[挥手](../../art/blender/vesper/wave.py)抬左臂 32 姿、向外摆 16 姿；手掌朝前，四指展开，指尖低于眼睛。保留原眼区，可独立眨眼。|128, 120, 256, 240|
|双向行走|起步、匀速与左右收脚去除共用端点后每向 151 姿。每个底图各补 5 档 `Glance`，转向镜头最多 24°，发梢、颈缝与该步相的肩线匹配。|112, 0, 208, 260|

已有原九组时，先检查极姿，再导出正式局部片。若已有原 36 张的完整 `portrait`，可在**正式导出**一行加 `--reuse-front 原目录`：核对 4D 基准、片序、裁幅、逐图记录和校验值，复制不变的 32 张歪头、抬头与点头，余下补拍 1,568 张。不会沿用旧笑容。中断续拍的 `--reuse` 仍需同配方及相同的复用来源。都要用新输出目录。上节已全套导出过新 `portrait` 的不必再拍，用下面的 `control` 和最后一条命令核对 `"$out/layers/portrait"` 即可。

```bash
set -e
reference=local/output/runtime-20261226T142812Z/complete
proof=local/output/portrait-proof
portrait=local/output/vesper-portrait
test ! -e "$proof"
test ! -e "$portrait"
for mode in slots control; do
  python3 art/blender/vesper_sprites.py portrait --profile "$src" --blender "$blender" \
    --out "$proof/$mode" --sample-portrait "$mode"
done
gjs -m Desktop/tests/portraits.js "$reference" "$proof/slots" "$proof/control"
python3 art/blender/vesper_sprites.py portrait --profile "$src" --blender "$blender" --out "$portrait"
gjs -m Desktop/tests/portraits.js "$reference" "$portrait" "$proof/control"
```

两组各 9 张：浅笑睁眼与闭眼、抬手途中和挥手两端、起步与两向过脚及收步。`slots` 为局部试拍，`control` 为同姿独立整幅对照，都只写 `samples.json` 和 PNG，不能打包。导出时核对颈缝与闭唇（0.001 mm）、服装和姿态、活动顶点前后投影。手臂另查腕肘、袖口、掌向及指腹。头片从 (80, 0) 起渲染 272 × 288，手臂从 (80, 80) 起渲染 352 × 336，打包时丢弃降噪余量。替换区含角、鬓发、袖口移开后露出的背景，活动顶点须留 4 px。

[对照脚本](../../Desktop/tests/portraits.js)逐片检查内缩 3 px 以外的 alpha 与对应底图一致。九种试拍和独立对照的合成轮廓一致，复用的下半身与对应步相逐通道一致。Blender 5.3.1 实拍用 GDK/Cairo 缩放到站高 240 / 480 后，整幅预乘 8 位通道最大差 4 / 8。原始站高 510 下两种浅笑各有一个像素 (178, 247) 差 12，位于替换区下方；保留原身体，不把独立重算光照的差异算作[打包解码损失](../performance.md#互动局部片与陪伴回放)。

### 4D 保持段与逐张对照

默认只复用本次导出中已经过校验的图，不改帧号和停留时间。点触 29 姿与顺裙前 6 帧只复用各自固定机位的四张眼片（顺裙用第 7 帧，不延伸到第 8 帧）。身体、指尖仍逐姿生成。翻页 84–90 拍、抬头 38–50 拍在原动作内各自保持；撤手扶桌还须[匹配完整表情、视线、手腕与头部姿态](../../art/blender/vesper/desk_reactions.py)。保持整姿时连同接触片复用。仍逐姿求值、读取透明度、重算命中与投影，逐号写校验。**加 `--no-holds` 退回逐张独立渲染**，续算时同样要保持此选项一致。

先用原九组目录 `reference` 和同一 `model` 复核所有涉及的 59 姿。以下在 Bash 运行，`proof` 须为新目录；`--sample-holds` 只生成 PNG 和稀疏坐标 `samples.json`，不能打包或续算：

```bash
set -e
reference=local/output/runtime-20261226T142812Z/complete
model=local/output/runtime-20261226T142812Z/model
proof=local/output/holds-proof
test ! -e "$proof"
gjs -m Desktop/tests/holds.js "$reference"
for mode in full held; do
  flags=(--sample-holds --blender "$blender")
  if [[ $mode == full ]]; then flags+=(--no-holds); fi
  for part in gesture rest desk; do
    time python3 art/blender/vesper_sprites.py "$part" --profile "$src" \
      "${flags[@]}" --out "$proof/$mode/$part"
  done
  time python3 art/blender/reaction_sprites.py work --source "$src" --model "$model" \
    "${flags[@]}" --out "$proof/$mode/work"
done
gjs -m Desktop/tests/holds.js --samples "$reference" "$proof/held" "$proof/full"
```

按 Blender 成功保存的 `Saved:` 行计独立渲染，不按输出文件计。小样 270 → 60 次。核对 210 张复用图与来源文件字节一致，投影与原片一致。原片内替换和同机重绘 A/B 分别要求 8 位直通 alpha 完全相同、每张至多 16 个像素 RGB 相差 1。超限须查明原因，不能调高容差。

配对测试还逐一比对两轮各 270 张图与历史原片，要求 alpha 相同、RGB 最大差 1，分别报告相差的像素数和超出 16 个像素的图。省略最后的 `"$proof/full"` 可做更严格的跨次诊断，直接对历史原片执行同一 16 像素门槛；它同时计入了**重新渲染同一姿态**的波动，不能单独归因为复用。

实测使用 i7-7700K、Blender 5.3.1 CPU，按同机配对命令计独立进程墙钟，含加载和逐姿检查，不是全套导出时间：

|59 姿抽样|独立次数 → 保持段次数|独立秒 → 保持段秒|
|---|---:|---:|
|点触 29 姿|145 → 33|248.79 → 116.84|
|顺裙 7 姿|35 → 11|72.29 → 43.18|
|桌前 11 姿|66 → 12|128.55 → 39.38|
|工作 12 姿|24 → 4|102.93 → 61.86|
|合计|270 → 60|552.56 → 261.26|

两组导出与配对检验均退出 0。原片内、重绘配对各有 108/210 张完全相同，余下合计分别有 229、255 个像素 RGB 相差 1（共 6,805,248 像素），alpha 和手部接触一致。用两组全部输出对照历史原片分别有 322、495 个像素相差 1。历史单边诊断退出 1：桌前第 101 图有 17 个像素相差 1；独立重绘的来源图 100 本身也有 17 个，未放宽配对门槛。对 247 组合成（含四种眼片、椅子或桌具）作预乘双线性缩放，站高 240 / 480 配对偏差峰值均为 1，alpha 不变。顺裙第 8 帧即使眼部投影仍相同，眼片已有数百像素偏差，不复用。

原九组保存日志与 7,776 张 PNG 逐一对应；各进程最后一次保存的时间戳之和 37,361.68 秒，不是本次重渲墙钟。默认配方完整新导出按已验证区间推算 **7,566 次**，少 210 次（136 张眼片、9 × 6 张普通桌前、10 × 2 张工作反应），仍交付 7,776 张图。没为推算重渲其余数千张，也没用新拍替换原资产。局部烘焙第二种外观见[阅读分层试验](layers.md)，不计入此数。

### 普通姿态与反应

- `travel`：从保留角冠和鞋袜的已选人物导出 459 组站姿和双向步态。沿用[原有步法](#身体和衣发共用的姿态)，不再打包坐地试姿。
- `rest`：[接步和起坐](../../art/blender/vesper/desktop.py)共 90 组。11 个换脚姿态连接正面和斜侧垂手站姿。起坐第 1–6 帧从垂手过渡到伸手顺裙，第 7–79 帧直接读取原片的 73 个绝对形态键，第 79–90 帧共用末姿。只在比对原片时临时关闭活头部的 4D 深度和釉色，允许误差 0.001 mm；出图前恢复。椅子仅导出一张透明 `chair.png`，椅脚、座框、靠背和顶饰用同一机位投影。
- `gesture`：[双臂动作](../../art/blender/vesper/point.py)使用人物原骨架，左手抬起点触，右臂稍后随动，袖口跟随骨骼。30 fps，第 0、32 帧共用斜侧垂手站姿，19–20 帧指腹接触，18 和 21 帧姿态相同，实际另导出 29 组。`tip` 取自食指末节蒙皮求值后的指腹表面点。只导出人物和坐标；Token、粒子、银线与椅子的显现由[桌面绘制端](../../Desktop/gnome/spell.js)按[模拟事件](../desktop-protocol.md#自主休息与起坐)生成。
- `desk`：[按 30 fps 取样](../../art/blender/vesper/workbench.py)，只存两种伸手各 29 姿、翻页 60、交错敲键 48、抬头 41、伸腰 89。[打包](../../Desktop/pack.js)后新增索引 578–873。伸手两端引用坐稳和对应循环首姿，退手逆放；抬头两端引用敲键首姿，伸腰两端引用垂手站姿。[半小时活动](../desk-activities.md)复用这些片段，不烘焙整个时段、尾巴或魔法。

另有 57 条可寻址的反应序列，共 2,951 个去重姿态。按[模拟回帧](../desktop-protocol.md#情绪与打扰)选择片段与相位，不播放试拍视频、不另计播放时间。

|组|独立姿态|接回原动作的方法|
|---|---:|---|
|[fold](../../art/blender/vesper/grip_reactions.py)|345|按打扰侧反向转头，左右两套抱胸都从正面站姿起落。|
|[walk](../../art/blender/vesper/walk_reactions.py)|662|按行进方向和实际支撑相位逐拍减速、落脚、再起步；若已到终点，只在双脚站稳后回望。|
|[read](../../art/blender/vesper/desk_reactions.py)|1,116|正文行内微笑用 Calm，不用 Happy。被打扰时保留摊开或翻页第 0、24、44、64、84、104 拍的手和纸，按打扰侧抬眼。|
|[work](../../art/blender/vesper/desk_reactions.py)|320|得意用 Smug，在最后一次检查屏幕时点头。撤手扶桌另接四个键程交界和抬头中段，先看回屏幕再把双手放回键盘。|
|[drag](../../art/blender/vesper/grip_reactions.py)|508|首次猛拽后沿用挣扎节拍，按力度选六档；脱力按横向滞后和纵向起伏选 9 × 5 姿态，不循环踢腿。宿主绕肩点倾斜身体。松手段 `Release` 以 `Limp[22]` 和 `Tug[0]` 为首尾，只另采 10 姿。|

前四组受扰时可在各自的保持姿势中插入[主动摇头](../../art/blender/vesper/refusal.py)，各 90 帧、30 fps。空瞳在全闭时交接，保持原来的抱臂、脚印、纸页或桌面支撑，不借用拖拽的脱力姿态。

### 打包与对位

[打包](../../Desktop/package.py)时用 `--sprites "$out/layers"` 指向十组的共同父目录；独立补拍时改用 `--sprites "$reference" --portrait "$portrait"`。每组都须有最终的 `motion.json`、`progress.jsonl` 及对应图像，不用符号链接。核对清单基准、五组反应共享的 `rig`、坐标及逐图校验记录；默认按块读身体、眼片和互动局部片，只映射家具与接触片；给打包命令加 `--raw` 则回到整套普通与反应两份像素映射。两者都不加载 Blender 模型。

全身图和椅子均为 432 × 576 RGBA，落脚锚点为 (216, 562)，保持步幅不变并给角尖留空。874 个普通姿态各有四张 128 × 80 眼部裁片。反应全身图逐张检查透明边缘和大小（小于 1 MiB），自带随头转动的眼神和眼睑，不能再盖普通眼片。起坐期间固定 30° 斜侧机位与 4° 俯角；身体、椅子、尾根和鼠标区域共用这一坐标系。尾巴依旧实时绘制。只在本机使用透明图和导出记录，不保存对输入场景的改动。

`Desk.png`、`Book.png`、`Computer.png` 分别是空桌、桌与两本书、桌与台式电脑四件。三图按相同像素密度扩幅到 640 × 640，左上补 (104, 32)，打包时按原图坐标 (30, 237) 共裁 474 × 339。原配方的让位量和清单中的 `slide` 仅供复核原导出；[桌面运行时](../desk-activities.md#固定桌具与遮挡)在坐稳后才按使用位置显形，不施加位移。合书复用最后一次翻页手势、空桌和同片合卷，不需另导出身体或粒子。

普通桌前归位的 173 姿另有 `编号-contact.png`：用人物遮罩渲染活动页、键帽和指间可见的桌具，替换前景原图 (96, 304) 起的 208 × 80 区域，含透明处；不要把裁片叠在静态纸页上。阅读微笑、停页、工作点头沿用当拍的裁片；只有撤手扶桌及其摇头使用对应的新裁片。身体保留完整，拎起时可独立显示。用[连续动作预览](../ubuntu.md#连续动作预览)的 `desk` 模式对照桌前合成，`reactions` 模式用合成输入复核模拟触发与恢复。离屏预览不代替桌面实测或新组合的造型验收。

## Reed × Lune 独立试装

以下是早期独立试装与坐地动作的复核方法，输出不用于当前桌面包。

Reed 配方只负责头颈和发束，不能把赤脚的候选直接当成完整造型。另需已校验的 `local/input/crescent.blend`。在仓库根执行：

```sh
python3 art/blender/build.py lune-shoes
python3 art/blender/sprites.py --candidate local/output/reed-ubuntu \
  --lune local/output/lune-shoes/Lune-shoes.blend --out local/output/reed-motion
```

[导出器](../../art/blender/sprites.py)默认使用上述路径，也接受 `--blender 可执行文件`。它核对 Reed 候选和同目录 `check.json` 的 SHA-256，重开检查独立的 Lune 鞋袜，再在第 21 帧试穿。保留选定的 `veil` 厚度和 3% 收口。输出必须是 `local/output/` 下、候选目录以外的新目录。失败时不得使用残留文件。

Lune 重开检查直接读取求值网格的面角、边和三角形，不在 Blender 5.3.1 后台把整套试装转为 BMesh。检查仍包括面面积、共边方向、袜口边界、鞋件有向体积和鞋带孔洞。

[坐地试姿](../../art/blender/reed/seated.py)只处理内存里的求值副本：膝踝分段屈曲，鞋与足部一起转动，双腿并拢偏向一侧，三层裙摆向两边铺开，袖口、手和长发随之调整。正交相机略微俯视，按鞋底投影对齐地面。这是桌宠正面试姿，不保存场景，不替代静态试装或原模型验收。

[动作导出](../../art/blender/reed/atlas.py)用 Cycles 逐姿态渲染，CPU 上可能需要数小时。正常结束才有 `motion.json`。中断后可用 `--reuse local/output/reed-motion --out local/output/reed-motion-02`，其余参数不变。它读取原目录的 `progress.jsonl`，核对模型、Blender 构建、配方源码及已完成的每组图片和坐标，再复制到**新目录**续算。文件缺失或校验失败即停止；不能把残缺的输出交给桌面。

491 个姿态共 2,455 张 8 位 RGBA PNG。每个编号对应一张 432 × 576 全身图和四张 128 × 80 眼部裁片（`-half` 半闭、`-blink` 闭眼、`-left` 和 `-right` 按屏幕方向）。原点在左上，地面锚点为 (216, 537)。`motion.json` 的 `clips` 按相位给出编号，`poses` 保存眼部裁片原点、肩中点、尾根、左右鞋底支点及保守的命中矩形。鞋底项为投影 x、y 和离地毫米数，坐姿不作步态支撑。裁片在缩放前替换完整矩形，不把两双眼睛混合。

正面有 33 档完整姿势，从站立到坐地，起身逆放。两侧各自求解转出、起步、循环、两种收步和转回。除循环不重复首帧外，其他序列包含首尾，接缝引用同一张图。所有图片和进度记录只用于本机，不提交或分发；桌面运行不需要 Blender 或 Python。

循环按**位移**而非图片编号取样。两侧共用 `clips.StrideTicks`，每项为匀速一拍的 1/24，整圈为 1,728。除了 72 个匀速整拍，还按 12 拍匀加减速的累计位移，在起步和两种刹停处各补 11 个姿态（`i²`、`864−i²`、`1728−i²`，i 为 1 到 11）。每个方向共 105 张，用同一套关节和裙发变形重新渲染，不在桌面混合相邻帧。

### 身体和衣发共用的姿态

[试装场景](../../art/blender/reed/stage.py)始终从第 21 帧的原位求值，不把上一张的变形叠到下一张。世界单位为毫米，+X 为穿着者左侧，−Y 为前方，+Z 向上。保留头骨、睫毛和两个发座的联动。静止时收拢双肘、放松前臂、略抬下巴；坐下时转腕，让双手落向裙面。袖口、花边、掌指和对应的皮肤经过同一肩肘腕变换。

- [脚步](../../art/blender/reed/gait.py)按 [姿态协议](../desktop-protocol.md#侧身与脚步)驱动左右两套鞋袜。转出分两次换重心，承重脚绕前掌转 15°，腾空脚转 60°。转回重新求解，不能镜像或把转出倒放。侧面取 ±75°，两步前进 950 mm，正交投影约为 117.326 逻辑像素。先固定鞋底材料点，再求膝踝。换支点只在平踏或腾空时进行。
- [上身](../../art/blender/reed/gesture.py)在转身时由头颈领先，肩、髋跟进。眼神仍独立。手臂与同侧腿反相，匀速时手腕落后肩约 50 ms。起步与两种收步在过脚位衔接，额外的摆臂量和摆速在接缝处都降到零，避免手先甩出去再突然停住。
- [裙摆和长发](../../art/blender/reed/drape.py)用离线姿态场，不是实时布料模拟。三层裙共用腰线，下摆落后约 135 ms，前片只在对应膝盖前移时抬起。鬓发、后发末端分别落后约 170、270 ms，收步时回落。
- [几何检查](../../art/blender/reed/motion_check.py)比较双向 18 处动作连接，检查颈缝、可动发束与头面、衣袖和身体、手袖与裙、腿袜与裙的相交。站走时另查鞋底高度、支撑、裙层接缝和被裙遮住的腿部截面。采样验证不等于全身任意角度无穿插。目检要看手指距裙面、摆臂极值、转身时两脚换位及长发收势。
