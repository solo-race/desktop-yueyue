using System.Numerics;
using static Yueyue.Activity;
using static Yueyue.TravelClip;

namespace Yueyue;

public sealed partial class Simulation
{
    private ActivityMap? map;
    private Vector2[] route = [];
    private int leg;
    private Vector2 legStart;
    private float legPhase;

    public Vector2? Destination => route.Length == 0 ? null : route[^1];

    // 地图用当前工作区的绝对坐标。更换布局不沿用旧路线，也不能在放手时恢复旧步态。
    public void SetActivityMap(ActivityMap? layout)
    {
        if (layout == map) return;
        if (layout != null && (obstacles.Length != 0 || pendingWindow != null))
            throw new ArgumentException("请先撤销底边保护区。", nameof(layout));
        if (layout is not null && (layout.Bounds != desk || layout.Size != Size))
            throw new ArgumentException("活动地图的工作区和身高须与模拟一致。", nameof(layout));
        activeWindow = null;
        if (cursor.HasValue) ForgetPointer();
        map = layout;
        route = [];
        if (activity == Held && drag.CanTap) Detach();
        propExit = null;
        if (activity == Held)
        {
            paused = (Idle, 0, Hz, default);
            plan = new(Intent.Idle, Reason.WorkspaceChanged);
            return;
        }
        feet = map?.Nearest(feet) ?? new Vector2(feet.X, desk.Floor);
        if (activity is Walking or Turning || Interrupted)
        {
            CancelReaction();
            Stand(Reason.WorkspaceChanged);
        }
    }

    // 可指定一个希望到达的位置。被挡住时实际终点是可达域内离它最近的点。
    public bool TryWalkTo(Vector2 desired)
    {
        // 正面挥手片不能贴到起步转身上。让这一次招呼和收袖完成后再出发。
        if (map is null || activity is not (Idle or Looking) || plan.Intent is Intent.Read or Intent.Work ||
            Inviting && lookKind == SocialKind.Greet || unfold.Clip == RestClip.Wave)
            return false;
        return StartRoute(map.Route(feet, desired), Reason.Wander);
    }

    private bool StartRoute(Vector2[] path, Reason reason)
    {
        if (path.Length == 0) return false;
        route = path;
        leg = 0;
        direction = path[0].X == feet.X ? facing : Math.Sign(path[0].X - feet.X);
        plan = new(Intent.Walk, reason, path[^1].X);
        StartTravel(TurnOut, TurnTicks);
        return true;
    }

    private void TickNavigation()
    {
        // 转身、起步、收步仍交给原动作层。只有二维路径的迈步按折线路程计相位。
        if (activity == Walking && clip == Lift && age >= duration)
        {
            gait = 0;
            StartLeg();
            return;
        }
        if (activity == Walking && clip == Stride)
        {
            WalkLeg();
            return;
        }
        TickAutonomy();
        if (activity is not (Walking or Turning)) route = [];
        // 平面上还可以沿纵向走，窄而高的区域不必等待一次不可能的横向出行。
        bool vertical = activity == Looking && !ChairPlan && !Inviting && MaxX - MinX < 3 * StrideLength * Size;
        if (age != 0 || !(vertical || activity == Turning && clip == TurnOut)) return;
        if (ChairPlan && !vertical)
        {
            var target = new Vector2(plan.TargetX!.Value, feet.Y);
            var travel = map!.Route(feet, target);
            if (travel.Length == 0 || travel[^1] != target) Stand(Reason.Pause);
            else
            {
                route = travel;
                leg = 0;
                direction = travel[0].X == feet.X ? facing : Math.Sign(travel[0].X - feet.X);
            }
            return;
        }
        float y = desk.Top + Size + random.NextSingle() * (desk.Height - Size);
        var desired = new Vector2(plan.TargetX ?? feet.X, y);
        var path = map!.Wander(feet, desired);
        if (!StartRoute(path, vertical ? Reason.Wander : plan.Reason) && !vertical) Stand(Reason.Pause);
    }

    private void StartLeg()
    {
        legStart = feet;
        legPhase = gait;
        var delta = route[leg] - feet;
        if (delta.X != 0) facing = direction = Math.Sign(delta.X);
        float cycles = delta.Length() / (Size * StrideLength);
        int cruise = Math.Max(1, (int)MathF.Round(cycles * StrideTicks));
        StartTravel(Stride, cruise + Math.Min(RampTicks, cruise));
    }

    private void WalkLeg()
    {
        var target = route[leg];
        var old = feet;
        // 拐点先减速再转向；短段使用对称三角速度，不能一步越过拐角。
        int ramp = Math.Min(RampTicks, duration / 2);
        int edge = Math.Min(age, duration - age);
        float t = (age - ramp * .5f) / (duration - ramp);
        if (edge < ramp)
        {
            float d = edge * edge / (2f * ramp * (duration - ramp));
            t = edge == age ? d : 1 - d;
        }
        feet = age == duration ? target : legStart + (target - legStart) * t;
        var delta = feet - old;
        velocity = delta * Hz;
        fatigue = MathF.Min(1, fatigue + delta.Length() / Size * .14f);
        gait = (legPhase + Vector2.Distance(legStart, feet) / (Size * StrideLength)) % 1;
        if (age < duration) return;
        velocity = default;
        if (++leg < route.Length) StartLeg();
        else StartTravel(gait is > .25f and < .75f ? PlantRight : PlantLeft, 18);
    }

    // 地图模式是二维活动面，不将每个区域都当作会坠落的窗口边缘。
    // 允许手持时跨过障碍和空隙，放下时只投影到最近的安全位置。
    private void PlaceOnMap(ReleaseKind kind)
    {
        velocity = default;
        if (drag.CanTap && (kind == ReleaseKind.Tap || !drag.Lifted && feet == drag.Origin && !drag.Rough))
        {
            feet = drag.Origin;
            (activity, age, duration, velocity) = paused;
            return;
        }
        route = [];
        feet = map!.Nearest(feet);
        Stand(drag.Rough ? Reason.Upset : Reason.Relocated);
    }
}
