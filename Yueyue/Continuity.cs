using static Yueyue.Activity;
using static Yueyue.Simulation;

namespace Yueyue;

// 可跨进程的只有体力、睡意和能安全接续的静止活动。计数单位是固定模拟拍。
public readonly record struct RoutineSnapshot(double Pressure, double Exertion, float Fatigue,
    int AwakeTicks, int SleepTicks, int RemainingSleepTicks, Intent Focus, bool Looking,
    int SegmentTicks, int RoutineTicks, int DeskTicks, int FreeTicks)
{
    internal static int SegmentLength(Intent focus) => (focus == Intent.Read ? 31 * Hz : 372 * Hz / 10) + 2 * Hz;

    public bool IsValid()
    {
        if (Pressure is not (>= 0 and <= 1) || Exertion is not (>= 0 and <= 1)
            || Fatigue is not (>= 0 and <= 1) || AwakeTicks is < 0 or > 20 * 60 * Hz
            || FreeTicks is < 0 or > 90 * Hz) return false;
        if (SleepTicks != 0 || RemainingSleepTicks != 0)
        {
            if (SleepTicks is <= 0 or > 9 * 3600 * Hz || RemainingSleepTicks <= 0
                || RemainingSleepTicks > SleepTicks || AwakeTicks != 0 || FreeTicks != 0
                || Focus != Intent.Idle) return false;
        }
        if (Focus == Intent.Idle)
            return !Looking && SegmentTicks == 0 && RoutineTicks == 0 && DeskTicks == 0;
        if (Focus is not (Intent.Read or Intent.Work) || FreeTicks != 0
            || SegmentTicks < 0 || RoutineTicks < 0 || RoutineTicks > DeskTicks
            || DeskTicks > 30 * 60 * Hz) return false;
        if (Looking) return SegmentTicks <= 2 * Hz && RoutineTicks >= SegmentLength(Focus);
        return SegmentTicks < SegmentLength(Focus) && SegmentTicks <= RoutineTicks
            && DeskTicks + SegmentLength(Focus) - SegmentTicks <= 30 * 60 * Hz;
    }
}

public sealed partial class Simulation
{
    private bool restored;
    private long sleepRemainder;

    public RoutineSnapshot Snapshot
    {
        get
        {
            bool focused = activity is Reading or Working || activity == Looking && DeskLook;
            return new(sleepPressure, exertion, fatigue, awakeTicks, sleepTicks,
                IsSleeping ? duration - age : sleepTicks,
                focused ? plan.Intent : Intent.Idle, focused && activity == Looking,
                focused ? Math.Min(age, duration) : 0, focused ? routineTicks : 0,
                focused ? deskTicks : 0, freeTicks);
        }
    }

    // 在新会话中调用一次。构造时传入存档原有的 Memory 和当前当地时间。
    public void Restore(RoutineSnapshot snapshot, TimeSpan gap)
    {
        if (restored || routineRandom is null || Elapsed != TimeSpan.Zero || interactions != default || activity != Idle)
            throw new InvalidOperationException("只能将活动恢复到刚创建的日常模拟。");
        if (!snapshot.IsValid()) throw new ArgumentException("无效的日常状态。", nameof(snapshot));
        restored = true;
        sleepPressure = snapshot.Pressure;
        exertion = snapshot.Exertion;
        fatigue = snapshot.Fatigue;
        awakeTicks = snapshot.AwakeTicks;
        freeTicks = snapshot.FreeTicks;
        if (snapshot.RemainingSleepTicks > 0)
        {
            sleepTicks = snapshot.SleepTicks;
            plan = new(Intent.Sleep, Reason.Sleepy);
            Begin(Seated, sleepTicks);
            age = sleepTicks - snapshot.RemainingSleepTicks;
        }
        else if (snapshot.Focus != Intent.Idle)
        {
            var seat = feet;
            seat.X = RestX(seat.X, snapshot.Focus);
            if (DeskFits && (map is null || map.IsSafe(seat)) && !SeatBlocked(seat.X, snapshot.Focus))
            {
                feet = seat;
                routine = snapshot.Focus;
                routineTicks = snapshot.RoutineTicks;
                deskTicks = snapshot.DeskTicks;
                plan = new(routine, Reason.Resume);
                if (snapshot.Looking) Begin(Looking, 2 * Hz);
                else Begin(routine == Intent.Read ? Reading : Working, FocusLength);
                age = snapshot.SegmentTicks;
            }
            else BeginFreeTime();
        }
        ResumeAfterGap(gap);
        CheckCover();
    }

    private void ResetForReturn()
    {
        if (activity == Held)
            interactions = interactions with { Releases = interactions.Releases + 1, LastRelease = ReleaseKind.Cancel };
        drag = default;
        paused = default;
        CancelReaction();
        unfold = default;
        deskExit = null;
        gripExit = null;
        nextFocus = Intent.Idle;
        route = [];
        if (map is null) feet.Y = desk.Floor;
        else feet = map.Nearest(feet);
        velocity = default;
        plan = new(Intent.Idle, Reason.Resume);
        Begin(Idle, 2 * Hz);
    }

    // 不循环补拍。睡眠按真实间隔消耗剩余时长；短暂锁屏不替月月读完这一页。
    private void ResumeAfterGap(TimeSpan gap)
    {
        if (gap <= TimeSpan.Zero) return;
        Memory = Memory.Fade(gap);
        Recover(gap.TotalSeconds);
        // 恢复时指针可能已离开；短时表情不过夜。
        ForgetPointer();
        headGesture = default;
        propExit = null;
        if (gap >= TimeSpan.FromSeconds(12))
        {
            displeasure = 0;
            dragLook = DragLook.None;
            nextGentleTap = quietUntil = 0;
            if (!Warning) CancelReaction();
            eyes = head = default;
            eyeSide = 0;
            eyeCandidate = default;
        }
        bool sleeping = plan.Intent == Intent.Sleep;
        if (sleeping)
        {
            if (!IsSleeping) Begin(Seated, sleepTicks);
            if (gap < TimeOf(duration - age))
            {
                // 保存不足一拍的余数，多次短暂停留应与一次等长的间隔一致。
                long elapsed = gap.Ticks * Hz + sleepRemainder;
                age += (int)(elapsed / TimeSpan.TicksPerSecond);
                sleepRemainder = elapsed % TimeSpan.TicksPerSecond;
                if (age < duration) return;
            }
        }
        else if (gap < TimeSpan.FromMinutes(5) && !Interrupted) return;

        // 醒来、离开太久或在手中断开时，不恢复原来的动作、抓取和路线。
        ResetForReturn();
        if (sleeping || gap >= TimeSpan.FromMinutes(20)) awakeTicks = 0;
        if (sleeping) plan = new(Intent.Idle, Reason.Rested);
        sleepRemainder = 0;
        sleepTicks = deskTicks = routineTicks = 0;
        routine = Intent.Idle;
        freeTicks = 45 * Hz;
    }
}
