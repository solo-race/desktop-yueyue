"""Shared skin utilities. Coordinates in world mm, corrections before LBS."""
from .model import arr
from .girdle import driver
import numpy as np


def weights(body, ids, influences):
    groups = body.vertex_groups
    assert np.allclose(sum(influences.values()),1.)
    used = {g.group for i in ids for g in body.data.vertices[i].groups}
    for k in used:
        if groups[k].name in body.parent.data.bones:
            groups[k].remove(ids.tolist())
    for name, values in influences.items():
        g = groups.get(name) or groups.new(name=name)
        assert name in body.parent.data.bones
        assert np.min(values)>-1e-7
        for i,a in zip(ids,values,strict=True):
            if a>1e-8:
                g.add([int(i)],float(a),'REPLACE')


def key(body,name,ids,delta,sources,expression):
    k = body.shape_key_add(name=name,from_mix=False)
    k.slider_min = -1.
    a = arr(k.data,'co')
    rot = np.array(body.matrix_world.inverted().to_3x3())
    a[ids] += (.001*delta)@rot.T
    k.data.foreach_set('co',a.ravel())
    driver(k,'value',None,body.parent,sources,expression)
    return k


def cardinal(t):
    """C1 cardinal basis, next-to-nearest keys can have negative influence."""
    d=f"abs({t})"
    return (f"1+({d}*1.5-2.5)*pow({d},2) if {d}<1 else "
            f"-.5*({d}-1)*pow(max(0,2-{d}),2)")
