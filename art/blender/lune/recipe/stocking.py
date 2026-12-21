"""A static hosiery last taken from the evaluated Contour legs, not the rest pose."""
from math import sin, cos, pi, tau

import bmesh
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from .form import ease, part, sheet
from .knit import DEFAULT_GRADE, DEPTH, edge, leg_chart, tape, warp


# 0–1 maps to 0–4% nominal radial take-up. The selected fit is 3%.
TAKE_UP = .75


def top(theta):
    # Slight bias across the knee. No elastic is sewn into the skirt.
    return 500 + 2.6*np.cos(theta) - 1.9*np.sin(theta) + .75*np.cos(2*theta)


def at_edge(points, side):
    x, y, z = points.T
    return z-top(np.arctan2(side*x-84, -(y+24)))


def contact(points, side):
    """Displacement at maximum take-up, not physical pressure or a collision margin."""
    x, y, _ = points.T
    du, dv = x-84*side, y+24
    h = at_edge(points, side)
    band = ease(-31, -13, h) * (1-ease(-1.6, 6.75, h))
    # Roll into the skin over the upper edge, then release gradually.
    strain = -.04*band + .024*np.exp(-((h-6.8)/7.4)**2) + .006*np.exp(-((h+29)/9)**2)
    return np.column_stack((du*strain, dv*strain, np.zeros(len(x))))


def follow(driver, control, prop='take_up'):
    """Single-property relation, also active with Python auto-execution disabled."""
    driver.type = 'AVERAGE'
    var = driver.variables.new()
    var.name = prop
    var.type = 'SINGLE_PROP'
    var.targets[0].id = control
    var.targets[0].data_path = f'["{prop}"]'


def tension(ob, side, control, anchor=None):
    ob.shape_key_add(name='Relaxed')
    key = ob.shape_key_add(name='Elastic | 4 percent')
    p = np.array([v.co for v in ob.data.vertices])*1000
    push = contact(p if anchor is None else anchor[None, :], side)
    key.data.foreach_set('co', np.asarray((p+push)*.001, dtype=np.float32).ravel())
    follow(key.driver_add('value').driver, control)


def pose_foot(p, side):
    """Seat the heel and pitch the foot across the ball on the fitting copy only."""
    x, y, z = p.T
    v = y*cos(.09) - (side*x-79.5)*sin(.09)
    follow = 1-ease(69, 157, z)
    p[:, 2] += follow * (-11 + 24*ease(-90, 31, v) + 3*ease(-121, -155, v))


