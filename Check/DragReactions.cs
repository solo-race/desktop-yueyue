using System.Numerics;
using Yueyue;
using static Yueyue.Activity;
using static Yueyue.Pointer;
using static Yueyue.ReactionKind;

static partial class Checks
{
    public static void DragReactions()
    {
        foreach (float size in new[] { 60f, 180f })
        {
            DragEffort(size);
            DragFeeling(size);
            DragPriority(size);
            LiftFromFold(size);
            CarryAtEdges(size);
            SettleGrip(size);
        }
        RegrabDuringRelease();
        DragFromChair();
        LongShake();
        foreach (int hz in new[] { 24, 30, 60 }) DragCadence(hz);

        // 抵住边界后，鼠标在工作区外继续移动不算摇晃，也不会给衣摆或松手凭空加速。
        var edge = new Trial();
        var hand = edge.Hand;
        var wall = hand + new Vector2(410, 0);
        edge.Send(Down, hand);
        edge.Ramp(hand, wall, 180);
        var anchor = edge.State.Feet;
        for (int i = 0; i < 30; ++i)
        {
            edge.Send(Move, i % 2 == 0 ? wall : wall + Vector2.UnitX * 500);
            edge.Steps(1);
            edge.Expect(edge.State.Feet == anchor && edge.State.Pose.Reaction == default &&
                edge.State.Interactions.Roughs == 0, "卡在边缘仍累计猛晃");
        }
        edge.Send(Up, wall);
        edge.Expect(edge.State.Velocity == default && edge.State.Interactions.LastRelease == ReleaseKind.Place,
            "边界外的移动产生甩速");
        Console.WriteLine("通过：轻提、挣扎、缓拖脱力与衣摆滞后，边界、松手收势、再晃、再抓、拖后情绪消退及打扰中拖走");
    }

    private static void DragFeeling(float size)
    {
        // 同一高度、同一放法。挣扎与脱力都可能带着不满；身体仍脱力时也可能已经消气。
        foreach (var (hold, look) in new[] { (24, DragLook.Hollow), (60, DragLook.Hollow),
            (5 * Simulation.Hz, DragLook.Sullen), (13 * Simulation.Hz, DragLook.None) })
        {
            var t = new Trial(size: size);
            t.Send(Down, t.Hand);
            t.Send(Move, t.Hand - Vector2.UnitY * (.8f * size));
            t.Steps(hold);
            var before = t.State;
            t.Expect(before.Pose.Reaction.Kind == (hold == 24 ? Struggle : Limp) && before.Pose.DragLook == look,
                "握持反应与实际不满未分开");
            t.Send(Up, t.Hand);
            t.Expect(t.State is { Activity: Falling, Interactions.LastRelease: ReleaseKind.Place } &&
                t.State.Displeasure == before.Displeasure, "放手改变了心情或产生了甩速");
            bool landed = false;
            t.Steps(45, f =>
            {
                landed |= f.Activity == Landing;
                t.Expect(f.Pose.Reaction == default && f.Pose.DragLook == look &&
                    (f.Pose.Expression == Expression.Grumpy) == (look != DragLook.None),
                    "下落、落地或站稳重置了心情，或把脱力当成了心情");
            });
            t.Expect(landed && t.State is { Activity: Idle, Grounded: true, Pose.GripExit: null },
                "情绪阻碍了站稳或延长了收势");

            // 再轻拿轻放两次；只有经过的模拟时间能减轻不满，不能清空或刷新它。
            for (int i = 0; i < 2; i++)
            {
                t.Send(Down, t.Hand);
                t.Ramp(t.Hand, t.Hand - Vector2.UnitY * (.24f * size), 12);
                t.Expect(t.State.Pose.Reaction == default && t.State.Pose.DragLook == look, "再抓重置情绪或继承挣扎");
                t.Send(Up, t.Hand);
                t.Until(f => f.Activity == Idle, 45, "轻放后未站稳");
                float expected = MathF.Max(0, before.Displeasure - (t.State.Step - hold) / (12f * Simulation.Hz));
                t.Expect(MathF.Abs(t.State.Displeasure - expected) < .00001f && t.State.Pose.DragLook == look &&
                    t.State.Interactions is { Roughs: 1, Taps: 0, LastRelease: ReleaseKind.Place },
                    "轻拿轻放改变了不满程度或误记了互动");
            }
            if (look != DragLook.Hollow) continue;
            // 松手后的指针还在上方。注意它，但不要让抬头的普通眼神盖掉不满。
            t.Send(Move, t.Hand - Vector2.UnitY * (.5f * size));
            t.Steps(42, f => t.Expect(f.Pose.Gesture == default, "拖后还没消气就抬头示好"));
            t.Expect(t.State.Pose is { Social.Kind: SocialKind.Watch, Eyes.Y: < 0 }, "不满阻断了对指针的注意");
            t.Until(f => f.Pose.DragLook == DragLook.Sullen, 2 * Simulation.Hz, "空瞳没有逐渐转为不悦");
            t.Expect(t.State is { Displeasure: > 0, Pose.Expression: Expression.Grumpy }, "撤掉空瞳时提前消气");
            t.Until(f => f.Displeasure == 0, 12 * Simulation.Hz, "不满未自然消退");
            t.Expect(t.State.Pose is { DragLook: DragLook.None, Expression: not Expression.Grumpy }, "恢复后还有残留");
        }
    }

