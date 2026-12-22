"""Reopen and verify Lune, both standalone and appended to a C+ studio fitting."""
import hashlib

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from materials.check import material
from .recipe import STONE, knit, require_pose, stocking
from .recipe.form import mesh_mm


def require_fit(scene):
    """Verify C+ by its posed geometry rather than its scene name alone."""
    if (scene.name != 'Iris | Nocturne · fitting' or 'Lune' in bpy.data.collections
            or 'Iris / Jacquard' not in bpy.data.materials or 'Voile / body' not in bpy.data.materials):
        raise ValueError('Open the unmodified Iris Nocturne studio fitting at frame 21')
    require_pose(scene)
    skin = scene.objects['BaseMesh'].data.materials[0]
    tint = skin.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value
    if not np.array_equal(tint[:], np.asarray(STONE, dtype='f')):
        raise ValueError('Expected the warm neutral stone from Iris fit.py')


def fields(items, name, width, dtype='f'):
    a = np.empty(len(items)*width, dtype=dtype)
    items.foreach_get(name, a)
    assert np.isfinite(a).all(), name
    return a


def signature(ob, data, detailed=False):
    sha = hashlib.sha256(np.asarray(ob.matrix_world, dtype='f').tobytes())
    sha.update(fields(data.vertices, 'co', 3))
    sha.update(fields(data.loops, 'vertex_index', 1, 'i'))
    sha.update(fields(data.polygons, 'loop_start', 1, 'i'))
    sha.update(fields(data.polygons, 'material_index', 1, 'i'))
    if detailed:
        sha.update(fields(ob.data.edges, 'vertices', 2, 'i'))
        sha.update(fields(ob.data.loops, 'edge_index', 1, 'i'))
        sha.update(fields(data.corner_normals, 'vector', 3))
        for layer in data.uv_layers:
            sha.update(layer.name.encode())
            sha.update(fields(layer.uv, 'vector', 2))
        for name in ('Knit density', 'Edge return'):
            if name in data.attributes:
                sha.update(fields(data.attributes[name].data, 'value', 1))
        if ob.data.shape_keys:
            for key in ob.data.shape_keys.key_blocks:
                sha.update(fields(key.data, 'co', 3))
    return sha.digest(), tuple(slot.name for slot in ob.material_slots)


def lune():
    """Compare the same collection whether standalone or appended to a wearer."""
    graph = bpy.context.evaluated_depsgraph_get()
    result = {o.name: signature(o, o.evaluated_get(graph).data, detailed=True)
              for o in bpy.data.collections['Lune'].all_objects if o.type == 'MESH'}
    for m in bpy.data.materials:
        if m.name.startswith('Lune / '):
            result[m.name] = material(m)
    for im in bpy.data.images:
        if im.name.startswith('Lune | '):
            result[im.name] = hashlib.sha256(im.packed_file.data).digest()
    return result


def difference(a, b):
    return sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))


def geometry(scene):
    """Baseline evaluated vertex positions, transforms, topology and surface assignments."""
    result = {}
    graph = bpy.context.evaluated_depsgraph_get()
    for ob in scene.objects:
        if ob.name.startswith('Lune | ') or ob.type not in ('MESH', 'CURVE'):
            continue
        ev = ob.evaluated_get(graph)
        data = ev.to_mesh()
        result[ob.name] = signature(ev, data)
        ev.to_mesh_clear()
    return result


