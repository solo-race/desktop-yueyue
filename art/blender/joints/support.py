"""Local longitudinal cuts. Keep all old vertices; split each belt at mid-span."""
import bmesh
import numpy as np
from .model import world, arr, SIDES


def belt(bm, x, at, count, seed=None):
    # Traverse opposite edges of quads (not short diagonal links into
    # the two valence-change triangles in the antecubital mesh).
    if seed:
        near = [bm.edges.get(tuple(bm.verts[index] for index in seed))]
    else:
        near = [e for e in bm.edges if (x[e.verts[0].index] < at) != (x[e.verts[1].index] < at)]
    assert near
    # Split the triangles as triangles+quads on this one belt:
    # both extra links cross the cut and go to 28 points distally.
    if at==393:
        assert len(near)==count
        return near
    chosen = max(near, key=lambda e: abs(x[e.verts[0].index]-x[e.verts[1].index]))
    edges = [chosen]
    while True:
        more = [link.link_loop_next.link_loop_next.edge for link in edges[-1].link_loops
                if len(link.face.verts)==4 and link.link_loop_next.link_loop_next.edge not in edges]
        if not more:
            break
        edges.append(more[0])
    assert len(edges)==count and set(edges[-1].link_faces)&set(edges[0].link_faces), (at,len(edges))
    return edges


def cuts(body):
    mesh = body.data
    p = world(body)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table()
    # Deltoid sling, then the olecranon and inner fold. Longitudinal
    # pitch around the hinge goes from ~10–12 mm to ~5–6 mm.
    edges = []
    for s in SIDES:
        x = s*p[:,0]
        # Three non-planar belts at the acromion. Anchor each on the
        # contiguous row along its underside in the verified 4D topology.
        row = (523,560,586,594) if s==1 else (11441,11478,11504,11512)
        for i,j in zip(row,row[1:]):
            edges.extend(belt(bm,x,None,26,(i,j)))
        for at,n in [(239 if s==1 else 236,26),(266 if s==1 else 262,26),
                     (371,26),(384,26),(393,28),(404,28),(413,28)]:
            edges.extend(belt(bm,x,at,n))
    assert len(set(edges))==len(edges)
    bmesh.ops.subdivide_edges(bm, edges=edges, cuts=1, use_grid_fill=True, smooth=0.)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    out = world(body)
    assert np.array_equal(p,out[:len(p)]) and len(out)==len(p)+len(edges)
    for k in mesh.shape_keys.key_blocks:
        assert np.allclose(arr(k.data,'co')[len(p):],arr(mesh.vertices,'co')[len(p):],atol=1e-7)
    return out