    private static void LongShake()
    {
        var t = new Trial(localTime: new(11, 0));
        var hand = t.Hand;
        t.Send(Down, hand);
        // 缓推后同拍快速往返，甩速抵消，但实际快移量未消。持续超过一次不满的完整消退时间。
        for (int i = 0; i < 28; i++)
        {
            if (i != 0) t.Steps(30);
            var memory = t.Sim.Memory;
            t.Send(Move, hand + Vector2.UnitX * (.1f * t.Sim.Size));
            t.Send(Move, hand + Vector2.UnitX * t.Sim.Size);
            t.Send(Move, hand);
            t.Expect(t.State is { Displeasure: 1, Interactions.Roughs: 1 } &&
                (i == 0 || t.Sim.Memory == memory), "反复猛晃没有刷新情绪或重复扣了信任");
        }
        t.Steps(2);
        var before = t.State;
        t.Send(Up, hand);
        t.Expect(t.State is { Activity: Idle, Interactions.LastRelease: ReleaseKind.Place, Pose.DragLook: DragLook.Hollow }
            && t.State.Displeasure == before.Displeasure, "原地放回时快移余量又加罚或不经落地便丢失了空瞳");
        t.Sim.SyncClock(new(11, 1), TimeSpan.FromMinutes(1));
        t.Expect(t.State is { Displeasure: 0, Pose.DragLook: DragLook.None }, "长间隔回来后短期情绪残留");
    }

    private static void LiftFromFold(float size)
    {
        // 左边缘抱胸、摇头和已经开始松臂的三处。缓提时不要套用张臂挣扎的留白。
        foreach (int tick in new[] { 15, 172, 362 })
        {
            var t = new Trial(size: size);
            WalkTaps(t, 5);
            t.Steps(tick);
            var from = t.State;
            t.Expect(from.Pose.Reaction.Kind == Fold && (from.Pose.Reaction.Shake > 0) == (tick == 172),
                "未到抱胸中断拍");
            float left = from.Feet.X - .34f * size;
            t.Sim.SetWorkspace(new(left, 0, 840, 500));
            t.Send(Down, t.Hand);
            var point = t.Hand - new Vector2(.1f, .1f) * size;
            t.Send(Move, point);
            var exit = new GripExit(from.Pose.Reaction, 0);
            for (int i = 0; i < 16; i++)
            {
                t.Send(Move, point);
                t.Expect(t.State.Activity == Held && t.State.Pose.GripExit == (exit with { Elapsed = i }) &&
                    t.State.Pose.Reaction == default && MathF.Abs(t.State.Feet.X - left - .24f * size) < .001f,
                    "抓走抱胸时丢了末姿、重播警告或贴边跳位");
                t.Steps(1);
            }
            t.Expect(t.State.Pose is { GripExit: null, DragLook: DragLook.None } && t.State.Interactions.Roughs == 0,
                "松臂超时或把连点后的轻提当成猛拽");
        }
    }

