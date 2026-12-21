"""Build a standalone local Lune collection on the evaluated C+ at frame 21.

The fitted leg surfaces are K1 derivatives, not a distributable shoe library.
"""
import hashlib
from pathlib import Path

import bpy
import numpy as np

from materials.recipe import Library
from . import finish, knit, last, stocking
from .form import mesh_mm


FRAME = 21
STONE = (.96, .68, .63, 1)  # The warm neutral in iris/fit.py.
POSE = {
    'Gunner.Head': '4857b779b4bcbb1e1ee357cdbece3b99475f0b5af38517a569e1ee22de8656b1',
    'BaseMesh': 'ecc62914f666466f549972bddde6508ccedf062bfb4905412139a48d1c00d024',
}


def require_pose(scene):
    """Match the original posed points to 0.01 mm, not the filename of an Iris fitting."""
    if scene.frame_current != FRAME:
        raise ValueError('Expected the standing pose at frame 21')
    graph = bpy.context.evaluated_depsgraph_get()
    for name, pin in POSE.items():
        ev = scene.objects[name].evaluated_get(graph)
        xyz = np.array([ev.matrix_world @ v.co for v in ev.data.vertices], dtype='f')
        if hashlib.sha256(np.rint(xyz*1e5).astype('<i4').tobytes()).hexdigest() != pin:
            raise ValueError('Expected K1 C with Crescent 05: '+name)


def build(inputs, out):
    from ..check import check_standalone

    path = out / 'Lune-shoes.blend'
    if path.exists():
        raise FileExistsError(path)
    face = inputs['crescent']
    bpy.ops.wm.open_mainfile(filepath=str(face), use_scripts=False)
    scene = bpy.context.scene
    if (not bpy.app.background or len(bpy.data.scenes) != 1
            or Path(bpy.data.filepath).resolve() != face.resolve()):
        raise ValueError('Build Lune in background mode from the C+ checkpoint')
    scene.frame_set(FRAME)
    require_pose(scene)
    template = [*scene.objects, *bpy.data.collections, *bpy.data.palettes]
    body = scene.objects['BaseMesh']
    stone = body.data.materials[0].copy()
    stone.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = STONE

    group = bpy.data.collections.new('Lune')
    group['body_pose'] = POSE['BaseMesh']
    scene.collection.children.link(group)
    lib = Library('Lune')
    feet = stocking.fit(group, mesh_mm(body), knit.fabrics(lib, stone), stone)
    last.pair(group, feet, finish.leather(lib))

    # Drop just the template IDs in this worker. The rig collection and paint
    # palette have fake users; unlinking the scene alone would retain them.
    scene.name = 'Lune'
    scene.frame_start = scene.frame_end = FRAME
    scene.render.filepath = '//renders/Lune-'
    scene.world = None
    scene.id_properties_clear()
    bpy.data.batch_remove(ids=template)
    bpy.data.orphans_purge(do_recursive=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False)
    check_standalone(bpy.context.scene)
