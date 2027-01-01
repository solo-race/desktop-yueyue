"""Create just one editable study file from 4D. Run from Blender 5.3.x."""
import bpy
import numpy as np
from .model import load, digest, chain, SIDES, update
from .support import cuts
from .surface import sculpt, write_points
from .cap import root
from .girdle import mechanism
from .shoulder import shoulder
from .elbow import elbow, wrist
from .forward import forward
from .studio import studio, MATTE
from .poses import Pose, TESTS
from .reach import pose as cross
from .reach import contacts
from .protected import Guard, window


def capture(body,master):
    actor=Pose(body,master=master)
    assert len(actor.p) == 22357
    shapes={'A':actor.base}
    for key,theta in TESTS.items():
        shapes[key]=actor.test(*theta)
    shapes['cross']=cross(actor)
    hits = contacts(actor)
    for s, tag in SIDES.items():
        for digit in ("middle", "ring"):
            assert 0 < hits[tag[-1]]["digits"][digit]["distance"] < 1
    actor.reset()
    for block in (actor.rig,body.data.shape_keys):
        assert all(fc.driver.is_valid for fc in block.animation_data.drivers)
    return shapes


def build(inputs, out):
    path = out / "Yueyue-arm-J2-2.blend"
    guard = Guard(Pose(load(inputs["vesper-4d"])))
    body = load(inputs["vesper-4d"])
    rig=body.parent
    master={s:chain(rig,s) for s in SIDES}
    p=cuts(body)
    q=root(body,p,sculpt(body,p))
    write_points(body,p,q)
    mechanism(rig)
    fields=shoulder(body,p)
    elbow(body)
    wrist(body)
    forward(body,p,fields)
    before=capture(body,master)
    studio(body,p)
    body.active_shape_key_index=0
    # Clean first view; with overlays on, pose the existing controls,
    # not the driven links superimposed on them.
    rig.hide_set(False)
    rig.data.collections["J2 | shoulder rhythm"].is_visible=False
    rig.show_in_front=True
    bpy.context.view_layer.objects.active=rig
    rig.select_set(True)
    for b in rig.pose.bones:
        b.select = b.name == "upperarm.l"
    rig.data.bones.active=rig.data.bones["upperarm.l"]
    rig['J2 | pose controls']='FK (quaternion): upperarm.l/.r, forearm.l/.r. J2 links and shape keys are driven.'
    update()
    assert not path.exists()
    ok=bpy.ops.wm.save_as_mainfile(filepath=str(path),copy=True,compress=True,relative_remap=True)
    assert ok=={'FINISHED'}
    body=load(path)
    assert body.modifiers[MATTE].show_viewport
    window(body)
    print("Guard", guard.check(Pose(body)))
    after=capture(body,master)
    for key in before:
        d=np.max(np.linalg.norm(after[key]-before[key],axis=1))
        print('RELOAD',key,d,'mm')
        assert d<.002
    print('STUDY',path.name,digest(path))
