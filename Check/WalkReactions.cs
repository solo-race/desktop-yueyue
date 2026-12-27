using System.Numerics;
using Yueyue;
using static Yueyue.Activity;
using static Yueyue.TravelClip;

static partial class Checks
{
    public static void WalkReactions()
    {
        // 左行六步、右行九步。覆盖起脚，恰能刹住的最后一拍、错过一拍和两种终点。
        foreach (int seed in new[] { 11, 3 })
        {
            LiftAgainstWall(StartWalk(seed, 30));
            foreach (int tick in new[] { 0, 5, 20, 65, 110, 128, 137 })
                LiftFromStop(StartWalk(seed, 30), tick, false);
            var final = StartWalk(seed, 0);
            final.Until(f => f.Pose.Travel.Clip is PlantLeft or PlantRight, 380, "未到终点");
            LiftFromStop(final, 65, true);

            foreach (int at in new[] { -4, 0, 71, 72, 73 })
                CheckStop(StartWalk(seed, at), terminal: false, again: at == 72);
            foreach (int at in new[] { -15, 0, 17 })
            {
                var t = StartWalk(seed, 0);
                t.Until(f => MathF.Abs(f.Feet.X - f.Plan.TargetX!.Value) < 16, 380, "未接近终点");
                if (at >= 0)
                {
                    t.Until(f => f.Pose.Travel.Clip is PlantLeft or PlantRight, 30, "未收步");
                    t.Steps(at);
                }
                CheckStop(t, terminal: true, again: at == 17);
            }
        }

        // 异地落脚后，剩余路程可能不是整拍数。刹步也不能溜脚。
        var moved = StartWalk(11, 18);
        var hand = moved.Hand;
        var drop = hand + new Vector2(28, -58);
        moved.Send(Pointer.Down, hand);
        moved.Ramp(hand, drop, 45);
        moved.Send(Pointer.Up, drop);
        moved.Until(f => f.Activity == Walking, 70, "挪开后未恢复步态");
        CheckStop(moved, terminal: false);
        GrabDuringStop();
        ResizeDuringStop();

        var rest = new Trial(27, 240, new Workspace(-1280, 40, 1280, 680));
        rest.Until(f => f.Plan.Reason == Reason.MovementBreak && f.Pose.Travel.Clip == Lift,
            120000, "未开始走动休息");
        var breakWalk = new Trial(27, 240, new Workspace(-1280, 40, 1280, 680));
        breakWalk.Steps((int)rest.State.Step);
        LiftFromStop(breakWalk, 65, false);
        CheckStop(rest, terminal: false);
        rest.Until(f => f.Activity == Looking, 45, "回望丢了走动休息");
        rest.Until(f => f.Plan.Reason is Reason.ResumeDesk or Reason.Refreshed, 360, "走动休息没有结束");
        Console.WriteLine("通过：双向刹步与原路续走，贴边、末步、挪位、回望摇头、再抓及走动休息");
    }

    private static void LiftAgainstWall(Trial t)
    {
        WalkTaps(t, 3);
        t.Until(f => f.Pose.Reaction is { Kind: ReactionKind.LookBack, Tick: 58 }, 200, "未到侧身回望拍");
        float x = t.State.Feet.X, size = t.Sim.Size;
        int sign = t.State.Pose.Travel.Direction;
        float edge = x - sign * .34f * size;
        t.Sim.SetWorkspace(new(sign > 0 ? edge : edge - 1280, 40, 1280, 680));
        t.Send(Pointer.Down, t.Hand);
        var to = t.Hand - new Vector2(sign, 1) * (.1f * size);
        for (int i = 0; i < 22; i++)
        {
            t.Send(Pointer.Move, to);
            t.Expect(t.State.Pose.GripExit?.Elapsed == i && t.State.Interactions.Roughs == 0 &&
                MathF.Abs(t.State.Feet.X - edge - sign * .27f * size) < .001f,
                "回望中贴边轻提裁发或站位跳变");
            t.Steps(1);
        }
        t.Send(Pointer.Move, to);
        t.Expect(t.State.Pose.GripExit == null && MathF.Abs(t.State.Feet.X - edge - sign * .24f * size) < .001f,
            "转正后没有释放发梢余量");
    }

