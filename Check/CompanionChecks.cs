using System.Numerics;
using Yueyue;
using static Yueyue.Activity;
using static Yueyue.Pointer;
using static Yueyue.Simulation;

static partial class Checks
{
    public static void Noticing()
    {
        foreach (var size in new[] { 70f, 135f })
        {
            var approach = new Trial(size: size);
            var eye = approach.State.Feet - Vector2.UnitY * size * .84f;
            Vector2 At(float x) => eye + Vector2.UnitX * x * size;
            var pass = new Trial(size: size);
            var away = new Trial(size: size);
            for (int i = 0; i <= 20; i++)
            {
                pass.Sim.SamplePointer(At(-2.4f + i * .24f));
                pass.Steps(2, f => pass.Expect(!f.Pose.Attentive, "高速横穿被当作靠近"));
                away.Send(Move, At(.4f + i * .1f));
                away.Steps(3, f => away.Expect(!f.Pose.Attentive, "向外移动被当作靠近"));
            }

            int first = 0;
            for (int i = 0; i <= 36; i++)
            {
                approach.Sim.SamplePointer(At(-2.6f + .05f * i));
                approach.Steps(2, f =>
                {
                    if (!f.Pose.Attentive || first != 0) return;
                    first = (int)f.Step;
                    approach.Expect(f.Pose.Social.Kind == SocialKind.Approach && f.Pose.Eyes.X < f.Pose.Head.X,
                        "靠近时眼睛没有先看过去");
                });
            }
            approach.Expect(first is >= 12 and < 32, "没有在持续靠近、尚未停下时短瞥");
            int watches = 0;
            for (int i = 0; i < 360; i++)
            {
                approach.Sim.SamplePointer(At(i % 2 == 0 ? -.8f : -.81f));
                approach.Steps(2, f =>
                {
                    if (f.Pose.Social is { Kind: SocialKind.Watch, Tick: 0 }) watches++;
                });
            }
            approach.Expect(watches == 1 && !approach.State.Pose.Attentive, "靠近后没有停稳观察一次，或微抖反复唤起");

            // 从较远处沿同一方向慢慢靠过来，即使持续超过两秒也不是来回操作。
            var slow = new Trial(size: size);
            for (int i = 0; i <= 95; i++)
            {
                slow.Sim.SamplePointer(At(3 - .01f * i));
                slow.Steps(2);
            }
            slow.Expect(slow.State.Pose.Social.Kind == SocialKind.Approach, "慢靠近被误判为持续拖选");

            var stale = new Trial(size: size);
            stale.Sim.SamplePointer(At(1));
            stale.Steps(36, f => stale.Expect(!f.Pose.Attentive, "过期的单点被算作停留"));
            for (int i = 0; i < 12; i++)
            {
                stale.Sim.SamplePointer(At(1));
                stale.Steps(2);
            }
            stale.Expect(stale.State.Pose.Social.Kind == SocialKind.Watch, "新鲜且稳定的环境指针没有引起注意");
            stale.Sim.SamplePointer(null);
            stale.Expect(!stale.State.Pose.Attentive, "停采后仍关注旧指针");
            stale.Send(Down, stale.Hand);
            stale.Sim.SamplePointer(At(-1));
            stale.Steps(36);
            stale.Expect(stale.State.Activity == Held && !stale.State.Pose.Attentive && stale.State.Feet == eye +
                Vector2.UnitY * size * .84f, "环境采样合成了拖动或抢过抓取");
        }
        // 先掠过，再从同一侧靠近。不能把前一程的末尾和回程拼成局部忙碌；
        // 反过来，桌边来回选取时的短弧也不是一次次主动靠近。
        foreach (int stride in new[] { 1, 2, 3, 4 })
        {
            var back = new Trial(size: 240, desk: new(0, 0, 1280, 720));
            var desk = AtPage(Intent.Work);
            bool glanced = false;
            for (int i = 0; i <= 200; i += stride)
            {
                float u = Math.Clamp((i - 66) / 58f, 0, 1);
                back.Sim.SamplePointer(i < 34 ? new(42 + 66 * Math.Max(0, i - 16), 401)
                    : new(1230 - 408 * u, 401 + 68 * u));
                back.Steps(stride, f =>
                {
                    back.Expect(i > 66 || !f.Pose.Attentive, "快速掠过也开始观察");
                    if (i < 124 && f.Pose.Social.Kind == SocialKind.Approach) glanced = true;
                });
                desk.Sim.SamplePointer(new(470 + 18 * MathF.Sin(i * .21f), 444 + 6 * MathF.Sin(i * .13f)));
                desk.Steps(stride, f => desk.Expect(!f.Pose.Attentive, "用户在桌边忙碌却反复抬眼"));
            }
            back.Expect(glanced && back.State.Pose.Gesture == new HeadGesture(HeadCue.TiltRight, 1),
                "折返时没有先短瞥、停稳后侧头");
            desk.Expect(desk.State.Feet.X < 410, "持续鼠标操作没有让位");
        }
        foreach (int side in new[] { -1, 0, 1 })
        {
            var visit = new Trial();
            visit.Send(Move, visit.State.Feet + new Vector2(side * 95, -117));
            visit.Steps(27, f => visit.Expect(f.Pose.Gesture == default, "视线到位前就开始转头"));
            var cue = side < 0 ? HeadCue.TiltLeft : side > 0 ? HeadCue.TiltRight : HeadCue.RaiseChin;
            var last = visit.State.Pose.Gesture;
            visit.Steps(22, f =>
            {
                var now = f.Pose.Gesture;
                visit.Expect(now.Cue == cue && now.Amount >= last.Amount && now.Amount - last.Amount < .07f,
                    "朝向或转头节奏出错");
                last = now;
            });
            visit.Expect(last.Amount == 1 && visit.State.Pose.EyeSide == side, "没有抬头或歪头看用户");
            visit.Send(Down, visit.Hand);
            visit.Expect(visit.State.Pose.Gesture == last, "按下首拍头部跳回站姿");
            visit.Steps(12);
            visit.Expect(visit.State.Pose.Gesture == default, "抓住后一直歪头");
        }
        Console.WriteLine("通过：掠过、远离、趋近短瞥、停稳后抬头或歪头、细小抖动、环境采样时效及手持优先");
    }

