"""Reed-Shoulder 的输入结构与重开签名。记录形变、连接和内嵌图摘要，不导出图像。"""

import ast
from collections import Counter
import hashlib
import re

import bpy
import numpy as np

from .hair import TAPER, TIP, VEIL, locks, tapers
from .surface import (CAP, DROP, DYE, HEAD, HOLLOW, LIGHT, MASK, QUILLS, SOCKETS, STEM,
                      necks, points)

PIVOT = 'MF | 02  Parted fringe | pivot'
PROP = 'F · 垂帘'
BOW = 'F · 绕睫'
SHIFT = 'H · 眼白配比'
TAIL = 'H · 睫尾'
MAUVE = 'H · 颈光'
REGION = 'H · 颈下'
TONE = 'H · 浅绯'
STONE = 'Study · neutral stone'
FORM = '弧 01 · 颊面与下颌'
LOBE = '弧 02 · 耳廓收束'
GUSSET = '弧 03 · 颏颈转折'
PRINT = '弧 04 · 睫色'
SEAT = '弧 06 · 睫缘'
INK = '弧 · 梅墨.png'
INK_DYE = '弧 · 梅墨染域.png'
FAN = '弧 05 · 翘睫'
QUILL_TONE = '叶面色'
SOFT = '弧 07 · 颊光'
TINT = '弧 · 雪釉'
PORCELAIN = '弧 · 收光'
JAW='弧 08 · 颌底回弯'
GLOW='弧 09 · 颊底透光'
NECK='弧 10 · 颈影'
GLOW_MASK='月弧 · 颌光范围'
COLOR='月弧 · 珠白'
ARC_CONTROLS = (FORM, LOBE, GUSSET, PRINT, FAN, SEAT, SOFT)
JAW_CONTROLS = (JAW, GLOW, NECK, TAPER)
KNOBS=(DROP,STEM,HOLLOW,VEIL,TIP,LIGHT)
OFF=(0.,)*6
ON=(1.,)*6


def fringe(scene):
    found = sorted(scene.objects[PIVOT].children, key=lambda ob: ob.name)
    assert len(found) == 13
    for i, ob in enumerate(found, 1):
        assert ob.name.startswith(f'MF | 02 | {i:02} ') and not ob.modifiers
    return found


def digest(data):
    return hashlib.sha256(data).hexdigest()


def vector_hash(group, attr, width=3):
    data = np.empty(len(group)*width, dtype='f')
    group.foreach_get(attr, data)
    assert np.isfinite(data).all()
    return digest(data)


def shape_data(ob):
    data = ob.data
    keys = data.shape_keys
    blocks = {k.name: [k.relative_key.name, k.value, vector_hash(k.data, 'co')]
              for k in keys.key_blocks}
    drivers = {}
    for fc in keys.animation_data.drivers:
        d = fc.driver
        assert d.is_valid and fc.is_valid
        targets = [[t.id.name, t.data_path] for v in d.variables for t in v.targets]
        drivers[fc.data_path] = [d.type, d.expression if d.type == 'SCRIPTED' else '', targets]
    return {
        'keys': blocks, 'drivers': drivers, 'custom_normals': data.has_custom_normals,
        'normals': vector_hash(data.corner_normals, 'vector'),
        'uv': {layer.name: vector_hash(layer.uv, 'vector', 2) for layer in data.uv_layers},
        'evaluated_normals': vector_hash(
            ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.corner_normals, 'vector'),
        'modifiers': [[m.name, m.type, m.show_render] for m in ob.modifiers],
        'evaluated': digest(points(ob).astype('f')),
    }


def manifest(scene):
    head = scene.objects[HEAD]
    assert head.data.has_custom_normals
    assert not any(d.library or d.is_missing for d in bpy.data.user_map())
    # A local append retains provenance in library_weak_reference (not a link).
    assert all(not lib.users_id for lib in bpy.data.libraries)
    # Compare stored strings: on Linux only blend_paths(absolute=True) rewrites D:/ to /d/.
    paths = Counter(bpy.utils.blend_paths(absolute=False, packed=False))
    weak = Counter(o.library_weak_reference.filepath
                   for o in bpy.data.user_map() if o.library_weak_reference)
    weak.update(lib.filepath for lib in bpy.data.libraries)
    assert paths == weak, "未打包路径与本地追加来源不符"
    images = {}
    for i in bpy.data.images:
        if i.source == 'VIEWER':
            continue
        assert i.packed_file and min(i.size) > 0, i.name
        images[i.name] = [list(i.size), i.colorspace_settings.name, digest(i.packed_file.data)]
    assert {'B · 石榴与藕粉.png', 'B · 色域.png', 'Yueyue · Dyes.png',
            'Yueyue · Garnet.png'} <= images.keys()
    cameras = {o.name: [o.data.ortho_scale, list(o.location), list(o.rotation_euler)]
               for o in scene.objects if o.type == 'CAMERA'}
    area = next(a for a in bpy.context.screen.areas if a.type == 'VIEW_3D')
    space = area.spaces.active
    assert space.shading.type == 'MATERIAL' and space.region_3d.view_perspective == 'CAMERA'
    assert space.camera == scene.camera and bpy.context.view_layer.objects.active == head
    meshes = {m.name: [vector_hash(m.vertices, 'co'), vector_hash(m.corner_normals, 'vector')]
              for m in bpy.data.meshes if m.users}
    return {
        'frame': scene.frame_current, 'camera': scene.camera.name, 'cameras': cameras,
        'objects': sorted(o.name for o in scene.objects), 'meshes': meshes,
        'viewport': [space.shading.type, space.camera.name, space.overlay.show_overlays],
        'controls': {k: head[k] for k in head.keys() if re.match(r'^B\d\d · ', k)},
        'head': shape_data(head), 'cap': shape_data(scene.objects[CAP]),
        'images': images, 'guide': digest(bpy.data.texts['00 · 月月 B'].as_string().encode()),
    }


