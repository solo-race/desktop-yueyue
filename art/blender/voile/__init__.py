"""Assemble the standing Moonfall / Voile study on the selected Profile 04."""
from collections import Counter
from hashlib import sha256
from math import radians
from pathlib import Path

import bpy
from mathutils import Quaternion

from . import crown, curtains, fall, silver
from .weave import Weave

HAIR = "YUEYUE  |  Moonfall hair"
HAIR_SHA = "29af168d23380865905a7fec4e2c38d92ba2510e14ad2d0782d7c5d8cbcddf80"
HEAD_SHA = "11798526420463d3f65f37164a335493c04b2370d9b9216f0830a1879e78818d"


def portrait_view():
    # Frame the head on first open; leave the K1 camera and wearer untouched.
    for area in bpy.context.screen.areas:
        if area.type != 'VIEW_3D':
            continue
        space = area.spaces.active
        view = space.region_3d
        view.view_location = (.00151334, .024, 1.595)
        view.view_distance = .94
        view.view_rotation = (Quaternion((0, 0, 1), radians(26))
                              @ Quaternion((1, 0, 0), radians(86)))
        view.view_perspective = "ORTHO"
        space.overlay.show_overlays = False
        space.shading.color_type = 'MATERIAL'


def assemble(scene, source):
    if (sha256(source.read_bytes()).hexdigest() != HAIR_SHA
            or sha256(Path(bpy.data.filepath).read_bytes()).hexdigest() != HEAD_SHA):
        raise ValueError("Use the archived Moonfall and the selected Profile 04 (taper01)")
    head = scene.objects["Gunner.Head"]
    assert head["中脸微收"] == head["颊颌微收"] == .75
    assert head.data.shape_keys.key_blocks["Yueyue · 颞颧连续弧"].value == 1
    with bpy.data.libraries.load(str(source), link=False) as (_, dst):
        dst.collections = [HAIR]
    hair, = dst.collections
    scene.collection.children.link(hair)
    bpy.context.view_layer.update()
    loom = Weave(hair, head, silver.palette())
    crown.dress(loom)
    curtains.dress(loom)
    fall.dress(loom)
    assert len(loom.original) == 61 and loom.done.issuperset(loom.original)
    bpy.context.view_layer.update()
    meshes = [o for o in hair.all_objects if o.type == "MESH"]
    assert {o.name for o in meshes} == loom.done
    portrait_view()
    return {"hair_source": HAIR_SHA, "head": HEAD_SHA,
            "parts": dict(Counter(o["motion_group"] for o in meshes)),
            "finishes": dict(Counter(o.active_material.name for o in meshes)),
            "meshes": len(meshes), "vertices": sum(len(o.data.vertices) for o in meshes)}


def build(inputs, out):
    from .check_fit import check
    from .export_hair import export

    head = inputs["profile04"]
    hair = inputs["moonfall"]
    candidate = out / "Voile-fit.blend"
    bpy.ops.wm.open_mainfile(filepath=str(head), use_scripts=False)
    assert Path(bpy.data.filepath) == head and not bpy.data.libraries
    print(assemble(bpy.context.scene, hair))
    bpy.ops.wm.save_as_mainfile(filepath=str(candidate), compress=True, copy=True)
    bpy.ops.wm.open_mainfile(filepath=str(candidate), use_scripts=False)
    check(head, hair)
    # The fit check reopens both original files; export the fitted copy only.
    bpy.ops.wm.open_mainfile(filepath=str(candidate), use_scripts=False)
    assert Path(bpy.data.filepath) == candidate
    export(out / "Moonfall-Voile.blend")
