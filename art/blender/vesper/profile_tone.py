"""Local colour on the reshaped head, below the existing lip and blush controls."""
import numpy as np

from crescent.profile import world_points
from reed.surface import control, fade, slider

TONE = '笺 · 釉色'


def washes(head):
    """Linear RGB absorption at rest, carried by the skin through all poses."""
    x, y, z = world_points(head).T
    r = abs(x)

    def pool(cx, cz, rx, rz):
        return np.exp(-((r-cx)/rx)**2 - ((z-cz)/rz)**2)[:, None]

    field = pool(65, 1683, 135, 61)*[.037, .140, .175]   # forehead
    field += pool(116, 1572, 47, 53)*[.065, .185, .162]  # temples
    field += pool(67, 1573, 34, 20)*[.036, .144, .118]   # above the lids
    field += pool(13, 1507, 10, 11)*[.022, .071, .085]   # beside the nose
    field += pool(82, 1499, 40, 35)*[.042, .195, .221]   # below the existing blush
    field += pool(81, 1453, 50, 25)*[.040, .089, .076]   # jaw
    field *= fade(0, 84, -y)[:, None]
    ears = slice(2999, 3471)
    field[ears] = pool(158, 1562, 26, 43)[ears]*[.098, .315, .326]
    # Keep the neck, scalp and their shared edges free of pigment.
    locked = {i for f in head.data.polygons if f.material_index in (1, 2) for i in f.vertices}
    field[list(locked)] = 0.
    field[:1273] = field[3471:] = 0.
    return field.astype('f')


def paint(head):
    field = washes(head)
    attr = head.data.attributes.new(TONE, 'FLOAT_VECTOR', 'POINT')
    attr.data.foreach_set('vector', field.ravel())
    control(head, TONE, '额、眼周、鼻翼、颊颌和耳侧的固有色。0 为原肤色，不影响表情妆。')
    tree = head.data.materials[3].node_tree
    link = tree.links.new
    base = next(n for n in tree.nodes if n.label == '笺 · 唇缝').inputs[1]
    mask = tree.nodes.new('ShaderNodeAttribute')
    mask.attribute_name = TONE
    mask.location = (-1030, -3320)
    # The lid return shares this shader but has no such attribute: 1 - 0
    # leaves it untouched. Do not change the UV, texture or alpha path.
    light = tree.nodes.new('ShaderNodeVectorMath')
    light.operation = 'SUBTRACT'
    light.inputs[0].default_value = (1., 1., 1.)
    light.location = (-810, -3320)
    link(mask.outputs['Vector'], light.inputs[1])
    layer = tree.nodes.new('ShaderNodeMixRGB')
    layer.blend_type = 'MULTIPLY'
    layer.location = (-605, -3080)
    layer.label = TONE
    link(slider(tree, head, TONE, (-810, -3080)), layer.inputs[0])
    link(base.links[0].from_socket, layer.inputs[1])
    link(light.outputs[0], layer.inputs[2])
    link(layer.outputs[0], base)
    head.data.update()
    head.update_tag()
