using System.Numerics;
using Yueyue;
using static Yueyue.Activity;
using static Yueyue.Pointer;
using static Yueyue.Simulation;

static partial class Checks
{
    public static void Navigation()
    {
        Workspace bounds = new(0, 0, 1000, 700);
        Vector2 start = new(500, 700), goal = new(900, 650);
        Workspace wall = new(650, 300, 50, 400);
        var map = new ActivityMap(bounds, 100, [bounds], [wall], [start, goal]);
        var t = new Trial(desk: bounds, localTime: new(14, 0));
        t.Sim.SetActivityMap(map);
        t.Expect(t.Sim.TryWalkTo(goal) && t.Sim.Destination == goal && !t.Sim.TryWalkTo(start),
            "出发后不能在半途偷换目标");
        var last = start;
        bool detour = false, tapped = false;
        for (int i = 0; i < 60 * Hz && t.Sim.Destination != null; i++)
        {
            t.Steps(1);
            var f = t.State;
            t.Expect(f.Grounded && map.IsSafe(f.Feet) && Vector2.Distance(f.Feet, last) < 1,
                "路上穿墙、瞬移或失去支撑");
            last = f.Feet;
            if (f.Feet.Y <= wall.Top) detour = true;
            if (!tapped && f.Feet.Y < 500)
            {
                var hand = t.Hand;
                t.Send(Down, hand);
                t.Steps(4);
                t.Send(Up, hand);
                t.Expect(t.State.Interactions.LastRelease == ReleaseKind.Tap
                    && t.State.Feet == f.Feet && t.State.Progress == f.Progress && t.Sim.Destination == goal,
                    "二维路线上轻点应在原处恢复原步态");
                tapped = true;
            }
        }
        t.Expect(detour && tapped && t.State.Feet == goal && t.State.Plan.Reason == Reason.Arrived
            && t.Sim.Memory.Walk.Preference > 0, "没有完成绕行并记住实际步程");

        var auto = new Trial(desk: bounds);
        auto.Sim.SetActivityMap(map);
        auto.Until(f => f.Plan.Reason == Reason.Arrived, 90 * Hz, "自主出行没有到达");
        auto.Expect(auto.State.Feet == goal, "自主出行没有优先选择可达安全点");
        var handAtGoal = auto.Hand;
        auto.Send(Down, handAtGoal);
        auto.Send(Up, handAtGoal + new Vector2(680, 620) - goal);
        auto.Expect(auto.State.Grounded && auto.State.Feet == new Vector2(724, 620)
            && auto.Sim.Destination == null, "被拖到障碍内应选择最近的合法位置");

        t.Expect(t.Sim.TryWalkTo(start), "不能从安全点返回");
        t.Steps(3 * Hz);
        var split = new ActivityMap(bounds, 100, [bounds], [new(650, 0, 50, 700)], [start]);
        t.Sim.SetActivityMap(split);
        t.Expect(t.State.Activity == Idle && t.Sim.Destination == null && split.IsSafe(t.State.Feet)
            && t.State.Plan.Reason == Reason.WorkspaceChanged, "布局变化后应放弃旧路");
        t.Expect(t.Sim.TryWalkTo(start) && t.Sim.Destination == new Vector2(724, 700),
            "目标已不可达，应停在当前连通域内");
        t.Steps(3 * Hz);
        var step = t.State.Step;
        t.Sim.SyncClock(new(17, 0), TimeSpan.FromHours(3));
        t.Expect(t.State.Step == step && t.State.Activity == Idle && t.Sim.Destination == null
            && t.State.Grounded && split.IsSafe(t.State.Feet), "长时间挂起后不能保留旧路线");
        t.Send(Down, t.Hand);
        t.Sim.SetActivityMap(map);
        t.Send(Cancel);
        t.Expect(t.State.Grounded && map.IsSafe(t.State.Feet) && t.Sim.Destination == null,
            "抓取途中更换地图不能恢复旧路");
        t.Sim.SetWorkspace(new(-100, 0, 800, 550));
        t.Expect(t.State.Feet.Y == 550 && !t.Sim.TryWalkTo(goal), "换工作区后旧地图不再适用");

        Workspace narrow = new(0, 0, 60, 600);
        var vertical = new Trial(desk: narrow);
        vertical.Sim.SetActivityMap(new(narrow, 100, [narrow], [], [new(30, 120)]));
        vertical.Until(f => f.Plan.Reason == Reason.Arrived, 90 * Hz, "纵向区域未能自主出行");
        vertical.Expect(vertical.State.Feet == new Vector2(30, 120), "沿纵向出行没有准确落脚");
        Console.WriteLine("通过：合成地图自主绕行、行走中轻点、异地放下、换图与挂起");
    }
}
