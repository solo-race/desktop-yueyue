using System.Numerics;
using static Yueyue.Activity;

namespace Yueyue;

public sealed partial class Simulation
{
    private const int DwellTicks = 21;
    private const int InvitationInterval = 12 * Minute;
    private const int GlanceLead = 6, GlanceTurn = 18, GlanceHold = 36;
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
    private bool Replying => Attentive && lookKind is SocialKind.Acknowledge or SocialKind.Nod
        or SocialKind.SoftSmile or SocialKind.Glance;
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

    // 只在本来就有空的决策点抽签。记下指针停下的位置，不设追踪目标；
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

        // 正面站定，向画面右侧举掌；左侧或空间紧时只侧头望一望。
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

    // 先看向用户，双脚不动。32 是掌心朝前的内侧端点；第二次摆幅稍小。
    // 每段首尾各六拍匀加减速，中段每拍一帧。按绝对拍采样，抽帧不重播。
    private Rest Greeting()
    {
        int tick = (int)(step - lookBegan) - 12;
        if (tick <= 0) return default;
        int t = tick, start = 0;
        foreach (int end in (ReadOnlySpan<int>)[32, 48, 34, 44, 32, 0])
        {
            int span = Math.Abs(end - start);
            int left = span + 6 - t;
            if (left >= 0)
            {
                int offset = t < 6 ? (t * t + 6) / 12 : left < 6 ? span - (left * left + 6) / 12 : t - 3;
                int frame = start + Math.Sign(end - start) * offset;
                return frame == 0 ? default : new(RestClip.Wave, frame, tick, PropCue.None, 0);
            }
            t = -left;
            start = end;
        }
        return default;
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
        // 快停下时身体本来就要转正，留一次眨眼，不抢最后半步。
        if (activity == Walking && (clip == TravelClip.Lift || clip == TravelClip.Stride && duration - age >= 12))
            kind = SocialKind.Glance;
        else if (!ChairPlan && !LoweringHand && activity is Idle or Looking && duration - age >= 52 && fatigue < .7f)
        {
            double warmth = .5 + .4 * Memory.Trust - .3 * fatigue;
            double choice = socialRandom.NextDouble();
            if (choice < .55 * warmth && duration - age >= 76) kind = SocialKind.SoftSmile;
            else if (choice < warmth + .3) kind = SocialKind.Nod;
        }
        // 真实命中点在眼睛附近。稍稍望向点按的那一侧，居中则直接望向用户。
        int ticks = kind switch
        {
            SocialKind.SoftSmile => Math.Min(102, duration - age),
            SocialKind.Nod => 52,
            // 转入到位的那一拍也是正视的第一拍。
            SocialKind.Glance => GlanceLead + 2 * GlanceTurn + GlanceHold - 1,
            _ => 28
        };
        LookAt(EyeOrigin + new Vector2(2 * (x - feet.X), -.14f * Size), kind, ticks);
        nextReply = step + 2 * Hz;
        nextLook = nextReply;
    }

    private float ReplyBlink()
    {
        if (!Replying) return 0;
        int tick = (int)(step - lookBegan);
        return lookKind switch
        {
            SocialKind.SoftSmile => Math.Clamp((5 - Math.Abs(tick - 47)) / 4f, 0, 1),
            SocialKind.Nod => Math.Clamp((8 - Math.Abs(tick - 20)) / 6f, 0, 1),
            SocialKind.Glance => Math.Clamp((4 - Math.Abs(tick - 4)) / 3f, 0, 1),
            _ => Math.Clamp((5 - Math.Abs(tick - 12)) / 4f, 0, 1)
        };
    }

    // 侧行先眨眼，再边走边转头。即使被障碍截短行程，也在收脚的 18 拍内回正。
    // 站定后点头的重音在第 20 拍；浅笑中间眨一次眼，最后才收回嘴角。
    private void TickGesture()
    {
        var action = Body.Action;
        bool walking = action == Walking;
        if (hidden || Warning || unfold != default || gripExit != null ||
            !walking && (action is not (Idle or Looking) || ChairPlan))
        {
            headGesture = default;
            return;
        }
        long t = step - lookBegan;
        if (walking && Attentive && lookKind == SocialKind.Glance)
        {
            if (clip is TravelClip.PlantLeft or TravelClip.PlantRight)
                lookUntil = Math.Min(lookUntil, step + duration - age);
            // 睁眼时起势。余程短先缩短正视，仍不够时两段缓动重叠，少转一点，不抢拍。
            static float Ease(long ticks)
            {
                float u = Math.Clamp((float)ticks / GlanceTurn, 0, 1);
                return u * u * (3 - 2 * u);
            }
            float turn = Ease(t - GlanceLead) * Ease(lookUntil - step);
            headGesture = turn > 0 ? new(HeadCue.Glance, turn) : default;
            return;
        }
        var cue = Attentive ? lookKind switch
        {
            _ when walking || duration - age <= 12 => HeadCue.None,
            SocialKind.Nod when t is >= 5 and <= 23 => HeadCue.Bow,
            SocialKind.SoftSmile when t >= 6 && lookUntil - step > 16 => HeadCue.SoftSmile,
            // 放手后指针常停在头顶。她仍会注意它，但不满时不抬头、歪头示好。
            SocialKind.Watch or SocialKind.Invite when dragLook == DragLook.None && t >= 7 &&
                Math.Min(lookUntil - step, duration - age) > (headGesture == default ? 28 : 12) =>
                Math.Abs(focus.X - feet.X) <= .2f * Size
                    ? focus.Y < EyeOrigin.Y ? HeadCue.RaiseChin : HeadCue.None
                    : focus.X < feet.X ? HeadCue.TiltLeft : HeadCue.TiltRight,
            _ => HeadCue.None
        } : HeadCue.None;
        if (cue == HeadCue.None && headGesture == default) return;
        bool rise = headGesture == default || headGesture.Cue == cue;
        var move = rise ? cue : headGesture.Cue;
        bool slow = rise || move == HeadCue.SoftSmile && Replying;
        float rate = slow ? 1f / 16 : 1f / 12;
        float amount = headGesture.Amount + (rise ? rate : -rate);
        headGesture = amount > .001f ? new(move, amount >= .999f ? 1 : amount) : default;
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
