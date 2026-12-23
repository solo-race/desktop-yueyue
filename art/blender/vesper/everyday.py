"""Desktop equipment and reading copies. Local +Y faces the sitter, +X is their left."""
from math import cos, exp, pi, sin, sqrt, tau

import bpy
from mathutils import Matrix, Vector

from .form import material, rgb, walls


def _bank(k, name, centers, size, mat, bevel=0):
    """Small repeated mouldings share one mesh and one bevel."""
    x, y, z = (s/2 for s in size)
    verts, faces = [], []
    for cx, cy, cz in centers:
        start = len(verts)
        verts.extend((cx+a, cy+b, cz+c)
                     for c in (-z, z) for a, b in ((-x, -y), (x, -y), (x, y), (-x, y)))
        faces.extend(tuple(start+i for i in face) for face in walls(4, 2))
    return k.mesh(name, verts, faces, mat, bevel=bevel)


def tower(k):
    steel = material('Enamel / slate', '353a44', .39, .36)
    edge = material('Rolled edge', '565f6d', .36, .53)
    black = material('Perforation', '0d121b', .62)
    trim = material('ABS / rail', '20242d', .44)
    tin = material('Connector shells', '929aa4', .3, .65)
    led = material('Power light', 'a2e9ff', .35, glow=1.6)

    # Feet, sheet-metal enclosure, two removable side covers and a rolled top lip.
    _bank(k, 'Rubber feet', [(x, y, 7) for x in (-74, 74) for y in (-156, 156)],
          (34, 46, 14), trim, 3)
    k.box('Case', (0, -8, 214), (198, 380, 406), trim, 6)
    for side in (-1, 1):
        k.box('Side panel', (99*side, -6, 216), (6, 374, 390), steel, 2.5)
        for z in (38, 394):
            k.rod('Thumb screw', (92*side, -197, z), (92*side, -202, z), 4, edge, bevel=.7)
    k.box('Roof', (0, -7, 416), (204, 378, 8), steel, 3.5)
    k.box('Dust filter', (0, -51, 419.7), (145, 250, 1.6), black, .7)
    _bank(k, 'Filter ribs', [(0, -170+6*i, 420.6) for i in range(41)],
          (141, 3, 1.2), trim, .48)
    k.box('Inlet gasket', (0, 182, 215), (202, 18, 408), black, 6)
    k.box('Faceplate', (0, 189, 365), (204, 22, 110), steel, 5)
    k.box('Lower sill', (0, 189, 20), (204, 22, 18), steel, 4)
    _bank(k, 'Side rails', [(x, 189, 169.5) for x in (-96, 96)], (12, 22, 285), steel, 2)
    _bank(k, 'Intake fins', [(i*7.1, 194, 169.5) for i in range(-12, 13)],
          (3.2, 10, 282), steel, 1.2)

    # Front controls sit just above the intake.
    for y, r, m in ((201, 12, black), (202, 10, led), (203, 8.5, edge)):
        k.rod('Power switch', (-65, y-2, 369), (-65, y, 369), r, m, bevel=.4)
    k.point('power', (-65, 203, 369))
    for x in (43, 68):
        k.box('USB shield', (x, 200, 369), (16, 1.4, 7.5), edge, .55)
        k.box('USB port', (x, 200.8, 369), (13.5, .8, 5.4), black, .35)
        k.box('Key', (x, 201.1, 370), (11, .6, 1.3), tin)
    for x in (7, 20):
        k.rod('Audio sleeve', (x, 199.5, 369), (x, 201, 369), 3.9, edge, bevel=.45)
        k.rod('Jack', (x, 200, 369), (x, 201.1, 369), 2.4, black)

    # Rear exhaust, connector strip, expansion covers and the lower PSU.
    k.box('Rear plate', (0, -197, 214), (170, 4, 374), steel, 1.8)
    k.rod('Exhaust', (-23, -198, 333), (-23, -200, 333), 54, black, n=64)
    for r in range(13, 55, 7):
        k.wire('Fan guard', [(-23 + r*cos(tau*i/64), -201, 333 + r*sin(tau*i/64))
                             for i in range(64)], 1.35, edge, loop=True)
    for s in (-1, 1):
        k.wire('Brace', [(-77, -201, 333-54*s), (31, -201, 333+54*s)], 1.9, steel)
    k.box('I/O plate', (58, -199, 312), (43, 2, 160), edge, .9)
    _bank(k, 'I/O', [(x, -200, z) for x in (48, 67) for z in (281, 296, 340, 355, 370)],
          (14.5, 2, 7.5), black, .9)
    k.box('Display out', (58, -200, 318), (28, 2, 8), black, .85)
    for x in (46, 58, 70):
        k.rod('Rear audio', (x, -199, 254), (x, -202, 254), 4.3, black, bevel=.7)
    _bank(k, 'Expansion bays', [(-2, -199, z) for z in range(127, 223, 19)],
          (148, 2.8, 16), trim, 1)
    _bank(k, 'Bay slots', [(x, -200.5, z) for x in range(-60, 65, 8)
                           for z in range(127, 223, 19)], (5, .7, 10), black, .3)
    k.box('PSU', (0, -199, 67), (154, 3, 79), trim, 1.3)
    _bank(k, 'PSU vents', [(-26, -201, z) for z in range(38, 97, 6)], (86, 1.2, 3), black, .5)
    k.box('Mains inlet', (48, -201, 60), (36, 4, 25), black, 1.8)
    _bank(k, 'Contacts', [(38, -203, 57), (48, -203, 64), (58, -203, 57)], (2, 1, 5), tin)
    k.box('Rocker', (48, -201, 87), (21, 5, 13), edge, 2)


