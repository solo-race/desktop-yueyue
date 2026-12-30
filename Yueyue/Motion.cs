using System.Numerics;
using static Yueyue.Activity;

namespace Yueyue;

public sealed partial class Simulation
{
    private const int LandingSteps = 14;
    private const float TapRadius = .065f;

    // 只留本次抓取的统计量。距离、速度以身高为单位。
    private struct Drag
    {
        public TimeSpan Start, SampleTime;
        public Vector2 Origin, Grip, UnclampedFeet, Sample, Speed;
        public (Vector2 Oldest, Vector2 Middle, Vector2 Latest) Positions;
        public Vector2 Sway;
        public float FastTravel, Trail;
        public int RoughAt, ResistUntil, Effort;
        public bool CanTap, Moved, Lifted, Rough;
    }

    private Drag drag;

    private void HandleDrag(Input input)
    {
        if (input.Kind == Pointer.Down && activity != Held)
        {
            // 两帧之间可能已飞出原命中区。只接住画面里的身体，不把这段飞行算作手速。
            var anchor = Interrupted && map is null && input.CatchFeet is { } shown ? Constrain(shown) : feet;
            if (!HitTest(input.Position, anchor)) return;
            ForgetPointer();
            feet = anchor;
            drag = new Drag
            {
                Origin = feet, Start = input.At, SampleTime = input.At, Sample = feet, UnclampedFeet = feet,
                Positions = (feet, feet, feet),
                Grip = input.Position - feet, CanTap = OnFloor && !Interrupted,
                Lifted = map is null && desk.Floor - feet.Y > .07f * Size
            };
            if (!Interrupted) PauseGoal();
            velocity = default;
            interactions = interactions with { Grabs = interactions.Grabs + 1, LastRelease = ReleaseKind.None };
            Begin(Held);
        }
        if (activity != Held) return;
        if (input.Kind == Pointer.Move) FollowHand(input);
        else if (input.Kind is Pointer.Up or Pointer.Cancel) Release(input);
    }

    private float LiftDistance => map is null ? desk.Floor - feet.Y : Vector2.Distance(drag.Origin, feet);

    private void FollowHand(Input input)
    {
        Vector2 next = input.Position - drag.Grip;
        float distance = Vector2.Distance(next, drag.Sample) / Size;
        if (ChairPlan && drag.CanTap)
        {
            // 轻点抖动不带动桌椅。真正拖走（包括沿地面）后本次抓取不能再恢复原姿。
            if (distance < TapRadius) return;
            Detach();
        }
        drag.UnclampedFeet = next;
        feet = Constrain(next);
        drag.Lifted |= LiftDistance > .07f * Size;
        if (drag.CanTap && (drag.Lifted || distance >= TapRadius))
        {
            // 不再是按住原姿的轻点。沿地面拖动也要放弃警告和待收的步子。
            Detach();
            if (gripExit?.Walk is not null) feet = Constrain(next);
        }

        // 拖动时位置跟手，手势识别过滤小范围抖动。松手仍须计入末段停顿。
        float threshold = drag.Moved ? .045f : TapRadius;
        if (distance < threshold && input.Kind == Pointer.Move) return;
        // 贴边仍能识别拖动，但超出边界的那段不能凭空变成甩速。
        var delta = (feet - Constrain(drag.Sample)) / Size;
        float seconds = (float)(input.At - drag.SampleTime).TotalSeconds;
        drag.Sample = next;
        drag.SampleTime = input.At;
        drag.Moved = true;
        // 只计实际移动中过快的那一段；有界的近程记忆不让长途拖动积攒几分钟的挣扎。
        float travel = delta.Length();
        drag.FastTravel = Math.Clamp(drag.FastTravel * MathF.Exp(-3 * seconds) + travel - 3 * seconds, 0, .75f);
        // 已经被猛晃过的同一手更敏感，但缓拖（每秒不超过三个身高）不会重新蓄力。
        if (drag.FastTravel > (drag.Rough ? .45f : .6f))
        {
            // 第一把就可能直达角落，不能等下一次 Move。仅松手时才判定的甩动不占用额外余量。
            MarkRough(travel > 3 * seconds);
            if (input.Kind == Pointer.Move) feet = Constrain(next);
        }

        // 猛晃的路程不会抵消，但甩速只取最近的有向位移，静止后自然衰减。
        const float tau = .06f;
        float keep = MathF.Exp(-seconds / tau);
        drag.Speed = drag.Speed * keep + delta * (seconds > 0 ? (1 - keep) / seconds : 1 / tau);
    }

    private void MarkRough(bool freshMotion)
    {
        drag.ResistUntil = age + Hz / 2;
        if (!drag.Rough)
        {
            drag.Rough = true;
            drag.RoughAt = age;
            interactions = interactions with { Roughs = interactions.Roughs + 1 };
        }
        else if (!freshMotion) return;
        // 同一手再猛晃会重新惹恼她，但余下的快移量、停手或缓拖不续情绪，也不重复扣信任。
        displeasure = 1;
        if (dragLook == DragLook.None) dragLook = DragLook.Sullen;
    }

