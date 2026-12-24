"""Vesper: sweep from the back of the hips along both thighs (pelvis-local mm)."""
from math import radians, tan

import bpy
from mathutils import Quaternion, Vector
import numpy as np

from lune.recipe.form import ease

# Phase, wrist, long axis of the palm, thumb. Author the left side.
# Wrap behind first. Lower the heel of the hand, then let the fingertips
# trail around the hip until the heel turns over the top of the thigh.
STROKE = np.array([
    [0,    337, -38, 966, -.27, -.07, -1.,  0., -1., 0.],
    [.10,  320,  68, 994, -.17,  .09, -1., .32, -1., 0.],
    [.18,  216, 166,1014, -.32,  .12, -1., .82, -.8, 0.],
    [.24,  139, 158, 996, -.43,  .17, -1., .87, -.59, 0.],
    [.30,  130, 149, 980, -.47,  .19, -1., .89, -.54, 0.],
    [.36,  171, 121, 951, -.24,  .23, -1., .67, -.83, 0.],
    [.42,  207,  70, 925,  .01,  .19, -1., .32, -1., 0.],
    [.48,  240, -13, 916,  .18, -.06, -1., .08, -1., 0.],
    [.54,  256, -97, 937,  .35, -.43, -1., -.1, -1., .14],
    [.60,  251,-173, 980,  .51, -.84, -1., -.4, -.9, .45],
    [.66,  207,-226,1009,  .06, -1., -.54, -.9, -.4, .63],
    [.71,  169,-250,1015, -.22, -1., -.18,-1., -.1, .32],
    [.77,  167,-259,1057, -.34, -1., -.16,-1.,  0., .16],
    [.86,  187,-221,1094, -.50, -1., -.26,-1.,  0., .04],
    [1.,   164,-222,1062.9,-.65,-1., -.30,-1.,  0., 0.],
])


def palm(phase, side):
    ticks, path = STROKE[:, 0], STROKE[:, 1:]
    i = np.searchsorted(ticks[1:-1], phase)
    rate = np.gradient(path, ticks, axis=0)
    rate[[0, -1]] = 0.
    length = ticks[i+1]-ticks[i]
    t = (phase-ticks[i])/length
    sample = ((1-t)**2*((1+2*t)*path[i]+length*t*rate[i]) +
              t*t*((3-2*t)*path[i+1]+length*(t-1)*rate[i+1]))
    wrist, axis, thumb = sample.reshape(3, 3)*[side, 1, 1]
    wrist[1] += 7*side*ease(.77, 1., phase)
    return wrist, axis, thumb


def press(phase):
    return ease(.12, .215, phase)*ease(.81, .745, phase)


# Signed slopes in the hand's longitudinal section, towards the palm
# (+) rather than the nails. Use the actual axes: the relaxed curl is
# stronger in the last two fingers, and is not identical on L and R.
SLOPES = {
    'palm': (-3., -1., -2., -4.),
    'index': (7., 16., 23.),
    'middle': (9., 17., 24.),
    'ring': (8., 17., 24.),
    'pinky': (8., 17., 25.),
    'thumb': (0., 4., 10.),
}


# Keep the rays almost parallel in plan, especially across the last
# joint of the ring and little fingers which curl inwards in the rest pose.
FAN = {'index': (3, 3, 1), 'middle': (-1, 0, 0),
       'ring': (-7, -4, 0), 'pinky': (-12, -7, -2)}


def _open_hand(stage, suffix, frame):
    turns = {}
    for digit, angles in SLOPES.items():
        for i, angle in enumerate(angles, 1):
            bone = stage.rig.pose.bones[f'{digit}{i}{suffix}']
            direction = stage.root.to_3x3() @ (bone.tail-bone.head)
            u, v, _ = np.array(direction) @ frame
            fan = tan(radians(FAN[digit][i-1])) if digit in FAN else v/u
            target = Vector(frame @ [1, fan, tan(radians(angle))])
            turn = turns[bone.name] = direction.rotation_difference(target)
            parent = turns.get(bone.parent.name, Quaternion())
            basis = (stage.root @ bone.matrix).to_quaternion()
            relative = basis.inverted() @ parent.inverted() @ turn @ basis
            yield bone, bone.matrix_basis.copy(), relative


def fingers(stage, hands, load):
    if not hasattr(stage, 'knuckles'):
        stage.knuckles = [joint for s, tag in ((1, '.l'), (-1, '.r'))
                          for joint in _open_hand(stage, tag, hands[s]*[1, 1, s])]
    for bone, rest, turn in stage.knuckles:
        bone.matrix_basis = rest @ Quaternion().slerp(turn, load).to_matrix().to_4x4()
    bpy.context.view_layer.update()


def smooth(q, frame, load, layer):
    wrist, basis = frame
    u, v, n = ((q-wrist) @ basis).T
    # Drag a fold ahead of the heel. The wide shoulder of the pressure
    # field retains a shallower trace behind it as the fingers pass.
    bias = np.exp(-((u-110)/130)**2-((v+18)/113)**2-((n-8)/90)**2)
    q = q+load*bias[:, None]*(19*basis[:, 0]+12*basis[:, 1])
    u, v, n = ((q-wrist) @ basis).T
    # A rounded pressure footprint from the heel of the palm to the
    # extended fingertips. Release the pleats gradually beyond the edges.
    # The fitted right hand has a slightly thicker pad.
    depth = 15.25 if np.linalg.det(basis) > 0 else 16.7
    support = depth + (20.8-depth)*ease(75, 45, u) + 23*ease(45, -15, u)
    support += 1.35 + layer*2.4
    support -= np.maximum(0, abs(v-4)-48)**2/130
    support -= np.maximum(0, u-162)**2/165
    support -= np.maximum(0, -u-47)**2/95
    gap = support-n
    # Keep the two sides of the cloth distinct, and leave the under-
    # skirts below the first. A hard clamp makes the lace shimmer.
    change = 2.2*np.logaddexp(0, gap/2.2) - .046*np.maximum(0, gap)
    return q+(load*change)[:, None]*basis[:, 2]
