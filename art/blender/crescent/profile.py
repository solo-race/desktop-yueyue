"""Profile 05 · additive study on the selected, evaluated Profile 04. All offsets in mm."""
from collections import Counter

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

CX = 1.51334
NARROW = "眼距 · 收窄"
SIZE = "眼形 · 放大"
LINING = "眼睑 · 贴合"
NOSE = "鼻尖 · 短楔"
LIP = "唇颏 · 浅折"
LIFT = "口线 · 抬高"
SPAN = "口线 · 延展"
CHEEK = "颊面 · 前托"
JAW = "颌侧 · 内收"
CHIN = "颏底 · 短弧"
LEVEL = "面中 · 下移"
BROW = "眉弓 · 内压"

CONTROLS = (NARROW, SIZE, CHEEK, JAW, CHIN, NOSE, LIP, LIFT, SPAN, LEVEL, BROW, LINING)
PRESETS = {
    #       inset, size, cheek, jaw, chin, nose, relief, lift, span, level, brow, lining
    "04": (1 / 3, 1.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0.00, False),
    "A":  (0.000, 0.15, 0.10, 0.95, 0.10, 0.36, 0.88, 0.84, 0.94, 0.05, 0.77, True),
    "B":  (0.400, 1.00, 1.00, 0.08, 0.98, 1.00, 1.00, 0.42, 0.42, 0.95, 0.05, True),
    "C":  (0.075, 0.66, 0.71, 0.52, 0.62, 0.72, 1.00, 0.66, 0.68, 0.58, 0.34, True),
}


def ramp(start, end, t):
    u = np.clip((t - start) / (end - start), 0, 1)
    return u * u * (3 - 2 * u)


def world_points(obj):
    ob = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    p = np.array([v.co[:] for v in ob.data.vertices])
    matrix = np.array(ob.matrix_world)
    return (p @ matrix[:3, :3].T + matrix[:3, 3]) * 1000 - (CX, 0, 0)


def add_key(head, name, delta):
    """Write only a new relative key; never bake the existing evaluated mix."""
    key = head.shape_key_add(name="05 · " + name, from_mix=False)
    inverse = head.matrix_world.to_3x3().inverted() * .001
    for i in np.flatnonzero(delta.any(axis=1)):
        key.data[int(i)].co += inverse @ Vector(delta[i])
    return key


def follow(head, key, control, *limits):
    driver = key.driver_add("value").driver
    driver.type = 'MIN'
    targets = [('OBJECT', head, f'["{control}"]')]
    for limit in limits:
        source = head.data.shape_keys.key_blocks["Yueyue · " + limit]
        targets.append(('KEY', source.id_data, source.path_from_id("value")))
    for kind, owner, path in targets:
        target = driver.variables.new().targets[0]
        target.id_type, target.id, target.data_path = kind, owner, path


def slider(head, name, offset, description, *limits):
    head[name] = 0.0
    head.id_properties_ui(name).update(
        min=0.0, max=1.0, default=0.0, precision=3, description=description)
    follow(head, add_key(head, name, offset), name, *limits)


