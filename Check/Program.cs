using System.Globalization;

CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
try
{
    if (args is ["test"])
    {
        Checks.FirstLift();
        Checks.TimelineAndGestures();
        Checks.DragReactions();
        Checks.WalkReactions();
        Checks.Reactions();
        Checks.Noticing();
        Checks.GentleReplies();
        Checks.Invitations();
        Checks.BehaviorAndStability();
        Checks.DeskActivities();
        Checks.MemoryAndRhythm();
        Checks.Routines();
        Checks.RestCycles();
        Checks.Maps();
        Checks.Navigation();
        Checks.Avoidance();
        Console.WriteLine("全部检查通过。");
        return 0;
    }
    if (args is ["demo" or "routine" or "night" or "workday", "--seed", var number] && int.TryParse(number, out int seed))
    {
        if (args[0] == "routine") Demo.Routine(seed);
        else if (args[0] == "night") Demo.Night(seed);
        else if (args[0] == "workday") Demo.Workday(seed);
        else Demo.Run(seed);
        return 0;
    }
    Console.Error.WriteLine("用法：Check test | Check demo|routine|night|workday --seed 27");
    return 2;
}
catch (Exception e)
{
    Console.Error.WriteLine(e);
    return 1;
}
