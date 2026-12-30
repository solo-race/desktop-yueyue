using System.Numerics;
using Yueyue;
using static Yueyue.Activity;
using static Yueyue.Pointer;

static partial class Checks
{
    public static void TimelineAndGestures()
    {
        CompareRefreshRates();
        foreach (float size in new[] { 60f, 180f })
        {
            DiagonalJitter(size);
            TapAndLift(size);
            ShakeAndCancel(size);
            ResizeWhileHeld(size);
            SqueezeDuringFlight(size);
            foreach (var phase in new[] { Falling, Sliding, Landing }) CatchToss(size, phase);
            CatchDisplayedSlide(size);
        }
        Console.WriteLine("通过：24/60/144 Hz 逐步一致；两种尺寸的命中、轻点、缓提、猛晃、取消与再抓");
    }

    private static void CompareRefreshRates()
    {
        const int seconds = 20;
        var reference = new Frame[seconds * Simulation.Hz];
        var hand = new Trial().Hand;
        var end = hand + new Vector2(70, -60);
        Input[] events =
        [
            new(TimeSpan.FromMilliseconds(3), Down, hand),
            new(TimeSpan.FromMilliseconds(13), Up, hand),
            new(TimeSpan.FromMilliseconds(30), Down, hand),
            new(TimeSpan.FromMilliseconds(30), Up, hand),
            new(TimeSpan.FromMilliseconds(50), Down, hand),
            new(TimeSpan.FromMilliseconds(317), Move, hand - new Vector2(0, 60)),
            new(TimeSpan.FromMilliseconds(371), Move, end),
            new(TimeSpan.FromMilliseconds(371), Up, end),
            new(TimeSpan.FromSeconds(1), Leave),
            new(TimeSpan.FromSeconds(7.9), Move, hand),
            new(TimeSpan.FromSeconds(9), Leave)
        ];

        foreach (int hz in new[] { 24, 60, 144 })
        {
            var t = new Trial();
            int next = 0, index = 0;
            void Compare(Frame f)
            {
                t.Expect(index < reference.Length && f.Step == index + 1, "缺步或重复步");
                if (index == 0) t.Expect(f.Interactions == new Interactions(1, 1, 1, 0, ReleaseKind.Tap),
                    "同一步点击应只记一次");
                if (index == 1) t.Expect(f.Interactions == new Interactions(2, 2, 2, 0, ReleaseKind.Tap),
                    "同刻按、放应按输入顺序处理");
                if (hz == 24) reference[index] = f;
                else if (reference[index] != f) t.Expect(false, $"{hz} Hz 与 24 Hz 不同，应为 {reference[index]}");
                index++;
            }
            for (int display = 1; display <= seconds * hz; display++)
            {
                var at = TimeSpan.FromTicks((long)display * TimeSpan.TicksPerSecond / hz);
                int first = next;
                while (next < events.Length && events[next].At <= at) next++;
                t.Sim.Advance(at - t.Sim.Elapsed, events.AsSpan(first, next - first), Compare);
                _ = t.State; // 各刷新率额外采样，不应影响后续决策。
            }
            t.Expect(index == reference.Length && t.State.Interactions == new Interactions(3, 3, 2, 1, ReleaseKind.Toss),
                $"{hz} Hz 实际步数 {index} 或同刻移动、松手的处理次序错误");
        }
    }

    private static void DiagonalJitter(float size)
    {
        var t = new Trial(size: size);
        var hand = t.Hand;
        t.Send(Down, hand);
        for (int i = 1; i <= 10; i++)
        {
            var at = TimeSpan.FromMilliseconds(8 * i);
            var jitter = new Vector2((i % 2 == 0 ? -size : size) / 30);
            t.Sim.Advance(at - t.Sim.Elapsed, [new Input(at, Move, hand + jitter)]);
        }
        t.Sim.Advance(TimeSpan.FromMilliseconds(4));
        t.Send(Up, hand);
        t.Expect(t.State.Interactions == new Interactions(1, 1, 1, 0, ReleaseKind.Tap) &&
            t.State.Displeasure == 0, "轻点范围内的快速斜向抖动不应算作猛晃");
    }

