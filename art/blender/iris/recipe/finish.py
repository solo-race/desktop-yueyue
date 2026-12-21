"""Nocturne-only sewing layers. Each returns a colour and normal to the shared loom."""
from materials.recipe import weave
from materials.recipe.shaders import blocks, feed, tint

from . import pressing


def waist(maps, bs, rgb, col, normal):
    node, mix, bump = blocks(bs.id_data)
    guide = node('UVMap','Three pleats to each panel',-1220,1040)
    guide.uv_map = 'Ease'
    card = node('TexImage','Light press at waist',-990,1040)
    card.image = maps.image(pressing.under_waist)
    feed(card,0,guide.outputs[0])
    sep = node('SeparateColor','Release / facet / seam',-670,1010)
    feed(sep,0,card.outputs[0])
    normal = bump(35,-190,'Pinch and release',sep.outputs[0],.018,.87,normal)
    col = mix('Pressed twill',-370,886,sep.outputs[1],tint(rgb,.58),col)
    col = mix('Inset seam',-128,740,sep.outputs[2],col,tint(rgb,.46))
    return col, normal


def placket(maps, bs, rgb, col, normal):
    node, mix, bump = blocks(bs.id_data)
    guide = node('UVMap','Button centres',-1250,1590)
    guide.uv_map = 'Closure'
    card = node('TexImage','Overcasting',-960,1560)
    card.image = maps.image(pressing.keyhole)
    card.extension = 'EXTEND'
    feed(card,0,guide.outputs[0])
    sep = node('SeparateColor','Draw, slit and thread',-638,1460)
    feed(sep,0,card.outputs[0])
    col = mix('Buttonhole',-408,1330,sep.outputs[1],col,tint(rgb,.047))
    col = mix('Bar tacks',-135,1240,sep.outputs[2],col,tint(rgb,1.86))
    normal = bump(249,-317,'Shank pull',sep.outputs[0],.00128,.73,normal)
    return col, normal


def pleat(maps, bs, rgb, col, normal, *, braid=False):
    node, mix, bump = blocks(bs.id_data)
    guide = node('UVMap','Across the cut',-1330,1040)
    guide.uv_map = 'Baste'
    card = node('TexImage','Back seam and facing',-1050,1040)
    card.image = maps.image(pressing.spade, braid)
    card.extension = 'MIRROR'
    feed(card,0,guide.outputs[0])
    sep = node('SeparateColor','Fold and applied braid',-731,1040)
    feed(sep,0,card.outputs[0])
    col = mix('Seam ditch',-432,976,sep.outputs[2],col,tint(rgb,.089))
    col = mix('Matching thread',-182,798,sep.outputs[1],col,tint(rgb,2.87))
    normal = bump(32,-180,'Applied braid',sep.outputs[0],.00132,.669,normal)
    return col, normal


def yoke(maps, bs, rgb, col, normal):
    col, normal = pleat(maps, bs, rgb, col, normal, braid=True)
    node, mix, bump = blocks(bs.id_data)
    guide = node('UVMap','Head of yoke',-1420,1610)
    guide.uv_map = 'Topline'
    card = node('TexImage','Top stitch',-1120,1610)
    card.image = maps.image(pressing.applique)
    card.extension = 'MIRROR'
    feed(card,0,guide.outputs[0])
    sep = node('SeparateColor','Easing',-748,1530)
    feed(sep,0,card.outputs[0])
    col = mix('Puckers',-458,1300,sep.outputs[2],col,tint(rgb,.31))
    col = mix('Pick stitch',-220,1140,sep.outputs[1],col,tint(rgb,1.61))
    normal = bump(236,-380,'Held at top',sep.outputs[0],.0028,.713,normal)
    return col, normal


def bow(maps, bs, rgb, col, normal):
    """Meet the two stitched edges at a mitre, then pull the ribbon into the knot."""
    node, mix, bump = blocks(bs.id_data)
    guide = node('UVMap','Selvedge',-1760,1130)
    guide.uv_map = 'Pick'
    cross = node('UVMap','Bias-cut end',-1760,890)
    cross.uv_map = 'Turnback'
    card = node('TexImage','Silk selvedge',-1500,1230)
    card.image = maps.image(weave.selvedge)
    feed(card,0,guide.outputs[0])
    end = node('TexImage','Crosswise stitch',-1500,880)
    end.image = card.image
    feed(end,0,cross.outputs[0])
    a = node('SeparateXYZ','Distance to side',-1550,1560)
    b = node('SeparateXYZ','Distance to end',-1550,1410)
    feed(a,0,guide.outputs[0])
    feed(b,0,cross.outputs[0])
    nearest = node('Math','Mitre line',-1250,1480)
    nearest.operation = 'GREATER_THAN'
    feed(nearest,0,a.outputs[1])
    feed(nearest,1,b.outputs[1])
    corner = mix('Mitred corner',-1100,1010,nearest.outputs[0],card.outputs[0],end.outputs[0])
    sep = node('SeparateColor','Relief, twist and shadow',-775,1040)
    feed(sep,0,corner)
    col = mix('Darker selvedge',-430,800,sep.outputs[2],col,tint(rgb,.13))
    col = mix('Satin cord',-188,900,sep.outputs[1],col,tint(rgb,2.04))
    normal = bump(0,-210,'Turn',sep.outputs[0],.00104,.68,normal)
    foot = node('UVMap','Out of the knot',-1470,-870)
    foot.uv_map = 'Pull'
    kinks = node('TexImage','Pinched to width',-1195,-845)
    kinks.image = maps.image(pressing.bow_press)
    kinks.extension = 'EXTEND'
    feed(kinks,0,foot.outputs[0])
    lift = node('SeparateColor','Pinches and glints',-896,-846)
    feed(lift,0,kinks.outputs[0])
    normal = bump(253,-277,'Fold and yield',lift.outputs[0],.0047,.72,normal)
    col = mix('Foreshortened yarn',58,953,lift.outputs[1],col,tint(rgb,.88))
    feed(bs,'Anisotropic Rotation',mix('Bias creases',-518,-844,lift.outputs[2],(.002,)*4,(.104,)*4))
    return col, normal
