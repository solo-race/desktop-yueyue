"""Bake a two-second courtesy gesture without altering the live frame-21 rig."""
import bpy
import numpy as np

from reed import opened
from reed.stage import _world
from . import fitting, layout, sitting, studio

START, STEPS = 7, 48


def eyelids():
    nodes = bpy.data.materials['Yueyue · Porcelain'].node_tree.nodes
    return [nodes[name].outputs[0] for name in ('Value', 'Value.001')]


def build(inputs, out):
    source = opened(out / 'Yueyue.blend')
    stage = fitting.stage_for(source)
    sitting.pose(stage, 'rest', 0.)
    scene, root, copies = fitting.snapshot(source)
    blink = []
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
    layout.place('rest')
    fitting.set_up(scene, 'Sit', (-.08, -.108, .957, 2.39, -57, 8), 1280, 1536,
                   lens=125, level=True)
    scene['study'] = 'Vesper · smooth the skirt before sitting / baked at 24 fps.'
    scene.render.fps = 24
    scene.frame_start, scene.frame_end = 1, 66
    for at, label in [(START, 'Reach'), (18, 'Gather'), (33, 'Sweep'), (48, 'Sit'), (55, 'Rest')]:
        scene.timeline_markers.new(label, frame=at)
    scene.frame_set(1)
    studio.save(out / 'Sit.blend', root)
