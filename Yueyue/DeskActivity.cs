using static Yueyue.Activity;

namespace Yueyue;

public sealed partial class Simulation
{
    private const int DeskDelayTicks = 90 * Hz, BoredTicks = 20 * Hz;
    private const int FurnishTicks = 72, SessionTicks = 30 * 60 * Hz;
    private const int TypeTicks = 288, ReviewTicks = 84;
    private const int StretchTicks = 3 * Hz, ScatterTicks = Hz / 2;
    private readonly Random deskRandom;
    private int deskDelay = DeskDelayTicks, idleTicks;

    private bool DeskPlan => plan.Intent is Intent.Read or Intent.Work;
    private bool ChairPlan => plan.Intent is Intent.Rest or Intent.Sleep || DeskPlan;
    private bool DeskFits => desk.Width >= (SeatLeft + DeskRight) * Size && desk.Height >= Size;

    private bool CanFocus => DeskFits && !Attentive && displeasure == 0 && fatigue < .8f;

    private bool TryDeskActivity()
    {
        if (deskDelay > 0 || !CanFocus) return false;
        // 各占独立的区间。常驻的办公提示不会挤掉读书，也不会替代普通散步、张望。
        return deskRandom.Next(100) switch
        {
            < 10 => StartSeat(Intent.Read, Reason.FreeTime),
            < 20 => StartSeat(Intent.Work, Reason.FreeTime),
            < 35 when idleTicks >= BoredTicks => StartSeat(Intent.Read, Reason.Bored),
            >= 35 and < 63 when WorkHint => StartSeat(Intent.Work, Reason.WorkHint),
            _ => false
        };
    }

    private void StartMovementBreak()
    {
        plan = new(plan.Intent, Reason.MovementBreak);
        // 优先走一小程；窄处也只走完整的半周期，不挪脚凑终点。
        float half = StrideLength / 2 * Size;
        var (minX, maxX) = WalkingRoom;
        int left = (int)MathF.Min(8, (feet.X - minX) / half);
        int right = (int)MathF.Min(8, (maxX - feet.X) / half);
        int min = Math.Min(3, Math.Max(left, right));
        if (min > 0)
        {
            bool goLeft = right < min || (left >= min && deskRandom.Next(2) == 0);
            int sign = goLeft ? -1 : 1;
            int steps = deskRandom.Next(min, (goLeft ? left : right) + 1);
            float target = feet.X + sign * steps * half;
            if (CanStep(sign) && target >= minX && target <= maxX)
            {
                direction = sign;
                plan = plan with { TargetX = target };
                StartTravel(TravelClip.TurnOut, TurnTicks);
                return;
            }
        }
        BreakLook();
    }

    private void BreakLook()
    {
        plan = plan with { TargetX = null };
        Begin(Looking, deskRandom.Next(3 * Hz, 6 * Hz));
    }

    private void EndMovementBreak()
    {
        if (routineRandom is null && CanFocus && deskRandom.Next(3) != 0 && StartSeat(plan.Intent, Reason.ResumeDesk)) return;
        Stand(Reason.Refreshed);
    }

    private Desk SampleDesk(Activity action, int tick)
    {
        if (!DeskPlan) return default;
        DeskItem item = plan.Intent == Intent.Read ? DeskItem.Book : DeskItem.Computer;
        Desk Ready(DeskMotion motion, int local) => new(item, DeskCue.Ready, 1, motion, local);
        Desk Weave(DeskCue cue, int start, int end) =>
            new(item, cue, (float)(tick - start) / (end - start), DeskMotion.None, 0);

        // 桌物只在坐稳后出现。编织与消散各用自己的正向进度，按住时两者都暂停。
        if (action == Furnishing) return tick switch
        {
            < 18 => Weave(DeskCue.Relay, 0, 18),
            < 36 => Weave(DeskCue.Legs, 18, 36),
            < 48 => Weave(DeskCue.Top, 36, 48),
            < 66 => Weave(DeskCue.Item, 48, 66),
            _ => Weave(DeskCue.Glow, 66, FurnishTicks)
        };
        if (action == Clearing)
            return new(item, DeskCue.Scatter, (float)tick / ScatterTicks, DeskMotion.None, 0);
        if (action == Stretching)
        {
            var motion = tick < Hz ? DeskMotion.Extend : tick < 2 * Hz ? DeskMotion.Hold : DeskMotion.Relax;
            return new(DeskItem.None, DeskCue.None, 0, motion, tick % Hz);
        }
        if (action == Looking && DeskLook) return Ready(DeskMotion.Release, Hz - 1);
        if (action is not (Reading or Working)) return default;

        // 首尾各一秒伸手、收手，最后一次翻动合上封面。
        if (tick < Hz) return Ready(DeskMotion.Reach, tick);
        if (tick >= FocusLength - Hz) return Ready(DeskMotion.Release, tick - (FocusLength - Hz));
        if (action == Reading)
        {
            int page = (tick - Hz) % 1860;
            if (page < 1740) return Ready(DeskMotion.Scan, page);
            return Ready(tick >= FocusLength - Hz - 120 ? DeskMotion.CloseBook : DeskMotion.TurnPage, page - 1740);
        }
        int typing = (tick - Hz) % (TypeTicks + ReviewTicks);
        return typing < TypeTicks ? Ready(DeskMotion.Type, typing) : Ready(DeskMotion.Review, typing - TypeTicks);
    }
}