    private static void LiftFromStop(Trial t, int tick, bool terminal)
    {
        WalkTaps(t, tick == 65 ? 5 : 3);
        t.Until(f => f.Pose.Reaction is { Kind: ReactionKind.LookBack } r && r.Tick + r.Shake == tick,
            300, "未到回望中断拍");
        var from = t.State;
        var origin = new GripExit(from.Pose.Reaction, 0, from.Pose.Travel, terminal);
        t.Send(Pointer.Down, t.Hand);
        t.Steps(4);
        var delta = new Vector2(32, -40);
        t.Send(Pointer.Move, t.Hand + delta);
        t.Expect(t.State.Feet == from.Feet + delta && t.State.Pose.GripExit == origin &&
            t.State.Pose.Travel == default && t.State.Pose.Reaction == default &&
            t.State.Pose.DeskExit == null, "回望中拎起时未保留原脚步或错用新位置判断停点");
        t.Send(Pointer.Cancel);
        t.Expect(t.State.Activity == Falling && t.State.Pose.GripExit == origin, "转正时松手阻塞下落");
        t.Steps(1);
        t.Send(Pointer.Down, t.Hand);
        t.Send(Pointer.Move, t.Hand - Vector2.UnitY * t.Sim.Size);
        for (int i = 1; i < 22; i++)
        {
            t.Expect(t.State.Pose.GripExit == (origin with { Elapsed = i }) && t.State is { Activity: Held,
                Interactions.Roughs: 1, Pose.Reaction: { Kind: ReactionKind.Struggle, Tick: 0, Effort: 0 } },
                "再次猛拽时重置转身或跳过挣扎起势");
            t.Steps(1);
        }
        t.Expect(t.State.Pose.GripExit == null && t.State.Pose.Reaction.Tick == 0, "转正未按时交接");
        t.Steps(24);
        t.Expect(t.State.Pose.Reaction is { Kind: ReactionKind.Struggle, Tick: 24, Effort: 1 }, "抓走后未完整挣扎");
    }

    private static Trial StartWalk(int seed, int strideTick)
    {
        var t = new Trial(seed, 240, new Workspace(-1280, 40, 1280, 680));
        t.Until(f => f.Pose.Travel.Clip == Lift, 3600, "未起脚");
        t.Steps(12 + strideTick);
        return t;
    }

    private static void WalkTaps(Trial t, int count)
    {
        for (int i = 0; i < count; i++)
        {
            t.Send(Pointer.Down, t.Hand);
            t.Send(Pointer.Up, t.Hand);
        }
    }

    private static void CheckStop(Trial t, bool terminal, bool again = false)
    {
        var before = t.State;
        int d = before.Facing;
        float goal = before.Plan.TargetX!.Value, stride = ProjectedStride(t.Sim.Size);
        // 刚好能容下脚下位置和终点；原起点可能已在工作区外。
        if (before.Plan.Intent == Intent.Walk)
            t.Sim.SetWorkspace(new(MathF.Min(goal, before.Feet.X) - 58, 40, MathF.Abs(goal - before.Feet.X) + 116, 680));
        WalkTaps(t, 3);
        int samples = 0, shakes = 0;
        float phase = before.Pose.Travel.Clip == Stride ? before.Progress : 0;
        var last = before;
        for (int i = 0; t.State.Pose.Travel.Clip != TurnIn && i < 780; i++)
        {
            var f = t.State;
            var motion = f.Pose.Travel;
            t.Expect(f.Activity == Walking && f.Plan == before.Plan && f.Facing == d && motion.Direction == d
                && d * (goal - f.Feet.X) >= 0 && d * f.Velocity.X >= 0 && f.Contact != Contact.None,
                "回望期间重新选路、转向、越界或失去支撑");
            t.Expect(i == 0 ? f.Feet == before.Feet && f.Velocity == before.Velocity :
                MathF.Abs(f.Feet.X - last.Feet.X - (f.Velocity.X + last.Velocity.X) / (2 * Simulation.Hz)) < .001f,
                "减速或续走的位移与速度不符");
            if (motion.Clip == Stride)
            {
                float error = phase + d * (f.Feet.X - before.Feet.X) / stride - motion.Phase;
                t.Expect(MathF.Abs(error - MathF.Round(error)) < .000005f, "重新起步错脚或打滑");
            }
            var cue = f.Pose.Reaction;
            if (cue.Kind == ReactionKind.LookBack)
            {
                int k = cue.Tick;
                if (cue.Shake > 0) shakes++;
                t.Expect(k == samples++ - shakes && (cue.Shake == 0 || k == 58 && cue.Shake == shakes),
                    "回望重播或摇头抢拍");
                if (terminal || k is >= 30 and <= 108)
                    t.Expect(f.Contact == Contact.Both && f.Velocity == default && terminal == (f.Feet.X == goal),
                        "回望未双脚站稳，或错误地走到终点");
                if (!terminal)
                    t.Expect(motion.Clip == (k < 12 || k >= 120 ? Stride : k < 108 ? PlantLeft : Lift),
                        "回望与减速、收步、抬脚、续行未对齐");
                if (again && k == 45) WalkTaps(t, 2);
            }
            last = f;
            t.Steps(1);
        }
        t.Expect(samples - shakes == (terminal ? 120 : 138) && shakes == (again ? 180 : 0)
            && t.State.Pose.Travel.Clip == TurnIn && t.State.Feet.X == goal && t.State.Pose.Reaction == default,
            "未按时结束回望，或没有沿原路线走到终点");
    }

