using System.Numerics;
using Yueyue;
using static Yueyue.Activity;
using static Yueyue.Simulation;

static partial class Checks
{
    public static void RestCycles()
    {
        SleepAndWake();
        ResumeSleep();
        ResumeFocus();
        Console.WriteLine("通过：昼夜睡意、长睡与小憩、自然和主动唤醒、锁屏及重启接续");
    }

    private static void SleepAndWake()
    {
        const int minute = 60 * Hz;
        var night = new Trial(localTime: new(1, 0));
        night.Steps(30 * minute);
        var asleep = night.Sim.Snapshot;
        night.Expect(asleep.IsValid() && night.State.Activity == Sleeping
            && night.State.Plan == new Plan(Intent.Sleep, Reason.Sleepy)
            && night.State.Pose.Rest is { Clip: RestClip.Sit, Cue: PropCue.Ready }
            && asleep.RemainingSleepTicks > 3 * 60 * minute, "深夜持续活动后应自主长睡");
        night.Send(Pointer.Move, night.Hand);
        night.Send(Pointer.Down, Vector2.Zero);
        night.Send(Pointer.Up, Vector2.Zero);
        night.Steps(minute);
        night.Expect(night.State.Activity == Sleeping && !night.State.Pose.Attentive
            && night.State.Pose is { Blink: 1, Sit: 1 } && night.State.Grounded
            && night.Sim.Snapshot.Pressure < asleep.Pressure
            && night.Sim.Snapshot.RemainingSleepTicks == asleep.RemainingSleepTicks - minute,
            "路过和未命中不应叫醒，睡着应逐渐恢复");
        night.Send(Pointer.Down, night.Hand);
        night.Send(Pointer.Up, night.Hand);
        night.Expect(night.State.Activity == StandingUp && night.State.Plan.Reason == Reason.Woken
            && !night.Sim.Wake(), "命中应唤醒一次");
        night.Steps(10 * minute, f => night.Expect(f.Plan.Intent != Intent.Sleep, "叫醒后不应立即再次睡着"));

        // 站立决策时尚未达到最短清醒时长，歇好脚时已经困了。
        var rest = new Trial(2, localTime: new(1, 0));
        rest.Sim.Restore(new RoutineSnapshot { AwakeTicks = 20 * minute - 5 * Hz, Pressure = .5, Fatigue = .9f },
            TimeSpan.Zero);
        rest.Until(f => f.Activity == Seated, 10 * Hz, "应先歇脚");
        var seat = rest.State.Feet;
        rest.Until(f => f.Activity != Seated, 10 * Hz, "短休未结束");
        rest.Expect(rest.State.Activity == Sleeping && rest.State.Feet == seat && rest.State.Pose.Sit == 1
            && rest.State.Pose.Desk == default && rest.Sim.Snapshot.IsValid(), "已坐稳犯困时应就地入睡，不起身或织桌");

        // 同一份睡意，白天还需近期负荷和腿脚疲劳才会小憩。
        static Trial Noon(double load, float fatigue)
        {
            var t = new Trial(localTime: new(12, 0));
            t.Sim.Restore(new RoutineSnapshot
            {
                AwakeTicks = 20 * minute, Pressure = .88, Exertion = load, Fatigue = fatigue
            }, TimeSpan.Zero);
            t.Steps(3 * Hz);
            return t;
        }
        var nap = Noon(.8, .5f);
        nap.Expect(nap.State.Plan.Intent == Intent.Sleep
            && Noon(0, .5f).State.Plan.Intent != Intent.Sleep
            && Noon(.8, 0).State.Plan.Intent != Intent.Sleep, "近期负荷和疲劳应共同影响午睡");
        nap.Until(f => f.Activity == Sleeping, 10 * Hz, "午睡应等到椅子生成及落座后开始");
        int remaining = nap.Sim.Snapshot.RemainingSleepTicks;
        nap.Expect(remaining is > 15 * minute and < 45 * minute, "午睡时长不符");
        nap.Steps(remaining - 1);
        nap.Expect(nap.State.Activity == Sleeping && nap.State.Fatigue == 0, "还没自然睡足就起身或没有恢复体力");
        nap.Steps(1);
        nap.Expect(nap.State.Activity == StandingUp && nap.State.Plan.Reason == Reason.Rested
            && nap.Sim.Snapshot is { SleepTicks: 0, RemainingSleepTicks: 0 }, "睡足后应自然醒来");
    }

