using System.Numerics;
using Yueyue;
using static Yueyue.TravelClip;

static partial class Checks
{
    // 从独立的模型尺寸与投影复算脚步，避免模拟和画面各走各的。
    private static float ProjectedStride(float height) =>
        950 * MathF.Sin(75 * MathF.PI / 180) * 576 / 2120 * height / 510;

    private static void TravelAndSupport()
    {
        var t = new Trial(size: 240, desk: new Workspace(-1280, 40, 1280, 680));
        float stride = ProjectedStride(t.Sim.Size);
        var endings = new HashSet<(int Direction, TravelClip Clip)>();
        for (int walk = 0; walk < 20; walk++)
        {
            t.Until(f => f.Pose.Travel.Clip == TurnOut, 90 * Simulation.Hz, "没有开始侧身走路");
            float start = t.State.Feet.X, target = t.State.Plan.TargetX!.Value;
            int d = Math.Sign(target - start);
            int steps = (int)MathF.Round(2 * MathF.Abs(target - start) / stride);
            t.Expect(steps is >= 3 and <= 10 && MathF.Abs(target - start - d * steps * stride / 2) < .001f,
                "目标不在过脚位");

            void Sample(TravelClip clip, float phase, Contact contact)
            {
                var frame = t.State;
                var motion = frame.Pose.Travel;
                float error = motion.Phase - phase;
                t.Expect(motion.Clip == clip && motion.Direction == d && motion.Phase is >= 0 and < 1 &&
                    MathF.Abs(error - MathF.Round(error)) < .000005f && frame.Contact == contact &&
                    frame.Plan.TargetX == target, "动作接缝、相位、支撑脚或目标错误");
                t.Steps(1);
            }
            void Turn(TravelClip clip)
            {
                for (int i = 0; i < 40; i++)
                {
                    bool openLeft = (d > 0) ^ (clip == TurnIn) ^ (i >= 20);
                    Sample(clip, i / 40f, i % 20 == 0 ? Contact.Both : openLeft ? Contact.Right : Contact.Left);
                }
            }

            Turn(TurnOut);
            t.Expect(t.State.Facing == d, "转身后朝向错误");
            for (int i = 0; i < 12; i++) Sample(Lift, i / 12f, i == 0 ? Contact.Both : Contact.Left);
            int ticks = steps * 36 + 12;
            float x = start, speed = 0;
            for (int i = 0; i < ticks; i++)
            {
                var f = t.State;
                float p = (f.Feet.X - start) * d / stride;
                float ramp = MathF.Min(1, Math.Min(i, ticks - i) / 12f);
                t.Expect(MathF.Abs(f.Velocity.X - d * stride * ramp * Simulation.Hz / 72) < .001f &&
                    MathF.Abs(f.Feet.X - x - (speed + f.Velocity.X) / (2 * Simulation.Hz)) < .001f,
                    "匀速段或起停时速度与位移不符");
                x = f.Feet.X;
                speed = f.Velocity.X;
                bool left = (p + .3f) % 1 <= .6f, right = (p + .8f) % 1 <= .6f;
                Sample(Stride, p, left && right ? Contact.Both : left ? Contact.Left : Contact.Right);
            }
            var plant = steps % 2 == 0 ? PlantLeft : PlantRight;
            endings.Add((d, plant));
            t.Expect(t.State.Feet.X == target && t.State.Velocity == default, "收脚时未停稳");
            for (int i = 0; i < 18; i++)
                Sample(plant, i / 18f, plant == PlantLeft ? Contact.Left : Contact.Right);
            Turn(TurnIn);
            t.Expect(t.State.Pose.Travel == default && t.State.Plan.Reason == Reason.Arrived &&
                t.State.Feet.X == target && t.State.Contact == Contact.Both, "转回后未双脚站稳");
        }
        t.Expect(endings.Count == 4, "没有覆盖双向左右脚收步");
    }

