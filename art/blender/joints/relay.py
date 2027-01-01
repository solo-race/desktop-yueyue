"""Transport the cap towards the anterior shaft as the scapula protracts."""
import numpy as np
from .model import SIDES, unit, update, arr, triangles, live
from .membrane import store_local
from .mantle import distribute
from .forward import side_arc
from .rhythm import surface_patch
from .surface import bump,ramp
from .skin import key
from .fan import smooth
from .girdle import sig


def wrap(a,s,q,ids):
    align = np.array([s,1.,1.])
    x,y,z = (a.p[ids]*align).T
    x=x+2.7*(s<0)
    p=q[ids]*align
    c,e=a.joints(s)[1:3]*align
    u=unit(e-c)
    l=unit(np.cross(u,[0.,0.,-1.]))
    n=unit(np.cross(u,l))
    t=(p-c)@u
    # Spread the anterior attachment over the humeral head.
    w=ramp(127,158,x)*ramp(251,216,x)
    ridge=w*ramp(1287,1319,z)*bump(-14,27,y)*bump(172,27,x)
    p+=ridge[:,None]*(14.*u+12.6*n-2.6*l)
    p[:,2]+=6.9*w*ramp(1305,1336,z)*bump(17,36,y)*bump(161,30,x)
    # The posterior deltoid advances with its insertion on the shaft.
    arm=ramp(177,195,x)*ramp(261,221,x)
    side=arm*ramp(25,55,y)
    spread=side*ramp(1352,1307,z)
    p+=spread[:,None]*(-6.*l+5.*u+6.*n)
    p+=(side*bump(54,24,t)*bump(1300,36,z))[:,None]*(2.3*l+2.*u)
    p-=(ramp(167,191,x)*ramp(255,226,x)*ramp(1310,1339,z)*bump(4,17,y))[:,None]*(1.65*n)
    q[ids]=p*align


def slide(p, ids, edges, weights, rate, steps):
    """Redistribute the turn over unequal edge lengths, not just the central row."""
    i,j=edges
    for _ in range(steps):
        d=p[j]-p[i]
        inv=1./np.linalg.norm(d,axis=1)
        m=np.zeros_like(p)
        np.add.at(m,i,d*inv[:,None])
        p[ids]+=rate*weights[:,None]*m[ids]/np.bincount(i,inv)[ids,None]


def balance(a,raw,q,ids,s):
    t=triangles(live(a.body).data)
    tri=t[np.isin(t,ids).any(1)]
    c,e=a.joints(s)[1:3]
    u=unit(e-c)
    l=unit(np.cross(u,[0.,0.,-1.]))*s
    t,r=((q[ids]-c)@np.stack([u,l],axis=1)).T
    x,y,z=a.p[ids].T
    x=abs(x)+2.7*(s<0)
    w=ramp(124,155,x)*ramp(276,242,x)
    back=ramp(10,55,y)
    head=w*ramp(1286-40*back,1315-33*back,z)
    A,B,C=q[tri].transpose(1,0,2)
    norm=np.zeros_like(raw)
    normals=np.cross(B-A,C-A)
    for i in tri.T:
        np.add.at(norm,i,normals)
    field=unit(norm[ids])
    edge=arr(a.body.data.edges,'vertices',2,'i')
    edges=edge[np.isin(edge,ids).any(1)]
    both=np.vstack([edges,edges[:,::-1]]).T
    # Carry excess over the acromion or toward the shaft, instead
    # of inflating the lateral pole of the posterior head.
    head*=1.-.58*ramp(13,32,r)*ramp(53,17,t)
    transfer=np.zeros_like(raw)
    transfer[ids]=head[:,None]*field
    for _ in range(3):
        transfer=smooth(transfer,ids,both)
    transfer=transfer[ids]
    # With the same fixed rim this signed difference measures the
    # volume swept by the changing sheet, not a closed body volume.
    def volume(p):
        a,b,d=(p[tri]-c).transpose(1,0,2)
        return (a*np.cross(b,d)).sum()/6
    before=volume(raw)
    for _ in range(2):
        v=volume(q)
        trial=q.copy()
        trial[ids]+=transfer
        gain=(before-v)/(volume(trial)-v)
        q[ids]+=gain*transfer
    error=abs(before-volume(q))
    assert error<100.,error  # 0.1 ml at the construction load


