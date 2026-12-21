"""Reed 的形变、颈圈、眼睫和避肩检测。旋转和表情只在内存中施加。"""

import itertools

import bpy
from mathutils import Matrix
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
import numpy as np

from .hair import LABEL, TAPER, TIP, TRAVEL, VEIL, locks as side_locks, tapers
from .snapshot import BOW, GLOW, JAW, JAW_CONTROLS, KNOBS, NECK, PROP, fringe, report
from .surface import (CAP, DROP, GUIDE, HEAD, HOLLOW, LIGHT, LOWER, QUILLS, SOCKETS,
                      STEM, fade, frame, necks, points)


def expression(scene, blink=0., gaze=0.):
    if not 0. <= blink <= 1. or not -1. <= gaze <= 1.:
        raise ValueError('blink 0..1, gaze -1..+1')
    keys = scene.objects['Gunner.Head'].data.shape_keys.key_blocks
    keys['Fcl_EYE_Close'].value = blink
    keys['RC / gaze'].value = gaze * (1. - blink)
    bpy.context.view_layer.update()


def set_value(scene, value):
    ob = scene.objects[HEAD]
    ob[PROP] = float(value)
    ob.update_tag()
    bpy.context.view_layer.update()
    for part in fringe(scene):
        keys = part.data.shape_keys
        assert all(f.driver.is_valid and f.is_valid for f in keys.animation_data.drivers)
        assert abs(keys.key_blocks[PROP].value-value) < 1e-6
        if BOW in keys.key_blocks:
            assert abs(keys.key_blocks[BOW].value-4*value*(1-value)) < 1e-6


def skin(h):
    return np.array([list(t.vertices) for t in h.data.loop_triangles if t.material_index == 3])


def norms(p, tris):
    u, v, w = p[tris].transpose(1, 0, 2)
    n = np.cross(v-u, w-u)
    a = np.linalg.norm(n, axis=1)
    return n / np.maximum(a[:, None], 1e-10), a


def tris(ob):
    mesh = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    return np.array([t.vertices[:] for t in mesh.loop_triangles])


def bvh(p, t):
    return BVHTree.FromPolygons(p.tolist(), t.tolist(), all_triangles=True)


def check_blink(s, links):
    h, ob = s.objects[HEAD], s.objects[QUILLS]
    face = skin(h)
    cards = np.array([v for v in tris(h) if 3887 <= min(v) and max(v) < 4051])
    solid = tris(ob)
    nc, ac = norms(points(h), cards)
    n0, a0 = norms(points(ob), solid)
    hair = [bvh(points(o), tris(o)) for o in s.objects
            if o.type == 'MESH' and o.name.startswith(('MF | 02', 'MF | 03', 'MF | 04', 'MF | 05'))]
    records = []
    for blink, look in [(i/10, 0.) for i in range(11)]+[(.84, 0.), (0., -1.), (0., 1.)]:
        expression(s, blink, look)
        u, v = points(h), points(ob)
        tuft = bvh(v, solid)
        ct, at = norms(v, solid)
        cc, ca = norms(u, cards)
        record = dict(blink=blink, gaze=look, root_mm=report(s, links),
                      tuft_skin=len(tuft.overlap(bvh(u, face))),
                      tuft_self=len(tuft.overlap(tuft)),
                      tuft_hair=sum(len(tuft.overlap(b)) for b in hair),
                      card_area_ratio=float(min(ca/ac)), solid_area_ratio=float(min(at/a0)),
                      card_reversed=int(((cc*nc).sum(1)<0).sum()),
                      solid_reversed=int(((ct*n0).sum(1)<0).sum()))
        assert not any(record[k] for k in ('tuft_self','tuft_hair','tuft_skin',
                                          'card_reversed','solid_reversed')), record
        assert min(record['card_area_ratio'], record['solid_area_ratio'])>.1
        records.append(record)
    expression(s)
    return records


def cross_fit(s):
    """Cartesian check; no dynamics inferred. The two sets are independent."""
    def trees(objects):
        return [bvh(points(ob), tris(ob)) for ob in objects]
    moving = [s.objects[n] for n in (HEAD, CAP, QUILLS)]
    lids = []
    for closing in np.linspace(0., 1., 11):
        expression(s, closing)
        lids.append(trees(moving))
    expression(s)
    stops = sorted([*np.linspace(0., 1., 21), .001, .999, .01, .99])
    for f in stops:
        set_value(s, f)
        locks = trees(fringe(s))
        for i, row in enumerate(lids):
            for ob, part in zip(moving, row):
                assert not any(part.overlap(lock) for lock in locks), (ob.name, f, i/10)
    return dict(stops=stops, blink_steps=len(lids), contact_pairs=0)


