using System.Numerics;
using static Yueyue.Activity;
using static Yueyue.TravelClip;

namespace Yueyue;

public sealed partial class Simulation
{
    // 一个完整的左右步周期相对支撑面前进的身高倍数。起停各用 12 步匀加减速。
    private const float StrideLength = .48885924f;
    private const int StrideTicks = 72, RampTicks = 12, TurnTicks = 40;
    private const int RestFps = 24, AlignFrames = 12, SitFrames = 90;
    private const int AlignTicks = AlignFrames * Hz / RestFps, SitTicks = SitFrames * Hz / RestFps;
    private const int SummonTicks = 108, HandFrames = 32, DismissTicks = 15;
    private const float SeatLeft = .4f, SeatRight = .45f, DeskRight = .76f;
    private TravelClip clip;
    private int direction;
    private float walkStart, startPhase, gait;
    private float pickupX;
    private (Activity Activity, int Age, int Duration, Vector2 Velocity) paused;

    private void PauseGoal()
    {
        pickupX = feet.X;
        paused = (activity, age, duration, velocity);
    }

    private void ResumeAfterDrop()
    {
        velocity = default;
        bool tap = interactions.LastRelease == ReleaseKind.Tap;
        // 连同让位和走动休息一起暂停；拖回原处或落地再抓都不能恢复旧组合。
        if (ChairPlan)
        {
            if (drag.CanTap) (activity, age, duration, velocity) = paused;
            else if (plan.Reason == Reason.WorkspaceChanged) Stand(Reason.WorkspaceChanged);
            else Stand(displeasure > .3f ? Reason.Upset : Reason.Released);
            return;
        }
        bool stayed = activity != Landing && MathF.Abs(feet.X - pickupX) < .08f * Size && (tap || displeasure == 0);
        if (plan.TargetX is null && paused.Activity is Walking or Turning)
            Stand(Reason.WorkspaceChanged);
        else if (plan.TargetX is null && stayed)
            (activity, age, duration, velocity) = paused;
        else if (!tap && displeasure > .3f) Stand(Reason.Upset);
        else if (plan.TargetX is float target)
        {
            // 以拎起前的方向判断是否已越过终点，不追着刚刚经过的位置折返。
            float delta = target - feet.X;
            if ((tap || MathF.Abs(feet.X - pickupX) < .0001f * Size) && pickupX >= MinX && pickupX <= MaxX)
            {
                // 轻点的抖动不应换脚。原处放回时连同未完成的转身、收步一起恢复。
                feet.X = pickupX;
                (activity, age, duration, velocity) = paused;
                plan = plan with { Reason = Reason.Resume };
            }
            else if (MathF.Abs(feet.X - pickupX) > 1.1f * Size || MathF.Abs(delta) > 2.7f * Size)
                Stand(Reason.Relocated);
            else if (target != pickupX && direction * delta <= 0) Stand(Reason.PassedTarget);
            else if (target == pickupX || MathF.Abs(delta) < .08f * Size) Stand(Reason.Released);
            else
            {
                plan = plan with { Reason = Reason.Resume };
                facing = direction;
                BeginStride(replanted: true);
            }
        }
        else Stand(Reason.Released);
    }

    private float RestX(float x, Intent intent)
    {
        // 短休只需给点触留位；桌前还要容下起坐、伸腰时向前退让的整张桌子。
        float min = desk.Left + MathF.Min(Size * SeatLeft, desk.Width / 2);
        float max = desk.Left + (desk.Width - Size * (intent == Intent.Rest ? SeatRight : DeskRight));
        return Math.Clamp(x, min, MathF.Max(min, max));
    }

    private void OnDeskChanged(bool displaced, bool sidesChanged)
    {
        // 走动休息的终点只需要能落脚；让位的终点还得放得下整组道具。
        bool seating = plan.Intent == Intent.Rest ||
            (DeskPlan && plan.Reason != Reason.MovementBreak && Body.Action != Departing);
        bool invalid = seating && DeskPlan && !DeskFits;
        if (plan.TargetX is float target)
            invalid |= target < MinX || target > MaxX || (!Interrupted && displaced)
                || (seating && RestX(target, plan.Intent) != target);

        if (ChairPlan)
        {
            // 落地时随地面整组重定位。手里仍须跟随抓点，不能把桌椅留在半空。
            float x = seating && sidesChanged && plan.TargetX is null ? RestX(feet.X, plan.Intent) : feet.X;
            if (activity == Held && drag.CanTap &&
                (invalid || displaced || x != feet.X || drag.UnclampedFeet.Y != desk.Floor))
            {
                Detach();
                invalid = true;
            }
            else if (!Interrupted && !invalid) feet.X = x;
        }
        if (!invalid) return;
        if (Interrupted) plan = new(ChairPlan ? plan.Intent : Intent.Idle, Reason.WorkspaceChanged);
        else
        {
            if (DeskPlan) UnfoldFrom(activity, age);
            Stand(Reason.WorkspaceChanged);
        }
    }

