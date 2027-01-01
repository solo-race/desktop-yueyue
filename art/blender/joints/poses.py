"""Matched angular targets for all rigs, using world endpoints, not Euler components."""
from math import sin, cos, radians, sqrt
import numpy as np
from mathutils import Matrix, Vector
from .model import SIDES, names, world, live, update, chain, unit

TESTS = {"low": (13.3,19), "level": (90,19), "high": (117,19),
         "f45": (42,45), "f84": (42,84), "f110": (42,110)}
FRONT = np.array([0.,-1.,0.])
DOWN = np.array([0.,0.,-1.])
I = np.eye(3)


def angle(a,b):
    return np.degrees(np.arccos(np.clip(unit(a) @ unit(b),-1,1)))


def turn(axis, degrees):
    x,y,z=unit(np.array(axis,dtype=float))
    K=np.array([[0.,-z,y],[z,0.,-x],[-y,x,0.]])
    a=radians(degrees)
    return I + sin(a)*K + (1-cos(a))*(K@K)


def aim(u,v):
    return np.asarray(Vector(u).rotation_difference(Vector(v)).to_matrix(),float)


def frame(u,v):
    x=unit(u)
    z=unit(np.cross(x,v))
    return np.column_stack((x,np.cross(z,x),z))


def vectors(j):
    return unit(j[2]-j[1]),unit(j[3]-j[2])


def directions(u,v,s,el,flex):
    # Keep the A-pose's transverse direction; 5% forward, elevation
    # measured from downward vertical; flexion measured from extension.
    a=radians(el)
    target=np.array([s*sqrt(sin(a)**2-.05**2),-.05,-cos(a)])
    ru=aim(u,target)
    h=unit(ru@np.cross(u,v))
    return target,turn(h,flex)@target,ru,ru@turn(np.cross(u,v),flex-angle(u,v))


def rot(m):
    return np.asarray(m.to_quaternion().to_matrix(),float)


class Pose:
    """World-space rotations relative to saved frame. Roots have uniform scale."""
    def __init__(self,body,master=None):
        self.body=body
        self.rig=body.parent
        for md in body.modifiers:
            if md.type=="MASK":
                md.show_viewport=False
                md.show_render=False
        update()
        self.p=world(body)
        self.base=self.read()
        self.bones=self.rig.pose.bones
        self.axes={b.name:rot(self.rig.matrix_world @ b.matrix) for b in self.bones}
        self.start={b.name:b.rotation_quaternion.copy() for b in self.bones}
        self.initial={s:self.joints(s) for s in SIDES}
        self.bind={s:chain(self.rig,s,True) for s in SIDES}
        self.master=master or self.initial

    def joints(self,s):
        return chain(self.rig,s)

    def read(self):
        update()
        q=world(live(self.body))
        assert q.shape==self.p.shape
        if hasattr(self, "master"):
            for side, rest in self.master.items():
                def lengths(j):
                    return np.linalg.norm(np.diff(j[1:], axis=0), axis=1)
                np.testing.assert_allclose(lengths(self.joints(side)), lengths(rest), atol=.001, rtol=0)
        return q

    def rotate(self,name,parent,delta):
        b=self.bones[name]
        assert b.rotation_mode=="QUATERNION"
        r=self.axes[name]
        b.rotation_quaternion=self.start[name] @ Matrix(r.T @ parent.T @ delta @ r).to_quaternion()

    def targets(self,s,el,flex):
        u,v=vectors(self.initial[s])
        d,f,ru,rf=directions(*vectors(self.master[s]),s,el,flex)
        return d,f,ru,rf

    def apply(self,s,ru,rf,rh=None,rg=I):
        prev=I
        for n,delta in zip(names(s),(rg,ru,rf,rf if rh is None else rh),strict=True):
            self.rotate(n,prev,delta)
            prev=delta

    def test(self,el,flex,lift=0):
        for s in SIDES:
            _,_,ru,rf=self.targets(s,el,flex)
            self.apply(s,ru,rf,rg=turn([0,-s,0],lift))
        q=self.read()
        for s in SIDES:
            d,f,*_=self.targets(s,el,flex)
            u,v=vectors(self.joints(s))
            assert np.linalg.norm(u-d)<1e-5 and np.linalg.norm(v-f)<1e-5, (s,u,d,v,f)
        return q

    def reset(self):
        for n,b in self.bones.items():
            b.rotation_quaternion=self.start[n]
        return self.read()
