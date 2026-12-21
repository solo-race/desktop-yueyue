"""Verify a Nocturne dress and optional fits/rebuilds against frame 21 and each other."""
import hashlib

import bpy
import numpy as np

from materials.check import material


def read(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False)
    scene = bpy.context.scene
    assert scene.frame_current == 21
    return scene


def data(seq, field, n, dtype):
    a = np.empty(len(seq)*n, dtype=dtype)
    seq.foreach_get(field,a)
    assert np.all(np.isfinite(a)), field
    return a


def digest(a):
    return hashlib.sha256(a).digest()


def garment(scene, check):
    graph = bpy.context.evaluated_depsgraph_get()
    base, actual, surfaces = {}, {}, {}
    used, packed = set(), {}
    faces = 0
    for name in ('torso','pelvis_skirt','sleeve.L','sleeve.R'):
        for o in bpy.data.collections['Iris | '+name].objects:
            base[o.name,'world'] = tuple(x for row in o.matrix_world for x in row)
            if o.type == 'EMPTY':
                continue
            ev = o.evaluated_get(graph)
            m = ev.to_mesh()
            geo = o.data if o.type == 'MESH' else m
            base[o.name,'positions'] = digest(data(geo.vertices,'co',3,'f'))
            base[o.name,'topology'] = digest(data(geo.loops,'vertex_index',1,'i'))
            base[o.name,'faces'] = digest(data(geo.polygons,'loop_start',1,'i'))
            actual[o.name] = digest(data(m.vertices,'co',3,'f'))
            if check:
                faces += len(m.polygons)
                slots = data(m.polygons,'material_index',1,'i')
                surfaces[o.name,'faces'] = digest(slots)
                surfaces[o.name,'slots'] = tuple(x.name for x in o.material_slots)
                surfaces[o.name,'corner normals'] = digest(data(m.corner_normals,'vector',3,'f'))
                surfaces[o.name,'render UV'] = tuple(layer.name for layer in m.uv_layers if layer.active_render)
                for layer in m.uv_layers:
                    surfaces[o.name,layer.name] = digest(data(layer.data,'uv',2,'f'))
                for i in np.unique(slots):
                    slot = o.material_slots[int(i)]
                    assert slot.name.startswith('Iris / ') and slot.link == 'DATA', o.name
                    used.add(slot.name)
                    for n in slot.material.node_tree.nodes:
                        if n.type in ('UVMAP','TANGENT') and n.uv_map:
                            assert n.uv_map in m.uv_layers, (o.name,n.uv_map)
                        if n.type == 'ATTRIBUTE':
                            assert n.attribute_name in o, (o.name,n.attribute_name)
                            surfaces[o.name,n.attribute_name] = tuple(o[n.attribute_name])
                        if n.type == 'TEX_IMAGE':
                            im = n.image
                            assert im.packed_file and im.packed_file.size > 0, im.name
                            assert im.colorspace_settings.name == 'Non-Color', im.name
                            if im.name not in packed:
                                packed[im.name] = digest(im.packed_file.data)
            ev.to_mesh_clear()
    assert len(actual) == 67
    if check:
        assert not bpy.data.libraries
        assert scene.camera and scene.world and scene.render.engine == 'CYCLES'
        assert scene.cycles.transparent_max_bounces == 24
        assert (faces, len(used), len(packed)) == (430556, 31, 28)
        assert used == {m.name for m in bpy.data.materials if m.name.startswith('Iris / ')}
        print('Frame',scene.frame_current,scene.name,':',len(actual),'objects,',faces,'faces,',
              len(used),'shaders,',len(packed),'packed maps')
    shaders = {name: material(bpy.data.materials[name]) for name in used}
    return base, actual, surfaces, packed, shaders


def diff(a,b):
    return [k for k in a.keys()|b.keys() if a.get(k) != b.get(k)]


def verify(t12, standalone, *comparisons):
    ref = garment(read(t12), False)
    master = garment(read(standalone), True)
    assert not diff(master[0],ref[0]), diff(master[0],ref[0])
    sleeves = {'Bias bishop.L','Bias bishop.R'}
    assert set(diff(master[1],ref[1])) == sleeves
    for name in sleeves:
        key = bpy.data.objects[name].data.shape_keys.key_blocks['Ease | underneath elbow lace']
        assert key.value == 1
        key.value = 0
    bpy.context.view_layer.update()
    restored = garment(bpy.context.scene, False)
    assert not diff(restored[1],ref[1]), diff(restored[1],ref[1])
    print('T12 geometry, transforms and restored evaluated positions match.')
    for path in comparisons:
        other = garment(read(path),True)
        for label,a,b in zip(('base','posed','surface','image','shader'),master,other):
            delta = diff(a,b)
            assert not delta, (path.name,label,delta)
        print(path.name, 'geometry, evaluated positions, normals, UVs, slots, packed maps and shaders match.')