    private static void SettleGrip(float size)
    {
        // 从刚拎起、全力挣扎到完全脱力，每拍放手；物理和姿态用不同的时钟。
        for (int tick = 0; tick <= 60; tick++)
        {
            var t = new Trial(size: size);
            t.Send(Down, t.Hand);
            t.Send(Move, t.Hand + new Vector2(1, -.08f) * size);
            t.Steps(tick);
            var origin = t.State.Pose.Reaction;
            t.Send(Cancel);
            t.Expect(t.State.Activity == Falling && t.State.Step == tick, "松手后没有立即下落");
            int length = tick < 24 ? tick / 2 : 17;
            for (int i = 0; i < length; i++)
            {
                t.Expect(t.State.Pose.GripExit == new GripExit(origin, i) && t.State.Pose.Reaction == default &&
                    t.State.Activity == (i < 8 ? Falling : Landing), "收势改变落地时间、丢失原姿或仍在挣扎");
                t.Steps(1);
            }
            t.Expect(t.State.Pose.GripExit == null, "收势逾时");
        }

        // 只有 Up 一拍跨过剧烈度门槛时，即使甩出也不能补播挣扎末姿。
        var slide = new Trial(size: size);
        slide.Send(Down, slide.Hand);
        slide.Send(Up, slide.Hand + Vector2.UnitX * size);
        slide.Expect(slide.State is { Activity: Sliding, Pose.GripExit: null, Interactions.Roughs: 1,
            Pose.DragLook: DragLook.Sullen, Pose.Expression: Expression.Grumpy }, "只在松手时甩出应不悦，但不补播挣扎或空瞳");
        slide.Until(f => f.Activity == Idle, 60, "甩出后未站稳");
        slide.Send(Down, slide.Hand);
        slide.Send(Move, slide.Hand - Vector2.UnitX * size);
        slide.Steps(24);
        var originSlide = slide.State.Pose.Reaction;
        slide.Send(Move, slide.Hand - Vector2.UnitX * (.1f * size));
        slide.Send(Up, slide.Hand - Vector2.UnitX * (.5f * size));
        slide.Steps(3);
        slide.Expect(slide.State is { Activity: Sliding, Velocity.X: < 0 } &&
            slide.State.Pose.GripExit == new GripExit(originSlide, 3), "滑行没有和松手收势同步推进");

        // 沿地拖动后可以原地收势，但新警告不能被旧姿态盖住。
        var ground = new Trial(size: size);
        ground.Send(Down, ground.Hand);
        ground.Send(Move, ground.Hand + Vector2.UnitX * size);
        ground.Steps(60);
        ground.Send(Up, ground.Hand);
        ground.Steps(3);
        ground.Expect(ground.State is { Activity: Idle, Pose.GripExit.Elapsed: 3 }, "原地放下丢了收势");
        WalkTaps(ground, 3);
        ground.Expect(ground.State.Pose is { GripExit: null, Reaction.Kind: Fold }, "握持末姿挡住了下一次抱胸");
    }

