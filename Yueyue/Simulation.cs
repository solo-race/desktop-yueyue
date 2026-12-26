using System.Numerics;
using static Yueyue.Activity;

namespace Yueyue;

public sealed partial class Simulation
{
    public const int Hz = 60;
    private const float Dt = 1f / Hz;
    private readonly Random random;
    private long step;
    private Workspace desk;
    private Vector2 feet, velocity;
    private int facing = 1;
    private Activity activity = Idle;
    private int age, duration;
    private Plan plan = new(Intent.Idle, Reason.Start);
    private float fatigue, displeasure;
    private Interactions interactions;

    public TimeSpan Elapsed { get; private set; }
    public float Size { get; }
    public Frame State => new(step, feet, velocity, facing, IsSleeping ? Sleeping : activity,
        Progress, OnFloor, Support, plan, fatigue, displeasure, interactions, IsSleeping
            ? CurrentPose() with { Expression = Expression.Drowsy, Blink = 1, Attentive = false, Eyes = default, Head = default }
            : CurrentPose());

    public Simulation(Workspace workspace, float size, int seed = 27)
    {
        workspace.Validate();
        if (!(float.IsFinite(size) && size > 0)) throw new ArgumentOutOfRangeException(nameof(size));
        desk = workspace;
        Size = size;
        random = new Random(seed);
        // 摆尾的抽签不能改变下一次出行、休息或轻点的结果。
        tailRandom = new Random(~seed);
        feet = new(desk.Left + desk.Width / 2, desk.Floor);
        Begin(Idle, 2 * Hz);
        TickPose();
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
            if (plan.Intent == Intent.Sleep && input.Kind == Pointer.Down && HitTest(input.Position)) Wake();
            if (plan.Intent != Intent.Sleep) Observe(input);
            var before = interactions;
            var interest = ActiveInterest;
            HandleDrag(input);
            if (routineRandom is not null) LearnGesture(before, interest);
        }
        while (TimeOf(step + 1) <= end) Tick(onStep);
        Elapsed = end;
    }

    public void SetWorkspace(Workspace workspace)
    {
        workspace.Validate();
        if (desk == workspace) return;
        if (map is not null) SetActivityMap(null);
        bool grounded = OnFloor;
        float oldX = feet.X;
        desk = workspace;
        if (activity == Held) feet = drag.UnclampedFeet;
        else if (grounded) feet.Y = desk.Floor;
        feet = Constrain(feet);
        OnDeskChanged(feet.X != oldX);
        if (activity is Falling or Sliding)
        {
            StopAtEdges();
            if (OnFloor && velocity.Y >= 0 && (activity == Falling || velocity.X == 0)) TouchDown();
        }
    }

    private void Tick(Action<Frame>? onStep)
    {
        Elapsed = TimeOf(++step);
        age++;
        if (routineRandom is not null) LearnStep();
        if (routineRandom is null || !TickRest())
        {
            if (Interrupted) TickMotion();
            else if (routineRandom is null || !TickRoutine())
            {
                if (map is null) TickAutonomy();
                else TickNavigation();
            }
        }
        TickPose();
        onStep?.Invoke(State);
    }

    private bool Interrupted => activity is Held or Falling or Landing or Sliding;

    private void Begin(Activity next, int steps = 0)
    {
        activity = next;
        duration = steps;
        age = 0;
    }

    private float Progress => Phase(activity, age, duration);
    private float Phase(Activity action, int ticks, int length) => action == Walking && clip == TravelClip.Stride
        ? gait : MathF.Min(1, (float)ticks / (length > 0 ? length : 15));

    private bool OnFloor => map is null ? feet.Y == desk.Floor : activity != Held && map.IsSafe(feet);
    private float Margin => MathF.Min(Size * .24f, desk.Width / 2);
    private float MinX => desk.Left + Margin;
    private float MaxX => MathF.Max(MinX, desk.Left + (desk.Width - Margin));
    private Vector2 Constrain(Vector2 p) => new(
        Math.Clamp(p.X, MinX, MaxX),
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
}
