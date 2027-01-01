"""Anatomical drape in millimetres. The solver is offline; only FK drives the result."""
import numpy as np
from .model import SIDES, unit, arr
from .surface import ramp, bump
from .membrane import fair


def sleeve(q, x, v, h, c, axis, el):
    """Reparameterize the *whole* medial return over a moving support curve.

    Integrate arclength between a fixed rib surface and the medial arm
    tangent. As the shoulder blade swings upward, the same material now
    spans a longer path, without pushing an isolated row into the torso.
    """
    up = ramp(30, 112, el)
    overhead = ramp(86, 162, el)
    u = unit(axis[[0, 2]])
    n = np.array([-u[1], u[0]])
    dock = np.array([153., 1257.])
    exit = c[[0, 2]] + u*59. - n*34.5
    left = dock + np.array([1.5, 38.+22.*up+3.*overhead])
    right = exit-u*(47.+13.*up-12.*overhead)
    # Material length from the rib seam to the underside of the biceps.
    strip = x-188.+.61*np.minimum(0, h-1271.)*ramp(212,182,x)
    arc = np.clip((strip+35.)/93.,0,1)
    grid = np.linspace(0,1,241)[:,None]
    rail = ((1-grid)**3*dock + 3*grid*(1-grid)**2*left
            + 3*grid**2*(1-grid)*right + grid**3*exit)
    length = np.r_[0.,np.cumsum(np.linalg.norm(np.diff(rail,axis=0),axis=1))]
    t = np.interp(arc*length[-1],length,grid.ravel())[:,None]
    guide = ((1-t)**3*dock + 3*t*(1-t)**2*left+3*t**2*(1-t)*right+t**3*exit)
    tangent = unit((1-t)**2*(left-dock)+2*t*(1-t)*(right-left)+t**2*(exit-right))
    out = np.column_stack((tangent[:,1],-tangent[:,0]))
    # Anterior pectoral fan and broader, lower latissimus fold line
    # the concavity. Stagger their ends and let them travel over the shaft.
    pectoral = bump(-30+23*(arc-.44),15,v)*bump(.40,.235,arc)
    lat = bump(25.-18.*(arc-.37),16,v)*bump(.375,.245,arc)
    fossa = bump(-5.-7*(arc-.43),17,v)*bump(.32,.19,arc)
    form = (10.3*pectoral+10.6*lat-7.2*fossa)*(.21+.79*up)
    # Round off the lower cylinder transversely as the folds terminate.
    form -= (v/34)**2*(2.+16.*ramp(.33,.73,arc))
    form += (2.+6.*overhead)*bump(.57,.24,arc)*bump(0,34,v)
    guide += out*form[:,None]
    blend = (ramp(1297,1277,h)*ramp(57,31,abs(v))
             * ramp(167,184,x)*ramp(254,230,x))
    q[:,[0,2]] += blend[:,None]*(guide-q[:,[0,2]])
    q[:,1] += blend*(-2.9*pectoral+2.3*lat)
    return blend


def attachments(p, x, v, h, c, axis, el, field):
    """Build the ridges on the relaxed sheet, in material coordinates.
    The two fans converge on the medial shaft, not at the front of the arm.
    """
    u = unit(axis[[0,2]])
    n = np.array([-u[1],u[0]])
    proximal = ramp(-2, -26, (p[:,[0,2]]-c[[0,2]])@u)
    opened = ramp(14,78,el)
    move = ramp(0,.40,field)*ramp(1300,1275,h)*ramp(161,184,x)
    floor = move*opened
    # Moving normal of the medial surface (wall -> underside of arm).
    direction = unit((.75*proximal[:,None])*np.array([1.,0.]) - n + np.array([.24,-.35]))
    # Anterior lip terminates on the medial humerus; its supralateral
    # edge rolls forward. No transverse channel across the upper arm.
    rim = x-186.-.26*(h-1281.)
    lip = ramp(-20,-42,v)*bump(1282,17,h)*opened*ramp(0,.46,field)
    lip *= 3.9*bump(-8.,17,rim)-2.8*bump(8.,16,rim)
    p[:,1] -= lip
    p[:,0] += .28*lip
    p[:,2] -= .25*lip
    pec = floor*bump(187,24,x)*bump(-43.+.46*(x-186),20,v)
    p[:,0] -= 4.3*pec
    p[:,2] += 3.9*pec
    # Draw the sheet between the folds proximally. The medial belly of
    # the arm and the posterior lip remain distinct convex surfaces.
    hollow = floor*bump(190.,24,x)*bump(-11.+.23*(x-190),18,v)*proximal
    rear = floor*bump(196,23,x)*bump(22.-.27*(x-190),16,v)
    back = floor*bump(185.,24,x)*bump(41,29,v)
    medial = opened*bump(219,22,x)*bump(1266,18,h)*bump(9,21,v)
    p[:,[0,2]] += direction*(3.1*rear+3.2*medial-9.2*hollow)[:,None]
    p[:,0] -= 5.8*back
    p[:,2] += 3.*back
    p[:,1] -= .7*rear+1.2*pec
    # Under tension the long head and the posterior deltoid must retain
    # their shared support. Limit a concave collapse between these surfaces
    # in the actual humeral frame, not a projected section or view.
    normal = unit(np.cross([0.,-1.,0.],axis))
    anterior = unit(np.cross(axis,normal))
    t,r,b = (p-c)@axis,(p-c)@normal,-(p-c)@anterior
    side = np.hypot(r,b)
    rounded = 34.4+2.9*bump(10,38,t)-3.2*ramp(28,70,t)
    press = ramp(-43,-3,t)*ramp(78,36,t)*ramp(2-24*ramp(104,160,el),18,b)
    press *= opened*ramp(256,225,x)*ramp(161,189,x)
    strength = np.maximum(0,rounded-side)*press
    p += strength[:,None]*(r[:,None]*normal-b[:,None]*anterior)/side[:,None]
    return p


