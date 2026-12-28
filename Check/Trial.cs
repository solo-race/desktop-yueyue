using System.Numerics;
using Yueyue;
using static Yueyue.Activity;

// 只从公开接口发送输入；每个场景只保留当前模拟。
sealed class Trial(int seed = 27, float size = 100, Workspace? desk = null,
    TimeOnly? localTime = null, RoutineMemory memory = default)
{
    private static readonly Workspace DefaultDesk = new(0, 0, 840, 500);
    public Simulation Sim { get; } = localTime is { } time
        ? new(desk ?? DefaultDesk, size, seed, time, memory)
        : new(desk ?? DefaultDesk, size, seed);
    public Frame State => Sim.State;
    public Vector2 Hand => State.Feet + Sim.Size * new Vector2(.12f, -.68f);

    public void Expect(bool condition, string message)
    {
        if (!condition)
            throw new InvalidOperationException($"seed={seed} t={Sim.Elapsed.TotalSeconds:F4}s size={Sim.Size} {message}，实际 {State}");
    }

    public void Send(Pointer kind, Vector2 point = default) =>
        Sim.Advance(TimeSpan.Zero, [new Input(Sim.Elapsed, kind, point)]);

    public void Steps(int count, Action<Frame>? observe = null) =>
        Sim.Advance(Simulation.TimeOf(State.Step + count) - Sim.Elapsed, onStep: observe);

    public void Until(Func<Frame, bool> match, int limit, string message)
    {
        while (limit-- > 0 && !match(State)) Steps(1);
        Expect(match(State), message);
    }

    public void Ramp(Vector2 from, Vector2 to, int count)
    {
        for (int i = 1; i <= count; i++)
        {
            TimeSpan at = Simulation.TimeOf(State.Step + 1);
            Sim.Advance(at - Sim.Elapsed, [new Input(at, Pointer.Move, Vector2.Lerp(from, to, (float)i / count))]);
        }
    }
}

static partial class Checks
{
    public static void FirstLift()
    {
        var t = new Trial();
        var feet = t.State.Feet;
        var hand = t.Hand;
        t.Expect(t.State.Activity == Idle, "应从站立开始");
        t.Send(Pointer.Down, hand);
        t.Expect(t.State.Activity == Held && t.State.Feet == feet, "抓取跳变");
        var travel = new Vector2(90, -150);
        t.Ramp(hand, hand + travel, 75);
        t.Expect(t.State.Feet == feet + travel, "抓点漂移");
        t.Steps(15);
        t.Send(Pointer.Up, hand + travel);
        t.Expect(t.State.Activity == Falling && t.State.Interactions.LastRelease == ReleaseKind.Place, "缓放应下落");
        bool landed = false;
        t.Steps(60, f =>
        {
            t.Expect(f.Feet.Y <= 500, "穿地");
            landed |= f.Activity == Landing && f.Grounded;
        });
        t.Expect(landed && t.State.Activity == Idle && t.State.Grounded, "落地后应恢复站立");
        Console.WriteLine("通过：站立 → 抓取 → 拖放 → 下落 → 缓冲 → 恢复");
    }
}
