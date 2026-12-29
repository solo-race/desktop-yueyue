using System.Numerics;
using static Yueyue.Activity;
using static Yueyue.TravelClip;

namespace Yueyue;

public sealed partial class Simulation
{
    public const int MaxObstacles = 12;
    // 普通步态和回望的发梢略宽于点击区。椅子、桌子和张臂另算。
    private const float BodyRoom = .30f;
    private Workspace[] obstacles = [];
    private ActivityMap? floor;
    private bool hidden;
    private long hiddenSince, lastConflict;
    private float? escapeX;

    public void SetWindows(ReadOnlySpan<Workspace> protectedAreas, Workspace? focused = null)
    {
        if (protectedAreas.Length > MaxObstacles || map != null && (!protectedAreas.IsEmpty || focused != null))
            throw new ArgumentException("只在底边模式接收最多 12 个保护区。", nameof(protectedAreas));
        focused?.Validate();
        if (protectedAreas.SequenceEqual(obstacles))
        {
            ObserveWindow(focused);
            return;
        }
        foreach (var area in protectedAreas) area.Validate();
        ObserveWindow(focused);
        obstacles = protectedAreas.ToArray();
        floor = obstacles.Length == 0 ? null : ActivityMap.Floor(desk, Size, obstacles, BodyRoom * Size);
        if (Inviting && obstacles.Length != 0) WithdrawInvitation();
        CheckCover();
    }

    private (float Left, float Right) HardRoom => obstacles.Length == 0 ? (MinX, MaxX)
        : floor?.LaneAt(feet) ?? (feet.X, feet.X);

    // 拎起和松手的收势中，蹬腿和肩下旋转都可能把鞋尖送到脚下锚点以下。
    private float FootBottom(Vector2 at) => Math.Min(desk.Floor, at.Y + .05f * Size);

    private bool Overlaps(Workspace area, Vector2 at, float left, float right) =>
        area.Top < FootBottom(at) && area.Floor > at.Y - 1.1f * Size &&
        at.X > area.Left - right * Size && at.X < area.Left + area.Width + left * Size;

    private bool Covered(Vector2 at, float left, float right)
    {
        foreach (var area in obstacles)
            if (Overlaps(area, at, left, right)) return true;
        return false;
    }

    private bool SeatBlocked(float x, Intent intent)
    {
        float right = intent is Intent.Read or Intent.Work ? DeskRight : SeatRight;
        return Covered(new(x, feet.Y), SeatLeft, right) || !QuietSeat(x, right);
    }

    // 布局可能在转身甚至途中变化。没碰到剩余路段的变化不改一拍，若只放不下
    // 目的地的桌椅，仍按原路径走完，但不在转正时直接进入召唤。
    private void CheckRoute()
    {
        float target = plan.TargetX!.Value;
        // 让路只定一次终点。用户换窗口不追着改道，但随时让位于硬遮挡。
        var (min, max) = plan.Reason == Reason.MakeRoom ? HardRoom : WalkingRoom;
        float limit = Math.Clamp(target, min, max);
        if (limit == target && (!ChairPlan || plan.Reason == Reason.MovementBreak ||
            !SeatBlocked(target, plan.Intent))) return;
        if (DeskPlan && routineRandom != null) BeginFreeTime();
        CancelBedtime();
        plan = new(Intent.Walk, Reason.MakeRoom, target);
        if (limit == target) return;

        // 从原终点减整步，保留已走过的步幅、相位和减速段。贴脸弹出、连半步
        // 都收不住时改用原地收脚，回望也在这里结束，不再恢复原来的余程。
        float half = Size * StrideLength / 2;
        int trim = (int)MathF.Ceiling(Math.Abs(target - limit) / half);
        float end = target - direction * trim * half;
        int shorter = duration - trim * (StrideTicks / 2);
        bool stopping = reaction is { Kind: ReactionKind.LookBack, Tick: >= 0 };
        if (!stopping && end >= min && end <= max && direction * (end - feet.X) > .04f * Size &&
            (clip is TurnOut or Lift || clip == Stride && shorter - RampTicks >= Math.Max(age, RampTicks)))
        {
            plan = plan with { TargetX = end };
            if (clip == Stride) duration = shorter;
            if (Warning) RequestStop();
            return;
        }
        plan = plan with { TargetX = feet.X };
        velocity = default;
        if (stopping && reaction.Tick >= 108) FinishWarning();
        remainingSteps = 0;
        if (clip == TurnOut)
        {
            clip = TurnIn;
            age = TurnTicks - age;
        }
        else if (clip is Stride or Lift)
            StartTravel(clip == Stride && gait is > .25f and < .75f ? PlantRight : PlantLeft, 18);
    }

