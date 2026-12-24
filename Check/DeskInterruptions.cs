using System.Numerics;
using Yueyue;
using static Yueyue.Activity;
using static Yueyue.Pointer;

static partial class Checks
{
    private static void PauseDesk()
    {
        var t = DeskTrial();
        void Pause()
        {
            var before = t.State;
            bool Frozen(Frame f) => f.Plan == before.Plan && f.Feet == before.Feet &&
                f.Pose.Rest == before.Pose.Rest && f.Pose.Sit == before.Pose.Sit &&
                f.Pose.Desk == before.Pose.Desk && f.Pose.Travel == before.Pose.Travel;

            foreach (var release in new[] { ReleaseKind.Tap, ReleaseKind.Place, ReleaseKind.Cancel })
            {
                t.Send(Down, t.Hand);
                t.Send(Move, t.Hand + new Vector2(5, -4));
                t.Steps(release == ReleaseKind.Tap ? 4 : 60,
                    f => t.Expect(f.Activity == Held && Frozen(f), "按住时桌前动作或道具进度改变"));
                t.Send(release == ReleaseKind.Cancel ? Cancel : Up, t.Hand);
                t.Expect(t.State.Activity == before.Activity && t.State.Progress == before.Progress &&
                    t.State.Interactions.LastRelease == release && Frozen(t.State), "原地松手未恢复原拍");
            }
        }

        t.Until(f => f.Activity == Furnishing && f.Pose.Rest.Tick == 56, 7200, "没有开始织书");
        Pause();
        t.Steps(16 + 120);
        Pause();
        t.Steps(105 + 1800 + 24);
        t.Expect(t.State.Pose.Desk.Motion == DeskMotion.TurnPage, "未到夹页时刻");
        Pause();
        t.Steps(108000 - 1824 - 1);
        var at = Simulation.TimeOf(t.State.Step + 1);
        t.Sim.Advance(at - t.Sim.Elapsed, [new(at, Down, t.Hand)]);
        t.Steps(360);
        t.Expect(t.State.Activity == Held && t.State.Pose.Rest.Tick == 107999 &&
            t.State.Pose.Desk is { Motion: DeskMotion.Release, Tick: 59 }, "同拍按住仍触发起身");
        t.Send(Cancel);
        t.Steps(1);
        t.Expect(t.State.Activity == StandingUp && t.State.Progress == 0, "取消后未如期起身");
        t.Steps(225 + 75);
        Pause();
        t.Steps(105 + 27);
        Pause();
        t.Until(f => f.Pose.Travel.Clip == TravelClip.Stride, 150, "没有进入走动休息");
        t.Steps(36);
        Pause();
        t.Until(f => f.Activity == Looking, 440, "休息中断后没有走到目的地");
        Pause();

        // 同种子正常会继续阅读。临近重选时，被指针吸引就先不回座。
        t = DeskTrial();
        t.Steps(115543);
        t.Expect(t.State is { Activity: Looking, Plan.Reason: Reason.MovementBreak }, "未在休息末尾");
        t.Send(Move, t.Hand);
        t.Steps(50);
        t.Expect(t.State.Pose.Attentive && t.State.Plan.Reason == Reason.Refreshed, "忽略了重选时的注意力");
    }

    private static void LeaveDesk()
    {
        foreach (var action in new[] { Furnishing, Reading, Working, Stretching, Clearing, Walking })
        {
            var t = DeskTrial(hint: action == Working);
            t.Until(f => f.Activity == Furnishing, 7200, "没有开始织桌");
            if (action != Furnishing) t.Steps(72 + 225);
            if (action is Stretching or Clearing or Walking) t.Steps(108000 + 225);
            t.Steps(action switch
            {
                Furnishing => 41, Reading => 1824, Working => 68, Stretching => 94, Clearing => 180 + 6,
                _ => 180 + 81 + 30 + 80
            });
            var before = t.State;
            t.Expect(before.Activity == action, "未到指定的桌前中断点");
            var hand = t.Hand;
            t.Send(Down, hand);
            t.Steps(10);
            var detachedAt = t.State.Step;
            bool Empty(Frame f)
            {
                int elapsed = (int)(f.Step - detachedAt);
                var gesture = before.Pose.Desk;
                DeskExit? origin = gesture.Motion != DeskMotion.None && elapsed < (action == Stretching ? 12 : 30)
                    ? new(action, gesture.Motion, gesture.Tick, elapsed) : null;
                t.Expect(f.Pose.DeskExit == origin, "脱离时丢失手势起点、重播或滞留");
                return f.Pose.Desk == default && f.Pose.Rest == default &&
                    f.Pose.Sit == 0 && f.Pose.Travel == default;
            }
            if (action == Working)
            {
                t.Send(Up, hand + Vector2.UnitX * 16);
                t.Expect(t.State.Interactions.LastRelease == ReleaseKind.Place, "离键时的末次位移被当作轻点");
            }
            else if (action is Reading or Stretching)
            {
                t.Send(Move, hand - Vector2.UnitY * 100);
                var rest = before.Pose.Rest;
                t.Expect(Empty(t.State) && t.State.Pose.Unfold == new Unfold(rest.Clip, rest.Frame),
                    "拎起时遗留道具或丢失当前身体采样");
                t.Send(Cancel);
                t.Until(f => Empty(f) && f.Activity == Landing, 60, "下落中仍有道具或未落地");
                t.Send(Down, t.Hand);
                t.Expect(Empty(t.State), "落地再抓时恢复了旧道具");
                t.Send(Up, t.Hand);
            }
            else
            {
                t.Send(Move, hand + Vector2.UnitX * 18);
                t.Expect(Empty(t.State), "沿地面拖走了组合或保留了步态");
                t.Send(Move, hand);
                t.Send(Cancel);
            }
            t.Expect(Empty(t.State) && t.State.Activity == Idle && t.State.Plan.Intent == Intent.Idle,
                "仍在执行离桌前的意图");
            t.Steps(30, f => t.Expect(Empty(f), "松手后恢复了旧道具或步态"));
            t.Expect(t.State.Pose.Unfold == default, "脱离后未伸直");
        }
    }