    private void TickAutonomy()
    {
        if (!DeskPlan)
        {
            if (deskDelay > 0) deskDelay--;
            if (activity is Idle or Looking && !Attentive && idleTicks < BoredTicks) idleTicks++;
        }
        if (activity is Walking or Turning)
        {
            TickTravel();
            return;
        }
        if (activity is Seated or Reading or Working) fatigue = MathF.Max(0, fatigue - Dt * .17f);
        if (age < duration) return;

        switch (activity)
        {
            case Aligning: Begin(Summoning, SummonTicks); break;
            case Summoning when DeskPlan: Begin(Furnishing, FurnishTicks); break;
            case Summoning or Furnishing: Begin(SittingDown, SitTicks); break;
            case SittingDown when DeskPlan: Begin(plan.Intent == Intent.Read ? Reading : Working, SessionTicks); break;
            case SittingDown: Begin(Seated, random.Next(5 * Hz, 10 * Hz)); break;
            case Seated or Reading or Working: Begin(StandingUp, SitTicks); break;
            case StandingUp when DeskPlan: Begin(Stretching, StretchTicks); break;
            case Stretching: Begin(Clearing, ClearTicks); break;
            case StandingUp or Clearing: Begin(Departing, AlignTicks); break;
            case Departing when DeskPlan: StartMovementBreak(); break;
            case Departing: Stand(Reason.Rested); break;
            case Looking when plan.Reason == Reason.MovementBreak: EndMovementBreak(); break;
            default: Decide(); break;
        }
    }

    private void Stand(Reason reason)
    {
        velocity = default;
        plan = new(Intent.Idle, reason);
        Begin(Idle, random.Next(Hz, 3 * Hz));
    }

    private void Decide()
    {
        bool sulking = displeasure > .3f;
        float choice = random.NextSingle();
        if (fatigue >= .8f || choice < (sulking ? .55f : .08f + fatigue * .36f))
        {
            StartSeat(Intent.Rest, sulking ? Reason.Upset : fatigue > .5f ? Reason.Tired : Reason.Rest);
            return;
        }
        if (TryDeskActivity()) return;

        // 给两侧留些余量。连一个短步都迈不开时，不在边界间反复转身。
        float left = (feet.X - MinX) / Size - .12f;
        float right = (MaxX - feet.X) / Size - .12f;
        const float minWalk = 3 * StrideLength / 2;
        if ((sulking || choice < .62f) && MathF.Max(left, right) >= minWalk)
        {
            bool goLeft = right < minWalk || (left >= minWalk && random.Next(2) == 0);
            float room = MathF.Min(2.6f, goLeft ? left : right);
            int steps = random.Next(3, (int)(room * 2 / StrideLength) + 1);
            direction = goLeft ? -1 : 1;
            if (!CanStep(direction))
            {
                Stand(Reason.Pause);
                return;
            }
            float target = feet.X + direction * steps * (StrideLength / 2) * Size;
            plan = new(Intent.Walk, sulking ? Reason.Upset : Reason.Wander, target);
            StartTravel(TurnOut, TurnTicks);
        }
        else if (choice < .84f)
        {
            plan = new(Intent.Look, Reason.Curious);
            Begin(Looking, random.Next(2 * Hz, 4 * Hz));
        }
        else Stand(Reason.Pause);
    }

    private bool StartSeat(Intent intent, Reason reason)
    {
        // 由右缘 .24 走到 .76，最多三步。只选能站稳的完整半周期，不滑向边界。
        bool withDesk = intent != Intent.Rest;
        int inward = Math.Sign(RestX(feet.X, intent) - feet.X);
        float? target = null;
        if (inward != 0 && CanStep(inward))
        {
            for (int steps = 1; steps <= (withDesk ? 3 : 1); steps++)
            {
                float mark = feet.X + inward * steps * (StrideLength / 2) * Size;
                if (RestX(mark, intent) != mark) continue;
                target = mark;
                break;
            }
        }
        if (withDesk)
        {
            if (!DeskFits || (inward != 0 && target is null)) return false;
            deskDelay = DeskDelayTicks;
            idleTicks = 0;
        }
        plan = new(intent, reason, target);
        if (target is not null)
        {
            direction = inward;
            StartTravel(TurnOut, TurnTicks);
        }
        else Begin(Aligning, AlignTicks);
        return true;
    }

