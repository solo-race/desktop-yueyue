"""Reed · flax 鬓帘和耳侧细束、dawn 分梢与随头转角避肩。"""

import bpy
import numpy as np

from .surface import HEAD, control, fade, frame, points, put

TAPER='弧 11 · 拢鬓'
TRAVEL='拢鬓 · 避颊'
VEIL='弧 15 · 垂绢'
TIP='弧 16 · 分梢'
LABEL='转头 · 避肩'


def tapers(s):
    return [s.objects['MF | '+side+' | inward cheek taper.'+suffix]
            for side,suffix in [('03','L'),('04','R')]]


def locks(s):
    found = [ob for ob in s.objects if ob.type=='MESH' and ob.name.startswith('MF | ')
             and ('ear thread.' in ob.name or 'temple mantle.' in ob.name)]
    assert len(found) == 4 and sum('temple mantle.' in ob.name for ob in found) == 2
    return found


def reed(p,thread):
    sign=np.sign(p[0,0])
    shape=p*[sign,1.,1.]
    g=shape[1:-1].reshape(-1,20 if thread else 32,3)
    assert np.ptp(g[:,:,2],axis=1).max()<.001
    center=g.mean(1)
    t=-center[:,2]
    x,y,z=g.transpose(2,0,1)
    def ray(array):
        return array[:,None]
    across=(y-ray(y.min(1)))/ray(np.ptp(y,axis=1))
    residual=x-ray(x.min(1))-(across*ray(x[np.arange(len(x)),y.argmax(1)]-x[np.arange(len(x)),y.argmin(1)])
                +ray(x[np.arange(len(x)),y.argmin(1)]-x.min(1)))
    trail=fade(-74,240,t)
    if not thread:
        weight=fade(-273,-91,t)*fade(383,155,t)
        drift=fade(-84,295,t)
        new_y=ray(87.-20*drift)+across*ray(158.-54*trail)
        cap=250.+6*fade(36,221,t)
        new_x=ray(cap)+(across-.5)*ray(36.-53.*drift)+residual*1.08
        new_y+=across*ray(66.-30.*drift)
        new_x+=ray(11.+9.*np.exp(-((t+25)/95)**2))*across+.00052*(new_y-142)*(300-new_y)
        new_y+=across*ray(7.+17*fade(-70,95,t)+15*fade(75,178,t))
        new_x+=across*ray(5+3*fade(-12,145,t))
    else:
        high=fade(-270,-8,t)
        highspot=202.-35.*fade(-95,-230,t)
        start=highspot-67.*fade(-6.,230,t)
        span=(29.-10.*fade(-4.,162,t))*fade(-268,-155,t)*fade(281.,154.,t)
        cap=269+32*high-14*fade(-3,218,t)
        gain=1.16
        start+=13*fade(-202,10,t)
        cap-=11*fade(-96,-179,t)+10*fade(190,264,t)
        u=(t-t[0])/(t[-1]-t[0])
        span*=gain*fade(.992,.838,u)
        finish=fade(.75,1.0,u)
        start-=18*finish
        cap-=28*finish
        new_y=ray(start)+(across-.5)*ray(span)
        new_x=ray(cap)+(across-.5)*ray(span*.44)+residual*1.33
        tail=ray(fade(.79,.956,u))
        weight=fade(-255,-127,t)
        # Keep the original tapered cross section, converge along a
        # single rail; don't pinch to zero and flare again at the end.
        new_x+=tail*(ray(284.-28.*(u-.79)/.21-center[:,0])+x-new_x)
        new_y+=tail*(ray(166.-51.*(u-.79)/.21-center[:,1])+y-new_y)
    d=np.zeros_like(shape)
    d[1:-1]=(np.stack((sign*(new_x-x),new_y-y,0*z),2)*weight[:,None,None]).reshape(-1,3)
    if thread:
        d[-1,:2]=[sign*(254.5-shape[-1,0]),112.-shape[-1,1]]
    return d


def stretch(p,thread):
    d=reed(p,thread)
    if not thread:
        rail=(p+d)[1:-1].reshape(-1,32,3)
        t=-rail[:,0,2]
        # Smooth along each actual longitudinal rail, not across the ribbon.
        sigma=23.
        w=np.exp(-.5*((t[:,None]-t[None,:])/sigma)**2)
        w/=w.sum(1,keepdims=True)
        w*= (fade(61,137,t)*fade(324,214,t))[:,None]
        delta=(w@rail[:,:,:2].reshape(len(t),-1)).reshape(-1,32,2)-rail[:,:,:2]*w.sum(1)[:,None,None]
        d[1:-1,:2]+=delta.reshape(-1,2)
    return d


