using System.Numerics;
using Yueyue;
using static Yueyue.Activity;
using static Yueyue.Pointer;
using static Yueyue.Simulation;

static partial class Checks
{
    public static void Routines()
    {
        RoutineClock();
        RoutineGestures();
        RoutineChoices();
        Console.WriteLine("通过：日常活动回放、暂停与重启、互动归因、多种子实际活动分布");
    }

    private static void RoutineClock()
    {
        var time = new TimeOnly(23, 58);
        var t = new Trial(localTime: time);
        var other = new Trial(localTime: new(11, 58));
        other.Sim.SyncClock(time, TimeSpan.Zero);
        int desk = 0, free = 0, focus = 0, breaks = 0;
        bool wasAtDesk = false;
        t.Steps(60 * 60 * Hz, f =>
        {
            t.Expect(t.Sim.Snapshot.IsValid(), "活动过渡时生成了无效存档");
            if (f.Plan.Intent is Intent.Read or Intent.Work)
            {
                if (!wasAtDesk) t.Expect(free >= (breaks == 0 ? 90 : 45) * Hz - 1, "缺少热身或活动间歇");
                wasAtDesk = true;
                free = 0;
                if (f.Activity == Looking && f.Plan.Reason != Reason.MovementBreak)
                    t.Expect(f.Pose.Sit == 1 && f.Pose.Desk.Cue == DeskCue.Ready, "专注间抬头时应留在桌前");
                if (f.Activity is not (Reading or Working)) return;
                var item = f.Plan.Intent == Intent.Read ? DeskItem.Book : DeskItem.Computer;
                t.Expect(f.Activity == (f.Plan.Intent == Intent.Read ? Reading : Working)
                    && f.Plan.TargetX is null && f.Grounded && f.Pose.Sit == 1
                    && f.Pose.Desk is { Cue: DeskCue.Ready } && f.Pose.Desk.Item == item, "专注时动作、桌物或计划不符");
                desk++;
                focus++;
                t.Expect(desk <= 30 * 60 * Hz, "切换阅读与工作不能跳过活动间歇");
            }
            else
            {
                if (desk > 0) breaks++;
                wasAtDesk = false;
                desk = 0;
                free++;
            }
        });
        t.Expect(focus > 10 * 60 * Hz && breaks >= 1 && t.Sim.Memory.IsValid(), "没有形成持续又有间歇的活动");
        long bytes = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 1; i <= 3600 * 144; i++)
        {
            var at = TimeSpan.FromTicks((long)i * TimeSpan.TicksPerSecond / 144);
            other.Sim.Advance(at - other.Sim.Elapsed);
        }
        bytes = GC.GetAllocatedBytesForCurrentThread() - bytes;
        t.Expect(bytes < 128 * 1024, $"记忆不应分配逐帧历史，实际分配 {bytes} 字节");
        t.Expect(t.State == other.State && t.Sim.Memory == other.Sim.Memory, "校时后跨午夜的记忆和行为依赖回帧频率");

