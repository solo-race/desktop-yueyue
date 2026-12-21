"""Build three editable, standalone Cycles cloth sheets in a blank Blender session."""
from math import pi

import bpy
from mathutils import Vector
import numpy as np

from ..recipe import Library


SHEETS = ((
    'twill', 'duchesse', 'velvet', 'jacquard',
    'lawn', 'georgette', 'batiste', 'organza',
    'twill / mineral', 'duchesse / mineral', 'flower_band', 'bobbin_lace',
), (
    'broadcloth', 'lining', 'dense_velvet', 'velvet_band',
    'satin', 'faille', 'satin_reverse', 'tucked_silk',
    'turned_hem', 'backstitch', 'picot', 'floss',
), (
    'corded_silk', 'soutache', 'piping',
    'silver', 'beaded_silver', 'pearl',
    'foil', 'cabochon', 'reverse',
))


def diamond():
    """A new point-paper card, not a readback from any dress."""
    y, x = (np.indices((512, 512)) + .5) / 512 - .5
    d = abs(x) + abs(y)
    edge = np.minimum(d, 1 - d)
    petal = (abs(x * y) < .004) & (d < .206)
    return ((abs(edge - .31) < .012) | (abs(edge - .39) < .023) | petal).astype(float)


def library():
    book = Library()
    mats = {k: book.fabric(k) for k in book.presets['cloth']}
    mats.update({k: book.notion(k) for k in book.presets['notions']})
    mats['jacquard'] = book.jacquard(diamond(), name='jacquard')
    mats['reverse'] = book.open_reverse()
    for preset in ('twill', 'duchesse'):
        name = preset + ' / mineral'
        mats[name] = book.fabric(preset, name=name, rgb=(.026, .093, .106))
    for key, mat in mats.items():
        mat.use_fake_user = True
        mat.asset_mark()
        mat.asset_data.tags.new('Notion' if key in book.presets['notions'] else 'Textile')
        # Keep the appendable assets self-describing even outside this repository.
        pins = {node.uv_map for node in mat.node_tree.nodes
                if node.type in ('UVMAP', 'TANGENT') and node.uv_map}
        attrs = {node.attribute_name for node in mat.node_tree.nodes if node.type == 'ATTRIBUTE'}
        requirements = []
        if 'Warp' in pins:
            requirements.append('Warp: 49 mm repeat' if mat is mats['jacquard'] else 'Warp: 40 mm repeat')
        requirements.extend('UV: ' + k for k in sorted(pins - {'Warp'}))
        requirements.extend('Object: ' + k for k in sorted(attrs))
        mat.asset_data.description = 'Cycles. ' + ('; '.join(requirements) or 'No UV required.')
    if set(mats) != {key for page in SHEETS for key in page}:
        raise ValueError("Uncatalogued textile")
    return mats


def swatch(scene, name, mat, x, z):
    """Same folds at every station. Arc length rather than projected width sets thread pitch."""
    nx, ny = 144, 48
    t, u = np.indices((ny + 1, nx + 1)) / np.array([ny, nx])[:, None, None]
    a = 2 * pi * (2.3 * u + .054 * t * np.sin(2 * pi * u) - .055 * t)
    y = (.0051 + .0052 * t) * (np.sin(a) + .27 * np.sin(2 * a - 1.2))
    p = np.stack([.116 * (u - .5), y, -.079 * t + .25 * y * t], axis=-1)
    if name in ('corded_silk', 'soutache', 'piping'):
        # Ribbed bindings. One turn of V around each roll.
        p[:, :, 1] = -.004 * np.cos(2 * pi * 3 * t)
        p[:, :, 2] = -.079 * t + .008 * np.sin(2 * pi * u)
    if name in ('silver', 'beaded_silver', 'pearl', 'cabochon', 'foil'):
        # One polished dome; a near-flat recess for the foil.
        r = .032 * (.0001 + t)
        p = np.stack([r * np.cos(2 * pi * u),
                      -(.002 if name == 'foil' else .025) * np.sqrt(1 - t**2),
                      r * np.sin(2 * pi * u) - .039], axis=-1)
    ids = np.arange((nx + 1) * (ny + 1)).reshape(ny + 1, nx + 1)
    faces = np.stack([ids[:-1, :-1], ids[1:, :-1], ids[1:, 1:], ids[:-1, 1:]], 2)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(p.reshape(-1, 3).tolist(), [], faces.reshape(-1, 4).tolist())
    mesh.polygons.foreach_set('use_smooth', np.ones(nx * ny, dtype=bool))
    mesh.materials.append(mat)

    def chart(label, across, down):
        coords = np.stack([across, down], -1).reshape(-1, 2)
        uv = mesh.uv_layers.new(name=label)
        uv.data.foreach_set('uv', coords[faces.ravel()].astype('f').ravel())

    arc = np.linalg.norm(np.diff(p, axis=1), axis=2).mean(0)
    across = np.broadcast_to(np.r_[0., arc.cumsum()], t.shape)
    pitch = .049 if name == 'jacquard' else .04
    chart('Warp', across / pitch, .079 * t / pitch)
    if name in ('organza', 'flower_band', 'velvet_band'):
        chart('Selvedge', across / (.037 if name == 'organza' else .064), t * 3)
    elif name in ('bobbin_lace', 'turned_hem'):
        chart('Hem', across / (.019 if name == 'bobbin_lace' else .032), t * 5)
    elif name == 'backstitch':
        chart('Seam', across / .04, t * 10)
    elif name == 'picot':
        chart('Braid', across / .004, t * 14)
    elif name == 'tucked_silk':
        chart('Tucks', across / .015, .079 * t / .032)
    elif name == 'foil':
        chart('Foil', .5 + p[:, :, 0] / .064, .5 + (p[:, :, 2] + .039) / .064)
    elif name == 'beaded_silver':
        chart('Chase', u * 48, t * 3)
    cord = name in ('corded_silk', 'soutache')
    if cord:
        chart('UVMap', u, 3 * t)
    mesh.uv_layers['UVMap' if cord else 'Warp'].active_render = True
    mesh.update()
    ob = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(ob)
    ob.location = x, 0, z
    if cord:
        ob['Textile_repeat'] = [9., 2., 1.] if name == 'corded_silk' else [15., 1., 1.]


