using System.Numerics;
using Yueyue;
using static Yueyue.Activity;
using static Yueyue.Simulation;

static partial class Checks
{
    public static void Avoidance()
    {
        RoomToSit();
        Popups();
        UnderCover();
        InterruptedBedtime();
        CoveredDrag();
        CutOffWalk();
        FocusAndChurn();
        QuietCorners();
        MouseWork();
        Console.WriteLine("通过：底边保护区、整组桌椅、临时遮挡、连续无空间、睡眠、拖放、恢复、焦点切换和操作热区");
    }

    private static void QuietCorners()
    {
        // 编辑器一边只能站人，另一边能散步、摆桌。需要退让时，不能图近就
        // 把自己困在夹缝里；已经在不碍事的角落则不必为此横穿编辑器。
        foreach (bool left in new[] { true, false })
        {
            var t = new Trial(localTime: new(11, 0));
            float x = left ? 110 : 730;
            var hand = t.Hand;
            t.Send(Pointer.Down, hand);
            t.Ramp(hand, hand with { X = hand.X + x - t.State.Feet.X }, 180);
            t.Send(Pointer.Up, t.Hand);
            t.Sim.SetWindows([], new(left ? 94 : 280, 20, 466, 480));
            bool focused = false;
            t.Steps(4 * 60 * Hz, f =>
            {
                if (f.Step > 32 * Hz)
                    t.Expect(!f.Hidden && (left ? f.Footprint.Left >= 560 : f.Footprint.Right <= 280),
                        "退到放不下桌子的狭缝，或返回了焦点窗前");
                focused |= f.Activity is Reading or Working;
            });
            t.Expect(focused, "有安静角落却无法继续读写");
        }

        // 比短菜单更久、足以中断活动的弹窗每隔几秒又出现。不应每次恢复就召椅。
        var rest = new Trial(2, localTime: new(11, 0));
        rest.Sim.Restore(new() { Fatigue = .97f }, TimeSpan.Zero);
        rest.Until(f => f.Activity == Summoning, 4 * Hz, "没有开始织椅");
        for (int i = 0; i < 8; i++)
        {
            rest.Sim.SetWindows([new(0, 0, 840, 500)]);
            rest.Steps(80);
            rest.Sim.SetWindows([]);
            rest.Steps(280, f => rest.Expect(f.Hidden || f.Pose.Rest == default,
                "重复弹窗之间又匆忙召椅"));
        }
        rest.Until(f => f.Activity == Seated, 40 * Hz, "弹窗结束后没有恢复休息");
    }

