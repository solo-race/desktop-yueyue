"""Two rigid shoulder links on each side. All signals run in Blender's
simple-expression evaluator. No scripted callbacks, actions or time dependence.
"""
import bpy
import numpy as np
from math import radians
from .model import SIDES, names, update, chain
from .poses import vectors


def driver(dst, path, index, rig, sources, expression):
    f = dst.driver_add(path, index) if index is not None else dst.driver_add(path)
    d = f.driver
    for var, prop in sources.items():
        v = d.variables.new()
        v.name = var
        v.type = "SINGLE_PROP"
        t = v.targets[0]
        t.id = rig
        t.data_path = prop
    d.expression = expression
    assert d.expression == expression and d.is_simple_expression, expression


def sig(key, s):
    return f'["J2.{key}{SIDES[s]}"]'


def signal(rig, key, s, sources, expr):
    prop = sig(key,s)
    rig[prop[2:-2]] = 0.
    driver(rig, prop, None, rig, sources, expr)


def component(rig, name, normal):
    """Dot the bone direction with a rest-space vector. Read raw FK
    channels (not evaluated bones) so the socket can depend on the request."""
    prop = rig.pose.bones[name].path_from_id('rotation_quaternion')
    args = {k:f"{prop}[{i}]" for i,k in enumerate("wxyz")}
    a,b,c = np.asarray(normal) @ np.array(rig.data.bones[name].matrix_local.to_3x3())
    expr = (f"({2*a:.9f}*(x*y-w*z)+{b:.9f}*(w*w+y*y-x*x-z*z)"
            f"+{2*c:.9f}*(y*z+w*x))/max(1e-12,w*w+x*x+y*y+z*z)")
    return args,expr


def links(rig):
    hidden = rig.hide_get()
    active = bpy.context.view_layer.objects.active
    rig.hide_set(False)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    bones = rig.data.edit_bones
    collection = rig.data.collections.new("J2 | shoulder rhythm")
    for s, tag in SIDES.items():
        root = bones["shoulder"+tag]
        end = bones["upperarm"+tag]
        collar = bones.new("J2.Clavicle"+tag)
        collar.parent = root
        collar.head, collar.tail, collar.roll = root.head, root.tail, root.roll
        blade = bones.new("J2.Scapula"+tag)
        blade.parent = collar
        blade.head, blade.tail = collar.tail, end.head
        blade.use_connect = True
        blade.align_roll((0,0,1))
        # The original upper arm has small but far-reaching influences
        # even below the armpit. Freeze that share in the saved 4D A pose,
        # following the chest, rather than pulling the side wall with the arm.
        anchor = bones.new("J2.Wall"+tag)
        anchor.parent = root
        anchor.head,anchor.tail,anchor.roll = end.head,end.tail,end.roll
        radius = bones["forearm"+tag]
        ulna = bones.new("J2.Ulna"+tag)
        ulna.parent = end
        ulna.head, ulna.tail, ulna.roll = radius.head, radius.tail, radius.roll
        ulna.use_connect = True
        for b in (collar, blade, anchor, ulna):
            collection.assign(b)
            b.color.palette = 'THEME04'
    bpy.ops.object.mode_set(mode='OBJECT')
    rig.hide_set(hidden)
    bpy.context.view_layer.objects.active = active
    update()


def mechanism(rig):
    links(rig)
    for s, tag in SIDES.items():
        _, arm, lower, _ = names(s)
        anchor = rig.pose.bones["J2.Wall"+tag]
        anchor.rotation_mode = 'QUATERNION'
        anchor.rotation_quaternion = rig.pose.bones[arm].rotation_quaternion.copy()
        anchor.lock_rotation = anchor.lock_scale = anchor.lock_location = (True,)*3
        u, _ = vectors(chain(rig, s, True))
        args, z = component(rig, arm, [0,0,1])
        signal(rig, 'elevation', s, args, f"degrees(acos(min(1,max(-1,-({z})))))")
        args, f = component(rig, arm, [0,-1,0])
        signal(rig, 'reach', s, args, f"pow(min(1,max(0,(({f})-.10)/.83)),1.4)")
        args, c = component(rig, lower, u)
        signal(rig, 'flex', s, args, f"degrees(acos(min(1,max(-1,{c}))))")
        # Make the clavicle advance on forward swings. The short blade
        # rotates around the AC tip. The two arcs locate the glenoid;
        # neither contributes extra rotation to the requested FK direction.
        signal(rig, 'rise', s, dict(e=sig('elevation',s), r=sig('reach',s)),
               "(pow(max(0,min(e,155)-29)/88,1.42)-.025*min(1,max(0,(29-e)/16)))*(1-.85*r)")
        signal(rig, 'protract', s, dict(r=sig('reach',s)), "20*r+8*pow(r,4)")
        clav = rig.pose.bones["J2.Clavicle"+tag]
        scap = rig.pose.bones["J2.Scapula"+tag]
        for j,b in enumerate((clav,scap)):
            b.rotation_mode = 'QUATERNION'
            b.lock_rotation = (True,)*3
            b.lock_location = b.lock_scale = (True,)*3
            basis = np.array(b.bone.matrix_local.to_3x3())
            # Quaternion product: yaw(-s*protract) @ lift(-s*rise).
            # The second link inherits the yaw and adds upward rotation.
            g = f"({radians((8,19)[j])/2:.10f}*h)"
            sources = dict(h=sig('rise',s))
            yaw = "0"
            if j == 0:
                yaw = "(.00872664626*p)"
                sources['p'] = sig('protract',s)
            parts = [f"-sin({yaw})*sin({g})",f"{-s}*cos({yaw})*sin({g})",
                     f"{-s}*sin({yaw})*cos({g})"]
            exprs = [f"cos({yaw})*cos({g})"] + [
                '+'.join(f"({k:.9f})*({part})" for k,part in zip(row,parts))
                for row in basis.T]
            for i, expr in enumerate(exprs):
                driver(b,'rotation_quaternion',i,rig,sources,expr)
        track = rig.pose.bones["J2.Ulna"+tag].constraints.new("DAMPED_TRACK")
        track.name = "J2 | elbow swing without wrist roll"
        track.target, track.subtarget, track.head_tail = rig, lower, 1.
        track.track_axis = 'TRACK_Y'
        ct = rig.pose.bones[arm].constraints.new('COPY_LOCATION')
        ct.name = "J2 | socket on scapula"
        ct.target, ct.subtarget, ct.head_tail = rig, scap.name, 1.
        ct.owner_space = ct.target_space = 'POSE'
    update()
