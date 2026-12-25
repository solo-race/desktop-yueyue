"""Vesper · recess the face, round the forehead and open the lids around their centres."""
import ast

import numpy as np

from crescent.profile import world_points
from reed import opened
from reed.surface import CAP, HEAD, QUILLS, control, fade, put
from reed.validation import bvh, check_blink, expression, norms, skin
from .face_check import check_restored, check_studies
from .face_eyes import IRIS, RIM, attach_tufts
from .face_forms import BROWS, FLUSH, PRESS, TINT
from .faces import DOWN, STUDIES, UP, pose_face, sculpt
from .profile_tone import TONE, paint
from .studio import save

MODEL = 'Vesper-Profile.blend'
DEPTH = '笺 · 颅面深度'
CLOSE = '笺 · 回眨'
BASE, ORBIT, FACE = 23., 28., 36.  # +Y, world mm at frame 21
WHITES = slice(3471, 3761)
UPPER_LINE = slice(3887, 3995)
LOWER_LINE = slice(3995, 4051)


def setback(p):
    """Measure once on the open, neutral face. Never weight by the current blink."""
    x, y, z = p.T
    r = abs(x)
    # Gentle slope across the moving brow ribbons; blend out above the brow.
    forehead = (BASE-4)*fade(1730, 1650, z) + 4*fade(1670, 1578, z)
    # Wrap the falloff around the lower and outer lid, not along a horizontal
    # line. Otherwise the cheek peaks at the eye corner in three-quarter view.
    bridge = fade(53, 8, r)
    radius = np.hypot(np.maximum(1567+21*bridge-z, 0), .8*np.maximum(r-70, 0))
    cheek = fade(34, 55+21*bridge+9*fade(70, 110, r), radius)*fade(1615, 1554, z)
    # Ease the lower cheek into the jaw. Keep nose, lips and mouth together.
    roll = 1.5*fade(22, 0, np.hypot(.55*(r-93), z-1498))
    jaw = (FACE-BASE)*cheek + roll - 4*fade(1456, 1416, z)
    # Recess the socket as one piece. Round the old cheek key's upper
    # shoulder into the temple rather than leaving the lashes out in front.
    socket = (ORBIT-BASE-.5*fade(104, 119, r))*(1-cheek)*fade(1604, 1575, z)
    # Turn into the temples and under the jaw before reaching the neck seam.
    turn = fade(69-39*fade(0, 75, r), 150-40*fade(1450, 1530, z), -y)
    depth = (forehead + jaw + socket)*turn
    # Ease the cheek crest below the larger lids. Avoid the nose, mouth,
    # outer contour and the skin behind the jaw.
    relief = 4*fade(5, 27, r)*fade(115, 86, r)*fade(1476, 1502, z)*fade(1525, 1502, z)
    depth[1273:2999] += (relief*turn)[1273:2999]
    # Restore the convex arc above the brow, fading out before the scalp lining.
    depth -= 10*fade(1595, 1648, z)*fade(1710, 1648, z)*fade(80, 130, -y)
    depth[BROWS] = 0.  # refit to the new slope at the actual expression height
    depth[:1053] = FACE  # mouth lining, teeth and tongue
    depth[IRIS] = depth[WHITES] = depth[3811:3995] = ORBIT
    # Keep the fine crease above the lash roots clear of the new brow slope.
    depth[UPPER_LINE] -= .75*fade(1580, 1590, z[UPPER_LINE])
    # The lower stroke follows the cheek. Seat its free ends on the turn.
    depth[LOWER_LINE] += .5*fade(83, 96, r[LOWER_LINE])*(depth[LOWER_LINE]-ORBIT)
    return depth


def round_chin(p, delta):
    """Ease the shortened underside into the fixed, curved neck seam."""
    face = slice(1273, 2999)
    x, y, z = (p[face] + delta[face]).T
    r = abs(x)
    weight = fade(68, 10, r)*fade(1460, 1442, z)
    # Round the front and underside separately, keeping the chin low point.
    delta[face, 1] += 2*weight*fade(-114, -122, y)*fade(1443, 1421, z)
    side = fade(0, 28, r)
    delta[face, 2] -= 6*weight*fade(-113, -89, y)*fade(-72+11*side, -91+16*side, y)