def jaw_settings(s,values):
    h=s.objects[HEAD]
    for label,x in zip(JAW_CONTROLS,values,strict=True):
        h[label]=float(x)
    h.update_tag()
    bpy.context.view_layer.update()
    form,light,neck,lock=values
    def same(a,b):
        assert abs(a-b)<.00001,(a,b)
    same(h.data.shape_keys.key_blocks[JAW].value,form)
    dg=bpy.context.evaluated_depsgraph_get()
    for slot,label,target in ((3,GLOW,light),(2,NECK,neck)):
        tr=h.data.materials[slot].node_tree.evaluated_get(dg)
        same(tr.nodes[label].outputs[0].default_value,target)
    for ob in tapers(s):
        keys=ob.data.shape_keys.key_blocks
        same(keys[TAPER].value,lock)
        same(keys[TRAVEL].value,4*lock*(1-lock))


def check_sweep(s):
    def tree(o):
        return bvh(points(o),tris(o))
    locks=tapers(s)
    h=s.objects[HEAD]
    tests=[]
    # Cross sampled independent controls, including zero, blink and tiny mouth opening.
    for shape in (0.,.5,1.):
        jaw_settings(s,(shape,1.,1.,1.))
        for close,look,part in ([(b,0,0) for b in (*np.linspace(0,1,11),.84,.95)]
                                +[(0,-1,.12),(0,1,.12)]):
            expression(s,close,look)
            h.data.shape_keys.key_blocks['Fcl_MTH_A'].value=part
            bpy.context.view_layer.update()
            tests.append([tree(o) for o in (h,s.objects[CAP],s.objects[QUILLS])])
    expression(s)
    h.data.shape_keys.key_blocks['Fcl_MTH_A'].value=0.
    for x in np.linspace(0,1,49):
        jaw_settings(s,(1.,1.,1.,x))
        for o in locks:
            t=tree(o)
            assert not t.overlap(t),(x,'self',o.name)
            for i,test in enumerate(tests):
                assert not any(t.overlap(other) for other in test),(x,i,o.name)
    return dict(stops=49,states=len(tests),hits=0)


def settings(s,values,pieces):
    h=s.objects[HEAD]
    for name,v in zip(KNOBS,values,strict=True):
        h[name]=float(v)
    h.update_tag()
    bpy.context.view_layer.update()
    d,_,_,_,_,light=values
    dg=bpy.context.evaluated_depsgraph_get()
    for label in (DROP,STEM,HOLLOW,VEIL,TIP):
        obs=necks(s)
        target=values[KNOBS.index(label)]
        if label==VEIL:
            obs=side_locks(s)
        elif label==TIP:
            obs=tapers(s)
            target*=h[TAPER]
        elif label==DROP:
            obs.extend(s.objects[k] for k in (CAP,QUILLS))
        for ob in obs:
            assert abs(ob.data.shape_keys.key_blocks[label].value-target)<.00001
    for i in (2,3):
        tree=h.data.materials[i].node_tree.evaluated_get(dg)
        assert abs(tree.nodes[LIGHT].outputs[0].default_value-light)<.00001
    mm=frame(s,pieces)[-1]
    for n in SOCKETS:
        assert abs(s.objects[n].delta_location.z+d*LOWER*.001*mm)<1.e-8


def matches(before):
    for (o,p),(other,q) in itertools.combinations(before.items(),2):
        tree=KDTree(len(q))
        for i,x in enumerate(q):
            tree.insert(x,i)
        tree.balance()
        pairs=np.array([(i,tree.find(x)[1]) for i,x in enumerate(p) if tree.find(x)[2]<.001])
        assert len(pairs)==(76 if other.name==GUIDE else 38)
        yield o,other,pairs


def seam(s,before,pieces):
    pairs=list(matches(before))
    peak=0.
    ring=s.objects['Neck | standing ribbon']
    ribbon=bvh(points(ring),tris(ring))
    for d,e,f in itertools.product((0.,.5,1.),repeat=3):
        settings(s,(d,e,f,1.,1.,1.),pieces)
        xyz={o:points(o) for o in before}
        for a,b,k in pairs:
            peak=max(peak,float(np.linalg.norm(xyz[a][k[:,0]]-xyz[b][k[:,1]],axis=1).max()))
        for o in necks(s)[:2]:
            assert not ribbon.overlap(bvh(xyz[o],tris(o))),(o.name,d,e,f)
    assert peak<.001
    return dict(states=27,pairs=[len(k) for a,b,k in pairs],max_error_mm=peak,ribbon=0)


