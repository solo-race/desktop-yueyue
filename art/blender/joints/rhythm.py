"""Offline preparation of the shoulder articulation. No runtime Python."""
import numpy as np
from .model import SIDES, arr, update
from .girdle import sig, signal
from .skin import cardinal, key
from .membrane import store_local
from .poses import Pose

# Uniform FK samples, NOT one-hot poses or animation frames. Using an
# interpolating cubic keeps both the deltoid and the hollow on one surface.
STOPS = range(6, 169, 18)


def variable(driver, name, rig, signal_path):
    v = driver.variables.new()
    v.name = name
    v.type = 'SINGLE_PROP'
    v.targets[0].id = rig
    v.targets[0].data_path = signal_path


def surface_patch(body, tag):
    """Keep the same material domain and read the actual skinning Jacobian."""
    keys = body.data.shape_keys
    patch = np.zeros(len(body.data.vertices), bool)
    base = arr(keys.key_blocks[0].data, 'co')
    active = []
    for k in keys.key_blocks:
        if k.name.startswith('J2 | girdle ') and k.name.endswith(tag):
            patch |= (arr(k.data, 'co') != base).any(1)
            active.append(k)
    assert len(active) == 7
    ids = np.flatnonzero(patch)
    bones = {g.index: g.name for g in body.vertex_groups
             if g.name in body.parent.data.bones and body.parent.data.bones[g.name].use_deform}
    inf = {}
    for row, i in enumerate(ids):
        for g in body.data.vertices[i].groups:
            if g.group in bones:
                name = bones[g.group]
                if name not in inf:
                    inf[name] = np.zeros(len(ids))
                inf[name][row] = g.weight
    mass = sum(inf.values())
    np.testing.assert_allclose(mass, 1., atol=2e-6)
    return active, ids, {k: w/mass for k, w in inf.items()}


def couple(body):
    """Blend lateral elevation into the original anterior chain on forward reach.

    AC and glenoid still follow the two rigid arcs (8 and 19 degrees per
    unit). Earlier upward roll transfers load before the humerus is level.
    No extra rotation on the control, and no change to either bone length.
    """
    rig = body.parent
    patches = {}
    for s, tag in SIDES.items():
        old, ids, inf = surface_patch(body, tag)
        patches[s] = ids, inf
        signal(rig, 'slide', s, dict(r=sig('reach', s)),
               'min(1,max(0,(r-.025)/.68))')
        signal(rig, 'mantle', s, dict(x=sig('slide', s)), '1-x*x*(3-2*x)')
        signal(rig, 'swing', s, dict(e=sig('elevation', s)), 'max(0,(e-29)/120)')
        signal(rig, 'arc', s, dict(x=sig('swing', s), h=sig('rise', s),
                                  m=sig('mantle', s), r=sig('reach', s)),
               'h+m*pow(min(1,4*x),2)*(3-2*min(1,4*x))*(1.73*pow(x,1.5)*(1.3-.3*x*x)*(1-.85*r)-h)')
        signal(rig, 'span', s, dict(e=sig('elevation', s)), 'min(9,max(0,(e-6)/18))')
        replaced = 0
        for fc in rig.animation_data.drivers:
            if any(fc.data_path == rig.pose.bones['J2.'+n+tag].path_from_id('rotation_quaternion')
                   for n in ('Clavicle', 'Scapula')):
                v = fc.driver.variables['h'].targets[0]
                assert v.data_path == sig('rise', s)
                v.data_path = sig('arc', s)
                replaced += 1
        assert replaced == 8
        # J2's original anterior compensation is calibrated against its own
        # girdle. Keep that pair intact in front of the ribcage (e.g. hug).
        for k in old:
            fc = body.data.shape_keys.animation_data.drivers.find(k.path_from_id('value'))
            d = fc.driver
            variable(d, 'm', rig, sig('mantle', s))
            expr = '(1-m)*(' + d.expression + ')'
            d.expression = expr
            assert d.is_simple_expression and d.expression == expr
    update()
    return patches


def basis(i,last):
    # Reflect neighboring coefficients at the ends for a C1 transfer
    # into the clamped response. Also keeps the partition of unity.
    weight = '('+cardinal(f't-{i}')+')'
    if i in (1,last-1):
        edge = 't+1' if i==1 else f't-{last+1}'
        weight += '+('+cardinal(edge)+')'
    return weight


def fit(body, master, solve):
    actor = Pose(body, master=master)
    # Preserve the contact solution between arm and ribs near adduction.
    actor.contact = {e: actor.test(e, 19) for e in STOPS if e <= 42}
    actor.reset()
    patch = couple(body)
    pending = []
    for i, el in enumerate(STOPS):
        raw = actor.test(el, 19)
        for s, tag in SIDES.items():
            assert actor.rig['J2.mantle'+tag] == 1
            ids, inf = patch[s]
            target = solve(actor, raw, s, ids, inf, el)
            delta = store_local(actor.rig, inf, target-raw[ids])
            pending.append((s, i, ids, delta, target))
    actor.reset()
    for s, i, ids, delta, _ in pending:
        weight = basis(i,len(STOPS)-1)
        key(body, f'J2 | S3 mantle {STOPS[i]:03d}'+SIDES[s], ids, delta,
            dict(t=sig('span', s), m=sig('mantle', s), r=sig('reach', s)),
            'm*(1-r)*('+weight+')')
    update()
    err = []
    for s, i, ids, _, target in pending:
        q = actor.test(STOPS[i], 19)
        err.append(np.max(np.linalg.norm(q[ids]-target, axis=1)))
    print('FK/skin inverse residual mm:', max(err))
    assert max(err) < .002
    actor.reset()
    return actor
