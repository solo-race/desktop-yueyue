using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.Json.Serialization.Metadata;
using Yueyue;

// 只有实时桌面读写时钟和存档。回放仍只取决于请求序列。
sealed class LiveSession(string? filename)
{
    private sealed record Archive(int Version, DateTime SavedUtc, RoutineMemory Memory);
    private static readonly JsonSerializerOptions Json = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
        AllowDuplicateProperties = false,
        UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow,
        // 记忆是值类型，不能将缺少的字段静默补成零。
        TypeInfoResolver = new DefaultJsonTypeInfoResolver
        {
            Modifiers = { type => { foreach (var p in type.Properties) p.IsRequired = true; } }
        }
    };

    private string? path;
    private DateTimeOffset lastFrame;
    private TimeSpan drift;
    private TimeSpan nextSave = TimeSpan.FromMinutes(1);

    public Simulation Start(Workspace workspace, TimeSpan elapsed)
    {
        lastFrame = DateTimeOffset.Now;
        var start = lastFrame - elapsed;
        return new Simulation(workspace, 240, Random.Shared.Next(), TimeOnly.FromDateTime(start.DateTime),
            Restore(start.UtcDateTime));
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
            drift = TimeSpan.Zero;
        }
        lastFrame = now;
    }

    private RoutineMemory Restore(DateTime startUtc)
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
            var saved = JsonSerializer.Deserialize<Archive>(file, Json);
            if (saved is not { Version: 1 } || saved.SavedUtc.Kind != DateTimeKind.Utc || !saved.Memory.IsValid())
                throw new JsonException();
            return saved.Memory.Fade(startUtc - saved.SavedUtc);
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
        if (path is null || (!closing && simulation.Elapsed < nextSave)) return;
        nextSave = simulation.Elapsed + TimeSpan.FromMinutes(1);
        // 关闭前可能已暂停很久，用最后一帧标记记忆的实际时刻。
        var data = new Archive(1, lastFrame.UtcDateTime, simulation.Memory);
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
