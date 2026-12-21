using System.Numerics;

namespace Yueyue;

// 桌面逻辑坐标：右、下为正，位置是两脚之间的锚点，Size 为站立高度。
public readonly record struct Workspace(float Left, float Top, float Width, float Height)
{
    public float Floor => Top + Height;
    internal void Validate()
    {
        if (!(Width > 0 && Height > 0 && float.IsFinite(Left) && float.IsFinite(Top)
            && float.IsFinite(Left + Width) && float.IsFinite(Floor)))
            throw new ArgumentOutOfRangeException(nameof(Workspace));
    }
}

public enum Pointer { Move, Down, Up, Cancel, Leave }

// At 从会话开始计时；相同时刻按传入次序处理。
public readonly record struct Input(TimeSpan At, Pointer Kind, Vector2 Position = default);

public enum Activity
{
    Idle, Looking, Turning, Walking, SittingDown, Seated, StandingUp,
    Held, Falling, Sliding, Landing
}
public enum Intent { Idle, Look, Walk, Rest }
public enum Reason
{
    Start, Pause, Curious, Wander, Tired, Rest, Rested, Arrived, Resume,
    Relocated, PassedTarget, WorkspaceChanged, Upset, Released
}
public readonly record struct Plan(Intent Intent, Reason Reason, float? TargetX = null);

public enum ReleaseKind { None, Tap, Place, Toss, Cancel }
public readonly record struct Interactions(int Grabs, int Releases, int Taps, int Roughs, ReleaseKind LastRelease);

public enum Expression { Calm, Surprised, Grumpy, Happy, Proud, Drowsy }
public enum Contact { None, Left, Right, Both }

// 三次曲线使用桌面坐标；末端固定为心形，不参与身体命中。
public readonly record struct Tail(Vector2 Root, Vector2 Bend, Vector2 Curl, Vector2 Heart);

// 眼神和头部朝向是屏幕空间偏移（各轴 -1..1），眨眼为闭合量（0..1）。
public readonly record struct Pose(Expression Expression, bool Attentive, Vector2 Eyes,
    Vector2 Head, float Blink, Tail Tail);

// Progress 在步行时为步态周期，限时动作时为完成度。Plan 是自主意图，手中及落地前暂停执行。
public readonly record struct Frame(long Step, Vector2 Feet, Vector2 Velocity, int Facing,
    Activity Activity, float Progress, bool Grounded, Contact Contact, Plan Plan,
    float Fatigue, float Displeasure, Interactions Interactions, Pose Pose);