def lining(head, p):
    """Extend the sclera behind the nasal canthus, not over the eye opening."""
    head[LINING] = True
    head.id_properties_ui(LINING).update(
        description="眼白承托内眦，眉片和眼褶贴近皮肤，下睑避开面皮。保留外挑的睫梢。")
    ids = np.arange(3471, 3761)
    x, _, z = p[ids].T
    w = ramp(39, 26, abs(x)) * ramp(1546, 1564, z) * ramp(1606, 1586, z)

    for control, depth in ((NARROW, 8.9), (SIZE, 4.5)):
        delta = np.zeros_like(p)
        delta[ids, 0] = -np.sign(x) * 5.5 * w
        delta[ids, 1] = -depth * w
        key = add_key(head, "承托 · " + control[:2], delta)
        follow(head, key, LINING, control)

    # The fine upper crease and the projecting lash share one mesh strip.
    # Recover the brush coordinates of the upper tile (8 texels per mm)
    # so the falloff respects both the lash root and the outer flick.
    uv = head.data.uv_layers["Yueyue · features"].data
    tile = {loop.vertex_index: uv[loop.index].uv[:] for loop in head.data.loops
            if 3887 <= loop.vertex_index < 3995}
    u, z = (np.array(list(tile.values())) * 256 + (16, 1558)).T
    start = np.interp(u, [38, 51, 65, 80, 98, 112],
                      [1590, 1594, 1596.4, 1596.4, 1595, 1594])
    settle = 3.22 * ramp(start, start + 8.5, z) * ramp(116, 88, u)
    clear = .58 * ramp(49, 41, u) * ramp(1592, 1587, z)
    delta = np.zeros_like(p)
    delta[list(tile), 1] = settle - clear
    # The unpainted inner end of the lower liner straddles the cheek on 04.
    delta[3995:4051, 1] = np.interp(
        abs(p[3995:4051, 0]), [45.2, 54, 64, 74, 83, 92, 101, 110],
        [-3.32, -1.50, -.65, -.56, -.44, -.32, -.16, -.08])
    follow(head, add_key(head, "双睑贴合", delta), LINING, "Quiet L", "Quiet R")


def placement(head, p, skin, cap, interior, clearance, angle, ray):
    """Move the whole orbital region; blend across the nose, cheeks and mouth."""
    _, y, z = p.T
    fixed = {i for f in head.data.polygons if f.material_index in (1, 2) for i in f.vertices}
    border = sorted(fixed.intersection(i for face in skin for i in face))
    edge = np.linalg.norm(p[:, None] - p[border], axis=2).min(axis=1)
    fall = np.interp(z, [1434, 1449, 1474, 1509, 1528, 1547, 1554],
                    [0, .038, .245, .60, .84, .98, 1])
    fall *= ramp(1640, 1600, z) * ramp(2, 101, -y) * ramp(0, 46, edge)
    fall[list(fixed)] = 0
    fall[2999:3471] = 0  # Ear islands share the face material; leave them on Voile.
    fall[np.r_[1053:1273, 3471:4051]] = 1
    descent = np.zeros_like(p)
    descent[:, 2] = -20 * fall
    # Lowering a broad zygoma straight down would add a ledge where it
    # turns towards the ear. Ease it radially, not at the lid or ear root.
    zi = z[interior]
    ease = (ramp(1473, 1522, zi) * ramp(1600, 1544, zi) * ramp(0, 40, edge[interior])
            * ramp(39, 67, angle) * ramp(96, 67, angle) * ramp(4, 21, clearance))
    descent[interior] -= 2.5 * ease[:, None] * ray

    # The brows are separate strips over a convex forehead. Track its depth
    # at both ends of the placement slider, keeping some clearance for chords.
    brows = slice(3761, 3811)
    arch = np.zeros_like(p)
    arch[brows, 2] = -np.interp(abs(p[brows, 0]), [27, 54, 68, 80, 116], [14.8, 13, 11, 8, 4])

    def gap(points, shift):
        tree = BVHTree.FromPolygons(points.tolist(), skin, all_triangles=True)
        return np.array([tree.ray_cast((x, -210, z), (0, 1, 0))[0].y - y
                         for x, y, z in points[brows] + shift])

    high, low = gap(p, 0), gap(p, arch[brows])
    lowered = p + descent
    descent[brows, 1] = .5 * (gap(lowered, 0) - high + gap(lowered, arch[brows]) - low)
    arch[brows, 1] = low - high
    contact = np.zeros_like(p)
    contact[brows, 1] = high - 1.4
    follow(head, add_key(head, "眉片贴合", contact), LINING, "Quiet L", "Quiet R")
    slider(head, BROW, arch, "轻压眉头，眉尾少动；高值会显得严厉。", "Quiet L", "Quiet R")
    limits = ("Quiet L", "Quiet R", "Still")
    slider(head, LEVEL, descent, "眉、眼、眼眶同步下降最多 20 mm。向鼻和口渐减，颏底不动。", *limits)

    # The tiny lid-return mesh has its own coordinates and MUST follow the
    # original forty-eight rim vertices, including at intermediate values.
    cap.shape_key_add(name="Basis", from_mix=False)
    offset = np.tile([0., 0., -20.], (len(cap.data.vertices), 1))
    follow(head, add_key(cap, LEVEL, offset), LEVEL, *limits)


