using System.Numerics;
using Yueyue;
using static Yueyue.Activity;
using static Yueyue.Expression;
using static Yueyue.ReactionKind;

static partial class Checks
{
    public static void Reactions()
    {
        TapPressure();
        Passages();
        LastReview();
        InterruptedSession(Reading);
        InterruptedSession(Working);
        Console.WriteLine("通过：轻点间隔、两侧抱胸与一次升级，稀疏微笑、末次核对得意，停页、松键、再抓和半小时有效时长");
    }

    private static void Press(Trial t, int side = 1)
    {
        var hand = t.State.Feet + new Vector2(side * .12f, -.68f) * t.Sim.Size;
        t.Send(Pointer.Down, hand);
        t.Send(Pointer.Up, hand);
        t.Expect(t.State.Interactions.LastRelease == ReleaseKind.Tap, "未识别轻点");
    }

    private static void TapPressure()
    {
        var low = new Trial();
        for (int i = 0; i < 8; i++)
        {
            Press(low);
            low.Send(Pointer.Leave);
            low.Steps(Simulation.Hz + 1, f => low.Expect(f.Displeasure == 0 && f.Pose.Reaction == default &&
                f.Pose.Expression is not (Happy or Proud or Surprised or Grumpy), "稀疏点击累计了情绪"));
        }
        foreach (int side in new[] { -1, 1 })
        {
            var t = new Trial();
            Press(t);
            t.Steps(10);
            Press(t);
            float mild = t.State.Displeasure;
            t.Expect(mild > 0 && t.State.Pose.Reaction == default, "第二次点按未积累，或提前抱胸");
            t.Steps(10);
            Press(t, side);
            var start = t.State;
            t.Expect(start.Displeasure > mild && start.Pose.Reaction == new Reaction(Fold, 0, side), "第三次点按没有按来源选侧");
            bool again = side < 0;
            int length = 206 + (again ? 180 : 0);
            for (int i = 1; i < length; i++)
            {
                t.Steps(1);
                if (again && i % 14 == 0) Press(t, -side);
                int extra = again ? Math.Clamp(i - 100, 0, 180) : 0;
                t.Expect(t.State.Progress == start.Progress && t.State.Pose.Expression == Grumpy &&
                    t.State.Pose.Reaction == new Reaction(Fold, i - extra, side, i <= 280 ? extra : 0),
                    "反复点按改了方向、重播警告或没有在抱胸后只摇一次头");
            }
            t.Steps(1);
            t.Expect(t.State.Pose.Reaction == default && t.State.Progress > start.Progress, "抱胸结束没有恢复原活动");
        }
    }

    private static Trial AtDesk(Activity action, int seed = 27)
    {
        var t = DeskTrial(seed, hint: action == Working);
        t.Until(f => f.Activity is Reading or Working, 180 * Simulation.Hz, "未选中桌前活动");
        t.Expect(t.State.Activity == action && t.State.Pose.Rest.Tick == 0, "未进入指定桌前活动");
        return t;
    }

    private static void Passages()
    {
        var t = AtDesk(Reading);
        int age = 0, last = 0, smiles = 0, length = 0;
        float ordinary = 0, lively = 0;
        var heart = t.State.Pose.Tail.Heart;
        t.Steps(107999, f =>
        {
            var p = f.Pose;
            t.Expect(f.Activity == Reading && p.Rest.Tick == ++age, "阅读情绪暂停了活动");
            float path = Vector2.Distance(heart, p.Tail.Heart);
            heart = p.Tail.Heart;
            if (p.Expression == Happy)
            {
                lively += path;
                if (length == 0)
                {
                    t.Expect(age - last >= 3 * 60 * Simulation.Hz, "相邻两次微笑太密");
                    last = age;
                    smiles++;
                }
                t.Expect(p.Reaction == new Reaction(Smile, length) &&
                    p.Desk is { Motion: DeskMotion.Scan, Tick: > 310 } && (p.Desk.Tick - 180) % 130 == 12 + length,
                    "微笑没有落在同一行的正文扫读中");
                length++;
            }
            else
            {
                ordinary += path;
                t.Expect(p.Expression == Calm && p.Reaction == default && length is 0 or 96, "没有自然读完微笑或恢复中性脸");
                length = 0;
            }
        });
        t.Expect(smiles is > 0 and < 10 && length == 0 && lively / (96 * smiles) > ordinary / (age - 96 * smiles),
            "没有稀疏微笑，或微笑时尾尖没有更轻快");
    }

