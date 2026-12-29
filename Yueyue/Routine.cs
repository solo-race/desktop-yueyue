using static Yueyue.Activity;

namespace Yueyue;

public sealed partial class Simulation
{
    private readonly Random? routineRandom;
    private TimeOnly startTime;
    private Intent grabbedIntent;
    private long nextGentleTap;
    private Intent routine, nextFocus;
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
        startTime = localTime.Add(-Elapsed);
        ResumeAfterGap(gap);
        CheckCover();
    }

    // 计划在抬头、转身、被拎起时可能不变。练习和互动都按当时真正做的事归因。
    private Intent ActiveInterest => activity switch
    {
        Reading => Intent.Read,
        Working => Intent.Work,
        Walking when clip == TravelClip.Stride => Intent.Walk,
        _ => Intent.Idle
    };

    private void LearnStep(bool advanced)
    {
        var dt = Elapsed - TimeOf(step - 1);
        Memory = Memory.Fade(dt);
        if (!advanced) return;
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

    private int FocusLength => routineRandom is null ? SessionTicks : RoutineSnapshot.SegmentLength(plan.Intent);
    private bool DeskLook => DeskPlan && plan.Reason != Reason.MovementBreak;

    private Intent ChooseFocus()
    {
        const int deskLimit = 30 * 60 * Hz;
        if (!CanFocus) return Intent.Idle;
        var weights = DailyRhythm.Weights(startTime.Add(Elapsed), Memory,
            routineTicks == 0 ? Intent.Idle : routine, TimeOf(routineTicks));
        double work = WorkHint ? 1.5 * weights.Work : weights.Work;
        double draw = routineRandom!.NextDouble() * (weights.Read + work + weights.Walk);
        var next = draw < weights.Read ? Intent.Read : Intent.Work;
        return draw >= weights.Read + work || deskTicks + RoutineSnapshot.SegmentLength(next) > deskLimit
            ? Intent.Idle : next;
    }

    private bool TryRoutineFocus()
    {
        if (freeTicks > 0) return false;
        var focus = ChooseFocus();
        if (focus != Intent.Idle && StartSeat(focus, Reason.FreeTime))
        {
            SetFocus(focus);
            return true;
        }
        BeginFreeTime();
        return false;
    }

    private void SetFocus(Intent focus)
    {
        if (routine != focus) routineTicks = 0;
        routine = focus;
    }

    private void FinishDeskLook()
    {
        if (Attentive) return;
        nextFocus = ChooseFocus();
        if (nextFocus == plan.Intent)
        {
            nextFocus = Intent.Idle;
            Begin(plan.Intent == Intent.Read ? Reading : Working, FocusLength);
        }
        else Begin(Clearing, ScatterTicks);
    }

    private void BeginFreeTime()
    {
        SetFocus(Intent.Walk);
        nextFocus = Intent.Idle;
        deskTicks = 0;
        freeTicks = 45 * Hz;
    }
}
