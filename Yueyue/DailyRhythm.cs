namespace Yueyue;

public static class DailyRhythm
{
    // 在活动边界抽一次，不在每帧反复掷骰。散步的权重代表回到自由活动，
    // 具体能不能走、往哪边走以及是否需要先休息，仍由动作层判断。
    public static (double Read, double Work, double Walk) Weights(TimeOnly time, RoutineMemory memory,
        Intent current, TimeSpan continuous)
    {
        var (sin, cos) = Habit.Phase(time);
        double hour = time.Ticks / (double)TimeSpan.TicksPerHour;
        double Weight(Intent action, Habit habit, double peakHour, double amplitude)
        {
            // 昼夜起伏是初始倾向，不是时间表。学到的时刻投影能加强或抵消它；
            // 在相隔半天的时刻也保留少量对活动本身的偏爱。
            double daily = amplitude * Math.Cos(Math.Tau * (hour - peakHour) / 24);
            double familiar = habit.Preference + .8 * (habit.Cosine * cos + habit.Sine * sin);
            double social = habit.Affinity + (action == Intent.Walk ? .5 * memory.Trust : 0);
            double inertia = 0;
            if (current == action)
            {
                // 越到后面越愿意换件事做。短暂散步比书桌上的专注更快尽兴。
                double minutes = Math.Max(0, continuous.TotalMinutes);
                inertia = action == Intent.Walk
                    ? Math.Max(-4, 2.8 - 2 * minutes)
                    : Math.Max(-5, 4 - .32 * minutes);
            }
            return Math.Exp(daily + familiar + social + inertia);
        }

        double read = Weight(Intent.Read, memory.Read, 21, .55);
        double work = Weight(Intent.Work, memory.Work, 11, .65);
        double walk = Weight(Intent.Walk, memory.Walk, 16, .4);
        double sum = read + work + walk;
        return (read / sum, work / sum, walk / sum);
    }
}
