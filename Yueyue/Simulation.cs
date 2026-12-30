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
    public Frame State => new(step, feet, velocity, facing, IsSleeping ? Sleeping : activity,
        Progress, OnFloor, Support, plan, fatigue, displeasure, interactions, IsSleeping
            ? CurrentPose() with { Expression = Expression.Drowsy, Blink = 1, Attentive = false,
                Eyes = default, EyeSide = 0, Head = default }
            : CurrentPose(), Occupied, hidden);

    public Simulation(Workspace workspace, float size, int seed = 27)
    {
        workspace.Validate();
        if (!(float.IsFinite(size) && size > 0)) throw new ArgumentOutOfRangeException(nameof(size));
        desk = workspace;
        Size = size;
        random = new Random(seed);
        deskRandom = new Random(seed ^ 0x517A231B);
        // 心情和摆尾各自抽签，不能改变下一次出行和休息的结果。
        moodRandom = new Random(seed ^ 0x2AC74B16);
        socialRandom = new Random(seed ^ 0x6541BC0D);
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
            if (input.CatchFeet is { } anchor &&
                (input.Kind != Pointer.Down || !float.IsFinite(anchor.X) || !float.IsFinite(anchor.Y)))
                throw new ArgumentException("仅按下时可指定已显示的脚位，坐标须有限。", nameof(inputs));
            while (TimeOf(step + 1) < input.At) Tick(onStep);
            Elapsed = input.At;
            if (plan.Intent == Intent.Sleep && input.Kind == Pointer.Down && HitTest(input.Position)) Wake();
            if (!hidden && plan.Intent != Intent.Sleep) Observe(input);
            var before = interactions;
            var interest = ActiveInterest;
            HandleDrag(input);
            CheckCover();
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
        SetWindows([]);
        activeWindow = null;
        if (cursor.HasValue) ForgetPointer();
        bool grounded = OnFloor;
        bool sidesChanged = desk.Left != workspace.Left || desk.Width != workspace.Width;
        float oldX = feet.X;
        desk = workspace;
        if (activity == Held) feet = drag.UnclampedFeet;
        else if (grounded) feet.Y = desk.Floor;
        feet = Constrain(feet);
        OnDeskChanged(feet.X != oldX, sidesChanged);
        propExit = null; // 原工作区的消散位置已经失效。
        if (activity is Falling or Sliding)
        {
            StopAtEdges();
            if (OnFloor && velocity.Y >= 0 && (activity == Falling || velocity.X == 0)) TouchDown();
        }
    }

    private void Tick(Action<Frame>? onStep)
    {
        Elapsed = TimeOf(++step);
        if (step >= stableAt) activeWindow = pendingWindow;
        if (hidden) TickCover();
        if (!hidden && activity is Walking or Turning && (obstacles.Length != 0 || AvoidingUser)) CheckRoute();
        bool advanced = Interrupted || (!hidden || IsSleeping) && !PauseForReaction();
        if (routineRandom is not null) LearnStep(advanced);
        if (advanced)
        {
            age++;
            if (Interrupted) TickMotion();
            else
            {
                if (routineRandom is null || !TickRest())
                {
                    if (map is null) TickAutonomy();
                    else TickNavigation();
                }
                TickFeeling();
            }
        }
        TickPose();
        CheckCover();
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
    // 退手时长发向左展开近 .40 身高，伸腰时手臂向右约 .405。随原片
    // 收紧轮廓再释放余量；边界跟着动作拍而不是鼠标事件频率变化。
    private bool LeavingSeat => deskExit is { Source: Reading or Working };
    // 织桌、消桌时双手已经在膝上，脱离没有退手片，直接按起坐和换脚帧留位。
    private bool LeavingWithoutReach => DeskPlan && deskExit is null && unfold.Clip is RestClip.Sit or RestClip.Align;
    private float ExitRoom(int end, int span) => deskExit is { } exit
        ? Math.Clamp((end - exit.Elapsed) / (float)span, 0, 1) : 0;
    // 直接起身时，长发在 Sit:63→23 收回，右袖在 Align:9→6 回到普通抓取范围。
    private float HairRoom => LeavingSeat ? ExitRoom(22, 6) :
        LeavingWithoutReach && unfold.Clip == RestClip.Sit ? Math.Clamp((unfold.Frame - 23) / 40f, 0, 1) : 0;
    // 被拎到右边缘时，给挥手的指尖留到 .30 身高，落臂后放回通常的抓点范围。
    private float ArmRoom => unfold.Clip == RestClip.Wave ? .06f * Math.Min(1, unfold.Frame / 24f)
        : LeavingWithoutReach ? .03f * (unfold.Clip == RestClip.Sit ? 1 : Math.Clamp((unfold.Frame - 6) / 3f, 0, 1))
        : LeavingSeat ? .03f * ExitRoom(27, 3) : .18f * ExitRoom(10, 5);
    private float MinX => desk.Left + MathF.Min(Margin + Size * .16f * HairRoom, desk.Width / 2);
    private float MaxX => MathF.Max(MinX, desk.Left + (desk.Width - Margin - Size * ArmRoom));
    // 4D 正面站高不含角尖。普通轻提、甩到最高处和张臂时都要留出头顶。
    private float MinY => MathF.Min(desk.Top + Size * 1.1f, desk.Floor);
    private (float Left, float Right) MotionBounds
    {
        get
        {
            // 伸臂、踢腿和收势期间保留摆动余量，与离椅余量取大值。
            // 撞墙和限位共用此界，不改自主路线或步态目标的范围。
            // 回望中被拎走时侧转的发梢占 .269 倍身高；抱胸仍在普通站姿范围内。
            bool rough = activity == Held && drag.Rough ||
                gripExit?.Origin.Kind is ReactionKind.Struggle or ReactionKind.Limp;
            if (!rough && gripExit?.Walk is null) return (MinX, MaxX);
            float room = MathF.Min(Size * (rough ? .38f : .27f), desk.Width / 2);
            float left = MathF.Max(MinX, desk.Left + room);
            return (left, MathF.Max(left, MathF.Min(MaxX, desk.Left + (desk.Width - room))));
        }
    }

    private Vector2 Constrain(Vector2 p)
    {
        var (left, right) = MotionBounds;
        return new(Math.Clamp(p.X, left, right), Math.Clamp(p.Y, MinY, desk.Floor));
    }

    public bool HitTest(Vector2 position) => HitTest(position, feet);

    private bool HitTest(Vector2 position, Vector2 anchor)
    {
        if (hidden) return false;
        Vector2 local = (position - anchor) / Size;
        return InOval(local, -.76f, .23f, .24f) || InOval(local, -.42f, .2f, .26f)
            || (MathF.Abs(local.X) < .14f && local.Y is >= -.26f and <= 0);
    }

    private static bool InOval(Vector2 p, float y, float rx, float ry)
    {
        var scaled = new Vector2(p.X / rx, (p.Y - y) / ry);
        return scaled.LengthSquared() <= 1;
    }
}
