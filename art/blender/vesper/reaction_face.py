"""Independent reactions on the selected live 4D head; never key the rig."""
import ast

import bpy
import numpy as np

from crescent.check import LIP_BOTTOM, LIP_TOP
from crescent.profile import world_points
from reed import opened
from reed.snapshot import report
from reed.surface import CAP, HEAD, QUILLS, fade, put, read_points
from reed.validation import bvh, check_blink, expression, skin, tris
from .face_check import check_restored, check_studies, fit, sealed
from .face_eyes import RIM, attach_tufts, rim
from .face_forms import BROWS, FLUSH, PRESS, TINT
from .faces import STUDIES, pose_face
from .profile import DEPTH, brow_gaps, compare, neutral
from .profile_tone import TONE
from .reaction_ink import BLANK, SQUEEZE, ink
from .studio import save

MODEL = 'Vesper-Reactions.blend'
SEAL, BROW = '拗 · 收眼角', '拗 · 合眼贴眉'
ALIGN, BORDER = '拗 · 随动贴合', '拗 · 睑缘索引'


def _pout(head, pout, blink):
    # Keep the accepted brow, flush and pursed mouth all the way to closure.
    # Only the upper-lid slant gives way to the native blink.
    lid, brow, lip = STUDIES['Pout'].channels()
    head[lid] = pout*(1-blink)
    for key in (brow, lip, TINT, PRESS, FLUSH):
        head[key] = pout
    head.update_tag()


def _fit_closed(scene, rest):
    head, cap, brush = (scene.objects[k] for k in (HEAD, CAP, QUILLS))
    border = rim(rest[HEAD], rest[CAP])
    cap[BORDER] = border.tolist()
    _pout(head, 1., 1.)
    expression(scene, 1.)
    closed = world_points(head)
    # A tiny tuck from the tear ducts to mid-lid seals oblique rays. Move the
    # matching return and roots too; leave the whites and brow ribbons alone.
    x = abs(closed[:, 0])
    y, z = rest[HEAD][:, 1:].T
    weight = fade(30, 40, x)*fade(90, 70, x)*fade(-78, -108, y)
    delta = np.zeros_like(closed)
    delta[:, 2] = .65*weight*fade(1505, 1525, z)*fade(1600, 1570, z)*(1-2*fade(1546, 1560, z))
    delta[:1273] = delta[2999:3811] = 0.
    lining = np.zeros_like(rest[CAP])
    lining[RIM] = delta[border]
    lining[24], lining[49] = lining[:24].mean(0), lining[25:49].mean(0)
    tufts = np.zeros_like(rest[QUILLS])
    attach_tufts(brush, tufts, delta)
    brow = np.zeros_like(closed)
    brow[BROWS, 1] = brow_gaps(closed+delta, skin(head))-1.65
    pose_face(scene, None)
    put(head, brow, head, BROW, 1.)
    for obj, correction in ((head, delta), (cap, lining), (brush, tufts)):
        put(obj, correction, head, SEAL, 1.)
    for obj in (cap, brush):
        obj.shape_key_add(name=ALIGN, from_mix=False)
    return closed+delta


def _align(scene):
    # A bone-parented return, skinned tufts and the live head round their
    # transforms separately. Resolve that residual after each turn, always
    # from the uncorrected pose. Never deform a tuft relative to its root.
    head, cap, brush = (scene.objects[k] for k in (HEAD, CAP, QUILLS))
    p, c, q = map(world_points, (head, cap, brush))
    links = ast.literal_eval(brush['Root map'])
    edge = p[list(cap[BORDER])]-c[RIM]
    # Leave the saved neutral untouched. Reserve enough headroom for Stage's
    # separate float32 vertex transformation at the 0.001 mm acceptance limit.
    if np.linalg.norm(edge, axis=1).max() < .00065 and report(scene, links) < .00065:
        return
    dc, dq = np.zeros_like(c), np.zeros_like(q)
    dc[RIM] = edge
    for link in links:
        i = link['root']
        dq[i:i+98] = link['w'] @ p[link['ids']]-q[i]
    rig = head.parent
    bone = rig.pose.bones['head']
    turn = rig.matrix_world @ bone.matrix @ bone.bone.matrix_local.inverted() @ rig.matrix_world.inverted()
    for obj, d, matrix in ((cap, dc, cap.matrix_world), (brush, dq, turn @ brush.matrix_world)):
        keys = obj.data.shape_keys
        key = keys.key_blocks[ALIGN]
        co = read_points(keys.reference_key.data) + d @ np.asarray(matrix.to_3x3().inverted()).T*.001
        key.data.foreach_set('co', co.astype('f').ravel())
        key.value = 1.
        obj.data.update()
    bpy.context.view_layer.update()


def pose(scene, pout=0., blink=0., squeeze=0., blank=0.):
    """Absolute face controls after Stage._look. Use blink=1 for squeeze, .5 for blank."""
    if not all(0. <= t <= 1. for t in (pout, blink, squeeze, blank)):
        raise ValueError('表情参数应在 0..1 内')
    head = scene.objects[HEAD]
    for obj in (CAP, QUILLS):
        scene.objects[obj].data.shape_keys.key_blocks[ALIGN].value = 0.
    pose_face(scene, None)
    head[SEAL] = float(fade(.95, 1., blink))
    head[BROW] = float(pout*blink)
    head[SQUEEZE], head[BLANK] = float(squeeze), float(blank)
    _pout(head, float(pout), float(blink))
    expression(scene, blink)
    _align(scene)


