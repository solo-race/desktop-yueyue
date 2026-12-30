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

// At 从会话开始计时；相同时刻按传入次序处理。接住飞行中的月月时可附带已显示帧的脚位。
public readonly record struct Input(TimeSpan At, Pointer Kind, Vector2 Position = default, Vector2? CatchFeet = null);

public enum Activity
{
    Idle, Looking, Turning, Walking, Aligning, Summoning, SittingDown, Seated, StandingUp, Departing,
    Held, Falling, Sliding, Landing,
    Furnishing, Reading, Working, Stretching, Clearing, Sleeping
}
public enum Intent { Idle, Look, Walk, Rest, Read, Work, Sleep }
public enum Reason
{
    Start, Pause, Curious, Wander, Tired, Rest, Rested, Arrived, Resume,
    Relocated, PassedTarget, WorkspaceChanged, Upset, Released,
    FreeTime, Bored, WorkHint, MovementBreak, ResumeDesk, Refreshed, Sleepy, Woken, Greeting, MakeRoom
}
public readonly record struct Plan(Intent Intent, Reason Reason, float? TargetX = null);

public enum ReleaseKind { None, Tap, Place, Toss, Cancel }
public readonly record struct Interactions(int Grabs, int Releases, int Taps, int Roughs, ReleaseKind LastRelease);

public enum Expression { Calm, Surprised, Grumpy, Happy, Proud, Drowsy }
// 粗暴互动留下的眼神，不是本次抓取的挣扎、脱力或收势。
public enum DragLook { None, Sullen, Hollow }
public enum Contact { None, Left, Right, Both }

// 只修饰当下的身体，不是另一个自主计划。Tick 是反应自己的 60 Hz 拍；
// Shake > 0 时停在警告的重音，按 Shake 采样一次主动摇头，不重播起手。
// Side 是打扰源所在侧；拖动的 Effort、Sway 和 Trail 分别为挣扎、惯性和衣摆滞后量。
public enum ReactionKind { None, Smile, Nod, Fold, LookBack, Bookmark, HandsOff, Struggle, Limp }
public readonly record struct Reaction(ReactionKind Kind, int Tick, int Side = 0, int Shake = 0,
    float Effort = 0, Vector2 Sway = default, float Trail = 0);

// 目光和轻回应与身体动作并行；只有主动致意 Greet 在单独的张望时间借用空闲的手。
public enum SocialKind { None, Approach, Watch, Acknowledge, Nod, SoftSmile, Glance, Invite, Greet }
public readonly record struct Social(SocialKind Kind, int Tick);
// Glance 在当拍步态上侧头，其余在正面站姿上取样。Amount 是相对原姿的幅度。
public enum HeadCue { None, TiltLeft, TiltRight, RaiseChin, Bow, SoftSmile, Glance }
public readonly record struct HeadGesture(HeadCue Cue, float Amount);

// Direction 为这次出行的屏幕方向；收步和转回正面时不翻转。Stride 两步一圈。
public enum TravelClip { Front, TurnOut, Lift, Stride, PlantLeft, PlantRight, TurnIn }
public readonly record struct Travel(TravelClip Clip, int Direction, float Phase);

// Frame 是动作原帧号（Align 为 0..12，Summon 为 0..32，Sit 为 1..90；
// Stretch 只用于 Unfold，落臂时取伸腰片 0..90；Wave 为 1..48，仅替换正面手臂）。
// Tick 为身体动作已走的拍数；Cue/Amount 为当前道具事件及其进度，不必逐帧接收。
public enum RestClip { None, Align, Summon, Sit, Stretch, Wave }
public enum PropCue { None, Raise, Gather, Hover, Tap, Fly, Legs, Seat, Back, Glow, Ready, Scatter }
public readonly record struct Rest(RestClip Clip, int Frame, int Tick, PropCue Cue, float Amount);
// 离椅或招呼中断后的收势只采样身体，不携带道具或动画事件。
public readonly record struct Unfold(RestClip Clip, int Frame);

// 和 Rest 同拍。Amount 是当前事件进度（Scatter 为已消散的比例）；
// Tick 只在当前 Motion 内计数。伸腰只保留动作，Item/Cue 都为 None。
public enum DeskItem { None, Book, Computer }
public enum DeskCue { None, Relay, Legs, Top, Item, Glow, Ready, Scatter }
public enum DeskMotion { None, Reach, Scan, TurnPage, Type, Review, Release, Extend, Hold, Relax, CloseBook }
public readonly record struct Desk(DeskItem Item, DeskCue Cue, float Amount, DeskMotion Motion, int Tick);
// 真正拖离时就地消散。原位置和已织成的部分固定，经过的拍数独立于身体及再次抓放。
public readonly record struct PropExit(Vector2 Feet, Rest Rest, Desk Desk, int Elapsed);
// 脱离后保留身体的起点。Lift.X 是腕下的横向惯性，Y 是脚下和两侧余量允许的悬垂程度。
public readonly record struct DeskExit(Activity Source, DeskMotion Motion, int Tick, int Elapsed,
    Reaction? Origin = null, Vector2 Lift = default);
// 拎走或松手时只供身体收势用，Elapsed 不随落地、再抓清零。
// 回望中拎走还需保留原来的脚步和停点类型，不能再按移动后的坐标判断。
public readonly record struct GripExit(Reaction Origin, int Elapsed, Travel? Walk = null, bool Arrived = false);

// 16 节尾巴的桌面投影。Heart 是最后一节接入心形凹口的点，不参与身体命中。
// 直接按值保留关节，旧帧不会引用模拟下一步要写入的缓冲区。
public readonly record struct Tail(
    Vector2 Root, Vector2 P1, Vector2 P2, Vector2 P3, Vector2 P4,
    Vector2 P5, Vector2 P6, Vector2 P7, Vector2 P8,
    Vector2 P9, Vector2 P10, Vector2 P11, Vector2 P12,
    Vector2 P13, Vector2 P14, Vector2 P15, Vector2 Heart);

// 眼神和头部朝向是屏幕空间偏移（各轴 -1..1），EyeSide 是稳定后的左、中、右（-1、0、1）。
// Blink 是闭合量，Sit 是屈身量（0..1）。
public readonly record struct Pose(Expression Expression, DragLook DragLook, bool Attentive, Vector2 Eyes, int EyeSide,
    Vector2 Head, float Blink, Tail Tail, Travel Travel, float Sit, Rest Rest, Unfold Unfold,
    Desk Desk, DeskExit? DeskExit, Reaction Reaction, GripExit? GripExit, PropExit? PropExit,
    Social Social, HeadGesture Gesture);

// 当前身体和随身桌椅占用的绝对边界。悬空时脚尖可能低于锚点，尾巴、已脱离的道具另算。
public readonly record struct Footprint(float Left, float Top, float Right, float Bottom);

// Progress 在 Stride 时为步态周期，限时动作时为完成度。Plan 是自主意图，手中及落地前暂停执行。
public readonly record struct Frame(long Step, Vector2 Feet, Vector2 Velocity, int Facing,
    Activity Activity, float Progress, bool Grounded, Contact Contact, Plan Plan,
    float Fatigue, float Displeasure, Interactions Interactions, Pose Pose, Footprint Footprint, bool Hidden);
