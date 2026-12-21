using System.Numerics;

namespace Yueyue;

// 桌面逻辑坐标：右、下为正，角色位置是两脚之间的地面锚点。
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

public enum Activity { Idle, Held, Falling, Landing }

public readonly record struct Frame(long Step, Vector2 Feet, Vector2 Velocity,
    Activity Activity, float Progress, bool Grounded, int Releases);
