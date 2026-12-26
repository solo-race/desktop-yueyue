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

[桌面版](../ubuntu.md)使用已选人物、顺裙落座和八件道具，不读取三个静态试姿。按[索引](index.yaml)的 `desktop_sprites.inputs` 准备十个 `键.blend` 文件，放入 `local/input/`。不重建人物、道具或起坐原片。

**先查接触，再审片。** 执行 `python3 art/blender/vesper_sprites.py check-desk`。该命令只在 Blender 后台[检查几何](../../art/blender/vesper/desk_check.py)，不渲染、不接受输出或复用目录。它核对原起坐与两种组合的净空、垂手和坐稳接缝、循环及倒序取样，再逐姿检查 296 个样本的鞋底、手腕、袖口、裙面和道具关系。夹页时两个指腹须在纸的两面；敲键时核对键位、压下与离键，并检查抬头朝向。输出距离单位 mm，腕角单位度。只测指定网格和采样拍，不保证所有表面在任意时刻都无自交。

正式导出前，用[同一套动作](../../art/blender/vesper/desk.py)低采样看关键帧和短回放。对已校验的输入创建 `take = Take(inputs)`，按 60 Hz 的局部拍调用 `take.pose(clip, tick)`，再用 `take.table.show(item, take.away, chair=True)` 摆上整组。平时取 `item = take.item`；伸腰分别用 `Book` 和 `Computer`，先把翻页或敲键取到第 0 拍，再取伸腰姿态。退让时须扩幅，不能按人物画布裁掉桌脚。

看翻页第 24、52、96 拍的夹页、过脊和松指衔接；看 F、J、D、K 依次受力、双手回悬和抬头；从双侧看抬臂、停留与落臂，特别检查腋下、折腕、袖口、裙面、鬓发和角。

### 复用与导出

**只增加桌前动作时**，从符合基准的完整导出原样复制前三组，保持原 578 姿的编号、图像和记录。下例的 `src` 指向含这三组的目录，`out` 必须不存在：

```sh
src=local/output/vesper-motion
out=local/output/vesper-study
mkdir "$out" &&
  cp -R "$src/travel" "$src/rest" "$src/gesture" "$out/" &&
  python3 art/blender/vesper_sprites.py desk --out "$out/desk"
```

**没有可复用片源时**，按需分别导出四组：

```sh
python3 art/blender/vesper_sprites.py travel
python3 art/blender/vesper_sprites.py rest
python3 art/blender/vesper_sprites.py gesture
python3 art/blender/vesper_sprites.py desk
```

[导出器](../../art/blender/vesper_sprites.py)支持 `--inputs 目录`、`--blender 可执行文件` 和 `--out 新目录`。默认分别写到 `local/output/vesper-motion/` 下的同名子目录。中断后在相同输入、Blender 构建和配方源码下用 `--reuse 原子目录 --out 新子目录`，按 `progress.jsonl` 核验并复制已完成的姿态；桌具底图会重绘。不要在原目录续写或修改校验记录。

- `travel`：从保留角冠和鞋袜的已选人物导出 459 组站姿和双向步态。沿用[原有步法](#身体和衣发共用的姿态)，不再打包坐地试姿。
- `rest`：[接步和起坐](../../art/blender/vesper/desktop.py)共 90 组。11 个换脚姿态连接正面和斜侧垂手站姿。起坐第 1–6 帧从垂手过渡到伸手顺裙，第 7–79 帧直接读取原片的 73 个绝对形态键，第 79–90 帧共用末姿。独立眼神裁片所需的活头部先与原片核对，允许误差 0.001 mm。椅子仅导出一张透明 `chair.png`，椅脚、座框、靠背和顶饰用同一机位投影。
- `gesture`：[双臂动作](../../art/blender/vesper/point.py)使用人物原骨架，左手抬起点触，右臂稍后随动，袖口跟随骨骼。30 fps，第 0、32 帧共用斜侧垂手站姿，19–20 帧指腹接触，18 和 21 帧姿态相同，实际另导出 29 组。`tip` 取自食指末节蒙皮求值后的指腹表面点。只导出人物和坐标；Token、粒子、银线与椅子的显现由[桌面绘制端](../../Desktop/gnome/spell.js)按[模拟事件](../desktop-protocol.md#自主休息与起坐)生成。
- `desk`：[按 30 fps 取样](../../art/blender/vesper/workbench.py)，只存两种伸手各 29 姿、翻页 60、交错敲键 48、抬头 41、伸腰 89。[打包](../../Desktop/pack.js)后新增索引 578–873。伸手两端引用坐稳和对应循环首姿，退手逆放；抬头两端引用敲键首姿，伸腰两端引用垂手站姿。[半小时活动](../desk-activities.md)复用这些片段，不烘焙整个时段、尾巴或魔法。

若只改预备和施法双臂，且基准、机位、材质和顺裙未变，可从完整的 Vesper 导出复用 `travel`，并用 `rest --reuse-sit` 核对来源、帧序、椅子投影和图像校验记录。这样只渲染 11 个换脚姿态、6 个衔接姿态和 29 个手势姿态。下面假设原组在 `local/output/vesper-motion`，目标父目录尚不存在：

```sh
mkdir local/output/vesper-arms && cp -R local/output/vesper-motion/travel local/output/vesper-arms/
python3 art/blender/vesper_sprites.py rest --reuse-sit local/output/vesper-motion/rest --out local/output/vesper-arms/rest
python3 art/blender/vesper_sprites.py gesture --out local/output/vesper-arms/gesture
```

若中途续算 `rest`，除 `--reuse` 外还要保留同一个 `--reuse-sit` 来源。上述三组仍需配齐与垂手、坐稳接缝一致的 `desk` 组。

### 打包与对位

打包时用 `--sprites` 指向四组的共同父目录；每组都须有最终的 `motion.json`、`progress.jsonl` 及对应图像，不用符号链接。

全身图和椅子均为 432 × 576 RGBA，落脚锚点为 (216, 562)，保持步幅不变并给角尖留空。每个身体姿态另有四张 128 × 80 眼部裁片。起坐期间固定 30° 斜侧机位与 4° 俯角；身体、椅子、尾根和鼠标区域共用这一坐标系。只在本机使用透明图和导出记录，不保存对输入场景的改动。

`Desk.png`、`Book.png`、`Computer.png` 分别是空桌、桌与两本书、桌与电脑四件。三图按相同像素密度扩幅到 640 × 640，左上补 (104, 32)，打包时按原图坐标 (30, 237) 共裁 474 × 339。站立时桌具退让 600 mm，坐稳后余 180 mm，抬腕后归位。

归位的 173 姿另有 `编号-contact.png`：用人物遮罩渲染活动页、键帽和指间可见的桌具，替换前景原图 (96, 304) 起的 208 × 80 区域，含透明处；不要把裁片叠在静态纸页上。身体保留完整，拎起时可独立显示。用[连续动作预览](../ubuntu.md#连续动作预览)的 `desk` 模式对照 1×、2× 合成，离屏预览不代替桌面实测。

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
