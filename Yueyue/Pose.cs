using System.Numerics;
using static Yueyue.Activity;
using static Yueyue.Expression;

namespace Yueyue;

public sealed partial class Simulation
{
    private const int DwellTicks = 21, DrowsyTicks = 2 * Hz;
    private Vector2? stillPoint;
    private Vector2 focus, eyes, head;
    private Unfold unfold;
    private DeskExit? deskExit;
    private int dwell;
    private long lookUntil, surpriseUntil, happyUntil, proudUntil, nextTap;

    private bool Attentive => step < lookUntil;
    private Expression Mood => step < surpriseUntil ? Surprised
        : displeasure > 0 ? Grumpy
        : step < happyUntil ? Happy
        : step < proudUntil ? Proud
        : activity == Seated && age >= DrowsyTicks && !Attentive ? Drowsy : Calm;

    private void ReactToTap()
    {
        if (step >= nextTap && displeasure == 0 && random.Next(2) == 0)
            happyUntil = step + 84;
        nextTap = step + 2 * Hz; // 连点期间不重新抽签，也不续时。
    }

    private void ReactToLift()
    {
        happyUntil = proudUntil = 0;
        surpriseUntil = step + 22;
    }

    private void Upset()
    {
        ReactToLift();
        displeasure = 1;
    }

    private void Celebrate()
    {
        if (displeasure == 0) proudUntil = step + 90;
    }

    private void Observe(Input input)
    {
        if (input.Kind is Pointer.Leave or Pointer.Cancel) stillPoint = null;
        else
        {
            if (stillPoint is { } p && Vector2.Distance(p, input.Position) < Size * .07f) return;
            stillPoint = input.Position;
        }
        dwell = 0;
        lookUntil = Math.Min(lookUntil, step + 24); // 指针移开，目光在原地稍作停留。
    }

    private void Detach()
    {
        drag.CanTap = false;
        UnfoldFrom(paused.Activity, paused.Age);
    }

    // 立刻收掉道具。身体从当前帧开始舒展，不让头和手瞬间跳到正面站姿。
    private void UnfoldFrom(Activity action, int tick)
    {
        var rest = SampleRest(action, tick);
        unfold = new(rest.Clip, rest.Frame);
        var gesture = SampleDesk(action, tick);
        deskExit = gesture.Motion == DeskMotion.None ? null : new(action, gesture.Motion, gesture.Tick, 0);
        if (deskExit != null) feet = Constrain(feet); // 缩窗也可能触发退手或落臂。
    }

    private static Unfold LowerArms(DeskExit exit)
    {
        // 外展途中先双脚着地落臂，余下拍数才逆放换脚。统一在这里采样，
        // 否则沿地面放手时支撑脚会比画面提前切换。第 0 拍仍取原手势。
        int elapsed = exit.Elapsed + 1;
        if (elapsed == AlignFrames) return default;
        int frame = exit.Tick / 2 + (exit.Motion == DeskMotion.Extend ? 0 : exit.Motion == DeskMotion.Hold ? 30 : 60);
        int arc = Math.Min(30, Math.Min(frame, 90 - frame));
        // 按指尖位移分段，肩肘转动最快时多留几拍，略过中间屏息。
        ReadOnlySpan<int> lower = [0, 6, 9, 12, 14, 16, 18, 20, 23, 30];
        int drop = 0;
        while (lower[drop] < arc) drop++;
        if (elapsed < drop)
        {
            int arm = lower[drop - elapsed];
            return new(RestClip.Stretch, frame < 45 ? arm : 90 - arm);
        }
        int remaining = AlignFrames - drop;
        return new(RestClip.Align, (AlignFrames * (AlignFrames - elapsed) + remaining / 2) / remaining);
    }

