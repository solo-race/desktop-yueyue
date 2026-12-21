using static Yueyue.Activity;

namespace Yueyue;

public sealed partial class Simulation
{
    private float walkStart, cycles;
    private float pickupX;
    private (Activity Activity, int Age, int Duration) paused;

    private void PauseGoal()
    {
        pickupX = feet.X;
        paused = (activity, age, duration);
    }

    private void ResumeAfterDrop()
    {
        velocity = default;
        if (plan.TargetX is null && paused.Activity is Walking or Turning)
            Stand(Reason.WorkspaceChanged);
        else if (plan.TargetX is null && activity != Landing && MathF.Abs(feet.X - pickupX) < .08f * Size &&
            (interactions.LastRelease == ReleaseKind.Tap || displeasure == 0))
            (activity, age, duration) = paused;
        else if (displeasure > .3f) Stand(Reason.Upset);
        else if (plan.TargetX is float target)
        {
            // 以拎起前的方向判断是否已越过终点，不追着刚刚经过的位置折返。
            float delta = target - feet.X;
            if (MathF.Abs(feet.X - pickupX) > 1.1f * Size || MathF.Abs(delta) > 2.7f * Size)
                Stand(Reason.Relocated);
            else if ((target - pickupX) * delta <= 0) Stand(Reason.PassedTarget);
            else if (MathF.Abs(delta) < .08f * Size) Stand(Reason.Released);
            else Aim(target, Reason.Resume);
        }
        else Stand(Reason.Released);
    }

    private void OnDeskChanged()
    {
        if (plan.TargetX is not float target) return;
        if (target >= MinX && target <= MaxX &&
            (activity != Turning || MathF.Abs(target - feet.X) >= .08f * Size) &&
            (activity != Walking || (walkStart >= MinX && walkStart <= MaxX))) return;

        if (Interrupted) plan = new(Intent.Idle, Reason.WorkspaceChanged);
        else Stand(Reason.WorkspaceChanged);
    }

    private void TickAutonomy()
    {
        if (activity == Walking)
        {
            Walk();
            return;
        }
        if (activity == Seated) fatigue = MathF.Max(0, fatigue - Dt * .17f);
        if (activity == Turning && age == duration / 2) facing = -facing;
        if (age < duration) return;

        switch (activity)
        {
            case Turning: BeginStride(); break;
            case SittingDown: Begin(Seated, random.Next(5 * Hz, 10 * Hz)); break;
            case Seated: Begin(StandingUp, 32); break;
            case StandingUp: Stand(Reason.Rested); break;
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
            Begin(SittingDown, 27);
            return;
        }

        // 给两侧留些余量。连一个短步都迈不开时，不在边界间反复转身。
        float left = (feet.X - MinX) / Size - .12f;
        float right = (MaxX - feet.X) / Size - .12f;
        const float minWalk = .65f;
        if ((sulking || choice < .62f) && MathF.Max(left, right) >= minWalk)
        {
            bool goLeft = right < minWalk || (left >= minWalk && random.Next(2) == 0);
            float room = MathF.Min(2.6f, goLeft ? left : right);
            float distance = minWalk + random.NextSingle() * (room - minWalk);
            Aim(feet.X + (goLeft ? -distance : distance) * Size, sulking ? Reason.Upset : Reason.Wander);
        }
        else if (choice < .84f)
        {
            plan = new(Intent.Look, Reason.Curious);
            Begin(Looking, random.Next(2 * Hz, 4 * Hz));
        }
        else Stand(Reason.Pause);
    }

    private void Aim(float x, Reason reason)
    {
        plan = new(Intent.Walk, reason, x);
        if ((x - feet.X) * facing < 0) Begin(Turning, 22);
        else BeginStride();
    }

    private void BeginStride()
    {
        walkStart = feet.X;
        float distance = MathF.Abs(plan.TargetX!.Value - walkStart) / Size;
        gait = 0;
        cycles = MathF.Max(1, MathF.Round(distance / .34f)) / 2;
        Begin(Walking, Math.Max(26, (int)(distance * Hz * 1.25f)));
    }

    private void Walk()
    {
        // 用同一条缓入缓出曲线驱动位移和脚步，终点落在双脚接触的半周期处。
        float t = (float)age / duration;
        float eased = t * t * (3 - 2 * t);
        float target = plan.TargetX!.Value;
        float x = float.Lerp(walkStart, target, eased);
        fatigue = MathF.Min(1, fatigue + MathF.Abs(x - feet.X) / Size * .14f);
        feet.X = x;
        velocity.X = (target - walkStart) * (6 * t * (1 - t) * Hz / duration);
        gait = cycles * eased % 1;
        if (age < duration) return;
        if (plan.Reason == Reason.Wander && random.Next(3) == 0) Celebrate();
        Stand(Reason.Arrived);
    }
}
