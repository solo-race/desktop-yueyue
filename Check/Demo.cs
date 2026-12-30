using System.Numerics;
using Yueyue;
using static Yueyue.Activity;

static class Demo
{
    public static void Workday(int seed)
    {
        Console.WriteLine($"月月 · seed={seed} · 09:00–17:00 模拟工作日，办公提示、最大化窗口，15 Hz 合成指针，从不点击");
        Console.WriteLine("情景           主动次数 / 总秒数   注视秒数   活动分钟（阅读 / 办公 / 走路）");
        void Run(string label, Func<int, Vector2?> pointer, double warmth = 0)
        {
            const int hz = Simulation.Hz;
            Workspace desk = new(0, 32, 1920, 1008);
            RoutineMemory memory = new() { Trust = warmth, Walk = new() { Affinity = warmth } };
            var sim = new Simulation(desk, 240, seed, new(9, 0), memory) { WorkHint = true };
            sim.SetWindows([], desk);
            int read = 0, work = 0, walk = 0, offers = 0, active = 0, glance = 0;
            Action<Frame> count = f =>
            {
                if (f.Hidden) return;
                if (f.Activity == Reading) read++;
                if (f.Activity == Working) work++;
                if (f.Activity == Walking) walk++;
                if (f.Pose.Social.Kind is SocialKind.Approach or SocialKind.Watch) glance++;
                if (f.Pose.Social.Kind is not (SocialKind.Invite or SocialKind.Greet)) return;
                if (f.Pose.Social.Tick == 0) offers++;
                active++;
            };
            for (int i = 0; i < 8 * 3600 * hz; i += 4)
            {
                sim.SamplePointer(pointer(i));
                sim.Advance(Simulation.TimeOf(i + 4) - sim.Elapsed, onStep: count);
            }
            const double minute = 60 * hz;
            Console.WriteLine($"{label}     {offers,3} / {active / (double)hz,4:F1}     {glance / (double)hz,7:F1}" +
                $"        {read / minute,5:F1} / {work / minute,5:F1} / {walk / minute,5:F1}");
        }

        static Vector2? Visit(int tick) => new(805 + 105 * (tick / (12 * Simulation.Hz) % 2), 335);
        Run("无指针输入  ", _ => null);
        Run("指针原地停留", _ => new(420, 865));
        Run("连续来回操作", t => new(720 + 90 * MathF.Sin(t * .12f), 895 + 60 * MathF.Cos(t * .127f)));
        Run("间歇移动初见", Visit);
        Run("间歇移动亲近", Visit, 1);
        Run("间歇移动疏远", Visit, -1);
    }

    public static void Routine(int seed)
    {
        TimeOnly start = new(16, 0);
        Console.WriteLine($"月月 · seed={seed} · 每天 16:00 相处一小时，离线 23 小时。每两分钟若在阅读就轻点一次。");
        Console.WriteLine("日   实际分钟（阅读 / 工作 / 迈步）   轻点    习惯份额（阅读 / 工作 / 散步）");
        RoutineMemory memory = default;
        for (int day = 1; day <= 7; day++)
        {
            var t = new Trial(seed + day - 1, localTime: start, memory: memory);
            int read = 0, work = 0, walk = 0;
            void Observe(Frame f)
            {
                if (f.Activity == Reading) read++;
                if (f.Activity == Working) work++;
                if (f.Pose.Travel.Clip == TravelClip.Stride) walk++;
            }
            for (int i = 0; i < 30; i++)
            {
                t.Steps(120 * Simulation.Hz, Observe);
                if (t.State.Activity != Reading) continue;
                t.Send(Pointer.Down, t.Hand);
                t.Send(Pointer.Up, t.Hand);
                t.Send(Pointer.Leave);
            }
            memory = t.Sim.Memory;
            const double minute = 60 * Simulation.Hz;
            Console.WriteLine($"{day,2}    {read / minute,5:F1} / {work / minute,5:F1} / {walk / minute,5:F1}" +
                $"           {t.State.Interactions.Taps,2}        {memory.Read.Preference,6:P1} /" +
                $" {memory.Work.Preference,6:P1} / {memory.Walk.Preference,6:P1}");
            memory = memory.Fade(TimeSpan.FromHours(23));
        }

        Console.WriteLine("用同一份记忆比较各时段的空闲选择概率（阅读 / 工作 / 自由活动，非时间占比）");
        foreach (int hour in new[] { 11, 16, 21 })
        {
            string Choices(RoutineMemory m)
            {
                var (read, work, free) = DailyRhythm.Weights(new(hour, 0), m, Intent.Idle, TimeSpan.Zero);
                return $"{read:P0} / {work:P0} / {free:P0}";
            }
            Console.WriteLine($"{hour}:00   初见 {Choices(default)}   第八天 {Choices(memory)}" +
                $"   再离线四周 {Choices(memory.Fade(TimeSpan.FromDays(28)))}");
        }
    }

