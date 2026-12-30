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
    private const int SummonTicks = 108, HandFrames = 32;
    private const float SeatLeft = .4f, SeatRight = .45f, DeskRight = .76f;
    private TravelClip clip;
    private int direction, remainingSteps;
    private float walkStart, startPhase, gait;
    private float pickupX;
    private bool pickedUpDuringStop;
    private (Activity Activity, int Age, int Duration, Vector2 Velocity) paused;

    private void PauseGoal()
    {
        pickupX = feet.X;
        pickedUpDuringStop = reaction.Kind == ReactionKind.LookBack;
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
        // 按住警告不动只是暂停，包括长按后取消。不可因不满仍高便丢掉原活动。
        if (Warning && drag.CanTap && !drag.Lifted && pickupX >= MinX && pickupX <= MaxX)
        {
            feet.X = pickupX;
            (activity, age, duration, velocity) = paused;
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
            // 有效的回望已在上面恢复。失效后即使工作区又变宽，也不能单独恢复旧收步。
            if (!pickedUpDuringStop && (tap || MathF.Abs(feet.X - pickupX) < .0001f * Size) &&
                pickupX >= MinX && pickupX <= MaxX)
            {
                // 轻点的抖动不应换脚。原处放回时连同未完成的转身、收步一起恢复。
                feet.X = pickupX;
                (activity, age, duration, velocity) = paused;
                if (!tap) plan = plan with { Reason = Reason.Resume };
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
        // 短休只需给点触留位；桌前还要容下整组道具和施法的光点。
        float min = desk.Left + MathF.Min(Size * SeatLeft, desk.Width / 2);
        float max = desk.Left + (desk.Width - Size * (intent is Intent.Read or Intent.Work ? DeskRight : SeatRight));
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
        // 按住时原支撑点也可能被挤出工作区。只撤回失效的刹步，松手时仍可从新位置接回原路。
        bool lostStop = activity == Held && reaction.Kind == ReactionKind.LookBack && (pickupX < MinX || pickupX > MaxX);
        if (invalid && !Interrupted && DeskPlan) UnfoldFrom(activity, age);
        if (invalid || lostStop) CancelReaction();
        if (!invalid) return;
        if (Interrupted) plan = new(ChairPlan ? plan.Intent : Intent.Idle, Reason.WorkspaceChanged);
        else Stand(Reason.WorkspaceChanged);
    }

    private void TickAutonomy()
    {
        if (!DeskPlan)
        {
            if (deskDelay > 0) deskDelay--;
            if (freeTicks > 0) freeTicks--;
            if (activity is Idle or Looking && !Attentive && idleTicks < BoredTicks) idleTicks++;
        }
        if (activity is Walking or Turning)
        {
            TickTravel();
            return;
        }
        if (AvoidingUser && MakeRoom()) return;
        if (activity == Seated || routineRandom is null && activity is (Reading or Working))
            fatigue = MathF.Max(0, fatigue - Dt * .17f);
        if (routineRandom is not null && activity is (Reading or Working)) deskTicks++;
        if (age < duration) return;

        switch (activity)
        {
            case Aligning: Begin(Summoning, SummonTicks); break;
            case Summoning: Begin(SittingDown, SitTicks); break;
            case SittingDown: SettleInChair(); break;
            case Furnishing: Begin(plan.Intent == Intent.Read ? Reading : Working, FocusLength); break;
            case Reading or Working when routineRandom is not null: Begin(Looking, 2 * Hz); break;
            case Reading or Working: Begin(Clearing, ScatterTicks); break;
            case Looking when DeskLook: FinishDeskLook(); break;
            case Clearing when nextFocus != Intent.Idle:
                plan = new(nextFocus, Reason.FreeTime);
                SetFocus(nextFocus);
                nextFocus = Intent.Idle;
                Begin(Furnishing, FurnishTicks);
                break;
            case Seated or Clearing:
                // 短休也是日常决策点。先决定是否继续用这把椅子，再起身收椅。
                if (activity == Seated && routineRandom is not null && (TrySleep() || TryRoutineFocus())) break;
                Begin(StandingUp, SitTicks);
                break;
            case StandingUp when DeskPlan: Begin(Stretching, StretchTicks); break;
            case StandingUp or Stretching: Begin(Departing, AlignTicks); break;
            case Departing when DeskPlan: StartMovementBreak(); break;
            case Departing: Stand(Reason.Rested); break;
            case Looking when plan.Reason == Reason.MovementBreak: EndMovementBreak(); break;
            default: Decide(); break;
        }
    }

    private void SettleInChair()
    {
        if (plan.Intent == Intent.Sleep) Begin(Seated, sleepTicks);
        else if (DeskPlan) Begin(Furnishing, FurnishTicks);
        else
        {
            const int maxRest = 10 * Hz;
            int rest = random.Next(5 * Hz, maxRest);
            // 自由活动若能在这次短休内到点，就坐到那一拍再决定，不提前抽签。
            if (routineRandom is not null && freeTicks < maxRest) rest = Math.Max(rest, freeTicks);
            Begin(Seated, rest);
        }
    }

    private void Stand(Reason reason)
    {
        // 缩窗或换地图可在两拍之间直接撤销行程。正面没有对应的步态头片。
        if (lookKind == SocialKind.Glance || headGesture.Cue == HeadCue.Glance)
        {
            lookUntil = step;
            headGesture = default;
        }
        velocity = default;
        route = [];
        if (routineRandom is not null && DeskPlan) BeginFreeTime();
        CancelBedtime();
        plan = new(Intent.Idle, reason);
        Begin(Idle, random.Next(Hz, 3 * Hz));
    }

    private void Decide()
    {
        // 既然已经决定离椅，先走动或张望一次。不要在起身期间刚到点就原地复坐。
        bool justRested = routineRandom is not null && plan.Reason == Reason.Rested;
        if (!justRested && routineRandom is not null && TrySleep()) return;
        bool sulking = displeasure > .3f;
        float choice = random.NextSingle();
        if (!justRested)
        {
            if (fatigue >= .8f || choice < (sulking ? .55f : .08f + fatigue * .36f))
            {
                if (StartSeat(Intent.Rest, sulking ? Reason.Upset : fatigue > .5f ? Reason.Tired : Reason.Rest)) return;
            }
            if (routineRandom is null ? TryDeskActivity() : TryRoutineFocus()) return;
            if (TryInvitation()) return;
        }

        // 普通散步至少走三步；刚离椅时，窄处能走一两步也先活动一下。
        var (min, max) = WalkingRoom;
        float left = (feet.X - min) / Size - .12f;
        float right = (max - feet.X) / Size - .12f;
        float available = MathF.Max(left, right);
        int minSteps = justRested && available < 3 * StrideLength / 2 ? 1 : 3;
        float minWalk = minSteps * StrideLength / 2;
        if ((justRested || sulking || choice < .62f) && available >= minWalk)
        {
            bool goLeft = right < minWalk || (left >= minWalk && random.Next(2) == 0);
            float room = MathF.Min(2.6f, goLeft ? left : right);
            int steps = random.Next(minSteps, (int)(room * 2 / StrideLength) + 1);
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
        else if (justRested || choice < .84f)
        {
            plan = new(Intent.Look, Reason.Curious);
            Begin(Looking, random.Next(2 * Hz, 4 * Hz));
        }
        else Stand(Reason.Pause);
    }

    private bool StartSeat(Intent intent, Reason reason)
    {
        if (step < nextSeat) return false;
        // 由右缘 .24 走到 .76，最多三步。只选能站稳的完整半周期，不滑向边界。
        bool withDesk = intent is Intent.Read or Intent.Work;
        int inward = Math.Sign(RestX(feet.X, intent) - feet.X);
        bool blocked = SeatBlocked(feet.X, intent);
        float? target = null;
        // 已坐稳时不能带着椅子让位。桌具放不下则正常起身。
        if (activity != Seated && (inward != 0 || blocked))
        {
            var (left, right) = WalkingRoom;
            for (int steps = 1; steps <= (withDesk ? 3 : 1); steps++)
            {
                foreach (int sign in (ReadOnlySpan<int>)[-1, 1])
                {
                    if (inward != 0 && sign != inward || !CanStep(sign)) continue;
                    float mark = feet.X + sign * steps * (StrideLength / 2) * Size;
                    if (mark < left || mark > right || RestX(mark, intent) != mark || SeatBlocked(mark, intent)) continue;
                    target = mark;
                    inward = sign;
                    break;
                }
                if (target != null) break;
            }
        }
        if (blocked && target is null) return false;
        if (withDesk)
        {
            if (!DeskFits || (inward != 0 && target is null)) return false;
            deskDelay = DeskDelayTicks;
            idleTicks = 0;
        }
        plan = new(intent, reason, target);
        if (activity == Seated) SettleInChair();
        else if (target is not null)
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

    // 从原终点倒数整步，找减速来得及、且左脚承重的最近过脚位。
    // 原路线不截短；已经在收步或余程不足就用终点的双脚支撑回望。
    private void RequestStop()
    {
        remainingSteps = 0;
        if (clip != Stride || map is not null) return;
        int cruise = duration - RampTicks;
        int steps = (cruise - Math.Max(age, RampTicks)) / (StrideTicks / 2);
        float cycles = MathF.Abs(plan.TargetX!.Value - walkStart) / (Size * StrideLength);
        if ((steps & 1) != ((int)MathF.Round(2 * (startPhase + cycles)) & 1)) steps--;
        if (steps <= 0) return;
        remainingSteps = steps;
        if (age == cruise - steps * (StrideTicks / 2)) reaction = reaction with { Tick = 0 };
    }

    // 第 0 拍开始刹步，12 拍到过脚位，30 拍双脚站实。回望后先抬脚，
    // 加速的前 18 拍还保留错开的脚印。若本来就到了，收回视线后直接转正。
    private bool PauseTravel()
    {
        if (remainingSteps > 0 && reaction.Tick == 108)
        {
            StartTravel(Lift, RampTicks);
            return true;
        }
        if (reaction.Tick == (remainingSteps > 0 ? 138 : 120))
        {
            FinishWarning();
            return false;
        }
        return clip is PlantLeft or PlantRight && age == duration;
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
            case PlantLeft or PlantRight when reaction.Kind == ReactionKind.LookBack:
                if (reaction.Tick < 0) reaction = reaction with { Tick = 0 };
                break;
            case PlantLeft or PlantRight: StartTravel(TurnIn, TurnTicks); break;
            case TurnIn when plan.Reason == Reason.MovementBreak:
                BreakLook();
                break;
            case TurnIn when ChairPlan:
                plan = plan with { TargetX = null };
                Begin(Aligning, AlignTicks);
                break;
            case TurnIn:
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
        if (reaction is { Kind: ReactionKind.LookBack, Tick: < 0 }) RequestStop();
    }

    private void Walk()
    {
        // 匀速段每周期 72 步；积分速度求出位置，再由实际位移定相位。
        int cruise = duration - RampTicks;
        int skip = reaction is { Kind: ReactionKind.LookBack, Tick: <= RampTicks }
            ? remainingSteps * (StrideTicks / 2) : 0;
        int end = duration - skip;
        int ramp = Math.Min(age, end - age);
        float progress = age - RampTicks / 2f;
        if (ramp < RampTicks)
        {
            float travelled = ramp * ramp / (2f * RampTicks);
            progress = age == ramp ? travelled : cruise - skip - travelled;
        }
        float target = plan.TargetX!.Value;
        float x = walkStart + (target - walkStart) * (progress / cruise);
        velocity.X = (target - walkStart) * (Hz / (float)cruise) * MathF.Min(1, ramp / (float)RampTicks);
        if (skip > 0 && age >= end - RampTicks)
        {
            if (reaction.Tick < 0) reaction = reaction with { Tick = 0 };
            // 异地放回后，原余程取整可能不到半拍误差。只在刹步内用两段等加速
            // 消化它，起点速度不跳，停点仍踩在整步上。
            float stop = target - direction * remainingSteps * (Size * StrideLength / 2);
            float error = stop - (walkStart + (target - walkStart) * ((cruise - skip) / (float)cruise));
            float t = ramp / (float)RampTicks;
            float u = MathF.Min(t, 1 - t);
            x += error * (t > .5f ? 2 * u * u : 1 - 2 * u * u);
            velocity.X += error * (4 * Hz / (float)RampTicks) * u;
            target = stop;
        }
        if (age == end) x = target;
        fatigue = MathF.Min(1, fatigue + MathF.Abs(x - feet.X) / Size * .14f);
        feet.X = x;
        gait = (startPhase + MathF.Abs(x - walkStart) / (Size * StrideLength)) % 1;
        if (age < end) return;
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
            if (clip == Lift && age == 0 || clip is PlantLeft or PlantRight && age == duration) return Contact.Both;
            return clip == PlantRight ? Contact.Right : Contact.Left;
        }
    }
}