    private static void PauseTravel()
    {
        foreach (TravelClip clip in new[] { TurnOut, Lift, Stride, PlantLeft, PlantRight, TurnIn })
        {
            var t = new Trial();
            t.Until(f => f.Pose.Travel.Clip == clip && f.Pose.Travel.Phase > .3f, 180 * Simulation.Hz, "没有待中断动作");
            var before = t.State;
            t.Send(Pointer.Down, t.Hand);
            t.Steps(4, f => t.Expect(f.Activity == Activity.Held && f.Contact == Contact.None &&
                f.Pose.Travel == before.Pose.Travel && f.Feet == before.Feet && f.Pose.Sit == 0,
                "按住时没有停在原来的转身或支撑位"));
            t.Send(Pointer.Up, t.Hand + Vector2.UnitX * 2);
            t.Expect(t.State.Feet == before.Feet && t.State.Pose.Travel == before.Pose.Travel &&
                t.State.Contact == before.Contact && t.State.Velocity == before.Velocity, "轻点引起换脚、转身或移位");
            t.Sim.SetWorkspace(new Workspace(0, 0, 840, 450));
            t.Expect(t.State.Pose.Travel == before.Pose.Travel && t.State.Feet.Y == 450, "工作区升降影响脚步");
        }

        foreach (var action in new[] { Activity.SittingDown, Activity.Seated, Activity.StandingUp })
        {
            var t = new Trial();
            t.Until(f => f.Activity == action && f.Progress > .4f, 180 * Simulation.Hz, "没有待中断的坐姿");
            var pose = t.State.Pose;
            var hand = t.State.Feet - Vector2.UnitY * 42;
            t.Send(Pointer.Down, hand);
            t.Steps(4, f => t.Expect(f.Activity == Activity.Held && f.Pose.Sit == pose.Sit &&
                f.Pose.Tail.Root == pose.Tail.Root && pose.Sit > 0, "按下时坐姿或尾根突然升起"));
            t.Send(Pointer.Up, hand);
            t.Expect(t.State.Activity == action && t.State.Pose.Sit == pose.Sit, "松手时坐姿跳变");

            t.Send(Pointer.Down, hand);
            t.Send(Pointer.Move, hand - Vector2.UnitY * 40);
            t.Expect(t.State.Pose.Sit == 0, "真正拎起后仍保持坐姿");
            t.Send(Pointer.Cancel);
            t.Until(f => f.Activity == Activity.Landing, 60, "未进入落地缓冲");
            t.Send(Pointer.Down, t.Hand);
            t.Expect(t.State.Activity == Activity.Held && t.State.Pose.Sit == 0, "落地时接住恢复了旧坐姿");
        }

        foreach (float remaining in new[] { 7f, 8.1f, 15.5f, 32f, 89f, 130f })
        {
            var t = new Trial();
            t.Until(f => f.Pose.Travel.Clip == Stride && f.Progress > .12f, 60 * Simulation.Hz, "没有开始迈步");
            var before = t.State;
            int d = before.Facing;
            float target = before.Plan.TargetX!.Value;
            float placed = target - d * remaining;
            var hand = t.Hand;
            var drop = hand + new Vector2(placed - before.Feet.X, -50);
            t.Send(Pointer.Down, hand);
            t.Ramp(hand, drop, 80);
            t.Send(Pointer.Up, drop);
            t.Until(f =>
            {
                if (f.Activity is not (Activity.Falling or Activity.Landing)) return true;
                t.Expect(f.Pose.Travel == default, "落地前仍在走动");
                return false;
            }, 90, "续走前未能落地");
            if (remaining < 8)
            {
                t.Expect(t.State.Plan.Reason == Reason.Released, "不足短步不应追赶目标");
                continue;
            }
            var m = t.State.Pose.Travel;
            float offset = m.Phase - before.Pose.Travel.Phase;
            t.Expect(t.State.Plan.Reason == Reason.Resume && t.State.Plan.TargetX == target &&
                m.Clip == Stride && MathF.Abs(offset - MathF.Round(offset)) <= .25001f, "异地续走换向或跨过最近支撑");
            float stride = ProjectedStride(t.Sim.Size);
            t.Until(f =>
            {
                if (f.Pose.Travel.Clip != Stride) return true;
                float distance = d * (f.Feet.X - placed);
                float delta = f.Progress - m.Phase - distance / stride;
                t.Expect(f.Facing == d && distance >= -.001f && distance <= remaining + .001f &&
                    MathF.Abs(delta - MathF.Round(delta)) < .000005f, "续走打滑或超过目标");
                return false;
            }, 240, "异地续走超时");
            float end = m.Phase + remaining / stride;
            float actual = t.State.Pose.Travel.Clip == PlantLeft ? 0 : .5f;
            t.Expect(t.State.Pose.Travel.Clip is PlantLeft or PlantRight && t.State.Feet.X == target &&
                MathF.Abs(end - actual - MathF.Round(end - actual)) < .000005f, "异地续走未在过脚位停到原目标");
        }
    }

    private static void DisplacedTravel()
    {
        var t = new Trial();
        t.Until(f => f.Pose.Travel.Clip == Stride && f.Progress > .25f, 3600, "没有迈步");
        var before = t.State;
        float goal = before.Plan.TargetX!.Value;
        // 旧起点不必仍在工作区内；要求当前锚点与终点都在。挤到墙上不能沿旧轨迹弹回。
        t.Sim.SetWorkspace(new Workspace(MathF.Min(goal, before.Feet.X) - 30, 0,
            MathF.Abs(goal - before.Feet.X) + 60, 500));
        t.Expect(t.State == before, "工作区仍容纳余程却丢失步态");
        t.Sim.SetWorkspace(new Workspace(goal - 30, 0, 60, 500));
        t.Expect(t.State.Plan.Reason == Reason.WorkspaceChanged && t.State.Pose.Travel == default &&
            t.State.Velocity == default, "工作区挤动脚下锚点后仍沿旧轨迹前进");

        t = new Trial();
        t.Until(f => f.Pose.Travel.Clip is PlantLeft or PlantRight, 3600, "没有收步");
        var hand = t.Hand;
        t.Send(Pointer.Down, hand);
        t.Ramp(hand, hand - new Vector2(t.State.Facing * 25, 0), 40);
        t.Send(Pointer.Up, t.Hand);
        t.Expect(t.State.Plan.Reason == Reason.Released && t.State.Plan.TargetX is null,
            "已经走到终点，收步时被挪开不应再追赶或误报走过头");

        t = new Trial();
        t.Until(f => f.Pose.Travel.Clip == Stride, 3600, "没有迈步");
        var plan = t.State.Plan;
        hand = t.Hand;
        var lifted = hand - new Vector2(0, 18);
        t.Send(Pointer.Down, hand);
        t.Ramp(hand, lifted, 12);
        t.Ramp(lifted, lifted + new Vector2(60, 0), 3);
        t.Send(Pointer.Up, t.Hand);
        bool slid = false;
        t.Until(f =>
        {
            if (f.Activity == Activity.Idle) return true;
            slid |= f.Activity == Activity.Sliding;
            t.Expect(f.Plan == plan && f.Pose.Travel == default &&
                f.Contact == (f.Grounded ? Contact.Both : Contact.None), "甩放或滑行期间迈步");
            return false;
        }, 120, "甩放后没有站稳");
        t.Expect(slid && t.State.Plan.Reason == Reason.Upset, "甩放后仍在执行旧目标");
    }
}
