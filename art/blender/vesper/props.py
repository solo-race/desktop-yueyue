"""Build each piece from an empty file; reopen it before recording dimensions."""
import json

import bpy
import numpy as np

from . import layout, studio

SHOTS = {
    'Chair': (0, .127, .65, 1.88, 31, 12),
    'Desk': (0, 0, .35, 2.14, -148, 24),
    'Tower': (0, 0, .186, .65, 147, 16),
    'Monitor': (0, 0, .23, .66, 157, 12),
    'Keyboard': (0, 0, .016, .502, 162, 49),
    'Mouse': (0, 0, .022, .151, 136, 37),
    'Book': (0, 0, .016, .436, 158, 56),
    'Volume': (0, 0, .016, .313, 156, 52),
}
DETAILS = {
    'Desk': [('Stone', (.649, .339, .643, .131, 161, 9)),
             ('Pull', (.64, .284, .644, .396, 151, 17)),
             ('Top', (.59, .04, .719, .738, 140, 46))],
    'Chair': [('Stile', (.233, .41, .978, .624, 38, 12))],
}


def inspect(path, name):
    bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False)
    group = bpy.data.collections['Vesper | '+name]
    root = group.objects[group.name]
    assert root.location.length == 0 and group.asset_data and group.preview.image_size[0]
    assert not bpy.data.libraries and not any(img.filepath for img in bpy.data.images)
    graph = bpy.context.evaluated_depsgraph_get()
    marks, points = {}, []
    for ob in group.objects:
        if ob == root:
            continue
        assert ob.parent == root
        if ob.type == 'EMPTY':
            marks[ob['contact']] = [round(v*1000, 3) for v in ob.location]
            continue
        live = ob.evaluated_get(graph)
        mesh = live.to_mesh()
        assert not mesh.validate(), ob.name
        points.extend(live.matrix_world @ v.co for v in mesh.vertices)
        live.to_mesh_clear()
    mm = np.asarray(points, dtype=float)*1000
    assert np.isfinite(mm).all() and abs(mm[:, 2].min()) < .01 and marks
    return dict(file=path.name, collection=group.name, contacts=marks,
                min=mm.min(0).round(3).tolist(), max=mm.max(0).round(3).tolist())


def build(inputs, out):
    paths = [out / 'Chair.blend', out / 'Desk.blend', out / 'Tower.blend',
             out / 'Monitor.blend', out / 'Keyboard.blend', out / 'Mouse.blend',
             out / 'Book.blend', out / 'Volume.blend']
    preview = out.joinpath('preview')
    preview.mkdir()
    assets, stills = {}, []
    assert layout.PROPS.keys() == SHOTS.keys() == {p.stem for p in paths}
    for path in paths:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        name = path.stem
        kit = layout.create(name)
        scene.name = kit.group.name
        studio.showroom(scene, SHOTS[name])
        upright = name in ('Chair', 'Desk', 'Monitor', 'Tower')
        size = 1600 if name in ('Keyboard', 'Book') else 1200
        studio.frame(scene, SHOTS[name], size, size, level=upright, lens=125 if upright else 105)
        if name in ('Volume', 'Book'):
            scene.view_settings.exposure = -.85
        png = studio.still(scene, preview, name, 24 if size == 1600 else 16)
        stills.append(png.name)
        with bpy.context.temp_override(id=kit.group):
            bpy.ops.ed.lib_id_load_custom_preview(filepath=str(png))
        studio.save(path, kit.root)
        assets[name] = inspect(path, name)
        # Use the reopened material graphs; keep the saved asset camera full-length.
        for label, shot in DETAILS.get(name, ()):
            scene = bpy.context.scene
            studio.frame(scene, shot, 1080, 1080, lens=125)
            stills.append(studio.still(scene, preview, label, 24).name)
    manifest = dict(units='mm', forward=[0, -1, 0], assets=assets, layouts=layout.LAYOUT, stills=stills)
    (out / 'props.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
