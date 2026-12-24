using Stopwatch = System.Diagnostics.Stopwatch;
using System.Numerics;
using Yueyue;
using static Yueyue.Activity;
using static Yueyue.Expression;

static partial class Checks
{
    public static void BehaviorAndStability()
    {
        FreeTime();
        TravelAndSupport();
        PauseTravel();
        DisplacedTravel();
        ChairRest();
        foreach (var reason in new[] { Reason.Resume, Reason.Relocated, Reason.PassedTarget, Reason.WorkspaceChanged })
            InterruptWalk(reason);
        Console.WriteLine("通过：双向转身、支撑脚与位移、收步、休息、窄桌面、中断续走及放弃失效目标");
        Attention();
        MoodAndTail();
        TailMotion();
        TailSides();
        GentleTail();
        WalkingTail();
        Console.WriteLine("通过：掠过与停留、转身视线、短期记忆、心情与换侧、轻摆、尾节长度、行走反弯与收步余摆");
        Stability();
    }

    private static void FreeTime()
    {
        const int steps = 4 * 60 * Simulation.Hz;
        int[] seeds = [1, 27, 164, 285];
        var activities = new HashSet<Activity>();
        var firstGoals = new HashSet<float>();
        bool left = false, right = false, tired = false, rested = false, proud = false, drowsy = false;
        foreach (int seed in seeds)
        {
            var wide = new Trial(seed);
            Frame last = wide.State;
            float? firstGoal = null;
            wide.Steps(steps, f =>
            {
                activities.Add(f.Activity);
                CheckLinks(wide, f);
                firstGoal ??= f.Plan.TargetX;
                left |= f.Contact == Contact.Left;
                right |= f.Contact == Contact.Right;
                tired |= last.Activity == Walking && f.Fatigue > last.Fatigue;
                rested |= last.Activity == Seated && f.Fatigue < last.Fatigue;
                proud |= f.Pose.Expression == Proud;
                drowsy |= f.Pose.Expression == Drowsy;
                wide.Expect(f.Grounded && f.Contact != Contact.None, "自主活动不应离地");
                if (f.Activity == Walking)
                    wide.Expect(TailX(f) * f.Facing < 0, "行进时尾巴应跟在身后");
                if (last.Plan.Intent == Intent.Walk && f.Plan.Intent != Intent.Walk)
                    wide.Expect(f.Plan.Reason == Reason.Arrived && f.Feet.X == last.Plan.TargetX
                        && last.Pose.Travel.Clip == TravelClip.TurnIn
                        && f.Velocity == default && f.Contact == Contact.Both, "未收步并转回正面便宣布到达");
                if (last.Pose.Travel.Clip != TravelClip.Stride)
                    wide.Expect(f.Feet == last.Feet, "原地动作脚底漂移");
                last = f;
            });
            if (firstGoal.HasValue) firstGoals.Add(firstGoal.Value);

            var narrow = new Trial(seed, desk: new Workspace(-60, 0, 80, 320));
            var start = narrow.State;
            narrow.Steps(steps, f => narrow.Expect(f.Feet == start.Feet && f.Facing == start.Facing
                && f.Activity is not (Turning or Walking), "不足一步的桌面反复转身或撞边"));
        }
        if (!activities.IsSupersetOf([Idle, Looking, Turning, Walking, Aligning, Summoning, SittingDown, Seated, StandingUp, Departing])
            || firstGoals.Count < 2 || !(left && right && tired && rested && proud && drowsy))
            throw new InvalidOperationException($"seed={string.Join(',', seeds)} t={steps / Simulation.Hz}s 自主覆盖不足：" +
                $"动作={string.Join(',', activities)} 首目标={string.Join(',', firstGoals)} 左右脚={left}/{right} " +
                $"疲劳/恢复={tired}/{rested} 得意/犯困={proud}/{drowsy}");
    }

