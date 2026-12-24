"""Desk take, in the same millimetre frame and 60 Hz clock as the seated seam."""
from math import radians

import bpy
from mathutils import Vector
import numpy as np

from lune.recipe.form import ease
from .layout import LAYOUT


# Re-stage the actual collections, not the frozen studies. Centre the home
# keys between the hands; turn the display towards her across the far corner.
POSITIONS = {
    **LAYOUT['read'],
    'Keyboard': (-84, -360, 735), 'Mouse': (-348, -332, 735),
    'Monitor': (290, -855, 735), 'Tower': (380, -738, 0),
}
ITEMS = {'Book': ('Book', 'Volume'), 'Computer': ('Keyboard', 'Mouse', 'Monitor', 'Tower')}


def slide(sit, reach=0):
    """Forward clearance for standing skirt, lap and fingers, in that order."""
    return 420*ease(76, 40, sit) + 180*ease(36, 20, reach)


class Table:
    def __init__(self, stage, inputs):
        self.groups = {}
        for name in POSITIONS:
            label = 'Vesper | '+name
            with bpy.data.libraries.load(str(inputs['vesper-'+name.lower()]), link=False) as (_, assets):
                assets.collections = [label]
            group, = assets.collections
            stage.scene.collection.children.link(group)
            self.groups[name] = group
        self.root('Monitor').rotation_euler.z = radians(19)
        self.show(None)

    def root(self, name):
        group = self.groups[name]
        return group.objects[group.name]

    def marker(self, name, key):
        point, = (ob for ob in self.groups[name].objects if ob.get('contact') == key)
        return np.array(point.matrix_world.translation)*1000

    def show(self, item, away=0., *, chair=False):
        extras = () if item in (None, 'Desk') else ITEMS[item]
        for name, group in self.groups.items():
            if name == 'Chair':
                group.hide_render = not chair
                continue
            x, y, z = POSITIONS[name]
            self.root(name).location = Vector((x, y-away, z))*.001
            group.hide_render = not (item and (name == 'Desk' or name in extras))
        bpy.context.view_layer.update()


def schedule():
    """Unique interior samples only. Endpoints are references in the player."""
    clips, frames = {}, []
    for name, start, stop in (('BookReach', 2, 60), ('ComputerReach', 2, 60),
                              ('TurnPage', 0, 120), ('Type', 0, 96),
                              ('Review', 2, 84), ('Stretch', 2, 180)):
        first = len(frames)
        frames.extend((name, tick) for tick in range(start, stop, 2))
        clips[name] = list(range(first, len(frames)))
    return clips, frames
