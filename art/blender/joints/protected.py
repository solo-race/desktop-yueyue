"""Read-only checks against original 4D data, not the sculpting code.
All visibility / pose changes are in memory after loading the saved file.
"""
from hashlib import sha256
import bpy
from mathutils.kdtree import KDTree
import numpy as np
from .model import arr, world, live, SIDES, update
from .studio import MATTE, BASE, CAMERA

GUIDES = ('Gunner.Head','Neck | posed normal guide','Yueyue · lid return','弧 · 霜翎')


def visible_guides():
    for name in GUIDES:
        bpy.context.scene.objects[name].hide_viewport=False
    update()


def guides():
    return {n:world(live(bpy.context.scene.objects[n])) for n in GUIDES}


def corners(obj,ids):
    m=live(obj).data
    i=arr(m.loops,'vertex_index',1,'i').ravel()
    n=arr(m.corner_normals,'vector')
    return np.array(sorted((int(k),*x) for k,x in zip(i[np.isin(i,ids)],n[np.isin(i,ids)])))


def delta(a,b):
    return float(np.linalg.norm(a-b,axis=-1).max())


def window(body):
    sc=bpy.context.scene
    assert not bpy.data.actions and sc.camera.name==CAMERA
    assert sc.camera.data.type=='ORTHO' and sc.render.engine=='CYCLES'
    assert all(o.hide_render for o in sc.objects if o.type=='MESH' and o!=body)
    assert body.modifiers[MATTE].show_viewport and not body.modifiers[MATTE].show_render
    assert body.modifiers[BASE].show_render
    assert all(slot.link=='OBJECT' and slot.material.name=='J2 | warm plaster and opaque slate'
               for slot in body.material_slots)
    assert body.data.materials[0].name=='Vesper / porcelain limbs'


def static_data(a,original):
    m=a.body.data
    assert not bpy.data.libraries
    imgs={i.name:sha256(i.packed_file.data).digest() for i in bpy.data.images if i.source=='FILE'}
    meshes={o.name:sha256(arr(o.data.vertices,'co').tobytes()).digest()
            for o in bpy.context.scene.objects if o.type=='MESH' and o!=a.body}
    rest={b.name:world(a.rig,[b.head_local,b.tail_local]) for b in a.rig.data.bones}
    basis={b.name:np.array(b.matrix_basis) for b in a.bones}
    cols={}
    for attr in m.attributes:
        if attr.domain!='POINT' or attr.name.startswith('.') or attr.name=='position':
            continue
        cols[attr.name]=(arr(attr.data,'value',1) if attr.data_type=='FLOAT'
                         else arr(attr.data,'vector'))[:original]
    i=arr(m.loops,'vertex_index',1,'i').ravel()
    u=arr(m.uv_layers['UVMap'].uv,'vector',2)
    c=arr(m.attributes['Col'].data,'color',4)
    uv_col=set((int(k),*v) for k,v in zip(i,np.column_stack((u,c))) if k<original)
    keys={(b.name,b.value,b.relative_key.name):
          (arr(b.data,'co')-arr(b.relative_key.data,'co'))[:original]
          for b in m.shape_keys.key_blocks if not b.name.startswith('J2 |')}
    bones={g.index:g.name for g in a.body.vertex_groups if g.name in rest}
    weights={name:np.zeros(len(m.vertices)) for name in rest}
    for v in m.vertices:
        for g in v.groups:
            if g.group in bones:
                weights[bones[g.group]][v.index]=g.weight
    return imgs,meshes,rest,basis,cols,uv_col,keys,weights


