"""Reed-Shoulder：从私有 Cove 构建候选，再以独立 Blender 进程重开验证。"""

from hashlib import sha256
import json

import bpy
import numpy as np

from .hair import adjust, tips, veil
from .snapshot import OFF, ON, cove_signature, signature
from .surface import HEAD, frame, geometry, necks, points, shade
from .validation import (check_blink, check_sweep, collisions, cross_fit, seam, settings,
                         shoulder, surface_check)

NAME='Crescent-Arc-Reed-Shoulder.blend'
CRESCENT = '00a0d5e91ed57814825d720c516da08f7f420062073f698f9fde7d9fa116ad02'
GUIDE = """月月｜弧 · 芦苇 · 避肩   /   私有建模候选，不分发。
第 21 帧，F12 起始视角为 −42°。切换相机可看 front / side / left 等。
选 Gunner.Head → 物体属性 → 自定义属性。保留 01–11 为 1。
12 短颈   头权重带动，头发双插座同步下移。约缩短正面可见颈长的 5%，不是整头缩放。
13 颈线   头、身体、法线导引共用轮廓，收顺正面左右颈边。
14 颏下   调整下巴底面和喉部连接。
15 垂绢   使用左右鬓帘及耳侧细束遮挡。中间行程有绕耳修正。
16 分梢   调整 11 的末端走向，随 11 的权重生效。
17 耳后   同一后颈色场跨越皮肤和颈部材质，颈部仅限相机光线。
12–17 全 1 为芦苇；全 0 查看回湾。转头时须同步转动两个发座，避肩不代替物理。
—— 基准工作文件原注 ——
"""
ANGLE = 38.
C, S = np.cos(np.radians(ANGLE)), np.sin(np.radians(ANGLE))
# U right, D towards observer, Z up. Frame uses a 1.25 px/grid scale at 1000.
ROT = np.array([[C,S,0.],[S,-C,0.],[0.,0.,1.]])


def inventory(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if (data["sha256"], data["frame"], data["mm_per_unit"]) != (CRESCENT, 21, 1000):
        raise ValueError("inventory 需要第 21 帧 C+ 基准清单，单位为米")
    parts = data["objects"][HEAD]["pieces"]
    return {i: set(parts[str(i)]["vertices"]) for i in (1053, 1159)}


def opened(path):
    if not bpy.app.background:
        raise RuntimeError("Reed-Shoulder 只在 Blender 后台运行")
    result = bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=True, use_scripts=False)
    if result != {"FINISHED"}:
        raise RuntimeError(f"无法打开 {path.name}")
    bpy.context.view_layer.update()
    scene = bpy.context.scene
    assert scene.frame_current == 21
    return scene


def point(s, name):
    s.camera = s.objects['Study B / '+name]


def camera(s, a, size=1000, samples=16):
    point(s,'left')
    r=s.render
    r.resolution_x=r.resolution_y=size
    s.cycles.samples=samples
    s.cycles.use_denoising=True
    basis=np.array(s.camera.matrix_world.to_3x3())
    np.testing.assert_allclose(basis[:,[0,2,1]],ROT,atol=1e-6)
    q=(np.array(s.camera.location)*1000-a['midpoint'])@basis
    np.testing.assert_allclose(q[:2],0,atol=.001)
    assert abs(s.camera.data.ortho_scale*1000/a['distance']-4)<1.e-5


def build(inputs, out):
    target = out / NAME
    if target.exists():
        raise FileExistsError(target)
    pieces = inventory(inputs["inventory"])
    s = opened(inputs["cove"])
    orig = cove_signature(s)
    camera(s, frame(s, pieces)[1])
    geometry(s, pieces)
    veil(s, pieces)
    tips(s, pieces)
    shade(s, pieces)
    settings(s, ON, pieces)
    s.name = '月月 | 弧 · 芦苇'
    note = bpy.data.texts['00 · 月月 B']
    guide = note.as_string()
    note.clear()
    note.write(GUIDE + guide)
    note.cursor_set(0, character=0)
    point(s, 'stage')
    for area in bpy.context.screen.areas:
        if area.type=='VIEW_3D':
            area.spaces.active.camera=s.camera
    info=signature(s)
    for k in ('images','objects','cameras','meshes','controls','arc','jaw','light'):
        assert info[k]==orig[k],k
    for item in ('head','cap','tufts'):
        for k in ('keys','drivers'):
            assert all(info[item][k][n]==v for n,v in orig[item][k].items())
    adjust(s)
    candidate = signature(s)
    for k in info.keys() - {"additional"}:
        assert info[k] == candidate[k], k
    result = bpy.ops.wm.save_as_mainfile(filepath=str(target), compress=True,
                                         relative_remap=False, check_existing=True)
    if result != {"FINISHED"}:
        raise RuntimeError(f"无法保存 {target.name}")
    (out / "shoulder_before.json").write_text(json.dumps(candidate, ensure_ascii=False),
                                              encoding="utf-8")


def verify(inputs, out):
    pieces = inventory(inputs["inventory"])
    base = opened(inputs["cove"])
    original = {o.name: points(o) for o in base.objects if o.type == 'MESH'}
    assert len(original) == 150
    s = opened(out / NAME)
    info = signature(s)
    orig = json.loads((out / "shoulder_before.json").read_text(encoding="utf-8"))
    assert info == orig, [k for k in orig if info[k] != orig[k]]
    settings(s, OFF, pieces)
    undo=max(float(np.linalg.norm(points(s.objects[k])-v,axis=1).max())
             for k,v in original.items())
    assert undo<.001,undo
    h,a,mm=frame(s,pieces)
    before={o:(points(o)-a['midpoint'])/mm for o in necks(s)}
    seams=seam(s,before,pieces)
    qc=surface_check(s,before,a,mm)
    assert all(r['cos']>0 and r['low']>.2 and r['high']<3. for r in qc.values())
    eyes=check_blink(s,info['roots'])
    locks=collisions(s,np.linspace(0.,1.,49))
    assert not locks,locks
    sweep=check_sweep(s)
    cross=cross_fit(s)
    assert info==signature(s)
    # Pose sampling is deliberately last; never save this rotated in-memory state.
    poses = shoulder(s)
    result = dict(sha256=sha256((out / NAME).read_bytes()).hexdigest(),
                  blender=bpy.app.version_string, packed=len(info["images"]),
                  mesh_count=len(original), undo_mm=undo, neck=seams, qc=qc,
                  eyes=eyes, ear_sweep=49, contacts=locks, sweep=sweep, cross=cross,
                  shoulder=poses)
    (out / "check.json").write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                     encoding="utf-8")