    private static void RegrabDuringRelease()
    {
        var t = new Trial();
        t.Send(Down, t.Hand);
        t.Send(Move, t.Hand - Vector2.UnitY * t.Sim.Size);
        t.Steps(60);
        t.Send(Move, t.Hand + Vector2.UnitX * 10);
        var limp = t.State.Pose.Reaction;
        t.Send(Up, t.Hand - Vector2.UnitY * 100);
        t.Expect(t.State is { Activity: Falling, Interactions.LastRelease: ReleaseKind.Toss, Velocity.Y: < 0 } &&
            limp.Kind == Limp && t.State.Pose.GripExit == new GripExit(limp, 0), "甩出时重算了松手前的脱力姿态");
        t.Steps(3);
        t.Send(Down, t.Hand);
        t.Send(Move, t.Hand + Vector2.UnitX * 100);
        t.Steps(3);
        t.Send(Cancel);
        t.Expect(t.State.Activity == Falling && t.State.Pose.GripExit == new GripExit(limp, 6),
            "再抓后提早松手重置了尚未完成的收势");
        t.Send(Down, t.Hand);
        t.Send(Move, t.Hand - Vector2.UnitX * 100);
        t.Steps(11, f => t.Expect(f is { Activity: Held, Interactions.Roughs: 3,
            Pose.Reaction: { Kind: Struggle, Tick: 0, Effort: 0 } }, "再抓时没有接住或过早播放新挣扎"));
        t.Expect(t.State.Pose.GripExit == null, "再抓让收势停住");
        t.Steps(24);
        t.Expect(t.State.Pose.Reaction is { Kind: Struggle, Tick: 24, Effort: 1 }, "再抓时跳过了挣扎起势");

        // 松手当拍直接归位，或还离地一点时工作区恰好抬高，两者都应立即让步态接管。
        foreach (int rise in new[] { 0, 12 })
        {
            var walking = StartWalk(11, 18);
            var before = walking.State.Pose.Travel;
            var hand = walking.Hand - Vector2.UnitY * rise;
            walking.Send(Down, walking.Hand);
            walking.Send(Move, hand + Vector2.UnitX * 220);
            walking.Send(Move, hand);
            walking.Steps(13 * Simulation.Hz);
            walking.Send(Up, hand);
            if (rise > 0) walking.Sim.SetWorkspace(new(-1280, 40, 1280, 680 - rise));
            walking.Expect(walking.State is { Activity: Walking, Pose.GripExit: null } &&
                walking.State.Pose.Travel == before, "原地归还后旧姿盖住了恢复的步态");
        }
    }

    private static void CarryAtEdges(float size)
    {
        var t = new Trial(size: size);
        t.Send(Down, t.Hand);
        foreach (float x in new[] { 0f, 840f })
        {
            var corner = new Vector2(x, 0);
            t.Send(Move, corner);
            var at = t.State.Feet;
            t.Expect(t.State.Pose.Reaction.Kind == Struggle && MathF.Abs(at.X - x) >= .37f * size &&
                at.Y >= 1.09f * size, "猛拽到角落没有立即给挣扎和头角留位");
            t.Steps(90, f => t.Expect(f.Feet == at, "静止时抓点游走"));
            t.Send(Move, corner * 2 - new Vector2(100, 100));
            t.Expect(t.State.Feet == at && t.State.Pose.Reaction.Kind == Limp, "越界移动重新激活挣扎");
        }
        t.Send(Up, new(840, 0));
        t.Expect(t.State is { Activity: Falling, Interactions.LastRelease: ReleaseKind.Place } &&
            t.State.Velocity == default, "角落放手时误把边界变化当作甩速");

        // 这次在撞墙前甩出。第一拍已经脱手，收势和侧墙接触不能以普通站姿计算，
        // 否则角尖和悬空的手会穿过边界；撞墙后不能等收势结束又朝墙外飞一次。
        var toss = new Trial(size: size);
        toss.Send(Down, toss.Hand);
        toss.Send(Move, new Vector2(840 - 1.3f * size, .9f * size));
        toss.Steps(70);
        toss.Send(Move, toss.Hand + Vector2.UnitX * (.1f * size));
        toss.Steps(1);
        toss.Send(Up, new Vector2(840 - .30f * size, .45f * size));
        toss.Expect(toss.State is { Activity: Falling, Interactions.LastRelease: ReleaseKind.Toss,
            Pose.GripExit.Origin.Kind: Limp }, "脱力中甩出未立即下落");
        toss.Steps(20, f => toss.Expect(f.Feet.Y >= 1.09f * size && f.Feet.X <= 840 - .37f * size &&
            f.Velocity.X == 0, "收势、撞墙时裁到手或头角，或再次朝墙外飞出"));
    }

