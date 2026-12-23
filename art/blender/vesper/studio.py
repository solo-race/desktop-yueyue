"""Product photography, separate from the appendable collections."""
from math import radians, tan

import bpy
from mathutils import Vector

from iris.studio import position
from .form import material


def floor(group, scale):
    mesh = bpy.data.meshes.new('Paper')
    mesh.from_pydata([(x*scale, y*scale, -.00005) for x, y in
                      ((-32,-32), (32,-32), (32,32), (-32,32))], [], [(0, 1, 2, 3)])
    mesh.materials.append(material('Dove', '87818e', .94))
    group.objects.link(bpy.data.objects.new('Ground', mesh))


def frame(scene, shot, width, height, *, lens=105, focus=0., stop=None, level=False):
    # Span at the plane of interest, not distance from the camera. Back up
    # as the lens gets longer; f-stop controls softness, not perspective.
    cam = scene.camera
    x, y, z, span, azimuth, slope = shot
    position(cam, x, y, z, span, azimuth, 0 if level else slope)
    target = Vector((x, y, z))
    data = cam.data
    data.type = 'PERSP'
    data.lens = lens
    data.sensor_fit = 'AUTO'
    data.sensor_width = 36.
    distance = span*lens/data.sensor_width
    cam.location = target + (cam.location-target).normalized()*distance
    # Level the camera and shift the sensor for architectural views. The
    # uprights stay parallel while the tabletop still recedes in depth.
    rise = tan(radians(slope)) if level else 0.
    cam.location.z += rise*distance
    data.shift_y = -rise*lens/data.sensor_width
    data.dof.use_dof = True
    data.dof.focus_distance = distance-focus
    data.dof.aperture_fstop = stop or max(9., 13./span)
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = 'PNG'
    scene.cycles.use_denoising = True
    scene.camera.data.passepartout_alpha = 1.
    for area in bpy.context.screen.areas:
        if area.type == 'VIEW_3D':
            p = area.spaces.active
            p.camera = scene.camera
            p.overlay.show_overlays = False
            p.shading.color_type = 'MATERIAL'
            view = p.region_3d
            view.view_location = shot[:3]
            view.view_distance = shot[3]
            view.view_rotation = scene.camera.rotation_euler.to_quaternion()
            view.view_camera_zoom = 0.
            view.view_perspective = 'CAMERA'


def save(path, selected):
    bpy.context.view_layer.update()
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    selected.select_set(True)
    bpy.context.view_layer.objects.active = selected
    bpy.context.scene.render.filepath = '//renders/'+path.stem+'-'
    if bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True) != {'FINISHED'}:
        raise RuntimeError(f'无法另存 {path}')


def still(scene, folder, label, samples):
    path = folder / (label + '.png')
    scene.cycles.samples = samples
    scene.render.filepath = str(path)
    if bpy.ops.render.render(write_still=True) != {'FINISHED'} or not path.stat().st_size:
        raise RuntimeError(f'无法渲染 {path}')
    return path


def showroom(scene, shot):
    x, y, z, scale, _, _ = shot
    group = bpy.data.collections.new('Studio')
    scene.collection.children.link(group)
    floor(group, scale)
    scene.world = bpy.data.worlds.new('Opal')
    scene.world.color = (.37, .35, .39)
    scene.camera = bpy.data.objects.new('Camera', bpy.data.cameras.new('Camera'))
    group.objects.link(scene.camera)
    for name, dx, dy, dz, power, color in [
            ('Key', -.6, -.8, 1.2, 40, (1., .94, .89)),
            ('Softbox', .8, .9, .6, 46, (1., .98, 1.)),
            ('Fill', .9, -1., .92, 12, (.79, .90, 1.))]:
        data = bpy.data.lights.new(name, 'AREA')
        data.energy = scale**2*power*.76
        data.size = scale
        data.color = color
        ob = bpy.data.objects.new(name, data)
        group.objects.link(ob)
        delta = Vector((dx, dy, dz))*scale
        ob.location = Vector((x, y, z))+delta
        ob.rotation_euler = (-delta).to_track_quat('-Z','Y').to_euler()
    scene.render.engine = 'CYCLES'
    scene.view_settings.view_transform = 'Standard'


def sweep(scene, height):
    """Fade into the original chalk world behind the feet without a horizon."""
    floor(scene.collection, 1)
    ob = scene.objects['Ground']
    ob.location.z = height
    tree = ob.active_material.node_tree
    link = tree.links.new
    geo = tree.nodes.new('ShaderNodeNewGeometry')
    geo.location = (-900, 640)
    distance = tree.nodes.new('ShaderNodeVectorMath')
    distance.location = (-700, 640)
    distance.operation = 'LENGTH'
    link(geo.outputs['Position'], distance.inputs[0])
    fade = tree.nodes.new('ShaderNodeMapRange')
    fade.location = (-510, 640)
    fade.interpolation_type = 'SMOOTHSTEP'
    fade.inputs[1].default_value = 1.05
    fade.inputs[2].default_value = 4.6
    link(distance.outputs['Value'], fade.inputs[0])
    mix = tree.nodes.new('ShaderNodeMixShader')
    mix.location = (120, 460)
    gloss = tree.nodes.new('ShaderNodeBsdfTransparent')
    gloss.location = (-200, 440)
    link(fade.outputs[0], mix.inputs[0])
    link(tree.nodes['Principled BSDF'].outputs[0], mix.inputs[1])
    link(gloss.outputs[0], mix.inputs[2])
    link(mix.outputs[0], tree.nodes['Material Output'].inputs[0])