    private static void DeskSpace()
    {
        foreach (int width in new[] { 203, 216, 264 })
        {
            var area = new Workspace(-500, -600, width, 600);
            var t = DeskTrial(hint: true, area: area);
            if (width == 203)
            {
                t.Steps(180 * Simulation.Hz, f => t.Expect(f.Plan.Intent is not (Intent.Read or Intent.Work)
                    && f.Pose.Desk == default, "没有足够的空间仍在织桌"));
                continue;
            }
            t.Until(f => f.Activity == Working, 7200, "窄桌面没有自主办公");
            var start = t.State.Feet;
            t.Steps(108000 + 225 + 180 + 81 + 30);
            t.Expect(t.State.Plan.Reason == Reason.MovementBreak, "窄桌面跳过了休息");
            t.Until(f => f.Activity == Looking, width == 216 ? 0 : 160, "无路可走时原地踏步");
            float distance = width == 216 ? 0 : ProjectedStride(240) / 2;
            t.Expect(MathF.Abs(MathF.Abs(t.State.Feet.X - start.X) - distance) < .001f, "未按窄处可用步幅休息");
            t.Until(f => f.Plan.Reason != Reason.MovementBreak, 360, "窄桌面未结束休息");
        }

        var edge = new Workspace(2000, 0, 264, 720);
        var seat = DeskTrial();
        seat.Steps(6065);
        seat.Sim.SetWorkspace(edge);
        seat.Steps(1);
        seat.Expect(seat.State.Plan is { Intent: Intent.Read, TargetX: not null }, "贴边没有先让位");
        seat.Until(f => f.Activity == Reading, 600, "让位后没有开始阅读");
        var pose = seat.State.Pose;
        seat.Sim.SetWorkspace(Wide);
        seat.Expect(seat.State.Feet.X == -108 && seat.State.Pose.Rest == pose.Rest &&
            seat.State.Pose.Desk == pose.Desk, "变更工作区时没有整组贴边重定位");
        // 刚好能容纳左右两侧余量时，脚下锚点不在工作区正中。
        seat.Sim.SetWorkspace(new Workspace(-240, 0, 204, 720));
        seat.Expect(seat.State.Feet.X == -144 && seat.State.Pose.Desk == pose.Desk,
            "收窄到最小宽度时未留足桌子右侧的空间");
        seat.Sim.SetWorkspace(Wide with { Height = 239 });
        seat.Expect(seat.State.Plan.Reason == Reason.WorkspaceChanged && seat.State.Pose.Desk == default &&
            seat.State.Pose.DeskExit == new DeskExit(Reading, DeskMotion.Reach, 0, 0) &&
            seat.State.Pose.Rest == default && seat.State.Pose.Unfold == new Unfold(RestClip.Sit, 90),
            "失去空间后未清场或身体突变");

        var held = DeskTrial();
        held.Steps(6501);
        held.Send(Down, held.Hand);
        held.Sim.SetWorkspace(Wide with { Height = 730 });
        held.Expect(held.State.Pose.Desk == default && held.State.Pose.Rest == default, "手中遗留悬空桌椅");
        held.Sim.SetWorkspace(Wide);
        held.Send(Cancel);
        held.Expect(held.State.Activity == Idle && held.State.Plan.Reason == Reason.WorkspaceChanged,
            "手中改变工作区后恢复了旧进度");

        // 让位的终点仍能站人，但放不下桌子。即使在手中改回原尺寸，也不能再走向旧终点。
        var approach = DeskTrial();
        approach.Steps(6065);
        approach.Sim.SetWorkspace(edge);
        approach.Steps(60);
        approach.Expect(approach.State.Pose.Travel.Clip == TravelClip.Stride, "没有进入让位步态");
        approach.Send(Down, approach.Hand);
        approach.Sim.SetWorkspace(edge with { Width = 216 });
        approach.Sim.SetWorkspace(edge);
        approach.Send(Cancel);
        approach.Expect(approach.State.Plan == new Plan(Intent.Idle, Reason.WorkspaceChanged) &&
            approach.State.Pose.Travel == default, "恢复了放不下桌椅的让位目标");

        // 走动休息时已经撤物，同样贴边的终点只要脚下有空间就应继续走。
        var walk = DeskTrial();
        walk.Steps(6501 + 108000 + 225 + 180 + 81 + 30 + 60);
        var f = walk.State;
        walk.Expect(f.Plan.Reason == Reason.MovementBreak && f.Pose.Travel.Clip == TravelClip.Stride,
            "未在走动休息途中");
        float end = f.Plan.TargetX!.Value;
        walk.Sim.SetWorkspace(Wide with { Left = MathF.Min(f.Feet.X, end) - 60,
            Width = MathF.Abs(end - f.Feet.X) + 120 });
        walk.Expect(walk.State == f, "把已撤物的休息步态当成了让位");
        walk.Sim.SetWorkspace(Wide with { Left = f.Feet.X - 120, Width = 240 });
        walk.Expect(walk.State.Plan == new Plan(Intent.Idle, Reason.WorkspaceChanged) &&
            walk.State.Pose.Travel == default, "走动休息仍在追赶不可达的终点");
    }
}
