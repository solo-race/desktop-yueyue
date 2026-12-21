"""Nocturne's saved studio. Only the garment collections are appended for fitting."""
from math import sin, cos, radians

import bpy
from mathutils import Vector

# World-space target, vertical span (portrait), azimuth, optional elevation.
FRAMES = {
    'look': (0,0,.946,2.02,26,1.95),
    'dress': (0,0,.888,1.195,12,3.55),
}


def position(cam,x,y,z,scale,azimuth,slope=0):
    d = Vector((sin(radians(azimuth)),-cos(radians(azimuth)),0))
    d = d*cos(radians(slope))+Vector((0,0,sin(radians(slope))))
    cam.location = Vector((x,y,z))+5*d
    cam.rotation_euler = (-d).to_track_quat('-Z','Y').to_euler()
    cam.data.ortho_scale = scale


def paper(world):
    """Only the background gets a paper sweep. All light on the dress is scene-linear."""
    t = world.node_tree

    def node(k,label,x,y):
        n = t.nodes.new('ShaderNode'+k)
        n.label = label
        n.location = x,y
        return n

    light = t.nodes['Background']
    light.label = 'Diffuse paper bounce'
    light.location = 160,230
    out = t.nodes['World Output']
    out.location = 720,320
    window = node('TexCoord','Frame',-600,-25)
    channel = node('SeparateXYZ','Height',-375,-25)
    c = node('ValToRGB','Paper sweep',-159,-28)
    c.color_ramp.elements[0].color = (.329,.307,.36,1)
    c.color_ramp.elements[1].color = (.982,.875,.896,1)
    c.color_ramp.interpolation = 'EASE'
    background = node('Background','Backdrop',160,-45)
    path = node('LightPath','Direct sightline',-162,490)
    mixed = node('MixShader','Paper',450,326)
    t.links.new(window.outputs['Window'],channel.inputs[0])
    t.links.new(channel.outputs[1],c.inputs[0])
    t.links.new(c.outputs[0],background.inputs[0])
    t.links.new(path.outputs['Is Camera Ray'],mixed.inputs[0])
    t.links.new(light.outputs[0],mixed.inputs[1])
    t.links.new(background.outputs[0],mixed.inputs[2])
    t.links.new(mixed.outputs[0],out.inputs[0])


def illuminate(s):
    world = bpy.data.worlds.new('Iris | iris')
    s.world = world
    b = world.node_tree.nodes['Background']
    at = Vector((0, 0, 1))
    paper(world)
    b.inputs[0].default_value = (.584,.525,.574,1)
    power = .34
    specs = [
        ('key',370,(1.29,2.02),(-1.41,-1.57,2.9),(1,.935,.90)),
        ('fill',64,(.84,1.99),(1.67,-.97,1.6),(.834,.912,1)),
        ('rim',398,(2.17,.7),(.83,1.72,2.398),(.892,.914,1))]
    b.inputs[1].default_value = power
    for key, energy, size, loc, color in specs:
        ob = s.objects['Study · '+key]
        ob.location = loc
        ob.rotation_euler = (at-ob.location).to_track_quat('-Z','Y').to_euler()
        ob.data.energy = energy
        ob.data.color = color
        ob.data.shape = 'RECTANGLE'
        ob.data.size,ob.data.size_y = size


def setup(s, fitting):
    """Prepare the saved file, including viewport framing and the F12 render."""
    if not fitting:
        data = bpy.data.cameras.new('Iris | Product')
        data.type = 'ORTHO'
        cam = bpy.data.objects.new('Study · fixed orthographic',data)
        s.collection.objects.link(cam)
        s.camera = cam
        for key in ('key','fill','rim'):
            lamp = bpy.data.lights.new(key,'AREA')
            s.collection.objects.link(bpy.data.objects.new('Study · '+key,lamp))
    s.name = 'Iris | Nocturne' + (' · fitting' if fitting else '')
    s['study'] = 'Iris T12 | static cloth and light study | frame 21'
    s.render.engine = 'CYCLES'
    s.render.image_settings.file_format = 'PNG'
    s.render.filepath = '//renders/' + ('look-' if fitting else 'dress-')
    s.render.film_transparent = False
    s.render.resolution_percentage = 100
    s.render.resolution_x,s.render.resolution_y = (1536,2076) if fitting else (1800,1980)
    s.cycles.samples = 96
    s.cycles.use_denoising = True
    s.cycles.max_bounces = 6
    s.cycles.transparent_max_bounces = 24
    s.cycles.preview_samples = 16
    s.cycles.use_preview_denoising = True
    s.view_settings.view_transform = 'AgX'
    s.view_settings.exposure = 0
    illuminate(s)
    framing = FRAMES['look' if fitting else 'dress']
    position(s.camera,*framing)
    s.camera.data.passepartout_alpha = 1
    bpy.context.view_layer.update()
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    first = next(ob for ob in s.objects if ob.name.startswith('I •'))
    first.select_set(True)
    bpy.context.view_layer.objects.active = first
    for a in bpy.context.screen.areas:
        if a.type != 'VIEW_3D':
            continue
        p = a.spaces.active
        p.shading.type = 'MATERIAL'
        p.shading.use_scene_world = True
        p.shading.use_scene_lights = True
        p.overlay.show_overlays = False
        p.show_gizmo = False
        p.camera = s.camera
        r = p.region_3d
        r.view_location = framing[:3]
        r.view_distance = 2.78 if fitting else 1.67
        r.view_rotation = s.camera.rotation_euler.to_quaternion()
        r.view_camera_offset = 0,0
        r.view_camera_zoom = -3
        r.view_perspective = 'CAMERA'
