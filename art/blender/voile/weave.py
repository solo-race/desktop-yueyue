"""Moonfall's ribbon sections. Author in world millimetres; keep the original rest frames."""
from math import cos, pi, radians, sin

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

CENTRE = Vector((1.51334, 4., 1631.))
SIDES = ((1, "L"), (-1, "R"))


def ease(t):
    t = min(1., max(0., t))
    return t * t * (3 - 2 * t)


def hermite(handles, steps):
    """C1 interpolation with nonuniform handle spacing. Include both tip poles."""
    p = np.asarray(handles, dtype=float)
    d = np.sqrt(np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1)**2
                + np.diff(p[:, 2])**2)
    t = np.r_[0, np.cumsum(d)]
    slopes = np.diff(p, axis=0) / d[:, None]
    mid = (slopes[:-1] * d[1:, None] + slopes[1:] * d[:-1, None]) / (d[1:] + d[:-1])[:, None]
    m = np.vstack([slopes[0], mid, slopes[-1]])
    s = np.linspace(0, t[-1], steps + 1)
    ix = np.searchsorted(t[1:-1], s)
    h = d[ix, None]
    q = (s[:, None] - t[ix, None]) / h
    return (p[ix] * (1 - q)**2 * (1 + 2*q) + p[ix+1] * q**2 * (3 - 2*q)
            + h*q*(1 - q) * ((1 - q)*m[ix] - q*m[ix+1]))


class Scalp:
    """Low-pass the evaluated cranium, not the eyes, ears or hidden neck guide."""
    def __init__(self, head):
        ev = head.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = ev.to_mesh()
        tree = BVHTree.FromPolygons(
            [ev.matrix_world @ v.co * 1000 for v in mesh.vertices],
            [list(p.vertices) for p in mesh.polygons if p.material_index in (1, 3)])
        ev.to_mesh_clear()
        # Sample in degrees from the crown. Do not trace past the equator
        # through the eye sockets: the bangs continue over the brow in air.
        radii = np.empty((91, 360))
        for i in range(91):
            r, z = sin(radians(i)), cos(radians(i))
            for j in range(360):
                a = radians(j)
                ray = Vector((r*sin(a), -r*cos(a), z))
                radii[i, j] = tree.ray_cast(CENTRE, ray, 300)[3]
        if not np.isfinite(radii).all():
            raise ValueError("Incomplete scalp on the selected head")
        for _ in range(7):
            radii = (np.roll(radii, 1, 1) + 2*radii + np.roll(radii, -1, 1)) / 4
            radii[1:-1] = (radii[:-2] + 2*radii[1:-1] + radii[2:]) / 4
        self.radii = radii

    def at(self, az, polar, lift):
        """0° faces the nose, +90° points left. Polar angle from +Z."""
        j = int(az % 360)
        i = min(89, int(polar))
        v = min(polar, 90) - i
        u = az % 360 - j
        r = self.radii
        k = (j + 1) % 360
        length = ((1-v) * ((1-u)*r[i, j] + u*r[i, k])
                  + v * ((1-u)*r[i+1, j] + u*r[i+1, k]))
        if polar > 90:
            length += (polar-90) * (r[90, j] - r[85, j]) * .12
        a, p = radians(az), radians(polar)
        ray = Vector((sin(p)*sin(a), -sin(p)*cos(a), cos(p)))
        return CENTRE + ray * (length + lift), ray


