"""Reed · meadow 颈线、颏下与短颈；sand 耳后色场。"""

import bpy
import numpy as np

HEAD = 'Gunner.Head'
CAP = 'Yueyue · lid return'
QUILLS = '弧 · 霜翎'
SOCKETS = ('Socket.hair_back_upper.hair_root', 'Socket.hair_bangs.bangs_root')
DROP='弧 12 · 短颈'
STEM='弧 13 · 颈线'
HOLLOW='弧 14 · 颏下'
GUIDE='Neck | posed normal guide'
# Grid units. Frontal distance to the top of the actual pin at x=0 is 67.86.
LOWER=3.39
LIGHT='弧 17 · 耳后'
MASK='苇 · 颈后场'
DYE='苇 · 耳后色'


def points(ob):
    live = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return np.array([live.matrix_world @ v.co for v in live.data.vertices], float) * 1000


def xyz(v):
    return np.asarray(v, float).round(5).tolist()


def painted(mesh, points, piece, z):
    # Pupil center is 2.65 mm below the iris in the paint tile, not a world-space offset.
    uv = mesh.uv_layers['Yueyue · features'].data
    target = (np.array([640, 512]) + (np.array([69.65, z]) - [38, 1548]) * 7.5) / 2048
    for tri in mesh.loop_triangles:
        if tri.vertices[0] not in piece:
            continue
        u = np.array([uv[i].uv for i in tri.loops])
        w = np.linalg.solve(np.c_[u, np.ones(3)].T, np.r_[target, 1])
        if min(w) >= -1e-6:
            return w @ points[list(tri.vertices)]
    raise ValueError('Iris tile misses its original mesh')


def anchors(mesh, points, pieces):
    irises = [painted(mesh, points, pieces[i], 1581.2) for i in (1053, 1159)]
    pupils = [painted(mesh, points, pieces[i], 1581.2 - 2.65) for i in (1053, 1159)]
    landmarks = dict(bridge=2691, nose=2980, lip_top=2197, lip_bottom=2168, chin=1828)
    return dict(pupils=xyz(pupils), irises=xyz(irises), midpoint=xyz(np.mean(pupils, axis=0)),
                distance=round(float(np.linalg.norm(pupils[1] - pupils[0])), 5),
                method='paint UV',
                midline={name: [i, xyz(points[i])] for name, i in landmarks.items()})


def frame(scene, pieces):
    h = scene.objects[HEAD]
    anchor = anchors(h.data, points(h), pieces)
    return h, anchor, anchor['distance']/200


def read_points(vertices):
    flat = np.empty(len(vertices)*3, np.float32)
    vertices.foreach_get('co', flat)
    return flat.reshape(-1, 3)


def fade(start, end, x):
    t = np.clip((x - start) / (end - start), 0, 1)
    return t * t * (3 - 2 * t)


def put(ob, delta, head, label, mm):
    """Shape data is local, while the study grid is 200 units to a pupil pair."""
    key = ob.shape_key_add(name=label, from_mix=False)
    assert key.name == label and key.relative_key == ob.data.shape_keys.reference_key
    move = delta @ np.asarray(ob.matrix_world.to_3x3().inverted()).T * (.001 * mm)
    key.data.foreach_set('co', (read_points(key.data) + move).astype('f').ravel())
    d = key.driver_add('value').driver
    d.type = 'AVERAGE'
    target = d.variables.new().targets[0]
    target.id = head
    target.data_path = '["' + label + '"]'


def control(head, prop, note):
    head[prop] = 1.
    head.id_properties_ui(prop).update(min=0.,max=1.,precision=3,default=1.,description=note)


def slider(tree,head,prop,where):
    node = tree.nodes.new('ShaderNodeValue')
    node.name = node.label = prop
    node.location = where
    socket = node.outputs[0]
    socket.default_value = 1.
    d = socket.driver_add('default_value').driver
    d.type = 'AVERAGE'
    target = d.variables.new().targets[0]
    target.id, target.data_path = head, f'["{prop}"]'
    return socket


