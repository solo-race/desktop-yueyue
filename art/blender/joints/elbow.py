"""Asymmetric elbow. Design the strained surface in the flexion bisector,
then invert a two-link planar linear blend to store it in bone-local space.
A continuous flexion driver interpolates each support pose. No frame data.
"""
from math import radians, sin, cos
from .model import SIDES, chain, update, world
from .poses import angle, vectors
from .surface import axes, ramp, bump
from .skin import key, weights, cardinal
from .girdle import sig
import numpy as np


def flexion(xyz, w, delta):
    x,y,z = xyz.T
    a = radians(delta*.5)
    c,h = cos(a),sin(a)
    load = sin(min(delta/96,1.)*1.570796)
    # The bend plane bisects the upper/lower shafts. Z here follows
    # the anatomical lateral side rather than an arbitrary rig roll.
    u,v = y-np.hypot(x,10)*.0525,z+1.4
    r = np.hypot(u,v)
    front,lateral = u/r,v/r
    fold = ramp(.13,.91,front)
    back = ramp(-.24,-.9,front)

    # Extensor surface and sides: carry the slack over a long continuous
    # arc. The bone is felt through the arc, not stuck on its end.
    y = y + load*(
        1.4*bump(-63,42,x)*ramp(.05,.86,front)-.5*bump(19,27,x)*ramp(.23,.88,front)
        -.72*bump(-56,38,x)*back-.36*bump(54,39,x)*back)
    span = 32.-7*ramp(-.24,.87,front) + (h/c)*np.maximum(y,0)*ramp(-.07,.65,front)
    k = np.tanh((x-1.3*back)/span)
    xx = c*x - h*k*y
    yy = c*y + h*k*x + (1-c)*y*(1-k*k)
    yy -= load*back*(1.5*bump(3.,18.1,x)*bump(.09,.67,lateral)
                     +.48*bump(2,38,x))
    zz = z + load*lateral*(
        1.36*bump(-4,20,x)*bump(-.27,.41,front)
        +1.22*bump(31,39,x)*bump(.20,.52,front)
        -.78*bump(3.,25,x)*bump(.33,.25,front))

    # The central skin row runs obliquely across the fossa. Adjacent
    # skin slides out along the fold as the arm closes. Use a compliant
    # limiting surface in the closing direction: positive separation,
    # an extended contact strip, then a gradual return to free flexion.
    center = 1.57-2.03*lateral-2.2*ramp(.64,.93,lateral)
    t = x-center
    d = abs(t)
    pressure = ramp(32,78,delta)*ramp(.385,.873,front)
    core = ramp(.27,.92,front)
    clearance = .339+.104*(1-core)
    yield_mm = 3.3+1.27*(1-core)+.58*ramp(.03,-.5,lateral)
    free = c*d-h*y-clearance
    # Smooth max of free half-opening and clearance. This limits the
    # contact in material space; measure the actual triangle gaps separately.
    gap = clearance + yield_mm*np.logaddexp(0.,free/yield_mm)
    # Twist the common yielding plane slightly at the rim, so that
    # the flexor surface rolls onto (not away from) the biceps.
    lip = ramp(9,30,d)
    mid = (-.32+5.4*lateral+4.37*ramp(.06,-.69,lateral)*(1-.38*lip)
           -1.55*bump(.5,.46,lateral)-.025*(d-9)
           -(.050-.041*ramp(53,103,delta))*(d-9)*bump(.56,.34,lateral))*bump(0,57,t)
    px = mid + np.tanh(t/3.7)*gap
    py = c*y+h*d + ((1-c)*y+.54*load)*bump(0,25+8*h,t)
    xx += pressure*(px-xx)
    yy += pressure*(py-yy)
    yy += fold*load*(1.98-2.04*core)*bump(.3,13,t)
    zz += load*lateral*fold*(1.28*bump(1,39,t)-.13*bump(0,10,t))
    # Shear both sides of the fold together. On flexion the contact
    # plane rolls from the biceps across the belly of brachioradialis.
    glide = ramp(37,79,delta)*ramp(2,22,yy)*bump(0,36,xx)*ramp(89,57,yy)
    xx -= glide*(3.15*np.tanh((zz-5.5)/8.55)+.131*(yy-32))
    # Solve for local deltas, not a camera-facing displacement.
    b = h*(2*w-1)
    den = c*c+b*b
    slide=((c*xx+b*yy)/den-xyz[:,0])
    lift=((-b*xx+c*yy)/den-xyz[:,1])
    return np.column_stack((slide,lift,zz-z))*ramp(112,69,abs(x))[:,None]


def elbow(body):
    q=world(body)
    for s,tag in SIDES.items():
        j=chain(body.parent,s,True)
        to_local=axes(j,s)
        ids=np.flatnonzero((s*q[:,0]>276)&(s*q[:,0]<558)&(q[:,2]>1190))
        xyz=(q[ids]-j[2])@to_local
        x,y,_=xyz.T
        rear=ramp(16,-22,y)
        # Forearm influence extends further toward the crease;
        # dorsal side has a more compact, distally shifted pivot.
        width=55-23*rear
        w=ramp(-width,width,x-3.1*rear+1.4)
        pronate=ramp(22,148,x)
        weights(body,ids,{"upperarm"+tag:1-w, "J2.Ulna"+tag:w*(1-pronate),
                          "forearm"+tag:w*pronate})
        bind=angle(*vectors(j))
        for step in range(1,12):
            d=flexion(xyz,w,step*12)@to_local.T
            name=f"J2 | hinge {step*12:03d}"+tag
            key(body,name,ids,d,dict(a=sig("flex",s)),
                cardinal(f"min(11,max(0,(a-{bind:.4f})/12))-{step}"))
    update()


def wrist(body):
    """Blend the end of pronation across the carpus. No change to the
    hand mesh or digit controls. The old bind transfers the radius into
    several metacarpals very unevenly over <10 mm of wrist skin.
    """
    q=world(body)
    for s,tag in SIDES.items():
        j=chain(body.parent,s,True)
        t=(q-j[3])@vectors(j)[1]
        ids=np.flatnonzero((t>-37)&(t<25))
        a=ramp(-35,21,t[ids])
        f=ramp(24,5,t[ids])
        cols={}
        for k,i in enumerate(ids):
            for g in body.data.vertices[i].groups:
                name=body.vertex_groups[g.group].name
                if name in body.parent.data.bones:
                    if name not in cols:
                        cols[name]=np.zeros(len(ids))
                    cols[name][k]=g.weight
        scale=(1-f)/sum(cols.values())
        influence={name:val*scale for name,val in cols.items()}
        influence["forearm"+tag]+=f*(1-a)
        influence["hand"+tag]+=f*a
        weights(body,ids,influence)
    update()