        var before = t.State;
        var memory = t.Sim.Memory;
        var gap = TimeSpan.FromHours(18);
        t.Sim.SyncClock(new(18, 58), gap);
        t.Expect(t.State.Step == before.Step && t.State.Activity == Idle && t.State.Fatigue == 0
            && t.Sim.Memory == memory.Fade(gap), "长时间挂起应休息和遗忘，不补做活动");
        var restart = new Trial(desk: new(0, 0, 40, 500), localTime: new(18, 58), memory: t.Sim.Memory);
        restart.Expect(restart.State.Step == 0 && restart.State.Activity == Idle && restart.Sim.Memory == t.Sim.Memory,
            "跨会话应保留印象，不保留上一会话的动作");
        restart.Steps(15 * 60 * Hz);
        restart.Expect(restart.Sim.Memory.Walk.Preference < t.Sim.Memory.Walk.Preference
            && restart.Sim.Memory.IsValid(), "极窄桌面上不能凭空增加散步经验");
    }

    private static void RoutineGestures()
    {
        var t = new Trial(localTime: new(11, 0));
        void Tap()
        {
            var hand = t.Hand;
            t.Send(Down, hand);
            t.Send(Up, hand);
        }
        t.Until(f => f.Activity is Reading or Working, 10 * 60 * Hz, "没有开始专注");
        var start = t.State;
        var memory = t.Sim.Memory;
        t.Send(Down, Vector2.Zero);
        t.Send(Up, Vector2.Zero);
        t.Send(Down, t.Hand);
        t.Send(Cancel);
        t.Expect(t.Sim.Memory == memory, "未命中和取消不能留下互动印象");
        Tap();
        Tap();
        t.Expect(t.State.Activity == start.Activity && t.State.Progress == start.Progress
            && t.Sim.Memory == memory.Feedback(start.Plan.Intent, false), "轻点应恢复专注，连点不能反复奖励");

        t.Until(f => f.Activity == Looking, 40 * Hz, "专注段结束后未抬头");
        t.Expect(t.State.Plan == start.Plan, "抬头时应保留计划");
        memory = t.Sim.Memory;
        Tap();
        t.Expect(t.Sim.Memory == memory.Feedback(Intent.Idle, false), "抬头时不能根据保留的计划归因");
        t.Until(f => f.Activity is Reading or Working, 10 * 60 * Hz, "未再次专注");
        t.Steps(5 * Hz);
        start = t.State;
        memory = t.Sim.Memory;
        var hand = t.Hand;
        t.Send(Down, hand);
        t.Steps(60 * Hz);
        var faded = memory.Fade(TimeSpan.FromMinutes(1));
        var held = t.Sim.Memory;
        t.Expect(t.State.Activity == Held && t.State.Plan == start.Plan
            && Math.Abs(held.Read.Preference - faded.Read.Preference) < 1e-10
            && Math.Abs(held.Work.Preference - faded.Work.Preference) < 1e-10
            && Math.Abs(held.Trust - faded.Trust) < 1e-10, "被拎起时不能继续练习或抽签");
        var high = hand - new Vector2(0, 100);
        t.Send(Move, hand - new Vector2(0, 10)); // 长按后的第一段位移不是猛晃。
        t.Send(Move, high);
        var rough = held.Feedback(start.Plan.Intent, true);
        t.Expect(t.Sim.Memory == rough, "猛晃应在确认时归因于被打断的活动");
        t.Send(Move, hand);
        t.Send(Up, high);
        t.Expect(t.Sim.Memory == rough && t.State.Interactions.Roughs == 1, "同一次猛晃松手不能再记一次");
        t.Steps(10 * Hz, f => t.Expect(f.Activity is not (Reading or Working), "摔落后不应立刻恢复专注"));
    }

    private static void RoutineChoices()
    {
        // 成对使用相同的种子；比较实际投入时间，而非仅比较权重或某一次抽签。
        static (int Read, int Work, int Walk) Sample(int hour, Intent learned = Intent.Idle)
        {
            var time = new TimeOnly(hour, 0);
            var memory = new RoutineMemory().Practice(learned, time,
                TimeSpan.FromHours(learned == Intent.Walk ? 1.2 : 6)).Fade(TimeSpan.FromHours(18));
            int read = 0, work = 0, walk = 0;
            for (int seed = 0; seed < 16; seed++)
            {
                var t = new Trial(seed, localTime: time, memory: memory);
                t.Steps(12 * 60 * Hz, f =>
                {
                    if (f.Activity == Reading) read++;
                    if (f.Activity == Working) work++;
                    if (f.Pose.Travel.Clip == TravelClip.Stride) walk++;
                });
            }
            return (read, work, walk);
        }

        var morning = Sample(11);
        var evening = Sample(21);
        if (morning.Work <= morning.Read || evening.Read <= evening.Work
            || Sample(11, Intent.Read).Read <= morning.Read
            || Sample(21, Intent.Work).Work <= evening.Work
            || Sample(11, Intent.Walk).Walk <= morning.Walk)
            throw new InvalidOperationException($"时段或跨会话偏好未影响实际活动：早 {morning}，晚 {evening}");
    }
}
