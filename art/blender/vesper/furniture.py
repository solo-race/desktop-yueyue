"""Vesper's reading room. Dimensions are millimetres, relative to each floor pivot."""
from math import cos, exp, pi, sin, sqrt, tau
from types import SimpleNamespace

from .form import material, walls
from .joinery import brass, facing, garnet, walnut


def _finish(k, upholstered):
    def make(name, *args):
        return material(k.root.name + ' / ' + name, *args)

    label = k.root.name + ' / '
    return SimpleNamespace(
        wood=walnut(label+'Black walnut', 'Z'),
        cut=walnut(label+'Long rail', 'X'),
        side=walnut(label+'Return rail', 'Y'),
        ebony=walnut(label+'Ebonised moulding', 'X', dark=True),
        brass=brass(label+'Burnished brass'),
        bronze=brass(label+'Oxidised brass', recessed=True),
        gem=garnet(label+'Pyrope'),
        inset=garnet(label+'Foil-backed inlay', flush=True) if not upholstered else None,
        facing=facing(label+('Mulberry velvet' if upholstered else 'Oxblood leather'), upholstered),
        welt=make('Silk braid', 'a34755', .54) if upholstered else None)


def _bend(a, b, c, d, n=16):
    """Cubic segment in the plane of a carving."""
    return [tuple((1-t)**3*p + 3*t*(1-t)**2*q + 3*t*t*(1-t)*r + t**3*s
                  for p, q, r, s in zip(a, b, c, d)) for t in (i/n for i in range(n+1))]


def _oblong(x, y, r):
    return [(u*(x-r)+r*cos(t), v*(y-r)+r*sin(t))
            for i, (u, v) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1)))
            for t in ((i+j/8)*pi/2 for j in range(9))]


def _panel(k, name, place, path, z0, z1, mat, radius=0):
    return k.mesh(name, [place(x, y, z) for z in (z0, z1) for x, y in path],
                  walls(len(path), 2), mat, bevel=radius)


