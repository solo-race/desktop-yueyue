"""Fresh Reed × Lune fitting, then a live model and separate, frozen interaction studies."""
from hashlib import sha256
import json

import bpy

from lune.check import check_standalone
from lune.recipe import knit
from lune.study import append_lune, mask_legs, studio_bounce
from reed import opened
from reed.stage import Stage
from . import horns, layout, porcelain, sitting, studio


def dress(reed, lune):
    scene = opened(reed)
    body = scene.objects['BaseMesh']
    porcelain.arms(body)
    append_lune(scene, lune, knit.DEFAULT_GRADE)
    mask_legs(body)
    studio_bounce(scene)
    horns.fit(scene)
    return scene


def stage_for(source):
    source.objects['Ground'].hide_render = True
    return Stage(source)


def snapshot(source):
    # No live stage objects, modifiers or links to the rig in the new scene.
    # Keep point and corner attributes, including the hair's UVs and dye fields.
    scene = bpy.data.scenes.new('Vesper')
    scene.world = source.world
    scene.render.engine = 'CYCLES'
    scene.view_settings.view_transform = 'Standard'
    scene.cycles.transparent_max_bounces = source.cycles.transparent_max_bounces
    scene.cycles.max_bounces = source.cycles.max_bounces
    group = bpy.data.collections.new('Vesper | Yueyue')
    scene.collection.children.link(group)
    root = bpy.data.objects.new(group.name, None)
    root.empty_display_size = .1
    group.objects.link(root)
    graph = bpy.context.evaluated_depsgraph_get()
    copies = {}
    for ob in source.objects:
        if ob.hide_render:
            continue
        if ob.type == 'LIGHT':
            scene.collection.objects.link(ob)
        if ob.type != 'MESH':
            continue
        live = ob.evaluated_get(graph)
        mesh = bpy.data.meshes.new_from_object(live, preserve_all_data_layers=True, depsgraph=graph)
        mesh.transform(live.matrix_world)
        new = copies[ob] = bpy.data.objects.new('Y / '+ob.name.removeprefix('Stage | '), mesh)
        group.objects.link(new)
        new.parent = root
    return scene, root, copies


def detach(source, scene):
    # Bake the evaluated shader controls before disposing of their source.
    for mat in bpy.data.materials:
        tree = mat.node_tree
        if tree and tree.animation_data:
            tree.animation_data_clear()
    bpy.context.window.scene = scene
    discarded = set(source.objects) - set(scene.objects)
    bpy.data.scenes.remove(source)
    bpy.data.batch_remove(discarded)
    bpy.data.texts.remove(bpy.data.texts['00 · 月月 B'])
    bpy.data.orphans_purge(do_recursive=True)
    bpy.context.view_layer.update()


def set_up(scene, name, shot, width, height, **optics):
    scene.name = 'Vesper | '+name
    scene.camera = bpy.data.objects.new(scene.name, bpy.data.cameras.new(scene.name))
    scene.collection.objects.link(scene.camera)
    studio.sweep(scene, -.0188 if name == 'Yueyue' else 0.)
    studio.frame(scene, shot, width, height, **optics)
    scene.cycles.samples = 32


def build(inputs, out):
    reed = out / 'Crescent-Arc-Reed-Shoulder.blend'
    report = json.loads((out / 'check.json').read_bytes())
    if sha256(reed.read_bytes()).hexdigest() != report['sha256']:
        raise ValueError('需要已重开校验的 Reed-Shoulder 候选')
    lune = out / 'Lune-shoes.blend'
    check_standalone(opened(lune))
    scene = dress(reed, lune)
    set_up(scene, 'Yueyue', (0, 0, .986, 2.31, 17, 3), 1280, 1800, focus=.1)
    scene['study'] = 'Vesper · fitted horns / Reed × Lune. Frame 21 only.'
    model = out / 'Yueyue.blend'
    studio.save(model, scene.objects['Vesper | horns'])
    for path, mode, shot, width in [
            (out / 'Rest.blend', 'rest', (0, -.087, .761, 2.03, 36, 9), 1280),
            # The reader already inclines her face 35°. Keep the two eyes
            # clear of the fringe; reserve the high angle for the page detail.
            (out / 'Read.blend', 'read', (.04, -.51, .706, 2.29, -18.5, 6), 1800),
            (out / 'Work.blend', 'work', (0, -.365, .638, 2.64, -62, 18), 1800)]:
        source = opened(model)
        sitting.pose(stage_for(source), mode)
        scene, root, _ = snapshot(source)
        detach(source, scene)
        layout.place(mode)
        set_up(scene, path.stem, shot, width, 1600, lens=125, level=True)
        scene['study'] = 'Vesper · '+mode+' / static fitting, not a rig.'
        studio.save(path, root)