class Weave:
    def __init__(self, root, head, materials):
        self.scalp = Scalp(head)
        self.materials = materials
        self.original = {o.name: o for o in root.all_objects if o.type == 'MESH'}
        self.pivots = {o['motion_group']: o.parent for o in self.original.values()}
        self.done = set()

    def mesh(self, label, group, tone, vertices, faces, uv, width, length):
        """Replace only the hair in the appended copy. Small splits share their parent's pivot."""
        name = 'MF | ' + label
        assert name not in self.done
        self.done.add(name)
        mesh = bpy.data.meshes.new('Voile | ' + label)
        obj = self.original.get(name)
        if obj is not None:
            assert obj['motion_group'] == group
            obj.vertex_groups.clear()
            obj.data = mesh
        else:
            pivot = self.pivots[group]
            obj = bpy.data.objects.new(name, mesh)
            pivot.users_collection[0].objects.link(obj)
            obj.parent = pivot
            obj.matrix_parent_inverse = pivot.matrix_world.inverted()
            obj.location = vertices[0] * .001
            obj['motion_group'] = group
            obj['suggested_owner'] = pivot['suggested_owner']
        # Mesh object transforms are translations in this standing assembly.
        local = obj.matrix_world.inverted() if name in self.original else None
        coords = ([local @ (p * .001) for p in vertices] if local is not None
                  else [p * .001 - obj.location for p in vertices])
        mesh.from_pydata(coords, [], faces)
        mesh.materials.append(self.materials[tone])
        mesh.polygons.foreach_set('use_smooth', np.ones(len(faces), dtype=bool))
        # The same UV runs across each face (not around an inflated tube).
        # A second unwrapped grain map sets a physical pitch and a per-lock phase.
        ij = np.empty(len(mesh.loops), dtype=np.int32)
        mesh.loops.foreach_get('vertex_index', ij)
        coords = np.asarray(uv, dtype=np.float32)[ij]
        comb = mesh.uv_layers.new(name='Comb')
        comb.uv.foreach_set('vector', coords.ravel())
        phase = sum((i+1)*ord(c) for i, c in enumerate(label)) % 997 / 79
        coords *= (width / 60, length / 300)
        coords += (phase, .37*phase)
        mesh.uv_layers.new(name='Grain').uv.foreach_set('vector', coords.ravel())
        mesh.uv_layers.active_index = 0
        obj['hair_family'] = 'Moonfall / Voile'
        return obj

    def ribbon(self, label, group, tone, sections, *, facets=32):
        """Each section maps transverse u (-1..1) to a mid-surface point
        and a signed half-depth vector. Close the two edges and both poles.
        """
        count = len(sections) - 1
        verts, uv, weights = [], [], []
        centres = [row(0.)[0] for row in sections]
        length = sum((b-a).length for a, b in zip(centres, centres[1:]))
        width = max((row(1.)[0] - row(-1.)[0]).length for row in sections)
        phase = sum(map(ord, label)) * .71
        for i, section in enumerate(sections):
            f = i/count
            start = len(verts)
            if i in (0, count):
                verts.append(centres[i])
                uv.append((.5, f))
            else:
                for j in range(facets):
                    angle = 2*pi*j/facets
                    u = cos(angle)
                    p, d = section(u)
                    # Flatten the face; bias the ridge and its two fine secondary
                    # folds along the sweep. Keep a real, finite reverse face.
                    q = phase + .84*sin(pi*f + phase)
                    ripple = .082*cos(2.28*pi*u + q) + .035*sin(4.9*pi*u - .4*q)
                    depth = sin(angle) * (1 + .24*u*u + ripple)
                    verts.append(p + d*depth)
                    uv.append((.5 + .5*u, f))
            weights.append((list(range(start, len(verts))), ease((f - .12)/.76)))
        n, tip = facets, len(verts)-1
        faces = []
        for j in range(n):
            k = (j+1) % n
            faces.append((0, 1+k, 1+j))
            for a in range(1, tip-n, n):
                faces.append((a+j, a+k, a+n+k, a+n+j))
            faces.append((tip-n+j, tip-n+k, tip))
        # Mirrored or reversed sweeps need the same exterior winding.
        a = 1 + n * (count//2 - 1)
        p = verts[a]
        if (verts[a+1]-p).cross(verts[a+n]-p).dot(p-centres[count//2]) < 0:
            faces = [f[::-1] for f in faces]
        obj = self.mesh(label, group, tone, verts, faces, uv, width, length)
        hold = obj.vertex_groups.new(name='Root hold')
        sway = obj.vertex_groups.new(name='Tip influence')
        for indices, w in weights:
            if w < 1:
                hold.add(indices, 1-w, 'REPLACE')
            if w > 0:
                sway.add(indices, w, 'REPLACE')

    def loose(self, label, group, tone, path, steps, *, side=1, facets=32):
        """Horizontal cross-sections. Handles: x, y, z, half-width, half-depth,
        twist in plan, edge curl (towards the back). Reflect about the part.
        """
        def row(x, y, z, w, d, angle, roll):
            direction = radians(angle)
            along = Vector((side*cos(direction), sin(direction), 0.))
            back = Vector((-side*sin(direction), cos(direction), 0.))
            c = Vector((CENTRE.x + side*x, y, z))
            return lambda u: (c + along * (w*u) + back * (roll*u*u), back * d)
        rows = [row(*h) for h in hermite(path, steps)]
        self.ribbon(label, group, tone, rows, facets=facets)
