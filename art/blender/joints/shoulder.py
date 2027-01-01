"""Bone weights and pose-space shoulder deformation, in material coordinates."""
import numpy as np
from .model import SIDES, update
from .poses import Pose
from .surface import ramp, bump
from .membrane import store_local, fair
from .skin import key, weights, cardinal
from .girdle import sig


def attachment(body,p,s):
    groups=body.vertex_groups
    tag=SIDES[s]
    # Move the old channel intact to the A-pose wall follower. Individual
    # weights outside the defined arm/shoulder field need no adjustment.
    x,_,z=p.T
    arm = groups["upperarm"+tag]
    wall = groups.new(name="J2.Wall"+tag)
    for v in body.data.vertices:
        if s*x[v.index] < 278:
            old = next((g.weight for g in v.groups if g.group==arm.index),0.)
            if old:
                wall.add([v.index],old,'REPLACE')
                arm.remove([v.index])
    ids=np.flatnonzero((s*x>126)&(s*x<278)&(z>1195))
    names={g.index:g.name for g in groups if g.name in body.parent.data.bones}
    wt=np.zeros((len(ids),len(groups)))
    for j,i in enumerate(ids):
        for g in body.data.vertices[i].groups:
            if g.group in names:
                wt[j,g.group]=g.weight
    a=wt[:,groups["J2.Wall"+tag].index]+wt[:,groups["shoulder"+tag].index]
    active=(a>.5)|(s*x[ids]>231)
    ids=ids[active]
    wt=wt[active]
    a=a[active]
    wt/=wt.sum(1,keepdims=True)
    u,v,h=p[ids].T
    u=s*u+2.7*(s<0)
    v=v-28
    # The load divides between the thorax, clavicle, glenoid and upper arm.
    # Avoid using a linear X wedge right across the deltoid.
    sole=ramp(1296,1257,h)
    field=ramp(126,177,u)*ramp(.5,.8,a)
    field=np.maximum(field,ramp(231,252,u))
    cap=ramp(1298,1327,h)*ramp(55,24,abs(v))
    hum=ramp(154+7*sole,247-6*sole,u-4*cap+3*ramp(30,52,v))
    scap=(1-hum)*ramp(143,212,u+v*.21-sole*5)
    guard={names[k]:w*(1-field) for k,w in enumerate(wt.T) if k in names and w.max()>0}
    influence={**guard, "J2.Clavicle"+tag:field*(1-hum-scap),
               "J2.Scapula"+tag:field*scap,"upperarm"+tag:field*hum}
    weights(body,ids,influence)
    return ids,field,influence