def veil(s,pieces):
    h,a,mm=frame(s,pieces)
    control(h,VEIL,'耳侧 · 0 回湾，1 垂绢；左右耳线和鬓帘，保留眼前短束。')
    baseline={ob:(points(ob)-a['midpoint'])/mm for ob in locks(s)}
    for ob,p in baseline.items():
        assert not ob.data.shape_keys
        ob.shape_key_add(name='Basis',from_mix=False)
        put(ob,stretch(p,'thread.' in ob.name),h,VEIL,mm)
        key=ob.shape_key_add(name='绕耳',from_mix=False)
        mid=np.zeros_like(p)
        skirt=19.
        mid[:,0]=np.sign(p[:,0])*skirt*fade(140,59,p[:,2])*fade(-107,-26,p[:,2])
        local=mid@np.asarray(ob.matrix_world.to_3x3().inverted()).T*(.001*mm)
        key.data.foreach_set('co',(np.array([u.co for u in key.data])+local).astype('f').ravel())
        d=key.driver_add('value').driver
        d.type='SCRIPTED'
        v=d.variables.new()
        v.name='u'
        v.targets[0].id=h
        v.targets[0].data_path=f'["{VEIL}"]'
        d.expression='6.75*u*(1-u)*(1-u)'
    h.update_tag()
    bpy.context.view_layer.update()
    assert all(ob.data.shape_keys.key_blocks[VEIL].value==1. for ob in baseline)


def tips(s,pieces):
    h,a,mm=frame(s,pieces)
    control(h,TIP,'给近鬓梢与颈缘留白，随 11 拢鬓生效。')
    baseline={ob:(points(ob)-a['midpoint'])/mm for ob in tapers(s)}
    for ob,p in baseline.items():
        x,y,z=p.T
        u=np.clip((-z-104)/(-z[-1]-104),0.,1.)**2
        dx,dy,dz=9.,13.,6.
        if x[0]>0:
            # This tip is already 13 units shorter and clears the collar.
            # Preserve its jaw overlap as seen in the +38 study.
            dx,dy,dz=1.5,2.,0.
        d=np.column_stack((np.sign(x)*u*dx,u*dy,u*dz))
        put(ob,d,h,TIP,mm)
        curve=ob.data.shape_keys.animation_data.drivers.find(ob.data.shape_keys.key_blocks[TIP].path_from_id('value'))
        driver=curve.driver
        driver.type='SCRIPTED'
        driver.variables[0].name='u'
        extra=driver.variables.new()
        extra.name='v'
        extra.targets[0].id=h
        extra.targets[0].data_path=f'["{TAPER}"]'
        driver.expression='u*v'
    h.update_tag()
    bpy.context.view_layer.update()
    assert all(ob.data.shape_keys.key_blocks[TIP].value==1. for ob in baseline)


def adjust(s):
    h=s.objects[HEAD]
    for ob in locks(s):
        if 'temple mantle.' not in ob.name:
            continue
        p=points(ob)
        sign=1 if p[0,0]>0 else -1
        # Only at simultaneous downward pitch and yaw. Tip values
        # in mm before the rigid rotation, tapered to zero below the ear.
        delta=fade(1450,1320,p[:,2])[:,None]*np.array([11*sign,-11,4.5])
        local=delta@np.asarray(ob.matrix_world.to_3x3().inverted()).T*.001
        key=ob.shape_key_add(name=LABEL,from_mix=False)
        assert key.name == LABEL
        key.data.foreach_set('co',(np.array([u.co for u in key.data])+local).astype('f').ravel())
        d=key.driver_add('value').driver
        d.type='SCRIPTED'
        for n,axis in [('pitch','ROT_X'),('yaw','ROT_Y')]:
            var=d.variables.new()
            var.name=n
            var.type='TRANSFORMS'
            t=var.targets[0]
            t.id=h.parent
            t.bone_target='head'
            t.transform_type=axis
            t.transform_space='LOCAL_SPACE'
            t.rotation_mode='XYZ'
        var=d.variables.new()
        var.name='u'
        var.targets[0].id=h
        var.targets[0].data_path=f'["{VEIL}"]'
        # The opposite lock clears the asymmetric bodice; it needs less travel.
        d.expression=f'u*min(1,max(0,({sign}*yaw-.004)*4.3,({-sign}*yaw-.004)*2.5))*min(1,max(0,(pitch-.004)*8.4))'
    bpy.context.view_layer.update()
