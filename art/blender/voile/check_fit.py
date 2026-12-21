"""Static regression checks in Blender, with Voile-fit.blend as the active file."""
from collections import Counter
from hashlib import sha256
from itertools import combinations

import bmesh
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from . import HAIR, HEAD_SHA, HAIR_SHA

CAP = "MF | 01.00 | parted scalp lining"
HEAD = "Gunner.Head"
LID = "Yueyue · lid return"


def rest(objects):
    return {o.name: (o.parent.name if o.parent else None, o.get("motion_group"), o.get("suggested_owner"),
                     o.matrix_world.copy(), o.matrix_parent_inverse.copy()) for o in objects}


def triangles(obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    points = [ev.matrix_world @ v.co * 1000 for v in mesh.vertices]
    mesh.calc_loop_triangles()
    faces = [tuple(tri.vertices) for tri in mesh.loop_triangles]
    ev.to_mesh_clear()
    return points, faces, BVHTree.FromPolygons(points, faces, all_triangles=True)


def check_lock(obj, faces, tree):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    assert all(v.is_manifold for v in bm.verts), obj.name
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges), obj.name
    assert all(f.calc_area() > 1.e-11 for f in bm.faces), obj.name
    assert bm.calc_volume(signed=True) > 0, obj.name
    bm.free()
    assert all(not set(faces[a]).isdisjoint(faces[b])
               for a, b in tree.overlap(tree) if a < b), ("self-intersection", obj.name)
    if obj["motion_group"] == "BW":
        return
    assert obj.data.uv_layers.keys() == ["Comb", "Grain"]
    assert obj.active_material.name.startswith("Voile / ")
    if obj.name != CAP:
        assert obj.vertex_groups.keys() == ["Root hold", "Tip influence"]
        assert all(abs(sum(g.weight for g in v.groups)-1) < 1.e-6 for v in obj.data.vertices)


def check_sweep(parts):
    # The returned slips must peel away at the *edge* of V, not punch up
    # through the wide face of III. The clearance is a bidirectional sample,
    # not a lower bound for the distance between every pair of triangles.
    names = {key: next(n for n in parts if n.startswith("MF | 06 | " + key + ". "))
             for key in ("II", "III", "VI", "IX", "XI")}
    for a, b in [*combinations(("III", "VI", "IX", "XI"), 2), ("II", "XI")]:
        u, _, first = parts[names[a]]
        v, _, second = parts[names[b]]
        hits = first.overlap(second)
        assert not hits, (a, b, len(hits))
        gap = min(tree.find_nearest(p)[3] for tree, verts in ((first, v), (second, u)) for p in verts)
        print(f"{a}/{b}: no crossing, closest vertex to opposite surface {gap:.3f} mm")


def check_fall(hair, parts, groups, release):
    # The cheeks separate at the shoulders, the back fall a little lower.
    # Only short, embedded starts of the peel-away tips may then lap another mesh.
    # Use the same length coordinate as the shader; a lock's first fifth
    # is its own root zone, not the top fifth of the entire hairstyle.
    falls = {}
    for obj in hair:
        if obj["motion_group"] not in groups:
            continue
        points, faces, tree = parts[obj.name]
        mesh = obj.data
        comb = mesh.uv_layers["Comb"].uv
        roots = np.empty(len(points))
        for loop in mesh.loops:
            roots[loop.vertex_index] = comb[loop.index].vector.y
        indices = np.asarray(faces)
        low = np.asarray(points)[indices, 2].min(axis=1)
        falls[obj.name] = (tree, low, roots[indices].min(axis=1))
    seams = 0
    for a, b in combinations(falls, 2):
        left, za, va = falls[a]
        right, zb, vb = falls[b]
        for i, j in left.overlap(right):
            if max(za[i], zb[j]) <= release:
                assert min(va[i], vb[j]) < .2, ("free fall crossing", a, b)
                seams += 1
    print(f"{len(falls)} meshes: below Z {release} mm, only embedded starts ({seams} triangle pairs).")


def check(base, source):
    scene = bpy.context.scene
    scene.frame_set(1)
    root = bpy.data.collections[HAIR]
    hair = [o for o in root.all_objects if o.type == "MESH"]
    assert len(root.all_objects) == 103 and len(hair) == 92
    assert Counter(o["motion_group"] for o in hair) == dict(
        UP=24, BN=13, BW=5, SL=9, SR=9, LO=12, TR=12, FL=4, FR=4)
    saved = rest(root.all_objects)
    head = scene.objects[HEAD]
    assert head["中脸微收"] == head["颊颌微收"] == .75
    assert head.data.shape_keys.key_blocks["Yueyue · 颞颧连续弧"].value == 1
    skull, lids = triangles(head), triangles(scene.objects[LID])
    parts = {}
    for obj in hair:
        assert obj["suggested_owner"] == obj.parent["suggested_owner"]
        vertices, faces, tree = parts[obj.name] = triangles(obj)
        check_lock(obj, faces, tree)
        assert not tree.overlap(lids[2]), obj.name
        assert bool(tree.overlap(skull[2])) == (obj.name == CAP), obj.name
    print("92 closed meshes, consistent winding; only the cap meets the skin. Lids clear.")
    check_sweep(parts)
    check_fall(hair, parts, {"LO", "TR", "FL", "FR"}, 1190)
    check_fall(hair, parts, {"SL", "SR"}, 1360)

    # Pairwise overlap is expected along roots and layered seams. Every
    # piece including the ribbon should be reachable from the scalp lining.
    connected = {CAP}
    work = [CAP]
    while work:
        tree = parts[work.pop()][2]
        for name in parts.keys() - connected:
            if tree.overlap(parts[name][2]):
                connected.add(name)
                work.append(name)
    assert connected == parts.keys(), parts.keys() - connected

    for path, digest in ((base, HEAD_SHA), (source, HAIR_SHA)):
        assert sha256(path.read_bytes()).hexdigest() == digest
        bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False, load_ui=False)
        bpy.context.view_layer.update()
        if path == base:
            for name, current in ((HEAD, skull), (LID, lids)):
                points, faces, _ = triangles(bpy.context.scene.objects[name])
                assert faces == current[1] and np.array_equal(points, current[0]), name
        else:
            original = rest(bpy.data.collections[HAIR].all_objects)
            assert len(original) == 72
            for name, pose in original.items():
                assert pose == saved[name], name
    print("One connected assembly. Identical evaluated head and lids; all 72 inherited rest frames retained.")
