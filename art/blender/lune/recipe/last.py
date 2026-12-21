"""Asymmetric round last, throat, bevelled platform and a separate low block heel.

Each line is a radial rib of the pattern, in mm. Starts at the toe and
runs towards the outer quarter. Left and right feet use +u outwards.
"""
from math import sin, cos, pi, tau

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from .form import ease, grid, mesh_mm, part, pipe, sheet

# (feather xy, belly xyz, shoulder xyz, turned opening xyz).
# The first three rows across the toe fan out over the metatarsals.
RIBS = [
    ((-4,-165), (-4,-166,20), (-4,-154,41.5), (-4,-108,41.6)),
    ((13,-163.4), (13,-164.6,19), (11,-152,40), (7,-105,41.3)),
    ((28,-157), (29,-158,18), (23,-146,36), (16,-97,41.9)),
    ((40,-145), (41,-146,17), (33,-135,32), (23.5,-86,43.1)),
    ((48,-130), (49,-131,16), (39,-122,28.6), (30,-75,44.5)),
    ((52,-113), (53,-114,16), (46,-107,28), (35,-65,45.6)),
    ((53,-94), (54,-94,18), (51,-91,30), (38.5,-53,48)),
    ((54,-73), (55,-73,21), (53,-70,33), (39.8,-41,51)),
    ((53,-53), (54,-53,24), (52,-50,38), (40.1,-28,54.6)),
    ((50,-34), (51,-34,30), (49,-32,44), (40.1,-15,58)),
    ((47,-16), (48,-16,36), (46,-15,50), (39.8,-2,61.4)),
    ((44,0), (45,0,40), (44,1,55), (39.1,11,64.5)),
    ((42,17), (43,17,41), (42,18,58), (37.8,23,67)),
    ((41,33), (42,33,42), (41,34,60), (35.4,36,70)),
    ((40,48), (41,48,44), (40,48,65), (30.8,50,75)),
    ((36,62), (38,62,45), (36,62,70), (24.5,62,81)),
    ((28,74), (30,74,46), (28,74,73), (16,70,86)),
    ((16,81), (17,82,47), (16,81,75), (9,74,89)),
    ((2,83), (2,85,48), (2,83,76), (2,75,90)),
    ((-13,81), (-14,82,47), (-13,81,75), (-6,74,89)),
    ((-26,74), (-28,74,46), (-26,74,73), (-14,70,86)),
    ((-35,62), (-37,62,45), (-35,62,70), (-21.5,62,81)),
    ((-39,48), (-40,48,44), (-39,48,65), (-29,50,75)),
    ((-40,33), (-41,33,42), (-40,34,60), (-34.5,36,70)),
    ((-40.5,17), (-41.5,17,41), (-41,18,58), (-38.5,23,67)),
    ((-40,0), (-41,0,40), (-41,1,55), (-39.2,10,64.5)),
    ((-39,-16), (-40,-16,36), (-41,-15,50), (-39.6,-4,61)),
    ((-38,-34), (-40,-34,31), (-41,-32,46), (-39,-18,57)),
    ((-40,-53), (-41,-53,27), (-42,-50,40), (-38.7,-33,52)),
    ((-44,-73), (-46,-73,25), (-46,-70,38), (-39.1,-47,49)),
    ((-49,-94), (-51,-94,24), (-50,-91,37), (-39.7,-59,49.5)),
    ((-51,-115), (-53,-116,23), (-50,-110,38), (-39.9,-70,48.9)),
    ((-51,-134), (-53,-136,22), (-49,-126,38), (-38.8,-81,48.5)),
    ((-48,-147), (-50,-149,22), (-44,-137,38.7), (-35,-91,48)),
    ((-39,-158), (-41,-159,22), (-36,-146,39.5), (-28,-99,46.8)),
    ((-23,-163.5), (-24,-164.5,21), (-21,-152,41), (-17,-105.7,43.5)),
]


def world(p, side):
    q = np.array(p, dtype=float)
    x, y = q[..., 0].copy(), q[..., 1].copy()
    origin, turn = (79.5, .09) if side > 0 else (76.6, .101)
    q[..., 0] = side*(origin+cos(turn)*x-sin(turn)*y)
    q[..., 1] = sin(turn)*x+cos(turn)*y
    return q


def perimeter(xy):
    tangent = np.roll(xy, -1, 0) - np.roll(xy, 1, 0)
    v = np.stack((tangent[:, 1], -tangent[:, 0]), axis=1)
    return v / np.linalg.norm(v, axis=1)[:, None]


def deck(y):
    return -2.5 + 7.9*ease(-111, -170, y) + 26.6*ease(-86, 21, y)


def tread(y):
    # Toe spring, broad landing under the ball, then a visible bridge.
    return -19 + 7.1*ease(-106, -170, y) + 35*ease(-66, 21, y)