def bind(a):
    # One direction of transport per side. The weight is the load on
    # the whole forward arc, released as the blade turns overhead.
    # No reference to elbow, hand placement or the crossing gesture.
    patches={s:surface_patch(a.body,tag)[1:] for s,tag in SIDES.items()}
    for s in SIDES:
        r=side_arc(a,s,62,90)
        a.apply(s,r,r)
    raw=a.read()
    q=raw.copy()
    for s,(ids,_) in patches.items():
        wrap(a,s,q,ids)
    ids=np.concatenate([ix for ix,inf in patches.values()])
    x,y,z=a.p[ids].T
    free=ramp(128,158,abs(x))*ramp(265,232,abs(x))
    edge=arr(a.body.data.edges,'vertices',2,'i')
    edge=edge[np.isin(edge,ids).any(1)]
    both=np.vstack([edge,edge[:,::-1]]).T
    collar=ramp(128,147,abs(x))*ramp(258,221,abs(x))
    w=collar*ramp(1281,1308,z)*ramp(34,-5,y)
    w+=.44*collar*ramp(17,46,y)
    slide(q,ids,both,w,.57,40)
    q[ids]=distribute(a,q,ids,free*ramp(1277,1290,z))
    shift=q-raw
    back=ramp(4,47,y)
    shift[ids]*=ramp(1294-40*back,1318-40*back,z)[:,None]
    target=raw+smooth(shift,ids,both)
    w=ramp(139,174,abs(x))*ramp(250,220,abs(x))*ramp(1296,1321,z)*bump(-9,18,y)
    slide(target,ids,both,w,.54,14)
    for s,(ids,inf) in patches.items():
        balance(a,raw,target,ids,s)
    shift=target-raw
    print('Protraction transport (mm):',np.linalg.norm(shift,axis=1).max())
    pending={}
    for s,(ids,inf) in patches.items():
        pending[s]=store_local(a.rig,inf,shift[ids])
    a.reset()
    for s,tag in SIDES.items():
        key(a.body,'J2 | S3 wrap'+tag,patches[s][0],pending[s],
            dict(p=sig('plane',s),r=sig('reach',s),g=sig('release',s)),
            '(p*p*(3-2*p))*r*(1-.91*g)')
    update()
    for s in SIDES:
        r=side_arc(a,s,62,90)
        a.apply(s,r,r)
    result=a.read()
    keys=a.body.data.shape_keys.key_blocks
    for s,tag in SIDES.items():
        ids=patches[s][0]
        weight=keys['J2 | S3 wrap'+tag].value
        assert .8<weight<1. and np.linalg.norm(result[ids]-raw[ids]-weight*shift[ids],axis=1).max()<.002
    a.reset()
    return a


def ease(a):
    """Round the two corners of the old anterior cross-fade, locally.

    Convolving a positive ramp at x=0 with a uniform box of halfwidth h
    adds max(0, h-|x|)^2/(4*h). Apply this to compression and to the two
    travel limits. Rather than altering J2's forward keys (which extend
    into the distal arm), only add the difference within the shoulder.
    """
    from .girdle import signal
    keys = a.body.data.shape_keys.key_blocks
    base = arr(keys[0].data, 'co')
    transform = np.asarray(a.body.matrix_world.to_3x3()).T
    for s,tag in SIDES.items():
        signal(a.rig,'pressure',s,dict(u=sig('lateral',s),r=sig('reach',s)),
               '1.13*r+.33*(min(1,max(0,1-u/.53))+pow(max(0,.12-abs(1-u/.53)),2)/.48'
               '-pow(max(0,.12-abs(u/.53)),2)/.48)*(min(1,2*r)-pow(max(0,.12-abs(2*r-1)),2)/.48)')
        signal(a.rig,'settle',s,dict(x=sig('pressure',s)),
               'min(1,x)-pow(max(0,.11-abs(x-1)),2)/.44')
        signal(a.rig,'travel',s,dict(a=sig('elevation',s)),
               'min(1,max(0,(a-45)/25))+pow(max(0,7-abs(a-45)),2)/700-pow(max(0,3-abs(a-70)),2)/300')
        ids = surface_patch(a.body,tag)[1]
        decay = ramp(278,254,s*a.p[ids,0])
        p = arr(keys['J2 | forward 045'+tag].data,'co')
        q = arr(keys['J2 | forward 070'+tag].data,'co')
        # w * (p + t * (q-p)), minus the existing linear pair.
        pressure = dict(w=sig('settle',s),f=sig('fold',s))
        position = dict(**pressure,t=sig('travel',s),a=sig('elevation',s))
        for layer,c,params,expr in (
                ('load',p-base,pressure, 'w-f'),
                ('ease',q-p,position, 'w*t-f*min(1,max(0,(a-45)/25))')):
            d = 1000*decay[:,None]*(c[ids]@transform)
            key(a.body,'J2 | S3 '+layer+tag,ids,d,params,expr)
    update()
    return a
