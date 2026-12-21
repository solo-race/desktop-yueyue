"""Author editable Cycles nodes; store only ordinary node trees and packed images."""
import bpy

from . import weave


def feed(n, socket, value):
    if isinstance(value,bpy.types.NodeSocket):
        n.id_data.links.new(value,n.inputs[socket])
    else:
        n.inputs[socket].default_value = value


def tint(rgb,f):
    return (*(v*f for v in rgb),1)


def blocks(tree):
    """Bind the three repeated node shapes to this material only."""
    def node(kind, label, x, y):
        n = tree.nodes.new('ShaderNode'+kind)
        n.location = x,y
        n.label = label
        return n

    def mix(label,x,y,f,a,b):
        n = node('MixRGB',label,x,y)
        for j,s in enumerate((f,a,b)):
            feed(n,j,s)
        return n.outputs[0]

    def bump(x,y,label,height,depth,strength,normal=None):
        n = node('Bump',label,x,y)
        feed(n,'Height',height)
        feed(n,'Distance',depth)
        feed(n,'Strength',strength)
        if normal is not None:
            feed(n,'Normal',normal)
        return n.outputs[0]

    return node, mix, bump


def damask(maps, name, image, grain, seam_uv):
    """Exchange warp and filling over a five-end ground; optionally press a seam."""
    m = maps.material(name)
    tree = m.node_tree
    node, mix, bump = blocks(tree)
    bs = tree.nodes['Principled BSDF']
    bs.location = 190,380
    out = tree.nodes['Material Output']
    out.location = 1100,590
    card = node('TexImage','Point paper: relief, card and filling',-1190,840)
    card.image = image
    uv = node('UVMap','Fitted pattern, 49 mm',-1430,820)
    uv.uv_map = grain
    feed(card,0,uv.outputs[0])
    sel = node('SeparateColor','Warp / figure / weft',-851,850)
    feed(sel,0,card.outputs[0])
    fibre = node('TexNoise','Uneven tension',-1170,417)
    feed(fibre,'Vector',uv.outputs[0])
    feed(fibre,'Scale',15.7)
    feed(fibre,'Detail',3.)
    normal = bump(-724,384,'Drawn warp',fibre.outputs[0],.00051,.55)
    normal = bump(-448,326,'Five-end satin',sel.outputs[0],.000227,.60,normal)
    if seam_uv:
        row = node('UVMap','Along shaping seams',-1430,1410)
        row.uv_map = seam_uv
        seam = node('TexImage','Pressed seam',-1120,1520)
        seam.image = maps.image(weave.felled)
        seam.extension = 'EXTEND'
        feed(seam,0,row.outputs[0])
        join = node('SeparateColor','Turn and ditch',-850,1430)
        feed(join,0,seam.outputs[0])
        normal = bump(-187,260,'Pressed allowance',join.outputs[0],.00059,.65,normal)
    tangent = node('Tangent','Warp',-467,26)
    tangent.direction_type = 'UV_MAP'
    tangent.uv_map = grain
    weft = node('BsdfPrincipled','Weft floats',215,1250)
    bs.label = 'Matte warp'
    m.diffuse_color = (.019,.014,.020,1)
    for shader in (bs,weft):
        feed(shader,'Normal',normal)
        feed(shader,'Tangent',tangent.outputs[0])
        feed(shader,'Sheen Roughness',.65)
        feed(shader,'Sheen Tint',(.41,.36,.39,1))
    dye = mix('Dark lilac',-156,488,fibre.outputs[0],(.011,.007,.013,1),(.024,.016,.023,1))
    feed(bs,'Base Color',dye)
    feed(bs,'Anisotropic',.54)
    feed(bs,'Sheen Weight',.061)
    feed(bs,'Specular IOR Level',.091)
    feed(bs,'Roughness',.672)
    feed(weft,'Base Color',mix('Picks',-362,1110,sel.outputs[2],(.008,.006,.009,1),(.018,.011,.019,1)))
    feed(weft,'Anisotropic',.895)
    feed(weft,'Anisotropic Rotation',.25)
    feed(weft,'Sheen Weight',.027)
    feed(weft,'Roughness',.467)
    feed(weft,'Specular IOR Level',mix('Broken highlights',-131,965,sel.outputs[2],(.089,)*4,(.403,)*4))
    if seam_uv:
        for shader in (bs,weft):
            pin = shader.inputs['Base Color']
            shade = mix('Crease',-28,1430,join.outputs[1],pin.links[0].from_socket,(.002,.001,.002,1))
            feed(shader,'Base Color',shade)
    satin = node('MixShader','Reverse over petals',715,765)
    feed(satin,0,sel.outputs[1])
    feed(satin,1,bs.outputs[0])
    feed(satin,2,weft.outputs[0])
    feed(out,0,satin.outputs[0])
    return m


