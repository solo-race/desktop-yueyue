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
        // 休息只能从未移开的按住状态恢复；拖回原处或落地时再次抓住都不能恢复椅子。
        if (plan.Intent == Intent.Rest)
        {
            if (drag.CanTap) (activity, age, duration, velocity) = paused;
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

    private float RestX(float x)
    {
        // 左侧有椅背与长发，右侧要给抬手点出的 Token 和飞行弧线留位置。
        float min = desk.Left + MathF.Min(Size * .4f, desk.Width / 2);
        float max = desk.Left + (desk.Width - MathF.Min(Size * .45f, desk.Width / 2));
        return Math.Clamp(x, min, MathF.Max(min, max));
    }

    private void OnDeskChanged(bool displaced, bool sidesChanged)
    {
        // 落地的整组姿态随新地面定位，手里的月月仍须跟随抓点，不能把椅子留在半空。
        if (plan.Intent == Intent.Rest)
        {
            float x = sidesChanged && plan.TargetX is null ? RestX(feet.X) : feet.X;
            if (activity == Held && drag.CanTap && (displaced || x != feet.X || drag.UnclampedFeet.Y != desk.Floor))
                Detach();
            else if (!Interrupted) feet.X = x;
        }
        if (plan.TargetX is not float target) return;
        if (target >= MinX && target <= MaxX && (Interrupted || !displaced) &&
            (plan.Intent != Intent.Rest || RestX(target) == target)) return;

        if (Interrupted) plan = new(Intent.Idle, Reason.WorkspaceChanged);
        else Stand(Reason.WorkspaceChanged);
    }

    private void TickAutonomy()
    {
        if (activity is Walking or Turning)
        {
            TickTravel();
            return;
        }
        if (activity == Seated) fatigue = MathF.Max(0, fatigue - Dt * .17f);
        if (age < duration) return;

        switch (activity)
        {
            case Aligning: Begin(Summoning, SummonTicks); break;
            case Summoning: Begin(SittingDown, SitTicks); break;
            case SittingDown: Begin(Seated, random.Next(5 * Hz, 10 * Hz)); break;
            case Seated: Begin(StandingUp, SitTicks); break;
            case StandingUp: Begin(Departing, AlignTicks); break;
            case Departing: Stand(Reason.Rested); break;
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
            plan = new(Intent.Rest, sulking ? Reason.Upset : fatigue > .5f ? Reason.Tired : Reason.Rest);
            // 贴边时先沿原步态向内走一步，不拖动支撑脚，也不额外抽签或缩小人物。
            int inward = Math.Sign(RestX(feet.X) - feet.X);
            float mark = feet.X + inward * (StrideLength / 2) * Size;
            if (mark != feet.X && RestX(mark) == mark && CanStep(inward))
            {
                direction = inward;
                plan = plan with { TargetX = mark };
                StartTravel(TurnOut, TurnTicks);
            }
            else Begin(Aligning, AlignTicks);
            return;
        }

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
            case TurnIn when plan.Intent == Intent.Rest:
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