    private static void TapAndLift(float size)
    {
        var t = new Trial(size: size);
        var feet = t.State.Feet;
        var hand = t.Hand;
        foreach (var miss in new[] { t.State.Pose.Tail.Heart, feet + Vector2.UnitX * size })
        {
            t.Send(Down, miss);
            t.Expect(!t.Sim.HitTest(miss) && t.State.Activity == Idle && t.State.Interactions.Grabs == 0,
                "尾尖或空白处不应接管");
        }
        t.Send(Down, hand);
        t.Expect(t.State.Activity == Held && t.State.Feet == feet, "偏心抓取应立即生效且不跳变");
        for (int i = 0; i < 8; i++)
        {
            t.Steps(1);
            t.Send(Move, hand + Vector2.UnitX * ((i % 2 == 0 ? .02f : -.02f) * size));
        }
        t.Send(Up, hand);
        t.Expect(t.State.Interactions == new Interactions(1, 1, 1, 0, ReleaseKind.Tap), "短时小抖动应仍算轻点");

        foreach (float height in new[] { .035f, .85f })
        {
            t.Send(Down, hand);
            var lift = Vector2.UnitY * (height * size);
            t.Ramp(hand, hand - lift, 40);
            t.Expect(Vector2.Distance(t.State.Feet, feet - lift) < .001f, "抓点漂移");
            t.Send(Up, hand - lift);
            t.Expect(t.State.Activity == Falling && t.State.Velocity == default &&
                t.State.Interactions is { LastRelease: ReleaseKind.Place, Taps: 1, Roughs: 0 }, "缓放不应带甩速或算轻点");
            int cushion = 0;
            t.Steps(55, f =>
            {
                if (f.Activity == Landing) cushion++;
                t.Expect(f is { Displeasure: 0, Pose.DragLook: DragLook.None, Pose.Expression: not Expression.Grumpy },
                    "缓放、落地或站稳时凭空产生不满");
            });
            t.Expect(t.State.Grounded && (height < .05f ? cushion == 0 : cushion > 1),
                $"提起 {height} 倍身高，缓冲 {cushion} 步");
        }
    }

    private static void ShakeAndCancel(float size)
    {
        var t = new Trial(size: size);
        var hand = t.Hand;
        t.Send(Down, hand);
        foreach (float x in new[] { .22f, -.22f, .22f, -.22f, 0 })
        {
            t.Steps(2);
            t.Send(Move, hand + Vector2.UnitX * (size * x));
        }
        t.Expect(t.State.Interactions.Roughs == 1 && t.State.Displeasure > 0, "应在回到原位前察觉累积猛晃");
        t.Steps(18);
        float before = t.State.Displeasure;
        t.Send(Up, hand);
        t.Expect(t.State.Interactions == new Interactions(1, 1, 0, 1, ReleaseKind.Place)
            && t.State.Displeasure == before, "停住后松开不能重复处罚或产生甩速");

        t = new Trial(size: size);
        t.Send(Down, t.Hand);
        t.Ramp(hand, hand + new Vector2(.45f, -.5f) * size, 4);
        float stopped = t.State.Feet.X;
        t.Send(Cancel);
        t.Expect(t.State.Activity == Falling && t.State.Velocity == default, "取消时不能沿用手速");
        t.Send(Up, Vector2.Zero);
        t.Steps(45);
        t.Expect(t.State.Grounded && t.State.Feet.X == stopped &&
            t.State.Interactions is { Releases: 1, LastRelease: ReleaseKind.Cancel }, "取消后不应滑行或响应迟到的松手");

        t.Send(Down, t.Hand);
        t.Send(Up, new Vector2(2000, 1100));
        t.Expect(t.State.Activity != Held && t.State.Grounded && t.State.Feet.X < 840, "越界松手不应卡住或穿墙");
    }

    private static void ResizeWhileHeld(float size)
    {
        var t = new Trial(size: size);
        var hand = t.Hand;
        var feet = t.State.Feet;
        t.Send(Down, hand);
        foreach (float dx in new[] { 0, .03f * size })
        {
            t.Sim.SetWorkspace(new Workspace(0, 0, 300, 400));
            t.Expect(t.State.Activity == Held && t.State.Feet.X < 300 && t.State.Grounded, "抓取中缩小工作区应约束位置");
            if (dx != 0) t.Send(Move, hand + Vector2.UnitX * dx);
            t.Sim.SetWorkspace(new Workspace(0, 0, 840, 500));
            t.Expect(Vector2.Distance(t.State.Feet, feet + Vector2.UnitX * dx) < .001f, "工作区恢复后应立即回到当前抓点");
        }
        var before = t.State.Feet;
        t.Send(Up, hand + Vector2.UnitX * (.03f * size));
        t.Expect(t.State.Feet == before && t.State.Velocity == default, "恢复工作区后松手不应跳变或产生甩速");
    }

