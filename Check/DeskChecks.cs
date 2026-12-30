using System.Numerics;
using Yueyue;
using static Yueyue.Activity;
using static Yueyue.DeskMotion;

static partial class Checks
{
    private static readonly Workspace Wide = new(-1280, 40, 1280, 680);

    private static Trial DeskTrial(int seed = 27, bool hint = false, Workspace? area = null)
    {
        var t = new Trial(seed, 240, area ?? Wide);
        t.Sim.WorkHint = hint;
        return t;
    }

    public static void DeskActivities()
    {
        var read = DeskTrial();
        float readingLift = Session(read, Intent.Read, Reason.Bored);
        Session(read, Intent.Read, Reason.ResumeDesk);
        var work = DeskTrial(44);
        float workingLift = Session(work, Intent.Work, Reason.FreeTime);
        Session(work, Intent.Work, Reason.ResumeDesk);
        read.Expect(workingLift > readingLift + .02f, "办公相对阅读未更主动抬尾");
        Session(DeskTrial(5), Intent.Read, Reason.FreeTime);

        // 常驻信号能改变选择，但不能阻止休息、重选或读书。
        var hinted = DeskTrial(6, hint: true);
        Session(hinted, Intent.Work, Reason.WorkHint);
        hinted.Expect(hinted.State.Plan.Reason == Reason.Refreshed, "提示强制续做");
        hinted.Steps(90 * Simulation.Hz - 1, f =>
            hinted.Expect(f.Plan.Intent is not (Intent.Read or Intent.Work), "刚离桌又立即入座"));
        hinted.Until(f => f.Activity == Reading, 90 * Simulation.Hz, "后台常驻时没有重新选到阅读");
        DeskRates(27, Reading);
        DeskRates(44, Working);
        DeskGaze();
        DeskAttention();
        Console.WriteLine("通过：坐稳织桌，108000 拍 × 多轮，翻页 57 次后合书 / 打字核对 290 轮，桌椅分两次各 30 拍消散，走动与续做，24/60/144 Hz 与尾巴响应");
        PauseDesk();
        LeaveDesk();
        DeskSpace();
        Console.WriteLine("通过：桌前暂停与到点同拍抓取、横拖和再抓清场、改工作区、窄处让位与无路可走");
    }

