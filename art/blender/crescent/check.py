"""Check evaluated neutral heads, material drivers and fitted seams at frame 21."""
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from contour.verify import RIM
from .profile import CONTROLS, LEVEL, LINING, NARROW, SIZE, world_points

HEAD, LID, BODY = "Gunner.Head", "Yueyue · lid return", "BaseMesh"
PUSH = "眼廓 · 前送"

# Only the two open 24-edge loops in the skin that coincide with the sclera.
LIDS = (
    1902, 1903, 1904, 1905, 1906, 1908, 1909, 1911, 1914, 1917, 1919, 1922,
    1928, 1929, 1931, 1936, 1938, 1941, 2415, 2416, 2417, 2418, 2419, 2420,
    2421, 2423, 2425, 2427, 2431, 2432, 2434, 2438, 2441, 2444, 2446, 2452,
    2453, 2459, 2462, 2465, 2469, 2473, 2924, 2927, 2931, 2934, 2937, 2941,
)
# The real lip seam, from camera left to right. Both corners stay pinned.
LIP_TOP = (2241, 2235, 2229, 2228, 2221, 2215, 2211, 2197, 2193, 2189, 2184, 2183, 2181, 2174, 2166)
LIP_BOTTOM = (2255, 2257, 2259, 2186, 2177, 2171, 2169, 2168, 2164, 2163, 2162, 2161, 2160, 2159, 2158)


def field(data, name, dtype, width):
    out = np.empty((len(data), width), dtype)
    data.foreach_get(name, out.ravel())
    return out


def original_keys(head, n):
    return [(k.name, k.relative_key.name, k.vertex_group, field(k.data, "co", "f", 3).tobytes())
            for k in list(head.data.shape_keys.key_blocks)[:n]]


def topology(obj):
    mesh = obj.data
    return (field(mesh.loops, "vertex_index", "i", 1).tobytes(),
            field(mesh.polygons, "loop_start", "i", 1).tobytes())


def check_drivers(head, lid, plus):
    keys = head.data.shape_keys
    cap = lid.data.shape_keys
    mask = head.data.materials[3].node_tree
    for owner, count in ((keys, 21+plus), (cap, 1+plus), (mask, 2)):
        drivers = owner.animation_data.drivers
        assert len(drivers) == count and all(d.driver.is_valid and not d.mute for d in drivers), owner
    assert lid.data.materials[0] == head.data.materials[3]
    values = {node.label: node.outputs[0].default_value for node in mask.nodes if node.type == "VALUE"}
    for control in (NARROW, SIZE):
        assert abs(values[control] - head[control]) < 1e-6, control
        assert abs(keys.key_blocks["Yueyue · " + control].value - head[control]) < 1e-6
        assert abs(keys.key_blocks["05 · 承托 · " + control[:2]].value -
                   min(head[LINING], head[control])) < 1e-6
    for name in CONTROLS[2:-1]:
        assert abs(keys.key_blocks["05 · " + name].value - head[name]) < 1e-6, name
    for name in ("双睑贴合", "眉片贴合"):
        assert keys.key_blocks["05 · " + name].value == head[LINING]
    assert abs(cap.key_blocks["05 · " + LEVEL].value - head[LEVEL]) < 1e-6
    if plus:
        for owner in (keys, cap):
            assert abs(owner.key_blocks["05 · " + PUSH].value - head[PUSH]) < 1e-6


def triangles(ob):
    mesh = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    return field(mesh.loop_triangles, "vertices", "i", 3)


def normals(points, tri):
    a, b, c = points[tri].transpose(1, 0, 2)
    n = np.cross(b - a, c - a)
    return n / np.linalg.norm(n, axis=1)[:, None]


def tree(p, tri):
    return BVHTree.FromPolygons(p.tolist(), tri.tolist(), all_triangles=True)


def check_embedded():
    assert not bpy.data.libraries and not bpy.data.texts
    for image in bpy.data.images:
        if image.source == "FILE":
            assert image.packed_file, image.name


def check_shape(code, objects, old, fixed):
    h, lid, body = objects
    p0, _, body0 = old
    n0 = normals(p0, fixed)
    locked = sorted({i for face in h.data.polygons if face.material_index in (1, 2)
                     for i in face.vertices})
    joint, rim = np.array(RIM).T
    assert len(joint) == 38
    p, cap = world_points(h), world_points(lid)
    assert np.array_equal(world_points(body), body0) and np.array_equal(p[locked], p0[locked])
    dot = (normals(p, fixed) * n0).sum(axis=1)
    assert np.all(dot > 0), (code, "turned triangle", fixed[dot.argmin()])
    lid_dist = np.linalg.norm(p[list(LIDS), None] - cap, axis=2)
    assert len(np.unique(lid_dist.argmin(axis=1))) == 48, "lid correspondence"
    seams = {
        "neck38": np.linalg.norm(p[rim] - body0[joint], axis=1).max(),
        "lid48": lid_dist.min(axis=1).max(),
        "lips15": np.linalg.norm(p[list(LIP_TOP)] - p[list(LIP_BOTTOM)], axis=1).max(),
        "corners2": np.linalg.norm(p[[619, 566]] - p[[2245, 2157]], axis=1).max(),
    }
    assert max(seams.values()) < .001, (code, seams)

    # Use the current triangulation for contact, the original only for normal parity.
    mesh = h.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    tri = triangles(h)
    slots = field(mesh.loop_triangles, "material_index", "i", 1).ravel()
    pts = np.vstack((p, cap))
    lids = triangles(lid) + len(p)
    skin = tree(pts, np.vstack((tri[slots == 3], lids)))
    cavity = tri[tri[:, 0] < 1053]
    inserts = tri[(slots == 0) & (tri[:, 0] >= 1053)]
    mouth = skin.overlap(tree(p, cavity))
    eye = skin.overlap(tree(p, inserts))
    assert not mouth and (code == "04" or not eye), (code, len(mouth), len(eye))
    assert np.array_equal(p[2999:3471], p0[2999:3471]), (code, "ear drift")