def _wallpaper(k):
    """A small self-contained vector display: no image paths, fonts or network."""
    verts, faces, colors = [], [], []

    def paint(layer, path, shade):
        start = len(verts)
        for x, z in path:
            verts.append((x, 18.55+layer*.035, 282+z))
            colors.append(rgb(shade(z) if callable(shade) else shade))
        faces.append(tuple(range(start, len(verts))))

    paint(0, [(-265, -45), (-265, 149), (265, 149), (265, -45)],
          lambda z: '253059' if z > 0 else 'd49ea2')
    for x, z, r in ((-195, 67, 1.6), (-140, 101, 1), (-104, 80, 2), (-14, 115, 1.3),
                    (72, 57, 1.8), (145, 103, 1), (176, 84, 1.6), (216, 44, 1)):
        paint(1, [(x-r, z), (x, z+1.6*r), (x+r, z), (x, z-1.6*r)], 'ebe8e8')
    arc = [pi*i/36 for i in range(37)]
    paint(1, [(106+30*sin(t), 69+30*cos(t)) for t in arc] +
          [(106+10*sin(t), 69+30*cos(t)) for t in arc[-2:0:-1]], 'fff2d9')
    for i, (shade, ridge) in enumerate((
        ('81799b', [(-265, 12), (-216, 29), (-181, 12), (-146, 18), (-94, 1), (-58, 7),
                    (6, -10), (77, 8), (110, 0), (191, 29), (218, 17), (265, 43)]),
        ('50567d', [(-265, 40), (-226, 22), (-202, 17), (-130, -11), (-100, -8),
                    (5, -32), (58, -22), (83, -25), (140, -3), (172, -8), (265, 21)]),
        ('353e62', [(-265, -6), (-200, -10), (-119, -30), (-73, -30), (8, -44),
                    (82, -39), (125, -25), (169, -26), (192, -18), (265, -8)]),
    )):
        paint(i+2, [(-265, -45), *ridge, (265, -45)], shade)
    paint(5, [(-265, -149), (-265, -45), (265, -45), (265, -149)],
          lambda z: '9092b1' if z > -60 else '303753')
    for i in range(14):
        x, z = 115 + 6*cos(i*5), -48 - i**1.43*2.15
        r = (13-i*.6)*(1.25+.7*sin(i*3.4))
        paint(6, [(x-r, z), (x, z+.8), (x+r, z), (x, z-1.1)], 'f3d4c3' if i < 5 else 'c3adbe')
    paint(7, [(-265, -149), (-265, -36), (-221, -51), (-134, -60), (-28, -96),
              (72, -116), (191, -106), (265, -83), (265, -149)], '222c49')
    panel = material('IPS / lake at dusk', '17203b', .4, glow=1.15)
    tree = panel.node_tree
    color = tree.nodes.new('ShaderNodeVertexColor')
    color.layer_name = 'Dusk'
    tree.links.new(color.outputs['Color'], tree.nodes['Principled BSDF'].inputs['Emission Color'])
    ob = k.mesh('Display', verts, faces, panel)
    attr = ob.data.color_attributes.new(name='Dusk', type='FLOAT_COLOR', domain='POINT')
    for item, value in zip(attr.data, colors):
        item.color = value


