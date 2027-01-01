"""Local arm-joint study: scene IO, units (world mm), immutable inputs."""
from pathlib import Path
from hashlib import sha256
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

SIDES = {1: ".l", -1: ".r"}
ARM = ("shoulder", "upperarm", "forearm", "hand")


def digest(path):
    with path.open('rb') as f:
        h = sha256()
        for block in iter(lambda: f.read(2**20), b''):
            h.update(block)
        return h.hexdigest()


def load(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    assert scene.frame_current == 21
    return scene.objects["BaseMesh"]


def arr(seq, attr, n=3, dtype='f'):
    a = np.empty(len(seq)*n, dtype)
    seq.foreach_get(attr,a)
    return a.reshape(-1,n)


def world(ob, p=None):
    m = np.asarray(ob.matrix_world, float)
    if p is None:
        p = arr(ob.data.vertices, 'co')
    return (np.asarray(p) @ m[:3,:3].T + m[:3,3])*1000


def local(ob, p):
    m = np.asarray(ob.matrix_world.inverted(), float)
    return (np.asarray(p)*.001) @ m[:3,:3].T + m[:3,3]


def live(ob):
    return ob.evaluated_get(bpy.context.evaluated_depsgraph_get())


def update():
    bpy.context.view_layer.update()


def triangles(mesh):
    return arr(mesh.loop_triangles,'vertices',3,'i')


def bvh(p, f):
    return BVHTree.FromPolygons(p.tolist(),f.tolist(),all_triangles=True)


def unit(v):
    return v / np.linalg.norm(v,axis=-1,keepdims=True)


def names(s):
    return [n+SIDES[s] for n in ARM]


def chain(rig,s,rest=False):
    return world(rig, [rig.data.bones[k].head_local if rest else rig.pose.bones[k].head
                       for k in names(s)])