def topology(name, data):
    # Read the evaluated loops directly: converting these meshes to BMesh can
    # crash Blender 5.3.1 during a background reopen, even via from_object().
    xyz = fields(data.vertices, 'co', 3).reshape(-1, 3)
    starts = fields(data.polygons, 'loop_start', 1, 'i')
    v = fields(data.loops, 'vertex_index', 1, 'i')
    e = fields(data.loops, 'edge_index', 1, 'i')
    edges = fields(data.edges, 'vertices', 2, 'i').reshape(-1, 2)
    assert np.all(np.bincount(v, minlength=len(xyz))), name
    assert np.all(fields(data.polygons, 'area', 1) > 0), name
    # Every shared edge must occur once per direction on its two faces.
    end = np.roll(v, -1)
    end[np.roll(starts, -1)-1] = v[starts]
    a, b = edges[e].T
    forward = (a == v) & (b == end)
    assert np.all(forward | ((b == v) & (a == end))), name
    count = np.bincount(e, minlength=len(edges))
    assert np.all((count == 1) | (count == 2)), name
    assert np.all(np.bincount(e, weights=forward)[count == 2] == 1), name
    boundary = edges[count == 1]
    if 'stocking.' in name:
        assert len(boundary) and np.all(xyz[boundary, 2] > .6), name
    else:
        assert not len(boundary), name
        triangles = fields(data.loop_triangles, 'vertices', 3, 'i').reshape(-1, 3)
        a, b, c = xyz[triangles.T].astype(float)
        assert np.sum(a*np.cross(b, c)) > 0, name  # six times the signed volume
    if 'bar.' in name:
        # A closed strap with three punched holes: Euler characteristic -4.
        assert len(xyz)-len(edges)+len(starts) == -4, name


def pieces():
    graph = bpy.context.evaluated_depsgraph_get()
    used, packed = set(), set()
    count = faces = 0
    for ob in bpy.data.collections['Lune'].all_objects:
        if ob.type != 'MESH':
            continue
        count += 1
        data = ob.evaluated_get(graph).data
        faces += len(data.polygons)
        topology(ob.name, data)
        for uv in data.uv_layers:
            fields(uv.uv, 'vector', 2)
        for index in np.unique(fields(data.polygons, 'material_index', 1, 'i')):
            material = ob.material_slots[int(index)].material
            used.add(material.name)
            for node in material.node_tree.nodes:
                if node.type in {'UVMAP','TANGENT'}:
                    assert node.uv_map in data.uv_layers, (ob.name, node.uv_map)
                if node.type == 'ATTRIBUTE':
                    assert node.attribute_name in data.attributes, (ob.name, node.attribute_name)
                if node.type == 'TEX_IMAGE':
                    image = node.image
                    assert image.packed_file and image.packed_file.size
                    assert image.colorspace_settings.name == 'Non-Color'
                    packed.add(image.name)
    assert not bpy.data.libraries
    assert (count, faces, len(used), len(packed)) == (40, 426994, 13, 4)
    print('Lune:', count, 'meshes,', faces, 'evaluated faces,', len(used), 'materials,',
          len(packed), 'packed data maps')


def fit(scene, grade):
    ctrl = scene.objects['Lune | elastic']
    assert ctrl['take_up'] == stocking.TAKE_UP and ctrl['optical_depth'] == knit.DEPTH[grade]
    silk = bpy.data.materials['Lune / Smoked silk'].node_tree
    warmth = bpy.data.materials['Lune / Under the hem'].node_tree
    elastic = next(n for n in warmth.nodes if n.label == 'Elastic')
    depth = silk.nodes['Optical depth'].outputs[0]
    assert np.isclose(depth.default_value, ctrl['optical_depth'])
    for name, value in knit.DEPTH.items():
        ctrl['optical_depth'] = value
        ctrl.update_tag()
        bpy.context.view_layer.update()
        assert np.isclose(depth.default_value, value), name
        assert np.isclose(elastic.outputs[0].default_value, stocking.TAKE_UP)
    print('Selected', grade, 'at 3%; independently verified all thickness options:', knit.DEPTH)
    ctrl['optical_depth'] = knit.DEPTH[grade]
    for take in (0., .5, .75, 1.):
        ctrl['take_up'] = take
        ctrl.update_tag()
        bpy.context.view_layer.update()
        assert np.isclose(depth.default_value, knit.DEPTH[grade])
        assert np.isclose(elastic.outputs[0].default_value, take)
        for side, tag in [(1,'L'), (-1,'R')]:
            def tree(name):
                ob = scene.objects['Lune | '+name+'.'+tag]
                assert np.isclose(ob.data.shape_keys.key_blocks[1].value, take)
                return BVHTree.FromPolygons(*mesh_mm(ob))

            leg, top = tree('stocking'), tree('flat top')
            assert top.overlap(tree('cinch')), tag
            radii = [leg.ray_cast((84*side,-24,stocking.top(0)+h), (0,-1,0), 90)[3]
                     for h in (-9, 0, 6)]
            print(tag, 'take-up %g%%: front radii at -9 / 0 / +6 mm' % (take*4), np.round(radii,3))
            if take == stocking.TAKE_UP:
                chosen = (50.344, 51.727, 54.284) if tag == 'L' else (50.080, 51.525, 54.112)
                np.testing.assert_allclose(radii, chosen, rtol=0, atol=.001)


