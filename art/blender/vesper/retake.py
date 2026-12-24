"""Rehearse on the selected Vesper figures, separately from the model recipe."""
import json

import bpy

from reed.stage import _world
from . import check, motion, review


def build(inputs, out):
    motion.bake(inputs['vesper-yueyue'], inputs['vesper-chair'], out / 'Sit.blend')


def verify(inputs, out):
    hands, _ = check.crown(review.reopen(inputs['vesper-yueyue'], 'Yueyue'))
    review.reopen(inputs['vesper-rest'], 'Rest')
    rest = {name: _world(ob) for name, ob in check.meshes().items()}
    sit = out / 'Sit.blend'
    result = check.gesture(review.reopen(sit), hands, rest)
    report = dict(units='mm', blender=bpy.app.version_string, Sit=result, stills=[])
    folder = out.joinpath('preview')
    folder.mkdir()
    review.sequence(sit, hands, folder, report)
    (out / 'sit.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
