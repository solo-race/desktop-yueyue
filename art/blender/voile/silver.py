"""Illustrated silver, aligned to each lock rather than to the camera or world Z."""
import bpy


# In scene-linear RGB. Value separation occurs mostly in the turning planes.
# The narrowest overlapping slips can take more light than the exposed lining.
TONES = {
    "under":  ((.177, .128, .213), (.427, .365, .487), .2),
    "shadow": ((.250, .197, .307), (.622, .547, .679), .49),
    "body":   ((.310, .248, .372), (.818, .727, .803), .76),
    "pearl":  ((.406, .328, .441), (.899, .809, .87), .95),
    "glint":  ((.460, .389, .508), (.959, .87, .925), 1.0),
}


def silk():
    tree = bpy.data.node_groups.new('Voile | brushed moon silver', 'ShaderNodeTree')
    interface, link = tree.interface, tree.links.new
    for name, kind in (('Turning', 'Color'), ('Silk', 'Color'), ('Lustre', 'Float')):
        interface.new_socket(name=name, in_out='INPUT', socket_type='NodeSocket'+kind)
    interface.new_socket(name='Surface', in_out='OUTPUT', socket_type='NodeSocketShader')

    def node(kind, label, x, y):
        n = tree.nodes.new(kind)
        n.label = label
        n.location = (230*x, 320*y)
        return n

    def feed(src, dst):
        if isinstance(src, bpy.types.NodeSocket):
            link(src, dst)
        else:
            dst.default_value = src

    def op(label, code, a, b, x, y):
        n = node('ShaderNodeMath', label, x, y)
        n.operation = code
        feed(a, n.inputs[0])
        if b is not None:
            feed(b, n.inputs[1])
        return n.outputs[0]

    def vec(label, code, a, b, x, y):
        n = node('ShaderNodeVectorMath', label, x, y)
        n.operation = code
        feed(a, n.inputs[0])
        if b is not None:
            feed(b, n.inputs[1])
        return n.outputs['Value' if code == 'DOT_PRODUCT' else 'Vector']

    def blend(label, factor, a, b, x, y):
        n = node('ShaderNodeMixRGB', label, x, y)
        for i, value in enumerate((factor, a, b)):
            feed(value, n.inputs[i])
        return n.outputs[0]

    def fade(label, a, lo, hi, left, right, x, y):
        n = node('ShaderNodeMapRange', label, x, y)
        n.interpolation_type = 'SMOOTHSTEP'
        for i, value in enumerate((a, lo, hi, left, right)):
            feed(value, n.inputs[i])
        return n.outputs[0]

    palette = node('NodeGroupInput', 'Per lock', 0, 3).outputs
    geom = node('ShaderNodeNewGeometry', 'Form', 0, .8).outputs
    normal, view = geom['Normal'], geom['Incoming']
    uv = node('ShaderNodeUVMap', 'V follows the lock', 0, -4)
    uv.uv_map = 'Grain'

    def comb(label, scale, row):
        coords = vec('Pitch', 'MULTIPLY', uv.outputs[0], scale, 1, row)
        n = node('ShaderNodeTexNoise', label, 2, row)
        n.noise_dimensions = '2D'
        n.inputs['Scale'].default_value = 1
        n.inputs['Detail'].default_value = 1.5
        n.inputs['Roughness'].default_value = .48
        link(coords, n.inputs[0])
        return n.outputs['Fac']

    ribbon = comb('Split reflections', (6.0, 2.3, 1), -3.5)
    fibre = comb('Fine parallel strokes', (28., 3.1, 1), -5.5)
    # A pair of broad windows keeps the same silvery family on both sides.
    key = vec('Front window', 'DOT_PRODUCT', normal, (-.47, -.605, .645), 1, 1.6)
    rim = vec('Returning light', 'DOT_PRODUCT', normal, (.46, .72, .52), 1, .6)
    rim = op('Rim weight', 'MULTIPLY', rim, .85, 2, .6)
    lit = op('Large masses', 'MAXIMUM', key, rim, 3, 1.6)
    value = fade('Half tone', lit, -.12, .96, .04, 1., 4, 1.6)
    base = blend('Forms first', value, palette['Turning'], palette['Silk'], 5, 2)
    # Glint across the filaments. Break up the edge with the *same* streaks
    # as the underlying colour. Do not bake a bright horizontal bar into an image.
    u = node('ShaderNodeTangent', 'Comb across the ribbon', 0, -1.3)
    u.direction_type = 'UV_MAP'
    u.uv_map = 'Comb'
    tangent = vec('Fibre', 'CROSS_PRODUCT', normal, u.outputs[0], 1, -1.45)
    low = vec('Low bounce', 'ADD', view, (-.375, .06, -.215), 1, 3.6)
    low = vec('Bounce vector', 'NORMALIZE', low, None, 2, 3.6)
    angle = vec('Lower reflection', 'DOT_PRODUCT', tangent, low, 3, 3.6)
    angle = op('View both sides', 'ABSOLUTE', angle, None, 4, 3.6)
    flicker = op('Intermittent', 'MULTIPLY', fibre, .168, 5, 4.4)
    angle = op('Woven edge', 'SUBTRACT', angle, flicker, 5, 3.6)
    reflected = fade('Floor bounce', angle, -.058, .045, .33, 0., 6, 3.6)
    h = vec('Skylight + eye', 'ADD', view, (-.13, -.045, .65), 1, -.35)
    h = vec('Half-vector', 'NORMALIZE', h, None, 2, -.35)
    tilt = vec('Anisotropic response', 'DOT_PRODUCT', tangent, h, 3, -.35)
    tilt = op('Both faces', 'ABSOLUTE', tilt, None, 4, -.35)
    flecks = op('Flecks', 'MULTIPLY', ribbon, .22, 3, -2.6)
    tilt = op('Irregular fringe', 'SUBTRACT', tilt, flecks, 5, -.35)
    broad = fade('Satin', tilt, -.1, .20, .16, 0., 6, .9)
    narrow = fade('Spark', tilt, -.038, -.011, .52, 0., 6, -.6)
    weight = op('Layered glint', 'ADD', broad, narrow, 7, .9)
    weight = op('Two sources', 'MAXIMUM', weight, reflected, 7, 2.9)
    weight = op('Per-lock lustre', 'MULTIPLY', weight, palette['Lustre'], 8, 2)
    body = blend('Pearl', weight, base, (1., .98, .979, 1), 8.8, 1.9)
    # Accents between overlaps and on turns. Keep the shadows quiet.
    ao = node('ShaderNodeAmbientOcclusion', 'Short contact', 3, -1.4)
    ao.inputs['Distance'].default_value = .042
    ao.samples = 12
    shadow = op('Occlusion', 'MULTIPLY', ao.outputs['AO'], .73, 4, -1.4)
    shadow = op('Bounce', 'ADD', shadow, .27, 5, -1.4)
    dot = vec('Raking angle', 'DOT_PRODUCT', normal, view, 1, -2.5)
    edge = fade('Turn away', dot, .024, .45, .34, 1., 5, -2.6)
    dark = op('Overlap + turn', 'MULTIPLY', shadow, edge, 7, -1.5)
    grain = fade('Filaments', fibre, .245, .34, -.27, .019, 3, -5.25)
    bands = fade('Strokes', ribbon, .28, .754, .91, 1.052, 4, -4.15)
    grain = op('Aligned grain', 'ADD', grain, bands, 5, -4.15)
    uv = node('ShaderNodeUVMap', 'Tapered contours', 0, -7.3)
    uv.uv_map = 'Comb'
    separate = node('ShaderNodeSeparateXYZ', 'Width and length', 1, -7.3)
    link(uv.outputs[0], separate.inputs[0])
    offset = op('Midline', 'SUBTRACT', separate.outputs[0], .5, 2, -7.3)
    offset = op('Both margins', 'ABSOLUTE', offset, None, 3, -7.3)
    margin = fade('Pewter edge', offset, .45, .50, 1., .41, 4, -7.3)
    root = fade('Root shadow', separate.outputs[1], .028, .200, .55, 1., 3, -8.5)
    trim = op('Edge & root', 'MULTIPLY', margin, root, 5, -7.3)
    grain = op('Stroke taper', 'MULTIPLY', grain, trim, 6, -4.15)
    intensity = op('Silver value', 'MULTIPLY', dark, grain, 8, -1.6)
    colour = node('ShaderNodeEmission', 'Illustrated camera response', 10, 1.3)
    tip = fade('Soft reflected warmth', separate.outputs[1], .61, .94, 0., .20, 6, -6.1)
    body = blend('Blushed ends', tip, body, (1., .76, .796, 1), 9, .35)
    link(body, colour.inputs[0])
    link(intensity, colour.inputs[1])
    # As on the original Moonfall, other rays see real, non-emissive material.
    surface = node('ShaderNodeBsdfPrincipled', 'Soft fibres / indirect rays', 10, -.25)
    surface.inputs['Roughness'].default_value = .55
    surface.inputs['Anisotropic'].default_value = .67
    surface.inputs['Sheen Weight'].default_value = .18
    link(palette['Silk'], surface.inputs['Base Color'])
    link(tangent, surface.inputs['Tangent'])
    rays = node('ShaderNodeLightPath', 'Ray type', 10, 3)
    mix = node('ShaderNodeMixShader', 'Moonfall', 12, 1.3)
    link(rays.outputs['Is Camera Ray'], mix.inputs[0])
    link(surface.outputs[0], mix.inputs[1])
    link(colour.outputs[0], mix.inputs[2])
    output = node('NodeGroupOutput', 'Surface', 13, 1.3)
    link(mix.outputs[0], output.inputs[0])
    return tree


def palette():
    shared = silk()
    result = {}
    for tone, (turn, base, lustre) in TONES.items():
        mat = bpy.data.materials.new('Voile / ' + tone)
        mat.diffuse_color = (*base, 1)
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        node = nt.nodes.new('ShaderNodeGroup')
        node.node_tree = shared
        node.width = 235
        node.inputs['Turning'].default_value = (*turn, 1)
        node.inputs['Silk'].default_value = (*base, 1)
        node.inputs['Lustre'].default_value = lustre
        output = nt.nodes.new('ShaderNodeOutputMaterial')
        output.location = (320, 0)
        nt.links.new(node.outputs[0], output.inputs['Surface'])
        result[tone] = mat
    return result