def shoe(scene, tag):
    side, x0, turn = (1,79.5,.09) if tag == 'L' else (-1,76.6,.101)

    def piece(label):
        return scene.objects['Lune | '+label+'.'+tag]

    def local(label):
        v = mesh_mm(piece(label))[0]
        u, y, z = v[:,0]*side-x0, v[:,1], v[:,2]
        c, s = np.cos(turn), np.sin(turn)
        return c*u+s*y, c*y-s*u, z

    x, y, z = local('waist')
    tread = local('lift')
    throat = local('topline')[1].min()-y.min()
    bx, by, _ = local('bar')
    bar = by[abs(bx)<1.7]
    dimensions = [np.ptp(y), np.ptp(x), np.ptp(tread[1]), z.min(), tread[2].min(),
                  throat, (bar.min()+bar.max())*.5-y.min()]
    print(tag, 'outsole L/W, heel length, floor ball/heel, throat, strap centre (mm):',
          np.round(dimensions, 2))
    width, centre = (110.79, 131.) if tag == 'L' else (110.80, 131.06)
    np.testing.assert_allclose(dimensions, [252.99, width, 59.06, -18.78, -18.8, 58.76, centre],
                               rtol=0, atol=.01)


def check_standalone(scene):
    assert scene.name == 'Lune' and scene.frame_current == 21
    assert len(scene.objects) == 41
    pieces()
    for tag in ('L', 'R'):
        shoe(scene, tag)
    fit(scene, knit.DEFAULT_GRADE)


def check(source, grade, candidate):
    scene = bpy.context.scene
    assert scene.name == 'Lune | Nocturne · fitting' and scene.frame_current == 21
    pieces()
    master = lune()
    for tag in ('L', 'R'):
        shoe(scene, tag)
    fit(scene, grade)
    # Undo only the fitting mask in memory. Do not write this state back to disk.
    mask = scene.objects['BaseMesh'].modifiers['Lune | static fitting']
    assert mask.show_render and mask.show_viewport
    mask.show_viewport = False
    bpy.context.view_layer.update()
    restored = geometry(scene)
    bpy.ops.wm.open_mainfile(filepath=str(source.resolve(strict=True)), use_scripts=False)
    require_fit(bpy.context.scene)
    expected = geometry(bpy.context.scene)
    delta = difference(expected, restored)
    assert not delta, delta
    print('Restored',len(expected),'original meshes/curves: evaluated coordinates, transforms,',
          'topology and material assignments match.')

    bpy.ops.wm.open_mainfile(filepath=str(candidate), use_scripts=False)
    # Compare at the same thickness, without changing the saved standalone default.
    control = bpy.context.scene.objects['Lune | elastic']
    assert control['optical_depth'] == knit.DEPTH[knit.DEFAULT_GRADE]
    control['optical_depth'] = knit.DEPTH[grade]
    control.update_tag()
    bpy.context.view_layer.update()
    delta = difference(master, lune())
    assert not delta, (candidate, delta)
    print(candidate.name, len(master), 'Lune mesh, material and packed map records match.')
