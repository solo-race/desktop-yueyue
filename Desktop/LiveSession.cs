using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.Json.Serialization.Metadata;
using Yueyue;

// 只有实时桌面读写时钟和存档。回放仍只取决于请求序列。
sealed class LiveSession(string? filename)
{
    private sealed record LegacyArchive(int Version, DateTime SavedUtc, RoutineMemory Memory);
    private sealed record Archive(int Version, DateTime SavedUtc, RoutineMemory Memory, RoutineSnapshot Snapshot);
    private static readonly JsonSerializerOptions Json = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
        AllowDuplicateProperties = false,
        UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow,
        Converters = { new JsonStringEnumConverter(allowIntegerValues: false) },
        // 记忆是值类型，不能将缺少的字段静默补成零。
        TypeInfoResolver = new DefaultJsonTypeInfoResolver
        {
            Modifiers = { type => { foreach (var p in type.Properties) p.IsRequired = true; } }
        }
    };

    private string? path;
    private DateTimeOffset lastFrame;
    private TimeSpan drift;
    private bool savedSleeping;
    private TimeSpan nextSave = TimeSpan.FromMinutes(1);

    public Simulation Start(Workspace workspace, TimeSpan elapsed)
    {
        lastFrame = DateTimeOffset.Now;
        var start = lastFrame - elapsed;
        var saved = Load();
        var simulation = new Simulation(workspace, 240, Random.Shared.Next(),
            TimeOnly.FromDateTime(start.DateTime), saved?.Memory ?? default);
        if (saved is not null)
        {
            // v1 没有未完成的活动，沿用初见状态。两种版本都由模拟一次结算离线间隔。
            savedSleeping = saved.Snapshot.SleepTicks > 0;
            var gap = start.UtcDateTime - saved.SavedUtc;
            simulation.Restore(saved.Version == 1 ? simulation.Snapshot : saved.Snapshot,
                gap > TimeSpan.Zero ? gap : TimeSpan.Zero);
        }
        return simulation;
    }

    public void SyncClock(Simulation simulation, TimeSpan elapsed)
    {
        // 累计与管道时间的差值，避免把每帧到达的微小抖动反复计为离线。
        var now = DateTimeOffset.Now;
        drift += now - lastFrame - elapsed;
        if (drift.Duration() >= TimeSpan.FromSeconds(1) || now.Offset != lastFrame.Offset)
        {
            simulation.SyncClock(TimeOnly.FromDateTime((now - elapsed).DateTime),
                drift > TimeSpan.Zero ? drift : TimeSpan.Zero);
            // 管道暂停时没有请求可写档。恢复后首帧就保存结算结果，不等下一分钟。
            if (drift >= TimeSpan.FromSeconds(1)) nextSave = simulation.Elapsed;
            drift = TimeSpan.Zero;
        }
        lastFrame = now;
    }

    private Archive? Load()
    {
        try
        {
            if (filename is null)
            {
                var data = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData,
                    Environment.SpecialFolderOption.DoNotVerify);
                if (data.Length == 0) throw new IOException();
                path = Path.Combine(data, "yueyue", "memory.json");
            }
            else path = Path.GetFullPath(filename);

            using var file = File.OpenRead(path);
            if (file.Length > 4096) throw new JsonException();
            using var document = JsonDocument.Parse(file);
            var root = document.RootElement;
            if (root.ValueKind != JsonValueKind.Object) throw new JsonException();
            Archive saved;
            if (root.TryGetProperty("snapshot", out _))
            {
                saved = root.Deserialize<Archive>(Json)!;
                if (saved.Version != 2 || !saved.Snapshot.IsValid()) throw new JsonException();
            }
            else
            {
                var old = root.Deserialize<LegacyArchive>(Json)!;
                if (old.Version != 1) throw new JsonException();
                saved = new(1, old.SavedUtc, old.Memory, default);
            }
            if (saved.SavedUtc.Kind != DateTimeKind.Utc || !saved.Memory.IsValid())
                throw new JsonException();
            return saved;
        }
        catch (Exception e) when (e is FileNotFoundException or DirectoryNotFoundException)
        {
            return default;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException or JsonException)
        {
            path = null;
            Console.Error.WriteLine("Desktop: 记忆存档不可读或版本、数据无效。本次只使用临时记忆，保留原文件。");
            return default;
        }
    }

    public void Save(Simulation simulation, bool closing = false)
    {
        if (path is null) return;
        var snapshot = simulation.Snapshot;
        // 入睡和叫醒立即落盘，避免关机前最后一分钟的状态反转。
        bool sleeping = snapshot.SleepTicks > 0;
        if (!closing && sleeping == savedSleeping && simulation.Elapsed < nextSave) return;
        savedSleeping = sleeping;
        nextSave = simulation.Elapsed + TimeSpan.FromMinutes(1);
        // 关闭前可能已暂停很久，用最后一帧标记记忆的实际时刻。
        var data = new Archive(2, lastFrame.UtcDateTime, simulation.Memory, snapshot);
        string temp = path + "." + Path.GetRandomFileName();
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(path)!);
            try
            {
                File.WriteAllBytes(temp, JsonSerializer.SerializeToUtf8Bytes(data, Json));
                File.Move(temp, path, overwrite: true);
            }
            finally { File.Delete(temp); }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            path = null;
            Console.Error.WriteLine("Desktop: 无法写入记忆存档，本次不再保存。");
        }
    }
}