    private (float Left, float Right) Clearance
    {
        get
        {
            if (ChairPlan && plan.Reason != Reason.MovementBreak &&
                Body.Action is Aligning or Summoning or SittingDown or Seated or Furnishing or Reading or
                    Working or Looking or Clearing or StandingUp or Stretching)
                return (SeatLeft, DeskPlan ? DeskRight : SeatRight);
            if (Body.Action is Held or Falling or Sliding or Landing || unfold != default ||
                gripExit != null || Inviting && lookKind == SocialKind.Greet)
                return (.43f, .45f);
            return (BodyRoom, BodyRoom);
        }
    }

    private Footprint Occupied
    {
        get
        {
            var (left, right) = Clearance;
            return new(feet.X - left * Size, feet.Y - 1.1f * Size, feet.X + right * Size, FootBottom(feet));
        }
    }

    // 从宿主换布局、按下/松手到物理落地，均可能在两次绘制之间改变占用范围。
    // 先撤冲突的原地残影；新弹窗挡住身体时当拍禁画、禁拾取，但不丢手里的松手事件。
    private void CheckCover()
    {
        // 睡着后不能连人带椅挪走。遇到稳定的焦点窗也暂隐，睡眠照常计时。
        bool shelter = IsSleeping && !QuietSeat(feet.X, SeatRight);
        if (obstacles.Length == 0 && !shelter) return;
        if (propExit is { } exit && Covered(exit.Feet, SeatLeft, DeskRight)) propExit = null;
        var (left, right) = Clearance;
        if (!shelter && !Covered(feet, left, right)) return;
        if (!hidden || step - lastConflict > 1) hiddenSince = step;
        lastConflict = step;
        if (hidden) return;
        hidden = true;
        ForgetPointer();
        headGesture = default;
    }

    private void TickCover()
    {
        if (step - lastConflict >= (activity == Held ? 6 : Hz))
        {
            hidden = false;
            escapeX = null;
            return;
        }
        // 短菜单不拆掉桌子、不翻下一页。手持和下落照常结算，睡着也不叫醒。
        if (Interrupted || IsSleeping || step - hiddenSince < Hz || obstacles.Length == 0 ||
            escapeX == null && step - lastConflict > 1) return;
        // 持续冲突之间可能只空出几秒；先观察一段安静时间，不反复起手织椅。
        nextSeat = step + SeatCooldown;
        if (activity != Idle || plan.Reason != Reason.MakeRoom)
        {
            if (ChairPlan) UnfoldFrom(activity, age);
            propExit = null;
            CancelReaction();
            Stand(Reason.MakeRoom);
        }
        if (unfold != default || floor == null || escapeX == null && floor.IsSafe(feet)) return;

        // 窗口直接盖住了起点，不能从障碍里调用 Route，也不能瞬移到另一块。
        // 只在遮挡下按正常步速退出；窗口微动时优先留在上次选中的一侧。
        var nearest = floor.Nearest(new(escapeX ?? feet.X, desk.Floor));
        var (min, max) = floor.LaneAt(nearest)!.Value;
        float pad = Math.Min(Size * .16f, (max - min) / 2);
        float goal = Math.Clamp(nearest.X, min + pad, Math.Max(min + pad, max - pad));
        escapeX = goal;
        float speed = Size * StrideLength / StrideTicks;
        feet.X += Math.Clamp(goal - feet.X, -speed, speed);
    }
}
