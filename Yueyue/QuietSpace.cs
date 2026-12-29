using System.Numerics;
using static Yueyue.Activity;

namespace Yueyue;

public sealed partial class Simulation
{
    private const int SeatCooldown = 20 * Hz;
    private const float WindowSlop = .06f;
    private Workspace? pendingWindow, activeWindow;
    private long stableAt, nextSeat, nextMove;
    private Vector2 clusterMin, clusterMax;
    private int clusteredMoves;
    private float clusterTravel;
    private long clusterStart, hotUntil;
    private bool AvoidingUser => activeWindow != null || step < hotUntil;
    private Workspace hotArea;

    // 只留选区的包围盒与累计路程，首点可能在选区边缘，不拿它当中心。
    // 路程须比对角线还长，单向掠过、停稳和朝她走直线都不必让路。
    private void ObserveWorkArea(Vector2 point)
    {
        if (map != null) return;
        float radius = .48f * Size;
        var min = Vector2.Min(clusterMin, point);
        var max = Vector2.Max(clusterMax, point);
        var span = max - min;
        if (clusteredMoves == 0 || step - lastMotion > Hz / 2 || Math.Max(span.X, span.Y) > 2 * radius)
        {
            clusterMin = clusterMax = point;
            clusterStart = step;
            clusteredMoves = 1;
            clusterTravel = 0;
            return;
        }
        clusterMin = min;
        clusterMax = max;
        clusterTravel += Vector2.Distance(motionMark, point);
        if (++clusteredMoves < 6 || step - clusterStart < Hz * 3 / 4 ||
            clusterTravel < span.Length() + .12f * Size) return;
        var cluster = min + span / 2;
        hotArea = new(cluster.X - radius, cluster.Y - radius, 2 * radius, 2 * radius);
        hotUntil = step + 6 * Hz;
        if (lookKind is SocialKind.Approach or SocialKind.Watch) lookUntil = step;
    }

    // 窗口拖动、切应用时不跟着走。小抖动相对候选起点比较，慢拖也会重置等待。
    private void ObserveWindow(Workspace? focused)
    {
        if (focused == pendingWindow) return;
        if (focused is { } a && pendingWindow is { } b)
        {
            float epsilon = WindowSlop * Size;
            if (Math.Abs(a.Left - b.Left) < epsilon && Math.Abs(a.Width - b.Width) < epsilon &&
                Math.Abs(a.Top - b.Top) < epsilon && Math.Abs(a.Height - b.Height) < epsilon) return;
        }
        pendingWindow = focused;
        stableAt = step + 90;
    }

    // 只在当前连通的底边内挑选。先留出身体和一个小缓冲，再选最近的一侧。
    // 占满底边的焦点窗不是弹窗：保留两侧角落，不让最大化意味着整天消失。
    private (float Left, float Right) QuietSide((float Left, float Right) room, Workspace area, bool window)
    {
        var (lo, hi) = room;
        if (area.Top >= desk.Floor || area.Floor <= desk.Floor - Size * 1.1f) return room;
        float left = Math.Min(hi, area.Left - Size * (BodyRoom + .1f));
        float right = Math.Max(lo, area.Left + area.Width + Size * (BodyRoom + .1f));
        if (left == hi || right == lo) return room;
        float stride = Size * StrideLength / 2;
        bool before = left - lo >= stride;
        bool after = hi - right >= stride;
        if (window && before && after && feet.X > left && feet.X < right)
        {
            // 已经要让位了，若只有一侧留得下桌椅和完整半步，就选那边。
            // 不为摆桌穿过近期鼠标热区，也不把已经在窗外的她赶到另一边。
            float roomToSit = (SeatLeft + DeskRight - 2 * BodyRoom) * Size + stride;
            bool sitLeft = left - lo >= roomToSit;
            bool sitRight = hi - right >= roomToSit;
            if (sitLeft != sitRight) return sitLeft ? (lo, left) : (right, hi);
        }
        if (!before && !after)
        {
            // 热区几乎占满空隙，仍可朝远离它的一侧走到最后一个落脚点。
            if (!window)
            {
                if (hi - lo <= stride) return room;
                return feet.X - left <= right - feet.X ? (lo, lo + stride) : (hi - stride, hi);
            }
            if (hi - lo < Size * 2.5f) return room;
            float edge = Math.Min(Size * 1.32f, (hi - lo) * .35f);
            left = lo + edge;
            right = hi - edge;
            before = after = true;
        }
        return !after || before && feet.X - left <= right - feet.X ? (lo, left) : (right, hi);
    }

    private (float Left, float Right) QuietRoom
    {
        get
        {
            var room = step < hotUntil ? QuietSide(HardRoom, hotArea, window: false) : HardRoom;
            return activeWindow is { } area ? QuietSide(room, area, window: true) : room;
        }
    }

    private (float Left, float Right) WalkingRoom
    {
        get
        {
            var room = QuietRoom;
            // 她可能已经在新焦点区内。可走出去，但不能再往里走。
            return (Math.Min(room.Left, feet.X), Math.Max(room.Right, feet.X));
        }
    }

    private bool QuietSeat(float x, float right)
    {
        if (!AvoidingUser) return true;
        // 焦点窗口占满桌面时可以留在角落，鼠标所在的小块区域则不能摆桌。
        if (step < hotUntil && Overlaps(hotArea, new(x, feet.Y), SeatLeft, right)) return false;
        var lane = HardRoom;
        var room = QuietRoom;
        return (room.Left == lane.Left || x >= room.Left + (SeatLeft - BodyRoom) * Size) &&
            (room.Right == lane.Right || x <= room.Right - (right - BodyRoom) * Size);
    }

    // 不抢手势、警告、睡眠或起身收势。稳定后只退一次手，等原来的展身动作结束
    // 再走。让位和摆桌各有自己的冷却，不会在两个窗口的边缘来回换脚、搬椅子。
    private bool MakeRoom()
    {
        if (Warning || Replying || unfold != default || gripExit != null ||
            activity is StandingUp or Stretching or Departing) return false;
        if (ChairPlan && plan.Reason != Reason.MovementBreak)
        {
            if (QuietSeat(feet.X, DeskPlan ? DeskRight : SeatRight)) return false;
            UnfoldFrom(activity, age);
            CancelReaction();
            Stand(Reason.MakeRoom);
            nextSeat = step + SeatCooldown;
            return true;
        }
        if (step < nextMove) return false;
        var (lo, hi) = QuietRoom;
        int sign = feet.X < lo ? 1 : feet.X > hi ? -1 : 0;
        if (sign == 0 || !CanStep(sign)) return false;
        if (Inviting)
        {
            WithdrawInvitation();
            return true;
        }
        float half = Size * StrideLength / 2;
        float margin = Math.Min(.34f * Size, (hi - lo - half) / 2);
        float delta = sign > 0 ? lo - feet.X : feet.X - hi;
        float steps = MathF.Ceiling((delta + margin) / half);
        float target = feet.X + sign * Math.Min(steps, 12) * half;
        if (DeskPlan && routineRandom != null) BeginFreeTime();
        plan = new(Intent.Walk, Reason.MakeRoom, target);
        direction = sign;
        StartTravel(TravelClip.TurnOut, TurnTicks);
        nextMove = step + 15 * Hz;
        return true;
    }
}
