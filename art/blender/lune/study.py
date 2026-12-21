"""Append the standalone Lune candidate to a fresh C+ Iris studio fit (Blender 5.3)."""
from math import radians

import bpy
import numpy as np
from mathutils import Vector

from iris import check_fabric, studio
from .check import check, require_fit
from .recipe import POSE, knit, stocking
from .recipe.form import mesh_mm


LOOK = (0, 0, .915, 2.015, 14, 1.2)


def append_lune(scene, candidate, grade):
    with bpy.data.libraries.load(str(candidate), link=False) as (src, dst):
        if src.scenes != ['Lune'] or 'Lune' not in src.collections or len(src.objects) != 41:
            raise ValueError('Expected the standalone k1-c-lune candidate, not a fitting')
        dst.collections = ['Lune']
    group, = dst.collections
    # Blender retains a transient library record after append; check actual ID owners.
    if (group.get('body_pose') != POSE['BaseMesh'] or any(block.library for block in bpy.data.user_map())
            or sum(o.type == 'MESH' for o in group.all_objects) != 40):
        raise ValueError('Incomplete or incompatible Lune collection')
    control = group.objects['Lune | elastic']
    if (control['take_up'] != stocking.TAKE_UP
            or control['optical_depth'] != knit.DEPTH[knit.DEFAULT_GRADE]):
        raise ValueError('Start with the unmodified Lune candidate')
    scene.collection.children.link(group)
    control['optical_depth'] = knit.DEPTH[grade]
    control.update_tag()
    return control


def mask_legs(body):
    # The transition is hidden inside the skirt. All original vertices remain.
    points, _ = mesh_mm(body)
    hidden = body.vertex_groups.new(name='Lune | beneath skirt')
    hidden.add(np.flatnonzero(points[:, 2] < 600).tolist(), 1., 'REPLACE')
    mask = body.modifiers.new('Lune | static fitting', 'MASK')
    mask.vertex_group = hidden.name
    mask.invert_vertex_group = True


def studio_bounce(scene):
    """Two low cards for the hem shadow. Hide this collection to see Iris alone."""
    group = bpy.data.collections.new('Lune | bounce')
    scene.collection.children.link(group)
    for name, loc, target, size, watts, rgb in [
        ('Blush', (.4,-.605,.19), (.064,-.03,.416), (.425,.44), 1.03545, (1,.953,.958)),
        ('Pearl', (-.51,-.552,.136), (-.048,-.03,.439), (.382,.40), .93015, (.9,.937,1)),
    ]:
        light = bpy.data.lights.new('Lune | '+name, 'AREA')
        light.shape = 'RECTANGLE'
        light.size, light.size_y = size
        light.spread = radians(62)
        light.energy, light.color = watts, rgb
        ob = bpy.data.objects.new(light.name, light)
        group.objects.link(ob)
        ob.location = loc
        ob.rotation_euler = (Vector(target)-ob.location).to_track_quat('-Z','Y').to_euler()


def _fit(inputs, out, grade):
    source = out / 'IrisNocturne-fit.blend'
    candidate = out / 'Lune-shoes.blend'
    path = out / 'Lune.blend'
    if path.exists():
        raise FileExistsError(path)
    bpy.ops.wm.open_mainfile(filepath=str(source), use_scripts=False)
    scene = bpy.context.scene
    require_fit(scene)
    control = append_lune(scene, candidate.resolve(strict=True), grade)
    mask_legs(scene.objects['BaseMesh'])
    studio_bounce(scene)
    scene.name = 'Lune | Nocturne · fitting'
    scene['study'] = 'K1 C + Crescent 05 / Voile / Iris T12 Nocturne. Local static fitting, frame 21 only.'
    scene.render.filepath = '//renders/Lune-'
    studio.position(scene.camera, *LOOK)
    bpy.context.view_layer.update()
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    control.select_set(True)
    bpy.context.view_layer.objects.active = control
    for area in bpy.context.screen.areas:
        if area.type == 'VIEW_3D':
            view = area.spaces.active.region_3d
            view.view_location = LOOK[:3]
            view.view_rotation = scene.camera.rotation_euler.to_quaternion()
            view.view_perspective = 'CAMERA'
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False)
    check(source, grade, candidate)
    check_fabric.verify(inputs['t12'], out / 'IrisNocturne.blend', path)


def build(inputs, out):
    _fit(inputs, out, knit.DEFAULT_GRADE)


def air(inputs, out):
    _fit(inputs, out, 'air')


def smoke(inputs, out):
    _fit(inputs, out, 'smoke')


def ink(inputs, out):
    _fit(inputs, out, 'ink')