    public static void GentleReplies()
    {
        var kinds = new HashSet<SocialKind>();
        int warm = 0, wary = 0;
        for (int seed = 1; seed <= 32; seed++)
        {
            foreach (double trust in new[] { -1d, 1d })
            {
                var t = new Trial(seed, localTime: new(12, 0), memory: new() { Trust = trust });
                Press(t, -1);
                var kind = t.State.Pose.Social.Kind;
                kinds.Add(kind);
                if (kind == SocialKind.SoftSmile)
                {
                    if (trust > 0) warm++;
                    else wary++;
                }
                bool blink = false;
                int smiling = 0, closed = 0;
                var peak = kind switch
                {
                    SocialKind.Nod => new HeadGesture(HeadCue.Bow, 1),
                    SocialKind.SoftSmile => new HeadGesture(HeadCue.SoftSmile, 1),
                    _ => default
                };
                bool smile = kind == SocialKind.SoftSmile;
                t.Steps(smile ? 101 : 26, f =>
                {
                    t.Expect(f.Pose.Social == new Social(kind, (int)f.Step) && f.Pose.Expression == Expression.Calm &&
                        f.Pose.Reaction == default && f.Activity == Idle && f.Displeasure == 0, "单击改变了心情或抢走了自主时钟");
                    blink |= f.Pose.Blink > .8f;
                    if (smile)
                    {
                        if (f.Pose.Blink > .8f) closed++;
                        if (f.Pose.Gesture == peak && f.Pose.Blink < .2f) smiling++;
                        if (f.Step is >= 21 and <= 85) t.Expect(f.Pose.Gesture == peak, "眨眼丢了嘴角或浅笑过早消退");
                        if (f.Step == 101) t.Expect(f.Pose.Gesture == default, "浅笑没有在转身前收回");
                    }
                    if (f.Step == 23) t.Expect(f.Pose.Gesture == peak, "回应没有对应的头部重音");
                });
                t.Expect(blink && t.State.Pose.Eyes.X < -.1f, "没有朝轻点的方向眨眼回应");
                if (smile) t.Expect(smiling >= 54 && closed is >= 1 and <= 3, "没有睁眼保留浅笑和一次短眨眼");
                t.Steps(30);
                t.Expect(t.State.Pose.Social == default && t.State.Pose.Gesture == default, "一次回应没有自行结束");
            }
        }
        if (!kinds.SetEquals([SocialKind.Acknowledge, SocialKind.Nod, SocialKind.SoftSmile]) || warm <= wary)
            throw new InvalidOperationException("空闲轻回应未按互动经历变化");

        // 不为做完微笑强行延长站姿。那一拍已容不下完整起落时，改成点头。
        foreach (int offset in new[] { 44, 45 })
        {
            var t = new Trial();
            t.Steps(offset);
            Press(t);
            t.Expect(t.State.Pose.Social.Kind == (offset == 44 ? SocialKind.SoftSmile : SocialKind.Nod),
                "临近行程切换时没有按余下时间选回应");
            t.Steps(119 - offset);
            t.Expect(t.State.Pose.Gesture == default, "转身前收势不完整");
        }

        TapGaze();
        WalkingReplies();
        foreach (var action in new[] { Reading, Working })
        {
            var t = AtDesk(action);
            var control = AtDesk(action);
            int offset = action == Reading ? 1824 : 100;
            t.Steps(offset);
            control.Steps(offset);
            Press(t, -1);
            long tapped = t.State.Step;
            t.Steps(80, f =>
            {
                control.Steps(1);
                var c = control.State;
                t.Expect(f.Plan == c.Plan && f.Activity == c.Activity && f.Contact == c.Contact &&
                    f.Feet == c.Feet && f.Pose.Travel == c.Pose.Travel && f.Pose.Rest == c.Pose.Rest &&
                    f.Pose.Desk == c.Pose.Desk && f.Pose.Reaction == default, "回应打断了翻页或敲键");
                var kind = f.Step - tapped < 28 ? SocialKind.Acknowledge : SocialKind.None;
                t.Expect(f.Pose.Social.Kind == kind && f.Pose.Gesture == default, "忙时没有短暂回应或回应过度");
            });
            t.Expect(!t.State.Pose.Attentive && Vector2.Distance(t.State.Pose.Eyes, control.State.Pose.Eyes) < .001f,
                "短暂回应后没有接回原活动");
        }

        var pressure = new Trial();
        Press(pressure);
        pressure.Steps(12);
        Press(pressure);
        pressure.Expect(pressure.State.Pose.Social == default && pressure.State.Displeasure > 0, "第二下未让轻回应让位");
        pressure.Steps(12);
        Press(pressure);
        pressure.Expect(pressure.State.Pose.Reaction.Kind == ReactionKind.Fold && !pressure.State.Pose.Attentive,
            "连续打扰未按原规则抱胸");
        var lift = new Trial();
        Press(lift);
        lift.Steps(10);
        lift.Send(Down, lift.Hand);
        lift.Send(Move, lift.Hand - Vector2.UnitY * 110);
        lift.Expect(lift.State.Pose.Social == default && lift.State.Pose.Reaction.Kind == ReactionKind.Struggle,
            "猛提时还在回应");
        var tired = new Trial(localTime: new(10, 0));
        tired.Sim.Restore(new() { Fatigue = .95f }, TimeSpan.Zero);
        Press(tired);
        tired.Expect(tired.State.Pose.Social.Kind == SocialKind.Acknowledge, "疲惫时回应过度");
        tired.Sim.SyncClock(new(10, 2), TimeSpan.FromMinutes(2));
        tired.Expect(tired.State.Pose.Social == default, "挂起后继续回应");
        Console.WriteLine("通过：浅笑停留、双向边走边侧头，步态、翻页、键位逐拍一致；连点、猛提、挂起优先");
    }

