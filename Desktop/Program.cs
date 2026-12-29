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
Simulation? simulation = null;
// 管道最多一帧在途。再抓只认本工作区最近两次回帧的锚点，不能由输入指定脚位。
Pick? last = null, previous = null;
long number = 1;
try
{
    while (ReadLine(pipe, line, out int length))
    {
        var request = JsonSerializer.Deserialize<Request>(line.AsSpan(0, length), json);
        if (request.ElapsedUs is < 0 or > 250_000 || request.Inputs.Length > events.Length)
            throw new ArgumentException();

        var area = request.Area;
        var workspace = new Workspace(area.X, area.Y, area.Width, area.Height);
        var elapsed = TimeSpan.FromMicroseconds(request.ElapsedUs);
        if (simulation is null)
            simulation = live?.Start(workspace, elapsed) ?? new Simulation(workspace, 240);
        else
        {
            simulation.SetWorkspace(workspace);
            live?.SyncClock(simulation, elapsed);
        }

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
        // 重放提示覆盖本段。实机在段末才知道的信号只影响下一段，暂停时不轮询。
        if (!detectWork) simulation.WorkHint = request.WorkHint;
        simulation.Advance(elapsed, batch);
        var frame = simulation.State;
        previous = last;
        last = frame.Activity is Activity.Held or Activity.Falling or Activity.Sliding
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
readonly record struct Request(int ElapsedUs, Area Area, Sample[] Inputs, bool WorkHint = false);
[method: JsonConstructor]
readonly record struct Area(float X, float Y, float Width, float Height);
[method: JsonConstructor]
readonly record struct Sample(int OffsetUs, string Kind, float X, float Y, long? PickStep = null);
readonly record struct Pick(long Step, Area Area, System.Numerics.Vector2 Feet);