def snapshot(scene):
    info = manifest(scene)
    head = scene.objects[HEAD]
    info['fringe'] = {ob.name: shape_data(ob) for ob in fringe(scene)}
    info['light'] = {key: head[key] for key in (MAUVE, PROP, SHIFT, TAIL)}
    info['fields'] = {
        ob.name: {k: vector_hash(ob.data.attributes[k].data, 'value', 1)
                  for k in (REGION, TONE)}
        for ob in (head, scene.objects['BaseMesh'])
    }
    tree = bpy.data.materials[STONE].node_tree
    info['lighting'] = sorted([a.from_node.name, a.from_socket.identifier,
                               a.to_node.name, a.to_socket.identifier] for a in tree.links)
    assert all(f.driver.is_valid and f.is_valid for f in tree.animation_data.drivers)
    return info


def report(s,links):
    h = s.objects[HEAD]
    tuft = s.objects[QUILLS]
    p, q = points(h),points(tuft)
    error = max(np.linalg.norm(k['w']@p[k['ids']]-q[k['root']]) for k in links)
    if error>.002:
        raise ValueError(error)
    return float(error)


def trees(s):
    m = s.objects[HEAD].data.materials
    makeup = m[0].node_tree
    yield makeup, PRINT
    yield makeup.nodes['月月 · 眼妆'].node_tree, PRINT
    yield s.objects[QUILLS].data.materials[0].node_tree, FAN
    yield m[3].node_tree, SOFT


def arc_signature(s):
    r = snapshot(s)
    h, tuft = s.objects[HEAD], s.objects[QUILLS]
    vec = vector_hash
    r['arc'] = {k: h[k] for k in ARC_CONTROLS}
    r['tufts'] = shape_data(tuft)
    r['roots'] = ast.literal_eval(tuft['Root map'])
    r['tone'] = vec(tuft.data.color_attributes[QUILL_TONE].data, 'color', 4)
    r['mask'] = vec(h.data.attributes[PORCELAIN].data, 'value', 1)
    r['tint'] = vec(h.data.attributes[TINT].data, 'vector')
    r['graphs'] = []
    for graph, key in trees(s):
        r['graphs'].append(sorted([e.from_node.name, e.from_socket.identifier,
                                    e.to_node.name, e.to_socket.identifier] for e in graph.links))
        assert all(c.is_valid and c.driver.is_valid for c in graph.animation_data.drivers)
        assert abs(graph.nodes[key].outputs[0].default_value - 1.) < 1.e-6
    assert set(r['arc'].values()) == {1.} and len(r['roots']) == 6
    assert len(r['images']) == 35 and {INK, INK_DYE} <= r['images'].keys()
    assert not tuft.hide_render and not tuft.hide_get()
    report(s, r['roots'])
    return r


def cove_signature(s):
    info=arc_signature(s)
    h=s.objects[HEAD]
    info['jaw']={k:h[k] for k in JAW_CONTROLS}
    assert set(info['jaw'].values())=={1.}
    info['tapers']={o.name:shape_data(o) for o in tapers(s)}
    info['glaze']={o.name:[vector_hash(o.data.attributes[GLOW_MASK].data,'value',1),
                           vector_hash(o.data.attributes[COLOR].data,'vector')]
                   for o in (h,s.objects['BaseMesh'])}
    return info


def signature(s):
    data=cove_signature(s)
    h=s.objects[HEAD]
    vec=vector_hash
    data['reed']={k:h[k] for k in KNOBS}
    assert set(data['reed'].values())=={1.}
    data['additional']={ob.name:shape_data(ob)
                        for ob in [*necks(s)[1:],*locks(s)]}
    data['back']={ob.name:[vec(ob.data.attributes[MASK].data,'value',1),
                          vec(ob.data.attributes[DYE].data,'vector')] for ob in necks(s)[:2]}
    data['anchors']={k:list(s.objects[k].matrix_world.translation) for k in SOCKETS}
    data['positions']={o.name:digest(points(o).astype('f'))
                       for o in s.objects if o.type=='MESH'}
    return data
