"""Fit a slender, asymmetric arm around 4D's *unchanged* shafts. Units: mm.
Positive longitudinal = to wrist; positive anterior = toward inner fold;
positive lateral = away from chest in hanging pose (both sides).
"""
import numpy as np
from .model import SIDES, arr, local, chain, update
from .poses import frame, vectors, FRONT


def ramp(a, b, x):
    t = np.clip((x-a)/(b-a),0.,1.)
    return t*t*(3.-2.*t)


def bump(mu, sigma, x):
    return np.exp(-((x-mu)/sigma)**2)


def spline(xs, ys, x):
    """C1, shape-preserving Hermite interpolation, constant past endpoints."""
    xs, ys = np.asarray(xs,float), np.asarray(ys,float)
    h = np.diff(xs)
    d = np.diff(ys)/h
    tangent = np.zeros_like(xs)
    i = np.where(d[1:]*d[:-1]>0)[0]
    tangent[i+1] = 3*(h[i+1]+h[i])/((h[i]+2*h[i+1])/d[i]+(2*h[i]+h[i+1])/d[i+1])
    k = np.clip(np.searchsorted(xs,x)-1,0,len(xs)-2)
    t = np.clip((x-xs[k])/h[k],0.,1.)
    return ((1-t)**2 * ((1+2*t)*ys[k]+t*h[k]*tangent[k])
            + t*t * ((3-2*t)*ys[k+1]-(1-t)*h[k]*tangent[k+1]))


def axes(j,s):
    m = frame(sum(vectors(j)), FRONT)
    m[:,2] *= -s
    return m


def midline(mesh, pts, band, amount=.3, steps=2, normal=1.):
    """Fair the selected part of a surface; endpoints outside band stay fixed."""
    i,k = arr(mesh.edges,'vertices',2,'i').T
    i,k = np.r_[i,k],np.r_[k,i]
    fine = np.flatnonzero(band>0)
    keep = band[i]>0
    i,k = i[keep],k[keep]
    q = pts.copy()
    den = np.bincount(i,minlength=len(q))[fine,None]
    # Tangential relaxation changes sampling, not elbow girth.
    if normal!=1.:
        n = arr(mesh.vertices,'normal')[fine]
    for _ in range(steps):
        tmp = np.zeros_like(q)
        np.add.at(tmp,i,q[k])
        delta = tmp[fine]/den-q[fine]
        if normal!=1.:
            delta -= (1-normal)*(delta*n).sum(1,keepdims=True)*n
        q[fine] += amount*band[fine,None]*delta
    return q


# Surveyed offsets of this mesh, not a reference arm. Four skin traces
# in the shaft bisector frame, starting at the shoulder end, relative to
# the bone line on each side of the shallow bind bend.
ORIGINAL = np.array([
    #    x   front   back   lateral medial
    [-210,   67.5, 61.8, 22.4,69.8],
    [-200,   60.0, 57.6, 20.6,65.2],
    [-190,   52.7, 50.4, 18.9,60.8],
    [-180,   46.7, 43.5, 18.3,56.7],
    [-160,   40.5, 37.8, 18.1,50.2],
    [-145,   39.1, 36.0, 17.8,47.3],
    [-125,   38.1, 35.1, 18.1,44.2],
    [-95,    36.1, 32.8, 19.1,41.2],
    [-65,    34.4, 29.5, 19.0,38.9],
    [-35,    33.4, 26.7, 19.0,34.7],
    [-10,    31.7, 24.9, 20.3,32.2],
    [0,      29.8, 24.8, 21.3,31.9],
    [10,     26.7, 26.1, 22.2,32.2],
    [20,     24.,  26.8, 22.6,32.8],
    [40,     25.1, 27.5, 21.3,34.3],
    [60,     25.3, 29.8, 18.7,33.4],
    [80,     23.5, 29.3, 16.8,31.0],
    [110,    21.5, 26.2, 15.4,27.3],
    [150,    19.5, 23.1, 15.4,21.7],
    [180,    19.5, 20.5, 15., 18.]])

