"""Contact hosiery: fine loops, oblique density, and a single opaque shaded surface."""
from math import tau

import numpy as np

from materials.recipe.shaders import arrange, blocks, feed
from .form import ease


# Artistic optical depth. The labels are comparisons, not a denier conversion.
DEPTH = {'air': 1.32, 'smoke': 2.51, 'veil': 3.04, 'ink': 4.97}
DEFAULT_GRADE = 'veil'


def warp(mesh, uv, wrap=0):
    """Write per-corner repeat counts, moving seam-crossing faces to the same tile."""
    layer = mesh.uv_layers.new(name='Warp')
    idx = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get('vertex_index', idx)
    loops = uv[idx]
    if wrap:
        first = np.empty(len(mesh.polygons), np.int32)
        mesh.polygons.foreach_get('loop_start', first)
        n = np.diff(np.r_[first, len(idx)])
        phase = loops[:, 1] - np.repeat(loops[first, 1], n)
        loops[:, 1] -= wrap*np.rint(phase/wrap)
    layer.uv.foreach_set('vector', np.asarray(loops, dtype='f').ravel())


def tape(mesh, rows, ring=False):
    """Cut the little bows along the grain of Nocturne's 40 mm satin."""
    grid = np.asarray(rows)
    def length(p, axis):
        dist = np.linalg.norm(np.diff(p, axis=axis), axis=-1)
        return np.r_[0, np.cumsum(dist.mean(axis=1-axis))]
    a = length(grid, 0)/40
    b = length(grid, 1)/40
    if ring:
        b /= b[-1] * len(b)/(len(b)-1)
    warp(mesh, np.stack(np.meshgrid(a,b,indexing='ij'), -1).reshape(-1,2), int(ring))


def leg_chart(mesh, p, side):
    """Continue the wales from the knee over the ankle and onto the instep."""
    x, y, z = p.T
    s = z+.78*(y-24)*ease(210, 100, z)
    cuts = np.arange(-85, 641, 10)
    bounds = []
    for a in cuts:
        q = p[np.abs(s-a) < 9, :2]
        bounds.append([*q.min(0), *q.max(0)])
    lo_x, lo_y, hi_x, hi_y = np.array(bounds).T

    def smooth(values):
        curve = np.convolve(np.pad(values,2,mode='edge'), [.08,.23,.38,.23,.08], 'valid')
        return np.interp(s, cuts, curve)

    cx = smooth((lo_x+hi_x)*.5)
    cy = smooth((lo_y+hi_y)*.5)
    theta = np.arctan2(side*(x-cx), (cy-y)*(1+.26*ease(210, 100, z)))
    warp(mesh, np.column_stack([s/16, theta*16/tau]), 16)

    # Girth opens the knit. Slightly ease it over the patella, not behind the knee.
    girth = smooth(hi_x-lo_x)
    fullness = ease(52, 100, girth)
    knee = np.exp(-((z-451)/45)**2)
    amount = 1.185-.224*fullness-.135*knee*np.cos(theta)+.053*ease(125,76,z)
    amount += .16*ease(461,487,z)
    attr = mesh.attributes.new('Knit density', 'FLOAT', 'POINT')
    attr.data.foreach_set('value', amount.astype('f'))


def loops():
    """A small periodic stockinette tile: rounded V legs, returning crown, uneven pickup."""
    y,x = (np.indices((768,768))+.5)/768
    rng = np.random.default_rng(3127)
    a = 51*x+.034*np.sin(tau*(3*x+y*4))
    b = 42*y+.024*np.cos(tau*(6*x-3*y))
    # The two arms open into the next course. A shallow trough between columns
    # and a slightly raised head make a knitted loop rather than a woven check.
    u = a % 1
    v = abs(b % 1-.5)
    stem = np.exp(-((v-(.095+.24*u))/.106)**2)
    bend = np.exp(-((u-.8)/.18)**2 - ((v-.32)/.143)**2)
    thread = np.maximum(stem,.87*bend)
    wale = rng.normal(0,.035,42)[np.floor(b).astype(int)%42]
    dye = thread*.63+.18+wale+.035*rng.normal(size=x.shape)
    return 'Micro jersey', np.dstack([thread*.51+.2+.21*bend, dye, bend+.27*stem])