    private static void InterruptWalk(Reason expected)
    {
        var t = new Trial();
        t.Until(f => f.Pose.Travel.Clip == TravelClip.Stride && MathF.Abs(f.Plan.TargetX!.Value - f.Feet.X) is > 45 and < 69,
            60 * Simulation.Hz, "没有找到即将走完的散步");
        var stride = t.State.Pose.Travel;
        var goal = t.State.Plan;
        var hand = t.Hand;
        float distance = expected switch { Reason.Relocated => -200, Reason.PassedTarget => 82, _ => 0 };
        var lifted = hand + new Vector2(distance * t.State.Facing, -50);
        t.Send(Pointer.Down, hand);
        t.Ramp(hand, lifted, 80);
        t.Expect(t.State.Activity == Held && t.State.Plan == goal, "拎起时未暂停目标");
        if (expected == Reason.WorkspaceChanged)
            t.Sim.SetWorkspace(new Workspace(-60, 0, 100, 360));
        t.Send(Pointer.Up, lifted);
        t.Until(f => f.Grounded && f.Activity is Idle or Walking, 120, "放下后未站稳");
        t.Expect(t.State.Plan.Reason == expected, $"中断后应为 {expected}");
        if (expected == Reason.Resume)
        {
            t.Expect(t.State.Plan.TargetX == goal.TargetX && t.State.Pose.Travel == stride,
                "原处续走更换了目标或步态");
            t.Until(f => f.Plan.Reason == Reason.Arrived, 240, "续走未到达");
            t.Expect(t.State.Pose.Expression != Proud, "中断过的散步不应得意");
        }
        else t.Expect(t.State.Plan.TargetX is null, "未放弃原目标");
    }

    private static void Attention()
    {
        var t = new Trial();
        var eye = t.State.Feet - new Vector2(0, 76);
        t.Ramp(eye - new Vector2(150, 0), eye + new Vector2(150, 0), 10);
        t.Send(Pointer.Leave);
        t.Steps(35, f => t.Expect(!f.Pose.Attentive && f.Activity == Idle, "掠过不应打断活动"));

        var point = eye + new Vector2(90, 0);
        t.Send(Pointer.Move, point);
        t.Until(f => f.Pose.Attentive, 60, "停留未引起注视");
        t.Expect(t.State.Pose.Eyes.X > t.State.Pose.Head.X, "眼神应先于头部");
        t.Until(f => !f.Pose.Attentive, 180, "注视未放松");
        t.Steps(180, f => t.Expect(!f.Pose.Attentive, "停在原地的指针反复引起注视"));

        // 先观察自发转身的时机，再用相同种子在转身前停住指针。
        var probe = new Trial();
        probe.Until(f => f.Activity == Turning, 120 * Simulation.Hz, "未出现转身");
        var turn = new Trial();
        turn.Steps((int)probe.State.Step - 30);
        turn.Send(Pointer.Move, turn.State.Feet + new Vector2(100, -76));
        turn.Until(f => f.Facing < 0, 90, "未朝左转身");
        turn.Expect(turn.State.Pose.Attentive && turn.State.Pose.Eyes.X > 0 && turn.State.Pose.Head.X > 0,
            "转身后应仍看向屏幕右侧的指针");
        turn.Send(Pointer.Leave);
        turn.Steps(8);
        turn.Expect(turn.State.Pose.Attentive, "指针离开后视线应稍作停留");
        turn.Until(f => !f.Pose.Attentive, 60, "指针离开后未放松");
    }