    private static void MouseWork()
    {
        var work = AtPage(Intent.Work);
        var pass = AtPage();
        var stopped = AtPage();
        float? goal = null;
        int starts = 0;
        for (int i = 0; i < 120; i++)
        {
            // 在桌子前方操作，不碰身体。随后在别处继续忙，不能拖着她换方向。
            var point = new Vector2((i < 30 ? 470 : 270) + i % 2 * 16, 440);
            work.Sim.SamplePointer(point);
            work.Steps(6, f =>
            {
                if (f.Plan is { Reason: Reason.MakeRoom, TargetX: float x })
                {
                    if (f is { Activity: Turning, Progress: 0 } && f.Pose.Travel.Clip == TravelClip.TurnOut) starts++;
                    goal ??= x;
                    work.Expect(f.Step > 45 && x < 390 && goal == x, "太早退让或不停改道");
                }
                work.Expect(!f.Hidden && !f.Pose.Attentive && f.Interactions == default, "忙碌时误判互动或弹出招呼");
            });

            pass.Sim.SamplePointer(new(Math.Min(620, 210 + i * 14), 440));
            pass.Steps(6, f => pass.Expect(f.Activity == Reading, "单向移动后静止也引发让位"));
            if (i == 7) stopped.Sim.SamplePointer(null);
            else stopped.Sim.SamplePointer(i < 7 ? point : new(470, 440));
            stopped.Steps(6, f => stopped.Expect(f.Activity == Reading, "停采后仍累计旧活动区"));
        }
        work.Expect(starts == 1 && goal.HasValue && work.State.Pose.Desk == default, "局部操作时未退让一次");

        // 两边都放不下一整段散步，最大化窗口可以退到边上，但不能连同
        // 正在选取的区域一起忽略。还能退两小步，就不要一直挡着。
        Workspace narrow = new(0, 0, 164, 500);
        var tight = new Trial(desk: narrow, localTime: new(11, 0));
        tight.Sim.Restore(new() { Focus = Intent.Work, SegmentTicks = 123, RoutineTicks = 123, DeskTicks = 123 },
            TimeSpan.Zero);
        tight.Sim.SetWindows([], narrow);
        for (int i = 0; i < 450; i++)
        {
            tight.Sim.SamplePointer(new(118 + i % 2 * 14, 440));
            tight.Steps(6, f => tight.Expect(f.Step < 6 * Hz || f.Footprint.Right < 77 &&
                f.Pose.Rest == default && !f.Hidden, "狭窄屏幕上仍在鼠标活动区读写或再次召椅"));
        }

        // 从选区一端开始采样，另一端距首点可能超过半个身高。小范围往返
        // 要留出位置；更宽的拖选没有可靠的中心，也不应每隔几秒回头看一次。
        foreach (float radius in new[] { 37.5f, 84f })
        {
            var selection = AtPage(Intent.Work);
            for (int i = 0; i < 32 * Hz; i += 4)
            {
                selection.Sim.SamplePointer(new(460 + radius * (1 + MathF.Cos(.12f * i)),
                    440 + 25 * MathF.Sin(.127f * i)));
                selection.Steps(4, f => selection.Expect(f.Step <= 3 * Hz || !f.Pose.Attentive,
                    "把持续拖选的一部分误当作靠近"));
            }
            if (radius < 40) selection.Expect(selection.State.Pose.Desk == default && selection.State.Feet.X < 410,
                "以首点为中心漏掉了正在桌边反复操作的区域");
        }
    }

    private static void FocusAndChurn()
    {
        var page = AtPage();
        Workspace top = new(0, 0, 840, 385);
        Workspace editor = new(250, 40, 425, 460);
        for (int i = 0; i < 60; i++)
        {
            page.Sim.SetWindows([], i % 2 == 1 ? top : editor);
            page.Steps(15, f => page.Expect(f.Activity == Reading && !f.Hidden &&
                f.Feet.X == 420 && f.Pose.PropExit is null, "焦点快速切换时打断阅读"));
        }
        // 窗缘有几个像素抖动仍能安静离桌，收完手才出发。走完不再走回编辑器。
        int exits = 0, turns = 0;
        float x = 420;
        for (int i = 0; i < 34 * Hz; i++)
        {
            page.Sim.SetWindows([], editor with { Left = editor.Left + i % 4 });
            page.Steps(1);
            var f = page.State;
            if (f.Pose.PropExit is { Elapsed: 1 }) exits++;
            if (f is { Activity: Turning, Plan.Reason: Reason.MakeRoom, Progress: 0 } &&
                f.Pose.Travel.Clip == TravelClip.TurnOut) turns++;
            page.Expect(!f.Hidden && Math.Abs(f.Feet.X - x) <= .7f &&
                (f.Pose.Unfold == default || f.Feet.X == 420), "普通焦点导致闪隐、带桌行走或瞬移");
            x = f.Feet.X;
            if (i > 10 * Hz) page.Expect(f.Footprint.Right < editor.Left, "让位之后又原路折回焦点区");
        }
        page.Expect(exits == 1 && turns == 1, "窗口边缘抖动触发多次收桌或退让");

        var full = new Trial(localTime: new(14, 0));
        full.Sim.SetWindows([], new(0, 0, 840, 500));
        bool chair = false;
        full.Steps(120 * Hz, f =>
        {
            if (f.Step > 11 * Hz)
                full.Expect(!f.Hidden && f.Feet.X <= 156, "最大化后消失或又走回中央");
            chair |= f.Activity == Seated;
        });
        full.Expect(chair, "最大化时不再有自己的休息");

        var switching = new Trial();
        int starts = 0;
        for (int i = 0; i < 10; i++)
        {
            switching.Sim.SetWindows([], new(i % 2 == 0 ? 0 : 320, 200, 520, 300));
            switching.Steps(2 * Hz, f =>
            {
                if (f is { Activity: Turning, Plan.Reason: Reason.MakeRoom, Progress: 0 } &&
                    f.Pose.Travel.Clip == TravelClip.TurnOut) starts++;
                switching.Expect(!f.Hidden, "焦点变化不应隐藏");
            });
        }
        switching.Expect(starts is 1 or 2, "在两个焦点窗口间反复跟跑");
    }

