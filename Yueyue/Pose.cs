using System.Numerics;
using static Yueyue.Activity;
using static Yueyue.Expression;

namespace Yueyue;

public sealed partial class Simulation
{
    private const int DrowsyTicks = 2 * Hz;
    private const float HollowThreshold = .7f;
    private const float DispleasureStep = Dt / 12;
    private DragLook dragLook;
    private Vector2 eyes, head;
    private int eyeSide;
    private (int Side, long Since) eyeCandidate;
    private Unfold unfold;
    private DeskExit? deskExit;
    private PropExit? propExit;
    private GripExit? gripExit;
    private bool CanSettleGrip => Interrupted || activity is Idle or Looking;
    private Expression Mood => Warning || displeasure > 0 || (activity == Held && drag.Rough) ? Grumpy
        : reaction.Kind == ReactionKind.Smile ? Happy
        : reaction.Kind == ReactionKind.Nod ? Proud
        : activity == Seated && age >= DrowsyTicks && !Attentive ? Drowsy : Calm;

    private void Detach()
    {
        drag.CanTap = false;
        headGesture = default;
        // 反应立即结束，只让可见的身体沿原姿收手、转正；待收步的请求还没有画面。
        if (reaction is { Kind: ReactionKind.Fold, Tick: >= 0 })
            gripExit = new(reaction, 0);
        else if (reaction is { Kind: ReactionKind.LookBack, Tick: >= 0 })
        {
            var walk = new Travel(clip, direction, Phase(paused.Activity, paused.Age, paused.Duration));
            gripExit = new(reaction, 0, walk, remainingSteps == 0);
        }
        else if (ChairPlan) UnfoldFrom(paused.Activity, paused.Age);
        CancelReaction();
    }