    private static void MoodAndTail()
    {
        static void Tap(Trial t)
        {
            t.Send(Pointer.Down, t.Hand);
            t.Send(Pointer.Up, t.Hand);
            t.Send(Pointer.Leave); // 不让后续的指针停留也抬起尾巴。
            t.Expect(t.State.Interactions.LastRelease == ReleaseKind.Tap, "应识别为轻点");
        }

        var calm = new Trial(seed: 1);
        var tapped = new Trial(seed: 1);
        var shaken = new Trial(seed: 1);
        var hand = shaken.Hand;
        var far = hand + new Vector2(100, 0);
        shaken.Send(Pointer.Down, hand);
        shaken.Ramp(hand, far, 3);
        shaken.Ramp(far, hand, 3);
        shaken.Expect(shaken.State.Pose.Expression == Surprised, "猛晃应先受惊");
        bool raised = false;
        shaken.Steps(30, f => raised |= f.Pose.Expression == Surprised &&
            f.Pose.Tail.Heart.Y < f.Pose.Tail.Root.Y);
        shaken.Expect(raised, "受惊后尾尖没有扬起");
        shaken.Send(Pointer.Up, hand);
        calm.Steps((int)shaken.State.Step);
        tapped.Steps((int)shaken.State.Step);
        Tap(tapped);
        Tap(shaken);
        tapped.Expect(tapped.State.Pose.Expression == Happy, "平静时的这次轻点应开心");
        shaken.Expect(shaken.State.Pose.Expression == Grumpy, "同一轻点不应抹去不满");

        static float Swing(Trial t)
        {
            float min = float.MaxValue, max = float.MinValue;
            t.Steps(60, f =>
            {
                float y = f.Pose.Tail.Heart.Y - f.Pose.Tail.Root.Y;
                min = MathF.Min(min, y);
                max = MathF.Max(max, y);
            });
            return max - min;
        }
        float normal = Swing(calm), happy = Swing(tapped);
        tapped.Expect(normal > 0 && happy > normal, $"开心时尾尖摆幅应增大：平静={normal} 开心={happy}");
        tapped.Expect(TailX(tapped.State) > 25 && TailX(calm.State) < -25,
            "开心时应趁轻点的兴头换边，不必等待指针停留");
        for (int i = 0; i < 14; i++)
        {
            Tap(tapped);
            tapped.Steps(10);
        }
        tapped.Expect(tapped.State.Pose.Expression != Happy, "连续轻点无限延长开心");

        float initial = shaken.State.Displeasure;
        shaken.Steps(Simulation.Hz);
        shaken.Expect(shaken.State.Pose.Expression == Grumpy &&
            shaken.State.Pose.Tail.Heart.Y > shaken.State.Pose.Tail.Root.Y + .34f * shaken.Sim.Size,
            "受惊过去后，不满时尾尖应压低");
        shaken.Until(f => f.Plan.Reason == Reason.Upset && f.Plan.Intent is Intent.Rest or Intent.Walk,
            5 * Simulation.Hz, "不满未影响下一次选择");
        shaken.Expect(shaken.State.Displeasure > 0 && shaken.State.Displeasure < initial, "不满应逐渐减弱");
        shaken.Steps(15 * Simulation.Hz);
        shaken.Expect(shaken.State.Displeasure == 0 && shaken.State.Pose.Expression != Grumpy, "未自然恢复");
    }

    private static void CheckLinks(Trial t, Frame f)
    {
        var tail = f.Pose.Tail;
        ReadOnlySpan<Vector2> joints = [tail.Root, tail.P1, tail.P2, tail.P3, tail.P4, tail.P5,
            tail.P6, tail.P7, tail.P8, tail.P9, tail.P10, tail.P11, tail.P12, tail.P13,
            tail.P14, tail.P15, tail.Heart];
        for (int i = 1; i < joints.Length; i++)
            t.Expect(Vector2.Distance(joints[i], joints[i - 1]) <= t.Sim.Size * .61f / 16 + .001f &&
                joints[i].Y < f.Feet.Y - .05f * t.Sim.Size, "尾节越界、拉长或穿地");
    }

