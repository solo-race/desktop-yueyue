"""Working units: mm. +X is the wearer's left, -Y faces the viewer."""
from math import cos, sin, tau

import bpy
import numpy as np
from mathutils import Matrix, Vector


def ease(a, b, x):
    u = np.clip((x-a)/(b-a), 0, 1)
    return u*u*(3-2*u)


def order_edges(mesh):
    """Keep subdivision point IDs stable across Blender worker thread counts.

    The approved dense cages group edges by the smaller endpoint modulo eight.
    Within each group, take first use in face order, closing edge first.
    Reindex before attaching UVs, keys or modifiers. No positions change.
    """
    pairs = np.empty(2*len(mesh.edges), np.int32)
    corners = np.empty(len(mesh.loops), np.int32)
    starts = np.empty(len(mesh.polygons), np.int32)
    mesh.edges.foreach_get('vertices', pairs)
    mesh.loops.foreach_get('edge_index', corners)
    mesh.polygons.foreach_get('loop_start', starts)
    pairs = pairs.reshape(-1, 2)
    rank = np.arange(1, len(corners)+1, dtype=np.int32)
    rank[np.r_[starts[1:], len(corners)]-1] = starts
    first = np.full(len(pairs), len(corners), dtype=np.int32)
    np.minimum.at(first, corners, rank)
    order = np.lexsort((first, pairs.min(axis=1) % 8))
    inverse = np.empty(len(pairs), np.int32)
    inverse[order] = np.arange(len(pairs))
    mesh.edges.foreach_set('vertices', pairs[order].ravel())
    mesh.loops.foreach_set('edge_index', inverse[corners])


def part(group, name, points, faces, surface, *, reverse=False, level=0, thickness=0):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(np.asarray(points)*.001, [], [f[::-1] for f in faces] if reverse else faces)
    if len(faces) >= 1000:  # Leg, welt, strap and the two stitch runs.
        order_edges(mesh)
    mesh.update()
    mesh.polygons.foreach_set('use_smooth', np.ones(len(faces), dtype=bool))
    mesh.materials.append(surface)
    ob = bpy.data.objects.new(name, mesh)
    group.objects.link(ob)
    if level:
        sub = ob.modifiers.new('Finish', 'SUBSURF')
        sub.levels = sub.render_levels = level
    if thickness:
        back = ob.modifiers.new('Turn under', 'SOLIDIFY')
        back.thickness = thickness*.001
        back.offset = 0
        back.use_even_offset = True
    return ob


def grid(rows, loop=False, wrap=False):
    """Regular quads. Optionally close each row and/or sew the last row to the first."""
    n, m = len(rows), len(rows[0])
    for i in range(n-1+wrap):
        for j in range(m-1+loop):
            a, b, c = i*m, ((i+1) % n)*m, (j+1) % m
            yield (a+j, a+c, b+c, b+j)


def sheet(group, name, rows, surface, *, loop=False, wrap=False, **finish):
    quads = list(grid(rows, loop, wrap))
    return part(group, name, np.reshape(rows, (-1, 3)), quads, surface, **finish)


def pipe(group, name, path, radius, surface, *, closed=False, sides=10):
    """Sweep a soft rolled edge along a spatial seam."""
    pts = [Vector(p) for p in path]
    rows = []
    for i, p in enumerate(pts):
        a = (i-1) % len(pts) if closed or i else 0
        b = (i+1) % len(pts) if closed else min(i+1, len(pts)-1)
        t = (pts[b]-pts[a]).normalized()
        if not i:
            n = t.orthogonal().normalized()
        n = (n-t*t.dot(n)).normalized()
        v = t.cross(n)
        rows.append([p+radius*(cos(q)*n+sin(q)*v) for q in np.arange(sides)*tau/sides])
    # Remove accumulated frame twist at the seam.
    if closed:
        p = Vector(rows[0][0])-pts[0]
        phase = min(range(sides), key=lambda k: (rows[-1][k]-pts[-1]-p).length)
        if phase > sides//2:
            phase -= sides
        for i in range(1, len(rows)):
            t = (pts[(i+1) % len(pts)]-pts[i-1]).normalized()
            turn = Matrix.Rotation(tau*phase*i/(len(rows)*sides), 3, t)
            rows[i] = [pts[i]+turn@(v-pts[i]) for v in rows[i]]
    faces = list(grid(rows, True, closed))
    if not closed:
        faces.extend([tuple(reversed(range(sides))), tuple(range((len(rows)-1)*sides, len(rows)*sides))])
    return part(group, name, np.reshape(rows, (-1, 3)), faces, surface, level=1)


def mesh_mm(ob):
    """Snapshot the evaluated mesh in the frame used by the orthographic fitting."""
    evaluated = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    data = evaluated.data
    xyz = np.empty(len(data.vertices)*3, np.float32)
    data.vertices.foreach_get('co', xyz)
    mat = np.array(evaluated.matrix_world)
    return (xyz.reshape(-1, 3) @ mat[:3, :3].T + mat[:3, 3])*1000, [p.vertices[:] for p in data.polygons]