    private static void RoomToSit()
    {
        // 两侧仅余站姿的空间，屏幕的负原点不能被当成相对坐标。
        Workspace desk = new(-840, -100, 840, 500);
        Workspace[] sides = [new(-840, 200, 384, 200), new(-384, 200, 384, 200)];
        var t = new Trial(desk: desk, localTime: new(1, 0));
        t.Sim.Restore(new() { Fatigue = .95f, Pressure = 1, AwakeTicks = 20 * 60 * Hz }, TimeSpan.Zero);
        t.Sim.SetWindows(sides);
        sides[1] = new(-20, -50, 20, 100);
        t.Steps(20 * Hz, f => t.Expect(f.Activity is Idle or Looking && f.Feet.X == -420 &&
            f.Pose.Rest == default && t.Sim.Snapshot.IsValid() && t.Sim.Snapshot.SleepTicks == 0,
            "容不下椅子时仍原地织椅、穿墙或错误记录了入睡"));
        t.Sim.SetWindows([]);
        t.Until(f => f.Activity == Sleeping, 12 * Hz, "环境宽裕后丢失了睡意");

        // 短休原椅放得下，但纵使随机流选择阅读也放不下整张桌子。
        var rest = new Trial(2, localTime: new(11, 0));
        rest.Sim.Restore(new() { Fatigue = .9f }, TimeSpan.Zero);
        rest.Sim.SetWindows([new(475, 340, 85, 160)]);
        rest.Until(f => f.Activity == Seated, 10 * Hz, "未在空隙里歇脚");
        rest.Until(f => f.Activity != Seated, 10 * Hz, "坐姿未结束");
        rest.Expect(rest.State.Activity == StandingUp && rest.State.Pose.Desk == default,
            "原椅续做没有检查前方的桌具空间");

        var room = new Trial(2, localTime: new(11, 0));
        room.Sim.Restore(new() { Fatigue = .9f }, TimeSpan.Zero);
        room.Sim.SetWindows([new(460, 340, 30, 160)]);
        room.Until(f => f.Activity == Seated, 12 * Hz, "没有先让出一小步再召椅");
        room.Expect(room.State.Feet.X is > 395 and < 396, "让位没有停在完整半步上");

        var walk = new Trial(localTime: new(11, 0));
        walk.Sim.SetWindows([new(0, 220, 292, 280), new(568, 320, 15, 180)]);
        int strides = 0;
        walk.Steps(6 * 60 * Hz, f =>
        {
            if (f.Pose.Travel.Clip == TravelClip.Stride) strides++;
            walk.Expect(f.Feet.X >= 322 && f.Feet.X <= 538 &&
                (f.Plan.TargetX is not float x || x is >= 322 and <= 538), "走动越过了不连通的保护区");
            if (f.Pose.Desk.Item != DeskItem.None)
                walk.Expect(f.Feet.X - 40 >= 292 && f.Feet.X + 76 <= 568, "前方和身后的桌具空间不够");
        });
        walk.Expect(strides > 60, "有安全路段也不再迈步");
    }

