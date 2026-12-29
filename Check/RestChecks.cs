using System.Numerics;
using Yueyue;
using static Yueyue.Activity;
using static Yueyue.Pointer;

static partial class Checks
{
    private static void ChairRest()
    {
        // 取消到达抽签后，seed=27 在此工作区第 3315 拍决定休息，坐稳时抽到 469 拍。
        // 多出的动作只占时间，不得改变决策或借用行为随机数。
        var area = new Workspace(0, 0, 720, 720);
        var t = new Trial(size: 240, desk: area);
        t.Steps(3314, f => t.Expect(f.Plan.Intent != Intent.Rest && f.Pose.Rest == default, "过早进入休息"));
        t.Steps(1);
        var start = t.State;
        var batched = new Trial(size: 240, desk: area);
        batched.Steps((int)start.Step);
        (PropCue Cue, int Length)[] events = [
            (PropCue.Raise, 14), (PropCue.Gather, 14), (PropCue.Hover, 10), (PropCue.Tap, 6),
            (PropCue.Fly, 20), (PropCue.Legs, 12), (PropCue.Seat, 8), (PropCue.Back, 14),
            (PropCue.Glow, 8), (PropCue.Ready, 2)
        ];
        int cue = 0, elapsed = 0;
        void Clip(Activity action, int ticks, RestClip clip, int first, int direction)
        {
            for (int i = 0; i < ticks; i++)
            {
                var f = t.State;
                float phase = (float)i / ticks;
                float sit = action switch { SittingDown => phase, Seated => 1, StandingUp => 1 - phase, _ => 0 };
                int frame = first + direction * (i * 24 / 60);
                var (name, amount) = clip == RestClip.Sit ? (PropCue.Ready, 1f) : (PropCue.None, 0f);
                if (action == Summoning)
                {
                    frame = Math.Min(32, i / 2);
                    var ev = events[cue];
                    name = ev.Cue;
                    amount = name == PropCue.Ready ? 1f : (float)elapsed / ev.Length;
                    if (++elapsed == ev.Length) { elapsed = 0; cue++; }
                    if (i == 38) t.Expect(f.Pose.Eyes.X > .15f, "点触前未注视 Token");
                    if (i == 83) t.Expect(f.Pose.Eyes.X < -.15f, "未跟随 Token 转移视线");
                }
                if (action == StandingUp && i >= 195)
                    (name, amount) = (PropCue.Scatter, (i - 195) / 30f);
                var support = clip != RestClip.Align || frame is 0 or 6 or 12 ? Contact.Both :
                    frame < 6 ? Contact.Right : Contact.Left;
                t.Expect(f.Activity == action && f.Progress == phase && f.Plan == start.Plan && f.Plan.Intent == Intent.Rest &&
                    f.Pose.Unfold == default &&
                    f.Contact == support && f.Feet == start.Feet && f.Pose.Travel == default &&
                    f.Pose.Rest == new Rest(clip, frame, i, name, amount) && f.Pose.Sit == sit, "休息片段、事件或接缝错误");
                if (action == Seated)
                    t.Expect(MathF.Abs(f.Feet.Y - f.Pose.Tail.Root.Y - .31f * t.Sim.Size) < .001f, "椅上尾根高度错误");
                if (clip == RestClip.Sit && frame is >= 57 and <= 61)
                    t.Expect(f.Pose.Blink >= (frame is 57 or 61 ? .55f : 1), "松手时丢失原片眨眼");
                if (i % 13 == 0)
                {
                    batched.Steps((int)(f.Step - batched.State.Step));
                    t.Sim.Advance(TimeSpan.Zero);
                    t.Expect(t.State == f && batched.State == f, "暂停、重读或合并多拍改变了休息姿态");
                }
                t.Steps(1);
                if (action != Seated) t.Expect(t.State.Fatigue == f.Fatigue, "未坐稳就开始恢复体力");
            }
        }
        Clip(Aligning, 30, RestClip.Align, 0, 1);
        Clip(Summoning, 108, RestClip.Summon, 0, 0);
        t.Expect(cue == events.Length && elapsed == 0, "余光未散就开始落座");
        Clip(SittingDown, 225, RestClip.Sit, 1, 1);
        Clip(Seated, 469, RestClip.Sit, 90, 0);
        Clip(StandingUp, 225, RestClip.Sit, 90, -1);
        Clip(Departing, 30, RestClip.Align, 12, -1);
        t.Expect(t.State.Activity == Idle && t.State.Plan == new Plan(Intent.Idle, Reason.Rested) &&
            t.State.Pose.Rest == default && t.State.Pose.Sit == 0, "起身后没有正常回到站立");

        foreach (var action in new[] { Aligning, SittingDown, Seated, StandingUp, Departing })
            InterruptRest(action);
        foreach (int tick in new[] { 0, 13, 21, 36, 38, 43, 55, 68, 80, 92, 102, 107 })
            InterruptRest(Summoning, tick);
        foreach (int tick in new[] { 0, 8, 14, 15, 25 })
            InterruptRest(SittingDown, tick);
        InterruptRest(StandingUp, 218);
        RestAtEdges();
        Console.WriteLine("通过：自主休息、指尖点触与编织事件、24 fps 顺裙起坐、暂停与合帧、按住与中断清场");
    }

