"""Measure the selected Sit and the moving desk take, in millimetres, without rendering."""
import bpy
import numpy as np

from reed.gait import _unit
from reed.stage import TIERS, TREAD, _world
from reed.surface import read_points
from reed.validation import bvh, expression
from . import desktop
from .check import tree
from .desk import Take
from .workbench import ITEMS, POSITIONS, schedule, slide


def _faces(mesh):
    ids = np.empty(len(mesh.loop_triangles)*3, 'i')
    mesh.loop_triangles.foreach_get('vertices', ids)
    return ids.reshape(-1, 3)


def _snapshot(take):
    return {o.name.removeprefix('Stage | '): _world(o) for o in take.actor}


def _match(take, reference, label):
    actual = _snapshot(take)
    assert actual.keys() == reference.keys(), label
    error, name = max((abs(p-reference[k]).max(), k) for k, p in actual.items())
    assert error < .001, (label, name, error)
    return float(error)


def _sit(take, source):
    """Both arrangements slide as rigid sets. Move the actor by the inverse
    displacement so the prop trees can be reused for the entire skirt sweep."""
    scene = desktop._scene(source, 'Sit')
    meshes = {o.name[4:]: o.data for o in scene.objects if o.type == 'MESH' and o.name.startswith('Y / ')}
    triangles = {name: _faces(mesh) for name, mesh in meshes.items()}
    props = {}
    for name, group in take.table.groups.items():
        if name == 'Chair':
            continue
        obs = [o for o in group.objects if not o.hide_render]
        points = np.vstack([_world(o) for o in obs if o.type == 'MESH'])
        props[name] = points.min(0), points.max(0), tree(obs)
    for frame in range(1, 80):  # The last key is held through Sit:90.
        if frame < 7:
            take.rig.point.pose(0, reach=frame)
            live = _snapshot(take)
        for name, mesh in meshes.items():
            p = live[name] if frame < 7 else desktop._key(mesh, frame-7)*1000
            p[:, 1] += slide(frame)
            lo, hi = p.min(0), p.max(0)
            surface = None
            for key, (a, b, other) in props.items():
                if np.any(lo > b) or np.any(hi < a):
                    continue
                if surface is None:
                    surface = bvh(p, triangles[name])
                assert not surface.overlap(other), ('Sit', frame, name, key)
    return {name: desktop._key(mesh, 72)*1000 for name, mesh in meshes.items()}


def _seams(take, sitting, standing):
    deltas = []
    for clip in ('BookReach', 'ComputerReach'):
        take.pose(clip, 0)
        with desktop.sit_reference(take.stage):
            deltas.append(_match(take, sitting, clip))
    for tick in (0, 180):
        take.pose('Stretch', tick)
        deltas.append(_match(take, standing, ('Stretch', tick)))
    for clip, pairs in [('BookReach', [('TurnPage', 0), ('TurnPage', 120)]),
                        ('ComputerReach', [('Type', 0), ('Type', 96), ('Review', 0), ('Review', 84)])]:
        take.pose(clip, 60)
        seam = _snapshot(take)
        for motion, tick in pairs:
            take.pose(motion, tick)
            deltas.append(_match(take, seam, (motion, tick)))
    poses = [('TurnPage', 54), ('Type', 36), ('Stretch', 68), ('ComputerReach', 28)]
    reverse = {}
    for pose in poses:
        take.pose(*pose)
        reverse[pose] = _snapshot(take)
    for pose in reversed(poses):
        take.pose(*pose)
        deltas.append(_match(take, reverse[pose], pose))
    return max(deltas)


def _gap(surface, pad):
    return min(surface.find_nearest(point)[3] for point in pad)


def _page(take, t, pads, surfaces, measurements):
    leaf = take.read.leaf
    if t <= 46 or t >= 118:
        gap = _gap(surfaces['Book'], pads[1, 'ring'])
        assert 0 < gap < 1, ('扶页', t, gap)
    if 70 <= t <= 98:
        gap = _gap(surfaces['Desk'], pads[1, 'ring'])
        assert 0 < gap < 1, ('左手撑桌', t, gap)
    assert leaf.ob.hide_render == (t <= 14 or t >= 106), ('活页显隐', t)
    if leaf.ob.hide_render:
        return
    sheet = surfaces['leaf'] = tree([leaf.ob])
    assert not sheet.overlap(surfaces['Book']), ('页与书', t)
    if 24 <= t <= 96:
        # Use the moving corner normal: two nearby pads on the same side
        # of the paper do not constitute a pinch.
        p, a, b = leaf.curve(np.array([[144, 102, 0], [144.1, 102, 0], [144, 102.1, 0]]))
        normal = _unit(np.cross(b-p, a-p))
        p += POSITIONS['Book']
        for digit, side in (('index', -1), ('thumb', 1)):
            pad = pads[-1, digit]
            gap = _gap(sheet, pad)
            assert ((pad-p) @ normal*side).min() > .25 and .1 < gap < .85, ('捏页', t, digit, gap)
            measurements['pinch'].append(gap)
        if t == 24:
            assert p[0] < -120, ('起页', t, p)
        if t == 52:
            assert p[2] > 880, ('过脊', t, p)
        if t == 96:
            assert p[0] > 120, ('落页', t, p)