    private static void DragCadence(int hz)
    {
        // 模拟频率不变，只改变相同缓拖路径上鼠标的上报频率。
        var t = new Trial();
        t.Send(Down, t.Hand);
        t.Send(Move, t.Hand - Vector2.UnitY * t.Sim.Size);
        t.Steps(120);
        var from = t.Hand;
        var start = t.Sim.Elapsed;
        long settled = t.State.Step + 48;
        var last = t.State.Pose.Reaction;
        for (int i = 1; i <= hz; i++)
        {
            var at = start + TimeSpan.FromTicks(i * TimeSpan.TicksPerSecond / hz);
            var point = from + new Vector2(1, .4f) * (t.Sim.Size * i / hz);
            t.Sim.Advance(at - t.Sim.Elapsed, [new Input(at, Move, point)], f =>
            {
                var r = f.Pose.Reaction;
                t.Expect(r.Kind == Limp && MathF.Abs(r.Sway.X - last.Sway.X) < .15f &&
                    MathF.Abs(r.Sway.Y - last.Sway.Y) < .15f, "缓拖中摆幅跳变或重新挣扎");
                if (f.Step >= settled)
                    t.Expect(r is { Sway.X: >= -1 and < -.90f, Sway.Y: > .74f and <= 1, Trail: >= -1 and < -.90f },
                        "同速缓拖的摆幅因上报频率降低而衰减");
                last = r;
            });
        }
        t.Steps(120);
        var still = t.State.Pose.Reaction;
        t.Expect(still.Sway.Length() < .001f && MathF.Abs(still.Trail) < .001f, "停手后仍在摆动");
    }

