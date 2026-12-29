using System.Numerics;
using static Yueyue.Activity;
using static Yueyue.Expression;

namespace Yueyue;

public sealed partial class Simulation
{
    private readonly (float Side, float Angle, float Reach, float Sway)[] joints = new (float, float, float, float)[16];
    private Vector2 previousFeet;
    private Workspace tailDesk;
    private float tailPhase, tailRate, tailSwing, tailLift;
    private readonly Random tailRandom;
    private int tailTarget = -1, sweepTicks = TurnTicks, idleTailWait;
    private long nextSweep;
    private float tailYaw = -1;

    // 返回绕到另一侧所用的拍数。只在正面休息时主动选边，空间不够就留在原侧。
    private int ChooseSweepTicks()
    {
        float left = feet.X - desk.Left;
        float right = desk.Width - left;
        var (here, other) = tailTarget < 0 ? (left, right) : (right, left);
        if (other < .42f * Size) return 0;
        if (here < .35f * Size) return TurnTicks;
        if (step < nextSweep) return 0;

        // 开心时轻快甩过去，得意时先扬起，再慢慢展示到另一边。
        const int happySweep = 32, proudSweep = 52;
        var mood = Mood;
        if (mood == Happy && SmileTicks - reaction.Tick >= happySweep) return happySweep;
        if (mood == Proud && reaction.Tick >= 14 && ReviewTicks - reaction.Tick >= proudSweep) return proudSweep;
        if (mood is not (Calm or Grumpy)) return 0;
        if (Attentive)
        {
            // 只回应真正停住的指针。平静时跟着看，不满则躲开，居中不选边。
            float offset = (focus.X - feet.X) * tailTarget;
            if (dwell < DwellTicks || MathF.Abs(offset) < .05f * Size) return 0;
            if (mood == Grumpy) return offset > 0 ? 36 : 0;
            return offset < 0 ? 46 : 0;
        }

        // 随机等待只计平静的空闲拍，不把整段路途算成等待。
        if (mood == Grumpy) return 0;
        if (idleTailWait > 0) idleTailWait--;
        if (activity == Seated && age + Hz > DrowsyTicks) return 0;
        return idleTailWait == 0 ? Hz : 0;
    }

    private float TickTailSide()
    {
        int ticks = 0;
        if (activity is Turning or Walking)
        {
            // 行进优先：已在身后就不必翻面，途中变更目标也从当前角度转过去。
            if (tailTarget != -direction) ticks = TurnTicks;
        }
        else if (step > 0 && tailYaw == tailTarget && activity is Idle or Looking or Seated or Reading or Working)
        {
            ticks = ChooseSweepTicks();
            // 留够完整的一次过背，不在即将出发时探出一半又折回。
            if (duration - age < Math.Max(ticks, TurnTicks)) ticks = 0;
        }

        if (ticks > 0)
        {
            tailTarget = -tailTarget;
            sweepTicks = ticks;
            nextSweep = step + ticks + Hz;
        }
        if (step == 0 || ticks > 0)
            idleTailWait = tailRandom.Next(3 * Hz, 6 * Hz) + (int)(2 * Hz * fatigue);

        // -1 和 +1 分别是屏幕左、右。匀速扫过半圈，投影在两端自然减速。
        float rate = 2f / sweepTicks;
        tailYaw += Math.Clamp(tailTarget - tailYaw, -rate, rate);
        return MathF.Sin(tailYaw * (MathF.PI / 2));
    }

    private void TickTailMood(float breath)
    {
        // 同一条摆动贯穿所有动作。心情改变节奏、幅度与抬尾量，不重置相位。
        (float rate, float swing, float lift) = Mood switch
        {
            Happy => (.59f, 1.06f, .28f),
            Proud => (.44f, 1.12f, 1.06f),
            Drowsy => (.18f, .62f, -.05f),
            Grumpy => (.32f + .32f * displeasure, 1 - .17f * displeasure, -.16f * displeasure),
            _ when Attentive && !Interrupted => (.42f, .80f, .94f),
            _ when activity == Reading => (.22f, .67f, .08f),
            _ when activity == Working => (.38f, .85f, .24f),
            _ when activity == Stretching => (.27f, 1.23f, .92f),
            _ => (.32f, 1, 0)
        };
        float energy = 1 - .2f * fatigue;
        float response = step == 0 ? 1 : .08f;
        tailRate = float.Lerp(tailRate, rate * energy, response);
        tailSwing = float.Lerp(tailSwing, swing * energy, response);
        tailLift = float.Lerp(tailLift, lift, response);
        tailPhase += MathF.Tau * Dt * tailRate * (1 + .12f * breath);
        if (tailPhase >= MathF.Tau) tailPhase -= MathF.Tau;
    }

    private (float Reach, float Sway) WalkDrive(Activity action, float phase)
    {
        if (action != Walking) return default;
        if (clip == TravelClip.Lift) return (phase, 0);
        if (clip != TravelClip.Stride) return (1 - phase, 0);

        // 一圈髋部摆动、两次落脚。按住时沿用当前姿态，但走速为零，不再激发步波。
        float speed = MathF.Abs(velocity.X) / (Size * (StrideLength * Hz / StrideTicks));
        var (sin, cos) = MathF.SinCos(MathF.Tau * phase);
        return (1, speed * (.4f * sin - cos + sin * cos));
    }

