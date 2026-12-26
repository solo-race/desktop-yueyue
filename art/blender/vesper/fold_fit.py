"""Click fitting in the live joint frame. Rest and posed coordinates in mm."""
from mathutils import Matrix
import numpy as np

from lune.recipe.form import ease
from reed.gait import _unit
from reed.stage import _world


def _rotate(p, rotation, weight):
    # Interpolate the angle, not the chord that cuts through the joint.
    turn = Matrix(rotation).to_quaternion()
    axis = np.asarray(turn.axis)
    a = turn.angle*weight[:, None]
    c = np.cos(a)
    return p*c + np.cross(axis, p)*np.sin(a) + (p @ axis)[:, None]*axis*(1-c)


def _shoulder(g, p, q, s, layer):
    """Transport the armhole. Slide the skin over the scapula and humerus."""
    t = g.phase[s]
    x, y, z = p.T
    x = s*x
    _, h, e, _ = g.rig.rest[s]
    socket, elbow, _ = g.joints[s]
    pivot, girdle = g.rig.pivot[s], g.girdle[s]
    flow = ease(40, 212-.90*np.clip(y-10, 0, 75), x)*ease(1090, 1230, z)
    turn = ease(-43, 98, (p-h) @ _unit(e-h))*ease(148, 206, x)
    if layer == 'bodice':
        turn *= .85  # The sleeveless armhole takes less swing than the upper arm.
    band = _rotate(p-pivot, girdle, flow)+pivot
    cap = _rotate(band-socket, g.upper[s] @ girdle.T, turn)+socket
    edge = ease(185, 221, x)*ease(1250, 1188, z)
    q += (cap-q)*((1-edge)*ease(1120, 1180, z))[:, None]

    if layer == 'bodice':
        back = ease(100, 159, x)*ease(25, 119, y)*ease(1210, 1275, z)*ease(1340, 1293, z)
        q += t*back[:, None]*[-13*s, -9.5, 4.7]
        snug = ease(0, .85, t)
        q[:, 2] -= 3*snug*ease(82, 157, x)*ease(1265, 1346, z)
        q[:, 0] -= 8*s*snug*ease(55, 125, y)*ease(110, 150, x)*ease(1205, 1275, z)
    if layer == 'skin':
        # Fan the anterior deltoid obliquely, not as a spherical cap.
        a, b, c = (q-socket).T
        a = s*a
        move = ease(.04, .77, t)*ease(100, 145, x)*ease(1200, 1255, z)
        move *= ease(75, 45, (q-socket) @ _unit(elbow-socket))
        move *= ease(13, 32, np.linalg.norm(q-socket, axis=1))
        ridge = np.exp(-((a+33+.6*c)/34)**2-((b+34)/34)**2-((c-7)/29)**2)
        outer = ease(-55, 4, a)*ease(43, 15, a)*ease(-36, 8, c)*ease(50, 12, b)
        q[:, 1] += move*(9.85*ridge-3*outer)
        q[:, 2] -= 4*move*ridge
        rear = ease(6, 54, y)*ease(100, 139, x)*ease(125, 90, y)*ease(1222, 1275, z)
        q[:, 1] -= ease(.04, .84, t)*.11*(b-30)*rear

    # Carry the seam with the slope from the acromion to the sleeve.
    a, b, c = (q-socket).T
    a = s*a
    load = ease(.05, .95, t)
    side = load*ease(17, 33, np.linalg.norm(q-socket, axis=1))
    side *= ease(-79, -15, a)*ease(51, 10, b)*ease(-99, -37, b)
    drop = np.logaddexp(0, (.68*a+.733*c-22)/4)*3.4
    cut = np.logaddexp(0, (a-20)/5)*3.45*ease(-48, -12, c)
    q[:, 2] -= side*drop*.73
    q[:, 0] -= s*side*(drop*.68+cut)
    q[:, 2] -= 8*load*ease(-80, 3, a)*ease(4, 38, c)*ease(5, 57, b)

    if layer != 'bodice':
        # Restore the anterior fibres where the moving arm meets the socket.
        # Keep the section centre on a gradual arc, not a dent at 40–50 mm.
        axis = _unit(elbow-socket)
        above = s*_unit(np.cross(axis, [s, 0, 0]))
        out = s*np.cross(above, axis)
        d = (q-socket) @ axis
        front = (q-socket) @ above
        u = (q-socket) @ out
        tone = ease(.12, .78, t)*ease(146, 195, x)
        if layer == 'sleeve':
            tone *= .75
        spring = np.exp(-((d-48)/37)**2)
        push = 8.8*spring*ease(-20, 17, front)
        pull = 10*ease(0, -48, front)*np.exp(-((d-40)/53)**2)
        q += (tone*(push+pull))[:, None]*above
        q += (2*tone*spring*ease(-21, 16, u))[:, None]*out


