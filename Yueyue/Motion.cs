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
        public float Travel, FastTravel;
        public bool CanTap, Lifted, Rough;
    }

    private Drag drag;

    private void HandleDrag(Input input)
    {
        if (input.Kind == Pointer.Down && activity != Held && HitTest(input.Position))
        {
            drag = new Drag
            {
                Origin = feet, Start = input.At, SampleTime = input.At, Sample = feet, UnclampedFeet = feet,
                Grip = input.Position - feet, CanTap = OnFloor && !Interrupted,
                Lifted = map is null && desk.Floor - feet.Y > .07f * Size
            };
            if (!Interrupted) PauseGoal();
            velocity = default;
            interactions = interactions with { Grabs = interactions.Grabs + 1, LastRelease = ReleaseKind.None };
            Begin(Held);
        }
        if (activity != Held) return;
        if (input.Kind is Pointer.Move or Pointer.Up) FollowHand(input);
        if (input.Kind is Pointer.Up or Pointer.Cancel) Release(input);
    }

    private float LiftDistance => map is null ? desk.Floor - feet.Y : Vector2.Distance(drag.Origin, feet);

    private void FollowHand(Input input)
    {
        Vector2 next = input.Position - drag.Grip;
        drag.UnclampedFeet = next;
        feet = Constrain(next);
        if (!drag.Lifted && LiftDistance > .07f * Size)
        {
            drag.Lifted = true;
            ReactToLift();
        }

        // 位置始终跟手；只在手势识别时过滤小范围抖动。松手仍须计入末段停顿。
        float distance = Vector2.Distance(next, drag.Sample) / Size;
        float threshold = drag.Travel == 0 ? TapRadius : .045f;
        if (distance < threshold && input.Kind == Pointer.Move) return;
        // 贴边仍能识别拖动，但超出边界的那段不能凭空变成甩速。
        var delta = (feet - Constrain(drag.Sample)) / Size;
        float seconds = (float)(input.At - drag.SampleTime).TotalSeconds;
        drag.Sample = next;
        drag.SampleTime = input.At;
        drag.Travel += distance;
        drag.FastTravel = MathF.Max(0, drag.FastTravel + distance - 3 * seconds);
        if (drag.FastTravel > .6f) MarkRough();

        // 猛晃的路程不会抵消，但甩速只取最近的有向位移，静止后自然衰减。
        const float tau = .06f;
        float keep = MathF.Exp(-seconds / tau);
        drag.Speed = drag.Speed * keep + delta * (seconds > 0 ? (1 - keep) / seconds : 1 / tau);
    }

    private void MarkRough()
    {
        if (drag.Rough) return;
        drag.Rough = true;
        interactions = interactions with { Roughs = interactions.Roughs + 1 };
        Upset();
    }

    private void Release(Input input)
    {
        ReleaseKind kind = ReleaseKind.Place;
        drag.Lifted |= LiftDistance > .07f * Size;
        if (input.Kind == Pointer.Cancel) kind = ReleaseKind.Cancel;
        else if (drag.CanTap && !drag.Lifted && drag.Travel < TapRadius && (input.At - drag.Start).TotalSeconds < .28)
        {
            kind = ReleaseKind.Tap;
            if (map is null) feet.Y = desk.Floor;
            ReactToTap();
        }
        else if (drag.Speed.Length() > 3.3f)
        {
            kind = ReleaseKind.Toss;
            velocity = Vector2.Normalize(drag.Speed) * (Size * MathF.Min(4.5f, drag.Speed.Length() * .7f));
            MarkRough();
        }
        interactions = interactions with
        {
            Releases = interactions.Releases + 1, LastRelease = kind,
            Taps = interactions.Taps + (kind == ReleaseKind.Tap ? 1 : 0)
        };
        if (map is not null)
        {
            PlaceOnMap(kind);
            return;
        }
        StopAtEdges();
        if (!OnFloor || velocity.Y < 0) Begin(Falling);
        else TouchDown();
    }

    private void TickMotion()
    {
        if (activity == Falling)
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
        if ((feet.X <= MinX && velocity.X < 0) || (feet.X >= MaxX && velocity.X > 0)) velocity.X = 0;
        if ((OnFloor && velocity.Y > 0) || (feet.Y <= desk.Top + Size && velocity.Y < 0)) velocity.Y = 0;
    }

    private void TouchDown()
    {
        if (velocity.X != 0) Begin(Sliding);
        else if (drag.Lifted || interactions.LastRelease == ReleaseKind.Toss) Begin(Landing, LandingSteps);
        else ResumeAfterDrop();
    }
}