def drape(p,q,posed,s,ids,field,elevation):
    # Material coordinates remain attached to the skin as the armpit
    # changes direction. Centerline of the hollow lies between the
    # clavicular & latissimus fans, not halfway down the side wall.
    x,v,h=p[ids].T
    x=s*x+2.7*(s<0)
    v=v-28
    a=s*q[ids,0]+2.7*(s<0)
    low=ramp(59,2,elevation)
    up=ramp(27,104,elevation)
    high=max(0,elevation-72)/45
    reach=up*(.52+.48*high)
    hold=ramp(.0,.73,field)
    apron=ramp(.0,.24,field)
    underside=ramp(1292,1256,h)*ramp(65,33,abs(v))
    front=bump(-28,12,v)
    back=bump(23,14,v)
    well=bump(0,16,v)
    slide=underside*hold
    u=a-5*ramp(0,-31,v)+2*ramp(0,32,v)
    ax=posed.copy()
    dx=np.zeros_like(a)
    dy=np.zeros_like(a)
    dz=np.zeros_like(a)
    # Medial skin returns to the arm under compression instead of
    # diving toward/through the fixed ribs. The new hollow carries an
    # oblique crease. Under tension it moves UP rather than OUT.
    dx -= slide*low*(14.8+1.5*back)*bump(204,25,u)
    dz -= slide*low*12.2*bump(216,28,u)
    dx -= slide*reach*(29+2.4*back+.25*well)*bump(196,27,u)
    dz += slide*up*(4.4*well+1.1-3.5*front-2.2*back)*bump(202,32,u)
    dz -= slide*high*6*bump(217,31,u)
    dx -= underside*apron*bump(180,12,u)*(5.5+3.8*high)
    dz += underside*apron*bump(181,15,u)*(5*up+well*2.2)
    # Pinch into the front and back folds, preserving the step into
    # the round belly below the anterior deltoid.
    axillary=hold*bump(1259,17,h)*bump(195,27,x)
    dy += axillary*(-3.7*front+3*back+1.2*well)
    dy += hold*2.1*bump(1267,18,h)*bump(221,19,x)*bump(-28,24,v)
    # Clavicle is a low plane; only the acromial end rolls over the cap.
    crest=apron*ramp(1283,1321,h)*ramp(61,33,abs(v))
    dz += crest*(3.5*bump(179,22,x)-1.5*bump(213,27,x)+low*1.9*bump(228,25,x))
    dx += crest*(2.4*low*bump(205,28,x)-3.1*up*bump(189,20,x))
    # Deltopectoral and rear insertion grooves follow the change of
    # tangent in the proximal arm, not a projected screen position.
    t=x+.44*(h-1290)
    dy += hold*ramp(-14,-36,v)*(
         3.9*bump(191,12,t)*bump(1293,28,h)
        -4.3*bump(214,21,t)*bump(1298,22,h)
        +1.4*bump(237,14,t)*bump(1287,27,h))
    dy += hold*ramp(22,46,v)*(
        -4.6*bump(189,22,x)*bump(1282,27,h)
        +3.6*bump(219,26,t)*bump(1295,17,h)
        -1.7*bump(241,17,t)*bump(1294,23,h))
    # Allow the upper end of the anterior and posterior axillary folds
    # to wrap round the sides of the scapula. They should not extrude
    # sideways at the same rate as the arm. Tension peaks near horizontal.
    fan = apron*(.16+.84*up)*bump(1272,27,h)
    post = fan*ramp(28,54,v)*bump(181,34,x)
    pre = fan*ramp(-32,-55,v)*bump(186,24,x)
    dx -= 14.*post + 11.*pre
    dy += -6*post + 7*pre
    dz += 5*post+3*pre
    gutter = bump(-3+(x-204)*.26,17,v)*bump(204,33,x)
    dz += slide*(1.3+4.65*up)*gutter
    dx -= slide*up*4.3*gutter
    dy += slide*up*(2.5*back-2.4*front)*bump(205,28,x)
    # Accentuate a narrow insertion below the cap at low elevation.
    cap = apron*ramp(1285,1320,h)*ramp(58,31,abs(v))
    dz += cap*(1.25*bump(218,22,x)+1.7*up*bump(166,17,x))
    dx += cap*low*(1.15*bump(228,18,x)-.5*bump(265,20,x))
    dy += hold*(ramp(17,37,v)-ramp(-17,-37,v))*(
          1.4*bump(221,16,x)-1.5*bump(253,18,x))*bump(1300,32,h)
    dx -= slide*low*1.6*back*bump(230,13,x)
    dz += slide*low*3.4*bump(189,18,x)*(1.13*back+.55*well)
    # Medial fold advances into the forward edge of the biceps while the
    # broader posterior fold runs a little higher into the triceps.
    dz += up*slide*(2.8*back*bump(194,21,x)-2.8*front*bump(230,20,x))
    dy += up*apron*(
        -2.2*bump(1265,16,h)*bump(223,25,x)*bump(-28,17,v)
        +1.7*bump(1278,15,h)*bump(215,27,x)*bump(-39,13,v))
    # Concavity across the rib-side wall should die away before
    # the tendon on the arm. Leave two shallow ridges around it.
    tension = ramp(36,113,elevation)
    floor = apron*tension*ramp(1282,1256,h)
    dx -= 2.6*floor*gutter
    dz += 3.2*floor*gutter
    dz -= 2.5*floor*bump(233,17,x)*bump(4,19,v)
    dy += floor*bump(197,29,x)*(2.7*back-1.5*front)
    # Ease the compressed posterior return; avoid parallel dents on the
    # lower border of the deltoid. Unload the anterior border at full reach.
    dy += (1-up)*3.1*hold*bump(202,13,x)*bump(52,16,v)*bump(1279,17,h)
    dz += (1-up)*3.*apron*bump(185,12,x)*bump(48,13,v)*bump(1253,14,h)
    dy -= 2.9*up*apron*bump(184,15,x)*bump(-51,12,v)*bump(1257,11,h)
    dz -= 2.2*up*apron*bump(183,15,x)*bump(-48,14,v)*bump(1256,10,h)
    # Draw the fan in near the latissimus and broaden its blend with
    # the rib side. Let the narrower anterior band return more gradually.
    wing=apron*tension*bump(1263,22,h)*bump(181,21,x)*ramp(37,59,v)
    dx -= 5.7*wing
    dy -= 3.8*wing
    dz += 1.8*wing
    dz -= 1.5*apron*tension*bump(1262,15,h)*bump(193,18,x)*bump(-24,20,v)
    dx -= 2.9*apron*tension*bump(1276,21,h)*bump(183,23,x)*ramp(-42,-65,v)
    dx -= 1.1*slide*tension*bump(214,29,x)*bump(29,18,v)
    dz += 1.6*slide*tension*bump(223,24,x)*bump(28,19,v)
    # The ascending posterior fold curls away from the ball of the arm.
    dy += 3.1*apron*tension*bump(1272,16,h)*bump(204,18,x)*bump(42,20,v)
    dz += 4.4*apron*tension*bump(1253,17,h)*bump(191,15,x)*bump(39,18,v)
    dz -= 1.8*apron*tension*bump(1265,15,h)*bump(209,16,x)*bump(-27,15,v)
    dz -= 1.7*apron*tension*bump(1257,13,h)*bump(241,21,x)*bump(8,18,v)
    dy -= 2.1*apron*tension*bump(1261,23,h)*bump(245,18,x)*bump(34,20,v)
    # The head of the triceps meets a shorter rear tendon.
    ridge=apron*tension*bump(1269,21,h)*bump(208,36,x)
    dy += ridge*(3.1*bump(217,17,x)-4.*bump(196,15,x))*bump(42,13,v)
    dz += ridge*(4.2*bump(194,21,x)-2.7*bump(222,24,x))*bump(37,15,v)
    dy -= 1.5*ridge*bump(-33,21,v)*bump(220,21,x)
    dz -= 0.6*ridge*bump(-28,13,v)*bump(206,23,x)
    # Round the return into the hollow at the front lip.
    lip=apron*tension*bump(1258,16,h)*bump(209,25,x)
    dz += lip*(2.2*bump(-30,10,v)-1.4*bump(-13,12,v))
    dy -= lip*1.15*bump(-39,11,v)
    # Above the horizontal, release the clavicular head forward so
    # that the fan cannot roll over itself on the face of the arm.
    release=hold*ramp(99,147,elevation)*bump(208,29,x)
    arch=release*bump(-48,10,v)*bump(1283,19,h)
    dx -= 6.7*arch
    dy -= 5.8*arch
    dz += 1.9*arch
    dx += 3.4*release*bump(-36,10,v)*bump(1268,14,h)
    ax[ids]+=np.column_stack((s*dx,dy,dz))
    return ax


def shoulder(body,p):
    sides={s:attachment(body,p,s) for s in SIDES}
    update()
    a=Pose(body)
    pending=[]
    for i in range(7):
        el=6+i*24
        posed=a.test(el,19)
        for s,tag in SIDES.items():
            ids,field,influence=sides[s]
            goal=drape(p,a.p,posed,s,ids,field,el)
            free=ramp(0,.18,field)*ramp(276,227,s*p[ids,0])
            result=fair(body.data,a.p,goal,ids,free)
            d=store_local(a.rig,influence,result[ids]-posed[ids])
            pending.append((s,i,ids,d,result[ids]))
    a.reset()
    for s,i,ids,delta,_ in pending:
        key(body,f"J2 | girdle {6+24*i:03d}"+SIDES[s],ids,delta,
            dict(a=sig('elevation',s),r=sig('reach',s)),
            "(1-r)*("+cardinal(f"min(6,max(0,(a-6)/24))-{i}")+")")
    update()
    for s,i,ids,_,target in pending:
        actual=a.test(6+i*24,19)[ids]
        # Includes full depsgraph evaluation; a failed inversion must
        # never silently leave a different sculpture in the file.
        assert np.max(np.linalg.norm(actual-target,axis=1))<.002
    a.reset()
    return sides
