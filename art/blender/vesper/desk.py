"""One absolute Vesper take shared by the contact checks and sprite export."""
from hashlib import sha256

import bpy
import numpy as np

from reed import atlas
from . import desktop
from .reading import Reading
from .stretch import stretch
from .study import Rig
from .typing import Typing
from .workbench import POSITIONS, Table, schedule, slide


class Take:
    def __init__(self, inputs):
        self.stage = stage = desktop.prepare(inputs['vesper-yueyue'])
        self.rig = Rig(stage)
        self.actor = [o for o in stage.scene.objects
                      if o.type == 'MESH' and not o.hide_render]
        self.table = Table(stage, inputs)
        self.read = Reading(self.rig, self.table)
        self.type = Typing(self.rig, self.table)

    def pose(self, clip, tick):
        """Pose the character and the moving parts. Visibility is a separate pass."""
        reach = tick if clip.endswith('Reach') else 60
        self.away = slide(1) if clip == 'Stretch' else slide(90, reach)
        if clip in ('BookReach', 'TurnPage'):
            self.item = 'Book'
            g = self.read.pose(tick if clip == 'TurnPage' else 0, reach)
        elif clip in ('ComputerReach', 'Type', 'Review'):
            self.item = 'Computer'
            g = self.type.pose({'ComputerReach': 0, 'Type': tick, 'Review': 288+tick}[clip], reach)
        elif clip == 'Stretch':
            self.item = None
            g = stretch(self.rig, tick)
        else:
            raise ValueError(clip)
        desktop.rest_camera(self.stage)
        return g


def _render(scene, path, size):
    scene.render.filepath = str(path)
    if bpy.ops.render.render(write_still=True) != {'FINISHED'}:
        raise RuntimeError(f'未完成桌前渲染：{path}')
    alpha = atlas._alpha(path, size)
    if not np.any(alpha):
        raise ValueError(f'桌前图层为空：{path}')
    return alpha


def _plates(take, out):
    # Same lens and millimetres per pixel. Pad the original frame by (104,32)
    # on each side; all projected anchors stay in the body coordinate system.
    take.pose('BookReach', 0)
    scene = take.stage.scene
    cam, r = scene.camera.data, scene.render
    screen = atlas.projection(scene)
    scale = cam.ortho_scale
    hashes = {}
    try:
        for ob in take.actor:
            ob.hide_render = True
        r.resolution_x = r.resolution_y = 640
        cam.ortho_scale = scale*640/576
        r.use_border = r.use_crop_to_border = False
        for item in ('Desk', 'Book', 'Computer'):
            take.table.show(item)
            path = out / f'{item}.png'
            alpha = _render(scene, path, (640, 640))
            if np.any(alpha[[0, -1]]) or np.any(alpha[:, [0, -1]]):
                raise ValueError(f'桌具超出画布：{item}')
            hashes[item] = sha256(path.read_bytes()).hexdigest()
    finally:
        for ob in take.actor:
            ob.hide_render = False
        r.resolution_x, r.resolution_y = 432, 576
        cam.ortho_scale = scale
        take.table.show(None)

    def pair(x, y, z):
        points = np.array([(i, j, z) for j in (-y, y) for i in (-x, x)])
        return screen(points+POSITIONS['Desk']).round(3).tolist()

    def anchor(name, key):
        return screen(take.table.marker(name, key)).round(3).tolist()

    retreat = screen(np.array([0, -600, 0])) - screen(np.zeros(3))
    return dict(sha256=hashes, slide=retreat.round(5).tolist(),
                legs=pair(697, 309, 0), rail=pair(669, 271, 561),
                top=anchor('Desk', 'top'), book=anchor('Book', 'read'),
                computer=anchor('Monitor', 'screen'))


def _contact(take, path):
    # The page crosses both hands. A holdout puts the actual fingers in front
    # of the page or behind it per pixel, without cutting the detachable body.
    scene = take.stage.scene
    r = scene.render
    x, y, w, h = 96, 304, 208, 80
    r.use_border = r.use_crop_to_border = True
    r.border_min_x, r.border_max_x = (x+.01)/432, (x+w+.01)/432
    r.border_min_y, r.border_max_y = (576-y-h+.01)/576, (576-y+.01)/576
    try:
        for ob in take.actor:
            ob.is_holdout = True
        take.table.show(take.item)
        _render(scene, path, (w, h))
    finally:
        for ob in take.actor:
            ob.is_holdout = False
        take.table.show(None)


def sprites(inputs, out):
    take = Take(inputs)

    def layers():
        return {'desk': _plates(take, out)}

    def draw(index, args, hold=None):
        g = take.pose(*args)
        # The seated waist projects left of the feet, especially as the
        # shoulders turn across the book. Keep the full opaque inset there.
        pose = atlas.capture(take.stage, g, out, index, walking=False,
                             waist_x=192 if take.item else 216, hold=hold)
        pose['contact'] = bool(take.away == 0)
        if pose['contact'] and hold != 'pose':
            _contact(take, out / f'{index}-contact.png')
        return pose

    return *schedule(), draw, layers
