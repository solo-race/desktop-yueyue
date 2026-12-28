"""Small two-look reading proof; never a packable sprite manifest."""
from contextlib import contextmanager
import hashlib
import json

import bpy
import numpy as np

from crescent.check import LIDS, LIP_TOP
from reed.atlas import projection
from reed.stage import _world
from reed.surface import read_points
from .desk import _contact, _render
from .reaction_play import _still


def _timeline(clips):
    for tick in (44, 84):
        for side in (-1, 1):
            key = f'Bookmark:{tick}:{side}'
            for j in (*range(6), 14, 15, 16, 34, 35, 43, 44, 45, 61):
                yield key, j, clips[key][j]
            for j in (9, 50, 51, 52, 60, 61, 62):
                yield key+':Shake', j, clips[key+':Shake'][j]


def _anchors(stage, g, c):
    screen = projection(stage.scene)
    head = _world(stage.face)
    a, b = stage.seam.T
    body = read_points(stage.parts[stage.body][0].vertices)*1000
    assert np.linalg.norm(head[a]-body[b], axis=1).max() < .001

    def rect(ids):
        p = screen(head[list(ids)])
        return np.r_[np.floor(p.min(0)), np.ceil(p.max(0))].astype(int).tolist()

    def point(p):
        return screen(p).round(3).tolist()

    shoulders = point(g.chest(np.array([0., 28., 1307.2])))
    wrists = [point(g.frames[s][0]) for s in (-1, 1)]
    # This seam includes the sleeves AND whatever passes in front of them.
    # A second layer of alpha over a held sleeve cannot undo an occlusion.
    x, y = round(shoulders[0])-86, round(shoulders[1])-18
    slot = [x, y, 216, 121]
    digest = hashlib.sha256()
    for ob, (mesh, _) in stage.parts.items():
        if ob in stage.sleeves or 'motion_group' in ob or ob == stage.body:
            p = read_points(mesh.vertices)
            digest.update(p)
            if ob in stage.sleeves:
                projected = screen(p*1000)
                assert np.all(projected >= [x+4, y+4]) and np.all(projected < [x+212, y+117])
    record = dict(page=c.tick, head=[c.yaw, c.nod, c.roll], gaze=c.gaze, expression=vars(c.face),
                  shoulders=shoulders, wrists=wrists, neck=rect(a), eyes=rect(LIDS),
                  mouth=rect(LIP_TOP), slot=slot)
    return record, digest.digest()


def _slot(scene, path):
    # Fixed camera-space origin and halo: moving the Cycles border with
    # the shoulder changes filtered colours even at the same world point.
    x, y, w, h = 68, 232, 266, 200
    r = scene.render
    r.use_border = r.use_crop_to_border = True
    r.border_min_x, r.border_max_x = (x+.01)/432, (x+w+.01)/432
    r.border_min_y, r.border_max_y = (576-y-h+.01)/576, (576-y+.01)/576
    scene.cycles.samples = 8
    _render(scene, path, (w, h))


@contextmanager
def _arms(sleeves):
    # Same visibility test as reaction_play._pairs. Leave the fitted mesh,
    # pose, face, rig, lights and all sources on disk alone.
    try:
        for ob in sleeves:
            ob.hide_render = True
        yield
    finally:
        for ob in sleeves:
            ob.hide_render = False


def sample(out, stage, clips, params, evaluate, rig, control):
    out.mkdir(parents=True)
    scene = stage.scene
    sleeves = [scene.objects['Stage | '+ob.name] for ob in stage.sleeves]
    assert len(sleeves) == 18 and not any(o.hide_render for o in sleeves)
    frames = list(_timeline(clips))
    records, donors, contacts = {}, {}, {}
    for _, _, i in frames:
        if i in records:
            continue
        shot = params[i]
        g, _, _ = evaluate(shot)
        bpy.context.view_layer.update()
        assert abs(scene.camera.data.ortho_scale-2.12) < 1e-6
        record, geometry = _anchors(stage, g, shot.c)
        page = record['page']
        key = page, *record['head']
        donor, mesh = donors.setdefault(key, (i, geometry))
        assert geometry == mesh
        first = contacts.setdefault(page, i)
        records[i] = dict(record, donor=donor)
        assert records[first]['wrists'] == record['wrists']
        with _arms(sleeves):
            r = scene.render
            r.use_border = r.use_crop_to_border = False
            path = out / f'{i}.png'
            if control:
                _still(scene, path, 432, 576, 8, True, True)
            elif donor == i:
                _slot(scene, path)
    # Finish every 8-sample pose before switching to 16-sample plates.
    # Interleaving them changes the following pose's silhouette coverage.
    scene.cycles.samples = 16
    for page, first in contacts.items():
        _, take, _ = evaluate(params[first], book_plate=True)
        with _arms(sleeves):
            _contact(take, out / f'book-{page}.png')
    print(f'{len(records)} poses · {len(donors)} slots · {len(contacts)} plates', flush=True)
    (out / 'timeline.json').write_text(json.dumps(dict(rig=rig, frames=frames, poses=records)))