    private static void RestAtEdges()
    {
        // 第一次休息前一拍收窄工作区，分别把脚下锚点挤到两端。用原有步幅走到能放椅子的位置。
        foreach (int inward in new[] { -1, 1 })
        {
            var area = new Workspace(inward * 2000, 0, 264, 720);
            Trial NearEdge()
            {
                var t = new Trial(size: 240, desk: new Workspace(0, 0, 720, 720));
                t.Steps(3314);
                t.Sim.SetWorkspace(area);
                float start = t.State.Feet.X;
                t.Steps(1);
                t.Expect(t.State.Plan is { Intent: Intent.Rest, TargetX: float target } &&
                    MathF.Abs(target - start - inward * ProjectedStride(240) / 2) < .001f &&
                    t.State.Pose.Travel.Clip == TravelClip.TurnOut, "贴边休息没按原步幅让出位置");
                t.Steps(60, f => t.Expect(f.Pose.Rest == default, "换位置时提前生成道具"));
                return t;
            }

            var t = NearEdge();
            var before = t.State;
            t.Send(Down, t.Hand);
            t.Steps(5);
            t.Send(Cancel);
            t.Expect(t.State.Plan == before.Plan && t.State.Pose.Travel == before.Pose.Travel &&
                t.State.Feet == before.Feet, "取消按住后丢了就位目标");
            t.Until(f => f.Activity == Aligning, 105, "贴边就位没有接入休息");
            var mark = t.State.Feet;
            t.Expect(mark.X == before.Plan.TargetX && t.State.Plan.TargetX is null &&
                mark.X >= area.Left + 96 && mark.X <= area.Left + area.Width - 108, "没有给椅背和魔法留位置");
            t.Steps(30 + 108 + 225 + 469, f => t.Expect(f.Feet == mark, "就位后移脚"));
            t.Expect(t.State.Activity == StandingUp && t.State.Progress == 0, "为椅子让位改变了休息抽签");

            t = NearEdge();
            t.Send(Down, t.Hand);
            t.Sim.SetWorkspace(area with { Height = 770 });
            t.Sim.SetWorkspace(area);
            t.Send(Cancel);
            t.Expect(t.State.Activity == Idle && t.State.Plan.Intent == Intent.Idle, "工作区移开再复原后恢复了失效的就位目标");
        }
    }