    private static void DragFromChair()
    {
        // 拿起后肩心跟手，摆动来自实际位移，换向有惯性。放开当拍保持原姿而非跳回垂直。
        var sway = DeskTrial(hint: true);
        sway.Steps(WorkStart + 72);
        var high = sway.Hand - Vector2.UnitY * 90;
        var right = high + Vector2.UnitX * 60;
        sway.Send(Down, sway.Hand);
        sway.Send(Move, high);
        sway.Expect(sway.State.Pose.DeskExit is { Lift: { X: 0, Y: 0 } }, "离座首拍没有沿用敲键姿");
        sway.Ramp(high, right, 8);
        sway.Expect(sway.Hand == right && sway.State.Pose is { Blink: 1, DeskExit.Lift: { X: < -.3f, Y: 1 } },
            "右拖未跟手、眨眼或没有向左摆动");
        sway.Ramp(right, high, 10);
        var pose = sway.State.Pose.DeskExit;
        sway.Expect(sway.Hand == high && pose is { Lift.X: > .1f }, "向左拖动后手脚没有随之回摆");
        sway.Send(Cancel);
        sway.Expect(sway.State.Activity == Falling && sway.State.Pose.DeskExit == pose, "松手当拍横摆跳变");
        sway.Steps(4);
        sway.Expect(sway.State.Pose is { DeskExit.Lift.X: > 0 and < .1f, Unfold: { Clip: RestClip.Align, Frame: 12 } },
            "撤手伸腿后没有卸力转正");
        sway.Steps(8);
        sway.Expect(sway.State.Pose is { DeskExit: null, PropExit: null, Unfold.Clip: RestClip.None },
            "悬垂延误转正或道具消散");

        var early = DeskTrial();
        early.Steps(ReadStart + 1844);
        early.Send(Down, early.Hand);
        early.Send(Move, early.Hand - Vector2.UnitY * early.Sim.Size);
        early.Steps(12);
        early.Send(Cancel);
        early.Expect(early.State is { Activity: Falling, Pose.GripExit: null, Pose.DeskExit.Elapsed: 12 },
            "退手途中松开却打断离桌、重播挣扎");

        var t = DeskTrial();
        t.Steps(ReadStart + 1844);
        t.Send(Down, t.Hand);
        t.Send(Move, t.Hand - Vector2.UnitY * t.Sim.Size);
        t.Expect(t.State is { Interactions.Roughs: 1, Pose.DeskExit.Motion: DeskMotion.TurnPage },
            "翻页中猛拎未先收书或未记录粗暴抓取");
        t.Steps(30, f => t.Expect(f.Pose.Reaction is { Kind: Struggle, Tick: 0, Effort: 0 },
            "收手起身尚未完成就跳到了挣扎中段"));
        t.Expect(t.State.Pose.Unfold == default && t.State.Pose.DeskExit is null, "起身后仍在退手");
        t.Steps(24);
        t.Expect(t.State.Pose.Reaction is { Kind: Struggle, Tick: 24, Effort: 1 }, "离椅后没有从头接入挣扎");
        t.Steps(24);
        t.Expect(t.State.Pose.Reaction is { Kind: Limp, Effort: 0 }, "离椅后停手仍在挣扎");
        t.Send(Cancel);
        t.Expect(t.State.Activity == Falling && t.State.Pose.Reaction == default, "取消拎起后脱力阻挡下落");
    }