    private static void ResumeSleep()
    {
        const int hour = 3600 * Hz;
        var sleep = new RoutineSnapshot
        {
            Pressure = .65, Exertion = .5, Fatigue = .75f, SleepTicks = 6 * hour, RemainingSleepTicks = 5 * hour
        };
        var sliced = new Trial(localTime: new(2, 0));
        sliced.Sim.Restore(sleep with { RemainingSleepTicks = Hz }, TimeSpan.Zero);
        for (int i = 1; i <= 99; i++)
            sliced.Sim.SyncClock(new TimeOnly(2, 0).Add(TimeSpan.FromMilliseconds(10 * i)), TimeSpan.FromMilliseconds(10));
        sliced.Expect(sliced.Sim.Snapshot.RemainingSleepTicks == 1, "反复校时不能漏掉不足一拍的睡眠");
        sliced.Sim.SyncClock(new(2, 0, 1), TimeSpan.FromMilliseconds(10));
        sliced.Expect(sliced.State.Activity == Idle && sliced.State.Step == 0, "累计睡足时应醒来且不补拍");
        var memory = new RoutineMemory().Feedback(Intent.Read, false);
        var t = new Trial(localTime: new(2, 0), memory: memory);
        t.Sim.Restore(sleep, TimeSpan.Zero);
        var gap = TimeSpan.FromHours(2);
        t.Sim.SyncClock(new(4, 0), gap);
        var restart = new Trial(localTime: new(4, 0), memory: memory);
        restart.Sim.Restore(sleep, gap);
        t.Expect(t.Sim.Snapshot == restart.Sim.Snapshot && t.Sim.Memory == restart.Sim.Memory
            && t.Sim.Memory == memory.Fade(gap) && t.State.Activity == Sleeping
            && t.Sim.Snapshot.RemainingSleepTicks == 3 * hour && t.State.Progress == .5f
            && t.State.Step == 0 && restart.State.Step == 0, "挂起与重启应同样结算睡眠，不补帧或重复遗忘");
        t.Expect(t.Sim.Wake() && !t.Sim.Wake() && t.State.Activity == StandingUp, "宿主唤醒应只生效一次");
        restart.Sim.SyncClock(new(7, 0), TimeSpan.FromHours(3));
        restart.Expect(restart.State.Activity == Idle && restart.State.Plan.Reason == Reason.Rested
            && restart.Sim.Elapsed == TimeSpan.Zero && restart.Sim.Snapshot.SleepTicks == 0,
            "超过自然醒时刻不应补播起身");
        restart.Steps(1);
        restart.Expect(restart.State.Step == 1, "恢复后应从下一拍正常活动");
        restart.Expect(!(sleep with { Pressure = double.NaN }).IsValid()
            && !(sleep with { RemainingSleepTicks = 7 * hour }).IsValid()
            && !(sleep with { Focus = Intent.Work }).IsValid(), "睡眠存档数值或活动矛盾未被识别");
    }

    private static void ResumeFocus()
    {
        var t = new Trial(localTime: new(11, 0));
        t.Until(f => f.Activity is Reading or Working, 10 * 60 * Hz, "未进入专注");
        t.Steps(12 * Hz);
        var before = t.State;
        var memory = t.Sim.Memory;
        var saved = t.Sim.Snapshot;
        var gap = TimeSpan.FromMinutes(2);
        t.Sim.SyncClock(new(11, 5), gap);
        var restart = new Trial(localTime: new(11, 5), memory: memory);
        restart.Sim.Restore(saved, gap);
        restart.Expect(saved.IsValid() && restart.Sim.Snapshot == t.Sim.Snapshot
            && restart.State.Activity == before.Activity && restart.State.Progress == before.Progress
            && restart.State.Step == 0 && t.State.Step == before.Step && t.Sim.Memory == memory.Fade(gap),
            "短暂锁屏或重启应保留专注进度，不在离线时练习");
        restart.Until(f => f.Activity == Looking, 40 * Hz, "接续后应正常结束这一段");
        restart.Expect(restart.Sim.Snapshot is { Looking: true, SegmentTicks: 0 }
            && restart.Sim.Snapshot.IsValid(), "抬头也应可以接续");
        t.Sim.SyncClock(new(13, 5), TimeSpan.FromHours(2));
        t.Expect(t.State.Activity == Idle && t.State.Step == before.Step && t.Sim.Snapshot.DeskTicks == 0,
            "长时间挂起应放下旧任务");
        restart.Send(Pointer.Down, restart.Hand);
        restart.Expect(restart.State.Activity == Held && restart.Sim.Snapshot.Focus == Intent.Idle,
            "抓取不能保存为正在专注");
        var seat = restart.State.Feet;
        restart.Send(Pointer.Move, restart.Hand - Vector2.UnitY * restart.Sim.Size);
        restart.Steps(9);
        restart.Expect(restart.State.Pose.PropExit is { Elapsed: 9, Feet: var origin } && origin == seat,
            "从专注间的抬头姿态抓走应在原处消散桌椅");
        restart.Sim.SyncClock(new(11, 6), TimeSpan.FromSeconds(30));
        restart.Expect(restart.State.Activity == Idle && restart.State.Grounded
            && restart.State.Velocity == Vector2.Zero && restart.State.Pose.PropExit == null, "锁屏后不能延续旧抓取和粒子");
    }
}