def nose(head, p):
    """One short wedge. Retain the little flat at the tip and the unlined bridge."""
    x, y, z = p.T
    w = ramp(152, 164, -y) * ramp(23, 0, abs(x))
    delta = np.zeros_like(p)
    delta[:, 1] = w * np.interp(
        z, [1490, 1498, 1503, 1509, 1515, 1521, 1525.7, 1528.41, 1530.82, 1533.21,
            1536.61, 1540.92, 1545.71, 1551, 1560],
        [0, .05, .75, 2.65, 4.42, 5.7, 6.46, 6.35, 6.34, 4.04, 2.6, 1.2, .4, .06, 0])
    delta[:, 2] = 2.2 * w * ramp(1501, 1526, z) * ramp(1558, 1528, z)
    slider(head, NOSE, delta, "收短鼻尖约 6.35 mm，抬高约 2.2 mm。保留鼻根与正面鼻尖光点。")


def lips(head, p, skin):
    x, y, z = p.T
    u, depth = abs(x), -y
    # Depth along the vertical centreline, chin to columella. Preserve
    # a trace of the original groove, with a softer turn below the seam.
    profile = np.interp(
        z, [1434, 1447, 1452, 1457.24, 1463.29, 1465.75, 1468.27, 1470.92, 1474,
            1475.3, 1476.48, 1478.19, 1480.15, 1486.94, 1493.05, 1498.12, 1502.89,
            1508.91, 1515.28],
        [150, 155.8, 158.5, 161.4, 164.4, 165.4, 166, 166.25, 165.7,
         166.75, 167.25, 167.8, 168.15, 168.3, 169.2, 170.96, 173.95, 177.98, 183.7])
    w = (ramp(40, 5, u) * ramp(1434, 1456, z) * ramp(1517, 1504, z)
         * ramp(128, 155, depth))
    # Drive the front of the mouth lining by the very same skin offset,
    # then fade with clearance. Do not project teeth up to the lip surface.
    surface = depth.copy()
    tree = BVHTree.FromPolygons(p.tolist(), skin, all_triangles=True)
    for i in np.flatnonzero(w[:1053]):
        hit = tree.ray_cast((x[i], -200, z[i]), (0, 1, 0))[0]
        surface[i] = -hit.y
        w[i] *= ramp(8, .55, surface[i] - depth[i])
    relief = np.zeros_like(p)
    relief[:, 1] = .9 * w * (surface - profile + .013 * u**2)
    slider(head, LIP, relief, "收回上唇，托起下唇，减浅侧面唇缝。", "Still")

    lift = np.zeros_like(p)
    lift[:, 2] = (8 * ramp(55, 22, u) * ramp(114, 154, depth)
                  * ramp(1436, 1466, z) * ramp(1519, 1483, z))
    slider(head, LIFT, lift, "中性唇缝上移，满量 8 mm。", "Still")
    # Follow the curved cheek rather than stretching straight out on X.
    span = np.zeros_like(p)
    span[:, 0] = (.48 * x * ramp(60, 10, u) * ramp(114, 151, depth)
                  * ramp(1442, 1468, z) * ramp(1508, 1480, z))
    span[:, 1] = .465 * abs(span[:, 0]) * ramp(0, 26, u)
    slider(head, SPAN, span, "成片口线由约 22 mm 延展至 33 mm。口内件与闭合边一同移动。", "Still")