def monitor(k):
    black = material('ABS / graphite', '20242c', .43)
    rim = material('Glass surround', '0c111a', .25)
    satin = material('Anodised foot', '424955', .37, .6)
    led = material('Standby', 'b3e4ff', glow=.9)
    k.box('Foot pad', (0, 0, 1.8), (213, 180, 3.6), black, 1.6)
    k.box('Plinth', (0, 0, 7), (227, 192, 10), satin, 4.9)
    k.box('Neck', (0, -57, 38), (65, 34, 57), satin, 5)
    _bank(k, 'Cable pass', [(x, -57, 90) for x in (-25, 25)], (15, 34, 62), satin, 4)
    k.box('Upright', (0, -57, 198), (65, 34, 172), satin, 5)
    k.rod('Hinge', (-37, -53, 277), (37, -53, 277), 17, black, bevel=2)

    # Tilt panel, graphics, physical controls and gaze point together about the hinge.
    first = len(k.group.objects)
    k.box('Chassis', (0, 3, 278), (550, 25, 320), black, 4)
    k.box('Bezel', (0, 15, 282), (541, 7, 308), rim, 2.5)
    _wallpaper(k)
    k.box('Lip', (0, 15, 125), (546, 8, 14), black, 2)
    k.box('Power LED', (-245, 19, 123), (7, 1, 1.8), led, .48)
    k.box('Back shell', (0, -20, 273), (353, 35, 177), black, 15)
    k.box('VESA', (0, -37, 277), (114, 12, 114), satin, 5)
    for x in (-48, 48):
        for z in (229, 325):
            k.rod('Bolt', (x, -42, z), (x, -44, z), 3.1, rim, bevel=.7)
    _bank(k, 'Convection slots', [(i*6, -37.5, 339) for i in range(-25, 26) if abs(i) > 10],
          (3.6, 1, 16), rim, .4)
    k.box('Input panel', (114, -37, 224), (95, 2, 22), rim, .9)
    _bank(k, 'Inputs', [(x, -38, 224) for x in (88, 113, 138)], (16, 2, 8), satin, .9)
    _bank(k, 'Sockets', [(x, -39, 224) for x in (88, 113, 138)], (13, 1, 5), rim, .4)
    k.point('screen', (0, 18.8, 282))
    pivot = Vector((0, -.053, .277))
    tilt = Matrix.Rotation(pi/36, 3, 'X')
    for ob in list(k.group.objects)[first:]:
        ob.location = pivot + tilt @ (ob.location-pivot)
        ob.rotation_euler = (tilt @ ob.rotation_euler.to_matrix()).to_euler()


def _printing(k, name, lines, ink, project=lambda x, y, z: (x, y, z), *, align='CENTER'):
    """Bake Blender's built-in type directly onto the key tops or curved paper."""
    font = bpy.data.curves.new(name, 'FONT')
    font.align_x = align
    font.align_y = 'CENTER'
    font.resolution_u = 3
    letterpress = bpy.data.objects.new(name, font)
    verts, faces = [], []
    for body, x, y, z, size in lines:
        font.body = body
        mesh = letterpress.to_mesh()
        start = len(verts)
        verts.extend(project(x-v.co.x*size, y-v.co.y*size, z) for v in mesh.vertices)
        faces.extend(tuple(start+i for i in p.vertices) for p in mesh.polygons)
        letterpress.to_mesh_clear()
    bpy.data.objects.remove(letterpress)
    bpy.data.curves.remove(font)
    k.mesh(name, verts, faces, ink)