    private void TickPose()
    {
        // 点触前原路收手，点触后顺势放下。最多 18 拍收手或伸腿、12 拍转正。
        unfold = unfold.Clip switch
        {
            _ when deskExit is { Source: Stretching } stretch => LowerArms(stretch),
            RestClip.Summon when unfold.Frame is > 1 and < 19 => new(RestClip.Summon, unfold.Frame - 1),
            RestClip.Summon when unfold.Frame is >= 19 and < HandFrames - 1 => new(RestClip.Summon, unfold.Frame + 1),
            RestClip.Summon => new(RestClip.Align, AlignFrames),
            // 从坐稳末段直接接到 67，留两拍让第 7 帧伸向裙边的手经 4 收回到预备姿。
            RestClip.Sit when unfold.Frame > 7 => new(RestClip.Sit, Math.Clamp(unfold.Frame - 4, 7, 67)),
            RestClip.Sit when unfold.Frame > 4 => new(RestClip.Sit, 4),
            RestClip.Sit => new(RestClip.Align, AlignFrames),
            RestClip.Align when unfold.Frame > 1 => new(RestClip.Align, unfold.Frame - 1),
            _ => default
        };
        if (deskExit is { } exit)
        {
            deskExit = unfold == default ? null : exit with { Elapsed = exit.Elapsed + 1 };
            if (activity == Held) feet = Constrain(drag.UnclampedFeet);
        }
        displeasure = MathF.Max(0, displeasure - Dt / 12);
        Vector2 eyeOrigin = feet - new Vector2(0, Size * (.84f - .17f * Sit));
        // 同一停留点只触发一次。持握和落地中不计时。
        if (!Interrupted && stillPoint is { } p && dwell < DwellTicks && ++dwell == DwellTicks
            && Vector2.Distance(p, eyeOrigin) <= 2.4f * Size)
        {
            focus = p;
            lookUntil = step + 2 * Hz;
        }

        // 使用屏幕方向，不随角色翻面而镜像。
        var body = Body;
        bool atDesk = body.Action is Reading or Working;
        Vector2 gaze = Attentive
            ? Vector2.Clamp((focus - eyeOrigin) / Size, -Vector2.One, Vector2.One)
            : activity == Looking ? new(.8f * MathF.Sin(Progress * MathF.Tau), -.2f)
            : activity == Turning && clip == TravelClip.TurnOut ? new(direction * .55f, 0)
            : body.Action == Summoning ? SpellGaze(body.Tick)
            : atDesk ? DeskGaze(SampleDesk(body.Action, body.Tick))
            : body.Action is Furnishing or Clearing ? new(.4f, .55f)
            : body.Action == Stretching ? new(0, -.38f)
            : new(facing * (activity == Walking ? .45f : .08f), 0);
        eyes = Vector2.Lerp(eyes, gaze, .45f);
        // 桌前主要用眼睛扫读，头只轻轻跟随；留意指针时仍按原幅度转向。
        if (atDesk && !Attentive) gaze.X *= .5f;
        head = Vector2.Lerp(head, gaze, .12f);
        TickTail();
    }

    // 按住但尚未拎离地面时沿用按下那一刻的身体。Held 仍有自己的计时，
    // 接住下落中的月月也不会误用上一次暂停的动作。
    private (Activity Action, int Tick, float Phase) Body => activity == Held && drag.CanTap && !drag.Lifted
        ? (paused.Activity, paused.Age, Phase(paused.Activity, paused.Age, paused.Duration))
        : (activity, age, Progress);

    // 30 fps 骨骼动作，第 19、20 帧指腹接触 Token，第 32 帧收手，等椅背织完。
    // 事件保留到下一段开始；丢帧、暂停后无需重放触发器，也不消耗行为随机数。
    private static Rest Summon(int tick)
    {
        int frame = Math.Min(HandFrames, tick / 2);
        Rest At(PropCue cue, int start, int end) =>
            new(RestClip.Summon, frame, tick, cue, (float)(tick - start) / (end - start));
        return tick switch
        {
            < 14 => At(PropCue.Raise, 0, 14),
            < 28 => At(PropCue.Gather, 14, 28),
            < 38 => At(PropCue.Hover, 28, 38),
            < 44 => At(PropCue.Tap, 38, 44),
            < 64 => At(PropCue.Fly, 44, 64),
            < 76 => At(PropCue.Legs, 64, 76),
            < 84 => At(PropCue.Seat, 76, 84),
            < 98 => At(PropCue.Back, 84, 98),
            < 106 => At(PropCue.Glow, 98, 106),
            _ => new(RestClip.Summon, frame, tick, PropCue.Ready, 1)
        };
    }

