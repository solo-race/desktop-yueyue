"""Static frame-21 fitting of Nocturne and Voile on C+."""
import bpy
import numpy as np

from contour import require_files
from . import studio, check_fabric


def open_study(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False)
    require_files()
    scene = bpy.context.scene
    scene.frame_set(21)
    body = scene.objects['BaseMesh'].evaluated_get(bpy.context.evaluated_depsgraph_get())
    return np.array([body.matrix_world@v.co for v in body.data.vertices])


def build(inputs, out):
    target = out / 'IrisNocturne-fit.blend'
    if target.exists():
        raise FileExistsError(target)
    dress = out / 'IrisNocturne.blend'
    points = open_study(inputs['contour'])
    face_points = open_study(inputs['crescent'])
    if not np.array_equal(points, face_points):
        raise ValueError('Body C and face study do not match')
    s = bpy.context.scene
    for path in [inputs['voile'], dress]:
        with bpy.data.libraries.load(str(path), link=False) as (src, dst):
            dst.collections = src.collections
        children = {child for c in dst.collections for child in c.children}
        for c in dst.collections:
            if c not in children:
                s.collection.children.link(c)

    s.frame_set(21)
    s.camera.data.shift_y = 0
    for ob in s.objects:
        if ob.name in ('BaseMesh','Gunner.Head'):
            for slot in ob.material_slots:
                if 'neutral stone' in slot.name:
                    slot.material.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value = (.96,.68,.63,1)
    studio.setup(s, fitting=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(target), compress=True)
    check_fabric.verify(inputs['t12'], dress, target)
