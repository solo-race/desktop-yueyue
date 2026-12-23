"""Material studies at true scale. Cut in local coordinates, never in camera space."""
from .form import material, rgb


class Finish:
    def __init__(self, name, color, rough, metal=0.):
        self.mat = material(name, color, rough, metal)
        self.p = self.mat.node_tree.nodes['Principled BSDF'].inputs
        self.link = self.mat.node_tree.links.new
        self.xyz = self.node('TexCoord', -2180, 180).outputs['Object']

    def node(self, kind, x, y):
        n = self.mat.node_tree.nodes.new('ShaderNode'+kind)
        n.location = (x, y)
        return n

    def stretch(self, uvw, scale, x, y):
        n = self.node('VectorMath', x, y)
        n.operation = 'MULTIPLY'
        self.link(uvw, n.inputs[0])
        n.inputs[1].default_value = scale
        return n.outputs[0]

    def grain(self, coord, scale, x, y, detail=2.):
        n = self.node('TexNoise', x, y)
        self.link(coord, n.inputs['Vector'])
        n.inputs['Scale'].default_value = scale
        n.inputs['Detail'].default_value = detail
        return n.outputs

    def ramp(self, fac, stops, x, y):
        n = self.node('ValToRGB', x, y)
        self.link(fac, n.inputs[0])
        elements = n.color_ramp.elements
        elements.remove(elements[1])
        for i, (pos, color) in enumerate(stops):
            e = elements.new(pos) if i else elements[0]
            e.position, e.color = pos, rgb(color)
        return n.outputs[0]

    def relief(self, field, depth, rough, variation):
        bump = self.node('Bump', -410, -390)
        bump.inputs['Distance'].default_value = depth*.001
        bump.inputs['Strength'].default_value = .5
        self.link(field, bump.inputs['Height'])
        self.link(bump.outputs[0], self.p['Normal'])
        wax = self.node('Math', -430, -88)
        wax.operation = 'MULTIPLY_ADD'
        wax.inputs[1].default_value = -variation
        wax.inputs[2].default_value = rough + .5*variation
        self.link(field, wax.inputs[0])
        self.link(wax.outputs[0], self.p['Roughness'])


def walnut(name, axis, dark=False):
    # Annual rings in a sawn log. A slightly wandering pith produces arches
    # on the face and continuous, tighter lines as the cut rounds the edge.
    bark = '211311' if dark else '492312'
    f = Finish(name, bark, .5)

    def along(across, length):
        return tuple(length if c == axis else across for c in 'XYZ')

    board = f.stretch(f.xyz, along(5.2, 2.3), -1960, 490)
    knots = f.grain(board, 1., -1740, 510, 3.5)
    grain = f.node('VectorMath', -1520, 520)
    grain.operation = 'SCALE'
    grain.inputs['Scale'].default_value = .054
    f.link(knots['Color'], grain.inputs[0])
    cut = f.node('VectorMath', -1310, 460)
    cut.operation = 'ADD'
    f.link(f.xyz, cut.inputs[0])
    f.link(grain.outputs[0], cut.inputs[1])
    rings = f.node('TexWave', -1070, 680)
    rings.wave_type = 'RINGS'
    rings.rings_direction = axis
    rings.inputs['Scale'].default_value = 67.
    rings.inputs['Distortion'].default_value = .9
    rings.inputs['Detail Scale'].default_value = .7
    f.link(cut.outputs[0], rings.inputs[0])
    # Lengthwise streaks share in the bend; pores are narrower and shorter.
    streak = f.stretch(cut.outputs[0], along(252, 10), -1070, 150)
    stripe = f.grain(streak, 1., -850, 140)
    pores = f.stretch(cut.outputs[0], along(910, 63), -1070, -360)
    pores = f.grain(pores, 1., -850, -360)
    field = f.node('Math', -838, 558)
    field.operation = 'MULTIPLY_ADD'
    f.link(rings.outputs['Fac'], field.inputs[0])
    field.inputs[1].default_value = .127
    f.link(stripe['Fac'], field.inputs[2])
    colors = ('130d0d', '211215', '2b1716', '38211d') if dark else (
        '25100e', '412019', '5b2d1b', '7f492a')
    dye = f.ramp(field.outputs[0], list(zip((.29, .51, .7, .96), colors)), -620, 610)
    f.link(dye, f.p['Base Color'])
    height = f.node('Math', -628, -108)
    height.operation = 'MULTIPLY_ADD'
    f.link(pores['Fac'], height.inputs[0])
    height.inputs[1].default_value = .7
    f.link(field.outputs[0], height.inputs[2])
    f.relief(height.outputs[0], .51, .62, .28)
    f.p['Specular IOR Level'].default_value = .28
    f.p['Coat Weight'].default_value = .075
    f.p['Coat Roughness'].default_value = .48
    return f.mat


def facing(name, velvet):
    # Deep dye in the folds, broken highlights on the nap or grained hide.
    colors = ('4e1024', '681933', '7c2635') if velvet else ('341419', '491b20', '57221e')
    f = Finish(name, colors[1], .8 if velvet else .57)
    dye = f.grain(f.xyz, 54 if velvet else 110, -1540, 520, 5.)
    f.link(f.ramp(dye['Fac'], list(zip((.19,.55,.85), colors)), -1030, 480), f.p['Base Color'])
    if velvet:
        f.p['Sheen Weight'].default_value = .45
        f.p['Sheen Tint'].default_value = rgb('bf6571')
        f.p['Sheen Roughness'].default_value = .61
        nap = f.grain(f.xyz, 1550, -970, -110)
        f.relief(nap['Fac'], .18, .83, .23)
    else:
        f.p['Specular IOR Level'].default_value = .31
        skin = f.node('TexVoronoi', -990, -96)
        skin.feature = 'DISTANCE_TO_EDGE'
        skin.inputs['Scale'].default_value = 558
        f.link(f.xyz, skin.inputs['Vector'])
        f.relief(skin.outputs[0], .24, .51, .35)
    return f.mat


def brass(name, recessed=False):
    # Keep a little brown oxide in the recesses, worn through on the pulls.
    tones = ('271915', '573116', '976331', 'bc9153') if recessed else (
        '38291b', '855524', 'cc994f', 'eac883')
    f = Finish(name, tones[2], .4, 1.)
    spots = f.grain(f.xyz, 87., -1600, 440, 5.)
    dye = f.ramp(spots['Fac'], list(zip((.13, .35, .543, .74), tones)), -900, 530)
    f.link(dye, f.p['Base Color'])
    filings = f.stretch(f.xyz, (1650., 1650., 465.), -1660, -240)
    scuff = f.grain(filings, 1., -1370, -200)
    finish = f.node('Math', -870, -105)
    finish.operation = 'MULTIPLY_ADD'
    f.link(scuff['Fac'], finish.inputs[0])
    finish.inputs[1].default_value = .4
    f.link(spots['Fac'], finish.inputs[2])
    f.relief(finish.outputs[0], .12, .48 if recessed else .397, .39)
    return f.mat


def garnet(name, flush=False):
    stone = material(name, 'c90522', .235 if flush else .052)
    p = stone.node_tree.nodes['Principled BSDF'].inputs
    p['Transmission Weight'].default_value = .79 if flush else .934
    if flush:
        p['Specular IOR Level'].default_value = .14
    p['IOR'].default_value = 1.78
    return stone
