using System.Numerics;
using static Yueyue.Activity;

namespace Yueyue;

public sealed partial class Simulation
{
    private const int DwellTicks = 21;
    private const int InvitationInterval = 12 * Minute;
    private readonly Random socialRandom;
    private Vector2 focus;
    private Vector2? stillPoint, cursor;
    private int dwell;
    private long sampledAt, lookBegan, lookUntil, nextLook, nextReply;
    private long? lastMotion;
    private long motionStart, busyUntil, nextInvitation = 4 * Minute;
    private int invitationGap = InvitationInterval;
    private Vector2 motionMark;
    private int moves;
    private SocialKind lookKind;
    private HeadGesture headGesture;
    private (Vector2 Point, TimeSpan At)? previousPoint;
    private TimeSpan inward;
    private float approach;

    private Vector2 EyeOrigin => feet - new Vector2(0, Size * (.84f - .17f * Sit));
    private bool Attentive => step < lookUntil;
    // 大范围拖选未必能定位热区。连续操作两秒后不再理会短弧，除非整秒都在靠近。
    private bool QuietPointer => step >= hotUntil && (step >= busyUntil ||
        lastMotion - motionStart < 2 * Hz || inward.TotalSeconds >= 1);
    private bool Replying => Attentive && lookKind is SocialKind.Acknowledge or SocialKind.Nod or SocialKind.EyeSmile;
    private bool Inviting => Attentive && lookKind is SocialKind.Invite or SocialKind.Greet;
    private bool LoweringHand => plan.Reason == Reason.Greeting && activity == Looking && unfold != default;
    private bool CanNotice => !hidden && !Interrupted && plan.Intent != Intent.Sleep && unfold == default &&
        gripExit is null && reaction.Kind == ReactionKind.None &&
        activity is Idle or Looking or Walking or Turning or Reading or Working or Seated;

    // 环境位置只代表宿主在本段末尾的观测，不是输入事件，不合成抓放。
    // 空值撤销环境采样，不能把刚落在身体上的真实 Move/轻点也清掉。
    public void SamplePointer(Vector2? point)
    {
        if (point is not { } p)
        {
            if (cursor.HasValue) ForgetPointer();
            return;
        }
        if (!float.IsFinite(p.X) || !float.IsFinite(p.Y)) throw new ArgumentOutOfRangeException(nameof(point));
        if (hidden || Interrupted || plan.Intent == Intent.Sleep) return;
        sampledAt = step;
        if (cursor == p) return;
        if (cursor is null) motionMark = p;
        else if (Vector2.Distance(p, motionMark) >= .12f * Size)
        {
            // 第一帧和每次重复上报只能证明指针在哪里，不能当作用户刚刚有过操作。
            moves = step - lastMotion <= Hz ? moves + 1 : 1;
            if (moves == 1) motionStart = step;
            if (moves >= 3) busyUntil = step + 6 * Hz;
            ObserveWorkArea(p);
            lastMotion = step;
            motionMark = p;
            if (Inviting && (step < busyUntil || Vector2.Distance(p, focus) > .8f * Size))
                WithdrawInvitation();
        }
        cursor = p;
        Notice(p, Elapsed);
    }

    private void Observe(Input input)
    {
        if (input.Kind == Pointer.Cancel) ForgetPointer();
        else if (input.Kind == Pointer.Leave)
        {
            if (Inviting) WithdrawInvitation();
            ResetTrend();
            // 轻触后立刻离开就不再起势；看过去后则自然做完，不把点头截在一半。
            if (!Replying) lookUntil = Math.Min(lookUntil, step + 24);
            else if (lookBegan == step) lookUntil = step;
        }
        else if (input.Kind == Pointer.Move && !Interrupted)
        {
            if (cursor.HasValue) ResetTrend();
            Notice(input.Position, input.At);
        }
    }

    private void ResetTrend()
    {
        cursor = stillPoint = null;
        lastMotion = null;
        motionMark = default;
        moves = clusteredMoves = 0;
        clusterMin = clusterMax = default;
        hotArea = default;
        hotUntil = busyUntil = 0;
        previousPoint = null;
        inward = TimeSpan.Zero;
        approach = 0;
        dwell = 0;
    }

    private void ForgetPointer()
    {
        if (Inviting) WithdrawInvitation();
        ResetTrend();
        focus = default;
        lookKind = SocialKind.None;
        lookUntil = step;
    }

