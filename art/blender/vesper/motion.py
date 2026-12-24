"""Bake the three-second skirt sweep without altering the live frame-21 rig."""
import bpy
import numpy as np

from reed import opened
from reed.stage import _world
from . import fitting, sitting, studio

START, STEPS = 7, 72


def eyelids():
    nodes = bpy.data.materials['Yueyue · Porcelain'].node_tree.nodes
    return [nodes[name].outputs[0] for name in ('Value', 'Value.001')]


def flexion(stage):
    # The armature is discarded after baking. Check both joints of each
    # long finger here, in a signed section from the nail to the pad.
    angles = []
    for side, tag in ((1, '.l'), (-1, '.r')):
        frame = sitting.HAND[side]*[1, 1, side]
        for digit in ('index', 'middle', 'ring', 'pinky'):
            slopes = []
            for j in (1, 2, 3):
                bone = stage.rig.pose.bones[f'{digit}{j}{tag}']
                direction = stage.root.to_3x3() @ (bone.tail-bone.head)
                u, _, n = np.array(direction) @ frame
                slopes.append(np.degrees(np.arctan2(n, u)))
            angles.extend(np.diff(slopes))
    assert min(angles) > 2, angles
    return min(angles)


def bake(model, chair, target):
    source = opened(model)
    stage = fitting.stage_for(source)
    sitting.pose(stage, 'rest', 0.)
    scene, root, copies = fitting.snapshot(source)
    blink, bends = [], []
    # Absolute keys share a clock. Keep stationary shoe hardware out of the cache.
    moving = {}
    for ob, new in copies.items():
        if ob.name.startswith('Stage | Lune | ') and _world(ob)[:, 2].max() < 128:
            continue
        moving[ob] = new
        new.shape_key_add(name='Stand', from_mix=False)
        new.data.shape_keys.use_relative = False
    for i in range(STEPS+1):
        if i:
            sitting.pose(stage, 'rest', i/STEPS)
        bends.append(flexion(stage))
        blink.append([o.default_value for o in eyelids()])
        # Read a whole phase before key insertion dirties the dependency graph.
        points = {ob: (_world(ob)*.001).astype('f') for ob in moving} if i else {}
        for ob, new in moving.items():
            keys = new.data.shape_keys
            if i:
                key = new.shape_key_add(name=f'Gather {i:02d}', from_mix=False)
                key.interpolation = 'KEY_LINEAR'
                key.data.foreach_set('co', points[ob].ravel())
            keys.eval_time = keys.key_blocks[-1].frame
            keys.keyframe_insert('eval_time', frame=START+i)
        if not i % 8:
            print(f'Vesper · {i}/{STEPS}', flush=True)
    assert np.ptp(blink, axis=0).max() > .5
    fitting.detach(source, scene)
    for i, values in enumerate(blink):
        for socket, value in zip(eyelids(), values):
            socket.default_value = value
            socket.keyframe_insert('default_value', frame=START+i)
    with bpy.data.libraries.load(str(chair), link=False) as (_, assets):
        assets.collections = ['Vesper | Chair']
    scene.collection.children.link(assets.collections[0])
    fitting.set_up(scene, 'Sit', (0, -.12, .957, 2.39, 73, 8), 1280, 1536,
                   lens=125, level=True)
    scene['study'] = 'Vesper · smooth the skirt before sitting / baked at 24 fps.'
    scene['min_flexion_deg'] = float(min(bends))
    scene.render.fps = 24
    scene.frame_start, scene.frame_end = 1, START+STEPS+11
    for offset, label in [(0, 'Reach'), (16, 'Press'), (21, 'Gather'), (34, 'Sweep'),
                          (50, 'Thigh'), (54, 'Release'), (STEPS, 'Rest')]:
        scene.timeline_markers.new(label, frame=START+offset)
    scene.frame_set(1)
    studio.save(target, root)


def build(inputs, out):
    bake(out / 'Yueyue.blend', out / 'Chair.blend', out / 'Sit.blend')