    private void TickTail()
    {
        float breath = MathF.Sin(step % 210 * (MathF.Tau / 210));
        TickTailMood(breath);
        var (action, _, phase) = Body;
        float tailSide = TickTailSide();
        // 从裙后绕过时略微提起下垂部分，心尖不从双腿之间探出来。
        float drop = 1 - .8f * (1 - tailSide * tailSide);

        var (reach, sway) = WalkDrive(action, phase);
        // 按住时身体可以停在半步，尾巴仍会逐渐回到轻摆。
        if (activity == Held) reach *= 1 - Progress;
        sway -= reach * .47f * tailLift;
        // 已经扬起的尾尖不再叠加一次完整的落地回弹。
        float kick = activity == Landing
            ? 1.4f * (1 - Math.Clamp(tailLift, 0, 1)) * MathF.Sin(MathF.PI * Progress) : 0;
        var lag = step == 0 ? Vector2.Zero :
            Vector2.Clamp((previousFeet - feet) / Size * 6, new(-.7f), new(.7f));
        previousFeet = feet;
        tailDesk = desk;
        float sit = Sit;
        float swing = tailSwing * (action == Held ? .85f : 1 - .22f * sit);
        for (int i = 0; i < joints.Length; i++)
        {
            float t = i / 15f;
            // 逐节传递，不让整条尾巴同相转动。展尾比摆动传得快，收步后尾梢仍有余摆。
            var (oldSide, oldAngle, oldReach, oldSway) = joints[i];
            reach = float.Lerp(oldReach, reach, .5f);
            sway = float.Lerp(oldSway, sway, .28f);
            // 重力决定大致朝向，弯曲由沿尾传播的波产生。上下摆和景深错开四分之一周期。
            var (sin, cos) = MathF.SinCos(tailPhase - 5 * t);
            float depth = 1 - (.22f - .14f * swing * cos) * (1 - t * t);
            float projection = tailSide * float.Lerp(depth, .84f - .07f * sway, reach);
            float angle = action == Held ? .64f + .13f * t :
                float.Lerp(.63f - .28f * t, .095f - .10f * t, sit);
            angle -= tailLift * (.2f + 1.14f * t) * (1 - .42f * sit);
            angle = float.Lerp(angle, .8f - .85f * t + .055f * breath, reach);
            angle += swing * sin * (.12f + .49f * t * t) * (1 - .85f * reach);
            angle += sway * (.18f + 1.5f * t * t) - kick * t * t;
            angle += t * (.55f * lag.Y - .48f * lag.X * tailSide);
            if (angle > 0) angle *= drop;
            // 先滤角度再投影，让心尖顺着最后一节转动。
            float gain = step == 0 ? 1 : 1 / (2 + 8.7f * t);
            joints[i] = (float.Lerp(oldSide, projection, gain), float.Lerp(oldAngle, angle, gain), reach, sway);
        }
    }

    // 脚下不动，整条尾巴向景深侧转。预留心尖和姿态尾根的偏移；
    // 从余量 125% 到 75% 平滑接入边界，避免逐点截断时压平尾梢。
    private float EdgeScale(float room, float span)
    {
        float free = MathF.Max(0, room - .08f * Size);
        if (free >= 1.25f * span) return 1;
        float ratio = free / span;
        float ease = MathF.Max(0, ratio - .75f);
        return ratio - ease * ease;
    }

    private Tail CurrentTail()
    {
        Span<Vector2> p = stackalloc Vector2[17];
        p[0] = feet - Vector2.UnitY * (Size * (.49f - .18f * Sit));
        // 根部立即跟随抓取和工作区改动。近地时把向下的分量转入景深，给心尖留空间。
        float limit = feet.Y - .055f * Size;
        float left = feet.X, right = feet.X;
        for (int i = 0; i < joints.Length; i++)
        {
            var (side, angle, _, _) = joints[i];
            var (sin, cos) = MathF.SinCos(angle);
            var delta = new Vector2(side * cos, sin) * (.61f * Size / 16);
            if (delta.Y > 0) delta.Y *= MathF.Min(1, (limit - p[i].Y) / (.06f * Size));
            p[i + 1] = p[i] + delta;
            left = MathF.Min(left, p[i + 1].X);
            right = MathF.Max(right, p[i + 1].X);
        }
        // 仅调整工作区、仍能按原路线走时，保持这一拍不变。拖放则按新锚点立即收尾。
        var area = activity is Walking or Turning && feet.X == previousFeet.X ? tailDesk : desk;
        float scale = MathF.Min(EdgeScale(feet.X - area.Left, feet.X - left),
            EdgeScale(area.Left + area.Width - feet.X, right - feet.X));
        foreach (var obstacle in obstacles)
        {
            if (obstacle.Top >= FootBottom(feet) || obstacle.Floor <= feet.Y - 1.1f * Size) continue;
            // 工作区本已有心尖余量。窗口边另留转身时尾根的平移和一拍窗缘微动，
            // 让宿主在下一帧到来前也能保留这幅画面，不必反复整组隐去。
            float pad = (.02f + WindowSlop) * Size;
            if (obstacle.Left >= feet.X)
                scale = MathF.Min(scale, EdgeScale(obstacle.Left - feet.X - pad, right - feet.X));
            else if (obstacle.Left + obstacle.Width <= feet.X)
                scale = MathF.Min(scale, EdgeScale(feet.X - (obstacle.Left + obstacle.Width) - pad, feet.X - left));
        }
        if (scale < 1)
            for (int i = 1; i < p.Length; i++)
                p[i].X = feet.X + scale * (p[i].X - feet.X);
        return new(p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7], p[8],
            p[9], p[10], p[11], p[12], p[13], p[14], p[15], p[16]);
    }
}