def label(scene, ink, text, x, z, size):
    data = bpy.data.curves.new(text, 'FONT')
    data.body = text
    data.size = size
    data.align_x = 'CENTER'
    data.materials.append(ink)
    ob = bpy.data.objects.new(text, data)
    scene.collection.objects.link(ob)
    ob.location = x, .01593, z
    ob.rotation_euler.x = pi / 2


def studio(scene):
    scene.world = bpy.data.worlds.new('Paper')
    scene.world.node_tree.nodes['Background'].inputs[0].default_value = (.57, .54, .52, 1)
    scene.world.node_tree.nodes['Background'].inputs[1].default_value = .56
    for key, loc, size, energy in [('Key', (-.99, -.89, .225), .76, 76),
                                   ('Edge', (.8, -.3, .17), .5, 28)]:
        light = bpy.data.lights.new(key, 'AREA')
        light.energy, light.size = energy, size
        ob = bpy.data.objects.new(key, light)
        scene.collection.objects.link(ob)
        ob.location = loc
        ob.rotation_euler = (-Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    cam = bpy.data.objects.new('Textiles', bpy.data.cameras.new('Textiles'))
    scene.collection.objects.link(cam)
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = .575
    cam.location = (0, -1.5, 0)
    cam.rotation_euler.x = pi / 2
    scene.camera = cam
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.render.filepath = '//samples-'
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.compression = 80
    scene.render.resolution_x, scene.render.resolution_y = 1536, 1024
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = 'AgX'
    for area in bpy.context.screen.areas:
        if area.type == 'VIEW_3D':
            view = area.spaces.active
            view.overlay.show_overlays = False
            view.shading.type = 'MATERIAL'
            view.shading.use_scene_lights = view.shading.use_scene_world = True
            view.camera = cam
            view.region_3d.view_perspective = 'CAMERA'
            view.region_3d.view_distance = .85


def samples(scene, page, mats, ink):
    keys = SHEETS[page]
    label(scene, ink, f'T E X T I L E S      /      0{page+1}', 0, .163, .016)
    cols = len(keys) // 3
    for i, name in enumerate(keys):
        x = (i % cols - (cols - 1) / 2) * (.137 if cols == 4 else .169)
        z = .143 - (i // cols) * .112
        swatch(scene, name, mats[name], x, z)
        title = 'Open Reverse' if name == 'reverse' else name.replace('_', ' ').title()
        label(scene, ink, f'{12*page+i+1:02d}    {title}', x, z - .096, .010)
        if name == 'reverse':
            label(scene, ink, 'TRANSPARENT', x, z - .042, .008)


def build(inputs, out):
    if not bpy.app.background or bpy.data.filepath:
        raise RuntimeError('Start a blank background session, not a model')
    target = out / 'Textiles.blend'
    if target.exists():
        raise FileExistsError(target)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    # Match the headless worker: no thumbnail write outside this new directory.
    bpy.context.preferences.filepaths.file_preview_type = 'NONE'
    scene = bpy.context.scene
    scene.name = 'Textiles'
    mats = library()
    studio(scene)
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, .016, 0), rotation=(pi / 2, 0, 0))
    paper = bpy.data.materials.new('Paper')
    paper.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (.698, .661, .632, 1)
    bpy.context.object.data.materials.append(paper)
    bpy.context.object.select_set(False)
    ink = bpy.data.materials.new('Ink')
    ink.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (.031, .018, .032, 1)
    # Scenes share the same paper and light rig; no animation or scene scripts.
    pages = [scene] + [scene.copy() for _ in SHEETS[1:]]
    for i, page in enumerate(pages):
        page.name = f'Samples-{i+1:02d}'
        page.use_fake_user = True  # no window owns the secondary sheets in background mode
        samples(page, i, mats, ink)
        page.render.filepath = '//' + page.name + '-'
    first = scene.objects['twill']
    first.select_set(True)
    bpy.context.view_layer.objects.active = first
    bpy.ops.wm.save_as_mainfile(filepath=str(target), compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(target), use_scripts=False)
    assert len(bpy.data.scenes) == len(SHEETS) and not bpy.data.libraries
    assert sum(m.name.startswith('Textile / ') for m in bpy.data.materials) == 33
    assert sum(bool(i.packed_file) for i in bpy.data.images) == 19
