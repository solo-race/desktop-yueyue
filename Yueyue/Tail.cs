using System.Numerics;
using static Yueyue.Activity;
using static Yueyue.Expression;

namespace Yueyue;

public sealed partial class Simulation
{
    // 从骨盆向外看，顺时针为正。先松垂再舒展，末段下弯、内收并放松。
    private static ReadOnlySpan<float> RestAngles =>
        [43, 32, 20, 9, 0, -5, -5, 1, 14, 33, 56, 82, 105, 122, 124, 110];

    private readonly (float Side, float Angle, float Reach, float Sway)[] joints = new (float, float, float, float)[16];
    private Vector2 previousFeet;
    private (float Left, float Right) tailRoom;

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
        float breath = .055f * MathF.Sin(step % 210 * (MathF.Tau / 210));
        float side = -facing;
        // 转身时从背后绕过，而不是把尾尖翻过头顶或突然镜像。
        var (action, phase) = Body;
        if (action == Turning && clip == TravelClip.TurnOut && reversing)
            side *= MathF.Abs(MathF.Cos(phase * MathF.PI));

        float tilt = 0;
        float hook = Attentive && !Interrupted ? -3.45f : 0;
        switch (Mood)
        {
            case Happy:
                float wag = MathF.Sin(step % 72 * (MathF.Tau / 72));
                side *= .8f + .2f * wag;
                tilt += .24f * wag;
                hook = -1.15f;
                break;
            case Proud: tilt -= .46f; hook = -3.2f; break;
            case Surprised: hook = -2.7f; break;
            case Grumpy: tilt += .13f; break;
            case Drowsy: breath *= .25f; break;
        }
        if (activity == Landing) hook = -2.5f * MathF.Sin(MathF.PI * Progress);
        var (reach, sway) = WalkDrive(action, phase);
        // 展尾时把注视、轻点的反应也从根部传下去，避免整条尾巴突然勾起。
        sway += reach * (.14f * hook + .4f * tilt);
        var lag = step == 0 ? Vector2.Zero :
            Vector2.Clamp((previousFeet - feet) / Size * 6, new(-.7f), new(.7f));
        previousFeet = feet;
        // 与摆动在同一拍采样；同一步内挪动工作区或抓点只平移根部。
        tailRoom = (feet.X - desk.Left, desk.Left + desk.Width - feet.X);
        float sit = Sit;
        for (int i = 0; i < joints.Length; i++)
        {
            float t = i / 15f;
            // 逐节传递，不让整条尾巴同相转动。展尾比摆动传得快，收步后尾梢仍有余摆。
            var (oldSide, oldAngle, oldReach, oldSway) = joints[i];
            reach = float.Lerp(oldReach, reach, .5f);
            sway = float.Lerp(oldSway, sway, .28f);
            float projection = float.Lerp(side, -facing * (.84f - .07f * sway), reach);
            float angle = RestAngles[i] * (MathF.PI / 180);
            // 行走时松开静息弧，尾根下垂、末段舒展。越向梢部越柔软，可以从下凹摆到上挑。
            angle = float.Lerp(angle, .8f - .85f * t, reach);
            angle += sway * (.18f + 1.5f * t * t);
            angle = float.Lerp(angle, .11f + .37f * MathF.Cos(MathF.Tau * t), sit);
            // 拎起时保留根部的向外弧度，让梢部自然挂下，而不是整条挤在地面。
            if (action == Held)
                angle = float.Lerp(angle, .22f + 1.45f * t, .64f);
            angle += breath + (1 - reach) * (tilt + hook * t * t);
            angle += t * (.55f * lag.Y - .48f * lag.X * side);
            // 步波之外还有局部惯性。先滤角度再投影，勾尾时不会缩成一点再翻转。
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
        p[0] = feet - Vector2.UnitY * (Size * (.49f - .345f * Sit));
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
        float scale = MathF.Min(EdgeScale(tailRoom.Left, feet.X - left), EdgeScale(tailRoom.Right, right - feet.X));
        if (scale < 1)
            for (int i = 1; i < p.Length; i++)
                p[i].X = feet.X + scale * (p[i].X - feet.X);
        return new(p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7], p[8],
            p[9], p[10], p[11], p[12], p[13], p[14], p[15], p[16]);
    }
}
