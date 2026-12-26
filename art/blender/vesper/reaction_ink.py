"""The two drag accents, printed on Vesper's live skin and original iris tile."""
import numpy as np

from reed.surface import HEAD, QUILLS, slider

SQUEEZE, BLANK = '拗 · 挤眼', '拗 · 空瞳'


def _node(tree, kind, x, y):
    node = tree.nodes.new('ShaderNode'+kind)
    node.location = (x, y-4800)
    return node


def _field(tree, head, name, values, y):
    attr = head.data.attributes.new(name, 'FLOAT_VECTOR', 'POINT')
    attr.data.foreach_set('vector', values.astype('f').ravel())
    source = _node(tree, 'Attribute', -2040, y)
    source.attribute_name = name
    return source.outputs['Vector']


def _channels(tree, field):
    split = _node(tree, 'SeparateXYZ', -1570, 0)
    tree.links.new(field, split.inputs[0])
    return split.outputs


def _math(tree, op, x, y, *inputs):
    node = _node(tree, 'Math', x, y)
    node.operation = op
    for arg, dest in zip(inputs, node.inputs):
        if isinstance(arg, float):
            dest.default_value = arg
        else:
            tree.links.new(arg, dest)
    return node.outputs[0]


def _ramp(tree, signal, x, y, start, end):
    node = _node(tree, 'MapRange', x, y)
    node.interpolation_type = 'SMOOTHSTEP'
    node.inputs[1].default_value, node.inputs[2].default_value = start, end
    tree.links.new(signal, node.inputs[0])
    return node.outputs[0]


def _shade(tree, opacity, color):
    dest = tree.nodes['Emission'].inputs[0]
    mix = _node(tree, 'MixRGB', -100, 0)
    tree.links.new(opacity, mix.inputs[0])
    tree.links.new(dest.links[0].from_socket, mix.inputs[1])
    if isinstance(color, tuple):
        mix.inputs[2].default_value = color
    else:
        tree.links.new(color, mix.inputs[2])
    tree.links.new(mix.outputs[0], dest)


def _fade(tree, strength):
    dest = tree.nodes['Mix Shader'].inputs[0]
    visible = _math(tree, 'SUBTRACT', -490, -630, 1., strength)
    value = _math(tree, 'MULTIPLY', -260, -630, dest.links[0].from_socket, visible)
    tree.links.new(value, dest)


def _lash_fade(tree, head):
    pinch = slider(tree, head, SQUEEZE, (-2040, -5380))
    return _ramp(tree, pinch, -1800, -580, 0., .37)


def _pinch(head, closed):
    # Signed vertical distance and two stroke boundaries in closed-face mm.
    # They follow the cheek through a turn. The upper and lower strokes share
    # the inside point, then taper to nibs as the boundaries cross.
    x, y, z = closed.T
    r = abs(x)
    u = r-34
    outer = .385*u + 3.5 - .003*(u-35)**2
    inner = .45*u - 12.75 + .005*(u-35)**2
    # First take over the closed lash's arc, then open the two tips.
    # A straight opacity crossfade leaves two pairs of ghost eyes.
    arc = z - 1535 - .005*(r-68)**2
    width = 6.6 - .0036*(r-77)**2
    outer[y > -45] = width[y > -45] = -40.
    tree = head.data.materials[3].node_tree
    press = slider(tree, head, SQUEEZE, (-2500, -4540))
    mix = _node(tree, 'MixRGB', -1800, 100)
    blend = _ramp(tree, press, -2280, 260, .23, 1.)
    tree.links.new(blend, mix.inputs[0])
    line = np.column_stack((arc, width, -width))
    wedge = np.column_stack((z-1546, outer, inner))
    tree.links.new(_field(tree, head, '拗 · 睑弧', line, 0), mix.inputs[1])
    tree.links.new(_field(tree, head, '拗 · 笔锋', wedge, -210), mix.inputs[2])
    v, top, bottom = _channels(tree, mix.outputs[0])
    height = _math(tree, 'ABSOLUTE', -1370, 160, v)
    a = _math(tree, 'SUBTRACT', -1150, 180, top, height)
    b = _math(tree, 'SUBTRACT', -1150, -40, height, bottom)
    inside = _math(tree, 'MINIMUM', -925, 0, a, b)
    inside.node.use_clamp = True
    weight = _ramp(tree, press, -925, -220, 0., .24)
    _shade(tree, _math(tree, 'MULTIPLY', -680, 0, inside, weight), (.058, .016, .033, 1.))


def _empty(head):
    # The two iris patches share texels. Replace their full color including
    # painted reflections. Hide the two separate glint cards, not the whites.
    tree = head.data.materials[0].node_tree
    field = np.zeros((len(head.data.vertices), 3))
    field[1053:1265, 0] = field[1265:1273, 1] = field[3811:4051, 2] = 1.
    iris, glint, liner = _channels(tree, _field(tree, head, '拗 · 瞳光睫', field, 0))
    blank = slider(tree, head, BLANK, (-1580, -5060))
    squeeze = _lash_fade(tree, head)
    spot = _math(tree, 'MULTIPLY', -1350, -290, glint, blank)
    line = _math(tree, 'MULTIPLY', -1350, -520, liner, squeeze)
    _fade(tree, _math(tree, 'ADD', -1060, -440, spot, line))

    uv = _node(tree, 'VectorMath', -1540, 450)
    uv.operation = 'SUBTRACT'
    tree.links.new(tree.nodes['UV Map'].outputs[0], uv.inputs[0])
    uv.inputs[1].default_value = (877.375/2048, 761/2048, 0.)
    axes = _node(tree, 'VectorMath', -1320, 450)
    axes.operation = 'MULTIPLY'
    tree.links.new(uv.outputs[0], axes.inputs[0])
    axes.inputs[1].default_value = (2048/148, 2048/180, 0.)
    radius = _node(tree, 'VectorMath', -1100, 450)
    radius.operation = 'LENGTH'
    tree.links.new(axes.outputs[0], radius.inputs[0])
    rim = _ramp(tree, radius.outputs['Value'], -880, 450, .76, .81)
    tint = _node(tree, 'MixRGB', -650, 450)
    tree.links.new(rim, tint.inputs[0])
    tint.inputs[1].default_value = (.971, .941, .975, 1.)
    tint.inputs[2].default_value = (.114, .055, .088, 1.)
    _shade(tree, _math(tree, 'MULTIPLY', -1340, 0, iris, blank), tint.outputs[0])


def ink(scene, closed):
    head = scene.objects[HEAD]
    _pinch(head, closed)
    _empty(head)
    tree = scene.objects[QUILLS].data.materials[0].node_tree
    _fade(tree, _lash_fade(tree, head))
    head.data.update()
