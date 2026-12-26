using static Yueyue.Activity;

namespace Yueyue;

public sealed partial class Simulation
{
    private readonly Random? routineRandom;
    private TimeOnly startTime;
    private Intent grabbedIntent;
    private long nextGentleTap;
    private Intent routine;
    private int routineTicks, deskTicks;
    private int freeTicks = 90 * Hz;

    public RoutineMemory Memory { get; private set; }

    // 不提供当地时刻的构造仍走原来的短时回放，日常抽签不占用动作和表情的随机流。
    public Simulation(Workspace workspace, float size, int seed, TimeOnly localTime, RoutineMemory memory = default)
        : this(workspace, size, seed)
    {
        if (!memory.IsValid()) throw new ArgumentException("记忆数值越界。", nameof(memory));
        Memory = memory;
        startTime = localTime;
        routineRandom = new Random(seed ^ 0x524F5554);
    }

    // gap 只传未交给 Advance 的间隔。挂起不补做动作，调整时区也不改变累计活动时长。
    public void SyncClock(TimeOnly localTime, TimeSpan gap)
    {
        if (routineRandom is null) throw new InvalidOperationException("请在构造时提供当地时刻。");
        Memory = Memory.Fade(gap);
        startTime = localTime.Add(-Elapsed);
    }

    // 计划在抬头、转身、被拎起时可能不变。练习和互动都按当时真正做的事归因。
    private Intent ActiveInterest => activity switch
    {
        Reading => Intent.Read,
        Working => Intent.Work,
        Walking when clip == TravelClip.Stride => Intent.Walk,
        _ => Intent.Idle
    };

    private void LearnStep()
    {
        var dt = Elapsed - TimeOf(step - 1);
        Memory = Memory.Fade(dt);
        var interest = ActiveInterest;
        if (interest == Intent.Idle) return;
        if (routine == interest) routineTicks++;
        Memory = Memory.Practice(interest, startTime.Add(Elapsed), dt);
    }

    private void LearnGesture(Interactions before, Intent intent)
    {
        // 只认命中的抓取和动作层已经确认的互动。猛晃在松手前就可能成立。
        if (interactions.Grabs != before.Grabs) grabbedIntent = intent;
        if (interactions.Roughs != before.Roughs)
            Memory = Memory.Feedback(grabbedIntent, rough: true);
        if (interactions.Taps != before.Taps)
        {
            // 连点不反复奖励，生气时也不把点按视为鼓励。
            if (step >= nextGentleTap && displeasure == 0)
                Memory = Memory.Feedback(grabbedIntent, rough: false);
            nextGentleTap = step + 2 * Hz;
        }
    }

    // 只接管专注段和空闲动作的决策点。返回 false 时由原来的行动层安排出行、休息等。
    private bool TickRoutine()
    {
        const int deskLimit = 30 * 60 * Hz;
        if (activity is Reading or Working)
        {
            deskTicks++;
            // 抬头看看再决定是否继续。保留意图，但这段时间不计入练习。
            if (age >= duration) Begin(Looking, 2 * Hz);
            return true;
        }

        // 轻点会恢复原计划，异地放下或被惹恼则可能放弃它。
        if (routine is Intent.Read or Intent.Work && plan.Intent != routine) BeginFreeTime();
        if (freeTicks > 0 && --freeTicks > 0) return false;
        if (activity is not (Idle or Looking) || age < duration) return false;
        // 正在抬头回应时先看完，不因一次注视就丢掉手头的事。
        if (Attentive && deskTicks > 0) return true;
        if (fatigue >= .8f || displeasure > 0 || Attentive)
        {
            if (deskTicks > 0) BeginFreeTime();
            return false;
        }

        var weights = DailyRhythm.Weights(startTime.Add(Elapsed), Memory,
            routineTicks == 0 ? Intent.Idle : routine, TimeOf(routineTicks));
        double draw = routineRandom!.NextDouble();
        var next = draw < weights.Read ? Intent.Read : Intent.Work;
        // 一段翻页或六轮打字。剩余时间不够一整段就起身，不开启几秒的专注。
        int length = next == Intent.Read ? 31 * Hz : 372 * Hz / 10;
        if (draw >= weights.Read + weights.Work || deskTicks + length > deskLimit)
        {
            BeginFreeTime();
            return false;
        }

        if (routine != next) routineTicks = 0;
        routine = next;
        plan = new(next, Reason.FreeTime);
        Begin(next == Intent.Read ? Reading : Working, length);
        return true;
    }

    private void BeginFreeTime()
    {
        if (routine != Intent.Walk) routineTicks = 0;
        routine = Intent.Walk;
        deskTicks = 0;
        freeTicks = 45 * Hz;
    }
}
