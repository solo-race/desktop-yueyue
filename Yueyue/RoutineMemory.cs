namespace Yueyue;

// Preference 是近期实际活动的份额；同样的份额投在一天的单位圆上，
// 这样 23:59 和 00:01 相邻，不固定分箱，也不保存时间线。
public readonly record struct Habit(double Preference, double Cosine, double Sine, double Affinity)
{
    internal static (double Sin, double Cos) Phase(TimeOnly at) =>
        Math.SinCos(Math.Tau * at.Ticks / TimeSpan.TicksPerDay);

    internal bool IsValid() => Preference is >= 0 and <= 1 && Affinity is >= -1 and <= 1
        && Cosine * Cosine + Sine * Sine <= (Preference + 1e-9) * (Preference + 1e-9);
}

// 只有汇总量，无鼠标轨迹、逐次事件或系统时钟。default 就是第一次见面。
public readonly record struct RoutineMemory(Habit Read, Habit Work, Habit Walk, double Trust)
{
    public bool IsValid() => Trust is >= -1 and <= 1 && Read.IsValid() && Work.IsValid()
        && Walk.IsValid() && Read.Preference + Work.Preference + Walk.Preference <= 1 + 1e-9;

    // 在线和离线都遗忘。互动的余韵消退得比养成的习惯快，时钟回拨不让记忆增强。
    public RoutineMemory Fade(TimeSpan elapsed)
    {
        if (elapsed <= TimeSpan.Zero) return this;
        double habit = Math.Pow(.5, elapsed.TotalDays / 7);
        double social = Math.Pow(.5, elapsed.TotalHours / 18);
        Habit FadeOne(Habit h) => new(h.Preference * habit, h.Cosine * habit, h.Sine * habit,
            h.Affinity * social);
        return new(FadeOne(Read), FadeOne(Work), FadeOne(Walk), Trust * social);
    }

    // 只计实际投入的时间，另由 Fade 处理经过的时间。三个偏好共享一份容量，
    // 避免长期运行后三者都饱和。散步只计迈步，转身和沿途停留不计，因而权重更高。
    public RoutineMemory Practice(Intent action, TimeOnly at, TimeSpan active)
    {
        if (active <= TimeSpan.Zero || action is not (Intent.Read or Intent.Work or Intent.Walk))
            return this;
        double keep = Math.Pow(.5, active.TotalMinutes / (action == Intent.Walk ? 36 : 180));
        var (sin, cos) = Habit.Phase(at);
        Habit Learn(Habit h, Intent intent)
        {
            double amount = action == intent ? 1 - keep : 0;
            return new(h.Preference * keep + amount, h.Cosine * keep + amount * cos,
                h.Sine * keep + amount * sin, h.Affinity);
        }
        return new(Learn(Read, Intent.Read), Learn(Work, Intent.Work), Learn(Walk, Intent.Walk), Trust);
    }

    // 一次有效手势只记一次。不把轻点当作活动时长，也不篡改即时心情。
    public RoutineMemory Feedback(Intent action, bool rough)
    {
        double target = rough ? -1 : 1;
        Habit Associate(Habit h, Intent intent) => action == intent
            ? h with { Affinity = double.Lerp(h.Affinity, target, rough ? .34 : .13) } : h;
        return new(Associate(Read, Intent.Read), Associate(Work, Intent.Work), Associate(Walk, Intent.Walk),
            double.Lerp(Trust, target, rough ? .22 : .04));
    }
}