    private static Trial AtPage(Intent task = Intent.Read)
    {
        var t = new Trial(localTime: new(10, 0));
        t.Sim.Restore(new() { Focus = task, SegmentTicks = 123, RoutineTicks = 123, DeskTicks = 123 },
            TimeSpan.Zero);
        return t;
    }

    private static void Popups()
    {
        Workspace edge = new(475, 350, 60, 140);
        var page = AtPage();
        var before = page.State;
        page.Sim.SetWindows([edge]);
        page.Expect(page.State.Hidden && !page.Sim.HitTest(page.Hand) && page.State.Footprint.Right >= 495,
            "只挡桌沿的菜单在零时长回帧仍可见或能捉住");
        page.Send(Pointer.Down, page.Hand);
        page.Sim.SamplePointer(page.Hand);
        page.Steps(18);
        page.Sim.SetWindows([]);
        page.Steps(40, f => page.Expect(f.Hidden && f.Pose.Desk == before.Pose.Desk &&
            !f.Pose.Attentive && f.Interactions == default, "短菜单下进度变化或提前回亮"));
        page.Steps(24);
        page.Expect(!page.State.Hidden && page.State.Activity == Reading && page.State.Feet == before.Feet &&
            page.Sim.Snapshot.SegmentTicks is > 123 and < 130, "短暂遮挡后没有继续原页");

        var desk = AtPage(Intent.Work);
        for (int i = 0; i < 16; i++)
        {
            desk.Sim.SetWindows(i % 2 == 0 ? [edge] : []);
            desk.Steps(15, f => desk.Expect(f.Hidden && f.Activity == Working &&
                f.Pose.Desk.Tick == 63, "抖动菜单反复显隐、收放道具或继续敲键"));
        }
        desk.Sim.SetWindows([edge]);
        desk.Steps(2 * Hz);
        desk.Expect(!desk.State.Hidden && desk.State.Pose.Desk == default && desk.State.Pose.PropExit == null
            && desk.State.Feet == before.Feet && desk.Sim.Snapshot.Focus == Intent.Idle && desk.Sim.Snapshot.IsValid(),
            "持续只挡桌具时未撤桌或连人搬走");

        var summon = new Trial(localTime: new(11, 0));
        summon.Sim.Restore(new() { Fatigue = .95f }, TimeSpan.Zero);
        summon.Until(f => f.Activity == Summoning && f.Pose.Rest.Cue == PropCue.Fly, 4 * Hz, "未进入织椅");
        summon.Sim.SetWindows([new(460, 400, 75, 100)]);
        summon.Steps(3 * Hz, f => summon.Expect(f.Hidden || f.Pose.Rest.Cue == PropCue.None &&
            f.Pose.PropExit == null, "在新弹窗上继续编织椅子"));
    }

