"""Carry the face's painted half-light across the exposed shoulders and hands."""
import numpy as np

from lune.recipe.form import ease
from reed.stage import _world
from .form import rgb


def arms(body):
    # Paint in the original stance, before both Mask and the seated arm warp.
    x, _, z = _world(body).T
    hands = ease(1000, 951, z)*ease(784, 820, z)
    fade = ease(144, 202, abs(x))*(hands + ease(1266, 1303, z))
    flush = ease(984, 840, z)
    tint = np.array(rgb('ffe9ee')[:3]) + flush[:, None]*(
        np.array(rgb('ffced1')[:3]) - rgb('ffe9ee')[:3])
    for name, kind, field, values in [('Vesper / arms', 'FLOAT', 'value', fade),
                                      ('Vesper / blush', 'FLOAT_VECTOR', 'vector', tint)]:
        attr = body.data.attributes.new(name, kind, 'POINT')
        attr.data.foreach_set(field, values.astype('f').ravel())
    # The neutral study is also used by the head. Only replace the body's slot.
    mat = body.data.materials[0].copy()
    body.data.materials[0] = mat
    mat.name = 'Vesper / porcelain limbs'
    tree = mat.node_tree
    link = tree.links.new

    def node(kind, x, y):
        n = tree.nodes.new('ShaderNode'+kind)
        n.location = (x, y-3040)
        return n

    coverage = node('Attribute', -620, 300)
    coverage.attribute_name = 'Vesper / arms'
    pigment = node('Attribute', -620, -360)
    pigment.attribute_name = 'Vesper / blush'
    gate = node('Math', -280, 300)
    gate.operation = 'MULTIPLY'
    link(coverage.outputs['Fac'], gate.inputs[0])
    link(node('LightPath', -620, 50).outputs['Is Camera Ray'], gate.inputs[1])
    # Keep a third of the physical light for shadows cast by lace and fingers.
    dot = node('VectorMath', -320, -100)
    dot.operation = 'DOT_PRODUCT'
    link(node('NewGeometry', -620, -600).outputs['Normal'], dot.inputs[0])
    dot.inputs[1].default_value = (-.32, -.49, .81)
    shade = node('Math', -100, -100)
    shade.operation = 'MULTIPLY_ADD'
    link(dot.outputs['Value'], shade.inputs[0])
    shade.inputs[1].default_value = .22
    shade.inputs[2].default_value = .89
    paint = node('Emission', 120, -150)
    link(pigment.outputs['Vector'], paint.inputs[0])
    link(shade.outputs[0], paint.inputs[1])
    amount = node('Math', -40, 300)
    amount.operation = 'MULTIPLY'
    amount.inputs[1].default_value = .68
    link(gate.outputs[0], amount.inputs[0])
    mix = node('MixShader', 390, 210)
    dest = tree.nodes['Material Output'].inputs['Surface']
    link(amount.outputs[0], mix.inputs[0])
    link(dest.links[0].from_socket, mix.inputs[1])
    link(paint.outputs[0], mix.inputs[2])
    link(mix.outputs[0], dest)
