"""Reopen measurements in mm; do not infer hand contact from a camera silhouette."""
import bpy
from mathutils.bvhtree import BVHTree
import numpy as np

from reed.stage import TIERS, _world
from reed.surface import read_points
from voile.weave import CENTRE
from . import layout, motion


def tree(objects):
    graph = bpy.context.evaluated_depsgraph_get()
    verts, triangles = [], []
    offset = 0
    for ob in objects:
        if ob.type == 'EMPTY':
            continue
        live = ob.evaluated_get(graph)
        m = live.to_mesh()
        mat = np.array(live.matrix_world)
        verts.append((read_points(m.vertices) @ mat[:3, :3].T + mat[:3, 3])*1000)
        ids = np.empty(len(m.loop_triangles)*3, 'i')
        m.loop_triangles.foreach_get('vertices', ids)
        triangles.append(ids.reshape(-1, 3)+offset)
        offset += len(m.vertices)
        live.to_mesh_clear()
    return BVHTree.FromPolygons(np.vstack(verts).tolist(), np.vstack(triangles).tolist(),
                                all_triangles=True)


def crown(scene):
    left, right = [scene.objects['Vesper | horns / Horn.'+side] for side in 'LR']
    np.testing.assert_allclose(_world(left)*[-1, 1, 1]+[2*CENTRE.x, 0, 0],
                               _world(right), atol=.001, rtol=0)
    head = tree([scene.objects['Gunner.Head']])
    hair = tree([ob for ob in scene.objects if ob.name.startswith('MF |')])
    roots = {}
    for ob in (left, right):
        assert ob.parent.parent == scene.objects['MF | 01.00 | parted scalp lining'].parent
        assert ob.data.color_attributes['Growth'].domain == 'POINT'
        assert ob.data.attributes['Keratin'].domain == 'POINT'
        horn = BVHTree.FromPolygons(_world(ob), [f.vertices[:] for f in ob.data.polygons])
        assert not horn.overlap(horn)
        # Contact is intended through the buried base and the first plate only.
        rings = [max(i for i, _ in horn.overlap(surface))//72 for surface in (head, hair)]
        assert rings[0] <= 3 and rings[1] <= 14, rings
        roots[ob.name] = rings
    body = scene.objects['BaseMesh']
    rest = _world(body)
    hands = [np.flatnonzero((rest[:, 0]*s > 345) & (rest[:, 2] < 940)) for s in (1, -1)]
    return hands, roots


def meshes():
    parts = {o.name[4:]: o for o in bpy.data.collections['Vesper | Yueyue'].objects
             if o.type == 'MESH'}
    for side in 'LR':
        horn = parts['Vesper | horns / Horn.'+side].data
        assert horn.color_attributes['Growth'].domain == horn.attributes['Keratin'].domain == 'POINT'
    return parts


def fitting(scene, mode, hands):
    parts = meshes()
    tiers = [parts[name] for name in TIERS]
    # The last row of each Iris panel must go in front of the sitter,
    # including the points originally behind the chair side of the hip.
    hem = [round(float(_world(o)[60*432:61*432, 1].max()), 2) for o in tiers]
    assert hem[2] < -332 and hem[2] < hem[1] < hem[0] < -100, hem
    targets = {}
    for name, xyz in layout.LAYOUT[mode].items():
        group = bpy.data.collections['Vesper | '+name]
        np.testing.assert_allclose(np.array(group.objects[group.name].location)*1000, xyz, atol=.001)
        targets[name] = tree(group.objects)
    targets['lap'] = tree(tiers)
    for name, ob in parts.items():
        surface = tree([ob])
        for label, other in targets.items():
            if label == 'lap' and not name.startswith(('BaseMesh', 'Lune |', 'Wrist', 'Bias bishop')):
                continue
            assert not surface.overlap(other), (scene.name, name, label)
    touch = {'rest': ('lap', 'lap'), 'read': ('Book', 'Book'), 'work': ('Keyboard', 'Mouse')}
    skin = _world(parts['BaseMesh'])
    gap = []
    for ids, target in zip(hands, touch[mode]):
        distance, point = min((targets[target].find_nearest(v)[3], tuple(v)) for v in skin[ids])
        assert 0 < distance < 1, (mode, target, distance)
        gap.append(dict(target=target, gap=round(distance, 3), xyz=np.array(point, float).round(2).tolist()))
    return dict(hem_max_y=hem, fingers=gap)


def _contact(lap, hand):
    distances = np.array([lap.find_nearest(v)[3] for v in hand])
    # Extent along the long axis of the hand, not the count of vertices
    # (the fingertips have much denser topology than the palm).
    close = hand[distances < 6.]
    axis = np.linalg.eigh(np.cov(hand.T))[1][:, -1]
    span = np.ptp(close @ axis) if len(close) else 0.
    return distances.min(), span


def gesture(scene, hands, rest):
    parts = meshes()
    keys = [o.data.shape_keys for o in parts.values() if o.data.shape_keys]
    chair = tree(bpy.data.collections['Vesper | Chair'].objects)
    # Identify the rigid waist band while standing, before the folded
    # thighs come up to the same height.
    scene.frame_set(motion.START)
    skin = _world(parts['BaseMesh'])
    waist = (abs(skin[:, 0]) < 146) & (skin[:, 2] > 971) & (skin[:, 2] < 1011)
    ends = [ob for name, ob in parts.items() if 'Ribbon end' in name]
    faces = parts['BaseMesh'].data.loop_triangles
    ids = np.empty(len(faces)*3, 'i')
    faces.foreach_get('vertices', ids)
    triangles = ids.reshape(-1, 3)
    distal = (abs(skin[:, 0]) > 280) & (skin[:, 2] < 990)
    wrists = triangles[distal[triangles].all(axis=1)]
    assert len(ends) == 4 and len(wrists)
    gaps, spans, path = [], [], []
    for i in range(motion.STEPS+1):
        scene.frame_set(motion.START+i)
        assert all(abs(k.eval_time-k.key_blocks[i].frame) < .001 for k in keys)
        lap = tree([parts[name] for name in TIERS])
        assert not lap.overlap(chair), i
        for name, ob in parts.items():
            if name.startswith(('BaseMesh', 'Wrist', 'Bias bishop')):
                surface = tree([ob])
                assert not lap.overlap(surface) and not chair.overlap(surface), (i, name)
        p = _world(parts['BaseMesh'])
        pads = BVHTree.FromPolygons(p, wrists, all_triangles=True)
        assert not pads.overlap(pads), ('wrist', i)
        assert not pads.overlap(tree(ends)), ('ribbon', i)
        gap, span = zip(*(_contact(lap, p[ids]) for ids in hands))
        gaps.append(gap)
        spans.append(span)
        assert np.ptp(p[waist]-skin[waist], axis=0).max() < .002
        origin = p[waist].mean(0)
        path.append([p[ids].mean(0)-origin for ids in hands])

    # Measure the stroke relative to the moving waist. Passing near the
    # side seam for one frame does not count as gathering the back panel.
    loaded = slice(16, 53)
    track = np.array(path, dtype=float)[loaded]
    assert np.all(abs(track[4, :, 0]) < 105) and np.all(track[4, :, 1] > 185)
    assert np.all(abs(track[-1, :, 0]) < 165) and np.all(track[-1, :, 1] < -295)
    assert np.all(np.diff(track[:, :, 1], axis=0) < 0)
    assert np.min(gaps) > 0 and np.max(gaps[loaded]) < 3
    assert np.min(np.median(spans[loaded], axis=0)) > 95
    assert parts.keys() == rest.keys()
    delta = max(float(np.abs(_world(o)-rest[n]).max()) for n, o in parts.items())
    assert delta < .001, delta
    return dict(poses=len(gaps), rest_delta=delta, finger_gap=np.round(gaps, 3).tolist(),
                min_flexion_deg=scene['min_flexion_deg'],
                press_frames=[motion.START+16, motion.START+52],
                travel_y=np.round(track[0, :, 1]-track[-1, :, 1], 2).tolist(),
                near_span=np.round(spans[loaded], 2).tolist())