    private static void UnderCover()
    {
        Workspace full = new(0, 0, 840, 500);
        var t = AtPage();
        t.Sim.SetWindows([full]);
        var feet = t.State.Feet;
        t.Steps(12 * Hz, f => t.Expect(f.Hidden && f.Feet == feet && !f.Pose.Attentive &&
            t.Sim.Memory == default && t.Sim.Snapshot.IsValid(), "整屏遮挡仍显示、移动或获得练习时长"));
        t.Sim.SetWindows([new(220, 340, 470, 160)]);
        int changes = 0;
        bool hidden = true;
        for (int i = 0; i < 9 * Hz; i++)
        {
            t.Sim.SetWindows([new(220 + i % 4, 340, 470, 160)]);
            t.Steps(1);
            var f = t.State;
            if (hidden != f.Hidden) changes++;
            hidden = f.Hidden;
            t.Expect(Math.Abs(f.Feet.X - feet.X) <= .7f && (f.Hidden || f.Footprint.Right <= 220.01f),
                "临时退避瞬移、反复穿窗或选错方向");
            feet = f.Feet;
        }
        t.Expect(changes == 1 && !hidden && t.State.Feet.X <= 190, "避让后未稳定重现或在边缘反复闪烁");

        var night = new Trial(localTime: new(1, 0));
        night.Sim.SetWindows([full]);
        night.Sim.Restore(new() { SleepTicks = 600, RemainingSleepTicks = 480 }, TimeSpan.Zero);
        night.Send(Pointer.Down, night.Hand);
        night.Steps(300);
        night.Expect(night.State.Hidden && night.State.Activity == Sleeping &&
            night.Sim.Snapshot.RemainingSleepTicks == 180, "睡着被遮挡时没有继续恢复");
        night.Sim.SetWindows([]);
        night.Steps(70);
        night.Expect(!night.State.Hidden && night.State.Activity == Sleeping, "菜单关闭误唤醒");

        var tail = new Trial();
        tail.Sim.SetWindows([new(0, 360, 389, 140), new(451, 360, 389, 140)]);
        Press(tail);
        tail.Expect(tail.State.Interactions.Taps == 1 && !tail.State.Hidden, "原处轻触放大了站姿占地");
        tail.Steps(300, f => tail.Expect(!f.Hidden && f.Pose.Tail.Heart.X is >= 396 and <= 444,
            "站得下的窄缝里没有收住尾梢"));
    }

    private static void InterruptedBedtime()
    {
        // 恢复的睡姿可能恰好挡住输入区。睡着不搬椅子，暂避后仍在原地继续睡。
        Workspace editor = new(290, 70, 365, 430);
        var sleeping = new Trial(localTime: new(1, 0));
        sleeping.Sim.Restore(new() { SleepTicks = 3600, RemainingSleepTicks = 3000 }, TimeSpan.Zero);
        var seat = sleeping.State.Feet;
        sleeping.Sim.SetWindows([], editor);
        sleeping.Steps(4 * Hz);
        sleeping.Expect(sleeping.State.Hidden && !sleeping.Sim.HitTest(sleeping.Hand),
            "睡着后一直挡在用户的焦点区");
        sleeping.Sim.SetWindows([]);
        sleeping.Steps(3 * Hz);
        sleeping.Expect(!sleeping.State.Hidden && sleeping.State.Activity == Sleeping && sleeping.State.Feet == seat
            && sleeping.Sim.Snapshot.RemainingSleepTicks == 3000 - 7 * Hz, "避让打断睡眠或挪动了椅子");

        // 要就寝时，分别在已经开始召椅、还在向安全位置挪步时弹窗。
        // 没有真正睡着，也没有被用户叫醒；不能重新等满二十分钟。
        const int awake = 20 * 60 * Hz;
        var sleepy = new Trial(localTime: new(1, 0));
        sleepy.Sim.Restore(new() { AwakeTicks = awake, Pressure = .9 }, TimeSpan.Zero);
        sleepy.Until(f => f.Activity == Summoning, 4 * Hz, "睡前未开始召椅");
        sleepy.Sim.SetWindows([], editor);
        sleepy.Until(f => f.Activity == Sleeping, 42 * Hz, "焦点稳定后没有另找安静的地方入睡");
        sleepy.Expect(!sleepy.State.Hidden && sleepy.State.Footprint.Right < editor.Left,
            "明明有空间，却在新焦点窗口前入睡");

        foreach (bool moving in new[] { false, true })
        {
            var t = new Trial(localTime: new(1, 0));
            t.Sim.Restore(new() { AwakeTicks = awake, Pressure = .9 }, TimeSpan.Zero);
            if (moving) t.Sim.SetWindows([new(460, 340, 30, 160)]);
            t.Until(f => f.Plan.Intent == Intent.Sleep && f.Activity == (moving ? Turning : Summoning),
                5 * Hz, "未开始就寝");
            t.Sim.SetWindows(moving ? [new(340, 340, 30, 160)] : [new(0, 0, 840, 500)]);
            t.Steps(2 * Hz);
            t.Expect(t.Sim.Snapshot is { AwakeTicks: awake, SleepTicks: 0 } && t.Sim.Snapshot.IsValid(),
                "就寝被遮挡打断却记成睡过一觉");
            t.Sim.SetWindows([]);
            t.Until(f => f.Activity == Sleeping, 45 * Hz, "恢复后迟迟未继续就寝");
            t.Expect(t.Sim.Snapshot.AwakeTicks == 0 && t.Sim.Snapshot.IsValid(), "真正睡着后清醒计时未归零");
        }
    }