    private static void LastReview()
    {
        int proud = 0;
        foreach (int seed in new[] { 27, 16 })
        {
            var t = AtDesk(Working, seed);
            t.Steps(107855, f => t.Expect(f.Pose.Expression == Calm && f.Pose.Reaction == default,
                "普通打字或中途检查也触发了得意"));
            t.Steps(1);
            bool nod = t.State.Pose.Expression == Proud;
            float before = TailX(t.State);
            if (nod) proud++;
            for (int i = 0; i < 84; i++)
            {
                var p = t.State.Pose;
                t.Expect(p.Desk.Motion == DeskMotion.Review && p.Desk.Tick == i &&
                    p.Expression == (nod ? Proud : Calm) && p.Reaction == (nod ? new Reaction(Nod, i) : default),
                    "末次核对的得意时机或时长不符");
                if (nod && i == 60)
                    t.Expect(p.Eyes.X > .45f && p.Eyes.Y < .15f && p.Tail.Heart.Y < p.Tail.Root.Y,
                        "确认成果时没有看着屏幕抬尾");
                t.Steps(1);
            }
            if (nod) t.Expect(before * TailX(t.State) < 0, "得意时没有扬尾换侧");
            t.Expect(t.State.Pose.Desk is { Motion: DeskMotion.Release, Tick: 0 } &&
                t.State.Pose.Expression == Calm && t.State.Pose.Reaction == default, "点头没有接回收手");
            t.Steps(60);
            t.Expect(t.State.Activity == Clearing && t.State.Pose.Sit == 1, "核对改变了半小时工作时长或提前起身");
        }
        if (proud != 1) throw new InvalidOperationException("固定种子未覆盖得意和普通结束两种结果");
    }

