"""Profile 05 · replay and verify the five editable neutral heads against C+."""
from pathlib import Path

import bpy
import numpy as np

from .check import (HEAD, LID, BODY, check_drivers, check_embedded, check_shape,
                    original_keys, topology, triangles)
from .orbit import apply_preset, install, NAME
from .profile import build as sculpt, CONTROLS, PRESETS, world_points

OPTIONS = {"C+": "弦月 · 前送", "04": "Profile 04", "A": "清棱", "B": "柔弧", "C": "弦月"}


def opened(path, *, profile04=False):
    bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False)
    assert Path(bpy.data.filepath) == path and len(bpy.data.scenes) == 1
    s = bpy.context.scene
    if profile04:
        s.frame_set(21)
    assert s.frame_current == 21
    check_embedded()
    h = s.objects[HEAD]
    assert h["中脸微收"] == h["颊颌微收"] == .75
    return s.objects[HEAD], s.objects[LID], s.objects[BODY]


def snapshot(objects):
    return tuple(world_points(ob) for ob in objects)


def matches(objects, reference):
    for obj, points in zip(objects, reference, strict=True):
        assert np.array_equal(world_points(obj), points), obj.name


def verify(code, objects, expected):
    head, lid, _ = objects
    values = PRESETS["C" if code == "C+" else code]
    assert np.allclose([head[k] for k in CONTROLS], values, rtol=0, atol=1e-7)
    assert abs(head[NAME] - (5/6 if code == "C+" else 0)) < 1e-7
    check_drivers(head, lid, True)
    matches(objects, expected[code])


def build(inputs, out):
    objects = opened(inputs["profile04"], profile04=True)
    old = snapshot(objects)
    fixed = triangles(objects[0])
    old_keys = original_keys(objects[0], 69)
    sculpt(bpy.context.scene, {"preset": "C"})
    head, lid, _ = objects
    install(head, lid)
    assert len(head.data.shape_keys.key_blocks) == 83 and original_keys(head, 69) == old_keys
    expected = {}
    for code in OPTIONS:
        apply_preset(head, code)
        check_drivers(head, lid, True)
        check_shape(code, objects, old, fixed)
        expected[code] = snapshot(objects)
    assert all(np.array_equal(a, b) for a, b in zip(expected["04"], old, strict=True)), "04 reset"
    assert len({p[0].tobytes() for p in expected.values()}) == len(OPTIONS)
    layout = [topology(ob) for ob in objects]
    keys = [original_keys(ob, len(ob.data.shape_keys.key_blocks)) for ob in (head, lid)]

    objects = opened(inputs["crescent"])
    assert [topology(ob) for ob in objects] == layout
    assert [original_keys(ob, len(ob.data.shape_keys.key_blocks)) for ob in objects[:2]] == keys
    verify("C+", objects, expected)
    for code, name in OPTIONS.items():
        apply_preset(objects[0], code)
        verify(code, objects, expected)
        scene = bpy.context.scene
        scene.name = f"月月 | {code} · {name}"
        scene["study"] = f"{code} · {name} · 第 21 帧静态编辑副本"
        bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{code}.blend"), compress=True, copy=True)
    apply_preset(objects[0], "C+")
    verify("C+", objects, expected)
    for code in OPTIONS:
        verify(code, opened(out / f"{code}.blend"), expected)
        print(f"Verified {code}: {OPTIONS[code]}")
