"""Root of the deltoid, a short hollow between the two axillary folds.
The ribcage and its attachment stay in the original bind position.
"""
import numpy as np
from .surface import ramp, bump, spline, midline


def root(body,p,q):
    x,y,z=p.T
    # 4D is slightly asymmetric: right root loops are ~2.7 mm more medial.
    x = abs(x) + 2.7*(x<0)
    area = (x>175)&(x<250)&(z>1230)
    i=np.flatnonzero(area)
    a,b,c=x[i],y[i]-27,z[i]
    u,v,h=q[i].T
    # Raise the *floor* of the armpit without thickening the triceps.
    # An anterior fan meets the deltoid above a lower posterior ridge.
    under = ramp(1303,1258,c)*ramp(66,36,abs(b))
    low = spline([175,182,197,211,228,248],[0,8,16.5,16.8,14.4,13],a)
    low += bump(196,24,a)*(4.5*bump(1,15,b)-2.2*bump(-24,10,b)-2.8*bump(26,11,b))
    t = under*ramp(248,213,a)
    h = h+t*(c+low-h)
    u = u-np.sign(u)*5.4*ramp(175,190,a)*bump(193,27,a)*under
    # Clavicular plane, acromial corner and a shallow deltopectoral groove.
    crest = ramp(1292,1320,c)*ramp(52,27,abs(b))
    h += ramp(175,190,a)*bump(197,23,a)*crest*(5.2-1.35*bump(22,12,b))
    edge = ramp(175,191,a)*bump(198,29,a)
    v += edge*(2.4*bump(-48,16,b)-3.6*bump(53,17,b))
    groove = bump(193+.45*(1305-c),13,a)*ramp(175,190,a)
    v += groove*(2.8*ramp(-18,-41,b)-2*ramp(26,46,b))*bump(1296,32,c)
    v -= 1.9*bump(-35,17,b)*bump(213,19,a)*bump(1310,23,c)
    q[i]=np.column_stack((u,v,h))
    band=ramp(175,193,x)*ramp(253,218,x)*ramp(1230,1250,z)
    q=midline(body.data,q,band,.32,3,.3)
    edge=ramp(175,183,abs(p[i,0]))
    q[i]=p[i]+edge[:,None]*(q[i]-p[i])
    return q
