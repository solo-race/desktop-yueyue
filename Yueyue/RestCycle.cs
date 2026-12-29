using static Yueyue.Activity;

namespace Yueyue;

public sealed partial class Simulation
{
    private const int Minute = Hz * 60;
    private const int MinAwake = 20 * Minute;
    private double sleepPressure, exertion;
    private int awakeTicks, sleepTicks;
    private bool IsSleeping => activity == Seated && plan.Intent == Intent.Sleep;

    // 持续清醒积累睡意，短时负荷另记。坐着歇脚能恢复腿脚，不能替代睡眠。
    private bool TickRest()
    {
        if (IsSleeping)
        {
            Recover(1.0 / Hz);
            if (age >= duration) FinishSleep(Reason.Rested);
            return true;
        }

        if (plan.Intent == Intent.Sleep) return false;

        double load = ActiveInterest switch
        {
            Intent.Walk => 1, Intent.Work => .75, Intent.Read => .45, _ => 0
        };
        exertion += (load - exertion) / (12 * Minute);
        sleepPressure = Math.Min(1, sleepPressure + (.04 + .018 * load) / (60 * Minute));
        if (awakeTicks < MinAwake) awakeTicks++;
        return false;
    }

    private bool TrySleep()
    {
        if (awakeTicks < MinAwake || Attentive || displeasure > 0) return false;

        // 用连续的昼夜倾向降低入睡门槛。只在一段活动结束时入睡，不截断步态或翻页。
        double hour = startTime.Add(Elapsed).Ticks / (double)TimeSpan.TicksPerHour;
        double night = Math.Clamp((Math.Cos(Math.Tau * (hour - 2) / 24) - .15) / .72, 0, 1);
        double need = sleepPressure + .08 * exertion + .10 * fatigue;
        if (need < .98 - .94 * night) return false;

        // 白天小憩，夜里倾向睡到天亮。睡多久只在入睡时决定一次。
        double minutes = night < .1 ? 15 + 18 * need
            : 60 * Math.Clamp(7 - Math.IEEERemainder(hour, 24) + .8 * need, 2, 8.5);
        sleepTicks = (int)Math.Round(minutes * Minute);
        if (!StartSeat(Intent.Sleep, Reason.Sleepy))
        {
            sleepTicks = 0;
            return false;
        }
        awakeTicks = routineTicks = deskTicks = freeTicks = 0;
        routine = Intent.Idle;
        ForgetPointer();
        return true;
    }

    // 入睡计划已占用睡眠存档，但新遮挡可能截断就寝的路或召椅。
    // 换地方不算醒来；真正被叫醒时 Wake 另行重置清醒时间。
    private void CancelBedtime()
    {
        if (plan.Intent != Intent.Sleep) return;
        awakeTicks = MinAwake;
        sleepTicks = 0;
    }

    // 在线逐拍和离线一次结算共用恢复率，不把睡眠记入阅读、工作或散步。
    private void Recover(double seconds)
    {
        sleepPressure *= Math.Pow(.5, seconds / 5400);
        exertion *= Math.Pow(.5, seconds / 600);
        fatigue = MathF.Max(0, fatigue - (float)(seconds / 1200));
    }

    public bool Wake()
    {
        if (plan.Intent != Intent.Sleep) return false;
        if (IsSleeping || activity == SittingDown) FinishSleep(Reason.Woken);
        else
        {
            UnfoldFrom(activity, age);
            Stand(Reason.Woken);
            awakeTicks = 0;
            freeTicks = 45 * Hz;
        }
        return true;
    }

    private void FinishSleep(Reason reason)
    {
        float sit = Sit;
        sleepRemainder = 0;
        awakeTicks = sleepTicks = 0;
        freeTicks = 45 * Hz;
        plan = new(Intent.Rest, reason);
        Begin(StandingUp, SitTicks);
        age = (int)MathF.Round((1 - sit) * duration);
    }
}
