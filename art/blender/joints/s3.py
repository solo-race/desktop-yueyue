"""Save an editable study, not a baked action. Blender 5.3.x, from the repo root."""
import json
import bpy
import numpy as np
from .model import load, digest, update, SIDES
from .poses import Pose, aim, vectors
from .protected import Guard, window
from .reach import pose as cross
from .rhythm import fit
from .mantle import solve
from .weave import refine
from .torsion import install
from .fan import pay_out
from .relay import bind, ease


def open_ui(file):
    ok = bpy.ops.wm.open_mainfile(filepath=str(file), load_ui=True, use_scripts=False)
    assert ok == {'FINISHED'}
    update()
    scene = bpy.context.scene
    body = scene.objects['BaseMesh']
    rig = body.parent
    window(body)
    assert scene.frame_current == 21 and not bpy.data.actions and not bpy.data.libraries
    assert not body.active_shape_key_index
    assert bpy.context.view_layer.objects.active == rig and rig.data.bones.active.name == 'upperarm.l'
    assert [b.name for b in rig.pose.bones if b.select] == ['upperarm.l']
    assert not rig.data.collections['J2 | shoulder rhythm'].is_visible
    for area in bpy.context.screen.areas:
        if area.type == 'VIEW_3D':
            v = area.spaces.active
            assert v.camera == scene.camera and v.region_3d.view_perspective == 'CAMERA'
            assert not v.overlay.show_overlays and v.shading.type == 'SOLID'
    return body


def flags(body):
    return {m.name:(m.show_viewport, m.show_render) for m in body.modifiers if m.type=='MASK'}


def snapshot(a):
    tests = {'A': a.reset()}
    for e in (6, 13.3, 29, 45, 69, 90, 107, 117, 129, 150, 168):
        tests[str(e)] = a.test(e,19)
    for f in (45,84,110):
        tests['flex'+str(f)] = a.test(42,f)
    for e in (45,103,126):
        angle = np.deg2rad(e)
        for s in SIDES:
            u = vectors(a.initial[s])[0]
            r = aim(u, [0.,-np.sin(angle),-np.cos(angle)])
            a.apply(s,r,r)
        tests['reach'+str(e)] = a.read()
    tests['cross'] = cross(a)
    a.reset()
    for data in (a.rig, a.body.data.shape_keys):
        for fc in data.animation_data.drivers:
            d = fc.driver
            assert d.is_valid and not fc.mute, fc.data_path
            if 'J2' in fc.data_path or 'S3' in fc.data_path:
                assert d.is_simple_expression, fc.data_path
    return tests


def build(inputs, out):
    base = Pose(load(inputs["vesper-4d"]))
    master = base.initial
    guard = Guard(base)
    body = open_ui(inputs["arm-j2-review"])
    mask = flags(body)
    a = refine(fit(body, master, solve))
    # Check original 4D channel protection before introducing the four
    # rigid child bones. The final file is checked independently vs J2-2.
    guarded = guard.check(a)
    a = ease(bind(pay_out(install(a))))
    before = snapshot(a)
    for name, (viewport, render) in mask.items():
        m = body.modifiers[name]
        m.show_viewport, m.show_render = viewport, render
    body.active_shape_key_index = 0
    update()
    window(body)
    target = out / "Yueyue-shoulder-S3.blend"
    assert not target.exists()
    ok = bpy.ops.wm.save_as_mainfile(filepath=str(target), copy=True, compress=True, relative_remap=True)
    assert ok == {'FINISHED'}
    body = open_ui(target)
    assert flags(body) == mask
    a = Pose(body, master=master)
    after = snapshot(a)
    err = {k:np.linalg.norm(v-after[k],axis=1).max() for k,v in before.items()}
    assert max(err.values()) < .002, err
    from hashlib import sha256
    fingerprints = {k:sha256(x.astype('<f8').tobytes()).hexdigest() for k,x in after.items()}
    h = digest(target)
    report = dict(sha256=h, source=digest(inputs["arm-j2-review"]), version=bpy.app.version_string,
               original_guard_before_roll=guarded, reload_mm=err, evaluated_mm_hashes=fingerprints,
               vertex_count=len(a.p), bones=len(a.bones), mask=mask)
    assert len(a.p) == len(body.data.vertices) == 23796
    (out / "build.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print('FK save/reload:',len(err),'poses, peak error',max(err.values()),'mm')
    print('STUDY',target.name,h)