    private static Vector2 SpellGaze(int tick)
    {
        var rest = Summon(tick);
        return rest.Cue switch
        {
            PropCue.Raise or PropCue.Gather or PropCue.Hover or PropCue.Tap => new(.5f, .1f),
            PropCue.Fly => new(.5f - rest.Amount, .1f + .6f * rest.Amount),
            PropCue.Legs or PropCue.Seat => new(-.5f, .7f),
            PropCue.Back => new(-.5f, .7f * (1 - rest.Amount)),
            _ => default
        };
    }

    private static Vector2 DeskGaze(Desk gesture)
    {
        int t = gesture.Tick;
        switch (gesture.Motion)
        {
            case DeskMotion.Scan:
                // 画面右边是插画。先看画，再读标题和十一行正文，行末快速换行。
                if (t < 180) return new(.26f, .45f);
                int row = (t - 180) / 130;
                int within = (t - 180) % 130;
                float across = within <= 116 ? within / 116f : row == 11 ? 1 : (130 - within) / 14f;
                return new(.21f - .46f * across, .42f + row * .012f);
            case DeskMotion.TurnPage:
                // 视线沿捏住的页角过脊再落回纸面，而非从新行开始。
                float turn = Math.Clamp((t - 24) / 52f, 0, 1);
                return new(-.25f + .51f * turn, .55f - .27f * MathF.Sin(turn * MathF.PI));
            case DeskMotion.Type:
                return new(.06f, .42f);
            case DeskMotion.Review:
                // 抬头前先看向右上方的屏幕，落手前回到键区。
                float look = Math.Clamp(Math.Min(t, 80 - t) / 16f, 0, 1);
                return new(.06f + .46f * look, .42f - .34f * look);
            default:
                float reach = (gesture.Motion == DeskMotion.Reach ? t : Hz - t) / (float)Hz;
                return new(gesture.Item == DeskItem.Book ? .26f : .06f, .45f * reach);
        }
    }

    // 按身体动作的整数拍采样，不把 Held 的进度或四舍五入的屈身量当作动画时钟。
    private Rest SampleRest(Activity action, int tick)
    {
        int frame = tick * RestFps / Hz;
        return action switch
        {
            Aligning => new(RestClip.Align, frame, tick, PropCue.None, 0),
            Summoning => Summon(tick),
            SittingDown => new(RestClip.Sit, 1 + frame, tick, PropCue.Ready, 1),
            Seated or Reading or Working => new(RestClip.Sit, SitFrames, tick, PropCue.Ready, 1),
            // 短休在站直时收椅；桌前活动要等伸腰和撤桌都结束。
            StandingUp when !DeskPlan && tick >= SitTicks - DismissTicks => new(RestClip.Sit, SitFrames - frame, tick,
                PropCue.Dismiss, (float)(tick - (SitTicks - DismissTicks)) / DismissTicks),
            StandingUp => new(RestClip.Sit, SitFrames - frame, tick, PropCue.Ready, 1),
            Clearing when tick >= ClearTicks - DismissTicks => new(RestClip.Align, AlignFrames, tick,
                PropCue.Dismiss, (float)(tick - (ClearTicks - DismissTicks)) / DismissTicks),
            Furnishing or Stretching or Clearing => new(RestClip.Align, AlignFrames, tick, PropCue.Ready, 1),
            Departing => new(RestClip.Align, AlignFrames - frame, tick, PropCue.None, 0),
            _ => default
        };
    }

    private float Sit => Body.Action switch
    {
        SittingDown => Body.Phase,
        Seated or Reading or Working => 1,
        StandingUp => 1 - Body.Phase,
        _ => 0
    };

    private Pose CurrentPose()
    {
        float blink = MathF.Max(0, 1 - MathF.Abs(step % 229 - 170) / 5f);
        var (action, tick, phase) = Body;
        var rest = SampleRest(action, tick);
        // 顺裙松手时原片也有一次眨眼；和自主眨眼取较深的一次，不覆盖坐稳后的困倦。
        if (rest.Clip == RestClip.Sit)
            blink = MathF.Max(blink, rest.Frame switch { 57 or 61 => .55f, >= 58 and <= 60 => 1, _ => 0 });
        Travel travel = action is Walking or Turning ? new(clip, direction, phase) : default;
        return new(Mood, Attentive, eyes, head, Mood == Drowsy ? .55f + .45f * blink : blink,
            CurrentTail(), travel, Sit, rest, unfold, SampleDesk(action, tick), deskExit);
    }
}
