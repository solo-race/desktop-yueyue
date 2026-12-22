"""Transient floor sit for the front orthographic sprite, in metres at frame 21."""

from functools import partial
from math import cos, pi, sin

import bpy
from mathutils import Matrix, Vector
import numpy as np

from lune.recipe.form import ease, mesh_mm


def leg(p, t, side):
    # The shoe and the stocking share one ankle and one knee. Keep the solid
    # heel and toe rigid; feather only over the two joints of the fitted leg.
    ankle = np.array([side*.077, .024, .070])
    knee = np.array([side*.083, -.019, .477])
    yaw = Matrix.Rotation(.615*t, 3, 'Z')
    shoe = np.array(yaw @ Matrix.Rotation(-.23*t, 3, 'X'))
    shin = np.array(yaw @ Matrix.Rotation(-.99*t, 3, 'X'))
    thigh = np.array(Matrix.Rotation(.24*t, 3, 'Z') @ Matrix.Rotation(-2.08*t, 3, 'X'))
    v = p - ankle
    q = v @ shoe.T + ankle + [.129*t, -.691*t, .743*t + .06*sin(.23*t)]
    q += ease(.11, .175, p[:, 2:3]) * ((v - [0, -.029, .046]) @ (shin-shoe).T)
    q += ease(.417, .538, p[:, 2:3]) * ((p-knee) @ (thigh-shin).T)
    return q


def drape(p, t):
    # Spread the three tiers at the sides, lift the front over the knees,
    # and let the scalloped lower edge fall back towards the shoes.
    x, y, z = p.T
    d = np.clip((1.084-z)/.699, 0, 1)
    front = ease(.23, .78, -y/np.hypot(x, y))
    q = p.copy()
    q[:, 0] = x*(1+.31*d) - .032*d*front
    q[:, 1] = y*(1+(.38+.89*front)*d)
    q[:, 2] = 1.084-.357*d + front*(.287*d+.135*np.sin(pi*d)-.178*d**5)
    return p + t*(q-p)


def lining(p, t):
    # A return cut from the same petal hem keeps the space behind the shins covered.
    x, y, z = p.T
    d = (.737-z)/.355
    return np.column_stack((x*.945, y*.56-.332*t*t, .737+.33*t-d*(.355-.036*t)))


def support(p, t):
    x, _, z = p.T
    w = ease(.25, .36, np.abs(x))*ease(1.25, .949, z)*t*t
    return p + np.column_stack((np.sign(x)*w*.034, -w*.224, -w*.049))


def gather(p, t):
    return p + np.maximum(0, .99-p[:, 2:3])*t*t*[0, .31, .68]


def fitted_meshes(scene):
    # Hide the remaining standing thigh inside the skirt. Work only with
    # evaluated copies below: do not edit the rig, shape keys or fit controls.
    body = scene.objects['BaseMesh']
    mask = body.modifiers['Lune | static fitting']
    mask.show_viewport = False
    points, _ = mesh_mm(body)
    hidden = np.flatnonzero((points[:, 2] < 825) & (abs(points[:, 0]) < 220))
    body.vertex_groups[mask.vertex_group].add(hidden.tolist(), 1., 'REPLACE')
    mask.show_viewport = True
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    for ob in list(scene.objects):
        if ob.type != 'MESH':
            continue
        if ob.name.startswith('Lune | '):
            warp = partial(leg, side=1 if ob.name.endswith('.L') else -1)
        elif ob.name in ('I • pressed sunray', 'II • tucked cascade', 'III • petal hem'):
            warp = drape
        elif ob.name.startswith(('BaseMesh', 'Wrist', 'Bias bishop')):
            warp = support
        elif ob.name.startswith('MF |') and min((ob.matrix_world @ Vector(v)).z for v in ob.bound_box) < .91:
            warp = gather
        else:
            continue
        mesh = bpy.data.meshes.new_from_object(ob.evaluated_get(graph),
                                               preserve_all_data_layers=True, depsgraph=graph)
        mesh.transform(ob.matrix_world)
        ob.hide_render = True
        xyz = np.empty(3*len(mesh.vertices), dtype='f')
        mesh.vertices.foreach_get('co', xyz)
        p = xyz.reshape(-1, 3).astype(float)
        scene.collection.objects.link(bpy.data.objects.new('Sit | '+ob.name, mesh))
        yield mesh, p, warp, ob.name.startswith(('Lune | lift.', 'Lune | waist.'))
        if ob.name == 'III • petal hem':
            under = mesh.copy()
            scene.collection.objects.link(bpy.data.objects.new('Sit | lining', under))
            yield under, p, lining, False


def sit(scene):
    meshes = list(fitted_meshes(scene))
    lights = [(ob, ob.location.copy()) for ob in bpy.data.collections['Lune | bounce'].objects]
    for step in range(1, 9):
        t = step/8
        angle = .146*t
        up = np.array([0, sin(angle), cos(angle)])
        floor = np.inf
        for mesh, p, warp, sole in meshes:
            q = warp(p, t)
            if sole:
                floor = min(floor, (q @ up).min())
            mesh.vertices.foreach_set('co', q.astype('f').ravel())
            mesh.update()
        for ob, origin in lights:
            ob.location = origin + Vector((.129, -.691, .743))*t
        # Keep the projected sole on row 537 as the view tips towards the lap.
        camera = scene.camera
        height = floor + (537-288)*camera.data.ortho_scale/576
        camera.rotation_euler = (pi/2-angle, 0, 0)
        camera.location = (0, -5*cos(angle)+height*sin(angle), 5*sin(angle)+height*cos(angle))
        bpy.context.view_layer.update()
        yield step