class Guard:
    def __init__(self,a):
        visible_guides()
        self.p=a.p
        self.q=a.base
        self.n=len(self.p)
        self.reference=static_data(a,self.n)
        w=self.reference[-1]
        # The same exclusion used by the original A1 review: thorax
        # near armhole counts even above 1195 if these weights are low.
        s=sum(w[b+tag] for tag in SIDES.values() for b in ('upperarm','shoulder'))
        x,_,z=self.p.T
        self.fixed=(abs(x)<=126)|(z<=1195)|((abs(x)<=231)&(s<=.5))
        self.guides=guides()
        tree=KDTree(self.n)
        for i,p in enumerate(self.q):
            tree.insert(p,i)
        tree.balance()
        pairs=[(i,tree.find(p)[1]) for i,p in enumerate(self.guides['Gunner.Head'])
               if tree.find(p)[2]<.001]
        assert len(pairs)==38
        self.head,self.neck=np.array(pairs).T
        self.normals=self.borders(a.body)

    def borders(self,obj):
        return np.vstack((corners(bpy.context.scene.objects['Gunner.Head'],self.head),
                          corners(obj,self.neck)))

    def check(self,a):
        imgs,meshes,rest,basis,cols,uv_col,keys,w=self.reference
        I,M,R,B,C,U,K,W=static_data(a,self.n)
        assert I==imgs and M==meshes and U==uv_col, (I==imgs,M==meshes,len(uv_col-U),len(U-uv_col))
        assert K.keys()==keys.keys() and C.keys()==cols.keys()
        assert len(R)-len(rest)==8
        for new,base in ((K,keys),(C,cols),(B,basis)):
            for k,v in base.items():
                np.testing.assert_array_equal(new[k],v,err_msg=str(k))
        bone_err=max(delta(R[k],v) for k,v in rest.items())
        assert bone_err<.001
        x=self.p[:,0]
        orig=a.p[:self.n]
        protected=self.fixed|(abs(x)<=175)|(abs(x)>=570)
        np.testing.assert_array_equal(orig[protected],self.p[protected])
        # Wall assumes the old A-pose upper-arm share without summing it
        # twice. Compare that share and every other channel outside the field.
        total=sum(W.values())
        assert total.min()>0 and all(v.min()>=0 and v.max()<=1 for v in W.values())
        for tag in SIDES.values():
            W['upperarm'+tag]+=W.pop('J2.Wall'+tag)
        for k,v in w.items():
            np.testing.assert_array_equal(W[k][:self.n][self.fixed],v[self.fixed])
        changed=np.column_stack([W[k][:self.n]!=v for k,v in w.items()]).any(1)
        assert np.max(abs(total[:self.n][changed]-1.))<2e-6
        assert np.max(abs(total[self.n:]-1.))<2e-6
        for k in a.body.data.shape_keys.key_blocks:
            if k.name.startswith('J2 |'):
                d=arr(k.data,'co')-arr(k.relative_key.data,'co')
                assert np.max(abs(d[:self.n][self.fixed]))==0
        fcs=[f for block in (a.rig,a.body.data.shape_keys) for f in block.animation_data.drivers]
        assert all(f.driver.is_valid for f in fcs)
        assert all(f.driver.is_simple_expression for f in fcs if 'J2' in f.data_path)
        return dict(vertices_4D=self.n,vertices_J2=len(a.p),fixed_posed_points=int(self.fixed.sum()),
                    bind_protected=int(protected.sum()),new_drivers=sum('J2' in f.data_path for f in fcs),
                    packed_images=len(imgs),unchanged_mesh_positions=len(M),seam_pairs=len(self.head),
                    original_pose_matrices=len(basis),bone_bind_position_error_mm=bone_err,
                    old_key_deltas=len(keys),old_vertex_UV_colour_tuples=len(U),
                    paint_attributes=list(cols),weights_changed_excluding_wall_alias=int(changed.sum()))

    def motion(self,a,q):
        err=delta(q[:self.n][self.fixed],self.q[self.fixed])
        neck=delta(q[self.neck],self.guides['Gunner.Head'][self.head])
        face=max(delta(v,self.guides[k]) for k,v in guides().items())
        n=self.borders(a.body)
        assert np.array_equal(n[:,0],self.normals[:,0])
        change=delta(n[:,1:],self.normals[:,1:])
        assert max(err,neck,face)<.001, (err,neck,face)
        assert change<.0001,change
        return dict(protected_mm=err,seam_mm=neck,head_guide_mm=face,normal_chord=change)