    // 与审片的两次轻点同种子、同落点。第二下前后错开几拍，也试两侧的明确注视。
    private static void TapGaze()
    {
        foreach (int shift in new[] { -4, -1, 0, 1, 4 })
        foreach (int x in new[] { -36, -9, 0, 36 })
        {
            var t = new Trial(size: 240, desk: new(0, 0, 1280, 720));
            void Touch(Pointer kind, int dx)
            {
                var p = t.State.Pose;
                t.Send(kind, new(640 + dx, 605));
                t.Expect(t.State.Pose.Eyes == p.Eyes && t.State.Pose.EyeSide == p.EyeSide,
                    "同拍按放重新判定了眼神方向");
            }
            t.Steps(188);
            Touch(Down, -9);
            t.Steps(4);
            Touch(Up, -9);
            t.Expect(t.State.Pose.Social.Kind == SocialKind.SoftSmile, "第一下没有浅笑");
            t.Steps(101, f => t.Expect(f.Pose.Social.Tick < 3 || f.Pose.EyeSide == 0, "浅笑起落时侧视"));
            t.Steps(12);
            t.Expect(t.State.Pose.EyeSide == -1, "浅笑后没有重新张望");
            t.Steps(338 + shift - (int)t.State.Step);
            Touch(Down, x);
            t.Steps(4);
            Touch(Up, x);
            t.Expect(t.State.Pose.Social.Kind == SocialKind.Nod, "第二下没有点头");
            t.Steps(36, f => t.Expect(f.Pose.Social.Tick < 3 || f.Pose.EyeSide == 0, "点头前后瞳孔跳边"));
            t.Steps(8);
            t.Expect(t.State.Pose.EyeSide == (Math.Abs(x) == 36 ? Math.Sign(x) : 0), "点头后未区分正视和看向轻点一侧");
        }
    }

