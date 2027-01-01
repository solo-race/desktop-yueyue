"""Offline relaxation and inverse skinning. No handlers needed in the blend."""
from .model import arr
import numpy as np


def store_local(rig, influences, change):
    # The Jacobian of the armature modifier (linear skinning, no envelopes).
    # Object and rig have identical, uniform scale and no relative rotation.
    J=np.zeros((len(change),3,3))
    for name,weight in influences.items():
        b=rig.pose.bones[name]
        J += weight[:,None,None]*np.array(b.matrix_channel.to_3x3())
    assert np.min(np.linalg.det(J))>.035
    return (np.linalg.inv(J)@change[:,:,None])[:,:,0]


def fair(mesh,bind,goal,ids,freedom,cycles=95,fold=False):
    """Keep local pitch and penalize both axial shear and edge collapse.
    Per-pose solve, fixed boundary. Quads include both diagonal constraints.
    """
    active=np.zeros(len(bind),bool)
    active[ids]=freedom>0
    edges=arr(mesh.edges,'vertices',2,'i')
    e=edges[active[edges].any(axis=1)]
    loops=arr(mesh.loops,'vertex_index',1,'i').ravel()
    head=arr(mesh.polygons,'loop_start',1,'i').ravel()
    quad=head[arr(mesh.polygons,'loop_total',1,'i').ravel()==4]
    ring=loops[quad[:,None]+np.arange(4)]
    ring=ring[active[ring].any(axis=1)]
    d=ring[:,[0,2,1,3]].reshape(-1,2)
    # Work only on this patch and the pinned first neighbors.
    chart=np.unique(np.r_[e.ravel(),d.ravel(),ids])
    i,j=np.searchsorted(chart,np.concatenate([e,d])).T
    k=np.searchsorted(chart,ids)
    free=np.zeros(len(chart))
    free[k]=freedom
    aim=goal[chart]
    ref=bind[chart]
    r=aim.copy()
    norm=lambda x:np.linalg.norm(x,axis=1)
    width=norm(ref[j]-ref[i])
    spr=np.where(np.arange(len(i))<len(e),1.,.32)
    # A membrane redistributes stress; the target surface retains
    # anatomical features (do not shrink-wrap a cylinder).
    center=np.zeros((len(r),len(r)))
    ia,ja=i[:len(e)],j[:len(e)]
    center[ia,ja]=center[ja,ia]=1
    center/=np.maximum(1,center.sum(axis=1,keepdims=True))
    center-=np.eye(len(r))
    center[free==0]=0
    adj=center.T.copy()
    # Share bending energy between the broad, sweeping folds at the
    # front & rear, without blunting the center of the hollow.
    bend=(.65+.89*np.clip((np.abs(ref[:,1]-28)-31)/18.,0,1))[:,None]
    # The axillary fan turns very rapidly into a row on the humerus.
    # Distribute its curvature over both sides of the insertion.
    turn=np.exp(-(((np.abs(ref[:,0])-206)/33)**2+((ref[:,2]-1265)/23)**2))
    bend+=1.28*turn[:,None]
    if fold:
        bend[:] = 3.6+3.*(ref[:,1:2]<3.)
        # Control all four corners of each quad. The mean incident normal
        # supplies the local tangent plane; penalize approaching inversion.
        sets=np.vstack([np.roll(ring,k,axis=1)[:,:3] for k in range(4)])
        t=np.searchsorted(chart,sets)
        ai,bi,ci=t.T
        u0,v0,w0=ref[t].transpose(1,0,2)
        scale=norm(np.cross(v0-u0,w0-u0))
        height2=norm(u0-v0)**2+norm(u0-w0)**2+norm(v0-w0)**2
    for iteration in range(cycles):
        vec=r[j]-r[i]
        l=norm(vec)
        ratio=width/l
        strength=.21*(1-ratio)+2.35*(np.minimum(0,1-.61*ratio)+np.maximum(0,1-1.425*ratio))
        if fold:
            strength += 2.48*np.maximum(0,1-1.39*ratio)
        else:
            strength += 2.*np.maximum(0,1-1.51*ratio)
        diff=vec*(strength*spr)[:,None]
        step=.43*(aim-r)-(adj@(bend*(center@r)))
        np.add.at(step,i,diff)
        np.add.at(step,j,-diff)
        if fold and iteration>=105:
            u,v,w=r[t].transpose(1,0,2)
            actual=np.cross(v-u,w-u)
            average=np.zeros_like(r)
            for row in t.T:
                np.add.at(average,row,actual)
            n=average[t].sum(1)
            n/=norm(n)[:,None]
            signed=(actual*n).sum(1)
            delta=6.7*np.maximum(0,.56*scale-signed)/height2
            g=delta[:,None]*n
            np.add.at(step,ai,np.cross(v-w,g))
            np.add.at(step,bi,np.cross(w-u,g))
            np.add.at(step,ci,np.cross(u-v,g))
        r += (.032 if fold else .052)*free[:,None]*step
    result=goal.copy()
    result[ids]=r[k]
    return result
