using static Yueyue.Activity;

namespace Yueyue;

public sealed partial class Simulation
{
    private const int DeskDelayTicks = 90 * Hz, BoredTicks = 20 * Hz;
    private const int FurnishTicks = 72, SessionTicks = 30 * 60 * Hz;
    private const int StretchTicks = 3 * Hz, ClearTicks = 66 + DismissTicks;
    private readonly Random deskRandom;
    private int deskDelay = DeskDelayTicks, idleTicks;

    private bool DeskPlan => plan.Intent is Intent.Read or Intent.Work;
    private bool ChairPlan => plan.Intent == Intent.Rest || DeskPlan;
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
        int left = (int)MathF.Min(8, (feet.X - MinX) / half);
        int right = (int)MathF.Min(8, (MaxX - feet.X) / half);
        int min = Math.Min(3, Math.Max(left, right));
        if (min > 0)
        {
            bool goLeft = right < min || (left >= min && deskRandom.Next(2) == 0);
            int sign = goLeft ? -1 : 1;
            int steps = deskRandom.Next(min, (goLeft ? left : right) + 1);
            float target = feet.X + sign * steps * half;
            if (CanStep(sign) && target >= MinX && target <= MaxX)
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
        if (CanFocus && deskRandom.Next(3) != 0 && StartSeat(plan.Intent, Reason.ResumeDesk)) return;
        Stand(Reason.Refreshed);
    }

    private Desk SampleDesk(Activity action, int tick)
    {
        if (!DeskPlan) return default;
        DeskItem item = plan.Intent == Intent.Read ? DeskItem.Book : DeskItem.Computer;
        Desk Ready(DeskMotion motion, int local) => new(item, DeskCue.Ready, 1, motion, local);
        Desk Weave(DeskCue cue, int start, int end) =>
            new(item, cue, (float)(tick - start) / (end - start), DeskMotion.None, 0);

        // 反向撤物时用同一比例，宿主不需要记住上一帧，更不以 Held 的时钟续播。
        if (action == Furnishing) return tick switch
        {
            < 18 => Weave(DeskCue.Relay, 0, 18),
            < 36 => Weave(DeskCue.Legs, 18, 36),
            < 48 => Weave(DeskCue.Top, 36, 48),
            < 66 => Weave(DeskCue.Item, 48, 66),
            _ => Weave(DeskCue.Glow, 66, FurnishTicks)
        };
        if (action == Clearing) return tick switch
        {
            < 18 => Weave(DeskCue.Item, 18, 0),
            < 30 => Weave(DeskCue.Top, 30, 18),
            < 48 => Weave(DeskCue.Legs, 48, 30),
            < 66 => Weave(DeskCue.Relay, 66, 48),
            _ => default
        };
        if (action == Stretching) return tick switch
        {
            < Hz => Ready(DeskMotion.Extend, tick),
            < 2 * Hz => Ready(DeskMotion.Hold, tick - Hz),
            _ => Ready(DeskMotion.Relax, tick - 2 * Hz)
        };
        if (action is SittingDown or StandingUp) return Ready(DeskMotion.None, 0);
        if (action is not (Reading or Working)) return default;

        // 首尾各一秒伸手、收手。中间正好 58 次翻页或 290 轮打字，无需等下一个循环。
        if (tick < Hz) return Ready(DeskMotion.Reach, tick);
        if (tick >= SessionTicks - Hz) return Ready(DeskMotion.Release, tick - (SessionTicks - Hz));
        if (action == Reading)
        {
            int page = (tick - Hz) % 1860;
            return page < 1740 ? Ready(DeskMotion.Scan, page) : Ready(DeskMotion.TurnPage, page - 1740);
        }
        int typing = (tick - Hz) % 372;
        return typing < 288 ? Ready(DeskMotion.Type, typing) : Ready(DeskMotion.Review, typing - 288);
    }
}
