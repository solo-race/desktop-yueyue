# 月月 · Ubuntu GNOME Wayland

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
