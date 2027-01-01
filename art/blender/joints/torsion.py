"""Graded proximal roll. Rotation about the existing humeral shaft only."""
import bpy
import numpy as np
from .model import SIDES,update
from .poses import Pose
from .girdle import driver, signal, component, sig
from .rhythm import surface_patch, variable


ROLL = (("S3.Roll",1.), ("S3.Turn",.5))


def hub(actor):
    rig = actor.rig
    assert not rig.hide_get() and bpy.context.view_layer.objects.active == rig
    active = rig.data.bones.active.name
    selected = {b.name for b in rig.pose.bones if b.select}
    bpy.ops.object.mode_set(mode='EDIT')
    for tag in SIDES.values():
        src = rig.data.edit_bones['upperarm'+tag]
        for name,_ in ROLL:
            arm = rig.data.edit_bones.new(name+tag)
            arm.parent = src
            arm.head,arm.tail,arm.roll = src.head,src.tail,src.roll
            rig.data.collections['J2 | shoulder rhythm'].assign(arm)
            arm.color.palette = 'THEME04'
    bpy.ops.object.mode_set(mode='OBJECT')
    rig.data.bones.active = rig.data.bones[active]
    for b in rig.pose.bones:
        b.select = b.name in selected
    update()


def ease(rig,s):
    """Elevated forward reach: roll the blade as the hand leaves the
    gripping zone. Avoid a plateau then a sudden drop in protraction."""
    signal(rig,'up',s,dict(e=sig('elevation',s)), 'min(1,max(0,(e-67)/42))')
    signal(rig,'release',s,dict(x=sig('up',s)), 'x*x*(3-2*x)')
    signal(rig,'drive',s,dict(f=sig('anterior',s)), 'max(0,(f-.1)/.83)')
    signals = rig.animation_data.drivers
    reach = signals.find(sig('reach',s)).driver
    while reach.variables:
        reach.variables.remove(reach.variables[0])
    variable(reach,'x',rig,sig('drive',s))
    variable(reach,'g',rig,sig('release',s))
    # Ease the last fraction of the reach. Skin contact saturates
    # before clavicular advance; there is no hard stop at .93 forward.
    reach.expression = ('(1-g)*pow(min(x,.986)+.014*(1-exp(min(0,(.986-x)/.014))),1.4)'
                        '+g*pow(x-pow(max(0,x-.69),2)/1.24,1.4)')
    signal(rig,'advance',s,dict(x=sig('drive',s),g=sig('release',s)),
           '(1-g)*pow(min(x,.986)+.078*(1-exp(min(0,(.986-x)/.078))),1.4)'
           '+g*pow(x-pow(max(0,x-.69),2)/1.24,1.4)')
    prop = signals.find(sig('protract',s)).driver
    prop.variables['r'].targets[0].data_path = sig('advance',s)
    variable(prop,'g',rig,sig('release',s))
    prop.expression = '(20*r+8*pow(r,4))*(1-.32*g)'
    arc = signals.find(sig('arc',s)).driver
    variable(arc,'g',rig,sig('release',s))
    arc.expression = ('h+(m+g*(1-m))*pow(min(1,4*x),2)*(3-2*min(1,4*x))'
                      '*(1.73*pow(x,1.5)*(1.3-.3*x*x)*(1-(.85-.59*g)*r)-h)')
    assert all(d.is_simple_expression for d in (reach,prop,arc))


def install(actor):
    """Twist that would otherwise fold the inner arm through the chest is
    taken up along the proximal shaft. Normal FK, not an extra animator control.
    """
    hub(actor)
    body,rig = actor.body,actor.rig
    for s,tag in SIDES.items():
        ids,influence = surface_patch(body,tag)[1:]
        src = 'upperarm'+tag
        old = body.vertex_groups[src]
        full,half = [body.vertex_groups.new(name=name+tag) for name,_ in ROLL]
        # A half-angle relay prevents candy-wrapper narrowing in front.
        # Partition each vertex's existing humeral weight; fade to the
        # unmodified shaft before reaching the first elbow key.
        t = np.clip((278.-s*actor.p[ids,0])/67.,0.,1.)
        share = t*(.62+.38*t*(3-2*t))
        u = 2*share-1
        high = np.where(abs(u)<.36,(u+.36)**2/1.44,np.maximum(0,u))
        mid = 2*(share-high)
        for i,c,h,m in zip(ids,influence[src],high,mid,strict=True):
            if c==0 or h+m==0:
                continue
            w = old.weight(int(i))
            if h+m>=1.:
                old.remove([int(i)])
            else:
                old.add([int(i)],w*(1-h-m),'REPLACE')
            if h>0:
                full.add([int(i)],w*h,'REPLACE')
            if m>0:
                half.add([int(i)],w*m,'REPLACE')
        # Swing-twist about the local Y axis; invariant under q -> -q.
        prop = rig.pose.bones[src].path_from_id('rotation_quaternion')
        signal(rig,'roll',s,dict(w=prop+'[0]',y=prop+'[2]'),
               f'{s}*degrees(atan2(2*w*y,w*w-y*y))')
        args,expr = component(rig,src,[0,-1,0])
        signal(rig,'anterior',s,args,expr)
        ease(rig,s)
        signal(rig,'plane',s,dict(e=sig('elevation',s),f=sig('anterior',s)),
               'min(1,max(0,(f-.06)/max(.065,.865*sin(radians(e))-.06)))')
        # Smoothly limit the excess at the glenoid, without editing the
        # user's rotation or the elbow position. The neutral arc passes
        # through the unconstrained interval, including the crossed grip.
        signal(rig,'unwind',s,dict(t=sig('roll',s),e=sig('elevation',s)),
               'max(0,9*sin(e*.032)-t)-max(0,t-26)')
        for name,ratio in ROLL:
            arm = rig.pose.bones[name+tag]
            arm.rotation_mode = 'XYZ'
            arm.lock_location = arm.lock_rotation = arm.lock_scale = (True,)*3
            driver(arm,'rotation_euler',1,rig,
                   dict(x=sig('plane',s),d=sig('unwind',s),t=sig('roll',s)),
                   f'{s*ratio}*radians(d*abs(d)/sqrt(81+d*d))*x*x*(3-2*x)*min(1,max(0,(180-abs(t))/45))')
    update()
    return Pose(body,master=actor.master)