    // 只在本来就有空的决策点抽签。瞥向上次停下来的位置，不设追踪目标；
    // 没有回应也不扣好感、不补发，下一次机会留到很久以后。
    private bool TryInvitation()
    {
        if (obstacles.Length != 0 || step < nextInvitation || step < busyUntil || step - sampledAt >= 12 ||
            cursor is not { } p || lastMotion is not long moved ||
            step - moved is < 2 * Hz or > 20 * Hz || !CanNotice || Attentive || ChairPlan ||
            fatigue >= .65f || displeasure > 0 || Vector2.Distance(p, EyeOrigin) > 4.5f * Size) return false;
        nextInvitation = step + Minute;
        double interest = .2 + .14 * Memory.Trust + .05 * Memory.Walk.Affinity;
        if (socialRandom.NextDouble() >= interest * (1 - fatigue)) return false;

        // 拿空闲的手朝右前方举指致意；左侧或空间紧时只侧头望一望。
        bool raise = p.X > feet.X + Size * .3f && desk.Left + desk.Width - feet.X >= Size * SeatRight;
        plan = new(Intent.Look, Reason.Greeting);
        Begin(Looking, 3 * Hz);
        LookAt(p, raise ? SocialKind.Greet : SocialKind.Invite, duration);
        // 连续无人应答就把间隔从 12 分钟放宽到 24、48 分钟。只影响本次会话，
        // 不修改信任、心情或下一次轻点的回应。
        nextInvitation = step + invitationGap;
        invitationGap = Math.Min(2 * invitationGap, 4 * InvitationInterval);
        return true;
    }

    // 只借用换脚、举指和自然收手的身体片，指尖往复一次。永远不出道具事件。
    private Rest Greeting()
    {
        int tick = (int)(step - lookBegan) - 12;
        if (tick < 0 || tick >= 2 * AlignTicks + 84) return default;
        if (tick < AlignTicks || tick >= AlignTicks + 84)
        {
            int t = tick < AlignTicks ? tick : 2 * AlignTicks + 84 - tick;
            return new(RestClip.Align, t * RestFps / Hz, tick, PropCue.None, 0);
        }
        int f = (tick - AlignTicks) / 2;
        int frame = f < 19 ? f : f < 24 ? 38 - f : f - 10;
        return new(RestClip.Summon, frame, tick, PropCue.None, 0);
    }

    private void WithdrawInvitation()
    {
        if (lookKind == SocialKind.Greet)
        {
            var rest = Greeting();
            if (rest != default) unfold = new(rest.Clip, rest.Frame);
        }
        lookUntil = step;
    }

    private void Notice(Vector2 point, TimeSpan at)
    {
        if (stillPoint is not { } p || Vector2.Distance(p, point) >= Size * .07f)
        {
            stillPoint = point;
            dwell = 0;
            if (lookKind == SocialKind.Watch) lookUntil = Math.Min(lookUntil, step + 24);
        }

        // 合并极密的小位移。两个距离都用这次的眼位，散步时走向静止指针不算对方靠近。
        if (previousPoint is { } last)
        {
            var interval = at - last.At;
            if (interval.TotalMilliseconds < 35) return;
            float travel = Vector2.Distance(last.Point, point) / Size;
            float range = Vector2.Distance(point, EyeOrigin) / Size;
            float gain = Vector2.Distance(last.Point, EyeOrigin) / Size - range;
            if (interval.TotalMilliseconds <= 150 && travel > 0 && travel <= 3.2 * interval.TotalSeconds &&
                gain > .6f * travel)
            {
                inward += interval;
                approach += gain;
                if (Attentive && lookKind == SocialKind.Approach)
                {
                    focus = point;
                    lookUntil = Math.Min(lookBegan + 90, step + 48);
                }
                // 一小块区域里往返操作也会有连续向内的短弧，等净靠近接近半个身高。
                if (inward.TotalSeconds >= .2 && approach >= .42f && range <= 2.2f &&
                    step >= nextLook && QuietPointer && CanNotice)
                    LookAt(point, SocialKind.Approach, 48);
            }
            else
            {
                inward = TimeSpan.Zero;
                approach = 0;
            }
        }
        previousPoint = (point, at);
    }