    private static void TailMotion()
    {
        var t = new Trial();
        var tail = t.State.Pose.Tail;
        t.Expect(tail.Root == t.State.Feet - new Vector2(0, 49) &&
            tail.Heart.Y > tail.Root.Y && tail.Heart.X < tail.P13.X,
            "尾根应藏在骨盆后，初始尾尖自然垂向身外");
        var desk = new Workspace(-840, -500, 840, 500);
        var shifted = new Trial(desk: desk).State.Pose.Tail;
        t.Expect(Vector2.Distance(tail.Heart - tail.Root, shifted.Heart - shifted.Root) < .001f,
            "负原点改变了静息姿态");

        // 输入可能落在两个模拟步之间；松手也可能是这一拍唯一的新位置。
        foreach (var kind in new[] { Pointer.Move, Pointer.Up })
        {
            var drag = new Trial(desk: desk);
            var hand = drag.Hand;
            drag.Send(Pointer.Down, hand);
            drag.Send(kind, hand - new Vector2(420, 80));
            drag.Expect(drag.State.Step == 0 && drag.State.Pose.Tail.Heart.X >= desk.Left + .07f * drag.Sim.Size,
                $"同拍 {kind} 时尾尖越过左边缘");
            if (kind == Pointer.Move)
            {
                drag.Send(Pointer.Move, hand);
                drag.Expect(drag.State.Pose.Tail == shifted, "同拍拖回原位应恢复尾形，不推进轻摆");
            }
        }

        Vector2 previous = tail.Heart;
        void CheckHook(Frame f)
        {
            var tip = f.Pose.Tail;
            t.Expect(Vector2.Distance(previous, tip.Heart) < .03f * t.Sim.Size, "注视时尾尖突然跳动");
            previous = tip.Heart;
            t.Expect(Vector2.Distance(tip.P15, tip.Heart) > .037f * t.Sim.Size,
                "原地勾尾时末节不能缩短并反转");
        }
        // 指针停在尾巴所在的一侧，只勾尾，不绕到背后。
        t.Send(Pointer.Move, t.Hand - Vector2.UnitX * 24);
        t.Steps(25, CheckHook);
        t.Expect(t.State.Pose.Attentive && t.State.Pose.Tail.Heart.Y > tail.Root.Y,
            "指针引起注意时尾尖不能瞬移");
        t.Steps(65, CheckHook);
        t.Expect(t.State.Pose.Tail.Heart.Y < tail.Root.Y, "专注后应勾起尾巴");
        t.Send(Pointer.Down, t.Hand);
        t.Send(Pointer.Move, t.Hand - new Vector2(0, 80));
        t.Expect(t.State.Pose.Tail.Root == tail.Root - new Vector2(0, 80), "抓起时尾根脱离身体");
        t.Steps(75, f => CheckLinks(t, f));
        t.Expect(t.State.Pose.Tail.Heart.Y - t.State.Pose.Tail.Root.Y > tail.Heart.Y - tail.Root.Y,
            "拎起后应放松下垂");
        t.Send(Pointer.Cancel);
        t.Until(f => f.Activity == Landing, 60, "没有落地");
        var atLanding = t.State.Pose.Tail.Heart.Y;
        t.Steps(10);
        t.Expect(t.State.Pose.Tail.Heart.Y < atLanding - 5, "落地应甩起尾尖");

        var turn = new Trial();
        turn.Until(NeedsTailTurn, 120 * Simulation.Hz, "未出现需要换边的转身");
        var before = turn.State.Pose.Tail;
        bool behind = false;
        turn.Steps(40, f =>
        {
            var now = f.Pose.Tail;
            behind |= MathF.Abs(now.Heart.X - now.Root.X) < 5;
            turn.Expect(Vector2.Distance(before.Heart, now.Heart) < 10, "转身时尾尖瞬移");
            before = now;
        });
        turn.Expect(behind, "转身时尾巴没有绕过背后");

        // 另一种转身从同一开场独立取样，不等待随后的长时间阅读结束。
        turn = new Trial();
        turn.Until(f => f.Pose.Travel.Clip == TravelClip.TurnOut && f.Progress == 0 && !NeedsTailTurn(f),
            120 * Simulation.Hz, "没有遇到尾巴已在身后的转身");
        int direction = turn.State.Pose.Travel.Direction;
        turn.Steps(40, f => turn.Expect(TailX(f) * direction < -15, "已在身后时不应多绕一次"));
    }