def surface_check(s,before,a,mm):
    rows={}
    for o,p in before.items():
        q=(points(o)-a['midpoint'])/mm
        faces=tris(o)
        faces=faces[np.max(np.linalg.norm(q[faces]-p[faces],axis=2),axis=1)>.001]
        m,area=norms(p,faces)
        n,now=norms(q,faces)
        cos=(m*n).sum(1)
        ratio=now/area
        i=cos.argmin()
        rows[o.name]=dict(count=len(faces),cos=float(cos.min()),low=float(ratio.min()),
                          high=float(ratio.max()),worst=faces[i].tolist())
    return rows


def collisions(s,steps):
    h=s.objects[HEAD]
    tree=bvh(points(h),tris(h))
    out={}
    for t in steps:
        h[VEIL]=float(t)
        h.update_tag()
        bpy.context.view_layer.update()
        for o in side_locks(s):
            assert abs(o.data.shape_keys.key_blocks[VEIL].value-t)<.0001
            p=points(o)
            T=tris(o)
            hair=bvh(p,T)
            pairs=tree.overlap(hair)
            same=[(i,j) for i,j in hair.overlap(hair) if i<j and set(T[i]).isdisjoint(T[j])]
            if pairs or same:
                out.setdefault(o.name,[]).append([round(t,3),len(pairs),len(same)])
    return out


def shoulder(s):
    h,b,g=necks(s)
    pairs=list(matches({o:points(o) for o in (h,b,g)}))
    rig=h.parent
    head=rig.pose.bones['head']
    base=rig.matrix_world@head.matrix
    pivot=base.to_translation()
    sockets={s.objects[k]:s.objects[k].matrix_world.copy() for k in SOCKETS}
    locks=side_locks(s)+tapers(s)
    mantles={o.name for o in locks if 'temple mantle.' in o.name}
    assert len(mantles)==2
    ring=s.objects['Neck | standing ribbon']
    cloth=[s.objects[name] for name in ('torso · R01.Foundation · fitted broadcloth',
           'torso · R01.Coquette · pointed yoke','Gathered cap.R','Top velvet.R','Gathered cap.L','Top velvet.L')]
    pieces=[h,b,g,ring,s.objects[CAP],s.objects[QUILLS],*locks]
    start={o:points(o) for o in pieces}
    tri={o:tris(o) for o in pieces if o!=g}
    rows=[]
    angles=itertools.product((*range(-15,16,3),-8,8),range(-8,9,2))
    for yaw,pitch in angles:
        m=Matrix.Rotation(np.radians(yaw),4,'Z')@Matrix.Rotation(np.radians(pitch),4,'X')
        change=Matrix.Translation(pivot)@m@Matrix.Translation(-pivot)
        head.matrix=rig.matrix_world.inverted()@change@base
        for o,mat in sockets.items():
            o.matrix_world=change@mat
        bpy.context.view_layer.update()
        np.testing.assert_allclose(rig.matrix_world@head.matrix,change@base,atol=1e-6,rtol=0)
        pos={o:points(o) for o in pieces}
        trees={o:bvh(pos[o],tri[o]) for o in tri}
        R=np.array(change)
        rigid=0.
        response={}
        for o in locks:
            target=start[o].copy()
            k=o.data.shape_keys.key_blocks.get(LABEL)
            if k:
                response[o.name]=k.value
                sign=1 if start[o][0,0]>0 else -1
                target+=fade(1450,1320,target[:,2])[:,None]*np.array([11*sign,-11,4.5])*k.value
            rigid=max(rigid,float(np.linalg.norm(pos[o]-target@R[:3,:3].T-1000*R[:3,3],axis=1).max()))
        gap=max(float(np.linalg.norm(pos[a][k[:,0]]-pos[u][k[:,1]],axis=1).max()) for a,u,k in pairs)
        assert response.keys()==mantles, response
        assert rigid<.002 and gap<.001,(yaw,pitch,rigid,gap)
        contacts={}
        for garment in cloth:
            trees[garment]=bvh(points(garment),tris(garment))
        for a in [h,b,*locks]:
            for obj in ([ring] if a in (h,b) else [ring,h,b,s.objects[CAP],s.objects[QUILLS],*cloth]):
                hits=trees[a].overlap(trees[obj])
                if hits:
                    contacts[a.name+' / '+obj.name]=len(hits)
        rows.append(dict(yaw=yaw,pitch=pitch,rigid_mm=rigid,gap_mm=gap,contacts=contacts,weight=response))
        assert not contacts,(yaw,pitch,contacts)
    assert len(rows)==117
    for name in mantles:
        assert any(row['weight'][name]>0 for row in rows), name
    return rows
