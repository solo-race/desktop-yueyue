using System.Numerics;
using Yueyue;
using static Yueyue.Activity;

static class Demo
{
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
                Idle => "站立", Looking => "张望",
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
            if (f.Pose.Attentive) action += "·注视";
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
            t.Send(Pointer.Leave);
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
