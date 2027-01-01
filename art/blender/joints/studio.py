"""Common arm-only Cycles studio. Object material override, not retouching."""
from math import sin, cos, radians
from mathutils import Vector, Matrix
import numpy as np
import bpy
from .model import update, world

MATTE = "J2 | arm window"
FAR = "J2 | near arm only"
DETAIL = 'J2 | elbow isolation'
BASE = "J2 | below frame"
CAMERA = "J2 | equal scale"
# label: center (world mm), azimuth from -Y, elevation, width & height in mm.
# All variants use the very same object transforms. No subject tracking.
VIEWS = {
    'front': ((260,0,1085), 0,0,440,640),
}


def group(body,name,values,viewport,render):
    vg = body.vertex_groups.new(name=name)
    for i in np.flatnonzero(values>0):
        vg.add([int(i)],float(values[i]),'REPLACE')
    md = body.modifiers.new(name,'MASK')
    md.vertex_group = vg.name
    md.use_smooth = True
    md.threshold = .5
    md.show_viewport, md.show_render = viewport, render


def mask(body,bind):
    # Same material coordinates for 4D, A1, J2 (even across pose changes).
    x,y,z = bind.T
    from .surface import ramp
    out = ramp(68,204,abs(x))
    front = ramp(-18,-92,y)
    collar = 1304-93*out*(1-.8*front)
    d = np.maximum(z-collar,abs(x)-213)
    assert (d[(abs(x)<135)&(z<1256)]<0).all()
    assert (d[abs(x)>240]>0).all()
    group(body,DETAIL,np.clip(.5+.001*(x-224),0,1),False,False)
    group(body,MATTE,np.clip(.5+.002*d,0,1),True,False)
    group(body,BASE,np.clip(.5+.002*(z-680),0,1),False,True)
    group(body,FAR,np.clip(.5+.001*(x+151),0,1),False,False)
    mat=bpy.data.materials.new('J2 | warm plaster and opaque slate')
    mat.diffuse_color=(.64,.465,.374,1)
    nodes,links=mat.node_tree.nodes,mat.node_tree.links
    nodes.clear()
    def add(kind,x,y):
        node=nodes.new('ShaderNode'+kind)
        node.location=x,y
        return node
    att=add('Attribute',-710,340)
    att.attribute_name=MATTE
    test=add('Math',-440,340)
    test.operation='LESS_THAN'
    test.inputs[1].default_value=.5
    links.new(att.outputs['Fac'],test.inputs[0])
    factor=add('Math',-186,340)
    factor.operation='MULTIPLY'
    links.new(add('LightPath',-440,0).outputs['Is Camera Ray'],factor.inputs[0])
    links.new(test.outputs[0],factor.inputs[1])
    matte=add('Emission',-36,-354)
    matte.inputs[0].default_value=(.128,.15,.19,1)
    plaster=add('BsdfPrincipled',-150,80)
    plaster.inputs['Base Color'].default_value=mat.diffuse_color
    plaster.inputs['Roughness'].default_value=.59
    swap=add('MixShader',220,210)
    links.new(factor.outputs[0],swap.inputs[0])
    links.new(plaster.outputs[0],swap.inputs[1])
    links.new(matte.outputs[0],swap.inputs[2])
    links.new(swap.outputs[0],add('OutputMaterial',460,210).inputs[0])
    for slot in body.material_slots:
        slot.link='OBJECT'
        slot.material=mat


def studio(body,bind=None):
    """Use the same environment, key, fill, rim and shader on all samples."""
    sc=bpy.context.scene
    for obj in sc.objects:
        if obj.type in {'MESH','CURVE','SURFACE','FONT','LIGHT','VOLUME'} and obj!=body:
            obj.hide_render=obj.hide_viewport=True
    for md in body.modifiers:
        if md.type=='MASK':
            md.show_render=md.show_viewport=False
    mask(body,world(body) if bind is None else bind)
    sc.world=bpy.data.worlds.new("J2 | soft dome")
    bg=sc.world.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value=(.68,.77,1.,1)
    bg.inputs['Strength'].default_value=.25
    for tag,pos,energy,hue,size in (
            ('key',(.65,-1.34,2.57),68,(1.,.949,.88),1.05),
            ('rim',(.87,1.25,2.05),47,(.87,.95,1),.81),
            ('fill',(-.93,-.43,1.18),19,(.85,.9,1.),1.22)):
        name='J2 | '+tag
        lamp=bpy.data.lights.new(name,'AREA')
        lamp.shape='DISK'
        lamp.color=hue
        lamp.size=size
        lamp.energy=energy*.43
        o=bpy.data.objects.new(name,lamp)
        sc.collection.objects.link(o)
        o.location=pos
        o.rotation_euler=(Vector((.2,0,1.2))-o.location).to_track_quat('-Z','Y').to_euler()
    cam=bpy.data.objects.new(CAMERA,bpy.data.cameras.new(CAMERA))
    sc.collection.objects.link(cam)
    cam.data.type='ORTHO'
    sc.camera=cam
    sc.render.engine='CYCLES'
    sc.cycles.device='CPU'
    sc.cycles.max_bounces=4
    sc.cycles.diffuse_bounces=2
    sc.cycles.samples=24
    sc.cycles.use_denoising=True
    sc.cycles.use_adaptive_sampling=False
    sc.render.film_transparent=True
    sc.render.image_settings.file_format='PNG'
    sc.render.image_settings.color_mode='RGBA'
    sc.render.image_settings.color_depth='8'
    sc.render.resolution_percentage=100
    sc.render.use_border=False
    sc.render.filepath='//J2-preview-'
    assert sc.view_settings.view_transform=='Standard' and sc.view_settings.exposure==0
    assert not sc.render.use_compositing and sc.view_settings.gamma==1
    frame('front',1.5)
    for area in bpy.context.screen.areas:
        if area.type=='VIEW_3D':
            v=area.spaces.active
            v.camera=cam
            v.shading.type="SOLID"
            v.shading.color_type="MATERIAL"
            v.shading.show_object_outline=False
            v.region_3d.view_perspective='CAMERA'
            v.region_3d.view_camera_zoom=4.
            v.overlay.show_overlays=False
    update()
    return sc


def frame(label,px):
    sc=bpy.context.scene
    cam=sc.camera
    assert cam.name==CAMERA
    body=sc.objects['BaseMesh']
    for md in body.modifiers:
        if md.type=='MASK':
            md.show_render=(md.name==BASE or
                (md.name==FAR and label not in ('cross','left','right')) or
                (md.name==DETAIL and (label.startswith('elbow') or label in ('hinge','sulcus','ulna'))))
    pos,az,el,w,h=VIEWS[label]
    a,e=radians(az),radians(el)
    d=Vector((sin(a)*cos(e),-cos(a)*cos(e),sin(e)))
    cam.location=.001*Vector(pos)+3*d
    cam.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler()
    cam.data.ortho_scale=.001*max(w,h)
    sc.render.resolution_x=round(w*px)
    sc.render.resolution_y=round(h*px)
    update()