    private static void WalkingReplies()
    {
        foreach (int seed in new[] { 11, 3 })
        {
            var route = StartWalk(seed, 0);
            long start = route.State.Step;
            route.Until(f => f.Pose.Travel.Clip is TravelClip.PlantLeft or TravelClip.PlantRight, 380, "没有收步");
            int end = (int)(route.State.Step - start);
            foreach (int offset in new[] { -12, 30, end - 42, end - 22, end - 12, end - 1, end + 8 })
            {
                var t = StartWalk(seed, offset);
                var control = StartWalk(seed, offset);
                Press(t);
                long tapped = t.State.Step;
                var reply = offset <= end - 12 ? SocialKind.Glance : SocialKind.Acknowledge;
                int hold = 0;
                float previous = 0, rate = 0, peak = 0;
                bool returning = false;
                t.Steps(80, f =>
                {
                    control.Steps(1);
                    var c = control.State;
                    t.Expect(f.Plan == c.Plan && f.Activity == c.Activity && f.Contact == c.Contact &&
                        f.Facing == c.Facing && f.Progress == c.Progress &&
                        f.Feet == c.Feet && f.Pose.Travel == c.Pose.Travel && f.Pose.Rest == c.Pose.Rest &&
                        f.Velocity == c.Velocity && f.Pose.Reaction == default, "侧头打断步态或提前刹步");
                    long elapsed = f.Step - tapped;
                    int span = reply == SocialKind.Glance ? Math.Min(77, end - offset + 18) : 28;
                    var pose = f.Pose;
                    t.Expect(pose.Social.Kind == (elapsed < span ? reply : SocialKind.None), "侧头时长与余程不符");
                    if (elapsed == 4 && reply == SocialKind.Glance)
                        t.Expect(pose.Blink == 1 && pose.Gesture == default, "转头前没眨眼");
                    if (pose.Gesture != default)
                        t.Expect(pose.Gesture.Cue == HeadCue.Glance && f.Activity == Walking &&
                            elapsed >= 7 && pose.Blink <= .34f, "转头和回身或普通眨眼重叠");
                    float amount = pose.Gesture.Amount;
                    float delta = amount - previous;
                    t.Expect(Math.Abs(delta) < .084f && Math.Abs(delta - rate) < .035f, "侧头起落没有缓入缓出");
                    returning |= delta < 0;
                    t.Expect(!returning || delta <= 0, "回正时又转了一次头");
                    if (pose.Social.Kind == SocialKind.Glance && amount < .1f)
                        t.Expect(pose.EyeSide == f.Facing, "侧头前后没有看向前方");
                    if (amount == 1)
                    {
                        t.Expect(elapsed == 24 + hold && pose.EyeSide == 0 && pose.Blink == 0,
                            "转头到位没有连续睁眼正视");
                        hold++;
                    }
                    peak = Math.Max(peak, amount);
                    previous = amount;
                    rate = delta;
                });
                bool seen = reply != SocialKind.Glance ? peak == 0 :
                    offset == end - 12 ? peak is > .5f and < .6f :
                    offset == end - 22 ? peak is > .9f and < 1 :
                    offset == end - 42 ? hold == 19 : hold == 36;
                t.Expect(seen && previous == 0, "侧头停留过长、没看清或不顾余程强行转头");
            }
            var stop = StartWalk(seed, 30);
            Press(stop);
            stop.Steps(20);
            int side = stop.State.Facing;
            var edge = stop.State.Feet.X + side * 82;
            stop.Sim.SetWindows([new(side == 1 ? edge : edge - 40, 500, 40, 220)]);
            stop.Steps(18);
            stop.Expect(stop.State.Activity == Turning && stop.State.Pose.Gesture == default &&
                !stop.State.Pose.Attentive && !stop.State.Hidden, "突然收步未在转正前收回侧头");
            var again = StartWalk(seed, 30);
            Press(again);
            again.Steps(54);
            again.Send(Down, again.Hand);
            again.Expect(again.State.Pose.Gesture == new HeadGesture(HeadCue.Glance, 1), "按下时头部跳变");
            again.Send(Up, again.Hand);
            again.Steps(12);
            again.Expect(again.State.Pose.Gesture == default && again.State.Displeasure > 0, "第二次轻点没有收回侧头");
            Press(again);
            again.Until(f => f.Pose.Reaction.Kind == ReactionKind.LookBack, 120, "轻点侧头盖住了连点警告");
            var cancel = StartWalk(seed, 30);
            Press(cancel);
            cancel.Steps(20);
            var rising = cancel.State.Pose.Gesture;
            cancel.Send(Down, cancel.Hand);
            cancel.Send(Move, cancel.Hand - Vector2.UnitY * 2);
            cancel.Expect(rising is { Cue: HeadCue.Glance, Amount: > 0 and < 1 } &&
                cancel.State.Pose.Gesture == rising, "轻微抖动就丢掉了按下时的侧头");
            cancel.Send(Cancel);
            cancel.Expect(cancel.State.Activity == Falling && cancel.State.Pose.Travel == default &&
                cancel.State.Pose.Gesture == default, "失去抓取的下落首拍仍在用侧行头片");
            var resized = StartWalk(seed, 30);
            Press(resized);
            resized.Steps(23);
            resized.Sim.SetWorkspace(new(resized.State.Feet.X - 90, 40, 180, 680));
            resized.Expect(resized.State.Activity == Idle && resized.State.Pose.Gesture == default &&
                !resized.State.Pose.Attentive, "失去路线后还在用侧行头片");
        }
    }

