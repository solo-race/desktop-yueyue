"""Local millimetre drawings. A single root moves every part and contact marker."""
from math import cos, sin, tau

import bpy
from mathutils import Vector


def rgb(hexcode):
    def channel(x):
        u = x / 255
        return u / 12.92 if u <= .04045 else ((u + .055) / 1.055)**2.4
    return tuple(map(channel, bytes.fromhex(hexcode))) + (1.,)


def material(name, color, rough=.45, metal=0., glow=0.):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.diffuse_color = rgb(color)
    p = m.node_tree.nodes['Principled BSDF'].inputs
    p['Base Color'].default_value = m.diffuse_color
    p['Roughness'].default_value = rough
    p['Metallic'].default_value = metal
    if glow:
        p['Emission Color'].default_value = m.diffuse_color
        p['Emission Strength'].default_value = glow
    return m


class Kit:
    def __init__(self, name):
        self.group = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(self.group)
        self.group.asset_mark()
        self.root = bpy.data.objects.new(name, None)
        self.root.empty_display_size = .06
        self.group.objects.link(self.root)

    def part(self, name, data, center):
        ob = bpy.data.objects.new(self.root.name + ' / ' + name, data)
        self.group.objects.link(ob)
        ob.parent = self.root
        ob.location = Vector(center) * .001
        return ob

    def point(self, name, xyz):
        ob = self.part(name, None, xyz)
        ob.empty_display_size = .012
        ob['contact'] = name
        return ob

    def mesh(self, name, verts, faces, mat, *, center=(0, 0, 0), smooth=False, bevel=0):
        data = bpy.data.meshes.new(name)
        data.from_pydata([Vector(p)*.001 for p in verts], [], list(faces), shade_flat=not smooth)
        data.materials.append(mat)
        data.update()
        ob = self.part(name, data, center)
        if bevel:
            mod = ob.modifiers.new('Edge light', 'BEVEL')
            mod.width = bevel * .001
            mod.segments = 3
            mod.harden_normals = True
            ob.modifiers.new('Planes', 'WEIGHTED_NORMAL')
        return ob

    def box(self, name, center, size, mat, bevel=0):
        x, y, z = (s/2 for s in size)
        verts = [(a, b, c) for c in (-z, z) for a, b in ((-x, -y), (x, -y), (x, y), (-x, y))]
        return self.mesh(name, verts, walls(4, 2), mat, center=center, bevel=bevel)

    def rod(self, name, a, b, radius, mat, *, end=None, n=32, bevel=0):
        a, b = Vector(a), Vector(b)
        d = b - a
        verts = [(r*cos(tau*i/n), r*sin(tau*i/n), z)
                 for z, r in ((-d.length/2, radius), (d.length/2, radius if end is None else end))
                 for i in range(n)]
        ob = self.mesh(name, verts, walls(n, 2), mat, center=(a+b)/2, bevel=bevel)
        ob.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
        for p in list(ob.data.polygons)[1:-1]:
            p.use_smooth = True
        return ob

    def ball(self, name, center, radii, mat, n=24):
        x, y, z = radii
        count = n // 2
        verts = [(x*cos(tau*i/n)*cos(t), y*sin(tau*i/n)*cos(t), z*sin(t))
                 for j in range(1, count) for t in [tau*(j/count-.5)/2] for i in range(n)]
        verts += [(0, 0, -z), (0, 0, z)]
        start = (count-2)*n
        faces = walls(n, count-1)[1:-1]
        for i in range(n):
            j = (i+1) % n
            faces.extend([(len(verts)-2, j, i), (len(verts)-1, start+i, start+j)])
        return self.mesh(name, verts, faces, mat, center=center, smooth=True)

    def wire(self, name, points, radius, mat, *, loop=False, resolution=2):
        data = bpy.data.curves.new(name, 'CURVE')
        data.dimensions = '3D'
        data.bevel_depth = radius*.001
        data.bevel_resolution = resolution
        data.use_fill_caps = True
        spline = data.splines.new('POLY')
        points = list(points)
        spline.points.add(len(points)-1)
        for p, xyz in zip(spline.points, points):
            p.co = (*[v*.001 for v in xyz], 1.)
        spline.use_cyclic_u = loop
        data.materials.append(mat)
        return self.part(name, data, (0, 0, 0))


def walls(n, rows):
    """Capped stack of CCW rings; the last ring faces out."""
    faces = [tuple(reversed(range(n)))]
    for r in range(rows-1):
        for i in range(n):
            a, b = r*n+i, r*n+(i+1) % n
            faces.append((a, b, b+n, a+n))
    faces.append(tuple(range((rows-1)*n, rows*n)))
    return faces