    private void LookAt(Vector2 point, SocialKind kind, int ticks)
    {
        focus = point;
        lookKind = kind;
        lookBegan = step;
        lookUntil = step + ticks;
        nextLook = step + (cursor.HasValue ? 8 : kind == SocialKind.Approach ? 3 : 1) * Hz;
    }

    // 轻点已由松手和连点计数确认。只向来处应一声，不替换手里的书、键盘或脚步。
    private void Acknowledge(float x)
    {
        if ((!CanNotice && !LoweringHand) || displeasure > 0 || step < nextReply) return;
        invitationGap = InvitationInterval;
        nextInvitation = Math.Min(nextInvitation, step + InvitationInterval);
        var kind = SocialKind.Acknowledge;
        if (!ChairPlan && !LoweringHand && activity is Idle or Looking && duration - age >= 52 && fatigue < .7f)
        {
            double warmth = .5 + .4 * Memory.Trust - .3 * fatigue;
            double choice = socialRandom.NextDouble();
            if (choice < .55 * warmth) kind = SocialKind.EyeSmile;
            else if (choice < warmth + .3) kind = SocialKind.Nod;
        }
        // 真实命中点在眼睛附近。稍稍望向点按的那一侧，居中则直接望向用户。
        LookAt(EyeOrigin + new Vector2(2 * (x - feet.X), -.14f * Size), kind,
            kind == SocialKind.Acknowledge ? 28 : 52);
        nextReply = step + 2 * Hz;
        nextLook = nextReply;
    }

    private float ReplyBlink()
    {
        if (!Replying) return 0;
        int tick = (int)(step - lookBegan);
        return lookKind switch
        {
            SocialKind.EyeSmile => Math.Clamp((16 - Math.Abs(tick - 25)) / 7f, 0, 1),
            SocialKind.Nod => Math.Clamp((8 - Math.Abs(tick - 20)) / 6f, 0, 1),
            _ => Math.Clamp((5 - Math.Abs(tick - 12)) / 4f, 0, 1)
        };
    }

    // 眼睛先动。只在正面站定后才跟头，转身前先收回；按下的首拍保留原姿。
    // 点头的重音在第 20 拍，笑意只在合眼后浮现，回到平视以前不再起另一势。
    private void TickGesture()
    {
        if (hidden || Body.Action is not (Idle or Looking) || ChairPlan || Warning ||
            unfold != default || gripExit != null)
        {
            headGesture = default;
            return;
        }
        long t = step - lookBegan;
        var cue = Attentive && duration - age > 12 ? lookKind switch
        {
            SocialKind.Nod when t is >= 5 and <= 23 => HeadCue.Bow,
            SocialKind.EyeSmile when t is >= 16 and <= 27 => HeadCue.EyeSmile,
            SocialKind.Watch or SocialKind.Invite when t >= 7 &&
                Math.Min(lookUntil - step, duration - age) > (headGesture == default ? 28 : 12) =>
                Math.Abs(focus.X - feet.X) <= .2f * Size
                    ? focus.Y < EyeOrigin.Y ? HeadCue.RaiseChin : HeadCue.None
                    : focus.X < feet.X ? HeadCue.TiltLeft : HeadCue.TiltRight,
            _ => HeadCue.None
        } : HeadCue.None;
        if (cue == HeadCue.None && headGesture == default) return;
        bool rise = headGesture == default || headGesture.Cue == cue;
        var move = rise ? cue : headGesture.Cue;
        float rate = 1f / (move == HeadCue.EyeSmile ? 8 : rise ? 16 : 12);
        float amount = headGesture.Amount + (rise ? rate : -rate);
        headGesture = amount > .001f ? new(move, Math.Min(1, amount)) : default;
    }

    private void TickAttention()
    {
        // 不能拿读图或管道堵塞前的单点推断停留。真实事件则等到 Leave 为止。
        if (cursor.HasValue && step - sampledAt >= 12) ForgetPointer();
        if (stillPoint is not { } p || dwell >= DwellTicks || ++dwell != DwellTicks) return;
        bool settled = lookKind == SocialKind.Approach && Attentive && Vector2.Distance(p, focus) < .4f * Size;
        if (QuietPointer && (settled || step >= nextLook) && CanNotice && Vector2.Distance(p, EyeOrigin) <= 2.4f * Size)
            LookAt(p, SocialKind.Watch, 2 * Hz);
    }
}