    private static void InterruptRest(Activity action, int? tick = null)
    {
        Trial During()
        {
            var t = new Trial();
            t.Until(f => f.Activity == action && (tick is null ? f.Progress > .4f : f.Pose.Rest.Tick == tick),
                180 * Simulation.Hz, "没有待中断的休息动作");
            return t;
        }
        static bool Clear(Frame f) => f.Pose.Rest == default && f.Pose.Sit == 0;

        var t = During();
        var before = t.State;
        var hand = before.Feet - Vector2.UnitY * 42;
        foreach (var release in new[] { ReleaseKind.Tap, ReleaseKind.Place, ReleaseKind.Cancel })
        {
            t.Send(Down, hand);
            t.Send(Move, hand + new Vector2(3, -3));
            t.Steps(release == ReleaseKind.Tap ? 4 : 36, f => t.Expect(f.Activity == Held &&
                f.Feet == before.Feet && f.Pose.Tail.Root == before.Pose.Tail.Root &&
                f.Pose.Rest == before.Pose.Rest && f.Pose.Sit == before.Pose.Sit, "按住或轻微抖动使休息姿态跳变"));
            t.Send(release == ReleaseKind.Cancel ? Cancel : Up, hand);
            t.Expect(t.State.Activity == action && t.State.Progress == before.Progress &&
                t.State.Pose.Rest == before.Pose.Rest && t.State.Interactions.LastRelease == release,
                "原处松手时休息动作跳变");
        }
        t.Send(Down, hand);
        t.Send(Move, hand - Vector2.UnitY * 40);
        var rest = before.Pose.Rest;
        bool visible = action is SittingDown or Seated or StandingUp || action == Summoning && rest.Tick >= 64;
        PropExit? particles = visible ? new PropExit(before.Feet, rest, default, 0) : null;
        t.Expect(t.State.Pose.PropExit == particles, "抓走时应只在原处消散实际织出的椅子");
        t.Expect(Clear(t.State) && t.State.Pose.Unfold == new Unfold(rest.Clip, rest.Frame),
            "真正拎起后未撤椅，或身体未从按下时的姿态接续");
        t.Send(Cancel);
        t.Until(f =>
        {
            t.Expect(Clear(f), "下落或着地时恢复了旧姿态");
            return f.Activity == Landing;
        }, 60, "未进入落地缓冲");
        t.Send(Down, t.Hand);
        t.Expect(t.State.Activity == Held && Clear(t.State), "落地时再抓恢复了旧坐姿");
        t.Send(Up, t.Hand);
        t.Expect(t.State.Activity == Idle && Clear(t.State), "再抓再放后恢复了旧坐姿");
        t.Steps(30);
        t.Expect(t.State.Pose.Unfold == default && t.State.Pose.PropExit == null, "再次抓放后未能伸直或清除粒子");

        t = During();
        hand = t.Hand;
        t.Send(Down, hand);
        t.Send(Move, hand + Vector2.UnitX * 12);
        t.Expect(t.State.Grounded && Clear(t.State), "沿地面拖走了椅子");
        t.Send(Move, hand);
        t.Send(Cancel);
        t.Expect(t.State.Activity == Idle && Clear(t.State), "拖回原处取消后恢复了旧姿态");
        var current = t.State.Pose.Unfold;
        for (int i = 0; i < 30; i++)
        {
            if (current.Clip == RestClip.Align)
            {
                var contact = current.Frame is 0 or 6 or 12 ? Contact.Both :
                    current.Frame < 6 ? Contact.Right : Contact.Left;
                t.Expect(t.State.Contact == contact, "放回地面后转正的支撑脚和画面不符");
            }
            t.Steps(1);
            var next = t.State.Pose.Unfold;
            bool continuous = current.Clip == next.Clip
                ? next == default || (current.Clip == RestClip.Summon && current.Frame >= 19
                    ? next.Frame == current.Frame + 1 : next.Frame < current.Frame)
                : next == new Unfold(RestClip.Align, 12) && (current.Clip == RestClip.Sit && current.Frame <= 4 ||
                    current.Clip == RestClip.Summon && current.Frame is <= 1 or >= 31) ||
                    current == new Unfold(RestClip.Align, 1) && next == default;
            t.Expect(Clear(t.State) && continuous, "中断后身体倒退或跳过转身");
            if (current.Clip == RestClip.Sit && current.Frame > 4)
                t.Expect(next.Frame >= (current.Frame > 7 ? 7 : 4), "中断后跳过了顺裙与垂手之间的衔接");
            current = next;
        }
        t.Expect(current == default, "拖放后未回到站立");

        // 最后的移动可能只在松手时送达。刚越出轻点容差但仍在原处续走容差内。
        t = During();
        t.Send(Down, t.Hand);
        t.Steps(10);
        t.Send(Up, t.Hand + Vector2.UnitX * 7);
        t.Expect(t.State.Activity == Idle && t.State.Interactions.LastRelease == ReleaseKind.Place &&
            Clear(t.State), "松手时才发生的位移没有中止休息");

        t = During();
        var pose = t.State.Pose;
        var shifted = new Workspace(-840, -500, 840, 500);
        t.Sim.SetWorkspace(shifted);
        t.Expect(t.State.Grounded && t.State.Feet.X == -45 && t.State.Pose.Rest == pose.Rest &&
            t.State.Pose.Sit == pose.Sit, "落地休息没有整体移到新工作区");
        t.Sim.SetWorkspace(shifted with { Left = 0 });
        t.Expect(t.State.Feet.X == 40 && t.State.Pose.Rest == pose.Rest, "工作区左边界没给椅背留位置");
        t.Sim.SetWorkspace(shifted);
        t.Send(Down, t.Hand);
        t.Sim.SetWorkspace(shifted with { Top = -480, Height = 480 });
        t.Expect(t.State.Pose.Rest == pose.Rest, "未改变位置的工作区调整打断了休息");
        t.Sim.SetWorkspace(shifted with { Height = 560 });
        t.Expect(!t.State.Grounded && Clear(t.State) && t.State.Pose.PropExit == null, "工作区改变后手中遗留悬空椅子");
        t.Sim.SetWorkspace(shifted);
        t.Send(Cancel);
        t.Expect(t.State.Activity == Idle && Clear(t.State), "工作区恢复后旧姿态重现");
    }
}
