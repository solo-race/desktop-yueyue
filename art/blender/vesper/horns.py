"""Umber keratin growing through the two combs of the Voile crown."""
from math import cos, pi, sin, tau

import bpy
import numpy as np

from voile import HAIR
from voile.crown import sweep
from voile.weave import CENTRE, SIDES, Weave, hermite
from .form import Kit, material, walls

# Paired rails in the frontal plane. The inner elbow turns faster than the
# knuckle outside it; a circular tube would fold into itself on this bend.
# outer X,Z; inner X,Z; Y; half depth. The first station is inside the skull.
RAILS = [
    (106, 1730,  68, 1785, -9, 33),
    (144, 1758, 101, 1816, -8, 36),
    (185, 1787, 134, 1837, -6, 34),
    (209, 1808, 149, 1847, -4, 30),
    (219, 1832, 155, 1855,  0, 28),
    (218, 1854, 155, 1863,  5, 26),
    (206, 1876, 149, 1874, 10, 24),
    (187, 1894, 137, 1890, 15, 21),
    (169, 1912, 129, 1910, 19, 18),
    (157, 1936, 125, 1936, 22, 14),
    (150, 1962, 130, 1964, 22,  9),
    (144, 1990, 137, 1991, 19,  3),
    (140, 2005, 140, 2005, 16,  0),
]


def shell():
    # Shorten successive growth plates. Each lip swells, overlaps its
    # recessed joint, then blends into the next vertebra without a gap.
    rail = hermite(RAILS, 512)
    path = np.c_[(rail[:, :2]+rail[:, 2:4])*.5, rail[:, 4]]
    arc = np.r_[0., np.linalg.norm(np.diff(path, axis=0), axis=1).cumsum()]
    arc /= arc[-1]
    cuts = [.125, .22, .32, .415, .51, .6, .685, .763, .831]
    profile = [(0, .897), (.065, .927), (.24, .962), (.53, 1.024), (.72, 1.108),
               (.8, 1.127), (.86, 1.099), (.935, .984), (.972, .909)]
    rings = [(0, .93), (.06, .99)]
    for a, b in zip(cuts, cuts[1:]):
        rings.extend((a+(b-a)*t, r) for t, r in profile)
    rings.extend([(.831, .897), (.85, .962), (.88, 1.), (.92, 1.), (.96, 1.), (.985, 1.)])
    n = 72
    verts, pigments, grain = [], [], []
    for u, swell in rings:
        for j in range(n):
            a = tau*j/n
            # Stagger the lips towards the two sides of the dorsal ridge.
            t = u + (.014*sin(3*a+.5+u*4) - .019*cos(2*a))*sin(u*pi)
            x, z, i, h, y, r = (np.interp(t, arc, col) for col in rail.T)
            # Let the flared rim die down on the tight inside radius.
            rim = (swell-1)*(.67+.33*cos(a))
            keel = (.5+.5*cos(5*a-3*u+.31*sin(2*a+5*u)))**6
            q = (1+rim)*(1+min(1, u*8)*(.1*keel-.022+.013*sin(11*a+u*4)))
            verts.append(((x+i+q*cos(a)*(x-i))/2, y+r*q*sin(a), (z+h+q*cos(a)*(z-h))/2))
            pigments.append(.95 + 1.6*rim + .09*u)
            # Wrap the grain around a tapered virtual cylinder. No UV seam,
            # and the striae follow the elbow even in an animated snapshot.
            radius = 10*(1-.8*u**3)
            grain.append((radius*cos(a), radius*sin(a), 19*t))
    faces = walls(n, len(rings))[1:-1]
    start = len(verts)-n
    faces.extend((start+j, start+(j+1) % n, len(verts)) for j in range(n))
    verts.append(path[-1, [0, 2, 1]])
    pigments.append(1.2)
    grain.append((0, 0, 19))
    # Triangulate the slanted root explicitly rather than leave a wide
    # nearly coplanar n-gon to be tessellated differently after a head turn.
    faces.extend(((j+1) % n, j, len(verts)) for j in range(n))
    verts.append(path[0, [0, 2, 1]] - [2, 0, 1.4])
    pigments.append(.8)
    grain.append((0, 0, 0))
    return np.asarray(verts), faces, np.asarray(pigments), np.asarray(grain, 'f')


