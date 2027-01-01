"""Compression at the front of the shoulder during forward swings."""
from math import sin, cos, radians
import numpy as np
from .model import SIDES, update
from .poses import Pose, aim, vectors, turn
from .surface import ramp, bump
from .girdle import sig, signal, component
from .membrane import store_local, fair
from .skin import key


def side_arc(a,s,el,az,roll=-16):
    u,_=vectors(a.initial[s])
    lat=np.array([s*sin(radians(el)),0,-cos(radians(el))])
    yaw=turn([0,0,1],-s*az)
    swing=yaw@aim(u,lat)
    return turn(yaw@lat,s*roll)@swing


def compress(p,posed,s,ids,field):
    x,v,h=p[ids].T
    x=x*s+2.7*(s<0)
    v=v-28
    b=posed.copy()
    # As the elbow comes around to the front the anterior head shortens
    # and rolls away from the chest. Leave the pectoral edge at rest.
    shell=ramp(0,.78,field)
    front=shell*ramp(14,-31,v)*ramp(1333,1292,h)
    dx=front*(26*bump(195,53,x)+5*bump(162,19,x))
    dx+=shell*bump(1262,25,h)*bump(210,34,x)*bump(-1,38,v)*11.
    dy=front*(15*bump(176,27,x)-10*bump(218,30,x))
    dz=shell*(4*bump(1274,23,h)*bump(194,28,x))
    # Clavicular arc, anterior fold, deltoid cap and the broad
    # posterior surface. Distribute the rotation over the scapula.
    back=shell*ramp(12,49,v)
    dy+=back*(9*bump(173,28,x)-3*bump(214,26,x))
    dx+=back*(5*bump(211,31,x))
    dz+=shell*ramp(1292,1321,h)*4.5*bump(198,33,x)
    dx+=10*ramp(-5,-25,v)*ramp(1310,1283,h)*bump(279,48,x)*shell
    dx+=6*shell*bump(215,30,x)*bump(1286,24,h)*ramp(2,-27,v)
    # Let the anterior fold run out *below* the crest. Move skin from
    # the taut scapular plane toward the deltoid rather than tilting it.
    roll=shell*ramp(1272,1311,h)*ramp(-10,-37,v)
    dx-=8.2*roll*bump(201,24,x)
    dy-=11.5*roll*bump(193,35,x)
    dz-=2.8*shell*bump(199,18,x)*bump(-25,21,v)*ramp(1303,1321,h)
    posterior=shell*bump(1251,25,h)*ramp(1,30,v)
    dx+=3.8*posterior*bump(210,29,x)
    dy+=10*posterior*bump(225,35,x)
    dz-=1.8*posterior*bump(219,31,x)
    dz-=5.*shell*bump(1255,17,h)*bump(204,24,x)*bump(3,23,v)
    # Counter shear where the collar overhangs the inner pectoral border.
    lip=ramp(0,.83,field)*bump(1292,29,h)*bump(178,27,x)*ramp(-12,-55,v)
    dx+=10.4*lip
    dy+=5.*lip
    # Pressure against the fixed chest peaks on the inside of the
    # upper biceps, then promptly releases before the elbow.
    pressure=ramp(6,-25,v)*ramp(1326,1286,h)*bump(298,32,x)
    dx+=7.3*shell*pressure
    dx-=3.5*posterior*bump(203,34,x)
    dy+=10*posterior*bump(206,42,x)
    # Wrap the medial sleeve of skin forward without pinning the
    # bottom of the axilla to the anterior lip.
    anterior=shell*ramp(13,-19,v)*bump(1276,31,h)
    dx-=anterior*(22*bump(205,37,x)+3*bump(239,45,x))*ramp(165,194,x)
    dy-=anterior*(23*bump(222,53,x))*ramp(171,202,x)
    dz-=3.5*anterior*bump(210,39,x)
    dx+=7.9*shell*bump(185,23,x)*bump(1256,15,h)*ramp(17,-31,v)
    dy+=5.5*shell*bump(185,23,x)*bump(1256,15,h)*ramp(17,-31,v)
    b[ids]+=np.column_stack((dx*s,dy,dz))*ramp(332,296,x)[:,None]
    return b


def forward(body,p,sides):
    a=Pose(body)
    rig=a.rig
    for s,tag in SIDES.items():
        args,t=component(rig,'upperarm'+tag,[s,0,0])
        signal(rig,'lateral',s,args,t)
        signal(rig,'fold',s,dict(u=sig("lateral",s),r=sig('reach',s)),
               "min(1,1.13*r+.33*min(1,max(0,(.53-u)/.53))*min(1,2*r))")
    update()
    pending=[]
    stops=(45,70)
    for i,el in enumerate(stops):
        for s,tag in SIDES.items():
            r=side_arc(a,s,el,92)
            a.apply(s,r,r)
        posed=a.read()
        for s,tag in SIDES.items():
            ids,field,influence=sides[s]
            ext=np.flatnonzero((s*p[:,0]>=278)&(s*p[:,0]<332)&(p[:,2]>1200))
            ids=np.r_[ids,ext]
            field=np.r_[field,np.ones(len(ext))]
            influence={k:np.r_[v,np.full(len(ext),float(k=='upperarm'+tag))]
                       for k,v in influence.items()}
            target=compress(p,posed,s,ids,field)
            free=ramp(0,.14,field)*ramp(332,286,s*p[ids,0])
            target=fair(body.data,a.p,target,ids,free,293,fold=True)
            # Anterior expansion lives in the local volume *between* the
            # chest wall and the medial humerus; displace the full sheet.
            sx,sy,sz=target[ids].T
            c=a.joints(s)[1]
            up=(el-45)/25
            near=ramp(136-3*up,189-16*up,s*sx)
            ax=bump(c[2]-23,32,sz)*bump(c[1]-41,37,sy)
            target[ids,0]-=s*(12.8-3.9*up)*near*ax*free*ramp(232,188,s*sx)
            d=store_local(rig,influence,target[ids]-posed[ids])
            pending.append((s,i,ids,d,target[ids]))
    a.reset()
    for s,i,ids,delta,_ in pending:
        key(body,f"J2 | forward {45+25*i:03d}"+SIDES[s],ids,delta,
            dict(a=sig('elevation',s),f=sig('fold',s)),
            "f*min(1,max(0,"+("(a-45)" if i else "(70-a)")+"/25))")
    update()
    for s,i,ids,_,goal in pending:
        rot=side_arc(a,s,stops[i],92)
        a.apply(s,rot,rot)
        assert np.max(np.linalg.norm(a.read()[ids]-goal,axis=1))<.002
    a.reset()