    public static void Night(int seed)
    {
        Workspace bounds = new(0, 0, 1000, 700);
        Vector2 goal = new(900, 650);
        var map = new ActivityMap(bounds, 100, [new(0, 0, 620, 700), new(520, 0, 480, 700)],
            [new(650, 300, 50, 400)], [goal]);
        var time = new TimeOnly(1, 0);
        var t = new Trial(seed, desk: bounds, localTime: time);
        t.Sim.SetActivityMap(map);
        Console.WriteLine($"月月 · seed={seed} · 两个相连区域，障碍 x=650…700、y=300…700");
        t.Until(f => f.Activity == Turning, 90 * Simulation.Hz, "没有出发");
        var route = map.Route(t.State.Feet, goal);
        Console.WriteLine($"自主出行：{t.State.Feet} → {string.Join(" → ", route)}");
        t.Expect(t.Sim.Destination == goal, "没有选中安全点");
        t.Until(f => f.Plan.Reason == Reason.Arrived, 60 * Simulation.Hz, "未能绕行");
        Console.WriteLine($"{time.Add(t.Sim.Elapsed):HH:mm:ss} 抵达 {t.State.Feet}");

        for (int i = 0; i < 3600 && t.State.Activity != Sleeping; i++)
            t.Steps(Simulation.Hz);
        t.Expect(t.State.Activity == Sleeping, "深夜未入睡");
        var saved = t.Sim.Snapshot;
        time = time.Add(t.Sim.Elapsed);
        Console.WriteLine($@"{time:HH:mm:ss} 入睡，预计还睡 {Simulation.TimeOf(saved.RemainingSleepTicks):hh\:mm\:ss}");
        var gap = TimeSpan.FromHours(2);
        time = time.Add(gap);
        var after = new Trial(seed, desk: bounds, localTime: time, memory: t.Sim.Memory);
        after.Sim.SetActivityMap(map);
        after.Sim.Restore(saved, gap);
        var left = Simulation.TimeOf(after.Sim.Snapshot.RemainingSleepTicks);
        Console.WriteLine($@"{time:HH:mm:ss} 离线两小时后重启：{after.State.Activity}，剩余 {left:hh\:mm\:ss}，步号 {after.State.Step}");
        time = time.Add(left);
        after.Sim.SyncClock(time, left);
        Console.WriteLine($"{time:HH:mm:ss} 解锁：{after.State.Activity} · {after.State.Plan.Reason}，步号 {after.State.Step}");
    }