    public static void Invitations()
    {
        // 窄处放得下椅子、放不下桌，不必每次都先回放半小时阅读。
        static Trial Home(double trust = 1) => new(desk: new(0, 0, 112, 500), localTime: new(11, 0),
            memory: new() { Trust = trust, Walk = new() { Affinity = trust } });
        static Vector2 Point(long step, int period) => new(96, 120 + 28 * (step / period % 2));
        static bool IsInvitation(Frame f) => f.Pose.Social.Kind is SocialKind.Invite or SocialKind.Greet;
        const int minute = 60 * Hz;
        static long Observe(Trial t, long end, int period, bool left = false)
        {
            while (t.State.Step < end)
            {
                var point = Point(t.State.Step, period);
                t.Sim.SamplePointer(left ? point with { X = 16 } : point);
                t.Steps(6);
                if (IsInvitation(t.State)) return t.State.Step;
            }
            return 0;
        }
        var quiet = Home();
        var busy = Home();
        var warm = Home();
        var wary = Home(-1);
        long first = Observe(warm, 18 * minute, 12 * Hz);
        warm.Expect(first >= 4 * minute && warm.State.Pose.Social.Kind == SocialKind.Greet &&
            warm.State.Plan == new Plan(Intent.Look, Reason.Greeting), "长期没有交流后没有在空闲点主动致意");
        quiet.Expect(Observe(quiet, first + minute, int.MaxValue) == 0, "每帧都上报的静止指针被视作真人活动");
        busy.Expect(Observe(busy, first + minute, 12) == 0, "忙碌时主动打扰");
        wary.Expect(Observe(wary, first, 12 * Hz) == 0, "主动意愿没有受到互动经历影响");
        var start = warm.State;
        var arc = new List<int>();
        int handFrame = 0, direction = 0;
        for (int i = 0; i < 32; i++)
        {
            warm.Sim.SamplePointer(Point(first, 12 * Hz));
            warm.Steps(6, f =>
            {
                warm.Expect(f.Feet == start.Feet && f.Pose.Rest.Cue == PropCue.None && f.Pose.Desk == default &&
                    f.Pose.Reaction == default, "致意追逐了指针、施了法或抢占反应");
                var rest = f.Pose.Rest;
                if (IsInvitation(f))
                    warm.Expect(f.Contact == Contact.Both && f.Pose.Travel == default &&
                        f.Pose.Gesture == default && (rest == default || rest is { Clip: RestClip.Wave, Frame: >= 1 and <= 48 }),
                        "抬手时换了脚、转了身或借用了施法手势");
                if (rest.Clip == RestClip.Wave)
                    warm.Expect(f.Pose.EyeSide == 0 && f.Pose.Eyes.Length() < .001f &&
                        (f.Pose.Social.Tick < 30 || f.Pose.Head.Length() < .04f), "挥手时没有看向用户");
                int delta = rest.Frame - handFrame;
                warm.Expect(Math.Abs(delta) <= 1, "挥手抽帧");
                if (delta == 0) return;
                if (direction != delta) arc.Add(handFrame);
                direction = delta;
                handFrame = rest.Frame;
            });
        }
        warm.Expect(arc.SequenceEqual([0, 48, 34, 44]) && handFrame == 0 && warm.State.Plan.Reason != Reason.Greeting &&
            warm.State.Pose.Social == default && warm.State.Interactions == default, "无人回应没有自然收手");
        warm.Expect(Observe(warm, first + 11 * minute, 12 * Hz) == 0, "主动招呼过于频繁");
        // 两次无人回应，下一次至少再等二十四分钟。不因此生气或扣好感。
        long second = Observe(warm, first + 40 * minute, 12 * Hz);
        warm.Expect(second >= first + 12 * minute - 6, "无人回应后不再主动，或第二次过早");
        warm.Steps(3 * Hz);
        warm.Expect(Observe(warm, second + 24 * minute - 6, 12 * Hz) == 0 &&
            warm.State.Interactions == default && warm.State.Displeasure == 0 &&
            Math.Abs(warm.Sim.Memory.Trust - new RoutineMemory { Trust = 1 }.Fade(warm.Sim.Elapsed).Trust) < 1e-8,
            "反复招呼未延长等待，或把不回应当成了打扰");
        long third = Observe(warm, second + 50 * minute, 12 * Hz);
        warm.Expect(third > 0, "没有继续自己的生活和主动交流");
        Press(warm);
        long fourth = Observe(warm, third + 40 * minute, 12 * Hz);
        warm.Expect(fourth >= third + 12 * minute - 6, "回应后未恢复适度的招呼间隔");
        var left = Home();
        left.Expect(Observe(left, first, 12 * Hz, left: true) == first && left.State.Pose.Social.Kind == SocialKind.Invite,
            "左侧招呼不应向右伸手");
        left.Steps(5);
        left.Expect(left.State.Pose.EyeSide == -1 && left.State.Pose.Eyes.X < -.3f, "没有挥手时也忽略了指针");
        left.Sim.SamplePointer(new(96, 240));
        left.Expect(left.State.Pose.Social == default, "用户忙起来后没有撤回邀请");
        Trial Waving()
        {
            var t = Home();
            Observe(t, first, 12 * Hz);
            while (t.State.Pose.Social.Tick < 72 && IsInvitation(t.State))
            {
                t.Sim.SamplePointer(Point(first, 12 * Hz));
                t.Steps(1);
            }
            t.Expect(t.State.Pose.Rest is { Clip: RestClip.Wave, Frame: 48 }, "未到挥手外侧端点");
            return t;
        }
        var answer = Waving();
        var hand = answer.State.Pose.Rest;
        Press(answer);
        answer.Expect(answer.State.Pose.Unfold == new Unfold(hand.Clip, hand.Frame)
            && answer.State.Pose.Social.Kind == SocialKind.Acknowledge, "接住招呼时没有从原姿收手回应");
        answer.Steps(5);
        answer.Expect(answer.State.Pose.EyeSide == 1 && answer.State.Pose.Unfold.Clip == RestClip.Wave,
            "主动正视盖过了真实的轻点回应");
        Press(answer);
        Press(answer);
        answer.Until(f => f.Pose.Reaction.Kind == ReactionKind.Fold && f.Pose.Unfold == default, 36,
            "招呼期间的连点没有让位于不满");
        var busyAgain = Waving();
        busyAgain.Sim.SamplePointer(new(5, 350));
        busyAgain.Expect(!IsInvitation(busyAgain.State) && busyAgain.State.Pose.Unfold == new Unfold(RestClip.Wave, 48),
            "用户忙起来时截断了挥手");
        busyAgain.Steps(28, f => busyAgain.Expect(f.Contact == Contact.Both && f.Pose.Rest == default &&
            (f.Pose.Unfold == default || f.Pose.Unfold.Clip == RestClip.Wave && f.Pose.EyeSide == 0 &&
                f.Pose.Eyes.Length() < .001f), "收手时侧身、扫视或出道具"));
        busyAgain.Expect(busyAgain.State.Pose.Unfold == default, "挥手未收回");
        busyAgain.Steps(6);
        busyAgain.Expect(busyAgain.State.Pose.EyeSide == -1, "收手后没有继续张望");
        var picked = Waving();
        var edge = picked.Hand + new Vector2(32, -20);
        picked.Send(Down, picked.Hand);
        picked.Send(Move, edge);
        picked.Expect(picked.State.Feet.X <= 82 && picked.State.Pose.Unfold == new Unfold(RestClip.Wave, 48),
            "挥手途中抓取时指尖伸出工作区");
        picked.Steps(30);
        picked.Expect(picked.State.Feet.X == 88 && picked.State.Pose.Unfold == default,
            "放下手后没有恢复抓点");
        picked.Send(Up, edge);
        picked.Expect(picked.State.Activity == Falling, "挥手途中没有正常放手");
        // 二维地图可在普通张望时指定出行；正面招呼和被打断后的收袖必须先站稳。
        var mapped = Home();
        mapped.Sim.SetActivityMap(new(new(0, 0, 112, 500), 100, [new(0, 400, 112, 100)], [], []));
        Observe(mapped, first + minute, 12 * Hz);
        var goal = new Vector2(84, 500);
        for (int i = 0; i < 10; i++)
        {
            mapped.Sim.SamplePointer(Point(mapped.State.Step, 12 * Hz));
            mapped.Steps(6);
        }
        mapped.Expect(mapped.State.Pose.Rest.Clip == RestClip.Wave && !mapped.Sim.TryWalkTo(goal),
            "挥手中接了转身路线");
        mapped.Sim.SamplePointer(null);
        mapped.Expect(mapped.State.Pose.Unfold.Clip == RestClip.Wave && !mapped.Sim.TryWalkTo(goal),
            "收袖中接了转身路线");
        mapped.Steps(28);
        mapped.Expect(mapped.Sim.TryWalkTo(goal), "收好手后不能正常起步");
        Console.WriteLine($"通过：久未交流后 {first / Hz}s 首次打招呼；正身双脚站定、两次挥手、忙碌或抓取时自然收手");
    }
}
