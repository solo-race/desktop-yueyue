"""Arm geometry and collision checks shared by reaction studies."""
import numpy as np

from lune.recipe.form import ease
from reed.gait import _unit
from reed.surface import read_points
from reed.validation import bvh
from .desk_check import _faces
from .sitting import HAND


def _rest(s):
    return (np.array([190.5*s, 27.9, 1307.2]), np.array([290.3*s, 17.8, 1128.5]),
            np.array([379.3*s, -57.2, 964.]))


def _hinge(p, side, frames, amount):
    # Share one bend field between skin, garter, puff and trims. The gait's
    # short horizontal blend collapses the inside of a sharply bent elbow.
    h, e, w = _rest(side)
    upper, fore, _ = frames
    along = (p-e) @ _unit(w-h)
    weight = ease(-84, 84, along[:, None])-ease(1170, 1085, p[:, 2:3])
    return amount*weight*((p-e) @ (fore-upper).T)


def check_arms(stage, g):
    """Supplement Fit.check on the posed copies. Return L, R measurements."""
    mesh, p = stage.parts[stage.body]
    q = read_points(mesh.vertices).astype(float)*1000
    f = _faces(mesh)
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
        a, b, c = _rest(side)
        np.testing.assert_allclose(np.linalg.norm([e-h, w-e], axis=1),
                                   np.linalg.norm([b-a, c-b], axis=1), atol=.001, rtol=0)
        elbow.append(bend(e-h, w-e))
        wrist.append(bend(w-e, g.arms[side][2] @ HAND[side][:, 0]))
        assert 0 < elbow[-1] < 90 and wrist[-1] < 50, (side, elbow[-1], wrist[-1])
    return dict(elbow=elbow, wrist=wrist, gap_mm=gap)
