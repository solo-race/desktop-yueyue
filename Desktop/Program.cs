using System.Text.Json;
using System.Text.Json.Serialization;
using Yueyue;

bool requestDetection = args is ["--detect-work", ..];
var mode = requestDetection ? args[1..] : args;
if (mode is not ([] or ["--live"] or ["--live", _]))
{
    Console.Error.WriteLine("用法：Desktop [--detect-work] [--live [记忆文件]]");
    return 2;
}
bool detectWork = requestDetection && OperatingSystem.IsLinux();
TimeSpan nextProbe = TimeSpan.Zero;
var live = mode.Length == 0 ? null : new LiveSession(mode.Length == 2 ? mode[1] : null);
var json = new JsonSerializerOptions
{
    PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
    IncludeFields = true, // Vector2.X / Y
    AllowDuplicateProperties = false,
    UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow,
    RespectRequiredConstructorParameters = true,
    RespectNullableAnnotations = true,
    Converters = { new JsonStringEnumConverter() }
};

using var pipe = new BufferedStream(Console.OpenStandardInput());
var line = new byte[16 * 1024];
var events = new Input[64];
var obstacles = new Workspace[Simulation.MaxObstacles];
Simulation? simulation = null;
// 管道最多一帧在途。再抓只认本工作区最近两次回帧的锚点，不能由输入指定脚位。
Pick? last = null, previous = null;
long number = 1;
try
{
    while (ReadLine(pipe, line, out int length))
    {
        var request = JsonSerializer.Deserialize<Request>(line.AsSpan(0, length), json);
        if (request.ElapsedUs is < 0 or > 250_000 || request.Inputs.Length > events.Length ||
            request.Scene?.ProtectedAreas.Length > obstacles.Length)
            throw new ArgumentException();

        var area = request.Area;
        var workspace = area.AsWorkspace();
        var elapsed = TimeSpan.FromMicroseconds(request.ElapsedUs);
        if (simulation is null)
            simulation = live?.Start(workspace, elapsed) ?? new Simulation(workspace, 240);
        else
        {
            simulation.SetWorkspace(workspace);
            live?.SyncClock(simulation, elapsed);
        }

        // 布局保护先于输入，首帧、恢复旧桌和零时长换窗也不例外。缺省场景不沿用旧坐标。
        var scene = request.Scene;
        var regions = scene?.ProtectedAreas ?? [];
        for (int i = 0; i < regions.Length; i++) obstacles[i] = regions[i].AsWorkspace();
        simulation.SetWindows(obstacles.AsSpan(0, regions.Length), scene?.Focus?.AsWorkspace());

        // 每个偏移都相对同一帧起点；Advance 校验时间顺序、区间和有限坐标。
        var batch = events.AsSpan(0, request.Inputs.Length);
        for (int i = 0; i < batch.Length; i++)
        {
            var sample = request.Inputs[i];
            var kind = sample.Kind switch
            {
                "Move" => Pointer.Move,
                "Down" => Pointer.Down,
                "Up" => Pointer.Up,
                "Cancel" => Pointer.Cancel,
                "Leave" => Pointer.Leave,
                _ => throw new ArgumentException()
            };
            Pick? pick = null;
            if (sample.PickStep is long step)
            {
                pick = last?.Step == step ? last : previous;
                if (kind != Pointer.Down || pick?.Step != step || pick?.Area != area)
                    throw new ArgumentException();
            }
            batch[i] = new(simulation.Elapsed + TimeSpan.FromMicroseconds(sample.OffsetUs),
                kind, new(sample.X, sample.Y), pick?.Feet);
        }
        // 指针从身边移到本体时，首个真实 Move 会在事件时刻接管观察。
        // 这里若先按停采处理，就会打断刚建立的对视，直到下次冷却结束。
        if (scene?.Cursor == null && (batch.IsEmpty || batch[0].Kind != Pointer.Move))
            simulation.SamplePointer(null);
        // 重放提示覆盖本段。实机在段末才知道的信号只影响下一段，暂停时不轮询。
        if (!detectWork) simulation.WorkHint = request.WorkHint;
        simulation.Advance(elapsed, batch);
        // 指针是发请求时才采到的点，不是整段时间都停在这里，也不是拖拽 Move。
        if (scene?.Cursor is { } point) simulation.SamplePointer(new(point.X, point.Y));
        var frame = simulation.State;
        previous = last;
        last = !frame.Hidden && frame.Activity is Activity.Held or Activity.Falling or Activity.Sliding
            ? new(frame.Step, area, frame.Feet) : null;
        if (detectWork && simulation.Elapsed >= nextProbe)
        {
            // 已选定的活动、走动休息和续做都不消费提示，不必在这半小时反复查进程。
            simulation.WorkHint = frame.Plan.Intent is not (Intent.Read or Intent.Work) && WorkSignal.Detect("/proc");
            nextProbe = simulation.Elapsed + TimeSpan.FromSeconds(30);
        }
        live?.Save(simulation);
        Console.WriteLine(JsonSerializer.Serialize(frame, json));
        Console.Out.Flush();
        number++;
    }
    if (simulation is not null) live?.Save(simulation, closing: true);
    return 0;
}
catch (Exception e) when (e is JsonException or ArgumentException)
{
    Console.Error.WriteLine($"Desktop: 第 {number} 行请求无效，请检查 JSON 格式、大小、工作区与输入时间或坐标。");
    return 2;
}

// 先限制管道上的字节数，再解析 JSON；不为缺少换行的输入无限分配。
static bool ReadLine(Stream stream, Span<byte> buffer, out int length)
{
    length = 0;
    while (true)
    {
        int b = stream.ReadByte();
        if (b < 0) return length > 0;
        if (b == '\n') return true;
        if (length == buffer.Length) throw new ArgumentException();
        buffer[length++] = (byte)b;
    }
}

[method: JsonConstructor]
readonly record struct Request(int ElapsedUs, Area Area, Sample[] Inputs, bool WorkHint = false, Scene? Scene = null);
sealed record Scene(Area[] ProtectedAreas, Area? Focus = null, Point? Cursor = null);
[method: JsonConstructor]
readonly record struct Point(float X, float Y);
[method: JsonConstructor]
readonly record struct Area(float X, float Y, float Width, float Height)
{
    public Workspace AsWorkspace() => new(X, Y, Width, Height);
}
[method: JsonConstructor]
readonly record struct Sample(int OffsetUs, string Kind, float X, float Y, long? PickStep = null);
readonly record struct Pick(long Step, Area Area, System.Numerics.Vector2 Feet);
