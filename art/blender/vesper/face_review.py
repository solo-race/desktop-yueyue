"""One still of the selected face in the Vesper light and fixed study pose."""
import bpy
from mathutils import Vector

from .desktop import prepare, rest_camera
from .faces import pose_face
from .studio import still


def portrait(model, folder, label, quarter=False):
    name = label + ('-3Q' if quarter else '')
    if (folder / (name + '.png')).exists():
        raise FileExistsError(name)
    stage = prepare(model)
    if label != 'Vesper':
        pose_face(stage.scene, label)
    stage.pose()
    rest_camera(stage, float(quarter))
    scene = stage.scene
    cam = scene.camera
    # A fixed 72 × 96 logical pixel window at 15×, not a fit to the face.
    cam.data.ortho_scale *= (96 / 576) * (17 / 8)
    cam.location = Vector((.0015, -.044, 1.668)) + cam.rotation_euler.to_matrix() @ Vector((0, 0, 5))
    scene.render.resolution_x, scene.render.resolution_y = 1080, 1440
    bpy.context.view_layer.update()
    return still(scene, folder, name, 24)