    private static float TailX(Frame f) => f.Pose.Tail.Heart.X - f.Pose.Tail.Root.X;

    private static bool NeedsTailTurn(Frame f) => f.Pose.Travel.Clip == TravelClip.TurnOut
        && f.Progress == 0 && TailX(f) * f.Pose.Travel.Direction > 0;

    private static void TailSides()
    {
        // 两张桌面都走不出一步。只有一张能舒展开；是否抽签不应改变身体的选择。
        var open = new Trial(desk: new Workspace(-60, 0, 120, 320));
        var narrow = new Trial(desk: new Workspace(-40, 0, 80, 320));
        var last = open.State;
        bool reachedRight = false, returned = false;
        open.Steps(30 * Simulation.Hz, f =>
        {
            narrow.Steps(1);
            var other = narrow.State;
            open.Expect(f == (other with { Pose = other.Pose with { Tail = f.Pose.Tail } }),
                "换边抽签改变了身体动作");
            narrow.Expect(TailX(other) < 0, "空间不足时不应来回换边");
            open.Expect(MathF.Abs(TailX(f) - TailX(last)) < .05f * open.Sim.Size, "换侧时尾尖瞬移");
            if (MathF.Abs(TailX(f)) < .05f * open.Sim.Size)
            {
                open.Expect(f.Pose.Expression == Calm && !f.Pose.Attentive &&
                    f.Activity is Idle or Looking or Seated, "自发过背应发生在清醒休息时");
                open.Expect(f.Pose.Tail.Heart.Y - f.Pose.Tail.Root.Y < .16f * open.Sim.Size,
                    "从裙后绕过时尾尖垂到了腿间");
            }
            reachedRight |= TailX(f) > .3f * open.Sim.Size;
            returned |= reachedRight && TailX(f) < -.3f * open.Sim.Size;
            last = f;
        });
        open.Expect(returned, "无输入时尾巴没有自主换到另一侧再回来");

        var look = new Trial();
        look.Send(Pointer.Move, look.Hand);
        look.Steps(75);
        look.Expect(look.State.Pose.Attentive && TailX(look.State) > 30, "专注后尾尖没有跟向右侧指针");
        look.Send(Pointer.Move, look.Hand - Vector2.UnitX * 24);
        look.Steps(45);
        look.Expect(look.State.Pose.Eyes.X < 0 && TailX(look.State) > 30, "指针换边时尾巴不应立即折返");
        look.Steps(75);
        look.Expect(TailX(look.State) < -30, "重新停稳后未跟向左侧指针");

        var upset = new Trial();
        var hand = upset.Hand;
        var far = hand + Vector2.UnitX * 60;
        upset.Send(Pointer.Down, hand);
        upset.Ramp(hand, far, 3);
        upset.Ramp(far, hand, 3);
        upset.Steps(26);
        upset.Send(Pointer.Up, hand);
        upset.Send(Pointer.Move, hand - Vector2.UnitX * 24);
        upset.Steps(70);
        upset.Expect(upset.State.Pose.Expression == Grumpy && upset.State.Pose.Eyes.X < 0 &&
            TailX(upset.State) > 25, "不满时应看向左侧指针，却把尾巴让到右侧");
    }

    // 外半段相对自身弦线的有符号弯度。仅旋转一条固定弧线不能改变符号。
    private static float TailBend(Tail tail)
    {
        var chord = Vector2.Normalize(tail.Heart - tail.P8);
        var mid = tail.P12 - tail.P8;
        return chord.X * mid.Y - chord.Y * mid.X;
    }