GROUNDS = {
    'twill': weave.suiting, 'woven': weave.loom, 'velvet': weave.velvet_face,
    'satin': weave.duchesse, 'duchesse': weave.duchesse,
    'crepe': weave.crepon, 'georgette': weave.crepon,
}


def cloth(maps, name, *, ground, rgb, rough, spec, fuzz, uv, gather, finish,
          aniso=0, air=0, trim=None, box=False):
    """A ground, an optional trim, then cut-specific shaping and light response."""
    m = maps.material(name)
    m.diffuse_color = (*rgb,1)
    tree = m.node_tree
    node, mix, bump = blocks(tree)
    bs = tree.nodes['Principled BSDF']
    bs.location = 520,480
    tree.nodes['Material Output'].location = 860,480
    coord = node('TexCoord','Cloth coordinates',-1580,140)
    obj = coord.outputs['Object']
    cord = ground in ('cord', 'soutache')
    if cord:
        # Live curves have their own normalized UVMap. Repeat along the full spline,
        # and wrap by a whole number of cycles around the bevel.
        size = node('Attribute','Measured curve repeat',-1900,-205)
        size.attribute_type = 'OBJECT'
        size.attribute_name = maps.label + '_repeat'
        scale = node('VectorMath','Cord pitch',-1350,116)
        scale.operation = 'MULTIPLY'
        feed(scale,0,coord.outputs['UV'])
        feed(scale,1,size.outputs['Vector'])
        vec = scale.outputs[0]
    elif box:
        scale = node('VectorMath','40 mm repeat',-1370,200)
        scale.operation = 'SCALE'
        feed(scale,0,obj)
        feed(scale,'Scale',25.)
        vec = scale.outputs[0]
    elif uv is None:
        vec = coord.outputs['UV']
    else:
        cut = node('UVMap','Cut grain',-1410,160)
        cut.uv_map = uv
        vec = cut.outputs[0]
    yarn = node('TexImage','Woven crossings',-1130,80)
    sheer = ground in ('georgette', 'crepe')
    smooth = cord or ground in ('satin', 'duchesse')
    velvet = ground == 'velvet'
    if cord:
        yarn.image = maps.image(weave.bias, ground == 'soutache')
    else:
        yarn.image = maps.image(GROUNDS[ground])
    if box:
        yarn.projection = 'BOX'
        yarn.projection_blend = .3
    feed(yarn,0,vec)
    channels = node('SeparateColor','Relief / dye / rib',-810,60)
    feed(channels,0,yarn.outputs[0])
    fleck = node('TexNoise','Uneven dye and tension',-1100,520)
    feed(fleck,'Vector',obj)
    feed(fleck,'Scale',410. if sheer else 318. if smooth else 165.)
    feed(fleck,'Detail',3.)
    if ground == 'twill':
        col = mix('Soft filament',-604,786,channels.outputs[1],tint(rgb,1.15),tint(rgb,.58))
    elif trim != 'picot':
        variation = .31 if smooth else .61
        dye = mix('Dye lot',-790,530,fleck.outputs[0],tint(rgb,1-variation),tint(rgb,1+variation))
        col = mix('Thread variation',-540,530,channels.outputs[1],dye,tint(rgb,.40))
    normal = bump(-520,-130,'Crepe',fleck.outputs[0],.00019 if velvet else .00036 if smooth else .00065 if sheer else .00115,.48)
    crown = channels.outputs[2 if aniso and ground != 'twill' else 0]
    relief = .000136 if smooth else .000115 if aniso else .00019
    if ground == 'twill':
        relief = .000238
    elif velvet:
        relief = .000111
    normal = bump(-265,-160,'Yarn crowns',crown,relief,.54,normal)
    if trim in ('band', 'plush', 'lace'):
        uvnode = node('UVMap','Cut along border',-1250,1040)
        uvnode.uv_map = 'Selvedge'
        card = node('TexImage','Sprig repeat',-980,1040)
        card.image = maps.image({'band': weave.garland, 'plush': weave.plush_edge, 'lace': weave.tulle}[trim])
        feed(card,0,uvnode.outputs[0])
        sep = node('SeparateColor','Satin / net / lace',-620,1060)
        feed(sep,0,card.outputs[0])
        if trim=='band':
            embroidery = sep.outputs[1]
            col = mix('Darkened ribbed twill',-376,817,channels.outputs[2],col,tint(rgb,.45))
            col = mix('Dusty violet floss',-138,752,embroidery,col,(.112,.066,.083,1))
            specular = mix('Flashed floats',45,1020,sep.outputs[0],(.105,)*4,(.362,)*4)
            feed(bs,'Specular IOR Level',specular)
            feed(bs,'Anisotropic Rotation',sep.outputs[2])
            normal = bump(32,-180,'Floss',sep.outputs[0],.00106,.72,normal)
        elif trim=='plush':
            col = mix('Woven edge',-340,858,sep.outputs[2],col,tint(rgb,.2))
            col = mix('Margin',-154,765,sep.outputs[1],col,tint(rgb,3.21))
            normal = bump(-58,-310,'Edge',sep.outputs[0],.00128,.73,normal)
        else:
            col = mix('Embroidery',-290,820,sep.outputs[0],col,tint(rgb,2.34))
            normal = bump(32,-180,'Couching',sep.outputs[2],.00049,.71,normal)
            feed(bs,'Alpha',mix('Net openness',40,920,sep.outputs[1],(.08,)*4,(1,)*4))
    if gather:
        guide = node('UVMap','Tension: both gathered ends',-1260,1040)
        guide.uv_map = gather
        card = node('TexImage','Basting line tension',-990,1030)
        card.image = maps.image(weave.gathering)
        feed(card,0,guide.outputs[0])
        pull = node('SeparateColor','Tension and compression',-653,955)
        feed(pull,0,card.outputs[0])
        normal = bump(32,-180,'Drawn to binding',pull.outputs[0],.0049,.685,normal)
    if ground == 'georgette':
        col = mix('Soft crepe',-278,685,channels.outputs[1],tint(rgb,1.29),col)
        feed(bs,'Sheen Weight',mix('Twist bloom',50,784,channels.outputs[1],(.051,)*4,(.162,)*4))
    if trim in ('bobbin', 'fold'):
        guide = node('UVMap','Along hem',-1270,1090)
        guide.uv_map = 'Hem'
        card = node('TexImage','Lace and fold',-993,1090)
        card.image = maps.image(weave.valenciennes) if trim == 'bobbin' else maps.image(weave.turn_under)
        feed(card,0,guide.outputs[0])
        sep = node('SeparateColor','Stitches',-665,1090)
        feed(sep,0,card.outputs[0])
        if trim == 'bobbin':
            col = mix('Spun gimp',-292,837,sep.outputs[0],col,tint(rgb,1.94))
            feed(bs,'Alpha',sep.outputs[1])
            normal = bump(30,-180,'Gimp',sep.outputs[2],.00047,.68,normal)
        else:
            shade = mix('Needle eye',-458,948,sep.outputs[2],col,tint(rgb,.07))
            col = mix('Top thread',-229,809,sep.outputs[1],shade,tint(rgb,2.09))
            normal = bump(30,-180,'Tension',sep.outputs[0],.0014,.7,normal)
    if trim == 'tucks':
        guide = node('UVMap','Follow pressed seam',-1230,1110)
        guide.uv_map = 'Tucks'
        card = node('TexImage','Crossed thread',-990,1110)
        card.image = maps.image(weave.drawnwork)
        feed(card,0,guide.outputs[0])
        sep = node('SeparateColor','Cord and shadow',-670,1050)
        feed(sep,0,card.outputs[0])
        col = mix('Ladder',-305,770,sep.outputs[1],col,tint(rgb,.24))
        col = mix('Sewn cords',30,750,sep.outputs[2],col,tint(rgb,1.215))
        normal = bump(30,-180,'Twisted thread',sep.outputs[0],.00117,.67,normal)
    if trim == 'picot':
        uvnode = node('UVMap','Cut-edge width',-1210,1050)
        uvnode.uv_map = 'Braid'
        card = node('TexImage','Herringbone',-980,1040)
        card.image = maps.image(weave.picot)
        feed(card,0,uvnode.outputs[0])
        sep = node('SeparateColor','Gimp and thread',-636,940)
        feed(sep,0,card.outputs[0])
        col = mix('Thread bed',-430,967,sep.outputs[2],tint(rgb,.176),tint(rgb,.032))
        col = mix('Gimp over tape',-235,794,sep.outputs[1],col,tint(rgb,1.13))
        normal = bump(32,-180,'Thread lift',sep.outputs[0],.000525,.74,normal)
    if velvet:
        # Let the cut tips lean along the roll rather than lighting all sides equally.
        lay = node('Tangent','Direction of pile',-615,-535)
        lay.direction_type = 'UV_MAP'
        lay.uv_map = uv or 'Warp'
        bend = node('VectorMath','Cut at a slant',-360,-559)
        bend.operation = 'SCALE'
        feed(bend,0,lay.outputs[0])
        feed(bend,'Scale',mix('Brushed nap',-595,-832,channels.outputs[2],(.028,)*4,(.17,)*4))
        tilt = node('VectorMath','Stroke',-113,-578)
        tilt.operation = 'ADD'
        feed(tilt,0,normal)
        feed(tilt,1,bend.outputs[0])
        upright = node('VectorMath','Pile normal',135,-615)
        upright.operation = 'NORMALIZE'
        feed(upright,0,tilt.outputs[0])
        normal = upright.outputs[0]
        guard = node('Math','Catching light',-551,1033)
        guard.operation = 'POWER'
        feed(guard,0,channels.outputs[2])
        feed(guard,1,9.)
        col = mix('Stray tips',-300,1020,guard.outputs[0],col,tint(rgb,3.53))
        feed(bs,'Sheen Weight',mix('Fine tips',37,1440,channels.outputs[2],(.021,)*4,(.593,)*4))
        feed(bs,'Specular IOR Level',mix('Polished hairs',34,1164,channels.outputs[2],(.002,)*4,(.078,)*4))
    if trim == 'stitch':
        guide = node('UVMap','On the binding',-1240,1040)
        guide.uv_map = 'Seam'
        card = node('TexImage','Silk twist',-970,1040)
        card.image = maps.image(weave.lockstitch)
        feed(card,0,guide.outputs[0])
        sep = node('SeparateColor','Thread and needle',-680,1060)
        feed(sep,0,card.outputs[0])
        shade = mix('Smoked trim',-440,1020,sep.outputs[2],tint(rgb,.15),tint(rgb,.013))
        col = mix('Backstitch',-260,810,sep.outputs[1],shade,col)
        normal = bump(32,-180,'Stitch lift',sep.outputs[0],.00056,.67,normal)
    if finish:
        col, normal = finish(maps, bs, rgb, col, normal)
    if ground == 'twill':
        feed(bs,'Sheen Weight',mix('Brushed fold',84,963,channels.outputs[2],(.033,)*4,(.079,)*4))
        feed(bs,'Diffuse Roughness',.67)
        feed(bs,'Specular IOR Level',mix('Fine wale',96,752,channels.outputs[2],(.014,)*4,(.073,)*4))
    if ground == 'duchesse':
        tufts = node('TexImage','Bundle direction',-1130,-1460)
        tufts.image = maps.image(weave.filament)
        feed(tufts,0,vec)
        phase = node('SeparateColor','Reeled lengths',-758,-1455)
        feed(phase,0,tufts.outputs[0])
        normal = bump(381,-629,'Silk floats',phase.outputs[0],.000098,.52,normal)
        col = mix('Filaments',278,1134,phase.outputs[2],col,tint(rgb,.43))
        feed(bs,'Sheen Weight',mix('Floating tips',-131,-1330,phase.outputs[2],(.025,)*4,(.173,)*4))
    feed(bs,'Base Color',col)
    feed(bs,'Normal',normal)
    feed(bs,'Roughness',mix('Broken lustre',60,280,fleck.outputs[0],(rough-.09,)*3+(1,),(rough+.09,)*3+(1,)))
    feed(bs,'Specular IOR Level',spec)
    if ground == 'duchesse':
        feed(bs,'Specular IOR Level',mix('Lustrous filaments',8,-980,phase.outputs[1],(.048,)*4,(.417,)*4))
    elif smooth:
        sheen = mix('Woven reflection',115,775,channels.outputs[1],(.021,)*4,(spec*1.78,)*4)
        feed(bs,'Specular IOR Level',sheen)
    feed(bs,'Sheen Weight',fuzz)
    feed(bs,'Sheen Tint',(.522,.272,.466,1) if velvet else (.52,.28,.39,1) if smooth else (.37,.34,.42,1))
    feed(bs,'Sheen Roughness',.62 if velvet else .68)
    feed(bs,'Anisotropic',aniso)
    if aniso:
        t = node('Tangent','Along grain',-180,-540)
        t.direction_type = 'UV_MAP'
        t.uv_map = 'UVMap' if cord else uv or 'Warp'
        feed(bs,'Tangent',t.outputs[0])
        if cord:
            feed(bs,'Anisotropic Rotation',.158 if ground == 'cord' else .103)
            normal = bump(53,-168,'Wound silk',channels.outputs[0],.000174,.62,normal)
            feed(bs,'Normal',normal)
    if air:
        weight = node('LayerWeight','Oblique density',-690,1220)
        feed(weight,'Blend',.58)
        spread = .39 if ground == 'georgette' else .27
        openness = mix('Shot density',-470,1180,channels.outputs[1],
                       (1-(1+spread)*air,)*4,(1-(1-spread)*air,)*4)
        if gather:
            openness = mix('Closer at the ends',-305,1360,pull.outputs[1],(1-air*.39,)*4,openness)
        feed(bs,'Alpha',mix('Gathered translucency',-150,1180,weight.outputs[1],openness,(1-.19*air,)*4))
        trans = node('BsdfTranslucent','Light through yarn',500,-500)
        feed(trans,'Color',col)
        feed(trans,'Normal',normal)
        mix_bs = node('MixShader','Diffuse transmission',940,420)
        feed(mix_bs,0,.245 if ground == 'georgette' else .08)
        feed(mix_bs,1,bs.outputs[0])
        feed(mix_bs,2,trans.outputs[0])
        out = tree.nodes['Material Output']
        out.location = 1170,420
        feed(out,0,mix_bs.outputs[0])
    return m


