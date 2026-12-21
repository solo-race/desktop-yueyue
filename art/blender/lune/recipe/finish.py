"""Polish over dyed leather. Hardware alone is metallic."""
import numpy as np

from materials.recipe.shaders import arrange, blocks, feed


def ground(lib, name, rgb, rough, spec):
    m = lib.material(name)
    m.diffuse_color = (*rgb,1)
    p = m.node_tree.nodes['Principled BSDF']
    feed(p,'Base Color',m.diffuse_color)
    feed(p,'Roughness',rough)
    feed(p,'Specular IOR Level',spec)
    return m


def bend():
    """Shallow breaks at the flex line; stop well short of the firm toe cap."""
    y,x = np.indices((512,2560),dtype='f')+.5
    down, arc = y/512*106-2, x/2560*520-260
    height = .5-.098*np.exp(-((down-3.7)/.87)**2)
    # Distance below the binding, position, reach, width, slope, weight, curvature.
    for side in (1,-1):
        for h,c,span,w,slope,strength,bow in [
            (13.6,61,28,2.52,.24,.38,.002), (18.3,55,24,2.04,.108,.21,.005),
            (23.9,60,21,3.03,.053,.20,.004), (8.9,46,24,2.1,.033,.21,.0039),
            (16,130,22,2.3,-.35,.19,.005), (11,136,16,1.87,-.25,.27,.0066),
        ]:
            u = side*arc-c
            line = h+u*slope+bow*u*u+.84*np.sin(.125*side*arc+side*.5)
            z = (down-line)/w
            roll = .61*np.exp(-((z-1.2)/1.3)**2)-np.exp(-(z/.66)**2)
            height += strength*np.exp(-(u/span)**2)*roll
    return 'Leather tension', np.dstack([height]*3)


def polish(lib, name, flex=False):
    m = ground(lib, name, (.0049,.00335,.0053), .445, .136)
    tree = m.node_tree
    p = tree.nodes['Principled BSDF']
    node,mix,bump = blocks(tree)
    pos = node('TexCoord','Grain in metres',-1670,450).outputs['Object']

    def relief(label, x, y, scale, detail):
        n = node('TexNoise',label,x,y)
        feed(n,'Vector',pos)
        feed(n,'Scale',scale)
        feed(n,'Detail',detail)
        return n.outputs[0]

    surface = relief('Drawn on the last',-1310,450,153.,1.27)
    pores = relief('Calf grain',-1310,-49,1330.,2.13)
    # Broad, imperfect reflections on the finish, finer pores only in the substrate.
    roll = bump(-740,62,'Film ripple',surface,.000484,.29)
    if flex:
        uv = node('UVMap','Along the opening',-1670,960)
        uv.uv_map = 'Break'
        card = node('TexImage','Cut and folded',-1310,960)
        card.image = lib.image(bend)
        card.extension = 'EXTEND'
        feed(card,0,uv.outputs[0])
        roll = bump(-523,302,'Break at the ball',card.outputs[0],.000335,.75,roll)
    under = bump(-390,-222,'Grain under lacquer',pores,.000073,.48,roll)
    feed(p,'Normal',under)
    feed(p,'Coat Normal',roll)
    feed(p,'Coat Roughness',mix('Buffing',-610,634,surface,(.076,)*4,(.156,)*4))
    feed(p,'Coat Weight',.525)
    feed(p,'Coat IOR',1.465)
    feed(p,'Coat Tint',(.99,.955,.984,1))
    return m


def leather(lib):
    m = {'upper':polish(lib,'Piano black',flex=True),
         'strap':polish(lib,'Bar'),
         'lining':ground(lib,'Lining',(.022,.010,.016),.66,.10),
         'sole':ground(lib,'Tread',(.009,.0065,.009),.59,.146),
         'welt_edge':ground(lib,'Burnished edge',(.006,.004,.005),.378,.20),
         'binding':ground(lib,'Rolled leather',(.012,.006,.009),.369,.26),
         'heel':ground(lib,'Covered block',(.008,.005,.0085),.295,.31),
         'thread':ground(lib,'Waxed stitch',(.027,.015,.021),.555,.12)}
    for material in m.values():
        arrange(material)
    m['buckle'] = lib.notion('silver', name='Buckle')
    silver = m['buckle']
    silver.diffuse_color = (.435,.399,.393,1)
    feed(silver.node_tree.nodes['Principled BSDF'],'Base Color',silver.diffuse_color)
    return m