def hinges(q, paired):
    """A local hinge energy removes angular spikes on skewed quads.
    Project in the direction of the signed dihedral gradient, sharing
    the adjustment over both faces instead of shrinking their volumes.
    """
    i,j,k,l = paired
    edge = q[j]-q[i]
    a,b = q[k]-q[i],q[l]-q[i]
    axis = unit(edge)
    n1,n2 = np.cross(axis,a),np.cross(b,axis)
    h1,h2 = np.linalg.norm(n1,axis=1),np.linalg.norm(n2,axis=1)
    n1,n2 = n1/h1[:,None],n2/h2[:,None]
    theta = np.arctan2((np.cross(n1,n2)*axis).sum(1),(n1*n2).sum(1))
    excess = theta - np.clip(theta,-.45,.49)
    u = (a*edge).sum(1,keepdims=True)/(edge*edge).sum(1,keepdims=True)
    v = (b*edge).sum(1,keepdims=True)/(edge*edge).sum(1,keepdims=True)
    fk,fl = n1/h1[:,None],n2/h2[:,None]
    fj = -u*fk-v*fl
    fi = -fj-fk-fl
    scale = excess / sum((g*g).sum(1) for g in (fi,fj,fk,fl))
    d = np.zeros_like(q)
    for ix,g in zip(paired,(fi,fj,fk,fl)):
        np.add.at(d,ix,g*scale[:,None])
    return d


def area_pressure(q, tri, basis, normal):
    """Measure signed area w.r.t. the neighboring tangent plane, protecting
    the material between the scapular pole and the arm from collapse."""
    ia,ib,ic = tri.T
    a,b,c = q[tri].transpose(1,0,2)
    n = unit(normal[ia]+normal[ib]+normal[ic])
    cross = np.cross(b-a,c-a)
    area = (cross*n).sum(1)
    stretch = (area-np.clip(area,.60*basis,1.83*basis))
    sq = ((a-b)**2+(b-c)**2+(c-a)**2).sum(1)
    force = np.zeros_like(q)
    g = (stretch/sq)[:,None]*n
    for i,w in zip((ia,ib,ic),(b-c,c-a,a-b)):
        np.add.at(force,i,np.cross(g,w))
    return force


def distribute(a, full, ids, free):
    """Relax tangential strain without smearing the two ridges together."""
    net = arr(a.body.data.edges,'vertices',2,'i')
    t = arr(a.body.data.loop_triangles,'vertices',3,'i')
    ed = net[np.isin(net,ids).any(1)]
    t = t[np.isin(t,ids).any(1)]
    sub = np.unique(t.ravel())
    i,j = np.searchsorted(sub,ed).T
    tri = np.searchsorted(sub,t)
    idx = np.searchsorted(sub,ids)
    ref = a.p[sub]
    width = np.linalg.norm(ref[j]-ref[i],axis=1)
    rate = np.zeros((len(sub),1))
    rate[idx,0] = free
    aim = full[sub]
    q = aim.copy()
    corners = np.vstack([np.roll(tri,col,axis=1) for col in range(3)])
    keys = np.sort(corners[:,:2],axis=1)@np.array([len(q),1])
    order = np.argsort(keys)
    r = np.flatnonzero(np.diff(keys[order])==0)
    paired = np.column_stack([corners[order[r]],corners[order[r+1],2]]).T
    a0,b0,c0 = ref[tri].transpose(1,0,2)
    basis = np.linalg.norm(np.cross(b0-a0,c0-a0),axis=1)
    for k in range(84):
        if k%6==0:
            A,B,C=q[tri].transpose(1,0,2)
            face = np.cross(B-A,C-A)
            vert = np.zeros_like(q)
            for ix in tri.T:
                np.add.at(vert,ix,face)
            normal = unit(vert)
        gap = q[j]-q[i]
        r = width/np.linalg.norm(gap,axis=1)
        diff = gap*(.14*(1-r)+2.9*(np.maximum(0,1-1.47*r)+np.minimum(0,1-.63*r)))[:,None]
        shift = (aim-q)*.22
        np.add.at(shift,i,diff)
        np.add.at(shift,j,-diff)
        shift -= .83*(shift*normal).sum(1,keepdims=True)*normal
        if k%3==0:
            shift += 3.1*hinges(q, paired)+8.8*area_pressure(q,tri,basis,normal)
        q += .05*rate*shift
    return q[idx]