def contours(head, p, skin, cap):
    """Redistribute the cheek without moving the sockets or the skin seams."""
    edges = Counter(e for face in head.data.polygons if face.material_index == 3
                    for e in face.edge_keys)
    boundary = {i for e, n in edges.items() if n == 1 for i in e}
    interior = sorted({i for edge in edges for i in edge} - boundary)
    x, y, z = p[interior].T
    u = abs(x)
    # Use the same polar frame as Profile 04. The eye sockets are also a
    # boundary of the whole mesh (unlike the seam around the cranium).
    all_edges = Counter(e for face in head.data.polygons for e in face.edge_keys)
    lids = sorted({i for e, n in all_edges.items() if n == 1
                   for i in e if i in boundary and p[i, 2] > 1500})
    clearance = np.linalg.norm(p[interior, None] - p[lids], axis=2).min(axis=1)
    angle = np.degrees(np.arctan2(u, -y - 30))
    ray = np.column_stack((x, y + 30, np.zeros_like(x)))
    ray /= np.linalg.norm(ray, axis=1, keepdims=True)
    placement(head, p, skin, cap, interior, clearance, angle, ray)

    # Move more forward than sideways. The peak is BELOW the lower lid,
    # turning to meet the far contour in a three-quarter view.
    full = (ramp(7, 25, clearance) * ramp(1455, 1525, z) * ramp(1563, 1524, z)
            * ramp(9, 36, angle) * ramp(105, 65, angle) * ramp(16, 48, -y))
    cheek = np.zeros_like(p)
    cheek[interior] = 4.5 * full[:, None] * (ray * (.55, 1, 0) - (0, .27, 0))
    slider(head, CHEEK, cheek, "前托鼻尖高度附近的双颊，保留眼眶和耳根。")

    lower = (ramp(11, 27, clearance) * ramp(1422, 1472, z) * ramp(1572, 1479, z)
             * ramp(10, 42, angle) * ramp(10, 118, -y))
    jaw = np.zeros_like(p)
    jaw[interior] = -7 * lower[:, None] * ray
    slider(head, JAW, jaw, "从颊底向颌侧平滑收束，径向最多 7 mm。")

    # Distribute shortening over the underside. The lift and its derivative
    # fade towards the flanks; clamp it to zero before the curved neck seam.
    rear = 59 - .0076 * u**2
    back = np.clip((132.6 + y) / (132.6 - rear), 0, 1)
    w = (1 - back**2) * ramp(110, 13, u) * ramp(1464, 1404, z)
    chin = np.zeros_like(p)
    chin[interior] = w[:, None] * (0, .5, 5.6)
    slider(head, CHIN, chin, "轻抬颏底约 4.64 mm，沿颏下弧衰减到颈缝。")


def set_preset(head, code, overrides=None):
    values = dict(zip(CONTROLS, PRESETS[code], strict=True))
    for name, value in (overrides or {}).items():
        if name not in values or not 0 <= value <= 1:
            raise ValueError((name, value))
        values[name] = value
    for name, value in values.items():
        head[name] = value
    head.update_tag()
    bpy.context.view_layer.update()
    return values


def build(scene, parameters):
    scene.frame_set(21)
    head = scene.objects["Gunner.Head"]
    if (len(head.data.vertices) != 4626 or len(head.data.shape_keys.key_blocks) != 69
            or not np.allclose((head[NARROW], head[SIZE]), (1/3, 1))):
        raise ValueError("Expected Profile 04 taper01, with the selected B2 eye fit")
    p = world_points(head)
    neutral = head.evaluated_get(bpy.context.evaluated_depsgraph_get())
    skin = [list(t.vertices) for t in neutral.data.loop_triangles if t.material_index == 3]
    lining(head, p)
    contours(head, p, skin, scene.objects["Yueyue · lid return"])
    nose(head, p)
    lips(head, p, skin)
    code = parameters["preset"]
    values = set_preset(head, code)
    delta = np.linalg.norm(world_points(head) - p, axis=1)
    return {"frame": 21, "preset": code, "controls": values,
            "changed_vertices": int(np.count_nonzero(delta > .001)),
            "max_mm": float(delta.max())}