def umber():
    mat = material('Vesper / burnt umber', '2b1210', .585)
    nodes = mat.node_tree.nodes
    link = mat.node_tree.links.new
    p = nodes['Principled BSDF']
    p.inputs['Specular IOR Level'].default_value = .23
    n = nodes.new('ShaderNodeVertexColor')
    n.layer_name = 'Growth'
    n.location = (-380, 310)
    coords = nodes.new('ShaderNodeAttribute')
    coords.attribute_name = 'Keratin'
    coords.location = (-920, 30)
    fibre = nodes.new('ShaderNodeTexNoise')
    fibre.location = (-670, 60)
    fibre.inputs['Scale'].default_value = 1.3
    fibre.inputs['Detail'].default_value = 3.
    fibre.inputs['Roughness'].default_value = .62
    link(coords.outputs['Vector'], fibre.inputs['Vector'])
    link(n.outputs['Color'], p.inputs['Base Color'])
    tooth = nodes.new('ShaderNodeBump')
    tooth.location = (-360, -70)
    tooth.inputs['Distance'].default_value = .00085
    tooth.inputs['Strength'].default_value = .54
    link(fibre.outputs['Fac'], tooth.inputs['Height'])
    link(tooth.outputs['Normal'], p.inputs['Normal'])
    return mat


def parting(scene):
    # The same scalp chart, silk shaders and V-direction as Voile. Split
    # the two outer wings before the root, reunite behind the temple.
    loom = Weave(bpy.data.collections[HAIR], scene.objects['Gunner.Head'],
                 {k: bpy.data.materials['Voile / '+k] for k in ('body', 'pearl')})
    for s, tag in SIDES:
        sweep(loom, ' | combed wing 1.'+tag, 'body', [
            (-2,-13,9,0,0), (7,-15,14,2.2,1.6), (21,-14,16,5.7,3),
            (33,-15.4,20,6,3.8), (43,-14,22,6,4), (56,-6,19,7.5,4),
            (72,19,18,10,4), (71,48,18.5,10,4), (51,73,19,9,4),
            (30,85,18,8,4), (3,97,15,0,0)], s, 96)
        sweep(loom, ' | combed wing 2.'+tag, 'pearl', [
            (-3,-3,9,0,0), (9,-3,14.4,3,1.8), (21,1,16,6,3.5),
            (31,9.5,20,6,4), (43,13,21,6.5,4), (60,29,17.1,11,4),
            (58,53,17.4,11,4), (41,74,17.2,9,4), (22,87,17,7,4),
            (0,96,16,0,0)], s, 96)
        sweep(loom, ' | Vesper • temple curl.'+tag, 'pearl', [
            (13,-9,14,0,0), (24,-10,21,2.8,2), (33,-12,29,4,3.5),
            (43,-11,32.5,4.3,4.4), (51,-6,28,3.4,3.5), (59,8,17,0,0)], s, 60)
        sweep(loom, ' | Vesper • return.'+tag, 'body', [
            (19,-4,14,0,0), (26,1,20,2.5,2), (33,7,27,3.8,3.1),
            (43,8,29,4,3.5), (56,16,20,2,1.6), (62,27,16,0,0)], s, 60)
        sweep(loom, ' | Vesper • flick.'+tag, 'pearl', [
            (27,-15,19,0,0), (35,-14,28,1,1.2), (41,-13,34,1.2,1.2),
            (47,-10,35,1.5,1.1), (52,-5,31,1.1,.86), (61,4,18,0,0)], s, 52)
    return loom.pivots['UP']


def fit(scene):
    pivot = parting(scene)
    pair = Kit('Vesper | horns')
    pair.group.asset_clear()  # fitted to the live crown, not a prop
    pair.root.parent = pivot
    pair.root.matrix_parent_inverse = pivot.matrix_world.inverted()
    verts, faces, value, grain = shell()
    mat = umber()
    color = np.tile(mat.diffuse_color, (len(value), 1))
    color[:, :3] *= value[:, None]
    for sign, label in SIDES:
        xyz = verts * [sign, 1, 1] + [CENTRE.x, 0, 0]
        root = xyz[:72].mean(axis=0)
        ob = pair.mesh('Horn.'+label, xyz-root, faces if sign>0 else [f[::-1] for f in faces],
                       mat, center=root, smooth=True)
        ob['motion_group'] = 'UP'
        paint = ob.data.color_attributes.new(name='Growth', type='FLOAT_COLOR', domain='POINT')
        paint.data.foreach_set('color', color.astype('f').ravel())
        field = ob.data.attributes.new('Keratin', 'FLOAT_VECTOR', 'POINT')
        field.data.foreach_set('vector', grain.ravel())
    bpy.context.view_layer.update()
    return pair