def crest(a, body, ids, el):
    """Fair the longitudinal skin fibres over the AC joint.

    Follow the material rows, not a viewing direction. Use the deformed
    lengths as the local scale so dense rows over the deltoid can slide
    over the crown without a step at the sparser clavicular attachment.
    """
    x,y,h = a.p[ids].T
    w = (ramp(1302,1331,h)*ramp(60.,15.,abs(y-28.))*ramp(274,230,abs(x)))
    w *= .15+.85*ramp(136,172,abs(x)+2.7*(x<0))
    w *= .20 + .80*ramp(26,93,el)
    chart = ids[w>0]
    edge = arr(a.body.data.edges,'vertices',2,'i')
    edge = edge[np.isin(edge,chart).any(1)]
    i,j = np.vstack([edge,edge[:,::-1]]).T
    d = unit(a.p[j]-a.p[i])[:,0]
    prev = {u:v for u,v in zip(i[d<-.68],j[d<-.68])}
    nxt = {u:v for u,v in zip(i[d>.68],j[d>.68])}
    mid = np.array([i for i in chart if i in prev and i in nxt])
    left,right = [np.array([t[i] for i in mid]) for t in (prev,nxt)]
    strength = w[np.searchsorted(ids,mid)][:,None]
    for _ in range(7):
        x = body[left]-body[mid]
        y = body[right]-body[mid]
        l = np.linalg.norm(x,axis=1,keepdims=True)
        r = np.linalg.norm(y,axis=1,keepdims=True)
        body[mid] += .49*strength*(x*r+y*l)/(l+r)


def solve(a, raw, s, ids, inf, el):
    tag = SIDES[s]
    field = sum(inf[k+tag] for k in ['J2.Clavicle','J2.Scapula','upperarm'])
    x,y,h = a.p[ids].T
    x = x*s+2.7*(s<0)
    v = y-28.
    q = raw[ids].copy()
    mirror = np.array([s,1.,1.])
    q *= mirror
    c,j = a.joints(s)[1:3]*mirror
    u = unit(j-c)
    crown = ramp(1290,1332,h)*ramp(63,20,abs(v))*ramp(108,149,x)
    load = ramp(30,104,el)
    lift = ramp(78,158,el)
    rest = ramp(61,12,el)
    # The clavicular portion rises first, then rolls under the deltoid.
    # Spread the summit back toward AC instead of adding to the distal head.
    ridge = crown*bump(165.+7*lift,31.+2.*lift,x)
    q[:,2] += (3.6+10.5*load-1.9*lift)*ridge
    q[:,0] -= (1.7*load+4.8*lift)*ridge
    q[:,0] += 1.4*rest*crown*bump(220,30,x)
    q[:,2] -= (1.6+.3*load)*crown*bump(224,25,x)
    # Shear the side sheets with the upper scapula and pectoral plane.
    share = ramp(0,.52,field)
    fan = share*bump(185,28,x)*bump(1274,28,h)
    front = fan*ramp(-26,-55,v)
    back = fan*ramp(23,55,v)
    q[:,0] -= (.22+.78*load)*(17*front+22*back)
    q[:,1] += (.24+.76*load)*(6*front-8*back)
    q[:,2] += (.18+.82*load)*(4*front+7*back)
    # Low relief of the deltoid's anterior and posterior heads.
    head = share*bump(210,24,x)*bump(1304,26,h)
    q[:,1] += head*(2.*ramp(15,38,v)-2.1*ramp(-13,-39,v))
    sleeve(q,x,v,h,c,u,el)
    fanhead = share*bump(182,26,x)*bump(1300,25,h)
    q[:,1] += fanhead*(3.7*ramp(-20,-48,v)-3.3*ramp(22,51,v))
    goal = raw.copy()
    goal[ids] = q*mirror
    if el in a.contact:
        closed = ramp(45,6,el)*ramp(1308,1280,h)
        goal[ids] += closed[:,None]*(a.contact[el][ids]-goal[ids])
    free = ramp(0,.18,field)*ramp(276,239,x)
    result = fair(a.body.data, a.p, goal, ids, free, cycles=166)
    result[ids] = attachments(result[ids]*mirror,x,v,h,c,u,el,field)*mirror
    result[ids] = distribute(a,result,ids,free*ramp(15,70,el))
    crest(a,result,ids,el)
    return result[ids]