def orbit(rest, live, is_head):
    """Follow the eye's lateral slope as it widens. Only the falloff uses rest positions."""
    x, y, z = rest.T
    u, _, v = live.T
    r = abs(x)
    spread = .09*(abs(u)-72)
    retreat = spread*(.65+.25*(r-72)/40)
    delta = np.column_stack((np.sign(x)*spread, retreat, .23*(v-1556)))
    if is_head:
        weight = fade(8, 33, r)*fade(133, 108, r)*fade(-56, -114, y)
        # Keep the stretch next to the lid instead of squeezing a horizontal
        # stripe across the steepest part of the cheek.
        weight *= fade(1493, 1533, z)**3 * fade(1595, 1572, z)
        weight[:1053] = weight[2999:3471] = weight[BROWS] = 0.
        weight[IRIS] = weight[WHITES] = weight[3811:3887] = weight[LOWER_LINE] = 1.
        delta *= weight[:, None]
        delta[LOWER_LINE, 1] -= .25*fade(68, 94, r[LOWER_LINE])
    return delta


def brow_gaps(p, surface):
    face = bvh(p, surface)
    return np.array([face.ray_cast((x, -230, z), (0, 1, 0))[0].y-y for x, y, z in p[BROWS]])


def coupled(obj, delta, head, label, source, path):
    """Scale a correction by both the profile and an existing blink or brow control."""
    put(obj, delta, head, label, 1.)
    driver = obj.data.shape_keys.key_blocks[label].driver_add('value').driver
    driver.type = 'SCRIPTED'
    gain = driver.variables[0]
    gain.name = 'gain'
    gain.targets[0].data_path = f'["{DEPTH}"]'
    amount = driver.variables.new()
    amount.name = 'amount'
    target = amount.targets[0]
    target.id_type = source.id_type
    target.id = source
    target.data_path = path
    driver.expression = 'gain * amount'


def reshape(scene):
    head, cap, brush = parts = [scene.objects[k] for k in (HEAD, CAP, QUILLS)]
    surface = skin(head)
    rest = list(map(world_points, parts))

    def offsets(live):
        face, lid, tufts = [orbit(p, q, obj == head) for obj, p, q in zip(parts, rest, live)]
        attach_tufts(brush, tufts, face)
        return face, lid, tufts

    # Evaluate the two ends before adding any new keys. A constant opening
    # delta would leave the lower and upper lids apart at full blink.
    expression(scene, 1.)
    shut = list(map(world_points, parts))
    expression(scene)
    opened_delta, closed_delta = offsets(rest), offsets(shut)
    # Let the whites tuck under the return without losing outer corner support.
    closed_delta[0][WHITES, 1] += 4*fade(115, 90, abs(rest[0][WHITES, 0]))

    control(head, DEPTH, '颊颏回收，调整额弧和眼裂，联动眉睫与闭眼。0 为原表情候选的头型。')
    keys = head.data.shape_keys
    blink = keys.key_blocks['Fcl_EYE_Close'].path_from_id('value')
    for obj, delta, closed in zip(parts, opened_delta, closed_delta):
        closing = closed - delta
        delta[:, 1] += setback(rest[0]) if obj == head else ORBIT
        if obj == head:
            round_chin(rest[0], delta)
            delta[BROWS, 1] = brow_gaps(rest[0]+delta, surface) - 1.65
            closing[BROWS, 1] = brow_gaps(shut[0]+delta+closing, surface) - 1.65
        put(obj, delta, head, DEPTH, 1.)
        coupled(obj, closing, head, CLOSE, keys, blink)
    head.update_tag()

    # Each authored brow crosses a different part of the arch. Correct only
    # its residual depth, not its height, tilt, or the original expression key.
    for name, study in STUDIES.items():
        pose_face(scene, name)
        delta = np.zeros_like(rest[0])
        delta[BROWS, 1] = brow_gaps(world_points(head), surface) - 1.65
        coupled(head, delta, head, '笺 · 贴眉 · ' + study.title, head, f'["{study.channels()[1]}"]')