def seam(g, name, ob, guides, mat, closed=False):
    """Recess the ends of each dark stitch into the finished outer skin."""
    vertices, faces = mesh_mm(ob)
    data = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    surface = BVHTree.FromPolygons(vertices, [f for f, p in zip(faces, data.polygons)
                                            if not p.material_index])
    points, stitches = [], []
    for guide in guides:
        if closed:
            guide = np.vstack((guide, guide[0]))
        lengths = np.r_[0, np.cumsum(np.linalg.norm(np.diff(guide, axis=0), axis=1))]
        count = round(lengths[-1]/3.4)
        for i in range(count):
            rows = []
            for t, lift in [(0,-.17), (.15,.025), (.50,.072), (.85,.025), (1,-.17)]:
                d = (i + .11 + .78*t)*lengths[-1]/count
                target = [np.interp(d, lengths, col) for col in guide.T]
                hit, n, _, _ = surface.find_nearest(target)
                j = np.searchsorted(lengths, d)
                tangent = guide[j]-guide[j-1]
                across = n.cross(tangent).normalized()
                rows.append([hit+n*lift+.151*(n*cos(q)+across*sin(q))
                             for q in np.arange(6)*tau/6])
            start = len(points)
            points.extend(np.reshape(rows, (-1,3)))
            stitches.extend(tuple(start+v for v in f) for f in grid(rows, loop=True))
            stitches.extend([tuple(range(start+5,start-1,-1)), tuple(range(start+24,start+30))])
    part(g, 'Lune | '+name, points, stitches, mat, reverse=True)


def break_chart(mesh, rows):
    """Two lengths in the upper pattern: along the U, then down to the feather."""
    a = np.asarray(rows[::-1])
    lip = a[0]
    edge = np.linalg.norm(np.roll(lip,-1,axis=0)-lip, axis=1)
    u = np.r_[0, np.cumsum(edge[:-1])]
    u[u > edge.sum()/2] -= edge.sum()
    v = np.linalg.norm(np.diff(a,axis=0),axis=2)
    v = np.cumsum(np.vstack((np.zeros(len(lip)),v)),axis=0)[::-1]
    uv = np.stack(np.broadcast_arrays(u,v),axis=-1).reshape(-1,2)
    corners = uv[[i.vertex_index for i in mesh.loops]].reshape(-1,4,2)
    # Wrap at the rear seam, so no quarter runs across the toe pattern.
    du = corners[:,:,0] - corners[:,0:1,0]
    corners[:,:,0] -= edge.sum()*np.rint(du/edge.sum())
    chart = mesh.uv_layers.new(name='Break')
    chart.uv.foreach_set('vector', ((corners+[260,2])/[520,106]).astype('f').ravel())


def upper(g, side, tag, m):
    outline, belly, shoulder, lip = (np.array(a, float) for a in zip(*RIBS))
    for row in [belly, shoulder, lip]:
        row[:, 2] += 5*ease(-86, 21, row[:, 1])
    bottom = np.column_stack((outline, deck(outline[:, 1])))
    # Extra cross section down to the feather, then a rounded turnover.
    rows = [bottom-[0,0,1.3], bottom, bottom*.86+belly*.14, belly, shoulder,
            .48*shoulder+.52*lip, .073*shoulder+.927*lip, lip]
    leather = sheet(g, 'Lune | vamp.'+tag, world(rows, side), m['upper'],
                    reverse=side < 0, loop=True, level=2, thickness=2.2)
    break_chart(leather.data, rows)
    leather.data.materials.append(m['lining'])
    leather.modifiers[-1].material_offset = 1
    # Match the cubic limit of the topline, including its U at the toe.
    pipe(g, 'Lune | topline.'+tag, world(lip, side), 1.9, m['binding'], closed=True)
    # Follow the turned edge, ca. 3.7 mm into the vamp, not a parallel circle.
    inward = shoulder-lip
    guide = lip+3.7*inward/np.linalg.norm(inward, axis=1)[:,None]
    for _ in range(3):
        guide = np.stack((.75*guide+.25*np.roll(guide,-1,0),
                          .25*guide+.75*np.roll(guide,-1,0)), axis=1).reshape(-1,3)
    seam(g, 'topstitch.'+tag, leather, [world(guide, side)], m['thread'], closed=True)
    # Folded stay over the back seam.
    stay = []
    for row in rows[1:]:
        w = 4.1 - 1.7*ease(29, 89, row[18, 2])
        back = (row[17]+row[18]*4+row[19])/6
        stay.append([back+[x, 1.46-.033*x*x, 0] for x in (-w, -.92*w, 0, .92*w, w)])
    sheet(g, 'Lune | backstay.'+tag, world(stay, side), m['binding'], reverse=side > 0,
          level=2, thickness=.88)
    return outline