def necks(s):
    return [s.objects[k] for k in (HEAD,'BaseMesh',GUIDE)]


def width(p):
    """Continuous in rest XYZ so both sides of the authored split get identical deltas."""
    x,y,z=p.T
    r,t=abs(x),-z
    center=229.+.004*(t-217)**2
    # Preserve a continuous tangent into the high ring under the jaw.
    radius=68.55+.00130*(t-224)**2
    aim=radius-(y-center)**2/254
    f=fade(127,147,t)*fade(263,237,t)*fade(51,67,r)*fade(102,88,r)*fade(183,208,y)*fade(272,248,y)
    v=np.zeros_like(p)
    v[:,0]=np.sign(x)*(aim-r)*f
    return v


def floor(p):
    """Bend the throat into the underside without compressing the chin or the mouth."""
    x,y,z=p.T
    r,t=abs(x),-z
    q=np.zeros_like(p)
    # Lower edge of the central keel, then the two rings which turn into the throat.
    chin=fade(61,4,r)*fade(-15.15,12,y)*fade(100,47,y)*fade(147,175,t)*fade(218,201,t)
    q[:,2]+=chin*np.interp(y,[0,15,54,90],[3.,4.0,3.1,0])
    fold=fade(73,0,r)*fade(119,153,t)*fade(244,185,t)*fade(44,108,y)*fade(171,130,y)
    q[:,1]-=fold*np.interp(t,[126,155,170,192,210,240],[13,15,15,11,5,0])
    q[:,2]-=fold*np.interp(y,[44,90,110.9,117.7,134,166],[0,3,10,16.6,13,0])*fade(191,156,t)
    # Recede continuously to the old high collar rather than introducing
    # a second change of slope where the body takes over from the head.
    k=1.
    g=fade(72,0,r)*fade(186,145,y)*fade(79,123,y)*fade(172,192,t)
    rail=np.interp(t,[175,189.4,215.2,223.8,245.2,257.4,268.2,274],
                  [13.2,11.1,7.35,5.94,2.18,.75,0,0])
    q[:,1]=(1-g)*q[:,1]-g*rail*k
    q[:,2]+=fold*fade(108,118,y)*fade(174,153,t)*1.42
    q[:,2]-=fade(51,1,r)*fade(150,175,t)*fade(218,201,t)*np.interp(
        y,[-15,15,54,90,111],[0,.12,1.04,.05,0])
    assert not np.any(q[t>269])
    return q


def drive(ob,field,i,scale,h):
    d=ob.driver_add(field,i).driver
    d.type='SCRIPTED'
    v=d.variables.new()
    v.name='u'
    v.targets[0].id=h
    v.targets[0].data_path=f'["{DROP}"]'
    d.expression=f'u*({scale:.13g})'


def drop(s,h,mm,pieces):
    control(h,DROP,'短颈：按头骨权重收短，与原双发座同降，保留骨链。0 为回湾。')
    # The connected head cannot translate independently. Do not unparent or
    # stretch it: bake the translation into a *relative* key on its supports.
    origin=frame(s,pieces)[1]['midpoint']
    for ob in (*necks(s),s.objects[CAP],s.objects[QUILLS]):
        p=(points(ob)-origin)/mm
        v=np.zeros_like(p)
        if ob.name in (CAP,QUILLS):
            v[:,2]=-LOWER
        else:
            i=ob.vertex_groups['head'].index
            weight=np.array([sum(g.weight for g in u.groups if g.group==i) for u in ob.data.vertices])
            v[:,2]=-LOWER*weight*fade(-269,-239,p[:,2])
        put(ob,v,h,DROP,mm)
    dz=-LOWER*mm*.001
    for k in SOCKETS:
        o=s.objects[k]
        assert o.delta_location.length<1.e-9
        drive(o,'delta_location',2,dz,h)
    h.update_tag()
    bpy.context.view_layer.update()