def _keys(take, g, t, pads, keyboard, measurements):
    beat, local = divmod(t, 24)
    active = ((1, 'index'), (-1, 'index'), (1, 'middle'), (-1, 'middle'))[beat] if t < 96 else None
    for digit, pad in pads.items():
        gap = _gap(keyboard, pad)
        if digit != active:
            assert gap > 8, ('误触', t, digit, gap)
        elif 8 <= local <= 14:
            target = POSITIONS['Keyboard']+take.type.board.keys[digit]
            tip = pad[pad[:, 2].argmin()]-target
            assert np.linalg.norm(tip[:2]) < 5, ('键位', t, digit)
            assert (tip[2] < -1.5 if local in (10, 12) else abs(tip[2]) < .5), ('键程', t, digit)
            assert 0 < gap < .5, ('按键', t, digit, gap)
            measurements['strike'].append(gap)
        elif local == 16:
            assert gap > 2, ('离键', t, digit, gap)
    if t == 288+38:
        face = _world(take.stage.face)
        expression(take.stage.scene, 1)
        eyes = face[np.linalg.norm(_world(take.stage.face)-face, axis=1) > .01].mean(0)
        expression(take.stage.scene)
        target = _unit(take.table.marker('Monitor', 'screen')-eyes)
        assert target @ (g.ribs @ g.head @ [0, -1, 0]) > .99, '未抬头看屏幕'


def check(inputs):
    take = Take(inputs)
    stage, table, rig = take.stage, take.table, take.rig
    rig.point.pose(0)
    bpy.context.view_layer.update()
    standing = _snapshot(take)
    print('检查顺裙、让桌和首尾接缝', flush=True)
    sitting = _sit(take, inputs['vesper-sit'])
    seam = _seams(take, sitting, standing)
    mesh, rest = stage.parts[stage.body]
    faces = _faces(mesh)
    arms = faces[(abs(rest[faces, 0]) > 169).all(1)]
    wrists = arms[(abs(rest[arms, 0]) > 300).all(1)]
    # Follow the exposed shoulder right up to the bodice. During crossover
    # the two sides of this fold used to pass through each other.
    shoulder = faces[((rest[faces, 0] < -128) & (rest[faces, 2] > 1185)).all(1)]
    shoes = {o.name: m for o, (m, _) in stage.parts.items() if o.name.startswith('Lune | ')}
    sleeves = [stage.scene.objects['Stage | '+o.name] for o in stage.sleeves]
    locks = [stage.scene.objects['Stage | '+o.name] for o in stage.parts if 'motion_group' in o]
    locks += [o for o in take.actor if not o.name.startswith('Stage | ')]
    chair = tree(table.groups['Chair'].objects)
    values = dict(pinch=[], strike=[], wrist=[], step=[])
    clips, frames = schedule()
    last = None
    for i, (clip, tick) in enumerate(frames):
        g = take.pose(clip, tick)
        table.show(take.item, take.away, chair=True)
        fixed = standing if clip == 'Stretch' else sitting
        if i == clips[clip][0]:
            print(f'检查 {clip}：{len(clips[clip])} 姿', flush=True)
            lap = tree([stage.scene.objects['Stage | '+name] for name in TIERS])
            previous = fixed['BaseMesh'] if clip.endswith('Reach') or clip == 'Stretch' else None
        for name, shoe in shoes.items():
            p = read_points(shoe.vertices)*1000
            assert abs(p-fixed[name]).max() < .001, ('脚滑', clip, tick, name)
            if name.startswith(TREAD):
                assert p[:, 2].min() > -.001, ('穿地', clip, tick, name)
        q = read_points(mesh.vertices)*1000
        if previous is not None:
            step = np.linalg.norm(q-previous, axis=1).max()
            assert step < (85 if clip == 'Stretch' else 50), ('跳变', clip, tick, step)
            values['step'].append(step)
        previous = q
        for side, (_, fore, hand) in g.arms.items():
            bend = np.degrees(np.arccos(_unit(fore @ [89*side, -75, -164.5]) @
                                        _unit(hand @ [42*side, -48, -138])))
            assert bend < 50, ('腕折角', clip, tick, side, bend)
            values['wrist'].append(bend)
        keys = ITEMS[take.item] if take.item else ITEMS['Book']+ITEMS['Computer']
        if i == clips[clip][0] or take.away != last:
            props = {n: tree([o for o in table.groups[n].objects if not o.hide_render])
                     for n in ('Desk', *keys)}
            # The skirt and shoes are stationary through both reaches; test
            # them at each distinct offset, not just the selected seated key.
            legs = tree([stage.scene.objects['Stage | '+name] for name in shoes])
            for name, surface in props.items():
                assert not (lap.overlap(surface) or legs.overlap(surface)), (clip, tick, '腿或裙', name)
            last = take.away
        if clip == 'Type':
            props['Keyboard'] = tree(table.groups['Keyboard'].objects)
        surfaces = dict(props, chair=chair, lap=lap, hair=tree(locks))
        pads = {key: q[ids] for key, ids in rig.pads.items()}
        if clip == 'TurnPage':
            _page(take, tick, pads, surfaces, values)
            fold = bvh(q, shoulder)
            assert not fold.overlap(fold), ('右肩自交', tick)
        if clip in ('Type', 'Review'):
            _keys(take, g, tick+(288 if clip == 'Review' else 0), pads, props['Keyboard'], values)
        skin = bvh(q, arms)
        # Seated, the inside elbow folds into itself under the puff.
        # Check the exposed hands, both arms against their surroundings,
        # and the full raised arms during the standing stretch.
        exposed = skin if clip == 'Stretch' else bvh(q, wrists)
        assert not exposed.overlap(exposed), ('手臂自交', clip, tick)
        for part, surface in [('双臂', skin), ('袖口', tree(sleeves))]:
            for name, other in surfaces.items():
                assert not surface.overlap(other), (clip, tick, part, name)
    return dict(poses=len(frames), seam_mm=seam,
                **{name: np.round([min(v), max(v)], 4).tolist() for name, v in values.items()})