    private static void CoveredDrag()
    {
        var t = AtPage();
        var hand = t.Hand;
        t.Send(Pointer.Down, hand);
        t.Send(Pointer.Move, hand - Vector2.UnitY * 150);
        t.Expect(t.State.Pose.PropExit != null, "离桌没有原地残影");
        t.Sim.SetWindows([new(460, 420, 80, 80)]);
        t.Expect(!t.State.Hidden && t.State.Pose.PropExit == null, "原地消散的桌椅仍挡住菜单或连人隐藏");
        var at = t.State.Feet;
        t.Sim.SetWindows([new(at.X - 10, at.Y + 2, 20, 50)]);
        t.Expect(t.State.Hidden && t.State.Footprint.Bottom > at.Y + 2, "悬空脚尖仍挡住新弹窗");
        t.Sim.SetWindows([new(0, 0, 840, 500)]);
        t.Steps(6);
        t.Send(Pointer.Up, hand + new Vector2(95, -155));
        t.Expect(t.State is { Hidden: true, Activity: Falling, Interactions: { Releases: 1, LastRelease: ReleaseKind.Toss } },
            "遮挡吞掉了抛掷或松手");
        t.Until(f => f.Activity == Landing && f.Hidden, 70, "遮挡下没有保持下落缓冲");
        t.Steps(80);
        t.Sim.SetWindows([]);
        t.Steps(66);
        t.Expect(!t.State.Hidden && t.State.Grounded && t.State.Interactions.Grabs == 1 && t.State.Displeasure > 0,
            "重现后没有正确落地或丢失了不满");
    }

    private static void CutOffWalk()
    {
        foreach (int seed in new[] { 3, 11 })
        {
            var control = StartWalk(seed, 5);
            var distant = StartWalk(seed, 5);
            for (int i = 0; i < 360; i++)
            {
                distant.Sim.SetWindows([new(-600 + i % 50, 70, 100, 200)]);
                control.Steps(1);
                distant.Steps(1);
                distant.Expect(distant.State == control.State, "无关窗口拖动扰乱了步态");
            }
            foreach (var (tick, room, insist) in new[] { (-8, .02f, false), (27, .75f, false),
                (32, .01f, false), (5, .6f, true), (84, .04f, true) })
            {
                var t = StartWalk(seed, Math.Min(5, tick));
                if (insist) WalkTaps(t, 3);
                t.Steps(Math.Max(0, tick - 5));
                int sign = t.State.Pose.Travel.Direction;
                float previous = t.State.Feet.X;
                float barrier = previous + sign * room * t.Sim.Size;
                t.Sim.SetWindows([new(barrier + sign * .3f * t.Sim.Size - (sign < 0 ? 20 : 0), 500, 20, 220)]);
                int limit = 350;
                while (t.State.Activity is Walking or Turning && limit-- > 0)
                {
                    t.Steps(1);
                    var f = t.State;
                    t.Expect(!f.Hidden && (f.Feet.X - barrier) * sign <= .01 &&
                        (f.Feet.X - previous) * sign is >= -.01f and < 1.7f, "受阻没有及时收脚、倒走或穿入保护区");
                    previous = f.Feet.X;
                }
                t.Expect(t.State.Activity == Idle && t.State.Pose.Reaction == default, "受阻后没能转正或卡在回望");
            }
        }
    }
}
