"""Reopen C and check ST invariants. FK probes are never saved."""
import hashlib
import struct
from math import radians

import bpy
import numpy as np
from mathutils import Quaternion
from mathutils.bvhtree import BVHTree

from . import ARMS, BODY, GUIDE, HEAD, LEGS, RIG, SIDES, array, joints, local, world

TESTS = {
    "standing": {},
    "swing_L": {"upperarm.l": (10, 1.5), "forearm.l": (6, 0)},
    "raise_L": {"upperarm.l": (4, 9), "forearm.l": (5, 9)},
    "step_R": {"thigh.r": (18, 0), "shin.r": (-25, 0)},
    "return": {},
}


def mesh_facts(ob, with_head_keys=False):
    """Fingerprint stored topology, UVs and weights independent of materials/coordinates."""
    h = hashlib.sha256()
    me = ob.data
    for records, attr, n in ((me.edges, "vertices", 2), (me.loops, "vertex_index", 1),
                             (me.polygons, "loop_total", 1), (me.polygons, "material_index", 1)):
        h.update(array(records, attr, n, "i").tobytes())
    for uv in me.uv_layers:
        h.update(uv.name.encode())
        h.update(array(uv.uv, "vector", 2, "f").tobytes())
    for group in ob.vertex_groups:
        h.update(group.name.encode()+b"\0")
    for v in me.vertices:
        h.update(struct.pack("B", len(v.groups)))
        for g in v.groups:
            h.update(struct.pack("<Hf", g.group, g.weight))
    if with_head_keys:
        for k in me.shape_keys.key_blocks:
            h.update(k.name.encode()+struct.pack("<f", k.value))
            h.update(array(k.data, "co", 3, "f").tobytes())
    return h.hexdigest()


def skeleton(rig):
    return np.array([tuple(b.head_local)+tuple(b.tail_local)+tuple(b.matrix_local.to_3x3()[0])
                     +tuple(b.matrix_local.to_3x3()[1])+tuple(b.matrix_local.to_3x3()[2])
                     for b in rig.data.bones])


def tris(b):
    mesh = b.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    mesh.calc_loop_triangles()
    return array(mesh.loop_triangles, "vertices", 3, "i")


def local_contacts(p,faces,active):
    tree = BVHTree.FromPolygons(p,faces,all_triangles=True)
    pairs = set()
    for i,j in tree.overlap(tree):
        if i>=j or not(active[i] or active[j]): continue
        # Adjacent faces and duplicated donor seam vertices share points.
        if np.min(np.linalg.norm(p[faces[i]][:,None]-p[faces[j]],axis=2))<1e-6: continue
        pairs.add((i,j))
    return pairs


def span(rig):
    """Vertical distance between mean L/R joint levels, not the sum of bone lengths."""
    return np.mean([joints(rig, s, ARMS)[0, 2] - joints(rig, s, LEGS)[0, 2] for s in SIDES])


def posed(body, rig):
    controls = {name: rig.pose.bones[name] for p in TESTS.values() for name in p}
    base = {k: (b.rotation_quaternion.copy(), b.matrix.to_quaternion()) for k, b in controls.items()}
    result = {}
    for name, test in TESTS.items():
        for k, b in controls.items():
            initial, basis = base[k]
            rot = initial
            if k in test:
                a, f = test[k]
                q = Quaternion((0, 1, 0), radians(-f)) @ Quaternion((1, 0, 0), radians(-a))
                rot = initial @ basis.inverted() @ q @ basis
            b.rotation_quaternion = rot
        bpy.context.view_layer.update()
        bones = np.array([np.asarray(b.matrix) for b in rig.pose.bones])
        result[name] = (world(body, True), bones, tris(body))
    assert np.array_equal(result["return"][0], result["standing"][0])
    return result


def check_skin(q, q0, tri, active):
    def unit(p):
        v = p[tri[active]]
        n = np.cross(v[:, 1]-v[:, 0], v[:, 2]-v[:, 0])
        return n/np.linalg.norm(n, axis=1)[:, None]
    minimum = float(np.sum(unit(q)*unit(q0), axis=1).min())
    before = local_contacts(q0, tri, active)
    after = local_contacts(q, tri, active)
    assert minimum > 0 and not after-before, (minimum, len(after-before))