    private static void GentleTail()
    {
        static float Sway(Trial t, int ticks)
        {
            var last = t.State.Pose.Tail;
            float low = 0, high = 0, path = 0;
            t.Steps(ticks, f =>
            {
                var tail = f.Pose.Tail;
                float bend = TailBend(tail) / t.Sim.Size;
                low = MathF.Min(low, bend);
                high = MathF.Max(high, bend);
                float delta = Vector2.Distance(tail.Heart, last.Heart) / t.Sim.Size;
                t.Expect(tail.Root == last.Root && delta < .01f, "原地轻摆时尾根移动或尾尖跳动");
                path += delta;
                last = tail;
            });
            t.Expect(low < -.008f && high > .008f, "身体不动时尾梢没有来回反弯");
            return path * Simulation.Hz / ticks;
        }

        var t = new Trial(size: 240, desk: new Workspace(0, 0, 720, 520));
        float idle = Sway(t, 2 * Simulation.Hz - 1);
        t.Until(f => f.Pose.Expression == Proud, 90 * Simulation.Hz, "没有得意地到达");
        float entry = TailX(t.State);
        t.Steps(Simulation.Hz);
        t.Expect(t.State.Pose.Tail.Heart.Y < t.State.Pose.Tail.Root.Y, "得意时没有抬尾");
        t.Expect(entry * TailX(t.State) < 0, "得意时没把扬起的尾尖展示到另一侧");
        t.Until(f => f.Pose.Expression == Drowsy, 90 * Simulation.Hz, "没有坐着犯困");
        t.Steps(36);
        float sleepy = Sway(t, 4 * Simulation.Hz);
        t.Expect(t.State.Pose.Expression == Drowsy && sleepy > .01f && sleepy < .5f * idle,
            "犯困后应摆得慢，但不能停住");

        // 正好在换向中点按住，身体停在原拍，尾尖不能一直藏在背后。
        var held = new Trial();
        // 等待和 TailMotion 相同的转身；此前可能有多次完整的顺裙起坐。
        held.Until(NeedsTailTurn, 120 * Simulation.Hz, "没有需要换边的转身");
        held.Until(f => f.Progress == .5f, 24, "转身尚未到达中点");
        held.Send(Pointer.Down, held.Hand);
        held.Steps(Simulation.Hz);
        Sway(held, 4 * Simulation.Hz);
        held.Expect(MathF.Abs(held.State.Pose.Tail.Heart.X - held.State.Feet.X) > .25f * held.Sim.Size,
            "按住转身姿态时尾尖消失");
        held.Ramp(held.Hand, held.Hand - Vector2.UnitY * 60, 36);
        held.Steps(Simulation.Hz);
        Sway(held, 4 * Simulation.Hz);
    }

    private static void WalkingTail()
    {
        const float size = 240;
        foreach (int direction in new[] { -1, 1 })
        {
            var t = new Trial(size: size, desk: new Workspace(0, 0, 720, 341));
            t.Until(f => f.Pose.Travel.Clip == TravelClip.Stride && f.Facing == direction,
                90 * Simulation.Hz, "没有找到指定方向的步态");

            // 只收窄身后的空间，目标仍然有效。心尖不能因为展尾而伸出屏幕。
            float edge = t.State.Feet.X - direction * .25f * size;
            t.Sim.SetWorkspace(new Workspace(direction > 0 ? edge : edge - 720, 0, 720, 341));
            t.Steps(36, f => t.Expect((f.Pose.Tail.Heart.X - edge) * direction > .07f * size,
                "贴边起步未给心尖留出空间"));

            float low = 0, high = 0;
            int opposed = 0;
            var last = t.State.Pose.Tail;
            t.Steps(72, f =>
            {
                var tail = f.Pose.Tail;
                float bend = TailBend(tail);
                low = MathF.Min(low, bend);
                high = MathF.Max(high, bend);
                if ((tail.P8.Y - last.P8.Y) * (tail.Heart.Y - last.Heart.Y) < 0) opposed++;
                t.Expect(f.Pose.Travel.Clip == TravelClip.Stride &&
                    Vector2.Distance(tail.Heart - tail.Root, last.Heart - last.Root) < .025f * size,
                    "步态中断或尾尖瞬移");
                last = tail;
            });
            t.Expect(low < -.02f * size && high > .02f * size, "步行时尾梢始终朝同一侧弯");
            t.Expect(opposed >= 12, "尾中段和尾梢始终同步，缺少滞后");

            t.Until(f => f.Pose.Travel.Clip is TravelClip.PlantLeft or TravelClip.PlantRight,
                6 * Simulation.Hz, "未开始收步");
            var stopped = t.State;
            t.Steps(17);
            t.Expect(t.State.Feet == stopped.Feet &&
                Vector2.Distance(t.State.Pose.Tail.Heart, stopped.Pose.Tail.Heart) > .08f * size,
                "脚步停下时尾梢也立即停住");
        }
    }