def edge(skin):
    """Tint only the fitting copy, returning to the original skin when relaxed."""
    m = skin.copy()
    m.name = 'Lune / Under the hem'
    tree = m.node_tree
    p = tree.nodes['Principled BSDF']
    node, mix, _ = blocks(tree)
    pressure = node('Value','Elastic',-956,500).outputs[0]
    zone = node('Attribute','Soft return',-956,240)
    zone.attribute_name = 'Edge return'
    amount = node('Math','At the fold',-674,345)
    amount.operation = 'MULTIPLY'
    feed(amount,0,pressure)
    feed(amount,1,zone.outputs['Fac'])
    col = mix('Warmth',-403,307,amount.outputs[0],p.inputs['Base Color'].default_value,
              (.74,.188,.248,1))
    feed(p,'Base Color',col)
    arrange(m)
    return m, pressure


def silk(lib, skin):
    m = lib.material('Smoked silk')
    m.diffuse_color = (.056,.041,.05,1)
    tree = m.node_tree
    p = tree.nodes['Principled BSDF']
    node, mix, bump = blocks(tree)

    def op(kind, label, x, y, a, b):
        n = node('Math',label,x,y)
        n.operation = kind
        feed(n,0,a)
        feed(n,1,b)
        return n.outputs[0]

    uv = node('UVMap','Wales to instep',-1960,240)
    uv.uv_map = 'Warp'
    image = node('TexImage','Knit | 16 mm',-1680,240)
    image.image = lib.image(loops)
    feed(image,0,uv.outputs[0])
    knit = node('SeparateColor','Loops / yarn / heads',-1380,240)
    feed(knit,0,image.outputs[0])
    normal = bump(-940,-280,'Knitted loops',knit.outputs[0],.000058,.47)
    tangent = node('Tangent','Along the leg',-940,-620)
    tangent.direction_type = 'UV_MAP'
    tangent.uv_map = 'Warp'

    # Replace the georgette sleeve's open-air transmission with the fitted skin.
    # All depth terms are scene-linear; nothing sees the background through a leg.
    depth = node('Value','Optical depth',-2030,1610)
    depth.name = 'Optical depth'
    depth.outputs[0].default_value = DEPTH[DEFAULT_GRADE]
    pull = node('Attribute','Ease over muscle',-2030,1320)
    pull.attribute_name = 'Knit density'
    d = op('MULTIPLY','Local coverage',-1720,1500,depth.outputs[0],pull.outputs['Fac'])
    path = node('LayerWeight','Oblique path',-2030,870)
    feed(path,'Blend',.5)
    slant = op('MULTIPLY','Grazing falloff',-1720,870,path.outputs['Facing'],.54)
    slant = op('SUBTRACT','Open area',-1430,870,1.,slant)
    d = op('DIVIDE','View density',-1100,1350,d,slant)
    grain = mix('Filament opacity',-1070,510,knit.outputs[1],(.86,)*4,(1.17,)*4)
    d = op('MULTIPLY','Overlapping yarn',-780,1150,d,grain)
    show = op('POWER','Skin contribution',-472,1100,np.exp(-1),d)
    under = skin.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value
    col = mix('Black over warm skin',-150,950,show,(.009,.0065,.011,1),
              (under[0]*.828,under[1]*.794,under[2]*.841,1))

    feed(p,'Base Color',col)
    feed(p,'Tangent',tangent.outputs[0])
    feed(p,'Anisotropic',.62)
    feed(p,'Normal',normal)
    feed(p,'Specular IOR Level',mix('Broken glint',-470,245,knit.outputs[2],(.123,)*4,(.273,)*4))
    feed(p,'Roughness',.515)
    feed(p,'Sheen Weight',.049)
    feed(p,'Sheen Roughness',.642)
    feed(p,'Sheen Tint',(.408,.333,.428,1))
    arrange(m)
    return m


def fabrics(lib, skin):
    # Less nap than the wide dress bow. Keep the same packed satin and filament maps.
    knot = lib.fabric('duchesse', name='Knot', rgb=(.022,.012,.02))
    nodes = knot.node_tree.nodes
    for n in nodes:
        if n.type == 'BUMP':
            n.inputs['Strength'].default_value *= .18
    bs = nodes['Principled BSDF']
    feed(bs,'Anisotropic',.77)
    feed(bs,'Anisotropic Rotation',.25)
    for attr, low, high in [('Roughness', .34, .56), ('Specular IOR Level', .23, .57)]:
        varied = bs.inputs[attr].links[0].from_node
        feed(varied, 1, (low,)*4)
        feed(varied, 2, (high,)*4)
    return {'hose': silk(lib, skin),
            'welt': lib.fabric('faille', name='Elastic', rgb=(.009,.006,.011)),
            'ribbon': knot}