    // 先分离原地的家具，身体再从当前帧开始跟手舒展。飞行中的 Token 不会凭空变成椅子。
    private void UnfoldFrom(Activity action, int tick)
    {
        var rest = SampleRest(action, tick);
        unfold = new(rest.Clip, rest.Frame);
        var gesture = SampleDesk(action, tick);
        if (rest.Cue is PropCue.Legs or PropCue.Seat or PropCue.Back or PropCue.Glow or PropCue.Ready or PropCue.Scatter)
            propExit = new(feet, rest, gesture, 0);
        deskExit = gesture.Motion == DeskMotion.None ? null : new(action == Looking
            ? plan.Intent == Intent.Read ? Reading : Working : action, gesture.Motion, gesture.Tick, 0,
            reaction.Kind == ReactionKind.None || reaction.Tick < 0 ? null : reaction);
        if (deskExit != null || LeavingWithoutReach) feet = Constrain(feet); // 缩窗也可能触发离座。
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

    // 桌前比普通坐姿多一步收手。把转正中的停顿让给前半段，仍在半秒内接上挣扎。
    private static Unfold RiseFromDesk(int elapsed)
    {
        if (elapsed < 22) return new(RestClip.Sit, 4 * (22 - elapsed));
        if (elapsed < 30) return new(RestClip.Align, (AlignFrames * (30 - elapsed) + 4) / 8);
        return default;
    }

    private DeskExit? CurrentDeskExit()
    {
        if (deskExit is not { Source: Reading or Working, Elapsed: > 0 } exit) return deskExit;
        // 只在离地时让手脚悬垂。贴边、落地时渐退到原片，绝不改变实际抓点和抛速。
        float side = Math.Min(feet.X - desk.Left, desk.Left + desk.Width - feet.X) / Size;
        float height = (desk.Floor - feet.Y) / Size;
        float room = Math.Clamp(Math.Min((side - .4f) / .1f, height / .18f), 0, 1);
        return exit with { Lift = new(exit.Lift.X * room, room) };
    }

    private void TickPose()
    {
        if (propExit is { } props)
            propExit = props.Elapsed + 1 < ScatterTicks ? props with { Elapsed = props.Elapsed + 1 } : null;
        bool follow = activity == Held && (deskExit != null || LeavingWithoutReach || unfold.Clip == RestClip.Wave);
        // 点触前原路收手，点触后顺势放下。桌前 22+8 拍；普通坐姿最多 18+12 拍。
        unfold = unfold.Clip switch
        {
            _ when deskExit is { Source: Stretching } stretch => LowerArms(stretch),
            _ when deskExit is { Source: Reading or Working } seat => RiseFromDesk(seat.Elapsed + 1),
            // 从掌心的当前位置收手，最后八帧放缓，不换脚、不转身。
            RestClip.Wave when unfold.Frame > 1 => new(RestClip.Wave, unfold.Frame - (unfold.Frame > 8 ? 2 : 1)),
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
            float lag = activity == Held && LeavingSeat ? drag.Sway.X : 0;
            deskExit = unfold == default ? null : exit with
            {
                Elapsed = exit.Elapsed + 1,
                Lift = new(float.Lerp(exit.Lift.X, lag, .35f), 0)
            };
        }
        if (follow) feet = Constrain(drag.UnclampedFeet);
        if (gripExit is { } grip)
        {
            // 起势途中按原帧退回；已悬空则用 6 拍卸力、11 拍合眼收臂。只推进姿态，不占用活动。
            int ticks = grip.Origin.Kind switch
            {
                ReactionKind.Fold => 16,
                ReactionKind.LookBack => 22,
                _ => grip.Origin.Tick < EffortTicks ? grip.Origin.Tick / 2 : 6 + 11
            };
            int elapsed = grip.Elapsed + 1;
            gripExit = elapsed < ticks && CanSettleGrip ? grip with { Elapsed = elapsed } : null;
        }
        displeasure = MathF.Max(0, displeasure - DispleasureStep);
        if (displeasure == 0) dragLook = DragLook.None;
        else if (dragLook == DragLook.Hollow && displeasure <= HollowThreshold) dragLook = DragLook.Sullen;
        TickAttention();
        TickGesture();

        // 使用屏幕方向，不随角色翻面而镜像。
        var body = Body;
        bool atDesk = body.Action is Reading or Working;
        // 挥手看向屏幕前的人；focus 仍用来判断指针是否移远。收手时让真实轻点优先。
        bool greeting = Attentive ? lookKind == SocialKind.Greet : unfold.Clip == RestClip.Wave;
        Vector2 gaze = greeting ? Vector2.Zero
            // 侧头看人，回正看路。不要在走过落点后继续回盯屏幕上原来的坐标。
            : Attentive && lookKind == SocialKind.Glance ? new(direction * .45f * (1 - headGesture.Amount), 0)
            : Attentive ? Vector2.Clamp((focus - EyeOrigin) / Size, -Vector2.One, Vector2.One)
            : activity == Looking ? new(.8f * MathF.Sin(Progress * MathF.Tau), -.2f)
            : activity == Turning && clip == TravelClip.TurnOut ? new(direction * .55f, 0)
            : body.Action == Summoning ? SpellGaze(body.Tick)
            : atDesk ? DeskGaze(SampleDesk(body.Action, body.Tick))
            : body.Action is Furnishing or Clearing ? new(.4f, .55f)
            : body.Action == Stretching ? new(0, -.38f)
            : new(facing * (body.Action == Walking ? .45f : .08f), 0);
        eyes = Vector2.Lerp(eyes, gaze, .45f);
        TickEyeSide();
        // 桌前主要用眼睛扫读，头只轻轻跟随；留意指针时仍按原幅度转向。
        if (atDesk && !Attentive) gaze.X *= .5f;
        head = Vector2.Lerp(head, gaze, .12f);
        TickTail();
    }

    // 连续眼位仍先于头部移动。离中线足够远才侧视，回到内圈才放松；
    // 新方向须连续三拍，不能因同拍松手切换了注意状态，就重新解释上一拍的眼位。
    private void TickEyeSide()
    {
        // 点头和浅笑从正视起落。眼睛先回中，不在起势前短暂瞟到点按的另一侧。
        bool front = headGesture.Cue is HeadCue.Bow or HeadCue.SoftSmile ||
            Replying && step - lookBegan < 6 && lookKind is SocialKind.Nod or SocialKind.SoftSmile;
        int side = front ? 0 : eyes.X * eyeSide > .10f ? eyeSide :
            Math.Abs(eyes.X) > .14f ? Math.Sign(eyes.X) : 0;
        if (side != eyeCandidate.Side) eyeCandidate = (side, step);
        else if (step - eyeCandidate.Since >= 2) eyeSide = side;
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
            case DeskMotion.CloseBook:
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
            Looking when DeskLook => new(RestClip.Sit, SitFrames, tick, PropCue.Ready, 1),
            Seated or Furnishing or Reading or Working or Clearing => new(RestClip.Sit, SitFrames, tick, PropCue.Ready, 1),
            // 短休在站直收手时散去空椅；桌前活动等起身片放完，才在伸腰时消散。
            StandingUp when !DeskPlan && tick >= SitTicks - ScatterTicks => new(RestClip.Sit, SitFrames - frame, tick,
                PropCue.Scatter, (float)(tick - (SitTicks - ScatterTicks)) / ScatterTicks),
            StandingUp => new(RestClip.Sit, SitFrames - frame, tick, PropCue.Ready, 1),
            Stretching when tick < ScatterTicks => new(RestClip.Align, AlignFrames, tick,
                PropCue.Scatter, (float)tick / ScatterTicks),
            Stretching => new(RestClip.Align, AlignFrames, tick, PropCue.None, 0),
            Departing => new(RestClip.Align, AlignFrames - frame, tick, PropCue.None, 0),
            _ => default
        };
    }

