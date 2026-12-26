"""Click-only surface, shoulder, phalanx and arm-chain checks. World mm."""
import numpy as np

from reed.gait import _unit
from reed.surface import read_points
from reed.validation import bvh
from .desk_check import _faces
from .sitting import HAND


def _prominence(skin, h, side):
    # Mean sagittal relief over 14 vertical chords spanning the front of
    # the cap. Reject both a spherical hump and a flattened upper arm.
    peaks = []
    for x in range(-56, -14, 3):
        distance = [skin.ray_cast(h+[side*x, -300, z], (0, 1, 0))[3] for z in range(-6, 25, 2)]
        assert None not in distance, (side, x, distance)
        chord = np.linspace(distance[0], distance[-1], len(distance))
        peaks.append(np.max(chord-distance))
    return float(np.mean(peaks))


def _check_shoulder(stage, g, p, q, skin, s):
    # Collision-free is not sufficient. Measure strain on the exposed
    # shoulder and check that both link axes stay *inside* the posed arm.
    if not hasattr(stage, 'fold_edges'):
        mesh = stage.parts[stage.body][0]
        stage.fold_edges = np.asarray([e.vertices[:] for e in mesh.edges])
    x = s*p[:, 0]
    patch = (x > 135) & (x < 260) & (p[:, 2] > 1245) & (abs(p[:, 1]-28) < 85)
    edges = stage.fold_edges
    i, j = edges[patch[edges].all(1)].T
    stretch = np.linalg.norm(q[i]-q[j], axis=1)/np.linalg.norm(p[i]-p[j], axis=1)
    low, high = np.percentile(stretch, [5, 95])
    assert low > .6 and high < 1.4 and stretch.max() < 1.7, (s, low, high, stretch.max())

    h, e, w = g.joints[s]
    pivot, rotation = g.rig.pivot[s], g.girdle[s]
    root, rest, _, _ = g.rig.rest[s]
    shoulder, upper, fore, hand = g.rig.chain[s]
    head = np.asarray(stage.root @ shoulder.head)*1000
    np.testing.assert_allclose(head, pivot+rotation @ (root-pivot), atol=.001, rtol=0)
    np.testing.assert_allclose(h-head, rotation @ (rest-root), atol=.001, rtol=0)
    for bone in (shoulder, upper, fore, hand):
        np.testing.assert_allclose(bone.scale, [1., 1., 1.], atol=1e-6, rtol=0)
    np.testing.assert_allclose(np.linalg.norm(h-pivot), np.linalg.norm(rest-pivot),
                               atol=.001, rtol=0)
    np.testing.assert_allclose(rotation.T @ rotation, np.eye(3), atol=1e-6, rtol=0)
    depth = []
    for point in np.vstack([np.linspace(h, e, 11), np.linspace(e, w, 11)]):
        hit, normal, _, _ = skin.find_nearest(point)
        depth.append(float((np.asarray(hit)-point) @ normal))
    assert depth[0] > 17 and min(depth[:11]) > 13 and min(depth[11:]) > 4, (s, depth)
    if g.amount >= .60:
        relief = _prominence(skin, h, s)
        assert 4 < relief < 8, (s, relief)
    return tuple(round(v, 3) for v in (float(high), depth[0], min(depth[:11]), min(depth[11:])))


def check_fold(stage, g):
    """Supplement Fit.check on the posed copies. Return L, R measurements."""
    body, p = stage.parts[stage.body]
    q = read_points(body.vertices).astype(float)*1000
    f = _faces(body)
    # Include both shoulders and the chest between them in one self-test.
    upper = (abs(p[:, 0]) > 169) | (p[:, 2] > 810)
    skin = bvh(q, f[upper[f].all(1)])
    assert not skin.overlap(skin), ('肩臂自交', g.joints)
    bodice, _ = stage.parts[stage.scene.objects['torso · R01.Foundation · fitted broadcloth']]
    shell = bvh(read_points(bodice.vertices).astype(float)*1000, _faces(bodice))
    assert not skin.overlap(shell), ('肩臂与上衣', g.joints)
    sleeves = {1: {}, -1: {}}
    for ob, side in stage.sleeves.items():
        mesh, _ = stage.parts[ob]
        cloth = bvh(read_points(mesh.vertices).astype(float)*1000, _faces(mesh))
        assert not cloth.overlap(skin), ('袖与身体', ob.name, g.joints)
        assert not cloth.overlap(cloth), ('袖层自交', ob.name, g.joints)
        sleeves[side][ob.name] = cloth
    for name, left in sleeves[1].items():
        for other, right in sleeves[-1].items():
            assert not left.overlap(right), ('袖子相交', name, other, g.joints)

    def bend(a, b):
        return float(np.degrees(np.arccos(_unit(a) @ _unit(b))))

    elbow, wrist, gap = [], [], []
    for side in (1, -1):
        h, e, w = g.joints[side]
        _, a, b, c = g.rig.rest[side]
        np.testing.assert_allclose(np.linalg.norm([e-h, w-e], axis=1),
                                   np.linalg.norm([b-a, c-b], axis=1), atol=.001, rtol=0)
        elbow.append(bend(e-h, w-e))
        wrist.append(bend(w-e, g.arms[side][2] @ HAND[side][:, 0]))
        assert 0 < elbow[-1] < 90 and wrist[-1] < 50, (side, elbow[-1], wrist[-1])
    if g.amount == 1:
        # A is the upper, near forearm *at the centre line*, not the
        # hand that's visible on top. Trace both chains to the real tips.
        _, a, u = g.joints[1]
        _, b, v = g.joints[-1]
        assert u[0] < -40 and v[0] > 30
        front = a-a[0]*(u-a)/(u[0]-a[0])
        back = b-b[0]*(v-b)/(v[0]-b[0])
        assert front[2] > back[2]+50 and front[1] < back[1]-50, (front, back)
        for digit in ('middle', 'ring'):
            hidden = np.array(stage.root @ g.rig.bones[digit+'3.l'].tail)*1000
            outside = np.array(stage.root @ g.rig.bones[digit+'3.r'].tail)*1000
            assert hidden[2] < b[2]-4 and hidden[1] > b[1] and abs(hidden[0]-b[0]) < 56
            assert outside[2] > a[2]+45 and abs(outside[0]-a[0]) < 15
        if not g.lift:
            # The inner ring finger braces at its middle phalanx. The
            # other two pads settle only after the high cross has fallen.
            for digit, label in (('ring2.l', 'Bias bishop.R'), ('ring3.r', 'Gathered cap.L'),
                                 ('pinky3.r', 'Garter velvet.L')):
                group = stage.body.vertex_groups[digit].index
                pad = [v.index for v in body.vertices
                       if any(w.group == group and w.weight > .7 for w in v.groups)]
                cloth = sleeves[-1 if digit.endswith('.l') else 1][label]
                gap.append(min(cloth.find_nearest(x)[3] for x in q[pad]))
                assert 0 < gap[-1] < 1, ('抱胸落指', digit, label, gap[-1])
    shoulder = [_check_shoulder(stage, g, p, q, skin, s) for s in (1, -1)]
    return dict(elbow=elbow, wrist=wrist, gap_mm=gap, shoulder_p95_head_upper_fore_mm=shoulder)
