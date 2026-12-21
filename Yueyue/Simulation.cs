using System.Numerics;
using static Yueyue.Activity;

namespace Yueyue;

public sealed partial class Simulation
{
    public const int Hz = 60;
    private const float Dt = 1f / Hz;
    private long step;
    private Workspace desk;
    private Vector2 feet, velocity, grip;
    private Activity activity = Idle;
    private int age, releases;
    private const int LandingSteps = 14;

    public TimeSpan Elapsed { get; private set; }
    public float Size { get; }
    public Frame State => new(step, feet, velocity, activity,
        activity == Landing ? (float)age / LandingSteps : 0, OnFloor, releases);

    public Simulation(Workspace workspace, float size, int seed = 27)
    {
        workspace.Validate();
        if (!(float.IsFinite(size) && size > 0)) throw new ArgumentOutOfRangeException(nameof(size));
        desk = workspace;
        Size = size;
        feet = new(desk.Left + desk.Width / 2, desk.Floor);
    }

    // 用绝对步号取整，不累计舍入到 TimeSpan 后的 1/60 秒误差。
    public static TimeSpan TimeOf(long tick) =>
        TimeSpan.FromTicks((tick * TimeSpan.TicksPerSecond + Hz - 1) / Hz);

    public void Advance(TimeSpan elapsed, ReadOnlySpan<Input> inputs = default, Action<Frame>? onStep = null)
    {
        if (elapsed < TimeSpan.Zero) throw new ArgumentOutOfRangeException(nameof(elapsed));
        TimeSpan end = Elapsed + elapsed;
        foreach (var input in inputs)
        {
            if (input.At < Elapsed || input.At > end || !float.IsFinite(input.Position.X)
                || !float.IsFinite(input.Position.Y))
                throw new ArgumentException("输入须在当前时间段内按时间排序，坐标须有限。", nameof(inputs));
            while (TimeOf(step + 1) < input.At) Tick(onStep);
            Elapsed = input.At;
            Handle(input);
        }
        while (TimeOf(step + 1) <= end) Tick(onStep);
        Elapsed = end;
    }

    private void Tick(Action<Frame>? onStep)
    {
        Elapsed = TimeOf(++step);
        age++;
        if (activity == Falling)
        {
            velocity.Y += 9 * Size * Dt;
            feet = Constrain(feet + velocity * Dt);
            if (OnFloor)
            {
                velocity = default;
                Begin(Landing);
            }
        }
        else if (activity == Landing && age >= LandingSteps) Begin(Idle);
        onStep?.Invoke(State);
    }

    private void Begin(Activity next)
    {
        activity = next;
        age = 0;
    }

    private bool OnFloor => feet.Y == desk.Floor;
    private float Margin => MathF.Min(Size * .24f, desk.Width / 2);
    private Vector2 Constrain(Vector2 p) => new(
        Math.Clamp(p.X, desk.Left + Margin, desk.Left + (desk.Width - Margin)),
        Math.Clamp(p.Y, MathF.Min(desk.Top + Size, desk.Floor), desk.Floor));

    public bool HitTest(Vector2 position)
    {
        Vector2 local = (position - feet) / Size;
        return InOval(local, -.76f, .23f, .24f) || InOval(local, -.42f, .2f, .26f)
            || (MathF.Abs(local.X) < .14f && local.Y is >= -.26f and <= 0);
    }

    private static bool InOval(Vector2 p, float y, float rx, float ry)
    {
        var scaled = new Vector2(p.X / rx, (p.Y - y) / ry);
        return scaled.LengthSquared() <= 1;
    }

    private void Handle(Input input)
    {
        if (input.Kind == Pointer.Down && activity != Held && HitTest(input.Position))
        {
            grip = input.Position - feet;
            velocity = default;
            Begin(Held);
        }
        if (activity != Held) return;
        if (input.Kind is Pointer.Move or Pointer.Up) feet = Constrain(input.Position - grip);
        if (input.Kind is Pointer.Up or Pointer.Cancel)
        {
            releases++;
            Begin(OnFloor ? Idle : Falling);
        }
    }
}
