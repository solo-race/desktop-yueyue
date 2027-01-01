"""Split only inside the shoulder field. Carry each new sample through FK."""
import bmesh
from .surface import ramp,bump
from .mantle import distribute
from .fibres import roll
from mathutils.kdtree import KDTree
import numpy as np
from .membrane import store_local
from .model import arr, world, update, SIDES, unit
from .poses import Pose
from .rhythm import surface_patch, STOPS


def cut(actor):
    """Keep old indices, all material channels, UV seams, weights and keys."""
    body = actor.body
    m = body.data
    ids = np.concatenate([surface_patch(body, tag)[1] for tag in SIDES.values()])
    x = abs(actor.p[:,0])
    e = arr(m.edges, 'vertices', 2, 'i')
    e = e[np.isin(e,ids).all(1) & (x[e]<247.).all(1)]
    bm = bmesh.new()
    bm.from_mesh(m)
    bm.verts.ensure_lookup_table()
    assert all(len(f.verts) in (3,4) for f in bm.faces)
    links = [bm.edges.get((bm.verts[i],bm.verts[j])) for i,j in e]
    faces = {f for edge in links for f in edge.link_faces}
    cut_edges = set(links)
    quads = np.array([[v.index for v in f.verts] for f in faces
                      if len(f.verts)==4 and set(f.edges)<=cut_edges])
    bmesh.ops.subdivide_edges(bm, edges=links, cuts=1, use_grid_fill=True, smooth=0.)
    # Do not leave collinear corners of transition n-gons to flip as the
    # deformed surface changes the diagonal at playback time.
    ends = [f for f in bm.faces if len(f.verts)>4]
    bmesh.ops.triangulate(bm, faces=ends, ngon_method='BEAUTY')
    bm.to_mesh(m)
    bm.free()
    m.update()
    update()
    p = world(body)
    n = len(actor.p)
    np.testing.assert_array_equal(actor.p,p[:n])
    assert np.min(abs(p[n:,0]))>126 and np.max(abs(p[n:,0]))<247 and p[n:,2].min()>1195
    assert len(p)==n+len(e)+len(quads)
    tree = KDTree(len(p)-n)
    for i in range(n,len(p)):
        tree.insert(p[i],i)
    tree.balance()
    rows = []
    for sources in (e,quads):
        near = [tree.find(pt) for pt in p[sources].mean(1)]
        assert max(d for _,i,d in near)<.001
        rows.append((np.array([i for _,i,d in near]),sources))
    assert len(set(np.concatenate([i for i,v in rows])))==len(p)-n
    return rows


def sample(p,t,rows):
    """Quadratic reconstruction on the tangent planes of both sides.
    Using evaluated, not bind, geometry avoids gluing the midpoints to
    a straight chord across the axillary return or a sharp cap facet.
    """
    i,j,k = t.T
    d = np.cross(p[j]-p[i],p[k]-p[i])
    normals = np.zeros_like(p)
    for v in t.T:
        np.add.at(normals, v, unit(d))
    norm = np.linalg.norm(normals,axis=1,keepdims=True)
    normals[norm[:,0]>0] /= norm[norm[:,0]>0]
    q = np.empty((len(p)+sum(len(ii) for ii,s in rows),3))
    q[:len(p)] = p
    for new,orig in rows:
        panel = p[orig]
        center = panel.mean(1)
        n = normals[orig]
        step = ((panel-center[:,None,:])*n).sum(2,keepdims=True)*n
        q[new] = center + .5*step.mean(1)
    return q


def loosen(a, q, ids, el):
    """Distribute local bending over the refined material, not the skeleton."""
    ed = arr(a.body.data.edges,'vertices',2,'i')
    ed = ed[np.isin(ed,ids).any(1)]
    i,j = np.vstack([ed,ed[:,::-1]]).T
    tri = arr(a.body.data.loop_triangles,'vertices',3,'i')
    ia,ib,ic = tri[np.isin(tri,ids).any(1)].T
    x,y,h = a.p[ids].T
    w = ramp(251,233,abs(x))*(.75+.25*ramp(137,167,abs(x)))
    k = .04 + .96*ramp(6,51,el)
    w *= (.40+.27*ramp(14,45,abs(y-28))+.25*ramp(1295,1330,h))*k
    for s in SIDES:
        roll(a,q,ids[s*x>0],s,el)
    side = ramp(158,190,abs(x))*ramp(247,212,abs(x))*ramp(1323,1292,h)
    side *= ramp(1.,30.,abs(y-28.))*ramp(80.,48.,abs(y-28.))*ramp(103,165,el)
    settle = ramp(58,11,el)*bump(196.,28.,abs(x))*bump(-17.,24.,y)
    settle *= bump(1289.+.53*(abs(x)-196.),22.,h)
    for cycle in range(24):
        normal = np.zeros_like(q)
        f = unit(np.cross(q[ib]-q[ia],q[ic]-q[ia]))
        for indices in (ia,ib,ic):
            np.add.at(normal,indices,f)
        n = unit(normal[ids])
        v = q[j]-q[i]
        inv = 1/np.linalg.norm(v,axis=1)
        mean = np.zeros_like(q)
        np.add.at(mean,i,v*inv[:,None])
        step = mean[ids] / np.bincount(i,inv)[ids,None]
        travel = w + .64*settle if cycle<10 else side+.98*settle
        q[ids] += travel[:,None]*(.038*step+.50*(n*step).sum(1,keepdims=True)*n)
    free = ramp(260,239,abs(x))*(.53+.47*ramp(6,29,el))
    q[ids] = distribute(a,q,ids,free)
    return q


def refine(actor):
    """One refinement, not a global subdivision modifier. The displacement
    of each new point is solved after the actual armature evaluation."""
    body = actor.body
    n = len(actor.p)
    t = arr(body.data.loop_triangles,'vertices',3,'i')
    rows = cut(actor)
    a = Pose(body,master=actor.master)
    print('Shoulder cuts:', [len(row) for row,_ in rows], 'original:',n,'now:',len(a.p))
    keys = body.data.shape_keys.key_blocks
    patches = {s:surface_patch(body,tag)[1:] for s,tag in SIDES.items()}
    assert sum((idx>=n).sum() for idx,w in patches.values()) == len(a.p)-n
    local = np.array(body.matrix_world.inverted().to_3x3())
    pending = []
    for el in STOPS:
        raw = a.test(el,19)
        goal = sample(raw[:n],t,rows)
        ids = np.concatenate([group for group, w in patches.values()])
        goal = loosen(a,goal,ids,el)
        for s,tag in SIDES.items():
            ids,inf = patches[s]
            k = keys[f'J2 | S3 mantle {el:03d}'+tag]
            delta = store_local(a.rig,inf,goal[ids]-raw[ids])
            verts = arr(k.data,'co')
            verts[ids] += (.001*delta)@local.T
            pending.append((k,verts,el,ids,goal[ids]))
    a.reset()
    for k,verts,_,_,_ in pending:
        k.data.foreach_set('co',verts.ravel())
    update()
    residual = max(np.linalg.norm(a.test(el,19)[ids]-target,axis=1).max()
                   for k,pts,el,ids,target in pending)
    print('Refined morphology residual mm:',residual)
    assert residual<.002
    a.reset()
    return a
