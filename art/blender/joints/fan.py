"""Spread the asymmetric pull of the rear axillary fold in forward lifts."""
import numpy as np
from .model import SIDES, update, arr
from .poses import aim, vectors
from .rhythm import surface_patch, basis
from .membrane import store_local
from .mantle import distribute
from .skin import key
from .surface import ramp
from .girdle import sig,signal


def smooth(sheet, patch, edge):
    # Share a correction with its neighbours before changing basis.
    i,j = edge
    count = np.bincount(i)[patch,None]
    for _ in range(4):
        step = np.zeros_like(sheet)
        np.add.at(step,i,sheet[j]-sheet[i])
        sheet[patch] += .34*step[patch]/count
    return sheet


def pay_out(actor):
    # The gripping range uses the existing anterior pair. Beyond it the
    # blade begins to roll underneath the posterior fold. The skin travels
    # around that changing corner, rather than stretching one edge row.
    rig = actor.rig
    patches = {s:surface_patch(actor.body,tag)[1:] for s,tag in SIDES.items()}
    for s in SIDES:
        signal(rig,'open',s,dict(e=sig('elevation',s)), 'min(5,max(0,(e-68)/20))')
        signal(rig,'fan',s,dict(p=sig('plane',s)), 'pow(p*p*(3-2*p),2.3)')
    update()
    edges = arr(actor.body.data.edges,'vertices',2,'i')
    patch = np.concatenate([part for part,inf in patches.values()])
    edges = edges[np.isin(edges,patch).any(1)]
    edge = np.vstack([edges,edges[:,::-1]]).T
    pending = []
    for i in range(1,6):
        e = np.radians(68+20*i)
        for s in SIDES:
            r = aim(vectors(actor.initial[s])[0], [0.,-np.sin(e),-np.cos(e)])
            actor.apply(s,r,r)
        raw = actor.read()
        q = raw.copy()
        ids = np.concatenate([part for part,inf in patches.values()])
        x = abs(actor.p[ids,0])
        free = ramp(134,159,x)*ramp(277,232,x)
        for _ in range(4):
            q[ids] = distribute(actor,q,ids,free)
        shift = smooth(q-raw,patch,edge)
        for s in SIDES:
            ids,inf = patches[s]
            # The front of the arm is compressed, not under the same
            # tensile load. The travelling sheet ends at the medial seam.
            posterior = ramp(-10,39,actor.p[ids,1])
            q[ids] = raw[ids]+(.51+.49*posterior[:,None])*shift[ids]
            delta = store_local(rig,inf,q[ids]-raw[ids])
            pending.append((s,i,ids,delta,q[ids]))
    actor.reset()
    for s,i,ids,delta,_ in pending:
        key(actor.body, f'J2 | S3 fan {68+20*i:03d}'+SIDES[s],ids,delta,
            dict(t=sig('open',s),p=sig('fan',s)), 'p*('+basis(i,5)+')')
    update()
    residual = []
    for s,i,ids,_,target in pending:
        e = np.radians(68+20*i)
        r = aim(vectors(actor.initial[s])[0], [0.,-np.sin(e),-np.cos(e)])
        actor.apply(s,r,r)
        residual.append(np.max(np.linalg.norm(actor.read()[ids]-target,axis=1)))
    actor.reset()
    print('Forward fan inverse residual mm:',max(residual))
    assert max(residual)<.002
    return actor
