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
    // 宿主在推进前提供的当前倾向；只在空闲决策点采样，不触发动作。
    public bool WorkHint { get; set; }
    public Frame State => new(step, feet, velocity, facing, activity, Progress, OnFloor, Support,
        plan, fatigue, displeasure, interactions, CurrentPose());

    public Simulation(Workspace workspace, float size, int seed = 27)
    {
        workspace.Validate();
        if (!(float.IsFinite(size) && size > 0)) throw new ArgumentOutOfRangeException(nameof(size));
        desk = workspace;
        Size = size;
        random = new Random(seed);
        deskRandom = new Random(seed ^ 0x517A231B);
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
            Observe(input);
            HandleDrag(input);
        }
        while (TimeOf(step + 1) <= end) Tick(onStep);
        Elapsed = end;
    }

    public void SetWorkspace(Workspace workspace)
    {
        workspace.Validate();
        if (desk == workspace) return;
        bool grounded = OnFloor;
        bool sidesChanged = desk.Left != workspace.Left || desk.Width != workspace.Width;
        float oldX = feet.X;
        desk = workspace;
        if (activity == Held) feet = drag.UnclampedFeet;
        else if (grounded) feet.Y = desk.Floor;
        feet = Constrain(feet);
        OnDeskChanged(feet.X != oldX, sidesChanged);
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
        if (Interrupted) TickMotion();
        else TickAutonomy();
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

    private bool OnFloor => feet.Y == desk.Floor;
    private float Margin => MathF.Min(Size * .24f, desk.Width / 2);
    // 退手时长发向左展开近 .40 身高，伸腰时手臂向右约 .405。随原片
    // 收紧轮廓再释放余量；边界跟着动作拍而不是鼠标事件频率变化。
    private bool LeavingSeat => deskExit is { Source: Reading or Working };
    private float ExitRoom(int end, int span) => deskExit is { } exit
        ? Math.Clamp((end - exit.Elapsed) / (float)span, 0, 1) : 0;
    private float MinX => desk.Left + (LeavingSeat
        ? MathF.Min(Margin + Size * .16f * ExitRoom(15, 7), desk.Width / 2) : Margin);
    private float MaxX => MathF.Max(MinX, desk.Left + (desk.Width - Margin -
        Size * (LeavingSeat ? .03f * ExitRoom(25, 3) : .18f * ExitRoom(10, 5))));
    private float MinY => MathF.Min(desk.Top + Size * (1 + .10f * ExitRoom(LeavingSeat ? 30 : 12, 3)), desk.Floor);
    private Vector2 Constrain(Vector2 p) => new(
        Math.Clamp(p.X, MinX, MaxX),
        Math.Clamp(p.Y, MinY, desk.Floor));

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