def shoulder_patch(stage):
    mesh, p = stage.parts[stage.body]
    x, _, z = p.T
    r = abs(x)
    mask = ease(109, 157, r)*ease(1152, 1220, z)*ease(1370, 1320, z)*ease(285, 240, r)
    edges = np.asarray([e.vertices[:] for e in mesh.edges])
    ids, k = np.unique(edges[mask[edges].max(1) > 0], return_inverse=True)
    i, j = k.reshape(-1, 2).T
    a, b = np.r_[i, j], np.r_[j, i]
    return ids, a, b, np.linalg.norm(p[ids[a]]-p[ids[b]], axis=1), mask[ids, None]


def _relax(g, q):
    # Let neighbouring skin share the turn, then only redistribute excessive
    # edge strain. Do not diffuse through the neck seam or down the forearm.
    ids, i, j, span, mask = g.rig.patch
    p = q[ids]
    weight = .65*mask*ease(.04, .79, g.amount)/4
    for step in range(13):
        delta = p[j]-p[i]
        ratio = np.linalg.norm(delta, axis=1)/span
        error = ratio-np.clip(ratio, .655, 1.325)
        pull = np.clip(1.4*error/ratio, -.38, .6)
        if step < 3:
            pull += .18
        correction = np.zeros_like(p)
        np.add.at(correction, i, delta*pull[:, None])
        p += weight*correction
    q[ids] = p


def _fit(g, p, s, layer):
    _, h, e, w = g.rig.rest[s]
    socket, _, _ = g.joints[s]
    upper = g.upper[s]
    _, fore, palm = g.arms[s]
    if layer == 'bodice':
        q = p.copy()
    else:
        # One distributed bend for the inside of the elbow, the outer
        # arc, and the two walls of the gathered sleeve and all its trims.
        q = socket+(p-h) @ upper.T
        along = (p-e) @ _unit(w-h)
        q += ease(-90, 90, along[:, None])*((p-e) @ (fore-upper).T)
        cuff = (p-w) @ _unit(w-e)
        q += ease(-61, 70, cuff[:, None])*((p-w) @ (palm-fore).T)
        if layer == 'skin':
            q = p+ease(156, 204, s*p[:, :1])*(q-p)
            # Maintain the point of the lower elbow as the forearm rolls
            # through the weave. The outer fold follows this surface.
            if s < 0:
                h1, e1, w1 = g.joints[s]
                out = _unit(_unit(e1-h1)-_unit(w1-e1))
                roll = ease(.70, .84, g.amount)*ease(1., .91, g.amount)
                pad = ease(38, 16, np.linalg.norm(q-e1, axis=1))*ease(0, 10, (q-e1) @ out)
                q += .45*roll*pad[:, None]*out
    i = p[:, 2] > 1120
    if i.any():
        top = q[i]
        _shoulder(g, p[i], top, s, layer)
        q[i] = top
    return q


def skin(g, stage, p):
    q = stage._warp(g, stage.body, p)
    neck = (abs(p[:, 0]) < 90) & (p[:, 2] > 1335)
    if g.amount:
        live = _world(g.rig.body)
        for s, t in g.phase.items():
            x = s*p[:, 0]
            i = (x > 50) & ((p[:, 2] > 1120) | (x > 175))
            arm = _fit(g, p[i], s, 'skin')
            arm += neck[i, None]*(q[i]-p[i])
            # Use the native wrist, palm and individual phalanx weights.
            _, _, elbow, wrist = g.rig.rest[s]
            along = (p[i]-wrist) @ _unit(wrist-elbow)
            arm += ease(-7, 48, along[:, None])*(live[i]-arm)
            # Let the Front binding follow the moving socket at takeoff.
            first = ease(0, .155, t)
            if first < 1:
                q[i] += ease(146, 206, x[i, None])*(g.joints[s][0]-g.rig.rest[s][1])
            q[i] += first*(arm-q[i])
        _relax(g, q)
    return q


def bodice(g, p):
    q = p.copy()
    for s in g.phase:
        i = (s*p[:, 0] > 40) & (p[:, 2] > 1120)
        if i.any():
            q[i] = _fit(g, p[i], s, 'bodice')
    # The lower thumb rests on the pleats: press the foundation and its
    # piping together instead of letting the trim stand off the bodice.
    x, y, z = q.T
    seat = ease(.79, .94, g.amount)*ease(42, 63, x)*ease(108, 78, x)
    y += 6*seat*ease(-134, -176, y)*ease(1147, 1198, z)*ease(1250, 1211, z)
    return q


def sleeve(g, ob, p, s):
    t = g.phase[s]
    first = ease(0, .155, t)
    if first < 1:
        front = g.arm(p, s)+(g.joints[s][0]-g.rig.rest[s][1])
    if ob.name.startswith(('Top velvet', 'Gathered cap')):
        # The outer band slides down the *rest* axis before the bend.
        _, h, e, _ = g.rig.rest[s]
        axis = _unit(e-h)
        slip = ease(146, 35, (p-h) @ axis)*ease(198, 238, s*p[:, 0])
        p = p+19*ease(.05, .95, t)*slip[:, None]*axis
    cloth = _fit(g, p, s, 'sleeve')
    return front+first*(cloth-front) if first < 1 else cloth
