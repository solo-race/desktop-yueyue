"""Reopen the candidate and check the six authored combinations, without rendering."""
import ast

import bpy
from mathutils import Euler
import numpy as np

from crescent.check import LIP_BOTTOM, LIP_TOP
from crescent.profile import world_points
from reed import opened
from reed.snapshot import digest, report, shape_data
from reed.stage import _world
from reed.surface import CAP, HEAD, QUILLS
from reed.validation import bvh, expression, norms, skin, tris
from .desktop import SLOPE, YAW
from .face_eyes import RIM, rim
from .face_forms import TINT
from .faces import STUDIES, pose_face


def sealed(loops, face, eyes):
    """A matching rim alone doesn't prevent a bright slit through a smile."""
    for tilt, yaw in ((0., 0.), (SLOPE, YAW)):
        axes = np.array(Euler((np.pi/2 - tilt, 0, yaw)).to_matrix())
        direction = -axes[:, 2]
        for loop in np.split(loops, 2):
            projected = loop @ axes
            u, v, _ = projected.min(axis=0) - .5
            x, y, _ = projected.max(axis=0) + .5
            grid = np.mgrid[u:x:.2, v:y:.2, 500:501:1].reshape(3, -1).T
            for origin in (grid @ axes.T).tolist():
                eye = eyes.ray_cast(origin, direction)
                if eye[0] is not None:
                    lid = face.ray_cast(origin, direction)
                    assert lid[0] is not None and lid[3] < eye[3], ('open seam', yaw, eye[0])


def fit(scene, name, native, border, fringe):
    h, cap, brush = (scene.objects[k] for k in (HEAD, CAP, QUILLS))
    p, c, q = map(world_points, (h, cap, brush))
    gap = np.linalg.norm(p[border] - c[RIM], axis=1).max()
    roots = report(scene, ast.literal_eval(brush['Root map']))
    corners = np.linalg.norm(p[[619, 566]] - p[[2245, 2157]], axis=1).max()
    seam = p[list(LIP_TOP)] - p[list(LIP_BOTTOM)]
    lips = seam[:, 2]
    assert max(gap, roots, corners) < .001 and lips.min() > -.001, (name, gap, roots, corners, lips)
    if name in ('Calm', 'Smug', 'Pout', 'Sleepy'):
        assert np.linalg.norm(seam, axis=1).max() < .001, (name, 'open lip corner')
    if name == 'Smug':
        assert abs(p[2245, 2] - p[2157, 2]) < .05, (name, 'lopsided smile')

    t = tris(h)

    def part(start, end):
        return t[(t.min(1) >= start) & (t.max(1) < end)]

    surface, tufts = skin(h), tris(brush)
    brows, cards = part(3761, 3811), part(3887, 4051)
    for old, new, triangles in ((native[0], p, surface), (native[0], p, brows),
                                (native[0], p, cards), (native[1], q, tufts)):
        n0, a0 = norms(old, triangles)
        n, a = norms(new, triangles)
        assert (n0*n).sum(1).min() > 0 and (a/a0).min() > .1, (name, 'fold')

    # The painted cards already pass through the skin on the original head.
    # Test the solid inserts separately, not a blanket mesh/mesh overlap.
    face, lashes, eyebrows = bvh(p, surface), bvh(q, tufts), bvh(p, brows)
    eyes = bvh(p, np.vstack((part(1053, 1273), part(3471, 3761))))
    for insert in (eyes, bvh(p, part(0, 1053)), eyebrows, lashes):
        assert not face.overlap(insert), (name, 'skin')
    assert not eyes.overlap(bvh(c, tris(cap))) and not lashes.overlap(lashes), name
    for layer in (eyebrows, bvh(p, cards), lashes):
        assert not any(layer.overlap(lock) for lock in fringe), (name, 'fringe')
    if STUDIES[name].blink == 1.:
        sealed(p[border], face, eyes)
    print(f'{name} · rim {gap:.6f}, roots {roots:.6f}, corners {corners:.6f}, lips {lips.max():.3f} mm')


def images():
    return {im.name: digest(im.packed_file.data) for im in bpy.data.images if im.source == 'FILE'}


def check_studies(base, model):
    """Test the saved head as built, with any independent profile control on."""
    source = opened(base)
    before = {o.name: _world(o) for o in source.objects if o.type == 'MESH'}
    original = {k: shape_data(source.objects[k]) for k in (HEAD, CAP, QUILLS)}
    textures = images()
    border = rim(world_points(source.objects[HEAD]), world_points(source.objects[CAP]))
    scene = opened(model)
    assert images() == textures
    assert {o.name for o in scene.objects if o.type == 'MESH'} == before.keys()
    head = scene.objects[HEAD]
    locked = sorted({i for f in head.data.polygons if f.material_index in (1, 2) for i in f.vertices})
    fringe = [bvh(world_points(o), tris(o)) for o in scene.objects
              if o.type == 'MESH' and o.name.startswith(('MF | 02', 'MF | 03', 'MF | 04', 'MF | 05'))]
    for name, study in STUDIES.items():
        pose_face(scene, None)
        expression(scene, study.blink, study.gaze)
        native = world_points(head), world_points(scene.objects[QUILLS])
        pose_face(scene, name)
        for part, points in before.items():
            if part not in original:
                assert np.array_equal(_world(scene.objects[part]), points), (name, part)
        assert np.array_equal(_world(head)[locked], before[HEAD][locked]), name
        assert all(head.data.shape_keys.key_blocks[key].value == 1. for key in study.channels()), name
        fit(scene, name, native, border, fringe)
    pose_face(scene, None)
    return scene, original


def check_restored(scene, original):
    head = scene.objects[HEAD]
    for name, old in original.items():
        restored = shape_data(scene.objects[name])
        for group in ('keys', 'drivers'):
            assert old[group].items() <= restored[group].items(), (name, group)
        assert all(restored[k] == old[k] for k in old.keys() - {'keys', 'drivers'}), name
    for slot in (0, 3):
        tree = head.data.materials[slot].node_tree
        assert tree.nodes[TINT].outputs[0].default_value == 0.
        assert all(f.is_valid and f.driver.is_valid for f in tree.animation_data.drivers)


def verify(inputs, out):
    scene, original = check_studies(inputs['vesper-yueyue'], out / 'Vesper-Expressions.blend')
    check_restored(scene, original)