    private const int EffortTicks = 24;
    private void TickGrip()
    {
        // 取最近三拍的实际位移再限幅。24–30 Hz 上报的一次移动跨两三拍，
        // 若把它当作一拍急拖、两拍静止，饱和后摆幅会缩水。甩速仍单独按事件时间算。
        var v = (feet - drag.Positions.Oldest) / Size * (Hz / 3f);
        drag.Positions = (drag.Positions.Middle, drag.Positions.Latest, feet);
        // 以身高换算原片 925 / 650 mm/s 的惯性尺度。向右拖时脚偏左，往下拖时裙摆上扬。
        drag.Sway.X = float.Lerp(drag.Sway.X, -MathF.Tanh(v.X * 2.03f), 1 - MathF.Exp(-Dt / .108f));
        drag.Sway.Y = float.Lerp(drag.Sway.Y, MathF.Tanh(v.Y * 2.9f), 1 - MathF.Exp(-Dt / .125f));
        drag.Trail = float.Lerp(drag.Trail, drag.Sway.X, 1 - MathF.Exp(-Dt / .112f));
        if (!drag.Rough) return;
        // 离桌、转正或上次松手尚未收势时照常跟手、累计惯性，但不能提前播完挣扎起势。
        // 最后一拍转正才接上拎起首姿；松手无论在哪一拍都直接进入物理。
        if (unfold != default || gripExit != null)
        {
            drag.RoughAt = age;
            drag.ResistUntil = Math.Max(drag.ResistUntil, age + EffortTicks);
            return;
        }
        drag.Effort = Math.Clamp(drag.Effort + (age <= drag.ResistUntil ? 1 : -1), 0, EffortTicks);
        // 短促的一拽只会不悦。还在被拎着且不满很强，才在闭眼时转为空瞳；
        // 不等到脱力，也不因很久以后身体仍然脱力而重新生气。
        if (age - drag.RoughAt >= EffortTicks / 2 && displeasure > HollowThreshold)
            dragLook = DragLook.Hollow;
    }

    private Reaction DragReaction
    {
        get
        {
            float u = drag.Effort / (float)EffortTicks;
            var kind = drag.Effort == 0 && age > drag.ResistUntil ? ReactionKind.Limp : ReactionKind.Struggle;
            return new(kind, age - drag.RoughAt, Effort: u * u * (3 - 2 * u), Sway: drag.Sway, Trail: drag.Trail);
        }
    }

    private void Release(Input input)
    {
        nextInvitation = Math.Max(nextInvitation, step + 4 * Minute);
        // Up 自己也可能是猛拽或甩出。先记住此刻真正显示的身体；前两拍仍是普通站姿。
        if (drag.Rough && unfold == default && gripExit == null && age - drag.RoughAt >= 2)
            gripExit = new(DragReaction, 0);
        if (input.Kind == Pointer.Up) FollowHand(input);
        ReleaseKind kind = ReleaseKind.Place;
        drag.Lifted |= LiftDistance > .07f * Size;
        if (input.Kind == Pointer.Cancel) kind = ReleaseKind.Cancel;
        else if (drag.CanTap && !drag.Lifted && (input.At - drag.Start).TotalSeconds < .28)
        {
            kind = ReleaseKind.Tap;
            if (map is null) feet.Y = desk.Floor;
        }
        else if (drag.Speed.Length() > 3.3f)
        {
            kind = ReleaseKind.Toss;
            velocity = Vector2.Normalize(drag.Speed) * (Size * MathF.Min(4.5f, drag.Speed.Length() * .7f));
            MarkRough(freshMotion: true);
        }
        interactions = interactions with
        {
            Releases = interactions.Releases + 1, LastRelease = kind,
            Taps = interactions.Taps + (kind == ReleaseKind.Tap ? 1 : 0)
        };
        if (map is not null)
        {
            PlaceOnMap(kind);
        }
        else
        {
            StopAtEdges();
            if (!OnFloor || velocity.Y < 0)
            {
                // 极轻的手抖没有触发 Detach，但 Cancel 时脚已离地。下落当帧
                // 就切回正面，不能等下一个 TickPose 才撤掉侧行的头片。
                headGesture = default;
                Begin(Falling);
            }
            else TouchDown();
        }
        // 以恢复后的活动和相位判定打扰，不能在 Held 上抽签。松手后若已经脱离则物理优先。
        if (kind == ReleaseKind.Tap) ReactToTap(input.Position.X);
        else if (activity != paused.Activity || age != paused.Age) CancelReaction();
    }

    private void TickMotion()
    {
        if (activity == Held) TickGrip();
        else if (activity == Falling)
        {
            velocity.Y += 9 * Size * Dt;
            feet = Constrain(feet + velocity * Dt);
            StopAtEdges();
            if (OnFloor) TouchDown();
        }
        else if (activity == Sliding)
        {
            float speed = MathF.Max(0, MathF.Abs(velocity.X) - 10 * Size * Dt);
            velocity.X = MathF.CopySign(speed, velocity.X);
            feet = Constrain(feet + velocity * Dt);
            StopAtEdges();
            if (velocity.X == 0) Begin(Landing, LandingSteps);
        }
        else if (activity == Landing && age >= duration) ResumeAfterDrop();
    }

    private void StopAtEdges()
    {
        var (left, right) = MotionBounds;
        if ((feet.X <= left && velocity.X < 0) || (feet.X >= right && velocity.X > 0)) velocity.X = 0;
        if ((OnFloor && velocity.Y > 0) || (feet.Y <= MinY && velocity.Y < 0)) velocity.Y = 0;
    }

    private void TouchDown()
    {
        if (velocity.X != 0) Begin(Sliding);
        else if (drag.Lifted || interactions.LastRelease == ReleaseKind.Toss) Begin(Landing, LandingSteps);
        else
        {
            // 直接放回或工作区抬高触地，都可能不经缓冲立即接回步态。
            ResumeAfterDrop();
            if (!CanSettleGrip) gripExit = null;
        }
    }
}