def jewel(maps, name, key, *, rgb, rough, metal, coat, iridescence):
    m = maps.material(name)
    m.diffuse_color = (*rgb,1)
    tree = m.node_tree
    node, mix, bump = blocks(tree)
    p = m.node_tree.nodes['Principled BSDF']
    feed(p,'Base Color',(*rgb,1))
    feed(p,'Metallic',metal)
    feed(p,'Roughness',rough)
    feed(p,'Coat Weight',coat)
    feed(p,'Coat Roughness',.19)
    feed(p,'Thin Film Thickness',iridescence)
    if key in ('foil','beaded_silver'):
        is_foil = key=='foil'
        coord = node('UVMap','Clasp',-1180,360)
        coord.uv_map = 'Foil' if is_foil else 'Chase'
        cut = node('TexImage','Foil' if is_foil else 'Milgrain',-985,425)
        cut.image = maps.image(weave.oxblood) if is_foil else maps.image(weave.milgrain)
        feed(cut,0,coord.outputs[0])
        split = node('SeparateColor','Relief',-715,435)
        feed(split,0,cut.outputs[0])
        a,b,c = split.outputs[:]
        if is_foil:
            feed(p,'Base Color',mix('Deep red',-451,483,a,tint(rgb,.046),tint(rgb,1.76)))
            feed(p,'Normal',bump(-446,162,'Crimp',b,.00017,.64))
        else:
            feed(p,'Base Color',mix('Oxide',-483,533,b,tint(rgb,1),tint(rgb,.029)))
            feed(p,'Roughness',mix('Recess',-474,296,b,tint((1,1,1),rough),tint((1,1,1),.62)))
            n = bump(-694,39,'Brush',c,.000007,.18)
            feed(p,'Normal',bump(-434,37,'Beading',a,.00052,.89,n))
    elif key == 'pearl':
        coords = node('TexCoord','Pearl',-1460,36)
        wc = node('TexNoise','Cotton core',-1207,245)
        feed(wc,0,coords.outputs['Object'])
        feed(wc,'Scale',792)
        feed(wc,'Detail',2.5)
        feed(wc,'Roughness',.56)
        micro = node('TexNoise','Lacquer',-1207,-266)
        feed(micro,0,coords.outputs['Object'])
        feed(micro,'Scale',3290)
        feed(micro,'Detail',1.72)
        n = bump(-810,48,'Soft pits',wc.outputs[0],.000074,.523)
        grain = bump(-532,48,'Impasto',micro.outputs[0],.00012,.81,n)
        feed(p,'Normal',grain)
        feed(p,'Coat Normal',grain)
        feed(p,'Subsurface Weight',.178)
        feed(p,'Subsurface Scale',.0009)
        feed(p,'Subsurface Radius',(.92,.71,.68))
        feed(p,'Coat Roughness',.14)
        feed(p,'Thin Film IOR',1.375)
        orient = node('LayerWeight','Orient',-802,440)
        base = mix('Blush',-820,686,wc.outputs[0],tint(rgb,.72),(.751,.672,.633,1))
        feed(p,'Base Color',mix('Lilac rim',-508,620,orient.outputs[1],base,(.51,.447,.493,1)))
    elif key == 'cabochon':
        feed(p,'IOR',1.69)
        feed(p,'Coat Roughness',.058)
        feed(p,'Transmission Weight',.976)
    return m