    private static void GrabDuringStop()
    {
        foreach (int at in new[] { -1, 5, 43, 110, 125 })
        {
            var t = StartWalk(11, 30);
            WalkTaps(t, 3);
            if (at >= 0)
                t.Until(f => f.Pose.Reaction is { Kind: ReactionKind.LookBack } r && r.Tick == at, 200, "未到待中断拍");
            var before = t.State;
            t.Send(Pointer.Down, t.Hand);
            t.Steps(24, f => t.Expect(f.Activity == Held && f.Pose.Travel == before.Pose.Travel &&
                f.Pose.Reaction == before.Pose.Reaction && f.Contact == Contact.None, "按住时反应仍在前进"));
            t.Send(Pointer.Cancel);
            t.Expect(t.State.Plan == before.Plan && t.State.Velocity == before.Velocity &&
                t.State.Pose.Travel == before.Pose.Travel && t.State.Pose.Reaction == before.Pose.Reaction,
                "原地取消抓取未恢复警告");

            if (at == 43)
            {
                t.Sim.SetWorkspace(new(before.Feet.X - 80, 40, 160, 680));
                t.Expect(t.State.Plan.Reason == Reason.WorkspaceChanged && t.State.Pose.Reaction == default,
                    "工作区改变后仍在回望失效的目标");
                continue;
            }
            var hand = t.Hand;
            t.Send(Pointer.Down, hand);
            t.Ramp(hand, hand - new Vector2(0, 50), 26);
            t.Expect(t.State.Pose.Reaction == default && t.State.Pose.Travel == default, "拖走后继续刹步");
            t.Send(Pointer.Cancel);
            t.Expect(t.State.Activity == Falling, "回望锁住下落");
            t.Until(f => f.Activity is Idle or Walking, 70, "放开后未落稳");
            t.Expect(t.State.Pose.Reaction == default, "落地后仍在执行待刹步");
            if (t.State.Activity == Walking)
            {
                t.Expect(t.State.Plan.TargetX == before.Plan.TargetX && t.State.Pose.Travel.Clip == Stride &&
                    t.State.Velocity == default, "不满缓解后放回没有从静止重新起步");
                t.Until(f => f.Plan.Reason == Reason.Arrived, 360, "重新起步没有到达");
                t.Expect(t.State.Feet.X == before.Plan.TargetX, "落地后沿用过期刹步");
            }
        }
    }

    private static void ResizeDuringStop()
    {
        var area = new Workspace(-1280, 40, 1280, 680);
        foreach (var (shift, restore) in new[] { (30, false), (220, false), (30, true) })
        {
            var t = StartWalk(11, 30);
            WalkTaps(t, 3);
            t.Until(f => f.Pose.Reaction is { Kind: ReactionKind.LookBack, Tick: 43 }, 200, "未收步回望");
            var before = t.State;
            var hand = t.Hand;
            t.Send(Pointer.Down, hand);
            t.Steps(3);
            t.Sim.SetWorkspace(area with { Width = area.Width - 100 });
            t.Expect(t.State.Pose.Reaction == before.Pose.Reaction, "仍容纳脚下与终点却丢了回望");

            // 终点仍在屏内，只有原支撑点被挤走。即使松手前恢复宽度也不能复用旧停步。
            float right = before.Feet.X - shift + t.Sim.Size * .24f;
            t.Sim.SetWorkspace(area with { Width = right - area.Left });
            t.Expect(t.State.Activity == Held && t.State.Plan == before.Plan && t.State.Pose.Reaction == default,
                "抓点失效后继续回望或丢失仍然有效的终点");
            if (restore) t.Sim.SetWorkspace(area);
            t.Send(Pointer.Up, hand);
            t.Expect(t.State.Interactions.LastRelease == ReleaseKind.Tap && t.State.Pose.Reaction == default,
                "缩窗把按住误判成拖动或恢复了旧回望");
            if (shift == 220)
            {
                t.Expect(t.State.Activity == Idle && t.State.Plan.Reason == Reason.Released, "不足一步还要续走");
                t.Steps(150, f => t.Expect(f.Pose.Reaction == default && (f.Activity != Walking || f.Plan.TargetX != null),
                    "旧起步拍在失去目标后复活"));
                continue;
            }

            t.Expect(t.State.Pose.Travel.Clip == Stride && t.State.Plan.Reason == Reason.Resume &&
                t.State.Plan.TargetX == before.Plan.TargetX && t.State.Velocity == default, "未从静止重接原路");
            t.Steps(8);
            var resumed = t.State;
            WalkTaps(t, 1);
            t.Expect(t.State.Pose.Travel == resumed.Pose.Travel && t.State.Velocity == resumed.Velocity,
                "再抓一次恢复了旧停步");
            t.Until(f =>
            {
                t.Expect(f.Pose.Reaction == default && f.Pose.Travel.Clip != Lift, "旧停步在续走时复活");
                return f.Plan.Reason == Reason.Arrived;
            }, 300, "缩窗后未走到原终点");
            t.Expect(t.State.Feet.X == before.Plan.TargetX, "续走终点漂移");
        }
    }
}
