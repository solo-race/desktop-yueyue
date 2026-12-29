using System.Numerics;

namespace Yueyue;

// 输入是矩形桌面几何；输出是脚下锚点。身体须完整落在至少一个区域内，
// 可贴区域边界和障碍边缘。先按身高收缩区域、膨胀障碍，再做点的寻路。
public sealed class ActivityMap
{
    public Workspace Bounds { get; }
    public float Size { get; }
    public IReadOnlyList<Vector2> Spots { get; }

    private readonly record struct Box(Vector2 Min, Vector2 Max)
    {
        public bool Valid => Min.X <= Max.X && Min.Y <= Max.Y;
        public bool Has(Vector2 p) => p.X >= Min.X && p.X <= Max.X && p.Y >= Min.Y && p.Y <= Max.Y;
        public Box Overlap(Box other) => new(Vector2.Max(Min, other.Min), Vector2.Min(Max, other.Max));

        // 减去开矩形，最多剩四条带。宽度恰好为零的通道仍然可以贴边通过。
        public void Subtract(Box obstacle, List<Box> result)
        {
            var (a, b) = obstacle;
            if (Min.X >= b.X || Max.X <= a.X || Min.Y >= b.Y || Max.Y <= a.Y)
            {
                result.Add(this);
                return;
            }
            if (Min.X <= a.X) result.Add(new(Min, new(a.X, Max.Y)));
            if (Max.X >= b.X) result.Add(new(new(b.X, Min.Y), Max));
            var (lo, hi) = Overlap(obstacle);
            if (Min.Y <= a.Y) result.Add(new(new(lo.X, Min.Y), new(hi.X, a.Y)));
            if (Max.Y >= b.Y) result.Add(new(new(lo.X, b.Y), new(hi.X, Max.Y)));
        }
    }

    private readonly Box[] cells;

    // 真桌面仍在底边走，不能因为多了一个菜单就切换到二维地图的拖放物理。
    // 底边被完全挡住是正常情况，和显式创建一张无效的活动地图不同。
    private ActivityMap(Workspace bounds, float size, List<Box> bands)
    {
        Bounds = bounds;
        Size = size;
        cells = bands.ToArray();
        Spots = [];
    }

    internal static ActivityMap? Floor(Workspace bounds, float size, ReadOnlySpan<Workspace> obstacles,
        float clearance)
    {
        float edge = Math.Min(.24f * size, bounds.Width / 2);
        float floor = bounds.Floor;
        List<Box> bands = [new(new(bounds.Left + edge, floor), new(bounds.Left + (bounds.Width - edge), floor))];
        foreach (var obstacle in obstacles)
        {
            if (obstacle.Top >= floor || obstacle.Floor <= floor - 1.1f * size) continue;
            Box blocked = new(new(obstacle.Left - clearance, obstacle.Top),
                new(obstacle.Left + obstacle.Width + clearance, obstacle.Floor + 1.1f * size));
            List<Box> next = [];
            foreach (var band in bands) band.Subtract(blocked, next);
            if (next.Count == 0) return null;
            bands = next;
        }
        return new(bounds, size, bands);
    }

    // 底边上同一条带就是完整的可达域，无须再建二维的拐点图。
    internal (float Left, float Right)? LaneAt(Vector2 point)
    {
        foreach (var cell in cells)
            if (cell.Has(point)) return (cell.Min.X, cell.Max.X);
        return null;
    }

    public ActivityMap(Workspace bounds, float size, IEnumerable<Workspace> areas,
        IEnumerable<Workspace> obstacles, IEnumerable<Vector2> spots)
    {
        bounds.Validate();
        if (!(float.IsFinite(size) && size > 0)) throw new ArgumentOutOfRangeException(nameof(size));
        ArgumentNullException.ThrowIfNull(areas);
        ArgumentNullException.ThrowIfNull(obstacles);
        ArgumentNullException.ThrowIfNull(spots);
        Bounds = bounds;
        Size = size;
        float margin = .24f * size;
        Box Room(Workspace area)
        {
            area.Validate();
            return new(new(area.Left + margin, area.Top + size), new(area.Left + area.Width - margin, area.Floor));
        }
        var limits = Room(bounds);
        var rooms = areas.Select(area => Room(area).Overlap(limits)).Where(r => r.Valid).ToList();
        foreach (var obstacle in obstacles)
        {
            obstacle.Validate();
            Box blocked = new(new(obstacle.Left - margin, obstacle.Top),
                new(obstacle.Left + obstacle.Width + margin, obstacle.Floor + size));
            List<Box> next = [];
            foreach (var room in rooms) room.Subtract(blocked, next);
            rooms = next;
        }
        cells = rooms.Distinct().ToArray();
        if (cells.Length == 0) throw new ArgumentException("没有能容纳身体的安全位置。", nameof(areas));
        Spots = Array.AsReadOnly(spots.Select(Finite).Where(IsSafe).Distinct().ToArray());
    }

    private static Vector2 Finite(Vector2 point) => float.IsFinite(point.X) && float.IsFinite(point.Y)
        ? point : throw new ArgumentOutOfRangeException(nameof(point));

