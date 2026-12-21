using System.Numerics;
using Yueyue;
using static Yueyue.Activity;

if (args is not ["test"])
{
    Console.Error.WriteLine("用法：Check test");
    return 2;
}

try
{
    var sim = new Simulation(new Workspace(0, 0, 840, 500), 100);
    void Expect(bool condition, string message)
    {
        if (!condition) throw new Exception($"seed=27 t={sim.Elapsed.TotalSeconds:F3}s {message}，实际 {sim.State}");
    }
    void Send(Pointer kind, Vector2 point)
    {
        sim.Advance(TimeSpan.Zero, [new Input(sim.Elapsed, kind, point)]);
    }
    var feet = sim.State.Feet;
    var hand = feet + new Vector2(12, -68);
    Expect(sim.State.Activity == Idle, "应从站立开始");
    Send(Pointer.Down, hand);
    Expect(sim.State.Activity == Held && sim.State.Feet == feet, "抓取跳变");
    var travel = new Vector2(90, -150);
    Send(Pointer.Move, hand + travel);
    Expect(sim.State.Feet == feet + travel, "抓点漂移");
    sim.Advance(TimeSpan.FromSeconds(.25));
    Send(Pointer.Up, hand + travel);
    Expect(sim.State.Activity == Falling, "松开应下落");
    bool landed = false;
    sim.Advance(TimeSpan.FromSeconds(1), onStep: f =>
    {
        Expect(f.Feet.Y <= 500, "穿地");
        landed |= f.Activity == Landing && f.Grounded;
    });
    Expect(landed && sim.State.Activity == Idle && sim.State.Grounded, "落地后应恢复站立");
    Console.WriteLine("通过：站立 → 抓取 → 拖放 → 下落 → 缓冲 → 恢复");
    return 0;
}
catch (Exception e)
{
    Console.Error.WriteLine(e);
    return 1;
}
