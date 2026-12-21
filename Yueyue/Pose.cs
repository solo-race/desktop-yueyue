using System.Numerics;
using static Yueyue.Activity;
using static Yueyue.Expression;

namespace Yueyue;

public sealed partial class Simulation
{
    private Vector2? stillPoint;
    private Vector2 focus, eyes, head;
    private Vector2 previousRoot, heartOffset;
    private int dwell;
    private long lookUntil, surpriseUntil, happyUntil, proudUntil, nextTap;

    private bool Attentive => step < lookUntil;
    private Expression Mood => step < surpriseUntil ? Surprised
        : displeasure > 0 ? Grumpy
        : step < happyUntil ? Happy
        : step < proudUntil ? Proud
        : activity == Seated && age >= 2 * Hz && !Attentive ? Drowsy : Calm;

    private void ReactToTap()
    {
        if (step >= nextTap && displeasure == 0 && random.Next(2) == 0)
            happyUntil = step + 84;
        nextTap = step + 2 * Hz; // 连点期间不重新抽签，也不续时。
    }

    private void ReactToLift()
    {
        happyUntil = proudUntil = 0;
        surpriseUntil = step + 22;
    }

    private void Upset()
    {
        ReactToLift();
        displeasure = 1;
    }

    private void Celebrate()
    {
        if (displeasure == 0) proudUntil = step + 90;
    }

    private void Observe(Input input)
    {
        if (input.Kind is Pointer.Leave or Pointer.Cancel) stillPoint = null;
        else
        {
            if (stillPoint is { } p && Vector2.Distance(p, input.Position) < Size * .07f) return;
            stillPoint = input.Position;
        }
        dwell = 0;
        lookUntil = Math.Min(lookUntil, step + 24); // 指针移开，目光在原地稍作停留。
    }

    private void TickPose()
    {
        displeasure = MathF.Max(0, displeasure - Dt / 12);
        Vector2 eyeOrigin = feet - new Vector2(0, Size * (.76f - .14f * Sit));
        // 同一停留点只触发一次。持握和落地中不计时。
        if (!Interrupted && stillPoint is { } p && dwell < 21 && ++dwell == 21
            && Vector2.Distance(p, eyeOrigin) <= 2.4f * Size)
        {
            focus = p;
            lookUntil = step + 2 * Hz;
        }

        // 使用屏幕方向，不随角色翻面而镜像。
        Vector2 gaze = Attentive
            ? Vector2.Clamp((focus - eyeOrigin) / Size, -Vector2.One, Vector2.One)
            : activity == Looking ? new(.8f * MathF.Sin(Progress * MathF.Tau), -.2f)
            : new(facing * (activity == Walking ? .45f : .08f), 0);
        eyes = Vector2.Lerp(eyes, gaze, .45f);
        head = Vector2.Lerp(head, gaze, .12f);
        TickTail();
    }

    private float Sit => activity switch
    {
        SittingDown => Progress,
        Seated => 1,
        StandingUp => 1 - Progress,
        _ => 0
    };
    private Vector2 TailRoot => feet + Size * new Vector2(-.12f * facing, -.38f + .14f * Sit);

    private void TickTail()
    {
        float phase = step % 180 * (MathF.Tau / 180);
        float swing = Mood == Happy ? .14f * MathF.Sin(phase * 4) : .04f * MathF.Sin(phase);
        float lift = Mood switch
        {
            Proud => .24f,
            Surprised => .18f + .08f * MathF.Sin(phase * 15),
            Grumpy => -.12f,
            _ => 0
        };
        var target = new Vector2(-facing * (.44f + .4f * swing), -.04f - lift + swing);
        Vector2 root = TailRoot;
        // 尾尖稍落后于尾根；突然拖动时限制拉伸，避免整条尾巴留在原地。
        var lag = Vector2.Clamp(heartOffset + (previousRoot - root) / Size - target,
            new(-.16f), new(.16f));
        heartOffset = step == 0 ? target : target + .78f * lag;
        previousRoot = root;
    }

    private Pose CurrentPose()
    {
        Vector2 root = TailRoot;
        var tail = new Tail(root,
            root + Size * new Vector2(-.2f * facing, .21f),
            root + Size * new Vector2(heartOffset.X * 1.25f, .16f + .5f * heartOffset.Y),
            root + Size * heartOffset);
        float blink = MathF.Max(0, 1 - MathF.Abs(step % 229 - 170) / 5f);
        return new(Mood, Attentive, eyes, head, Mood == Drowsy ? .55f + .45f * blink : blink, tail);
    }
}