    public bool IsSafe(Vector2 feet)
    {
        foreach (var cell in cells)
            if (cell.Has(feet)) return true;
        return false;
    }

    private static double Distance(Vector2 a, Vector2 b)
    {
        double x = (double)a.X - b.X, y = (double)a.Y - b.Y;
        return Math.Sqrt(x * x + y * y);
    }

    private static Vector2 Closest(IReadOnlyList<Box> boxes, Vector2 p)
    {
        Vector2 nearest = default;
        double best = double.PositiveInfinity;
        for (int i = 0; i < boxes.Count; i++)
        {
            var (min, max) = boxes[i];
            var candidate = Vector2.Clamp(p, min, max);
            if (p == candidate) return p;
            double miss = Distance(p, candidate);
            if (miss >= best) continue;
            best = miss;
            nearest = candidate;
        }
        return nearest;
    }

    // 重新摆放可以跨越不相连的区域；自主出行则只能在起点所在的连通域内选目标。
    public Vector2 Nearest(Vector2 feet) => Closest(cells, Finite(feet));
    public Vector2[] Route(Vector2 from, Vector2 target) => Plan(from, target, false);
    public Vector2[] Wander(Vector2 from, Vector2 desired) => Plan(from, desired, true);

    private Vector2[] Plan(Vector2 from, Vector2 desired, bool wander)
    {
        Finite(desired);
        int first = Array.FindIndex(cells, b => b.Has(from));
        if (first < 0) throw new ArgumentException("出发点不在可活动区域内。", nameof(from));
        var visited = new bool[cells.Length];
        visited[first] = true;
        List<Box> reachable = [cells[first]];
        HashSet<Vector2> gates = [];
        // 相邻块的交界端点就是可能的转弯点。按输入顺序找出全部可达块。
        for (int i = 0; i < reachable.Count; i++)
        {
            for (int j = 0; j < cells.Length; j++)
            {
                if (reachable[i] == cells[j]) continue;
                var gate = reachable[i].Overlap(cells[j]);
                if (!gate.Valid) continue;
                if (!visited[j])
                {
                    visited[j] = true;
                    reachable.Add(cells[j]);
                }
                gates.Add(gate.Min);
                gates.Add(gate.Max);
                gates.Add(new(gate.Min.X, gate.Max.Y));
                gates.Add(new(gate.Max.X, gate.Min.Y));
            }
        }
        var goal = Closest(reachable, desired);
        if (wander)
        {
            double best = double.PositiveInfinity;
            foreach (var spot in Spots)
            {
                double miss = Distance(spot, desired);
                if (miss >= best || Distance(spot, from) < .5 * Size || !reachable.Exists(b => b.Has(spot)))
                    continue;
                best = miss;
                goal = spot;
            }
        }
        if (from == goal) return [];
        if (Clear(reachable, from, goal)) return [goal];

        // 在小型合成地图的可见点图上按实际路程寻路。相同代价按坐标顺序打破平局。
        gates.Remove(from);
        gates.Remove(goal);
        Vector2[] points = [from, .. gates.OrderBy(p => p.X).ThenBy(p => p.Y), goal];
        int end = points.Length - 1;
        var previous = new int[points.Length];
        var cost = new double[points.Length];
        Array.Fill(cost, double.PositiveInfinity);
        cost[0] = 0;
        var queue = new PriorityQueue<int, (double Cost, int Index)>();
        queue.Enqueue(0, (0, 0));
        while (queue.TryDequeue(out int i, out var priority))
        {
            if (i == end) break;
            if (cost[i] < priority.Cost) continue;
            for (int j = 1; j <= end; j++)
            {
                double length = cost[i] + Distance(points[i], points[j]);
                if (length >= cost[j] || !Clear(reachable, points[i], points[j])) continue;
                cost[j] = length;
                previous[j] = i;
                queue.Enqueue(j, (length, j));
            }
        }
        if (!double.IsFinite(cost[end])) return [];
        List<Vector2> route = [];
        for (int i = end; i > 0; i = previous[i]) route.Add(points[i]);
        route.Reverse();
        return route.ToArray();
    }

    // 凸块对线段的覆盖都是连续区间。须能从 0 无缝覆盖到 1，不能仅检查端点或离散采样。
    private static bool Clear(List<Box> boxes, Vector2 a, Vector2 b)
    {
        static bool Clip(double from, double to, double min, double max, ref double start, ref double stop)
        {
            if (from == to) return from >= min && from <= max;
            if (from > to) (min, max) = (max, min);
            start = Math.Max(start, (min - from) / (to - from));
            stop = Math.Min(stop, (max - from) / (to - from));
            return start <= stop;
        }
        double reached = 0;
        while (reached < 1)
        {
            double next = reached;
            foreach (var (min, max) in boxes)
            {
                double start = 0, stop = 1;
                if (Clip(a.X, b.X, min.X, max.X, ref start, ref stop) && start <= reached &&
                    Clip(a.Y, b.Y, min.Y, max.Y, ref start, ref stop) && start <= reached)
                    next = Math.Max(next, stop);
            }
            if (next == reached) return false;
            reached = next;
        }
        return true;
    }
}