    private static void InterruptedSession(Activity activity)
    {
        var t = AtDesk(activity);
        var start = t.State;
        int paused = 0;
        void Interrupt(int at, int stop, DeskMotion motion, int tick, bool again = false)
        {
            t.Steps(at - 16 - t.State.Pose.Rest.Tick);
            Press(t); t.Steps(8);
            Press(t); t.Steps(8);
            Press(t, -1);
            var requested = t.State.Step;
            t.Until(f => f.Pose.Reaction.Kind != None, 46, "没有顺着原动作停下");
            var still = t.State;
            var kind = activity == Reading ? Bookmark : HandsOff;
            t.Expect(still.Pose.Rest.Tick == stop && still.Pose.Desk.Motion == motion && still.Pose.Desk.Tick == tick &&
                still.Pose.Reaction == new Reaction(kind, 0, -1), "手指、页角或按键停在了错误的时机");
            int shakes = 0;
            for (int i = 0; i < (activity == Reading ? 124 : 188) + (again ? 180 : 0); i++)
            {
                if (again && i is 14 or 28) Press(t);
                var f = t.State;
                if (f.Pose.Reaction.Shake > 0)
                    t.Expect(f.Pose.Reaction.Shake == ++shakes, "摇头跳拍或重播");
                t.Expect(f.Plan == start.Plan && f.Pose.Rest == still.Pose.Rest && f.Pose.Desk == still.Pose.Desk &&
                    f.Pose.Reaction.Kind == kind && f.Pose.Reaction.Tick == i - shakes && !f.Pose.Attentive,
                    "抬眼时手、道具或原活动仍在推进");
                t.Steps(1);
            }
            t.Expect(shakes == (again ? 180 : 0) && t.State.Pose.Reaction == default &&
                t.State.Pose.Rest.Tick == stop + 1 && t.State.Pose.Desk == (still.Pose.Desk with { Tick = tick + 1 }) &&
                t.State.Pose.Tail != still.Pose.Tail, "没有从原拍恢复，或尾巴也被冻结");
            paused += (int)(t.State.Step - requested) - (stop + 1 - at);
            for (int i = 0; i < 18; i++)
            {
                Press(t);
                t.Steps(10, f => t.Expect(f.Pose.Reaction == default, "冷却期间又重播反应"));
            }
            t.Expect(t.State.Pose.Rest.Tick == stop + 181, "冷却时的连点拖住了桌前活动");
        }
        if (activity == Reading)
        {
            Interrupt(172, 172, DeskMotion.Scan, 112);
            Interrupt(1832, 1844, DeskMotion.TurnPage, 44, again: true);
            Interrupt(3727, 3744, DeskMotion.TurnPage, 84);
        }
        else
        {
            Interrupt(71, 84, DeskMotion.Type, 24);
            Interrupt(516, 528, DeskMotion.Type, 96, again: true);
            Interrupt(1106, 1130, DeskMotion.Review, 38);
            Interrupt(1524, 1548, DeskMotion.Type, 0);
        }
        t.Steps(108000 - t.State.Pose.Rest.Tick);
        t.Expect(t.State.Activity == Clearing && t.State.Step - start.Step == 108000 + paused, "打扰重置了半小时计时");
        t.Steps(LeaveAt - 108000 + 30);
        t.Expect(t.State.Plan.Reason == Reason.MovementBreak && t.State.Pose.Travel.Clip == TravelClip.TurnOut,
            "没有撤物、伸腰并走动休息");
        t.Until(f => f.Activity == Looking, 430, "打扰后走动休息未到终点");
        t.Until(f => f.Plan.Reason != Reason.MovementBreak, 360, "打扰后没有结束走动休息");
        t.Expect(t.State.Plan.Reason == Reason.ResumeDesk && t.State.Plan.Intent == start.Plan.Intent,
            "早先的打扰影响了半小时后的续做");
        t.Until(f => f.Activity == activity, 630, "走完没有重新坐下继续");
        t.Expect(t.State.Pose.Rest.Tick == 0, "续做没有重新开始计时");
        if (activity == Reading)
        {
            t.Steps(107820 + 32);
            Press(t); Press(t); Press(t);
            t.Until(f => f.Pose.Reaction.Kind == Bookmark, 13, "合书时未等手停在书脊");
            var cover = t.State.Pose.Desk;
            t.Expect(cover is { Motion: DeskMotion.CloseBook, Tick: 44 }, "合书中断未停在原夹页点");
            t.Steps(123, f => t.Expect(f.Pose.Desk == cover, "夹页时仍在合书"));
            t.Steps(120 - 44);
            t.Expect(t.State.Pose.Desk is { Motion: DeskMotion.Release, Tick: 0 }, "合书后未接回收手");
        }

        // 再抓发生在反应中；按住不丢相位，真拎走才取消。
        t = AtDesk(activity);
        t.Steps(96);
        Press(t); Press(t); Press(t);
        t.Until(f => f.Pose.Reaction.Tick == 36, 70, "未到回望中段");
        var held = t.State.Pose;
        t.Send(Pointer.Down, t.Hand);
        t.Steps(8, f => t.Expect(f.Activity == Held && f.Pose.Reaction == held.Reaction &&
            f.Pose.Desk == held.Desk, "按住时仍在播反应"));
        t.Send(Pointer.Move, t.Hand - Vector2.UnitY * 80);
        t.Expect(t.State.Activity == Held && t.State.Pose.Reaction == default &&
            t.State.Pose.DeskExit == new DeskExit(activity, held.Desk.Motion, held.Desk.Tick, 0, held.Reaction),
            "已拎离桌面却没有切换到退手");
        t.Send(Pointer.Cancel);
        t.Expect(t.State.Activity == Falling, "回望阻止了松手");
        var detached = t.State.Step;
        t.Steps(60, f => t.Expect(f.Pose.Reaction == default && f.Pose.Desk == default &&
            (f.Step < detached + 30 ? f.Pose.DeskExit?.Origin == held.Reaction : f.Pose.DeskExit == null),
            "退手起点变化或落地后恢复了已取消的反应"));
    }
}