# Body/head vertex IDs for the 38 seam pairs; no mesh coordinates.
RIM = (
    (0, 4550), (1, 4552), (2, 4554), (3, 4556), (9, 4558),
    (10, 4560), (11, 4562), (12, 4564), (13, 4566), (15, 4568),
    (14, 4570), (19, 4572), (18, 4574), (16, 4576), (17, 4578),
    (10978, 4580), (10979, 4582), (10980, 4584), (10976, 4586), (10977, 4588),
    (10975, 4590), (10974, 4592), (10973, 4594), (10972, 4596), (10971, 4598),
    (10966, 4600), (10965, 4602), (10964, 4604), (10963, 4606), (10970, 4608),
    (10969, 4610), (10967, 4612), (10968, 4614), (6, 4616), (5, 4618),
    (4, 4620), (7, 4622), (8, 4624),
)


def check_rim(body, head, rig):
    assert len(set(RIM)) == 38
    i, j = np.array(RIM).T
    bone = rig.pose.bones["head"]
    initial, basis = bone.rotation_quaternion.copy(), bone.matrix.to_quaternion()
    result = {}
    neutral = world(head, True)
    for deg in (-32, 32, 0):
        q = Quaternion((0, 0, 1), radians(deg))
        bone.rotation_quaternion = initial @ basis.inverted() @ q @ basis if deg else initial
        bpy.context.view_layer.update()
        p = world(head, True)
        assert np.max(abs(p-neutral)) > .05 if deg else np.array_equal(p, neutral)
        error = np.linalg.norm(world(body, True)[i]-p[j], axis=1).max()*1000
        assert error < .001
        result[str(deg)] = round(float(error), 6)
    return result


def reference(scene):
    b, h, r = (scene.objects[n] for n in (BODY, HEAD, RIG))
    return dict(facts=(mesh_facts(b), mesh_facts(h, True)),
                head=world(h, True), head_local=local(h), body=local(b),
                rest=world(b)*1000, span=span(r),
                channels=np.array([p.matrix_basis for p in r.pose.bones]),
                skeleton=skeleton(r),
                labels=[(p.name, p.parent.name if p.parent else None) for p in r.data.bones],
                matrices={n: np.copy(scene.objects[n].matrix_world) for n in (BODY, HEAD, RIG, GUIDE)},
                poses=posed(b, r))


def verify(scene, ref, coords):
    b, h, r = (scene.objects[n] for n in (BODY, HEAD, RIG))
    assert (mesh_facts(b), mesh_facts(h, True)) == ref["facts"]
    assert np.array_equal(local(h), ref["head_local"]) and np.array_equal(local(b), coords)
    assert np.array_equal([p.matrix_basis for p in r.pose.bones], ref["channels"])
    assert abs(span(r) - ref["span"]) < .001
    for name, matrix in ref["matrices"].items():
        assert np.array_equal(scene.objects[name].matrix_world, matrix), name
    assert np.array_equal(world(h, True), ref["head"]) and np.array_equal(skeleton(r), ref["skeleton"])
    assert [(p.name, p.parent.name if p.parent else None) for p in r.data.bones] == ref["labels"]
    moved = (coords != ref["body"]).any(axis=1)
    x, _, z = ref["rest"].T
    protected = {"neck_seam": z >= 1372, "hands": abs(x) > 565, "feet": z <= 160}
    for name, (q, bones, tri) in posed(b, r).items():
        q0, bones0, tri0 = ref["poses"][name]
        assert np.array_equal(tri, tri0) and np.array_equal(bones, bones0), name
        if name not in ("standing", "return"):
            assert np.max(abs(q-ref["poses"]["standing"][0])) > .01
        if name != "return":
            check_skin(q, q0, tri, moved[tri].any(axis=1))
    for name, mask in protected.items():
        assert mask.any() and not moved[mask].any() and np.array_equal(q[mask], q0[mask]), name
    check_rim(b, h, r)