def keyboard(k):
    trim = material('Lower tray', '20242c', .5)
    alloy = material('Switch plate', '545b69', .37, .59)
    dark = material('Socket', '0e121c', .65)
    grey = material('PBT / fog', '626b79', .54)
    charcoal = material('PBT / flint', '3a414e', .54)
    accent = material('PBT / berry', '924d5d', .54)
    ink = material('Double shot', 'e6e9ea', .57)
    led = material('Num lock', 'aad9fd', glow=.7)
    _bank(k, 'Pads', [(x, y, 1.5) for x in (-177, 177) for y in (-58, 58)],
          (32, 13, 3), trim, 1.35)

    def slope(x, y, z):
        return x, y, z-.065*y

    wedge = [(x, y, 2) for x, y in ((-210, -75), (210, -75), (210, 75), (-210, 75))]
    k.mesh('Wedge', wedge + [slope(x, y, 13) for x, y, _ in wedge], walls(4, 2), trim, bevel=2.9)
    for name, w, d, z, mat in (('Plate', 418, 148, 13.7, alloy), ('Well', 412, 129, 14, dark)):
        part = k.box(name, (0, -4 if name == 'Well' else 0, z), (w, d, 2.4), mat, 1.1)
        part.rotation_euler.x = -.065

    # ANSI main block, editing cluster and number pad. Distances are key units.
    keys = []
    for row, text in enumerate((
        'Esc _ F1 F2 F3 F4 _:0.5 F5 F6 F7 F8 _:0.5 F9 F10 F11 F12',
        '` 1 2 3 4 5 6 7 8 9 0 - = Back:2',
        'Tab:1.5 Q W E R T Y U I O P [ ] \\:1.5',
        "Caps:1.75 A S D F G H J K L ; ' Enter:2.25",
        'Shift:2.25 Z X C V B N M , . / Shift:2.75',
        'Ctrl:1.25 Fn:1.25 Alt:1.25 Space:6.25 Alt:1.25 Fn:1.25 Menu:1.25 Ctrl:1.25',
    )):
        col = 0
        for item in text.split():
            label, _, units = item.partition(':')
            width = float(units or 1)
            if label != '_':
                keys.append((row, col, label, width, 1, grey if row and width == 1 else charcoal))
            col += width
    for row, text in enumerate(('Prt Scr Brk', 'Ins Home PgUp', 'Del End PgDn', '', '_ Up', '< Dn >')):
        for col, label in enumerate(text.split()):
            if label != '_':
                keys.append((row, 15.4+col, label, 1, 1, charcoal))
    for row, text in enumerate(('Num / * -', '7 8 9 +', '4 5 6', '1 2 3 Ent', '0 _ .'), 1):
        for col, label in enumerate(text.split()):
            if label != '_':
                keys.append((row, 18.8+col, label, 2 if label == '0' else 1,
                             2 if label in ('+', 'Ent') else 1, grey if label.isdigit() else charcoal))

    # Rounded shoulders, a narrow skirt and a flat printable land on each cap.
    letters = []
    for mat in (grey, charcoal, accent):
        verts, faces = [], []
        for row, col, label, width, height, color in keys:
            if mat != (accent if label in ('Esc', 'Enter') else color):
                continue
            x = 205.2-(col+width/2)*18
            y = (-56 if not row else row*20-52)+(height-1)*10
            start = len(verts)
            for z, inset, r in ((14.5, .65, 1.5), (17, .65, 1.5), (23.6, 1.95, 1.8),
                                (24.2, 2.25, 1.6), (24.5, 2.9, 1.1)):
                a, b = width*9-inset-r, height*10-inset-r-.9
                for corner, (u, v) in enumerate(((a, b), (-a, b), (-a, -b), (a, -b))):
                    for i in range(4):
                        t = (corner+i/3)*pi/2
                        verts.append(slope(x+u+r*cos(t), y+v+r*sin(t), z))
            faces.extend(tuple(start+i for i in face) for face in walls(16, 5))
            if label != 'Space':
                size = 6.4 if len(label) == 1 else 4.25
                letters.append((label, x, y, 24.56, size))
            if label in ('J', 'F') or (label == '5' and col > 18):
                k.box('Locator', slope(x, y+4.6, 24.7), (5, .9, .55), mat, .24)
            if label in ('J', 'F'):
                k.point('key.' + label, slope(x, y, 24.56))
            if label == 'Space':
                k.point('space', slope(x, y, 24.5))
        caps = k.mesh('Caps', verts, faces, mat)
        for p in caps.data.polygons:
            p.use_smooth = len(p.vertices) == 4
    _printing(k, 'Legends', letters, ink, slope)
    for i in range(3):
        k.box('Indicator', slope(-150-17*i, -56, 15.4), (7, 2, 1), dark if i else led, .4)