    public static void Run(int seed)
    {
        var t = new Trial(seed);
        float center = t.State.Feet.X;
        float Inward(float distance) => t.State.Feet.X < center ? distance : -distance;
        Frame last = default;
        int walks = 0, arrivals = 0, rests = 0, tosses = 0;

        void Show(Frame f)
        {
            if (f.Step - last.Step < 5 * Simulation.Hz && f.Step != 0 &&
                f.Activity == last.Activity && f.Plan == last.Plan && f.Interactions == last.Interactions &&
                f.Pose.Travel.Clip == last.Pose.Travel.Clip &&
                f.Pose.Expression == last.Pose.Expression && f.Pose.Attentive == last.Pose.Attentive) return;

            string action = f.Activity switch
            {
                Idle => "站立", Looking => "张望", Sleeping => "睡觉",
                Turning => f.Pose.Travel.Clip == TravelClip.TurnIn ? "转回正面" : "转向侧面",
                Walking => f.Pose.Travel.Clip switch
                {
                    TravelClip.Lift => "起步", TravelClip.PlantLeft => "左脚支撑收步",
                    TravelClip.PlantRight => "右脚支撑收步", _ => "走路"
                },
                Aligning => "转身就位", Summoning => "召唤椅子", SittingDown => "坐下", Seated => "坐着",
                Furnishing => "织桌布置", Reading => "读书", Working => "办公", Stretching => "伸懒腰", Clearing => "撤物",
                StandingUp => "起身", Departing => "转回正面",
                Held => "被拎住", Falling => "下落", Sliding => "滑行", Landing => "缓冲",
                _ => throw new ArgumentOutOfRangeException()
            };
            if (f.Activity is Walking or Turning) action += $"→{f.Plan.TargetX:F0}";
            if (f.Interactions.Releases > last.Interactions.Releases)
            {
                if (f.Interactions.LastRelease == ReleaseKind.Toss) tosses++;
                action = f.Interactions.LastRelease switch
                {
                    ReleaseKind.Tap => "轻点", ReleaseKind.Toss => "甩出",
                    ReleaseKind.Place => "放开", _ => "取消"
                } + "·" + action;
            }
            if (f.Interactions.Roughs > last.Interactions.Roughs) action += "·太用力";
            if (f.Plan != last.Plan)
            {
                if (f.Plan.Intent == Intent.Walk && f.Plan.Reason != Reason.Resume) walks++;
                if (f.Plan.Reason == Reason.Arrived) arrivals++;
                if (f.Plan.Intent == Intent.Rest && last.Plan.Intent != Intent.Rest) rests++;
                action += f.Plan.Reason switch
                {
                    Reason.Curious => "·好奇", Reason.Pause => "·歇脚", Reason.Wander => "·散步",
                    Reason.Tired => "·走累了", Reason.Rest => "·休息", Reason.Rested => "·歇好了",
                    Reason.Arrived => "·到达", Reason.Resume => "·接着走", Reason.Released => "·站稳",
                    Reason.Relocated => "·离得太远", Reason.PassedTarget => "·走过头了",
                    Reason.FreeTime => "·空闲", Reason.Bored => "·无聊", Reason.WorkHint => "·工作氛围",
                    Reason.MovementBreak => "·走动休息", Reason.ResumeDesk => "·继续", Reason.Refreshed => "·歇好了",
                    Reason.Upset => f.Plan.Intent == Intent.Walk ? "·赌气走开" : "·闹脾气",
                    _ => ""
                };
            }
            if (f.Pose.Attentive) action += f.Pose.Social.Kind switch
            {
                SocialKind.Acknowledge => "·眨眼回应", SocialKind.Nod => "·点头回应",
                SocialKind.SoftSmile => "·浅笑", SocialKind.Glance => "·侧头回应",
                SocialKind.Greet => "·挥手", _ => "·注视"
            };
            else if (last.Pose.Attentive) action += "·收回目光";
            string mood = f.Pose.Expression switch
            {
                Expression.Surprised => "吃惊", Expression.Happy => "开心", Expression.Proud => "得意",
                Expression.Grumpy => $"不满{MathF.Ceiling(f.Displeasure * 100)}%",
                Expression.Drowsy => "犯困", _ => "平静"
            };
            Console.WriteLine($"{f.Step / (double)Simulation.Hz,5:F2} {f.Feet.X,3:F0},{f.Feet.Y:F0} {action}·{mood}");
            last = f;
        }

        void Wait(int ticks) => t.Steps(ticks, Show);
        void Move(Vector2 from, Vector2 to, int ticks)
        {
            for (int i = 1; i <= ticks; i++)
            {
                Wait(1);
                t.Send(Pointer.Move, Vector2.Lerp(from, to, (float)i / ticks));
                Show(t.State);
            }
        }
        void Cue(string input) => Console.WriteLine($"{t.Sim.Elapsed.TotalSeconds,5:F2} 指针：{input}");
        Vector2 Grab(string input)
        {
            Cue(input);
            var hand = t.Hand;
            t.Send(Pointer.Down, hand);
            t.Expect(t.State.Activity == Held, "按下未抓住身体");
            Show(t.State);
            return hand;
        }
        void Release()
        {
            t.Send(Pointer.Up, t.Hand);
            if (t.State.Interactions.LastRelease != ReleaseKind.Tap) t.Send(Pointer.Leave);
            Show(t.State);
        }
        // 只观察她的选择，等到途中再拎；若一直不走，就在原处互动。
        void WaitForWalk()
        {
            for (int i = 0; i < 15 * Simulation.Hz; i++)
            {
                if (t.State.Pose.Travel.Clip == TravelClip.Stride &&
                    MathF.Abs(t.State.Plan.TargetX!.Value - t.State.Feet.X) is > 40 and < 95) break;
                Wait(1);
            }
        }

        Console.WriteLine($"月月 · seed={seed} · 模拟秒 / 脚下 x,y");
        Show(t.State);
        Wait(14 * Simulation.Hz);
        Cue("快速掠过");
        Move(t.Hand - new Vector2(150, 0), t.Hand + new Vector2(150, 0), 6);
        t.Send(Pointer.Leave);
        Wait(24);
        Cue("停留");
        t.Send(Pointer.Move, t.Hand + new Vector2(Inward(90), -25));
        Wait(60);
        Cue("移开");
        t.Send(Pointer.Leave);
        Wait(42);
        Grab("短按");
        Wait(6);
        Release();
        Wait(60);
        t.Send(Pointer.Leave);

        WaitForWalk();
        var start = Grab("缓提放回");
        var high = start - new Vector2(0, 110);
        Move(start, high, 48);
        Move(high, start - new Vector2(0, 35), 36);
        Release();
        Wait(2 * Simulation.Hz);

        WaitForWalk();
        start = Grab("猛晃后松手");
        // 朝桌面较宽的一侧甩，保留空中再抓的空间。
        high = start - new Vector2(0, 125);
        var side = high + new Vector2(Inward(100), 0);
        Move(start, high, 12);
        Move(high, side, 6);
        Move(side, high, 6);
        Move(high, side, 6);
        Release();
        Wait(10);
        t.Expect(t.State.Activity == Falling && !t.State.Grounded, "甩出后应仍在空中");
        Grab("空中再抓");
        Wait(18);
        Release();
        Wait(16 * Simulation.Hz);
        // 已经开始休息就看到她重新站稳。
        while (t.State.Plan.Intent == Intent.Rest) Wait(1);

        var counts = t.State.Interactions;
        Console.WriteLine($"散步 {walks} 次，到达 {arrivals} 次，休息 {rests} 次");
        Console.WriteLine($"抓/放 {counts.Grabs}/{counts.Releases}，轻点 {counts.Taps}，粗暴 {counts.Roughs}，甩出 {tosses}");
    }
}