def build(inputs, out):
    scene = opened(inputs['vesper-yueyue'])
    sculpt(scene)
    reshape(scene)
    pose_face(scene, None)
    paint(scene.objects[HEAD])
    save(out / MODEL, scene.objects[HEAD])


def proportions(scene, before, after):
    """Close scalp plus skin, without ears, horns or styled hair. Height starts at the chin."""
    scalp = world_points(scene.objects['MF | 01.00 | parted scalp lining'])
    for label, p in (('Original', before), ('Candidate', after)):
        shell = np.vstack((p[1273:2999], p[4051:], scalp))
        width, depth, _ = np.ptp(shell, axis=0)
        height = shell[:, 2].max() - p[1819, 2]
        print(f'{label} · W/H/D {width:.3f}/{height:.3f}/{depth:.3f} mm, '
              f'D/W {depth/width:.4f}, D/H {depth/height:.4f}, '
              f'tip over forehead {p[2633, 1]-p[2980, 1]:.3f} mm')


def sections(p, surface, levels):
    """Intersect skin triangle edges with horizontal planes in world mm."""
    start = p[surface.ravel()]
    end = p[np.roll(surface, -1, axis=1).ravel()]
    for z in levels:
        cut = (start[:, 2] <= z) != (end[:, 2] <= z)
        a, b = start[cut], end[cut]
        yield (a + (b-a)*((z-a[:, 2])/(b[:, 2]-a[:, 2]))[:, None]).T[:2]


def side_curves(p, surface):
    """Sample both 45° skin outlines from cheek through temple in 4 mm steps."""
    outlines = []
    levels = np.arange(1500, 1637, 4)
    for x, y in sections(p, surface, levels):
        outlines.append(((x-y).max(), (-x-y).max()))
    u = np.array(outlines)/np.sqrt(2)
    angles = np.degrees(np.arctan(np.diff(u, axis=0)/4))
    temple = (levels[:-1] >= 1560) & (levels[1:] <= 1620)
    return abs(np.diff(angles, axis=0)).max(), angles[temple].min()


def cheek_turn(p, surface):
    """Detect a horizontal ridge even when the oblique silhouette is smooth."""
    face = bvh(p, surface)
    x = np.arange(41, 86, 4)
    depths = [[-face.ray_cast((u, -240, z), (0, 1, 0))[0].y for u in np.r_[-x, x]]
              for z in range(1484, 1521, 4)]
    angles = np.degrees(np.arctan(np.diff(depths, axis=0)/4))
    # Compare slopes 8 mm apart, averaging across each cheek separately.
    change = abs(angles[2:] - angles[:-2])
    return np.array([side.mean(1).max() for side in np.split(change, 2, axis=1)])


def opening(cap):
    """Use the two matching 24-point lid loops, not the painted eye bounds."""
    loops = cap[RIM].reshape(2, 24, 3)
    return np.ptp(loops, axis=1)[:, [0, 2]]