def mouse(k):
    rubber = material('Grip', '191f28', .61)
    cap = material('ABS / smoke', '424a57', .43)
    trim = material('ABS / shoulder', '525c6b', .44)
    satin = material('Wheel rim', '8a95a3', .38, .57)
    lens = material('Optical sensor', '7f3651', .23)

    # Longitudinal sections through an asymmetric shell. The back rises into
    # the palm; a narrow reveal between the two paddles opens around the wheel.
    def width(y):
        return (31.5+1.8*sin(pi*y/58)+.0008*y*y)*(1-(y/58)**2)**.42

    def top(x, y):
        r = sqrt(max(0, 1-(x/width(y))**2))
        return 12+.04*y + (27+.09*y)*sqrt(1-(y/58)**2)*r

    body = []
    for i in range(65):
        y = 57.9999*sin((i/64-.5)*pi)
        w = .984*width(y)
        body.extend([(-.88*w, y, 2), (-.96*w, y, 3.1), (-w, y, 6)])
        for j in range(33):
            x = -width(y)*cos(pi*j/32)
            body.append((.984*x, y, top(x, y)))
        body.extend([(w, y, 6), (.96*w, y, 3.1), (.88*w, y, 2)])
    k.mesh('Grip', body, walls(39, 65), rubber, smooth=True)

    for side, start, stop in ((0, 2, 57.9999), (-1, -57.9999, .7), (1, -57.9999, .7)):
        verts = []
        for i in range(49):
            y = start+(stop-start)*(.5-.5*cos(pi*i/48))
            w = width(y)
            slot = min(.5*w, .72 + 4.7*sqrt(max(0, 1-((y+26)/14)**2)))
            lower = slot if side == 1 else -w
            upper = -slot if side == -1 else w
            arc = []
            for j in range(33):
                x = lower+(upper-lower)*(.5-.5*cos(pi*j/32))
                arc.append((x, y, top(x, y)))
            verts.extend((x, y, z+1.45) for x, y, z in arc)
            verts.extend((x, y, z-.2) for x, y, z in reversed(arc))
        k.mesh('Paddle' if side else 'Palm rest', verts, walls(66, 49),
               trim if side else cap, smooth=True)

    k.rod('Wheel rim', (-4.4, -26, 29), (4.4, -26, 29), 10.7, satin, n=48, bevel=.4)
    tyre = []
    for x in (-3.6, 3.6):
        for i in range(128):
            angle = tau*i/128
            r = 11.6 if i % 4 in (0, 1) else 11.2
            tyre.append((x, -26+r*cos(angle), 29+r*sin(angle)))
    k.mesh('Wheel tread', tyre, walls(128, 2), rubber, bevel=.15)
    _bank(k, 'Glides', [(x, y, 1.2) for x in (-10, 10) for y in (-38, 38)],
          (15, 11, 2.4), cap, 1.1)
    k.box('Sensor well', (0, -3, 1.9), (14, 21, 1.3), cap, .58)
    k.rod('Lens', (0, -3, 2), (0, -3, 1), 4, lens, bevel=.45)
    k.point('palm', (0, 12, top(0, 12)+1.45))
    k.point('click.L', (14, -27, top(14, -27)+1.45))
    k.point('click.R', (-14, -27, top(-14, -27)+1.45))
    k.point('wheel', (0, -26, 40.6))


def _binding():
    cloth = material('Wine bookcloth', '713546', .68)
    spine = material('Spine linen', '462539', .65)
    paper = material('Laid paper', 'ded1b9', .73)
    cut = material('Cut signatures', 'c7b399', .78)
    return cloth, spine, paper, cut


