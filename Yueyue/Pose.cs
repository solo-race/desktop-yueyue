using System.Numerics;
using static Yueyue.Activity;
using static Yueyue.Expression;

namespace Yueyue;

public sealed partial class Simulation
{
    private const int DwellTicks = 21, DrowsyTicks = 2 * Hz;
    private Vector2? stillPoint;
    private Vector2 focus, eyes, head;
    private int dwell;
    private long lookUntil, surpriseUntil, happyUntil, proudUntil, nextTap;

    private bool Attentive => step < lookUntil;
    private Expression Mood => step < surpriseUntil ? Surprised
        : displeasure > 0 ? Grumpy
        : step < happyUntil ? Happy
        : step < proudUntil ? Proud
        : activity == Seated && age >= DrowsyTicks && !Attentive ? Drowsy : Calm;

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
        Vector2 eyeOrigin = feet - new Vector2(0, Size * (.84f - .37f * Sit));
        // 同一停留点只触发一次。持握和落地中不计时。
        if (!Interrupted && stillPoint is { } p && dwell < DwellTicks && ++dwell == DwellTicks
            && Vector2.Distance(p, eyeOrigin) <= 2.4f * Size)
        {
            focus = p;
            lookUntil = step + 2 * Hz;
        }

        // 使用屏幕方向，不随角色翻面而镜像。
        Vector2 gaze = Attentive
            ? Vector2.Clamp((focus - eyeOrigin) / Size, -Vector2.One, Vector2.One)
            : activity == Looking ? new(.8f * MathF.Sin(Progress * MathF.Tau), -.2f)
            : activity == Turning && clip == TravelClip.TurnOut ? new(direction * .55f, 0)
            : new(facing * (activity == Walking ? .45f : .08f), 0);
        eyes = Vector2.Lerp(eyes, gaze, .45f);
        head = Vector2.Lerp(head, gaze, .12f);
        TickTail();
    }

    // 按住但尚未拎离地面时沿用按下那一刻的身体。Held 仍有自己的计时，
    // 接住下落中的月月也不会误用上一次暂停的动作。
    private (Activity Action, float Phase) Body => activity == Held && drag.CanTap && !drag.Lifted
        ? (paused.Activity, Phase(paused.Activity, paused.Age, paused.Duration))
        : (activity, Progress);

    private float Sit => Body.Action switch
    {
        SittingDown => Body.Phase,
        Seated => 1,
        StandingUp => 1 - Body.Phase,
        _ => 0
    };

    private Pose CurrentPose()
    {
        float blink = MathF.Max(0, 1 - MathF.Abs(step % 229 - 170) / 5f);
        var (action, phase) = Body;
        Travel travel = action is Walking or Turning ? new(clip, direction, phase) : default;
        return new(Mood, Attentive, eyes, head, Mood == Drowsy ? .55f + .45f * blink : blink,
            CurrentTail(), travel, Sit);
    }
}
