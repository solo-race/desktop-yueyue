using System.Globalization;

CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
try
{
    if (args is ["test"])
    {
        Checks.FirstLift();
        Checks.TimelineAndGestures();
        Checks.BehaviorAndStability();
        Checks.MemoryAndRhythm();
        Checks.Routines();
        Console.WriteLine("全部检查通过。");
        return 0;
    }
    if (args is ["demo" or "routine", "--seed", var number] && int.TryParse(number, out int seed))
    {
        if (args[0] == "routine") Demo.Routine(seed);
        else Demo.Run(seed);
        return 0;
    }
    Console.Error.WriteLine("用法：Check test | Check demo --seed 27 | Check routine --seed 27");
    return 2;
}
catch (Exception e)
{
    Console.Error.WriteLine(e);
    return 1;
}
