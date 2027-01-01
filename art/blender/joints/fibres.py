"""Low-relief transitions on the secondary shoulder grid, in the moving
humeral frame. These are displacements of the FK samples, not modifiers.
"""
import numpy as np
from .model import unit
from .surface import ramp,bump


def roll(a, q, ids, s, el):
    p = q[ids].copy()
    x,y,z = a.p[ids].T
    x = s*x+2.7*(s<0)
    c,j = a.joints(s)[1:3]
    u = unit(j-c)
    n = s*unit(np.cross([0.,-1.,0.],u))
    f = s*unit(np.cross(u,n))
    t,r,b = ((p-c)@np.stack([u,n,f],axis=1)).T
    arm = ramp(147,175,x)*ramp(252,222,x)
    opened = ramp(19,92,el)
    overhead = ramp(85,155,el)
    # Gather the front edge towards the clavicular fibres. Its end
    # turns under the anterior deltoid, not into the armpit floor.
    lower = bump(1287+.35*(x-181),15.5,z)
    anterior = arm * ramp(-2,-28,y)*bump(180,20,x)*lower
    p += (opened*anterior)[:,None]*(.7*f+.25*u+.45*n)
    # The anterior and posterior heads wrap into a shared insertion.
    # Keep a broad, soft separation from the short head of biceps.
    cap = (.65+.35*opened)*arm
    ant = cap*bump(16.,29.,t)*bump(7.+.32*t,17.,r)*ramp(12.,31.,b)
    post = cap*bump(9.,31.,t)*bump(4.+.32*t,19.,r)*ramp(-11.,-31.,b)
    p += ant[:,None]*(1.9*f+1.1*n)+post[:,None]*(-1.5*f+.92*n)
    # The front fold rolls upward before the belly of the upper arm.
    # Its narrow end follows the clavicular attachment, not the skin pole.
    insertion = opened*arm*bump(-17.,16.,t)*bump(-12.+.43*t+5*overhead,11.,r)
    insertion *= ramp(32,51,b)*ramp(81,60,b)
    p += insertion[:,None]*(1.95*f+.85*u-.40*n)
    # A second, fuller mass over the inner upper arm. Continuous depth
    # past the end of the roll, then a long soft fall-off.
    belly = arm*bump(20.,28,t)*bump(-23.+6.*overhead,13.,r)*ramp(1,25,b)*ramp(59,33,b)
    p += ((.3+3.35*opened-.4*overhead)*belly)[:,None]*(.84*f-.42*n)
    # The broad posterior surface rolls in earlier under the deltoid.
    rear = arm*bump(-6,26,t)*bump(-16+3*overhead,17,r)*ramp(-7,-27,b)*ramp(-49,-31,b)
    p -= (rear*(.2+.65*overhead))[:,None]*(.92*f+.60*n)
    # Re-expand the volume between the anterior cap and short head
    # as the arm comes home against the side of the rib cage.
    contact = arm*bump(205.,22,x)*bump(1276.,19,z)*bump(-3,22,y)
    p += ((1.-opened)*contact)[:,None]*(1.45*f+2.2*u-.3*n)
    settle = arm*bump(183,21,x)*bump(1280,18,z)*bump(-36,20,y)
    p -= ((1.-opened)*settle)[:,None]*(.9*u+.7*f)
    # Tension between the lateral rib wall and the short humeral head.
    # Sweep the complementary walls in a frame that lengthens with the
    # arm. They are not perpendicular to the arm itself.
    dock = np.array([153.*s,28.,1257.])
    end = c-23*n
    fan = unit(end-dock)
    down = s*unit(np.cross([0.,1.,0.],fan))
    length = np.linalg.norm(end-dock)
    at = ((p-dock)@fan) / length
    flank = arm*ramp(1294,1274,z)*ramp(165,184,x)
    span = ((p-dock)@f)
    inner = bump(5.+3.*at,14.,span)*bump(.59,.235,at)
    front = bump(35-17*at,12.,span)*bump(.565,.26,at)
    back = bump(-24+10*at,14.,span)*bump(.58,.24,at)
    fall = ramp(24,61,el)
    tension = flank*fall
    p += (tension*(front*(9.1+2.8*overhead)+4.5*back-8.0*inner))[:,None]*down
    p += (tension*(front*.15+back*1.9))[:,None]*f
    # Unfold the anterior connection as the upper arm separates.
    web = arm*ramp(1292,1269,z)*bump(188,16,x)*bump(2,26,y)
    # During the load transfer the two lips unwind at different rates.
    transfer = ramp(12,37,el)*ramp(60,41,el)
    p += (web*ramp(12,36,el)*ramp(86,45,el))[:,None]*np.array([1.2*s,0.,-3.2])
    p += (web*transfer)[:,None]*np.array([-.35*s,-.4,1.8])
    # The broad returning lip is separated from the other ridge
    # at partial abduction, without changing its anchor on the wall.
    return_fold = arm*ramp(1288,1264,z)*bump(190,14,x)*bump(54,19,y)
    p += (return_fold*ramp(10,43,el)*ramp(83,50,el))[:,None]*np.array([.85*s,.3,-2.6])
    cushion = arm*bump(189.,15.,x)*bump(47.,26.,y)*ramp(1293.,1267.,z)
    p += (cushion*transfer)[:,None]*np.array([.7*s,.6,-4.6])
    # In adduction the rolled lip and flexor mass support each other.
    # The front margin follows the oblique insertion only as far as the
    # uppermost biceps. It should not crease the whole deltoid.
    close = arm*ramp(58,13,el)
    root = close*bump(207.,24,x)*bump(-11.,21,y)*bump(1291.+.53*(x-201),18.,z)
    p += root[:,None]*(2.45*f+.18*n+.25*u)
    collar = close*bump(184.,25,x)*bump(-32.,21,y)*bump(1292.+.43*(x-183),18,z)
    p -= collar[:,None]*(2.*f+.75*u)
    # As the shaft goes overhead the triceps and the short head
    # swing around the socket. Carry the mass along the humerus and
    # retain its base on both sides of the axillary floor.
    turn = ramp(102,174,el)
    spread = arm*ramp(158,198,x)*ramp(1321,1284,z)
    bridge = spread*bump(-23.,40,t)*ramp(16.,-25.,r)
    arc = turn * bridge * (6.7+.8*bump(28.,24,abs(b)))
    p -= arc[:,None]*n
    p += (turn*bridge*.52*np.tanh(b/17.))[:,None]*f
    q[ids] = p