def _leg(k, m, x, y, height, size, splay):
    """Turned pear foot, ten flutes fading into the shaft, two banded collars."""
    # z, radius, inlay on the next section, depth of carving
    profile = [(0,.63,2,0), (.012,.69,2,0), (.03,.69,1,0), (.036,.62,1,0),
               (.05,.61,0,0), (.066,.76,0,0), (.082,.79,0,0), (.096,.76,0,0),
               (.116,.58,0,0), (.134,.48,1,0), (.141,.53,2,0), (.154,.53,1,0),
               (.161,.49,0,0), (.178,.47,0,0), (.22,.50,0,.055),
               (.54,.62,0,.07), (.666,.73,0,.076), (.714,.76,0,.066),
               (.748,.73,0,0), (.76,.70,1,0), (.765,.82,2,0), (.777,.82,1,0),
               (.785,.72,0,0), (.797,.69,0,0), (.819,.82,0,.04),
               (.847,.97,0,.083), (.871,1,0,.087), (.897,.95,0,.07),
               (.92,.74,0,0), (.929,.73,1,0), (.934,.82,2,0), (.944,.82,1,0),
               (.951,.78,0,0), (.958,.79,0,0), (.981,1,1,0), (1,1,1,0)]
    verts = []
    n = 60
    for h, r, _, flute in profile:
        dx, dy = (v*(1-h) for v in splay)
        for i in range(n):
            t = tau*i/n
            rad = size * (r - flute*(.5 + .5*cos(10*t))**2)
            verts.append((x+dx+rad*cos(t), y+dy+rad*sin(t), h*height))
    leg = k.mesh('Fluted baluster', verts, walls(n, len(profile)), m.wood, smooth=True)
    leg.data.materials.append(m.ebony)
    leg.data.materials.append(m.brass)
    for i, f in enumerate(leg.data.polygons):
        if i == 0 or i == len(leg.data.polygons)-1:
            f.use_smooth = False
        else:
            f.material_index = profile[(i-1)//n][2]


def _jewel(k, m, place, x, y, z, r):
    # A low twelve-sided rose in a stepped collet. The brass under the
    # pavilion reflects warm light through the crown rather than a flat decal.
    def polar(a, radius, h):
        return place(x+r*radius*cos(a), y+r*radius*sin(a), z+h*r)

    n = 12
    cut = [(.12,-.41,0), (.8,-.078,.5), (1,.12,0), (1,.175,0),
           (.735,.495,.5), (.412,.625,0)]
    points = [polar(tau*(i+spin)/n, radius, h)
              for radius,h,spin in cut for i in range(n)]
    faces = []
    for j, quad in enumerate(walls(n, len(cut))):
        if len(quad) != 4 or (j-1)//n == 2:
            faces.append(quad)
        else:
            a, b, c, d = quad
            if (j-1)//n in (1,4):
                a,b,c,d = b,c,d,a
            faces.extend([(a,b,d), (b,c,d)])
    k.mesh('Rose cut', points, faces, m.gem)
    lip = [(1.16,-.66), (1.26,-.46), (1.25,-.32), (1.13,-.23),
           (1.12,.07), (1.06,.21), (.977,.23), (.935,.15), (.94,-.52)]
    k.mesh('Collet', [polar(tau*i/48,a,h) for a,h in lip for i in range(48)],
           walls(48, len(lip)), m.brass, smooth=True)


def _rose(k, m, place, x, y, z, r):
    """Four folded leaves and a cut garnet, raised from a rail or cartouche."""
    verts, faces = [], []
    for i in range(4):
        c, s = cos(i*pi/2), sin(i*pi/2)
        start = len(verts)
        for a, b, h in ((.01,0,0), (.46,-.24,.03), (1,0,0), (.46,.24,.03),
                        (.38,0,.24), (.45,0,-.09)):
            verts.append(place(x+r*(a*c-b*s), y+r*(a*s+b*c), z+h*r))
        for j in range(4):
            p, q = start+j, start+(j+1)%4
            faces.extend([(p,q,start+4), (q,p,start+5)])
    k.mesh('Fourfold fleurons', verts, faces, m.brass)
    _jewel(k, m, place, x, y, z+.19*r, .218*r)


def _sides(path):
    """From the centreline round the right-hand half and back."""
    return path + [(-x, y) for x, y in path[-2:0:-1]]


def _span(half):
    return [(-x, y) for x, y in half[:0:-1]] + half


def _reed(k, name, place, path, d, r, mat):
    """A round moulding with the ends cut square to its centreline."""
    n = 12
    verts = []
    for i, (x, y) in enumerate(path):
        a, b = path[max(0, i-1)], path[min(i+1, len(path)-1)]
        u, v = b[0]-a[0], b[1]-a[1]
        inv = r/sqrt(u*u+v*v)
        for j in range(n):
            t = j*tau/n
            verts.append(place(x-inv*v*cos(t), y+inv*u*cos(t), d+r*sin(t)))
    ob = k.mesh(name, verts, walls(n, len(path)), mat, smooth=True)
    ob.data.polygons[0].use_smooth = ob.data.polygons[-1].use_smooth = False


def _rail(k, m, place, width, grain):
    hem = (_bend((0, 245), (59, 310), (67, 267), (width*.48, 304))
           + _bend((width*.48, 304), (width*.68, 326), (width*.83, 306), (width, 258))[1:])
    outline = _sides(hem+[(width, 339), (0, 339)])
    _panel(k, 'Scalloped valance', place, outline, -16, 16, grain, 3)
    for depth, r, mat in [(8, 5, m.ebony), (14, 1.4, m.bronze)]:
        _reed(k, 'Fluted hem', place, [(x, y+depth) for x, y in _span(hem)], 16, r, mat)
    _rose(k, m, place, 0, 295, 17, 30)


def _cushion(k, m):
    # The upper contact patch is level; the pad rolls away towards its piping.
    def outline(inset, z):
        return [(x, y-16, z) for x, y in _oblong(346-inset, 316-inset, 68-inset*.4)]

    rings = [(24, 356), (11, 363), (4, 374), (0, 391), (1, 405), (7, 426),
             (15, 438), (31, 448), (53, 453), (79, 454)]
    k.mesh('Rolled velvet seat', [v for inset, z in rings for v in outline(inset, z)],
           walls(len(outline(0, 0)), len(rings)), m.facing, smooth=True)
    for inset, z in ((3, 378), (10, 431)):
        k.wire('Piped seam', outline(inset, z), 3, m.welt, loop=True)


def _back(x, z, depth):
    # Rake the whole back including its carving, clear of the long silver locks.
    return x, 359 + (z-360)*.13 - depth, z


def _reverse(x, z, depth):
    return _back(-x, z, -depth)


def _shield(u, t):
    """Normalised coordinates on the lancet (u=-1..1, t=0..1)."""
    low = 537 + 20*u*u
    high = 1040 + 140*(1-abs(u))**1.45
    return (216+18*cos(tau*t))*u, low+(high-low)*t


def _tuft(k, m):
    nx, ny = 144, 192
    verts, faces = [], []
    for j in range(ny+1):
        t = j/ny
        for i in range(nx+1):
            u = 2*i/nx - 1
            x, z = _shield(u, t)
            # Two families of diagonal creases converge at recessed buttons.
            a, b = (sin(pi*(x+s*.75*(z-622))/136)**2 for s in (-1, 1))
            edge = 1-exp(-min((1-abs(u))*14, t*30, (1-t)*30)**2)
            depth = 26+edge*(22+9*(a*b)**.31-6*(exp(-38*a)+exp(-38*b))-6*exp(-7*(a+b)))
            verts.append(_back(x, z, depth))
            if i < nx and j < ny:
                p = j*(nx+1)+i
                faces.append((p, p+1, p+nx+2, p+nx+1))
    # Turn the cloth over its support. Use the exact boundary of the sewn grid.
    rim = (list(range(nx)) + [j*(nx+1)+nx for j in range(ny)]
           + [len(verts)-1-i for i in range(nx)] + [j*(nx+1) for j in range(ny, 0, -1)])
    end = len(verts)
    for i, p in enumerate(rim):
        x, _, z = verts[p]
        verts.append(_back(x, z, 17))
        q = (i+1) % len(rim)
        faces.append((rim[q], p, end+i, end+q))
    faces.append(tuple(reversed(range(end, len(verts)))))
    k.mesh('Diamond smocking', verts, faces, m.facing, smooth=True)
    # A coarser guide gives the cord room to bend at the three sharp corners.
    k.wire('Braided welt', (verts[p] for p in rim[::4]), 4, m.welt, loop=True)
    for row in range(6):
        for i in range(-2, 3):
            if i%2 == row%2 and (row < 5 or abs(i) == 1):
                x, z = i*68, 622+row*68/.75
                k.ball('Tuft button', _back(x, z, 34), (9, 6, 9), m.bronze, n=16)


def _foil(k, m, place, x, z, depth, size):
    """Open quatrefoil with a smaller concentric fillet."""
    for scale, radius, mat in ((1, .095, m.wood), (.892, .028, m.brass)):
        path = []
        for j in range(96):
            t = j*tau/96
            # A rounded cusp keeps the inner bend wider than the wood section.
            r = size*scale*(.79+.21*cos(4*t))
            path.append(place(x+r*cos(t), z+r*sin(t), depth))
        k.wire('Quatrefoil', path, radius*size, mat, loop=True)


def _headboard(k, m):
    def around(scale):
        half = ([_shield(i/20, 0) for i in range(20)]
                + [_shield(1, i/32) for i in range(32)]
                + [_shield(1-i/30, 1) for i in range(31)])
        return [(x*scale, 850+(z-850)*scale) for x, z in _sides(half)]

    _panel(k, 'Lancet', _back, around(1.13), -26, 23, m.wood, 5)
    for sign in (-1, 1):
        for scale, radius, mat in ((1.075, 10, m.ebony), (1.04, 2.2, m.brass)):
            k.wire('Gothic moulding', (_back(x, z, sign*25) for x, z in around(scale)),
                   radius, mat, loop=True)
    _tuft(k, m)
    # The reverse is a second finished face, visible from behind the desk.
    _foil(k, m, _back, 0, 837, -30, 106)
    _rose(k, m, _reverse, 0, 837, 27, 52)
    outline = (_bend((0, 574), (62, 624), (157, 645), (157, 752))
               + _bend((157, 752), (157, 1004), (123, 991), (0, 1129))[1:])
    for d, r, mat in ((-28, 9, m.cut), (-36, 1.8, m.bronze)):
        k.wire('Carved reverse', (_back(x, z, d) for x, z in _sides(outline)), r, mat, loop=True)


def _crown(k, m):
    # Carved double ogee above the upholstery, leaving a pierced tympanum.
    half = (_bend((0, 1447), (78, 1315), (145, 1265), (217, 1242))
            + _bend((217, 1242), (287, 1214), (251, 1153), (311, 1107))[1:])
    path = half+[(311, 1054)]+[(x, z-44) for x, z in half[-2::-1]]
    _panel(k, 'Ogee crest', _back, _sides(path)[::-1], -23, 23, m.cut, 4)
    _panel(k, 'Lower cross rail', _back, [(-308, 514), (308, 514), (308, 558), (-308, 558)],
           -21, 21, m.cut, 4)
    for face in (_back, _reverse):
        for drop, radius, mat in ((13, 7, m.ebony), (26, 1.6, m.brass)):
            _reed(k, 'Crown braid', face, [(x,z-drop) for x,z in _span(half)], 24, radius, mat)
        _reed(k, 'Cross fillet', face, [(-305, 523), (305, 523)], 21, 3, m.bronze)
        _rose(k, m, face, 0, 1409, 24, 30)
    for s in (-1, 1):
        curve = (_bend((64, 1281), (134, 1174), (214, 1242), (233, 1154))
                 + _bend((233, 1154), (245, 1092), (177, 1115), (177, 1069))[1:])
        for depth, r, mat in ((0, 15, m.wood), (-14, 2.2, m.bronze), (14, 2.2, m.bronze)):
            _reed(k, 'Branch', _back, [(s*x,z) for x,z in curve], depth, r, mat)
        _reed(k, 'Top rail', _back, [(228*s, 1027), (312*s, 1027)], 0, 19, m.wood)
        # Narrow openwork between the stile and the padded panel.
        for base in (562, 803):
            leaf = _bend((302, base), (258, base+65), (226, base+95), (302, base+241))
            for d, r, mat in ((0, 12, m.wood), (11, 2, m.bronze)):
                _reed(k, 'Pierced shoulder', _back, [(s*x,z) for x,z in leaf], d, r, mat)
        k.box('Stile foot', (s*303, 311, 349), (70, 102, 77), m.wood, 6)
        k.rod('Raked stile', _back(s*305, 354, 0), _back(s*305, 1108, 0),
              28, m.wood, end=23, bevel=3)
        for z in (487, 513, 1039, 1084, 1113):
            k.rod('Stile collar', _back(s*305, z-7, 0), _back(s*305, z+7, 0),
                  34, m.brass if z == 1084 else m.ebony, bevel=2)
        for z, r, h, mat in ((1136, 29, 32, m.wood), (1161, 19, 9, m.brass),
                              (1191, 22, 37, m.wood)):
            k.ball('Finial', _back(s*305, z, 0), (r, r, h), mat)
        k.rod('Spire', _back(s*305, 1205, 0), _back(s*305, 1261, 0),
              18, m.wood, end=1.5, bevel=1)
    _foil(k, m, _back, 0, 1285, 0, 72)
    k.ball('Crest drop', _back(0, 1379, 0), (17, 17, 34), m.wood)
    k.ball('Brass bead', _back(0, 1367, 0), (17, 17, 6), m.brass)


def chair(k):
    m = _finish(k, True)
    for s in (-1, 1):
        _leg(k, m, s*287, -277, 319, 38, (20*s, -16))
        _leg(k, m, s*287, 262, 319, 38, (20*s, 54))
        _rail(k, m, lambda x,z,d: (s*x, -8-s*(271+d), z), 287, m.cut)
        _rail(k, m, lambda x,z,d: (s*(286+d), -8+s*x, z), 271, m.side)
    for inset, lo, hi, mat in ((14, 313, 331, m.ebony), (11, 331, 336, m.brass),
                                (6, 336, 353, m.cut), (0, 353, 366, m.ebony)):
        _panel(k, 'Seat frame', lambda x,y,z: (x, y-16, z),
               _oblong(346-inset, 316-inset, 58), lo, hi, mat, 2)
    _cushion(k, m)
    _headboard(k, m)
    _crown(k, m)
    k.point('seat', (0, 0, 454))
    k.point('seat.front', (0, -332, 391))


def _marquetry(k, m, side, corners, verts, faces, mats):
    """Lancets, quatrefoils and garnet diamonds cut into the two end rails."""
    n = 96
    start = len(verts)
    strips = (m.ebony, m.bronze, m.side, m.brass, m.ebony, m.brass, m.bronze, m.brass)
    # Join the four corners of the rail to the four quadrants of the lancet.
    for i, c in enumerate(corners):
        arc = [start+(j%n)*len(strips) for j in range(i*n//4, (i+1)*n//4+1)]
        faces.append((c, corners[(i+1)%4], arc[-1]))
        faces.extend((c, b, a) for a,b in zip(arc, arc[1:]))
    mats.extend([m.side]*(n+4))
    for i in range(n):
        t = i*tau/n
        x, y = sin(t), -cos(t)
        a, b = abs(x)/66, y/242
        lancet = 2/(a+sqrt(a*a+4*b*b))   # |X|/w + (Y/h)^2 = 1
        foil = 46*(.79+.21*cos(4*t))
        diamond = 14/(abs(x)+.55*abs(y))
        for r in (lancet, .92*lancet, .88*lancet, foil, foil-4, 1.16*diamond, diamond):
            verts.append((side*(694+r*x), side*r*y, 735))
        verts.append((side*(694+x*diamond), side*y*diamond, 726))
    for j, mat in enumerate(strips):
        rim = [start+i*len(strips)+j for i in range(n)]
        if j == len(strips)-1:
            centre = len(verts)
            verts.append((side*694, 0, 724))
            faces.extend((a,b,centre) for a,b in zip(rim, rim[1:]+rim[:1]))
            mats.extend([mat]*n)
        else:
            faces.extend((a,b,b+1,a+1) for a,b in zip(rim, rim[1:]+rim[:1]))
            mats.extend([mat]*n)

    # Reverse-cut the pavilion below the writing plane. The flat diamond
    # table fills the brass-lined pocket all the way to its four corners.
    points = [(side*694+x*a, y*a, z) for z,a in ((726,.33), (730,.8), (734,.98), (735,1))
              for x,y in ((0, -14/.55), (14, 0), (0, 14/.55), (-14, 0))]
    k.mesh('Inlaid lozenge', points, walls(4, 4), m.inset)


def _tabletop(k, m):
    """A single, flush writing plane, including the fillets around the leather."""
    # Half extents, corner radius, elevation, material of the next strip.
    rings = [(784, 354, 48, 691, m.ebony), (789, 359, 51, 696, m.ebony),
             (789, 359, 51, 701, m.cut), (786, 356, 49, 705, m.cut),
             (791, 361, 52, 712, m.brass), (794, 364, 54, 712, m.brass),
             (794, 364, 54, 716, m.ebony), (805, 375, 63, 716, m.ebony),
             (810, 380, 68, 720, m.cut), (810, 380, 68, 722, m.bronze),
             (810, 380, 68, 725, m.cut), (810, 380, 68, 728, m.cut),
             (807, 377, 65, 733, m.cut), (802, 372, 60, 735, m.cut),
             (786, 356, 44, 735, m.bronze), (783, 353, 41, 735, m.cut),
             (605, 320, 42, 735, m.ebony), (597, 312, 36, 735, m.brass),
             (593, 308, 33, 735, m.ebony), (588, 303, 28, 735, m.facing),
             (578, 293, 58, 735, m.bronze), (576, 291, 56, 735, m.facing)]
    verts = [(x, y, z) for w,h,r,z,_ in rings for x,y in _oblong(w, h, r)]
    n = len(verts)//len(rings)
    faces = walls(n, len(rings))
    mats = [m.ebony] + [row[-1] for row in rings[:-1] for _ in range(n)] + [m.facing]
    # The two vertical edges of the rounded rectangle run south/north.
    border = next(i for i,row in enumerate(rings) if row[0] == 783)
    for side, index in ((1, n-1), (-1, n//2-1)):
        face = 1+border*n+index
        corners = faces.pop(face)
        mats.pop(face)
        _marquetry(k, m, side, corners, verts, faces, mats)
    top = k.mesh('Tooled writing surface', verts, faces, m.ebony)
    palette = [m.ebony, m.cut, m.bronze, m.brass, m.facing, m.side]
    for mat in palette[1:]:
        top.data.materials.append(mat)
    for f, mat in zip(top.data.polygons, mats):
        f.material_index = palette.index(mat)
        f.use_smooth = (f.index-1)//n in (1, 5, 8, 9, 10, 11)


def _arcade(k, m, s):
    """Pierced arch beneath each drawer. Keep the centre bay clear to the floor."""
    def end(x, z, d):
        return s*(669+d), s*x, z

    half = (_bend((0, 524), (73, 459), (126, 478), (197, 431))
            + _bend((197, 431), (235, 405), (242, 345), (279, 299))[1:])
    outer = [(x, z+36) for x,z in half]
    _panel(k, 'Pointed side arch', end, _sides(half + outer[::-1]), -17, 17, m.side, 3)
    for side in (-1, 1):
        for rise, r, mat in ((10, 6, m.ebony), (22, 2, m.bronze)):
            _reed(k, 'Ogee fillet', end, [(x, z+rise) for x,z in _span(half)],
                  side*17, r, mat)
    for hand in (-1, 1):
        _foil(k, m, end, hand*171, 523, 0, 46)
        leaf = _bend((228, 562), (266, 504), (217, 482), (223, 433))
        _reed(k, 'Spandrel leaf', end, [(hand*x, z) for x,z in leaf], 0, 12, m.wood)
        leaf = _bend((50, 509), (105, 522), (113, 551), (111, 580))
        _reed(k, 'Spandrel leaf', end, [(hand*x, z) for x,z in leaf], 0, 10, m.wood)

        def face(u, z, d):
            return s*u, hand*284-s*d, z

        brace = _bend((527, 563), (558, 486), (652, 496), (675, 309))
        _reed(k, 'Knee brace', face, brace, 0, 19, m.wood)
        for d in (-18, 18):
            _reed(k, 'Knee fillet', face, brace, d, 2.8, m.bronze)
        _foil(k, m, face, 609, 512, 0, 43)


def _drawer(k, m, s):
    x = s*649
    k.box('Drawer case', (x, -6, 631), (256, 618, 128), m.side, 6)
    k.box('Plinth', (x, 0, 565), (267, 638, 21), m.ebony, 5)
    k.box('Lower stringing', (x, 0, 575), (264, 634, 4), m.bronze, 1)

    # Front and rear have distinct hardware, with panelled sides on the case.
    def front(u, z, d):
        return x-u, 303+d, 631+z

    def rear(u, z, d):
        return x+u, -315-d, 631+z

    for place in (front, rear):
        _panel(k, 'Drawer surround', place, _oblong(118, 49, 12), -3, 5, m.ebony, 2)
        _panel(k, 'Raised panel', place, _oblong(113, 44, 9), 4, 17, m.cut, 4)
        k.wire('Panel inlay', (place(u,z,17) for u,z in _oblong(100, 32, 14)),
               1.7, m.bronze, loop=True)
    _rose(k, m, rear, 0, 0, 17, 27)
    k.rod('Escutcheon', front(0, 12, 16), front(0, 12, 24), 23, m.bronze, bevel=2)
    for radius, depth, wire in ((20.5, 24, 1.6), (16.3, 24, .9)):
        k.wire('Chased rim', (front(radius*cos(tau*i/48), 12+radius*sin(tau*i/48), depth)
                              for i in range(48)), wire, m.brass, loop=True)
    k.rod('Handle socket', front(0, 12, 23), front(0, 12, 30), 14, m.bronze, bevel=1)
    _jewel(k, m, front, 0, 12, 35, 10.8)
    ring = _bend((0, -31), (28, -27), (40, 9), (0, 13))
    k.wire('Pendant pull', (front(u,z,28.5) for u,z in _sides(ring)), 5.2, m.brass, loop=True)
    for hand in (-1, 1):
        k.wire('Side bead', ((x+hand*128, u-6, z+631) for u,z in _oblong(286, 40, 22)),
               5, m.ebony, loop=True)
        k.wire('Side inlay', ((x+hand*128, u-6, z+631) for u,z in _oblong(274, 29, 15)),
               1.6, m.bronze, loop=True)

    def frieze(u, z, d):
        return x+s*(128+d), s*u-6, z+631

    _rose(k, m, frieze, 0, 0, 0, 27)
    for hand in (-1, 1):
        stem = _bend((25, 0), (69, 39), (150, -36), (245, 0))
        branch = _bend((237, -3), (175, -14), (137, 39), (81, 7))
        for path in (stem, branch):
            _reed(k, 'Chased leaf', frieze, [(hand*u,z) for u,z in path], 1, 2.7, m.bronze)


def desk(k):
    m = _finish(k, False)
    _tabletop(k, m)
    for s in (-1, 1):
        for t in (-1, 1):
            _leg(k, m, s*669, t*271, 561, 54, (s*28, t*38))
        _drawer(k, m, s)
        _arcade(k, m, s)
    k.point('top', (0, 0, 735))
    k.point('top.front', (0, 372, 735))