    private static void SqueezeDuringFlight(float size)
    {
        var t = new Trial(size: size);
        var hand = t.Hand;
        t.Send(Down, hand);
        t.Ramp(hand, hand + new Vector2(.45f, -.6f) * size, 3);
        t.Send(Up, t.Hand);
        t.Expect(t.State.Activity == Falling && t.State.Velocity.X > 0 && t.State.Velocity.Y < 0,
            "缩小前应向右上方飞行");
        t.Sim.SetWorkspace(new Workspace(-20, 0, 40, size));
        var pinned = t.State.Feet;
        t.Expect(t.State.Grounded && t.State.Velocity == default && t.State.Activity == Landing,
            "缩至贴墙着地时应立即消除惯性并缓冲");
        t.Sim.SetWorkspace(new Workspace(-100, 0, 940, 500));
        t.Steps(45, f => t.Expect(f.Feet.X == pinned.X && f.Grounded && f.Velocity == default,
            "放宽工作区后不应再次飞出或贴墙抖动"));
    }

    private static void CatchToss(float size, Activity phase)
    {
        var t = new Trial(size: size);
        var hand = t.Hand;
        var raised = hand - Vector2.UnitY * (.14f * size);
        t.Send(Down, hand);
        t.Ramp(hand, raised, 12);
        t.Ramp(raised, raised + Vector2.UnitX * (.55f * size), 3);
        t.Send(Up, t.Hand);
        t.Expect(t.State.Activity == Falling && t.State.Interactions.LastRelease == ReleaseKind.Toss &&
            t.State.Velocity.X > 0 && t.State.Velocity.Length() < 5 * size, "甩放应有界且沿手势方向");
        t.Steps(2);
        t.Until(f => f.Activity == phase, 60, $"未能进入 {phase}");
        var caught = t.State.Feet;
        t.Send(Down, t.Hand);
        t.Expect(t.State.Activity == Held && t.State.Velocity == default &&
            t.State.Interactions.LastRelease == ReleaseKind.None, $"{phase} 再抓未清空上一手");
        t.Steps(phase == Falling ? 4 : 30);
        t.Expect(t.State.Activity == Held && t.State.Feet == caught, "旧动作打断了抓取");
        t.Send(Up, t.Hand);
        t.Steps(40);
        t.Expect(t.State.Grounded && MathF.Abs(t.State.Feet.X - caught.X) < .001f &&
            t.State.Interactions == new Interactions(2, 2, 0, 1, ReleaseKind.Place),
            $"{phase} 再抓再放后误判轻点、沿用速度或重复处罚");
    }

    private static void CatchDisplayedSlide(float size)
    {
        var t = new Trial(size: size);
        t.Send(Down, t.Hand);
        t.Send(Up, t.Hand + Vector2.UnitX * size);
        var shown = t.State.Feet;
        var hand = t.Hand;
        t.Expect(t.State.Activity == Sliding, "水平抛出后应在地面滑动");
        t.Steps(7);
        var next = t.State;
        t.Expect(!t.Sim.HitTest(hand), "滑动距离应足以越过原抓点");
        // 即使误点处后来移入了身体，按旧帧判断也不能抓到，更不能先挪回去再判定。
        t.Sim.Advance(TimeSpan.Zero, [new(t.Sim.Elapsed, Down, t.Hand, shown)]);
        t.Expect(t.State.Feet == next.Feet && t.State.Velocity == next.Velocity &&
            t.State.Activity == Sliding, "空白处的按下影响了滑行");
        t.Sim.Advance(TimeSpan.Zero, [new(t.Sim.Elapsed, Down, hand, shown)]);
        t.Expect(t.State.Activity == Held && t.State.Feet == shown && t.State.Velocity == default,
            "没有在画面上显示的脚位接住月月");
        t.Send(Up, hand);
        t.Expect(t.State.Interactions is { Grabs: 2, Roughs: 1, LastRelease: ReleaseKind.Place },
            "显示帧到按下之间的滑行不能算进新手势");
    }
}
