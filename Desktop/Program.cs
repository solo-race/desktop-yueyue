using System.Text.Json;
using System.Text.Json.Serialization;
using Yueyue;

if (args is not ([] or ["--live"] or ["--live", _]))
{
    Console.Error.WriteLine("用法：Desktop [--live [记忆文件]]");
    return 2;
}
var live = args.Length == 0 ? null : new LiveSession(args.Length == 2 ? args[1] : null);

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
            batch[i] = new(simulation.Elapsed + TimeSpan.FromMicroseconds(sample.OffsetUs),
                kind, new(sample.X, sample.Y));
        }
        simulation.Advance(elapsed, batch);
        live?.Save(simulation);
        Console.WriteLine(JsonSerializer.Serialize(simulation.State, json));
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
readonly record struct Request(int ElapsedUs, Area Area, Sample[] Inputs);
[method: JsonConstructor]
readonly record struct Area(float X, float Y, float Width, float Height);
[method: JsonConstructor]
readonly record struct Sample(int OffsetUs, string Kind, float X, float Y);