def slab(g, name, side, rows, mat):
    """Close the flat heel faces with support loops. Keep the waist cambered."""
    n, start = len(rows[0]), (len(rows)-1)*len(rows[0])
    faces = list(grid(rows, loop=True))
    faces.extend([tuple(reversed(range(n))), tuple(range(start, start+n))])
    return part(g, 'Lune | '+name, world(np.reshape(rows, (-1,3)), side), faces, mat,
                reverse=side < 0, level=2)


def sole(g, side, tag, m, xy):
    normal = perimeter(xy)
    y = xy[:, 1]
    high, low = deck(y), tread(y)
    # Profiles include rolled upper seam, recessed joint and thinner floor leather.
    rows = []
    for shift, height in [(-2,low+.2), (1,low+.2), (1.85,low+.42), (2.06,low+.81),
                          (2.16,low+1.73), (2.35,low+2.83), (2.3,low+3.15),
                          (1.94,low+3.36), (1.85,low+3.66), (2.09,low+3.93),
                          (2.28,low+4.07), (2.5,high-2.47), (2.6,high-2.18),
                          (3.09,high-1.97), (3.19,high-.51), (2.75,high+.21),
                          (1.15,high+.61), (-1.8,high+.56)]:
        rows.append(np.column_stack((xy+shift*normal, height)))
    # Join opposite sides with longitudinal strips, not one nonplanar n-gon.
    n = len(xy)
    faces = list(grid(rows, loop=True))
    for start in [0, (len(rows)-1)*n]:
        for i in range(n//2):
            face = list(dict.fromkeys((i, i+1, n-i-1, (n-i) % n)))
            faces.append(tuple(start+v for v in (face[::-1] if not start else face)))
    sole = part(g, 'Lune | waist.'+tag, world(np.reshape(rows, (-1,3)), side), faces,
                m['sole'], reverse=side < 0, level=2)
    sole.data.materials.append(m['welt_edge'])
    for f in sole.data.polygons:
        if 7*n <= f.index < 9*n or 12*n <= f.index < 16*n:
            f.material_index = 1


def heel(g, side, tag, m):
    # A low, subtly waisted block with an almost straight breast and rounded back.
    outline = np.array([(-28,17), (-13,18.6), (1,19.2), (16,18.6), (30,17),
                        (36,17), (37,22), (37.2,39), (36,55), (31,68), (20,76),
                        (10,79), (1,80), (-9,79), (-19,76), (-30,68), (-34,55),
                        (-35,39), (-35,22), (-34,17)], float)
    normal = perimeter(outline)
    rows = []
    for width, z in [(-5,-15.7),(-2.78,-15.7),(-1.75,-15.42),(-1.57,-14.8),
                     (-1.8,-12.6),(-2.7,0),(-1.5,10),(.25,15.5),(.18,16.55),
                     (-1,17.1),(-4,17.1)]:
        rows.append(np.column_stack((outline+width*normal, np.full(len(outline), z))))
    slab(g, 'block.'+tag, side, rows, m['heel'])
    rows = []
    for width, z in [(-5,-18.8),(-2.9,-18.8),(-2.15,-18.73),(-1.89,-18.27),
                     (-1.8,-16.23),(-2,-15.9),(-2.42,-15.45),(-5,-15.45)]:
        rows.append(np.column_stack((outline+width*normal, np.full(len(outline), z))))
    slab(g, 'lift.'+tag, side, rows, m['sole'])


def fasten(g, foot, side, tag, m):
    """One bar across a sloping instep; angle t runs from the inside to the buckle."""
    def seat(t, w, above):
        a = .775
        c = np.array([0, -9.7+w*cos(a), 71.6+w*sin(a)])
        direction = np.array([sin(t), -sin(a)*cos(t), cos(a)*cos(t)])
        origin = world(c, side)
        normal = world(c+direction, side)-origin
        _, _, _, depth = foot.ray_cast(origin, normal, 85)
        return origin+(depth+above)*normal

    # A shallow crown, the compressed line inside each turned edge, and its underside.
    section = [(-10,0), (-9.93,.73), (-9.66,1.14), (-9.03,1.26),
               (-8.76,1.19), (-8.56,1.06), (-8.26,1.15), (-7.8,1.27),
               (-4,1.44), (-2.3,1.48), (0,1.5), (2.3,1.48), (4,1.44), (7.8,1.27),
               (8.26,1.15), (8.56,1.06), (8.76,1.19), (9.03,1.26),
               (9.66,1.14), (9.93,.73), (10,0), (9.86,-.68), (9.41,-1.05),
               (8.55,-1.15), (4,-1.21), (2.3,-1.21), (0,-1.21), (-2.3,-1.21),
               (-4,-1.21), (-8.55,-1.15),
               (-9.41,-1.05), (-9.86,-.68)]

    def raise_bar(t):
        return (1.58 + 2.57*ease(-1.13, -1.67, t) + 1.68*ease(.41, 1.07, t)
                + 4.96*ease(1.03, 1.77, t) + .87*np.exp(-((t-1.14)/.14)**2))

    def strip(name, seq, tab=False):
        # Three real eyelets with a compressed rim. The tongue passes through the middle.
        holes = [] if tab else [.745, 1.14, 1.535]
        for t in holes:
            seq = sorted([v for v in seq if abs(v-t) > .096] + [t-.061, t, t+.061])
        rows = []
        for t in seq:
            row = []
            for w, r in section:
                if tab:
                    h = 1.38+4.5*ease(1.25, 1.90, t)
                    p = seat(t, w*.935, h+r)
                else:
                    end = ease(1.55, 1.83, t)
                    t1 = t-.105*end*(w/10)**2
                    p = seat(t1, w*(1-.105*end), raise_bar(t1)+r)
                row.append(p)
            rows.append(row)
        n, start = len(section), (len(seq)-1)*len(section)
        pts = list(np.reshape(rows, (-1,3)))
        cut, walls, inside = set(), [], []
        for t in holes:
            def edge(j, sign):
                k = n*seq.index(t)+j
                cut.update([k-n-1, k-n, k-1, k])
                return [k+a*n+b*sign for a,b in
                        [(-1,-1),(-1,0),(-1,1),(0,1),(1,1),(1,0),(1,-1),(0,-1)]]

            rim = edge(section.index((0,1.5)), 1)
            for radius, h in [(1.55,1.47), (1.26,1.31), (1.17,.98), (1.16,-.98),
                              (1.26,-1.21), (1.55,-1.21), (0,0)]:
                if radius:
                    inner = []
                    for q in np.arange(8)*tau/8-3*pi/4:
                        at = t+radius*sin(q)/38
                        inner.append(len(pts))
                        pts.append(seat(at, radius*cos(q), raise_bar(at)+h))
                else:
                    inner = edge(section.index((0,-1.21)), -1)
                walls.extend((rim[k-1],rim[k],inner[k],inner[k-1]) for k in range(8))
                inside.extend([h < 1.2]*8)
                rim = inner
        faces = [f for f in grid(rows, loop=True) if f[0] not in cut]
        lining = [f[0] % n >= 20 for f in faces] + [True, True] + inside
        faces.extend([tuple(reversed(range(n))), tuple(range(start, start+n)), *walls])
        # Omit the two former centre vertices of each window.
        used = sorted({i for face in faces for i in face})
        index = {v:i for i,v in enumerate(used)}
        ob = part(g, 'Lune | '+name+'.'+tag, np.array(pts)[used],
                  [tuple(index[v] for v in f) for f in faces], m['strap'], reverse=side > 0, level=2)
        ob.data.materials.append(m['binding'])
        ob.data.polygons.foreach_set('material_index', np.array(lining, dtype=np.int32))
        if not tab:
            guides = [np.array([seat(t,w,raise_bar(t)+1.35) for t in np.linspace(-1.85,1.69,96)])
                      for w in (-7.49,7.49)]
            seam(g, 'edge stitch.'+tag, ob, guides, m['thread'])

    strip('bar', [*np.linspace(-2.09,1.78,48), 1.81, 1.825, 1.83])
    strip('turnback', [1.07,1.085,*np.linspace(1.13,2.085,14)], tab=True)

    def buckle(u, w, lift=0):
        return seat(1.14+u/37, w, 5.77+.102*u+lift)

    def metal(name, path, radius, closed=False):
        pipe(g, 'Lune | '+name+'.'+tag, path, radius, m['buckle'], closed=closed)

    frame = []
    for i, (u, w) in enumerate([(6.9,9.25),(-6.9,9.25),(-6.9,-9.25),(6.9,-9.25)]):
        for a in np.linspace(i*pi/2,(i+1)*pi/2,7):
            frame.append(buckle(u+3.26*cos(a), w+3.26*sin(a)))
    metal('frame', frame, 1.54, True)
    metal('rail', [buckle(.12,w,-3.1+2.9*ease(9,12.6,abs(w)))
                   for w in np.linspace(-12.6,12.6,21)], 1.01)
    metal('tongue', [buckle(u,0,d) for u,d in
                     [(0,-3.1), (-.25,-1), (-.83,.93), (-3,1.22), (-8.6,1.45),
                      (-10,1.53), (-10.8,1.38), (-11.14,1.16)]], .83)


def pair(collection, legs, m):
    for side, tag in [(1, 'L'), (-1, 'R')]:
        g = bpy.data.collections.new('Lune | Mary Jane.'+tag)
        collection.children.link(g)
        outline = upper(g, side, tag, m)
        sole(g, side, tag, m, outline)
        heel(g, side, tag, m)
        fasten(g, legs[side], side, tag, m)