def volume(k):
    """Lantern Lake, closed; spine at the reader's left."""
    cloth, spine, paper, cut = _binding()
    gold = material('Foil stamp', 'e9bf7c', .37, .54)
    for z in (1.3, 30.9):
        k.box('Board', (-5, 0, z), (152, 220, 2.6), cloth, 1.1)
    for i in range(24):
        k.box('Signature', (-3, 0, 2.6+27*(i+.5)/24), (147+.3*cos(i), 213+.35*sin(i), 1.14),
              cut if i % 3 == 1 else paper, .22)
    arc = [(66, .15), (66, 32.35)]
    arc.extend((75+6*sin(pi*i/24), 16.25+16.1*cos(pi*i/24)) for i in range(25))
    k.mesh('Rounded back', [(x, y, z) for y in (-109.8, 109.8) for x, z in arc],
           walls(len(arc), 2), spine, bevel=.55)
    k.rod('Joint', (64, -109, 32.1), (64, 109, 32.1), .5, spine)
    for i in (0, 3):
        k.wire('Border', [(x, y, 32.25) for x, y in (
            (-70+i, -99+i), (54-i, -99+i), (54-i, 99-i), (-70+i, 99-i))],
               .49 if not i else .19, gold, loop=True)
    _printing(k, 'Title', [('Lantern', -8, -52, 32.32, 26), ('Lake', -8, -28, 32.32, 26),
                           ('E I G H T    T A L E S', -8, 77, 32.32, 6.5)], gold)
    for r in (26, 10):
        k.wire('Crescent', [(-8+r*sin(pi*i/36), 15+26*cos(pi*i/36), 32.3)
                            for i in range(37)], .62, gold)
    for x, y, r in ((-30, 4, 5), (-23, 24, 2.8), (24, -8, 3.3)):
        k.wire('Star', [(x+r, y, 32.3), (x, y+r*1.45, 32.3), (x-r, y, 32.3),
                        (x, y-r*1.45, 32.3)], .47, gold, loop=True)
    for i, r in enumerate((24, 15, 8)):
        k.wire('Water', [(x, 47+4*i, 32.3) for x in (-8-r, -8+r)], .45, gold)
    _printing(k, 'Spine title', [('L A N T E R N     L A K E', 0, 0, 0, 9)], gold,
              lambda x, y, z: (75.15+6*sqrt(1-(y/16.1)**2), -x, 16.25-y))
    k.point('cover', (-73, 67, 32.2))


def _leaf(x, y, z=0):
    # A steep fold at the sewing, then a gentle roll down to the fore-edge.
    u = abs(x)
    return x, y, z+16+14*(1-exp(-u/9))*(1-u/174)**1.65


def _leaves(k, side, paper, cut):
    verts, faces = [], []
    shades = []
    sections = walls(4, 81)
    for layer in range(17):
        # A stack of sewn sections with a finer, loose top leaf.
        start = len(verts)
        t0, t1 = (.985, 1) if layer == 16 else (layer*.0605, (layer+1)*.0605)
        for i in range(81):
            for s, t in ((-1, t0), (1, t0), (1, t1), (-1, t1)):
                u = .35+(154+5*t+.25*cos(layer))*i/80
                x, y = side*u, side*s*(106.4+.14*sin(layer))
                base = 2.59+3.2*exp(-u/16)
                verts.append((x, y, base+t*(_leaf(x, y)[2]-base)))
        faces.extend(tuple(start+j for j in f) for f in sections)
        shades.extend([int(layer < 16 and layer % 3 == 1)]*len(sections))
    block = k.mesh('Leaves', verts, faces, paper)
    block.data.materials.append(cut)
    for i, face in enumerate(block.data.polygons):
        face.material_index = shades[i]
        face.use_smooth = i % len(sections) not in (0, len(sections)-1)
    # Keep each cut edge crisp while allowing the paper to curve across its width.
    for e in block.data.edges:
        e.use_edge_sharp = abs(e.vertices[0]-e.vertices[1]) == 4


