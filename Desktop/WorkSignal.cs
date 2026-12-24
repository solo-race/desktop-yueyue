// 只看 Linux 内核提供的短名称，不读命令行、窗口或工作目录，也不保留进程表。
static class WorkSignal
{
    public static bool Detect(string proc)
    {
        try
        {
            foreach (string path in Directory.EnumerateDirectories(proc))
            {
                if (!int.TryParse(Path.GetFileName(path), out _)) continue;
                try
                {
                    string name = File.ReadAllText(Path.Join(path, "comm"));
                    if (name is "code\n" or "code-insiders\n" or "codex\n" or "Codex\n")
                        return true;
                }
                catch (Exception e) when (e is IOException or UnauthorizedAccessException)
                {
                    // 枚举后进程已退出，或无权查看这一项。
                    continue;
                }
            }
            return false;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            // 无 procfs 或受限会话：与没有办公提示相同。
            return false;
        }
    }
}
