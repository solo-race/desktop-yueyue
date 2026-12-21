"""Reopen and verify the isolated hair collection. Never export the wearer."""
from hashlib import sha256
from math import radians
from pathlib import Path

import bpy
from mathutils import Quaternion

from . import HAIR
from .signature import semantic_hash

SELECTED = "578596c02087d289151194e6f6dcc98560e212ce9d7a59ce96238cf35a191149"
STAGE = "Moonfall | Voile"


def verify(expected):
    assert len(bpy.data.scenes) == 1 and bpy.context.scene.name == STAGE
    hair = bpy.data.collections[HAIR]
    assert set(hair.all_objects) == set(bpy.data.objects)
    assert len(bpy.data.objects) == 103 and len(bpy.data.meshes) == 92
    assert {m.name for m in bpy.data.materials} == {
        "Voile / " + key for key in ("under", "shadow", "body", "pearl", "glint")
    } | {"Moonfall / midnight grosgrain"}
    assert list(bpy.data.node_groups.keys()) == ["Voile | brushed moon silver"]
    assert not any(i.packed_files or i.source != "VIEWER" for i in bpy.data.images)
    assert not any((bpy.data.armatures, bpy.data.actions, bpy.data.libraries, bpy.data.texts,
                    bpy.data.cameras, bpy.data.lights))
    assert semantic_hash(bpy.context.scene) == expected


def export(path):
    if path.exists() or path.suffix.lower() != ".blend":
        raise ValueError("Pass a fresh .blend output")
    source = Path(bpy.data.filepath)
    assert "Gunner.Head" in bpy.context.scene.objects
    stage = bpy.data.scenes.new(STAGE)
    stage.collection.children.link(bpy.data.collections[HAIR])
    bpy.context.window.scene = stage
    bpy.context.view_layer.update()
    expected = semantic_hash(stage)
    assert expected == SELECTED, f"Voile signature differs: {expected}"

    # Serialize the new scene and its transitive dependencies only. Reopen it
    # before setting up the startup view to exclude K1 images and orphans.
    stage["assembly_sha256"] = sha256(source.read_bytes()).hexdigest()
    stage["pose"] = "Moonfall standing rest; Profile 04. Z up, -Y front, metres."
    bpy.data.libraries.write(str(path), {stage}, compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            space = area.spaces.active
            region = space.region_3d
            region.view_location = (.0015, .08, 1.206)
            region.view_distance = 2.23
            region.view_rotation = (Quaternion((0, 0, 1), radians(25))
                                    @ Quaternion((1, 0, 0), radians(86)))
            region.view_perspective = "ORTHO"
            space.overlay.show_overlays = False
            space.shading.color_type = "MATERIAL"
    bpy.context.view_layer.update()
    verify(expected)
    bpy.context.preferences.filepaths.file_preview_type = "NONE"
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False)
    verify(expected)
    print("Reopened hair-only file; 92 meshes, 11 empties, 6 finishes. Semantic SHA-256:", expected)
    print("Archive SHA-256:", sha256(path.read_bytes()).hexdigest())