    private static void DragEffort(float size)
    {
        var t = new Trial(size: size);
        var hand = t.Hand;
        var raised = hand - Vector2.UnitY * (.8f * size);
        var right = raised + Vector2.UnitX * size;
        t.Send(Down, hand);
        t.Ramp(hand, raised, 48);
        t.Expect(t.State.Pose.Expression == Expression.Calm && t.State.Pose.Reaction == default &&
            t.State.Interactions.Roughs == 0, "缓提误触情绪");
        t.Ramp(raised, right, 5);
        var last = t.State.Pose.Reaction;
        t.Expect(last.Kind == Struggle && last.Sway.X < 0 && last.Trail > last.Sway.X &&
            t.State.Interactions.Roughs == 1, "没有因急拖而挣扎或脚和裙子未滞后");
        bool full = false;
        t.Steps(40, f =>
        {
            var r = f.Pose.Reaction;
            t.Expect(f.Activity == Held && f.Pose.Expression == Expression.Grumpy &&
                r is { Kind: Struggle, Shake: 0, Effort: >= 0 and <= 1 } &&
                r.Tick == last.Tick + 1 && MathF.Abs(r.Effort - last.Effort) <= .063f,
                "挣扎重启、跳帧或混入主动摇头");
            full |= r.Effort == 1;
            last = r;
        });
        t.Expect(full && last.Effort < 1, "静止后挣扎力度没有先到顶再减弱");
        t.Ramp(right, raised, 60);
        var limp = t.State.Pose.Reaction;
        t.Expect(limp is { Kind: Limp, Shake: 0, Effort: 0, Sway.X: > .8f, Trail: > .8f },
            "恢复正常拖速后未脱力，或裙摆没有跟着缓拖");
        t.Ramp(raised, raised + size * new Vector2(.1f, .1f), 6);
        t.Expect(t.State.Pose.Reaction is { Kind: Limp, Sway.X: < 0, Sway.Y: > 0, Trail: > 0 },
            "拖动反向时没有纵向摆动或裙摆与肩部同步翻转");
        t.Steps(120);
        var still = t.State.Pose.Reaction;
        t.Expect(still.Kind == Limp && still.Sway.Length() < .001f && MathF.Abs(still.Trail) < .001f,
            "静止后衣摆没有衰减");
        // 低频样本也按真实时间算，不能把每段位移都当成一拍之内的猛晃。
        for (int i = 0; i < 4; i++)
        {
            t.Steps(32);
            t.Send(Move, t.Hand + Vector2.UnitX * (i % 2 == 0 ? size : -size));
            t.Expect(t.State.Pose.Reaction.Kind == Limp, "低频缓拖误判成再次挣扎");
        }
        t.Steps(12 * Simulation.Hz);
        still = t.State.Pose.Reaction;
        t.Expect(t.State is { Displeasure: 0, Pose.Expression: Expression.Grumpy, Pose.DragLook: DragLook.None } && still.Kind == Limp,
            "长按中不满值消退后脱力表情变回平静");
        t.Ramp(t.Hand, right, 4);
        t.Steps(25);
        t.Expect(t.State is { Displeasure: > .9f, Pose.Expression: Expression.Grumpy, Pose.DragLook: DragLook.Hollow,
            Pose.Reaction: { Kind: Struggle, Effort: 1 } } &&
            t.State.Pose.Reaction.Tick == still.Tick + 29 && t.State.Interactions.Roughs == 1,
            "同一手再晃没有重新惹恼月月、恢复挣扎，或重置时钟、重复处罚");
        float upset = t.State.Displeasure;
        t.Send(Cancel);
        t.Expect(t.State.Activity == Falling && t.State.Pose.Reaction == default &&
            t.State.Pose.Expression == Expression.Grumpy && t.State.Displeasure == upset &&
            t.State.Velocity == default, "取消后仍在挣扎、带甩速或改变了情绪");
        t.Send(Down, t.Hand);
        t.Steps(16);
        t.Expect(t.State.Activity == Held && t.State.Pose.Reaction == default && t.State.Pose.DragLook == DragLook.Hollow,
            "落地前再抓继承了上次的挣扎、脱力或忘了刚才的猛晃");
        t.Send(Up, t.Hand);
        t.Until(f => f.Activity == Idle && f.Grounded, 90, "再抓放手后未落稳");
        t.Expect(t.State.Interactions == new Interactions(2, 2, 0, 1, ReleaseKind.Place),
            "再抓误算轻点、猛晃或甩放");
    }

    private static void DragPriority(float size)
    {
        var t = new Trial(size: size);
        for (int i = 0; i < 3; ++i)
        {
            t.Send(Down, t.Hand);
            t.Send(Up, t.Hand);
            t.Steps(8);
        }
        var folded = t.State.Pose.Reaction;
        t.Expect(folded.Kind == Fold, "连点未进入抱胸");
        t.Send(Down, t.Hand);
        t.Steps(3, f => t.Expect(f.Activity == Held && f.Pose.Reaction == folded, "抓住后仍播放抱胸"));
        var hand = t.Hand;
        t.Ramp(hand, hand + Vector2.UnitX * (.1f * size), 6);
        t.Expect(t.State.Pose.Reaction == default, "水平拖走仍在抱胸");
        t.Ramp(t.Hand, hand - Vector2.UnitY * size, 4);
        t.Expect(t.State.Pose.Reaction.Kind == Struggle, "抓走后旧反应挡住了挣扎");
        t.Send(Up, t.Hand);
        t.Expect(t.State.Activity == Falling && t.State.Velocity.Y < 0 &&
            t.State.Interactions == new Interactions(4, 4, 3, 1, ReleaseKind.Toss) &&
            t.State.Pose.Reaction == default, "挣扎首拍松手未即刻甩出");
        t.Steps(90, f => t.Expect(f.Pose.Reaction == default && f.Pose.Expression != Expression.Surprised,
            "物理中断后重播了旧反应或吃惊"));
    }
}
