using System.Numerics;
using Yueyue;

static partial class Checks
{
    public static void Maps()
    {
        static void Check(bool pass, string message)
        {
            if (!pass) throw new InvalidOperationException(message);
        }

        static void Reject(Action invalid)
        {
            try { invalid(); }
            catch (ArgumentException) { return; }
            throw new InvalidOperationException("未拒绝无效地图或坐标");
        }

        Workspace bounds = new(0, 0, 1100, 700);
        Workspace[] blocks = [new(260, 0, 60, 400), new(520, 300, 60, 400), new(780, 0, 60, 400)];
        Vector2 start = new(100, 300), end = new(1000, 300), spot = new(950, 300);
        Vector2[] spots = [start, new(290, 300), spot, spot];
        var maze = new ActivityMap(bounds, 100, [bounds], blocks, spots);
        blocks[0] = bounds;
        spots[2] = default;
        Check(maze.Bounds == bounds && maze.Size == 100 && maze.Spots.SequenceEqual([start, spot]),
            "地图须复制输入，排除障碍内及重复的落脚点");
        Check(maze.IsSafe(new(24, 100)) && !maze.IsSafe(new(23, 100)) && !maze.IsSafe(new(24, 99))
            && maze.IsSafe(new(280, 500)) && !maze.IsSafe(new(280, 499))
            && maze.Nearest(new(280, 180)) == new Vector2(236, 180), "身体余量或贴边判定错误");

        // 交错的三堵墙，必须先向下、再向上、再向下。只检查路径端点会漏掉穿墙。
        var path = maze.Route(start, end);
        Check(path.Length >= 7 && path[^1] == end && path.SequenceEqual(maze.Route(start, end)),
            "多次绕行未到达终点或路径不确定");
        var previous = start;
        foreach (var point in path)
        {
            Check(previous != point, "不应将起点或重复点作为下一步");
            for (int i = 1; i <= 1024; i++)
                Check(maze.IsSafe(previous + (point - previous) * (i / 1024f)), "绕行过程中穿越障碍");
            previous = point;
        }
        Check(maze.Route(start, start).Length == 0 && maze.Wander(start, start)[^1] == spot,
            "主动散步应优先选择可达且有一段距离的落脚点");
        Check(maze.Route(start, new(80, 300)).SequenceEqual([new Vector2(80, 300)]), "畅通时无需绕行");

        Workspace desktop = new(-700, -100, 1800, 800);
        Workspace[] areas = [new(-900, -100, 700, 350), new(-300, 80, 600, 500), new(500, 40, 300, 400)];
        Vector2 left = new(-500, 100), middle = new(150, 575), island = new(700, 300);
        var map = new ActivityMap(desktop, 100, areas, [], [island]);
        Check(map.Nearest(new(-800, -80)) == new Vector2(-676, 0) && map.Nearest(island) == island,
            "重新放置应受工作区限制，但可以到达孤岛");
        var bend = map.Route(left, middle);
        Check(bend.Length == 2 && bend[^1] == middle && bend[0] == new Vector2(-276, 250),
            "相连区域的拐角不能斜切");
        Check(map.Route(left, island)[^1] == new Vector2(276, 300)
            && map.Wander(left, middle).SequenceEqual(bend), "不可达的区域和落脚点不能吸走目标");

        ActivityMap Slit(float gap) => new(bounds, 100, [bounds],
            [new(400, 0, 100, 200), new(400, 200 + gap, 100, 500 - gap)], []);
        Check(Slit(100).Route(start, end).SequenceEqual([end]), "恰好容身的通道应可通过");
        Check(Slit(99).Route(start, end).SequenceEqual([new Vector2(376, 300)]), "通道比身体窄时必须停下");

        Reject(() => new ActivityMap(bounds, 100, [], [], []));
        Reject(() => new ActivityMap(bounds, 100, [bounds], [bounds], []));
        Reject(() => new ActivityMap(bounds, float.NaN, [bounds], [], []));
        Reject(() => new ActivityMap(bounds, 100, [bounds], [], [new(0, float.PositiveInfinity)]));
        Reject(() => map.Route(new(400, 300), island));
        Reject(() => map.Nearest(new(float.NaN, 0)));
        Console.WriteLine("通过：活动区域连通、身体余量、障碍绕行与可达落脚点");
    }
}
