using System.Numerics;
using Yueyue;
using static Yueyue.Activity;
using static Yueyue.Pointer;

static partial class Checks
{
    // seed=27，Wide 工作区，关闭和开启办公提示后的首次桌前活动。
    private const int ReadStart = 5980, WorkStart = 5873;
    // 相对开始伸手的拍号。消桌和消椅不能重叠；消椅与伸腰同时开始。
    private const int RiseAt = 108000 + 30, StretchAt = RiseAt + 225, LeaveAt = StretchAt + 180;

    private static void PauseDesk()
    {
        var t = DeskTrial();
        void Pause()
        {
            var before = t.State;
            bool Frozen(Frame f) => f.Plan == before.Plan && f.Feet == before.Feet &&
                f.Pose.Rest == before.Pose.Rest && f.Pose.Sit == before.Pose.Sit &&
                f.Pose.Desk == before.Pose.Desk && f.Pose.Travel == before.Pose.Travel && f.Pose.PropExit == null;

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

        t.Steps(ReadStart - 72 - 105);
        t.Expect(t.State.Activity == SittingDown && t.State.Pose.Desk == default, "顺裙时有桌子");
        Pause();
        t.Steps(105 + 56);
        t.Expect(t.State.Pose.Desk.Cue == DeskCue.Item, "没有开始织书");
        Pause();
        t.Steps(16 + 1800 + 24);
        t.Expect(t.State.Pose.Desk.Motion == DeskMotion.TurnPage, "未到夹页时刻");
        Pause();
        t.Steps(107820 + 50 - 1824);
        t.Expect(t.State.Pose.Desk.Motion == DeskMotion.CloseBook, "未到合书时刻");
        Pause();
        t.Steps(107999 - t.State.Pose.Rest.Tick);
        var at = Simulation.TimeOf(t.State.Step + 1);
        t.Sim.Advance(at - t.Sim.Elapsed, [new(at, Down, t.Hand)]);
        t.Steps(360);
        t.Expect(t.State.Activity == Held && t.State.Pose.Rest.Tick == 107999 &&
            t.State.Pose.Desk is { Motion: DeskMotion.Release, Tick: 59 }, "同拍按住仍触发消散");
        t.Send(Cancel);
        t.Steps(1);
        t.Expect(t.State.Activity == Clearing && t.State.Progress == 0, "取消后未如期消桌");
        Pause();
        t.Steps(29);
        Pause();
        t.Steps(1);
        t.Expect(t.State.Activity == StandingUp && t.State.Pose.Desk == default, "消桌结束未起身");
        Pause();
        t.Steps(225 + 12);
        t.Expect(t.State.Pose.Rest.Cue == PropCue.Scatter, "未到空椅消散时刻");
        Pause();
        t.Steps(63);
        Pause();
        t.Steps(105);
        Pause();
        t.Until(f => f.Pose.Travel.Clip == TravelClip.Stride, 150, "没有进入走动休息");
        t.Steps(36);
        Pause();
        t.Until(f => f.Activity == Looking, 440, "休息中断后没有走到目的地");
        Pause();

        // 同种子正常会继续阅读。临近重选时，被指针吸引就先不回座。
        t = DeskTrial();
        t.Steps(115021 - 50);
        t.Expect(t.State is { Activity: Looking, Plan.Reason: Reason.MovementBreak }, "未在休息末尾");
        t.Send(Move, t.Hand);
        t.Steps(50);
        t.Expect(t.State.Pose.Attentive && t.State.Plan.Reason == Reason.Refreshed, "忽略了重选时的注意力");
    }

    private static void LeaveDesk()
    {
        foreach (var session in new[] { Reading, Working })
        foreach (var (action, offset) in new[] {
            (Summoning, -72 - 225 - 70), (SittingDown, -72 - 105), (Furnishing, -31), (Furnishing, -16),
            (session, 26), (session, session == Reading ? 1824 : 68), (session, 107870), (session, 107966),
            (Clearing, 108014), (StandingUp, RiseAt + 112), (Stretching, StretchAt + 12),
            (Stretching, StretchAt + 94), (Walking, LeaveAt + 30 + 80) })
        {
            var t = DeskTrial(hint: session == Working);
            t.Steps((session == Working ? WorkStart : ReadStart) + offset);
            var before = t.State;
            t.Expect(before.Activity == action, "未到指定的桌前中断点");
            var hand = t.Hand;
            t.Send(Down, hand);
            t.Steps(10, f => t.Expect(f.Activity == Held && f.Pose.Desk == before.Pose.Desk &&
                f.Pose.Rest == before.Pose.Rest && f.Feet == before.Feet, "按住时家具仍在推进"));
            var detachedAt = t.State.Step;
            bool Empty(Frame f)
            {
                int elapsed = (int)(f.Step - detachedAt);
                var gesture = before.Pose.Desk;
                DeskExit? origin = gesture.Motion != DeskMotion.None && elapsed < (action == Stretching ? 12 : 30)
                    ? new(action, gesture.Motion, gesture.Tick, elapsed) : null;
                if (origin is { Source: Reading, Elapsed: > 0 } seat)
                    origin = seat with { Lift = new(0, Math.Clamp((before.Feet.Y - f.Feet.Y) / t.Sim.Size / .18f, 0, 1)) };
                t.Expect(f.Pose.DeskExit == origin, "脱离时丢失手势起点、悬垂量、重播或滞留");
                PropExit? particles = before.Pose.Rest.Cue is PropCue.Ready or PropCue.Scatter && elapsed < 30
                    ? new(before.Feet, before.Pose.Rest, gesture, elapsed) : null;
                t.Expect(f.Pose.PropExit == particles, "脱离、落地或再抓时原位消散中断、移位、重播或滞留");
                return f.Pose.Desk == default && f.Pose.Rest == default &&
                    f.Pose.Sit == 0 && f.Pose.Travel == default;
            }
            if (action == Working)
            {
                t.Send(Up, hand + Vector2.UnitX * 16);
                t.Expect(t.State.Interactions.LastRelease == ReleaseKind.Place, "离键时的末次位移被当作轻点");
            }
            else if (action is Reading or Stretching or Clearing)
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
            if (action == Clearing)
            {
                t.Until(f => f.Activity == Summoning && f.Plan.Intent is Intent.Read or Intent.Work,
                    360 * Simulation.Hz, "拖离后无法重新选择桌前活动");
                t.Expect(t.State.Pose.Rest.Tick == 0 && t.State.Pose.Desk == default, "重新入座时恢复了旧桌");
                t.Steps(108 + 225 - 1, f => t.Expect(f.Pose.Desk == default, "重新落座前重现了桌子"));
                t.Steps(1);
                t.Expect(t.State.Pose.Desk is { Cue: DeskCue.Relay, Amount: 0 } && t.State.Pose.Sit == 1,
                    "重新坐稳未从头织桌");
            }
        }
    }

    private static void DeskSpace()
    {
        // 伸腰第 34 拍沿地面拖开、立即放回。先双脚支撑落臂，随后才换脚；
        // 第 6 拍接到垂手，余下 6 拍取原换脚片的偶数帧。
        var horizontal = DeskTrial();
        horizontal.Steps(ReadStart + StretchAt + 34);
        horizontal.Send(Down, horizontal.Hand);
        horizontal.Steps(120);
        horizontal.Send(Move, horizontal.Hand + Vector2.UnitX * 20);
        horizontal.Send(Cancel);
        for (int i = 1; i <= 12; i++)
        {
            horizontal.Steps(1);
            var frame = horizontal.State;
            Contact contact = i is 7 or 8 ? Contact.Left : i is 10 or 11 ? Contact.Right : Contact.Both;
            var unfolded = frame.Pose.Unfold;
            horizontal.Expect(frame.Grounded && frame.Contact == contact &&
                (i < 6 ? unfolded.Clip == RestClip.Stretch : i == 12 ? unfolded == default :
                    unfolded == new Unfold(RestClip.Align, 24 - 2 * i)),
                "落臂换脚与地面支撑不一致");
        }

        // 突然拎到上角时左侧给长发留位，右侧避开外展手臂。即使没有新的 Move，
        // 也要随收手、转正逐渐靠回抓点，不能把边界的变化当成一次甩动。
        foreach (var (action, step) in new[] { (Furnishing, ReadStart - 31), (Reading, ReadStart + 1854),
            (Working, WorkStart + 72), (Clearing, ReadStart + 108014), (Stretching, ReadStart + StretchAt + 34) })
        {
            bool raised = action == Stretching;
            var corner = DeskTrial(hint: action == Working);
            corner.Steps(step);
            corner.Expect(corner.State.Activity == action, "没有到达桌前手势");
            corner.Send(Down, corner.Hand);
            corner.Steps(120);
            var pointer = new Vector2(raised ? 0 : Wide.Left, Wide.Top);
            corner.Send(Move, pointer);
            var at = corner.State.Feet;
            corner.Expect((raised ? at.X <= -98 : at.X >= Wide.Left + 94) && at.Y >= Wide.Top + 261,
                "拖到角落裁掉发梢、手或头角");
            corner.Steps(raised ? 12 : 30, f =>
            {
                corner.Expect((raised ? f.Feet.X >= at.X : f.Feet.X <= at.X) && f.Feet.Y <= at.Y &&
                    Vector2.Distance(f.Feet, at) < (raised ? 13 : 9) && f.Velocity == default,
                    "收手转正时抓点跳变或产生虚假速度");
                at = f.Feet;
            });
            var expected = pointer + new Vector2(raised ? -57.6f : 57.6f, 264); // 4D 正面的角尖也要留在工作区。
            corner.Expect(Vector2.Distance(at, expected) < .001f, "转正后没有恢复普通抓取范围");
            corner.Send(Up, pointer);
            corner.Expect(corner.State.Interactions.LastRelease == ReleaseKind.Place &&
                corner.State.Velocity == default, "释放边缘余量时误判甩动");
        }

        // 300 虽能容下桌椅，但从工作区中心向左整走一步就越出椅背余量。
        foreach (int width in new[] { 203, 216, 264, 278, 300 })
        {
            var area = new Workspace(-500, -600, width, 600);
            var t = DeskTrial(hint: true, area: area);
            t.Steps(180 * Simulation.Hz, f => t.Expect(f.Plan.Intent is not (Intent.Read or Intent.Work)
                && f.Pose.Desk == default, "没有足够的空间仍在织桌"));
        }

        // 撤物后缩窄不必取消休息。能走一步就走，无处落脚只张望，之后不再续做。
        foreach (int width in new[] { 216, 264 })
        {
            var area = new Workspace(-500, -600, 312, 600);
            var t = DeskTrial(hint: true, area: area);
            t.Until(f => f.Activity == Working, 7200, "窄桌面没有自主办公");
            var start = t.State.Feet;
            t.Steps(LeaveAt);
            t.Expect(t.State.Activity == Departing && t.State.Pose.Desk == default, "撤物后未转身");
            t.Sim.SetWorkspace(area with { Left = start.X - width / 2, Width = width });
            t.Steps(30);
            t.Expect(t.State.Plan.Reason == Reason.MovementBreak, "窄桌面跳过了休息");
            t.Until(f => f.Activity == Looking, width == 216 ? 0 : 160, "无路可走时原地踏步");
            float distance = width == 216 ? 0 : ProjectedStride(240) / 2;
            t.Expect(MathF.Abs(MathF.Abs(t.State.Feet.X - start.X) - distance) < .001f, "未按窄处可用步幅休息");
            t.Until(f => f.Plan.Reason != Reason.MovementBreak, 360, "窄桌面未结束休息");
            t.Expect(t.State.Plan.Reason == Reason.Refreshed, "收窄后仍在续做");
        }

        Trial Approach(Workspace area, int steps)
        {
            var t = DeskTrial();
            t.Steps(ReadStart - 435 - 1);
            t.Sim.SetWorkspace(area);
            float x = t.State.Feet.X;
            t.Steps(1);
            t.Expect(t.State.Plan is { Intent: Intent.Read, TargetX: float target } &&
                MathF.Abs(target - x - steps * ProjectedStride(240) / 2) < .001f &&
                target >= area.Left + 96 && target <= area.Left + area.Width - 182.4f &&
                t.State.Pose.Travel.Clip == TravelClip.TurnOut, "没有沿完整步幅向内让位");
            t.Steps(60, f => t.Expect(f.Pose.Desk == default && f.Pose.Rest == default, "让位中提前出现桌椅"));
            t.Expect(t.State.Pose.Travel.Clip == TravelClip.Stride, "没有进入让位步态");
            return t;
        }

        var edge = new Workspace(2000, 0, 342, 720);
        foreach (var (left, steps) in new[] { (-2000, -3), (-592, -2), (2000, 1) })
        {
            var t = Approach(edge with { Left = left }, steps);
            var before = t.State;
            t.Send(Down, t.Hand);
            t.Steps(60);
            t.Send(Cancel);
            t.Expect(t.State.Plan == before.Plan && t.State.Pose.Travel == before.Pose.Travel &&
                t.State.Feet == before.Feet, "取消按住丢了让位进度");
            t.Steps(122 + 36 * Math.Abs(steps) - 60);
            t.Expect(t.State.Activity == Aligning && t.State.Feet.X == before.Plan.TargetX &&
                t.State.Plan.TargetX is null && t.State.Contact == Contact.Both, "未在让位终点站稳");
        }

        var seat = Approach(edge, 1);
        seat.Until(f => f.Activity == Reading, 600, "让位后没有开始阅读");
        var pose = seat.State.Pose;
        seat.Sim.SetWorkspace(Wide);
        seat.Expect(MathF.Abs(seat.State.Feet.X + 182.4f) < .001f && seat.State.Pose.Rest == pose.Rest &&
            seat.State.Pose.Desk == pose.Desk, "变更工作区时没有整组贴边重定位");
        // 刚好能容纳左右两侧余量时，脚下锚点不在工作区正中。
        seat.Sim.SetWorkspace(new Workspace(-240, 0, 278.4f, 720));
        seat.Expect(seat.State.Feet.X == -144 && seat.State.Pose.Desk == pose.Desk,
            "收窄到最小宽度时未留足桌子右侧的空间");
        seat.Sim.SetWorkspace(Wide with { Height = 239 });
        seat.Expect(seat.State.Plan.Reason == Reason.WorkspaceChanged && seat.State.Pose.Desk == default &&
            seat.State.Pose.DeskExit == new DeskExit(Reading, DeskMotion.Reach, 0, 0) &&
            seat.State.Pose.Rest == default && seat.State.Pose.Unfold == new Unfold(RestClip.Sit, 90),
            "失去空间后未清场或身体突变");

        var held = DeskTrial();
        held.Steps(ReadStart);
        held.Send(Down, held.Hand);
        held.Sim.SetWorkspace(Wide with { Height = 730 });
        held.Expect(held.State.Pose.Desk == default && held.State.Pose.Rest == default && held.State.Pose.PropExit == null,
            "手中遗留悬空桌椅");
        held.Sim.SetWorkspace(Wide);
        held.Send(Cancel);
        held.Expect(held.State.Activity == Idle && held.State.Plan.Reason == Reason.WorkspaceChanged,
            "手中改变工作区后恢复了旧进度");

        // 让位的终点仍能站人，但放不下桌子。即使在手中改回原尺寸，也不能再走向旧终点。
        var approach = Approach(edge, 1);
        approach.Send(Down, approach.Hand);
        approach.Sim.SetWorkspace(edge with { Width = 288 });
        approach.Sim.SetWorkspace(edge);
        approach.Send(Cancel);
        approach.Expect(approach.State.Plan == new Plan(Intent.Idle, Reason.WorkspaceChanged) &&
            approach.State.Pose.Travel == default, "恢复了放不下桌椅的让位目标");

        // 走动休息时已经撤物，同样贴边的终点只要脚下有空间就应继续走。
        var walk = DeskTrial();
        walk.Steps(ReadStart + LeaveAt + 30 + 60);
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
