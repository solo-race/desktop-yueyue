# 桌面模拟进程

`Desktop/` 将一条本地管道会话映射到一个 `Yueyue.Simulation`，不读取时钟、鼠标或窗口。宿主负责测量间隔、投递事件和绘制返回的帧。使用 .NET 10，在仓库根运行：

```sh
dotnet build Desktop -c Release
python3 Desktop/test_protocol.py -v
printf '%s\n' '{"elapsedUs":16667,"area":{"x":0,"y":0,"width":1280,"height":720},"inputs":[{"offsetUs":0,"kind":"Down","x":640,"y":610}]}' | dotnet Desktop/bin/Release/net10.0/Desktop.dll
```

## 请求

标准输入为 UTF-8，每行一个 JSON 对象（换行符 LF 前最多 16 KiB）。字段名区分大小写，以下字段必填，不接受额外或重复字段。

- `elapsedUs`：本次推进的微秒数，整数 0–250000。暂停时不累计时间；允许用 0 单独投递事件。
- `area`：工作区左上角 `x`、`y` 和正值 `width`、`height`。全程使用桌面逻辑像素，向右、向下为正，允许负原点。首行从时间 0 建立模拟，站高 240，默认种子 27，脚下锚点在工作区底边中点；后续每行先应用新工作区，再推进。
- `inputs`：数组，无输入时用 `[]`，最多 64 项。每项含相对本次推进起点的整数微秒 `offsetUs`（0 至 `elapsedUs`，非递减，同刻按数组顺序）、`kind`（`Move`、`Down`、`Up`、`Cancel`、`Leave`）及桌面坐标 `x`、`y`。坐标及工作区边界须为有限单精度数。离开不等于取消抓取；失去抓取时发 `Cancel`。

## 回帧和退出

每次请求后立即向标准输出写入并刷新一行完整的 [Frame](../Yueyue/Model.cs)，没有外层包装。字段名为 camelCase，向量为 `{"x":…,"y":…}`，枚举为原名字符串。示例得到 `step=1`、`activity="Held"`、`feet=(640,720)`。模拟按 60 Hz 固定步长推进；短间隔可能不增加步号，输入仍会生效。`pose.tail` 的点已是桌面坐标，不应再加 `feet`。

宿主逐行请求并等候对应回帧。正常关闭标准输入后进程退出 0。请求无效时向标准错误写入行号和错误摘要，退出 2，不为该行回帧，也不继续处理后续请求。