def last(group, base, side, tag, mats, skin, control):
    xyz, faces = base
    use = np.flatnonzero((xyz[:, 2] < 680) & (side*xyz[:, 0] > 0))
    index = {v: i for i, v in enumerate(use)}
    selected = [tuple(index[v] for v in face) for face in faces if all(v in index for v in face)]
    ob = part(group, 'Lune | stocking.'+tag, xyz[use], selected, mats['hose'], level=2)
    # Subdivide once more locally at the narrow welt. Preserve the entire ankle and instep.
    evaluated = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    cage = ob.data
    ob.data = bpy.data.meshes.new_from_object(evaluated)
    ob.modifiers.clear()
    bpy.data.meshes.remove(cage)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    edges = [e for e in bm.edges if .87 < e.verts[0].co.z+e.verts[1].co.z < 1.116]
    bmesh.ops.subdivide_edges(bm, edges=edges, cuts=4, use_grid_fill=True)
    # Fair only the relaxed leg's local subdivision, before fitting the band.
    # Straight cuts would leave vertical facets across the oblique sheen.
    arc = [v for v in bm.verts if .44 < v.co.z < .55]
    bm.normal_update()
    rest = [(v.co.copy(), v.normal.copy()) for v in arc]
    z = np.array([p.z for p, n in rest])
    for _ in range(12):
        bmesh.ops.smooth_vert(bm, verts=arc, factor=.72, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    for v, (p, n), w in zip(arc, rest, ease(.44, .46, z)*ease(.55, .53, z)):
        v.co = p+n*(w*n.dot(v.co-p))
    bm.to_mesh(ob.data)
    bm.free()
    data = ob.data
    data.name = ob.name
    p = np.array([v.co for v in data.vertices])*1000
    pose_foot(p, side)
    data.vertices.foreach_set('co', np.asarray(p*.001, dtype=np.float32).ravel())
    data.update()
    leg_chart(data, p, side)
    h = at_edge(p, side)
    response = .28*np.exp(-((h-20)/22)**2)+.75*np.exp(-((h+2)/6)**2)
    attr = data.attributes.new('Edge return','FLOAT','POINT')
    attr.data.foreach_set('value',response.astype('f'))
    data.materials.append(skin)
    for f in data.polygons:
        if f.center.z > .492:
            f.material_index = 1
    tension(ob, side, control)
    return BVHTree.FromPolygons(p, [f.vertices[:] for f in data.polygons])


def stocking(group, volume, side, tag, m, control):
    def on_leg(theta, d, lift):
        n = (side*sin(theta), -cos(theta), 0)
        centre = (84*side, -24, top(theta)+d)
        hit = volume.ray_cast(centre, n, 90)[0]
        return np.array(hit)+np.array(n)*lift

    # Shallow double-folded lip, flatter centre. Inner face disappears into the last.
    profile = [(-18.1, -.3), (-18.1, .29), (-17.9, .58), (-17.53, .60),
               (-16.78, .60), (-16.49, .38), (-16.23, .38), (-15.96, .55),
               (-13.9, .57), (-8, .52), (-2.4, .58),
               (-1.83, .52), (-1.62, .38), (-1.39, .38), (-1.12, .64),
               (-.36, .68), (0, .56), (0, .32), (0, -.3),
               (-1.3, -.3), (-3, -.3), (-8, -.3), (-14, -.3), (-17, -.3)]
    angles = np.arange(112)*tau/112
    rows = [[on_leg(t, d, r) for t in angles] for d, r in profile]
    welt = sheet(group, 'Lune | flat top.'+tag, rows, m['welt'], loop=True,
                 wrap=True, reverse=side < 0, level=1)
    warp(welt.data, np.array([(d/40, t*8/tau) for d, _ in profile for t in angles]), 8)
    welt.data.materials.append(m['ribbon'])
    for f in welt.data.polygons:
        if f.index // len(angles) in (3, 14, 15):
            f.material_index = 1
    tension(welt, side, control)

    pin = on_leg(.705, -8.7, .5)

    def ribbon(label, coords, loop=False):
        ob = sheet(group, 'Lune | '+label+'.'+tag, coords, m['ribbon'],
                   loop=loop, level=2, thickness=.68)
        tape(ob.data, coords, loop)
        tension(ob, side, control, pin)

    # Coordinates along, above and out from the welt. The bow wraps the leg;
    # its free ends leave on separate tangents rather than forming a flat decal.
    def bow(u, h, r):
        return on_leg(.705+u/51, h-8.7+.052*u, r)

    for k, label in [(-1, 'inner'), (1, 'outer')]:
        rows = []
        for t in np.linspace(0, tau, 21):
            row = []
            w = (1-cos(t))*.5
            for a in np.linspace(-1, 1, 13):
                u = k*(2.2 + (20.6+1.1*k)*w + a*1.9*w + .54*cos(pi*a) - 1.28*a*a*w)
                h = (2.2-.4*k)*w + a*(2.9+5.9*w) + 1.12*sin(t)*w
                r = (5.18 + 3.4*sin(t) + (4.48+.65*k)*w*w + a*w*.87
                     - .96*cos(a*tau+.36*k)*(.63+.37*cos(t)) - .37*a*a)
                row.append(bow(u, h, r))
            rows.append(row)
        ribbon('loop '+label, rows)
        rows = []
        for t in np.linspace(0, 1, 14):
            row = []
            for a in np.linspace(-1, 1, 9):
                u = k*(2.1 + (11+k)*t + 1.95*sin(pi*t)) + a*(3.65+1.36*t)
                h = -2 - (26-1.75*k)*t + a*k*(2+1.8*t) + .5*cos(a*2.7)
                r = 2.08+4.1*t+1.55*sin(tau*t+k*.6)+.91*cos(a*pi+.9*k) + 1.55*t*t*a*k
                row.append(bow(u, h, r))
            rows.append(row)
        ribbon('fall '+label, rows)
    rows = []
    for h in [-5.4, -5, -4.5, -3.1, 0, 3, 4.5, 5, 5.4]:
        row = []
        for t in np.arange(20)*tau/20:
            roll = 1-.27*ease(4.5, 5.4, abs(h))
            row.append(bow(sin(t)*(4.25-.26*cos(h*.74))*roll+.065*h, h, 5.16+4.85*cos(t)*roll))
        rows.append(row)
    ribbon('cinch', rows, True)


def fit(collection, base, m, stone):
    ctrl = bpy.data.objects.new('Lune | elastic', None)
    collection.objects.link(ctrl)
    ctrl.empty_display_size = .015
    ctrl.location.z = .498
    ctrl['take_up'] = TAKE_UP
    ctrl.id_properties_ui('take_up').update(min=0., max=1., default=TAKE_UP,
                                           description='Relaxed to 4% nominal take-up')
    ctrl['optical_depth'] = DEPTH[DEFAULT_GRADE]
    ctrl.id_properties_ui('optical_depth').update(min=1., max=6., default=DEPTH[DEFAULT_GRADE],
        description='Air 1.32 | Smoke 2.51 | Veil 3.04 | Ink 4.97 (not denier)')
    depth = m['hose'].node_tree.nodes['Optical depth'].outputs[0]
    follow(depth.driver_add('default_value').driver, ctrl, 'optical_depth')
    skin, warmth = edge(stone)
    follow(warmth.driver_add('default_value').driver, ctrl)
    result = {}
    for side, tag in [(1, 'L'), (-1, 'R')]:
        group = bpy.data.collections.new('Lune | hosiery.'+tag)
        collection.children.link(group)
        leg = last(group, base, side, tag, m, skin, ctrl)
        stocking(group, leg, side, tag, m, ctrl)
        result[side] = leg
    return result