def compare(scene, name):
    """Isolate the head correction at identical expression and blink values."""
    parts = [scene.objects[k] for k in (HEAD, CAP, QUILLS)]
    head = parts[0]
    blink = STUDIES[name].blink if name else 0.

    def sample(value):
        head[DEPTH] = value
        pose_face(scene, name)
        for obj in parts:
            keys = obj.data.shape_keys.key_blocks
            assert keys[DEPTH].value == value, name
            assert abs(keys[CLOSE].value - value*blink) < 1e-6, name
        return world_points(head), world_points(parts[1])

    p, c = sample(1.)
    old, cap = sample(0.)
    delta = p - old
    assert abs(delta[2999:3471]).max() < .001, name  # ears
    assert abs(delta[:1053] - (0., FACE, 0.)).max() < .001, name
    assert abs(delta[BROWS][:, [0, 2]]).max() < .001, name
    nose, lip, chin = delta[[2980, 2197, 1819], 1]
    assert abs(nose-FACE) < .01 and abs(lip-nose) < .01 and ORBIT < chin < nose, name
    surface = skin(head)
    if name in (None, 'Calm'):
        proportions(scene, old, p)
        # The first two visible edges under the chin in a strict side view.
        edges = np.diff(p[[1828, 1819, 1815], 1:], axis=0)
        bend = np.diff(np.degrees(np.arctan2(edges[:, 1], edges[:, 0])))[0]
        assert 0 < bend < 40 and abs(delta[1819, 2]) < .001, ('chin', bend)
        gain = opening(c)/opening(cap)
        assert abs(gain - (1.09, 1.23)).max() < .01, gain
        top = world_points(scene.objects['MF | 01.00 | parted scalp lining'])[:, 2].max()
        levels = p[1819, 2] + (top-p[1819, 2])*np.array([.42, .54, .66])
        low, mid, high = [-y.min() for _, y in sections(p, surface, levels)]
        bow = mid - (low+high)/2
        assert bow > 0, ('concave forehead', bow)
        print(f'{name or "Neutral"} · eye W/H {opening(cap).mean(0).round(2)} → {opening(c).mean(0).round(2)} mm, '
              f'forehead arc {bow:.3f} mm, chin bend {bend:.2f}°')

    turn, slope = side_curves(p, surface)
    assert turn < 10 and slope > 0, (name, 'cheek/temple', turn, slope)
    ridge = cheek_turn(p, surface)
    assert (ridge < cheek_turn(old, surface)).all(), (name, 'midface', ridge)
    n0, a0 = norms(old, surface)
    n, a = norms(p, surface)
    dot, area = (n0*n).sum(1).min(), (a/a0).min()
    assert dot > 0 and area > .1, (name, dot, area)
    gaps = brow_gaps(p, surface)
    assert abs(gaps-1.65).max() < .001, (name, 'brow clearance', gaps)
    print(f'{name} · nose/lip/chin +Y {nose:.3f}/{lip:.3f}/{chin:.3f}, '
          f'brows {min(gaps):.3f}–{max(gaps):.3f} mm, turn {turn:.2f}°, temple min {slope:.2f}°, '
          f'cheek {ridge.max():.2f}°, min dot {dot:.3f}, area ratio {area:.3f}')


def neutral(scene):
    """Read the actual saved expression before any reviewer sets or clears a study."""
    head = scene.objects[HEAD]
    assert head[DEPTH] == head[TONE] == 1.
    assert head.data.materials[3].node_tree.nodes[TONE].outputs[0].default_value == 1.
    assert not any(head[k] for k in (UP, DOWN, TINT, PRESS, FLUSH))
    assert not any(head[k] for study in STUDIES.values() for k in study.channels())
    keys = head.data.shape_keys.key_blocks
    assert keys['Fcl_EYE_Close'].value == keys['RC / gaze'].value == 0.
    return {k: world_points(scene.objects[k]) for k in (HEAD, CAP, QUILLS)}


def verify(inputs, out):
    model = out / MODEL
    saved = neutral(opened(model))
    scene, original = check_studies(inputs['vesper-yueyue'], model)
    for part, points in neutral(scene).items():
        assert np.array_equal(points, saved[part]), ('expression reset', part)
    head = scene.objects[HEAD]
    samples = check_blink(scene, ast.literal_eval(scene.objects[QUILLS]['Root map']))
    roots = max(s['root_mm'] for s in samples)
    assert roots < .001, roots
    print(f'Native blink/gaze · {len(samples)} samples, max root {roots:.6f} mm')
    for name in (None, *STUDIES):
        compare(scene, name)
    head[TONE] = 0.
    pose_face(scene, None)  # compare ends with the profile off
    assert head.data.materials[3].node_tree.nodes[TONE].outputs[0].default_value == 0.
    check_restored(scene, original)