# Independent traces for deltoid insertion, biceps & tendon, olecranon,
# epicondyles and proximal extensor/flexor mass. No uniform arm scale.
TRACES = np.array([
    [-211,  47.,45.,32.,49.],
    [-192,  43.,42.,34.,42.],
    [-171,  39.,37.,33.5,38.],
    [-146,  35.,34.,29.5,35.5],
    [-118,  34.5,33.,25.,34.],
    [-95,   35.,31.5,24.5,33.],
    [-69,   33.,29.,24.,31.5],
    [-43,   30.,26.,23.,28.5],
    [-24,   28.6,24.9,23.4,27.5],
    [-13,   27.3,24.4,23.7,27.],
    [-4,    26.5,24.,24.,26.9],
    [5,     26.3,24.,24.5,27.],
    [14,    26.6,24.4,25.,27.3],
    [32,    27.5,25.4,25.7,28.3],
    [49,    27.7,26.8,25.4,29.2],
    [75,    25.,28.,22.,29.],
    [110,   21.5,26.,18.,26.],
    [150,   19.5,23.,15.5,21.5],
    [180,   19.5,20.5,15.,18.]])


def normalize(p, j, s):
    m = axes(j,s)
    x,y,z = ((p-j[2])@m).T
    offset = np.abs(x)*.0525
    a,b,c,d = (spline(ORIGINAL[:,0],v,x) for v in ORIGINAL.T[1:])
    fy, fz = (2*(y-offset)-a+b)/(a+b), (2*z-c+d)/(c+d)
    r = np.hypot(fy,fz)
    return x, offset, fy/r, fz/r, r


def arm(q, j, s):
    x,offset,co,si,r = normalize(q,j,s)
    # Longitudinal register of the right fossa row is 2.4 mm
    # proximal to its counterpart. Equalize sampling, not bone length.
    if s<0:
        x = x+2.4*ramp(60,12,abs(x))
    a,b,c,d = (spline(TRACES[:,0],v,x) for v in TRACES.T[1:])
    # Preserve individual section variation, not the old axis offset.
    r = 1+.42*(r-1)
    # Soft planes on both sides of the flexor tendon; short lateral
    # extensor ridge. Peak of the triceps tapers before the tip.
    r += .016*bump(-3,23,x)*si**6
    r -= .022*bump(-13+4*si,29,x)*bump(.62,.23,co)
    r += .025*bump(27,41,x)*bump(.6,.34,co)*ramp(-.28,.6,si)
    r += .016*bump(2,30,x)*bump(.42,.38,co)*ramp(.12,-.6,si)
    r += .034*bump(-58,34,x)*bump(-.74,.32,co)*ramp(-.24,.5,si)
    r += .052*bump(-156,38,x)*bump(.44,.39,abs(co))*ramp(-.12,.47,si)
    r -= .035*bump(-138,31,x)*bump(.24,.31,si)
    y = .5*((a+b)*r*co+a-b) + np.hypot(x,10)*.0525
    z = .5*((c+d)*r*si+c-d)
    # Subcutaneous ulna head: a low, narrow posterior crest in extension.
    y -= .67*bump(3,19,x)*bump(.02,.5,si)*ramp(-.45,-.84,co)
    return j[2] + np.column_stack((x,y,z))@axes(j,s).T


def write_points(body, p, q):
    """Move all existing relative keys with the bind, byte-identical outside."""
    mask = (q!=p).any(1)
    m = body.data
    for key in m.shape_keys.key_blocks:
        data = arr(key.data,'co')
        assert np.array_equal(data[mask],arr(m.vertices,'co')[mask])
        data[mask] = local(body,q[mask])
        key.data.foreach_set('co',data.ravel())
    m.vertices.foreach_set('co',arr(m.shape_keys.key_blocks[0].data,'co').ravel())
    m.update()
    update()


def sculpt(body, p):
    mesh = body.data
    x,y,z = p.T
    # Re-space the two inner pole pairs before compression.
    band = ramp(45,22,abs(abs(x)-402))*ramp(25,11,y)*ramp(1200,1240,z)
    q = midline(mesh,p,band,.52,5,.07)
    for s in SIDES:
        j = chain(body.parent,s,True)
        zone = (s*x>174)&(s*x<572)&(z>1200)
        k = np.where(zone)[0]
        fit = arm(q[k],j,s)
        t = ramp(175,226,s*x[k])*ramp(570,498,s*x[k])
        q[k] += (fit-q[k])*t[:,None]
    return q