def geometry(s,pieces):
    h,a,mm=frame(s,pieces)
    before={o:(points(o)-a['midpoint'])/mm for o in necks(s)}
    control(h,STEM,'颈线：头、身、法线引导共用颈缘。0 为回湾。')
    control(h,HOLLOW,'颏下：颏底弧线与喉部转折。0 为回湾。')
    for o,p in before.items():
        if not o.data.shape_keys:
            o.shape_key_add(name='Basis',from_mix=False)
        assert len(p)==len(o.data.vertices)
        put(o,width(p),h,STEM,mm)
        put(o,floor(p),h,HOLLOW,mm)
    h.update_tag()
    bpy.context.view_layer.update()
    for o,p in before.items():
        np.testing.assert_allclose((points(o)-a['midpoint'])/mm,p+width(p)+floor(p),
                                   atol=.001,rtol=0.)
    drop(s,h,mm,pieces)
    m=np.array(frame(s,pieces)[1]['midpoint'])
    np.testing.assert_allclose((m-a['midpoint'])/mm,[0,0,-LOWER],atol=.0006,rtol=0.)


def color(q):
    x,y,z=q.T
    t=-z
    amount=fade(142,195,y)*fade(-53,38,t)*fade(247,172,t)
    shadow=fade(25,134,t)*fade(243,120,t)*fade(178,256,y)
    warmth=fade(100,192,t)*fade(287,210,y)
    rgb=np.column_stack((221+14*warmth-2*shadow,178+20*warmth-9*shadow,182+19*warmth-5*shadow))
    return amount,((rgb/255+.055)/1.055)**2.4


def wire(m,h,base):
    tr=m.node_tree
    join=tr.links.new
    def node(kind,x,y):
        n=tr.nodes.new('ShaderNode'+kind)
        n.location=(x,y-2380)
        return n
    mask=node('Attribute',-300,-125)
    mask.attribute_name=MASK
    color=node('Attribute',-300,-389)
    color.attribute_name=DYE
    factor=node('Math',-65,0)
    factor.operation='MULTIPLY'
    join(mask.outputs['Fac'],factor.inputs[0])
    join(slider(tr,h,LIGHT,(-300,-2380)),factor.inputs[1])
    if base:
        dest=tr.nodes['Material Output'].inputs['Surface']
        gate=node('Math',144,0)
        gate.operation='MULTIPLY'
        join(factor.outputs[0],gate.inputs[0])
        join(node('LightPath',-78,-208).outputs['Is Camera Ray'],gate.inputs[1])
        pigment=node('Emission',141,-311)
        join(color.outputs['Vector'],pigment.inputs[0])
        mix=node('MixShader',379,0)
        join(gate.outputs[0],mix.inputs[0])
        join(pigment.outputs[0],mix.inputs[2])
    else:
        dest=tr.nodes['Emission'].inputs[0]
        mix=node('MixRGB',169,0)
        join(factor.outputs[0],mix.inputs[0])
        join(color.outputs['Vector'],mix.inputs[2])
    join(dest.links[0].from_socket,mix.inputs[1])
    join(mix.outputs[0],dest)


def shade(s,pieces):
    h,a,mm=frame(s,pieces)
    control(h,LIGHT,'耳后过渡：在皮肤和后颈材质间共享柔和暗部，0 为回湾。')
    for ob in (h,s.objects['BaseMesh']):
        q=(points(ob)-a['midpoint'])/mm
        mask,c=color(q)
        if ob==h:
            mask[2999:3471]=0.  # preserve ear relief
            mask[:1273]=0.
            mask[3471:4051]=0.
        else:
            assert (abs(q[mask>0,0])<125).all()
        for name,attr_type,d in [(MASK,'FLOAT',mask),(DYE,'FLOAT_VECTOR',c)]:
            attr=ob.data.attributes.new(name,attr_type,'POINT')
            assert attr.name==name
            attr.data.foreach_set('value' if d.ndim==1 else 'vector',d.astype('f').ravel())
        ob.data.update()
    for i in (3,2):
        wire(h.data.materials[i],h,i==2)
    h.update_tag()
    bpy.context.view_layer.update()