def _sculpt(scene):
    rest = neutral(scene)
    head = scene.objects[HEAD]
    for key, note in ((SEAL, '收合最后 5% 的眼角'), (BROW, '配合不满眉与合眼的贴面修正'),
                      (SQUEEZE, '闭眼时显出深色内尖挤眼'), (BLANK, '眼色转浅、隐去瞳孔及高光')):
        head[key] = 0.
        head.id_properties_ui(key).update(min=0., max=1., default=0., precision=3, description=note)
    return _fit_closed(scene, rest)


def build(inputs, out):
    scene = opened(inputs['vesper-4d'])
    ink(scene, _sculpt(scene))
    pose(scene)
    save(out / MODEL, scene.objects[HEAD])


def _check_poses(scene, rest):
    head, cap, brush = (scene.objects[k] for k in (HEAD, CAP, QUILLS))
    border = rim(rest[HEAD], rest[CAP])
    np.testing.assert_array_equal(cap[BORDER], border)
    fringe = [bvh(world_points(o), tris(o)) for o in scene.objects
              if o.type == 'MESH' and o.name.startswith(('MF | 02', 'MF | 03', 'MF | 04', 'MF | 05'))]
    t = tris(head)
    a, b = t.min(1), t.max(1)
    eyes = t[((a >= 1053) & (b < 1273)) | ((a >= 3471) & (b < 3761))]
    pose_face(scene, 'Pout')
    pursed = world_points(head)
    lips = [619, 566, *LIP_TOP, *LIP_BOTTOM]
    # Test the two expressions at the same closure, the last few per cent
    # of the tuck, the lash hand-off and the half-open, neutral recovery.
    for pout, blink, squeeze, blank in [
            (.5, 0., 0., 0.), (1., 0., 0., 0.),
            *((1., b, 0., 0.) for b in (.25, .5, .75, .95, .975, .99, 1.)),
            (1., 1., .25, 0.), (1., 1., 1., 0.), (.5, 1., .5, .5),
            (0., 1., 0., 1.), (0., .75, 0., 1.), (0., .5, 0., 1.), (0., .25, 0., 0.)]:
        pose(scene)
        expression(scene, blink)
        native = world_points(head), world_points(brush)
        pose(scene, pout, blink, squeeze, blank)
        print(f'Reaction {pout}/{blink}/{squeeze}/{blank} · ', end='')
        # Pout also checks a fully closed lip seam; ray-test shut lids separately.
        fit(scene, 'Pout', native, border, fringe)
        p = world_points(head)
        if blink == 1.:
            sealed(p[border], bvh(p, skin(head)), bvh(p, eyes))
        if pout == 1. and blink == 0.:
            np.testing.assert_array_equal(p, pursed)
        if pout in (0., 1.):
            expected = pursed if pout else rest[HEAD]
            np.testing.assert_array_equal(p[lips], expected[lips])
        if blank == 1. and blink == .5:
            for loop in np.split(border, 2):
                middle = loop[abs(abs(p[loop, 0])-67) < 4]
                fraction = np.ptp(p[middle, 2])/np.ptp(rest[HEAD][middle, 2])
                assert .45 < fraction < .55, fraction
        for mat, key in ((head.data.materials[0], BLANK), (head.data.materials[0], SQUEEZE),
                         (head.data.materials[3], SQUEEZE), (brush.data.materials[0], SQUEEZE)):
            value = mat.node_tree.nodes[key].outputs[0].default_value
            assert abs(value-(blank if key == BLANK else squeeze)) < 1e-6, (key, value)
    pose(scene)


def verify(inputs, out):
    source, model = inputs['vesper-4d'], out / MODEL
    rest = neutral(opened(source))
    saved = opened(model)
    assert not any(saved.objects[HEAD][k] for k in (SEAL, BROW, SQUEEZE, BLANK))
    for name, p in neutral(saved).items():
        np.testing.assert_array_equal(p, rest[name])
    scene, original = check_studies(source, model)
    samples = check_blink(scene, ast.literal_eval(scene.objects[QUILLS]['Root map']))
    peak = max(s['root_mm'] for s in samples)
    assert peak < .001, peak
    print(f'Native blink/gaze · {len(samples)} samples, max root {peak:.6f} mm')
    for name in (None, *STUDIES):
        compare(scene, name)
    # compare() finishes with the profile off; check the wash independently
    # and restore both before comparing against the selected 4D.
    head = scene.objects[HEAD]
    head[TONE] = 0.
    pose_face(scene, None)
    assert head.data.materials[3].node_tree.nodes[TONE].outputs[0].default_value == 0.
    head[DEPTH] = head[TONE] = 1.
    pose_face(scene, None)
    _check_poses(scene, rest)
    neutral(scene)
    check_restored(scene, original)