def open_reverse(maps):
    void = maps.material('Open reverse')
    tree = void.node_tree
    node, _, _ = blocks(tree)
    tree.nodes.remove(tree.nodes['Principled BSDF'])
    feed(tree.nodes['Material Output'],0,node('BsdfTransparent','One ply of tulle',-100,310).outputs[0])
    return void


def arrange(m):
    """Keep the hand-laid colour, texture and relief lanes readable in the Shader Editor."""
    graph = m.node_tree
    # Blender computes dimensions only on screen. Leave space for socket labels and controls.
    heights = {'BSDF_PRINCIPLED':715, 'TEX_IMAGE':380, 'TEX_NOISE':423,
               'TEX_COORD':282, 'UVMAP':146, 'TANGENT':157, 'VECT_MATH':305}
    placed = set()

    def flow(n):
        if n in placed:
            return
        n.select = False
        n.width = max(n.width, min(275, 46+len(n.label)*7.7), 180)
        if n.type == 'BSDF_PRINCIPLED' and not n.label:
            n.label = m.name.rsplit(' / ', 1)[-1]
        if n.type in {'BUMP','TEX_IMAGE'}:
            n.use_custom_color = True
            n.color = (.17,.235,.253) if n.type == 'BUMP' else (.316,.177,.231)
        for pin in n.inputs:
            for link in pin.links:
                source = link.from_node
                flow(source)
                n.location.x = max(n.location.x, source.location.x+source.width+72)
        placed.add(n)

    flow(graph.nodes['Material Output'])
    if len(placed) != len(graph.nodes):
        raise ValueError('Unwired shader block: '+m.name)
    above = []
    for n in sorted(graph.nodes, key=lambda n: -n.location.y):
        for upper in above:
            if n.location.x < upper.location.x+upper.width+36 and upper.location.x < n.location.x+n.width+36:
                n.location.y = min(n.location.y, upper.location.y-heights.get(upper.type,255)-48)
        above.append(n)
    graph.nodes.active = graph.nodes.get('Principled BSDF') or graph.nodes['Material Output']
