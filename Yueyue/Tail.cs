using System.Numerics;
using static Yueyue.Activity;
using static Yueyue.Expression;

namespace Yueyue;

public sealed partial class Simulation
{
    // 从骨盆向外看，顺时针为正。先松垂再舒展，末段下弯、内收并放松。
    private static ReadOnlySpan<float> RestAngles =>
        [43, 32, 20, 9, 0, -5, -5, 1, 14, 33, 56, 82, 105, 122, 124, 110];

    private readonly (float Side, float Angle)[] joints = new (float, float)[16];
    private Vector2 previousFeet;

    private void TickTail()
    {
        float breath = MathF.Sin(step % 210 * (MathF.Tau / 210));
        float wag = MathF.Sin(step % 72 * (MathF.Tau / 72));
        float side = -facing;
        // 转身时从背后绕过，而不是把尾尖翻过头顶或突然镜像。
        var (action, phase) = Body;
        if (action == Turning && clip == TravelClip.TurnOut && reversing)
            side *= MathF.Abs(MathF.Cos(phase * MathF.PI));

        float tilt = .055f * breath;
        float hook = Attentive && !Interrupted ? -3.45f : 0;
        switch (Mood)
        {
            case Happy:
                side *= .8f + .2f * wag;
                tilt += .24f * wag;
                hook = -1.15f;
                break;
            case Proud: tilt -= .46f; hook = -3.2f; break;
            case Surprised: hook = -2.7f; break;
            case Grumpy: tilt += .13f; break;
            case Drowsy: tilt *= .25f; break;
        }
        if (action == Walking && clip == TravelClip.Stride)
            tilt += .15f * MathF.Sin(MathF.Tau * gait) + .045f * MathF.Sin(2 * MathF.Tau * gait);
        if (activity == Landing) hook = -2.5f * MathF.Sin(MathF.PI * Progress);
        var lag = step == 0 ? Vector2.Zero :
            Vector2.Clamp((previousFeet - feet) / Size * 6, new(-.7f), new(.7f));
        previousFeet = feet;
        float sit = Sit;
        for (int i = 0; i < joints.Length; i++)
        {
            float t = i / 15f;
            float angle = RestAngles[i] * (MathF.PI / 180);
            angle = float.Lerp(angle, .11f + .37f * MathF.Cos(MathF.Tau * t), sit);
            // 拎起时保留根部的向外弧度，让梢部自然挂下，而不是整条挤在地面。
            if (action == Held)
                angle = float.Lerp(angle, .22f + 1.45f * t, .64f);
            angle += tilt + hook * t * t + t * (.55f * lag.Y - .48f * lag.X * side);
            // 60 Hz 时末节比根部多滞后约 9 步。先滤角度再投影，勾尾时不会缩成一点再翻转。
            float gain = step == 0 ? 1 : 1 / (2 + 8.7f * t);
            var (oldSide, oldAngle) = joints[i];
            joints[i] = (float.Lerp(oldSide, side, gain), float.Lerp(oldAngle, angle, gain));
        }
    }

    private Tail CurrentTail()
    {
        Span<Vector2> p = stackalloc Vector2[17];
        p[0] = feet - Vector2.UnitY * (Size * (.49f - .345f * Sit));
        // 根部立即跟随抓取和工作区改动。近地时把向下的分量转入景深，给心尖留空间。
        float limit = feet.Y - .055f * Size;
        for (int i = 0; i < joints.Length; i++)
        {
            var (side, angle) = joints[i];
            var (sin, cos) = MathF.SinCos(angle);
            var delta = new Vector2(side * cos, sin) * (.61f * Size / 16);
            if (delta.Y > 0) delta.Y *= MathF.Min(1, (limit - p[i].Y) / (.06f * Size));
            p[i + 1] = p[i] + delta;
        }
        return new(p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7], p[8],
            p[9], p[10], p[11], p[12], p[13], p[14], p[15], p[16]);
    }
}
