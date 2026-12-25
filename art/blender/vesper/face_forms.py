"""Brow ribbons and the lip seam on Vesper's live frame-21 head, in mm."""
import numpy as np

from crescent.check import LIP_BOTTOM, LIP_TOP
from reed.surface import fade, read_points, slider

BROWS = slice(3761, 3811)
TINT = '笺 · 眉唇'
PRESS = '笺 · 抿唇'
FLUSH = '笺 · 晕红'


def brows(p, skin, inner, peak, tail):
    """Bend a continuous brow and refit both ribbons to the forehead."""
    x, y, z = p[BROWS].T
    t = np.clip((abs(x) - 36) / 75, 0, 1)
    # Interpolate the three heights, rather than rotating the whole ribbon.
    dz = inner*(1-t) + tail*t + (peak - (inner+tail)/2)*4*t*(1-t)
    dz += .42*(z - 1617)  # the fine painted line, not the centre of its card
    depth = [skin.ray_cast((u, -230, v), (0, 1, 0))[0].y for u, v in zip(x, z+dz)]
    d = np.zeros_like(p)
    d[BROWS, 1] = depth - y - 1.65
    d[BROWS, 2] = dz
    return d


def opening(head, p, name):
    """Only the native mouth and lining, without firing whole-face guards."""
    keys = head.data.shape_keys.key_blocks
    key = keys['Fcl_MTH_' + name]
    raw = read_points(key.data) - read_points(key.relative_key.data)
    d = raw @ np.asarray(head.matrix_world.to_3x3()).T * 1000
    x, y, z = p.T
    local = fade(85, 42, abs(x))*fade(1515, 1490, z)*fade(1405, 1440, z)*fade(-70, -130, y)
    local[:1053] = 1.  # lining, teeth and tongue move as authored
    return d * local[:, None]


def mouth(p, joy, vowel, *, smile=0., breath=0., width=1., bend=0., bias=0.,
          pinch=0., square=False):
    """Bend the lining and both lips together *after* parting the mouth."""
    d = smile*joy + breath*vowel
    x, y, z = (p+d).T
    r = abs(x)
    span = x[2157]
    # Continue the corner tangent into the first skin ring. A hard clamp
    # here folds the two tiny corner triangles when the mouth turns down.
    t = np.sign(x)*(np.minimum(r/span, 1.) + .23*np.tanh(np.maximum(r/span-1, 0)/.23))
    # Blend through the cheeks, leaving the nose, eyes and chin alone.
    mask = fade(span+43, span+2, r)*fade(44, 9, abs(z-1469.7))*fade(-105, -162, y)
    d[:, 0] += (width-1)*x*mask
    d[:, 2] += (bend*(t*t-.28) + bias*t)*mask
    if pinch:
        # Fan the two skin folds around the closed line. An actual gap here
        # shows a pale patch of lining when seen from the side.
        side = fade(.78, 1., r/span)*fade(1.48, 1.04, r/span)
        d[:, 2] += side*(.7 + pinch*np.tanh((z-1469.8)/.86))*mask
    if square:
        # Flatten the top and spread the lower lip of the open vowel.
        center = (z[2197] + z[2168])/2
        v = np.clip((z-center)/(z[2197]-center), -1., 1.)
        d[:, 0] += width*x*(.24*v*v-.11*v)*mask
        d[:, 2] += (z-center)*.22*t*t*mask
    return d


def ink(head, p, pinch):
    """Accent the existing seam and brow paint; leave both alpha paths intact."""
    lip = np.zeros(len(p), 'f')
    seam = {*LIP_TOP, *LIP_BOTTOM, 2245, 2157}
    ring = sorted({i for edge in head.data.edges if seam.intersection(edge.vertices)
                   for i in edge.vertices} - seam)
    lip[ring] = np.where(p[ring, 2] > 1469.7, .60, .19)
    lip[list(seam)] = .95
    brow = np.zeros_like(lip)
    brow[BROWS] = .78
    # On pressed lips keep the fine centre line, with weight at both ends.
    x, y, z = p.T
    soft = np.zeros_like(lip)
    soft[ring] = .52
    soft[list(seam)] = .14
    soft *= fade(18, 6, abs(x))
    r = abs(x)
    ends = .72*fade(15, 19, r)*fade(21.5, 19.8, r)*fade(1.6, .5, abs(z-1469.8))*(lip > 0)
    # Carry the flush across the bridge, leaving the nose highlight visible.
    blush = (.19 + .16*fade(18, 65, r))*fade(119, 78, r)*fade(-100, -136, y)
    blush *= np.exp(-((z-1519)/(11 + 10*fade(15, 72, r)))**2)
    for slot, name, field, color, prop, row in (
            (3, '笺 · 唇缝', lip, (.219, .032, .062, 1.), TINT, 0),
            (0, '笺 · 眉色', brow, (.255, .057, .086, 1.), TINT, 0),
            (3, PRESS, soft, (1., .74, .75, 1.), PRESS, 1),
            (3, FLUSH, blush, (1., .096, .135, 1.), FLUSH, 2),
            (3, '笺 · 收角', ends, (.19, .029, .055, 1.), pinch, 3)):
        attr = head.data.attributes.new(name, 'FLOAT', 'POINT')
        attr.data.foreach_set('value', field.astype('f', copy=False))
        tree = head.data.materials[slot].node_tree
        link = tree.links.new
        mask = tree.nodes.new('ShaderNodeAttribute')
        mask.attribute_name = name
        height = -3100 - 400*row
        mask.location = (-255, height-110)
        factor = tree.nodes.new('ShaderNodeMath')
        factor.location = (-40, height)
        factor.operation = 'MULTIPLY'
        link(mask.outputs['Fac'], factor.inputs[0])
        link(slider(tree, head, prop, (-255, height)), factor.inputs[1])
        mix = tree.nodes.new('ShaderNodeMixRGB')
        mix.label, mix.location = name, (175 + 185*row, height)
        mix.inputs[2].default_value = color
        dest = tree.nodes['Emission'].inputs[0]
        link(factor.outputs[0], mix.inputs[0])
        link(dest.links[0].from_socket, mix.inputs[1])
        link(mix.outputs[0], dest)
    head.data.update()