    // 不靠宿主动作片的长度判断是否到点。用连续的事件区间拼满每一次 30 分钟。
    private static float Session(Trial t, Intent intent, Reason reason)
    {
        if (reason != Reason.ResumeDesk)
            t.Until(f => f.Plan.Intent is Intent.Read or Intent.Work, 180 * Simulation.Hz, "未自主选择桌前活动");
        t.Expect(t.State.Step >= 5400 && t.State.Plan.Intent == intent && t.State.Plan.Reason == reason,
            $"应进入 {intent}/{reason}");
        t.Until(f => f.Activity == Aligning, 180, "未在让位后就座");
        var feet = t.State.Feet;
        var goal = new Plan(intent, reason);
        var item = intent == Intent.Read ? DeskItem.Book : DeskItem.Computer;
        var ready = new Desk(item, DeskCue.Ready, 1, DeskMotion.None, 0);
        int tick = 0;
        void At(Activity action, Desk sample, PropCue chair = PropCue.Ready, float amount = 1)
        {
            var f = t.State;
            t.Expect(f.Activity == action && f.Plan == goal && f.Feet == feet && f.Contact == Contact.Both &&
                f.Pose.Rest.Tick == tick && f.Pose.Rest.Cue == chair && f.Pose.Rest.Amount == amount && f.Pose.Desk == sample &&
                f.Pose.Unfold == default && f.Pose.DeskExit == null && f.Pose.Travel == default,
                "桌前动作、道具事件或接缝错误");
            if (action is Furnishing or Reading or Working or Clearing)
                t.Expect(f.Pose.Rest is { Clip: RestClip.Sit, Frame: 90 } && f.Pose.Sit == 1 &&
                    f.Pose.Expression != Expression.Drowsy &&
                    MathF.Abs(feet.Y - f.Pose.Tail.Root.Y - .31f * t.Sim.Size) < .001f, "桌前未清醒坐稳");
            if (action is SittingDown or StandingUp)
                t.Expect(f.Pose.Rest.Clip == RestClip.Sit &&
                    f.Pose.Rest.Frame == (action == SittingDown ? 1 + tick * 24 / 60 : 90 - tick * 24 / 60) &&
                    f.Pose.Sit == (action == SittingDown ? tick / 225f : 1 - tick / 225f), "顺裙起坐错帧");
            tick++;
            t.Steps(1);
        }

        t.Steps(30 + 38, f => t.Expect(f.Pose.Desk == default, "点触前已经有桌面道具"));
        t.Expect(t.State.Activity == Summoning && t.State.Pose.Rest.Cue == PropCue.Tap, "没有先点触召椅");
        t.Steps(108 - 38, f => t.Expect(f.Pose.Desk == default, "椅子未织完就出现桌子"));
        for (int i = 0; i < 225; i++) At(SittingDown, default);
        tick = 0;
        (DeskCue Cue, int Length)[] cues =
            [(DeskCue.Relay, 18), (DeskCue.Legs, 18), (DeskCue.Top, 12), (DeskCue.Item, 18), (DeskCue.Glow, 6)];
        foreach (var (cue, length) in cues)
            for (int i = 0; i < length; i++)
                At(Furnishing, ready with { Cue = cue, Amount = (float)i / length });

        double lift = 0;
        var action = intent == Intent.Read ? Reading : Working;
        var start = t.State.Step;
        var firstTail = t.State.Pose.Tail;
        void Gesture(DeskMotion motion, int length)
        {
            for (int i = 0; i < length; i++)
            {
                var pose = t.State.Pose;
                t.Expect(pose.Tail.Root == firstTail.Root, "桌前尾根漂移");
                lift += pose.Tail.Root.Y - pose.Tail.Heart.Y;
                At(action, ready with { Motion = motion, Tick = i });
            }
        }
        tick = 0;
        Gesture(Reach, 60);
        if (intent == Intent.Read)
            for (int i = 0; i < 58; i++) { Gesture(Scan, 1740); Gesture(i == 57 ? CloseBook : TurnPage, 120); }
        else
            for (int i = 0; i < 290; i++) { Gesture(DeskMotion.Type, 288); Gesture(Review, 84); }
        Gesture(Release, 60);
        t.Expect(t.State.Step - start == 30 * 60 * Simulation.Hz && t.State.Pose.Tail != firstTail &&
            t.State.Fatigue == 0, "半小时计时、尾巴或体力恢复不符");
        tick = 0;
        for (int i = 0; i < 30; i++) At(Clearing, ready with { Cue = DeskCue.Scatter, Amount = i / 30f });
        tick = 0;
        for (int i = 0; i < 225; i++) At(StandingUp, default);
        tick = 0;
        foreach (var motion in new[] { Extend, Hold, Relax })
        for (int i = 0; i < 60; i++)
        {
            var pose = t.State.Pose;
            t.Expect(pose.Rest is { Clip: RestClip.Align, Frame: 12 } && pose.Sit == 0, "伸腰未站直");
            if (tick == 120) t.Expect(pose.Tail.Heart.Y < pose.Tail.Root.Y, "伸腰时未扬尾");
            At(Stretching, new(DeskItem.None, DeskCue.None, 0, motion, i),
                tick < 30 ? PropCue.Scatter : PropCue.None, tick < 30 ? tick / 30f : 0);
        }
        t.Expect(t.State.Activity == Departing, "撤物后未转身离开");
        t.Steps(30, f => t.Expect(f.Pose.Desk == default && f.Pose.Rest.Cue == PropCue.None, "离桌后仍有道具"));
        var plan = t.State.Plan;
        float distance = MathF.Abs(plan.TargetX.GetValueOrDefault() - feet.X) / (ProjectedStride(240) / 2);
        t.Expect(plan.Intent == intent && plan.Reason == Reason.MovementBreak &&
            t.State.Pose.Travel.Clip == TravelClip.TurnOut && distance is > 2.99f and < 8.01f &&
            MathF.Abs(distance - MathF.Round(distance)) < .001f, "没有按完整步幅开始走动休息");
        t.Until(f => f.Activity == Looking, 430, "走动后没有停下张望");
        t.Expect(t.State.Feet.X == plan.TargetX && t.State.Contact == Contact.Both && t.State.Plan.TargetX == null,
            "休息走动未到达终点");
        var arrived = t.State.Step;
        t.Until(f => f.Plan.Reason != Reason.MovementBreak, 360, "走动休息未结束");
        t.Expect(t.State.Step - arrived is >= 180 and < 360 && t.State.Plan.Reason is Reason.ResumeDesk or Reason.Refreshed,
            "走动后没有在 3 至 6 秒内续做或重选");
        return (float)(lift / (108000 * t.Sim.Size));
    }

