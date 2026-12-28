using Yueyue;

static partial class Checks
{
    public static void MemoryAndRhythm()
    {
        static void Expect(bool condition, string message)
        {
            if (!condition) throw new InvalidOperationException(message);
        }
        static bool Near(double a, double b) => Math.Abs(a - b) < 1e-9;

        TimeOnly morning = new(11, 0), evening = new(21, 0);
        RoutineMemory first = default;
        var reader = first.Practice(Intent.Read, morning, TimeSpan.FromHours(6));
        var split = first;
        for (int i = 0; i < 360; i++)
            split = split.Practice(Intent.Read, morning, TimeSpan.FromMinutes(1));
        Expect(first.IsValid() && reader.IsValid() && reader.Read.Preference is > 0 and < 1
            && reader.Work == default && reader.Walk == default
            && Near(split.Read.Preference, reader.Read.Preference) && Near(split.Read.Sine, reader.Read.Sine)
            && Near(split.Read.Cosine, reader.Read.Cosine), "同一时刻的学习量应取决于投入时间而非调用次数");
        Expect(reader.Practice(Intent.Rest, morning, TimeSpan.MaxValue) == reader
            && reader.Practice(Intent.Work, morning, TimeSpan.Zero) == reader, "不能把休息或空计划记成习惯");
        var changed = reader.Practice(Intent.Work, morning, TimeSpan.FromHours(6))
            .Practice(Intent.Walk, evening, TimeSpan.FromMinutes(36));
        Expect(changed.IsValid() && changed.Walk.Preference > changed.Work.Preference
            && changed.Work.Preference > changed.Read.Preference && changed.Read.Preference > 0,
            "改换习惯应逐渐替代而非抹除之前的偏好");

        var friendly = reader.Feedback(Intent.Read, rough: false);
        var wary = friendly.Feedback(Intent.Read, rough: true);
        Expect(friendly.Read.Affinity > 0 && friendly.Trust > 0 && wary.Read.Affinity < 0 && wary.Trust < 0
            && wary.Work == reader.Work && wary.Walk == reader.Walk && wary.Read.Preference == reader.Read.Preference,
            "互动应留下有情境的印象，不应改变活动时长或串到其他活动");
        Expect(wary.Fade(TimeSpan.FromSeconds(-1)) == wary
            && Near(wary.Fade(TimeSpan.FromDays(7)).Read.Preference, wary.Read.Preference / 2)
            && Near(wary.Fade(TimeSpan.FromHours(18)).Trust, wary.Trust / 2)
            && Near(wary.Fade(TimeSpan.FromHours(18)).Read.Affinity, wary.Read.Affinity / 2)
            && wary.Fade(TimeSpan.MaxValue) == first, "离线应逐渐淡忘；回拨不能增强记忆");
        Expect(!(first with { Trust = double.NaN }).IsValid()
            && !(first with { Read = new(0, 1, 0, 0) }).IsValid()
            && !(reader with { Work = reader.Read }).IsValid(), "非有限、时段矛盾或总份额超限的记忆无效");

        static (double Read, double Work, double Walk) Fresh(TimeOnly time, RoutineMemory m = default) =>
            DailyRhythm.Weights(time, m, Intent.Idle, TimeSpan.Zero);
        var am = Fresh(morning);
        var pm = Fresh(evening);
        Expect(am.Work > am.Read && pm.Read > pm.Work && Fresh(new(16, 0)).Walk > pm.Walk,
            "初见时也应有昼夜节律");
        var nightReader = first.Practice(Intent.Read, new(23, 0), TimeSpan.FromHours(6));
        Expect(Fresh(morning, reader).Read > Fresh(morning, reader).Work
            && Fresh(morning, reader).Read > Fresh(morning, nightReader).Read
            && Fresh(morning, nightReader).Read > am.Read,
            "习惯可改变初始倾向，在相同的时段更强，换个时段也能泛化");
        Expect(Fresh(morning, friendly).Read > Fresh(morning, reader).Read
            && Fresh(morning, wary).Read < Fresh(morning, reader).Read
            && Fresh(morning, first.Feedback(Intent.Idle, rough: false)).Walk > am.Walk,
            "互动记忆应影响下一次选择");
        var before = Fresh(TimeOnly.MaxValue, nightReader);
        var after = Fresh(TimeOnly.MinValue, nightReader);
        Expect(Near(before.Read, after.Read) && Near(before.Work, after.Work) && Near(before.Walk, after.Walk),
            "跨零点时昼夜倾向和学到的时段都应连续");

        foreach (var action in new[] { Intent.Read, Intent.Work, Intent.Walk })
        {
            double Same(Intent current, TimeSpan duration)
            {
                var (read, work, walk) = DailyRhythm.Weights(evening, changed, current, duration);
                Expect(read > 0 && work > 0 && walk > 0 && Near(read + work + walk, 1),
                    $"{action} 连续 {duration} 后应仍可选择所有活动并归一化");
                return action == Intent.Read ? read : action == Intent.Work ? work : walk;
            }
            double neutral = Same(Intent.Idle, TimeSpan.Zero);
            var longBout = TimeSpan.FromMinutes(action == Intent.Walk ? 3 : 20);
            Expect(Same(action, TimeSpan.FromSeconds(30)) > neutral && Same(action, longBout) < neutral,
                $"{action} 开始不久应倾向继续，持续太久应倾向换一件事做");
        }
        Console.WriteLine("通过：长期偏好、互动余韵与遗忘、昼夜节律、活动惯性与饱足");
    }
}