    private static void Stability()
    {
        var t = new Trial();
        t.Until(f => f.Activity == Walking, 60 * Simulation.Hz, "缩放前没有走动");
        var desk = new Workspace(-270, -250, 215, 315);
        t.Sim.SetWorkspace(desk);
        t.Expect(t.State.Plan.Reason == Reason.WorkspaceChanged && t.State.Plan.TargetX is null,
            "工作区缩小后保留了不可达目标");

        static bool Finite(Vector2 v) => float.IsFinite(v.X) && float.IsFinite(v.Y);
        static bool Unit(float x) => x is >= 0 and <= 1;
        void Inspect(Frame f)
        {
            CheckLinks(t, f);
            t.Expect(f.Feet.X >= desk.Left && f.Feet.X <= desk.Left + desk.Width &&
                f.Feet.Y >= desk.Top + t.Sim.Size && f.Feet.Y <= desk.Floor &&
                f.Grounded == (f.Feet.Y == desk.Floor), "越界或着地状态错误");
            t.Expect(Finite(f.Velocity) && Finite(f.Pose.Eyes) && Finite(f.Pose.Head) &&
                Unit(f.Pose.Blink) && Unit(f.Pose.Sit) && Unit(f.Fatigue) && Unit(f.Displeasure) && Unit(f.Progress) &&
                (f.Plan.TargetX is not float x || x >= desk.Left && x <= desk.Left + desk.Width),
                "姿态、目标或会话状态异常");
        }
        Inspect(t.State);
        Action<Frame> check = Inspect;
        t.Steps(Simulation.Hz, check);
        desk = new Workspace(-615, -413, 730, 320);
        t.Sim.SetWorkspace(desk);

        // 预热后持续输入。统计本线程分配量，能发现逐帧、逐事件累积的列表，不保留帧。
        const int seconds = 2 * 3600;
        var watch = Stopwatch.StartNew();
        long start = t.State.Step, bytes = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < seconds; i++)
        {
            if (i % 30 == 0)
            {
                t.Send(Pointer.Down, t.Hand);
                t.Send(Pointer.Move, t.Hand - new Vector2(0, 45));
                t.Send(Pointer.Cancel);
            }
            else t.Send(Pointer.Move, t.Hand + new Vector2(i % 180, 0));
            t.Steps(Simulation.Hz, check);
        }
        bytes = GC.GetAllocatedBytesForCurrentThread() - bytes;
        watch.Stop();
        long steps = t.State.Step - start;
        t.Expect(steps == seconds * Simulation.Hz, "长时间步数错误");
        t.Expect(bytes < 128 * 1024, $"长时间模拟疑似累积记录，分配 {bytes} 字节");
        Console.WriteLine($"通过：工作区缩放与稳定性，模拟 {steps} 步，分配 {bytes} 字节，用时 {watch.ElapsedMilliseconds} ms");
    }
}