    private static void DeskRates(int seed, Activity expected)
    {
        // 同一段启动、半小时、休息和续做。每秒仅保留 60 帧参照，逐拍比较完整状态。
        var reference = DeskTrial(seed);
        var rates = new[] { (24, DeskTrial(seed)), (144, DeskTrial(seed)) };
        var frames = new Frame[Simulation.Hz];
        for (int second = 0; second < 1940; second++)
        {
            for (int i = 0; i < frames.Length; i++)
            {
                reference.Steps(1);
                frames[i] = reference.State;
            }
            foreach (var (rate, t) in rates)
            {
                // 中途开关提示不应让时钟重置、阻止休息或影响续做。
                t.Sim.WorkHint = second is >= 120 and < 1930;
                int index = 0;
                Action<Frame> compare = f => t.Expect(f == frames[index++], "刷新率或提示变化影响桌前时钟");
                for (int i = 1; i <= rate; i++)
                {
                    var at = TimeSpan.FromSeconds(second) + TimeSpan.FromTicks(i * TimeSpan.TicksPerSecond / rate);
                    t.Sim.Advance(at - t.Sim.Elapsed, onStep: compare);
                }
                t.Expect(index == frames.Length && t.State == frames[^1], "丢步或采样不一致");
            }
        }
        reference.Expect(reference.State.Activity == expected && reference.State.Plan.Reason == Reason.ResumeDesk,
            "没有跨过续做边界");
    }

    private static void DeskGaze()
    {
        // 不只检查连续眼位：扫过一行、回到行首都要能看出方向。
        var read = DeskTrial();
        read.Until(f => f.Pose.Desk.Motion == Scan, 7200, "未开始扫读");
        read.Steps(180);
        for (int line = 0; line < 12; line++)
        {
            read.Steps(8);
            read.Expect(read.State.Pose.Eyes.X > .14f && read.State.Pose.EyeSide == 1, "未回到行首");
            read.Steps(106);
            var pose = read.State.Pose;
            read.Expect(pose.Eyes.X < -.14f && pose.EyeSide == -1 && pose.Head.X < 0 && pose.Head.X > pose.Eyes.X,
                "未扫到行末或头随眼神整幅摆动");
            read.Steps(16);
        }
        read.Steps(24);
        read.Expect(read.State.Pose.Desk is { Motion: TurnPage, Tick: 24 } && read.State.Pose.Eyes.X < -.14f,
            "夹页时没有看向页角");
        read.Steps(28);
        read.Expect(MathF.Abs(read.State.Pose.Eyes.X) < .14f && read.State.Pose.Eyes.Y < .32f, "目光未随书页抬起");
        read.Steps(32);
        read.Expect(read.State.Pose.Eyes.X > .14f && read.State.Pose.Eyes.Y > .5f, "目光未随书页落下");

        var work = DeskTrial(hint: true);
        work.Until(f => f.Pose.Desk.Motion == Review, 7200, "未开始看屏幕");
        work.Steps(36);
        var screen = work.State.Pose;
        work.Expect(screen.Eyes.X > .45f && screen.Eyes.Y < .15f && screen.Head.X > .2f,
            "停手后未抬头看向屏幕");
        work.Send(Pointer.Down, work.Hand);
        work.Steps(120, f => work.Expect(f.Pose.Desk == screen.Desk && f.Pose.Eyes.X > .45f,
            "按住时仍按全局时钟转移目光"));
        work.Send(Pointer.Cancel);
        work.Steps(48);
        var keys = work.State.Pose;
        work.Expect(keys.Desk is { Motion: DeskMotion.Type, Tick: 0 } && MathF.Abs(keys.Eyes.X) < .14f &&
            keys.Eyes.Y > .38f, "重新打字前未看回键盘");
    }

    private static void DeskAttention()
    {
        foreach (bool hint in new[] { false, true })
        {
            var t = DeskTrial(hint: hint);
            t.Until(f => f.Activity is Reading or Working, 7200, "没有出现桌前动作");
            t.Steps(120);
            var before = t.State;
            t.Expect((hint ? MathF.Abs(before.Pose.Eyes.X) < .14f : before.Pose.Eyes.X > .2f) &&
                before.Pose.Eyes.Y > .4f, "未分别看向书和键盘");
            t.Send(Pointer.Move, before.Feet - new Vector2(140, 165));
            t.Steps(100);
            var pose = t.State.Pose;
            t.Expect(pose.Attentive && pose.Eyes.X < -.3f && pose.Tail.Heart.Y < pose.Tail.Root.Y - 24 &&
                pose.Rest.Frame == before.Pose.Rest.Frame && pose.Desk == (before.Pose.Desk with { Tick = 160 }),
                "留意指针时没有转移目光、勾尾，或打断了桌前动作");
            t.Send(Pointer.Leave);
            t.Steps(60);
            var baseline = DeskTrial(hint: hint);
            baseline.Steps((int)t.State.Step);
            t.Expect(!t.State.Pose.Attentive && Vector2.Distance(t.State.Pose.Eyes, baseline.State.Pose.Eyes) < .001f &&
                t.State.Plan == before.Plan && t.State.Pose.Desk == baseline.State.Pose.Desk,
                "指针离开后未重新专注");
        }
    }
}