def _plate(k, ink, red):
    """Original engraved frontispiece; drape even the long strokes over the paper."""
    def stroke(points, thick=.28, color=ink):
        path = []
        for (x, y), (u, v) in zip(points, points[1:]):
            steps = 1+int(abs(x-u)/3)
            path.extend(_leaf(84+x+(u-x)*i/steps, -10+y+(v-y)*i/steps, .04)
                        for i in range(steps))
        x, y = points[-1]
        path.append(_leaf(84+x, -10+y, .04))
        k.wire('Line plate', path, thick, color, resolution=1)

    for r in (55, 58):
        stroke([(r*cos(tau*i/128), r*sin(tau*i/128)) for i in range(129)],
               .48 if r == 55 else .23, red)
    for r in (15, 6):
        stroke([(6+r*sin(pi*i/32), -27+15*cos(pi*i/32)) for i in range(33)], .52)
    for x, y, r in ((-31, -31, 2), (-17, -21, 3), (32, -26, 2), (-5, -44, 2), (40, -12, 3)):
        stroke([(x, y-r*1.45), (x+r, y), (x, y+r*1.45), (x-r, y), (x, y-r*1.45)], .3, red)
    stroke([(-54, 4), (-37, -11), (-29, -5), (-25, -7), (0, 9), (25, -8),
            (32, -5), (42, -9), (54, -2)], .48)
    stroke([(-42, -6), (-37, -2), (-35, -5), (-32, -3), (-29, -5)])
    stroke([(19, -4), (23, -2), (25, -4), (27, -2), (32, -5)])
    for sign in (-1, 1):
        stroke([(sign*53, 12), (sign*34, 8), (sign*19, 14), (sign*53, 14)], .52)
        trees = ((26, 11), (35, 17), (42, 14), (48, 8)) if sign < 0 else (
            (27, 12), (39, 13), (45, 9))
        for x, h in trees:
            u = sign*x
            stroke([(u, 11-h), (u, 11)], .39)
            for j in range(1, 6):
                v = 10-h+j*h/6
                stroke([(u-j*.89, v+2), (u, v), (u+j*.89, v+2)], .34)
    for i in range(9):
        y = 17+i*4
        r = sqrt(53**2-y*y)
        x = 5*cos(i*2)-4
        stroke([(-r, y), (x-7, y)], .29)
        stroke([(x+9, y), (r, y)], .29)
        stroke([(x-4, y), (x+4, y)], .49, red)


def book(k):
    """The same book opened to the last tale."""
    cloth, spine, paper, cut = _binding()
    ink = material('Letterpress', '302b3a', .74)
    red = material('Rubric', '9d4654', .71)
    k.box('Spine', (0, 0, 1.95), (22, 220, 3.9), spine, 1.4)
    k.box('Headband', (0, 0, 7.5), (13, 214, 9), cut, 2.2)
    for side in (-1, 1):
        k.box('Board', (86*side, 0, 1.3), (158, 220, 2.6), cloth, 1.1)
        _leaves(k, side, paper, cut)
        k.wire('Hairline', [_leaf(side*x, -83) for x in range(27, 145, 2)], .23, red)
    # The head of the ribbon is sewn in; its notched end lies in the gutter.
    ribbon = []
    for i in range(49):
        t = i/48
        for z, span in ((.08, range(8, -1, -1)), (.34, range(9))):
            for j in span:
                x = 1.2+j+11*t+2*sin(4*t)
                y = -106+t*(166+abs(j-4))
                ribbon.append(_leaf(x, y, z))
    k.mesh('Bookmark', ribbon, walls(18, 49), cloth, smooth=True)
    _plate(k, ink, red)
    _printing(k, 'Running heads', [('L A N T E R N    L A K E', 84, -91, .1, 4.8),
                                   ('T A L E    V I I I', -84, -91, .1, 4.8),
                                   ('118', 84, 92, .1, 6), ('119', -84, 92, .1, 6)], red, _leaf)
    _printing(k, 'Chapter', [('A watch by the northern shore', 84, 66, .1, 6.4),
                             ('The second moon', -84, -63, .1, 13.3)], ink, _leaf)
    lines = [
        'At dusk the little keeper went down',
        'to the lake. In one hand she carried',
        'a lantern; in the other, a silver key.',
        '',
        'She set the lantern on a stone.',
        'A second light rose through the reeds,',
        'quiet and round as a pearl.',
        '',
        '"What do you open?" she asked.',
        'The key turned once in her palm.',
        'All the stars went out.',
        '',
        'Only the lake stayed bright. Far below',
        'the water a door was swinging wide.',
    ]
    _printing(k, 'Story', [(line, -31, -39+i*8.45, .1, 6.6)
                           for i, line in enumerate(lines) if line], ink, _leaf, align='LEFT')
    k.point('read', _leaf(0, 0))
    k.point('page.L', _leaf(139, 73))
    k.point('page.R', _leaf(-139, 73))
    k.point('turn', _leaf(-154, -94))