    private float Sit => Body.Action switch
    {
        SittingDown => Body.Phase,
        Looking when DeskLook => 1,
        Seated or Furnishing or Reading or Working or Clearing => 1,
        StandingUp => 1 - Body.Phase,
        _ => 0
    };

    private Pose CurrentPose()
    {
        float blink = ReplyBlink();
        if (!Replying || lookKind is not (SocialKind.SoftSmile or SocialKind.Glance))
            blink = MathF.Max(blink, 1 - MathF.Abs(step % 229 - 170) / 5f);
        // 空瞳褪去前慢慢合眼，再从半闭眼睁开。只看剩余的不满，不从放手重新计时。
        if (dragLook == DragLook.Hollow)
            blink = MathF.Max(blink, 1 - (displeasure - HollowThreshold) / (10 * DispleasureStep));
        var (action, tick, phase) = Body;
        var rest = Inviting && lookKind == SocialKind.Greet ? Greeting() : SampleRest(action, tick);
        // 顺裙松手时原片也有一次眨眼；和自主眨眼取较深的一次，不覆盖坐稳后的困倦。
        if (rest.Clip == RestClip.Sit)
            blink = MathF.Max(blink, rest.Frame switch { 57 or 61 => .55f, >= 58 and <= 60 => 1, _ => 0 });
        // 突然被拎起时，在撤腕与舒展间短促地眨眼。不要改掉按下或真正脱离的首帧。
        var exit = CurrentDeskExit();
        if (exit is { Lift.Y: > 0 } lift)
            blink = MathF.Max(blink, lift.Lift.Y * Math.Clamp((5 - Math.Abs(lift.Elapsed - 7)) / 3f, 0, 1));
        Travel travel = action is Walking or Turning ? new(clip, direction, phase) : default;
        return new(Mood, dragLook, Attentive, eyes, eyeSide, head, Mood == Drowsy ? .55f + .45f * blink : blink,
            CurrentTail(), travel, Sit, rest, unfold, SampleDesk(action, tick), exit, CurrentReaction, gripExit, propExit,
            Attentive ? new(lookKind, (int)(step - lookBegan)) : default, headGesture);
    }
}
