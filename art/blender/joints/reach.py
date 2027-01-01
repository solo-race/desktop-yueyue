"""Single reciprocal reach check. All controls are relative FK rotations.
Start from the previous test's hand frames and grip convention. No keyframing.
"""
import numpy as np
from math import radians, sqrt
from .model import SIDES, live, triangles, world, bvh
from .poses import aim, angle, turn, frame, I

DIGITS = ('index','middle','ring','pinky','thumb')
HAND = {s:frame(np.array([42*s,-48,-138]),np.array([0,-1,0])) for s in SIDES}
GRIP = {
    1: ((-4.39, -2.51, 6.19, 13.83), (0.63, 9.8, 19.64, 30.04), (1.99, 8.08, 14.8, 23.34), (3.08, 5.1, 12.87, 18.63), (8.43, -4.9, 0.83, 9.74)),
    -1: ((-14., 10.61, 15.36, 13.7), (-3.46, 5.48, -5.99, -17.56), (2.73, -16.54, -27.57, -38.03), (9.8, -33.15, -90.75, -88.67), (-9.13, -13.71, -7, -8))
}
# Humeral direction x,z. Forearm depth/rise (mm). Palm and thumb, arm roll.
FK = {
    1: (-0.05144, -0.39491, -34.58727, 11.1888, 0.56274, -0.87244, 108.14863, -7.92931),
    -1: (-0.02379, -0.54841, 10.35873, -0.72046, 0.25887, 0.86053, 65.01212, 12.0008)
}


def solve(a,s,params):
    _,socket,e,w=a.initial[s]
    dx,dz,y,z,ty,tz,tilt,roll=params
    d=np.array([s*dx,-sqrt(1-dx**2-dz**2),dz])
    v=np.array([-s*sqrt((w-e)@(w-e)-y*y-z*z),y,z])
    t=radians(tilt)
    palm=frame(np.array([-s,ty,tz]),np.array([0,np.cos(t),np.sin(t)]))@HAND[s].T
    upper=turn(d,roll)@frame(d,v)@frame(e-socket,w-e).T
    lower=aim(palm@(w-e),v)@palm
    return upper,lower,palm


def pose(a,params=FK,grip=GRIP):
    for s,tag in SIDES.items():
        a.apply(s,*solve(a,s,params[s]))
        for digit,(fan,*bend) in zip(DIGITS,grip[s],strict=True):
            prev=I
            yaw=turn(HAND[s][:,2],fan)
            for j,b in enumerate(bend,1):
                rot=yaw@turn(HAND[s][:,1],-s*b)
                a.rotate(digit+str(j)+tag,prev,rot)
                prev=rot
    return a.read()


def pads(a,s):
    tag=SIDES[s]
    groups=a.body.vertex_groups
    bones=a.rig.data.bones
    use={v.index for v in groups if v.name in bones and bones[v.name].use_deform}
    tips={groups[d+'3'+tag].index:d for d in DIGITS}
    zones={d:[] for d in DIGITS}
    for i in np.flatnonzero(s*a.p[:,0]>620):
        weights=a.body.data.vertices[i].groups
        k=max((g for g in weights if g.group in use),key=lambda g:g.weight).group
        if k in tips:
            zones[tips[k]].append(i)
    return zones


def contacts(a):
    q=a.read()
    t=triangles(live(a.body).data)
    hits={}
    for s,tag in SIDES.items():
        _,_,e,w=a.joints(s)
        centre=e-e[0]*(w-e)/(w[0]-e[0])
        tip=world(a.rig,np.array(a.bones['hand'+tag].tail))
        other=a.joints(-s)[2]
        x=-s*a.p[:,0]
        stem=bvh(q,t[((x>245)&(x<570))[t].any(1)])
        row={}
        for d,zone in pads(a,s).items():
            smallest=np.inf
            for i in zone:
                v,n,k,gap=stem.find_nearest(q[i])
                distance=np.copysign(gap,(q[i]-v)@n)
                if distance<smallest:
                    smallest=distance
                    delta=q[i]-other
            row[d]=dict(distance=smallest,xyz_from_elbow=delta)
        hits[tag[-1]]=dict(centre=centre,digits=row,wrist=angle(w-e,tip-w))
    hits["centre_delta"]=hits["l"]["centre"]-hits["r"]["centre"]
    return hits