    // 极远原点下单精度可能连起步的最小位移也表示不了，不能原地踏步。
    private bool CanStep(int sign) => feet.X + sign * Size * StrideLength / (2 * StrideTicks * RampTicks) != feet.X;

    private void StartTravel(TravelClip next, int ticks)
    {
        clip = next;
        Begin(next is TurnOut or TurnIn ? Turning : Walking, ticks);
    }

    private void TickTravel()
    {
        if (clip == Stride)
        {
            Walk();
            return;
        }
        if (clip == TurnOut && age == duration / 2) facing = direction;
        if (age < duration) return;

        switch (clip)
        {
            case TurnOut: StartTravel(Lift, 12); break;
            case Lift: BeginStride(); break;
            case PlantLeft or PlantRight: StartTravel(TurnIn, TurnTicks); break;
            case TurnIn when plan.Reason == Reason.MovementBreak:
                BreakLook();
                break;
            case TurnIn when ChairPlan:
                plan = plan with { TargetX = null };
                Begin(Aligning, AlignTicks);
                break;
            case TurnIn:
                if (plan.Reason == Reason.Wander && random.Next(3) == 0) Celebrate();
                Stand(Reason.Arrived);
                break;
        }
    }

    private void BeginStride(bool replanted = false)
    {
        walkStart = feet.X;
        float cycles = MathF.Abs(plan.TargetX!.Value - walkStart) / (Size * StrideLength);
        startPhase = 0;
        if (replanted)
        {
            // 异地落脚只在此时重选相位：尽量贴近被拎起时的脚步，且余程正好走到过脚位。
            // 不把手拖过的路程算进步数，也不靠改变步幅去凑终点。
            float previous = clip == Stride ? gait : 0;
            startPhase = MathF.Round((previous + cycles) * 2) / 2 - cycles;
            startPhase -= MathF.Floor(startPhase);
        }
        gait = startPhase;
        StartTravel(Stride, (int)MathF.Round(cycles * StrideTicks) + RampTicks);
    }

    private void Walk()
    {
        // 匀速段每周期 72 步；积分速度求出位置，再由实际位移定相位。
        int cruise = duration - RampTicks;
        int ramp = Math.Min(age, duration - age);
        float progress = age - RampTicks / 2f;
        if (ramp < RampTicks)
        {
            float travelled = ramp * ramp / (2f * RampTicks);
            progress = age == ramp ? travelled : cruise - travelled;
        }
        float target = plan.TargetX!.Value;
        float x = age == duration ? target : walkStart + (target - walkStart) * (progress / cruise);
        fatigue = MathF.Min(1, fatigue + MathF.Abs(x - feet.X) / Size * .14f);
        feet.X = x;
        velocity.X = (target - walkStart) * (Hz / (float)cruise) * MathF.Min(1, ramp / (float)RampTicks);
        gait = (startPhase + MathF.Abs(x - walkStart) / (Size * StrideLength)) % 1;
        if (age < duration) return;
        StartTravel(gait is > .25f and < .75f ? PlantRight : PlantLeft, 18);
    }

    private Contact Support
    {
        get
        {
            if (!OnFloor || activity == Held) return Contact.None;
            if (activity is Aligning or Departing || unfold.Clip == RestClip.Align)
            {
                // 就位前半段抬左脚，后半段抬右脚；包括中途放回地面时的逆放。
                int frame = unfold.Clip == RestClip.Align ? unfold.Frame : SampleRest(activity, age).Frame;
                if (frame % (AlignFrames / 2) == 0) return Contact.Both;
                return frame < AlignFrames / 2 ? Contact.Right : Contact.Left;
            }
            if (activity == Turning)
            {
                if (age == 0 || age == duration / 2) return Contact.Both;
                int firstFree = clip == TurnOut ? direction : -direction;
                int free = age < duration / 2 ? firstFree : -firstFree;
                return free > 0 ? Contact.Right : Contact.Left;
            }
            if (activity != Walking) return Contact.Both;
            // 左脚在过脚位前后各支撑 .30 周期；右脚错开半个周期。
            if (clip == Stride) return gait is < .2f or > .8f ? Contact.Left
                : gait is > .3f and < .7f ? Contact.Right : Contact.Both;
            if (clip == Lift && age == 0) return Contact.Both;
            return clip == PlantRight ? Contact.Right : Contact.Left;
        }
    }
}
