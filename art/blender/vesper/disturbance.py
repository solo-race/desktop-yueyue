"""Absolute performances on a private 4D stage. All distances are world mm."""
from math import atan2, pi, radians

import bpy
import numpy as np

from lune.recipe.form import ease
from reed.gait import Leg, _pitch, _yaw, solve
from reed.gesture import Gesture, _roll
from reed.stage import _put
from reed.validation import expression
from . import desktop, sitting
from .desk import Take
from .faces import DOWN, UP
from .reaction_cues import window
from .reaction_face import pose
from .reaction_play import _still


def _step(stage, c):
    g = Gesture(stage.soles, c.action, 1, c.tick)
    if c.lead:
        # Carry the free shoe to a shorter diagonal step instead of closing
        # into idle. Both legs must be solved again about the shifted pelvis.
        g.step.shift += [0., -59*c.lead, -12*(1-g.weight)]
        for s, sole in stage.soles.items():
            leg = g.step.legs[s]
            # Keep the actual tread pivot, including the toe roll as
            # support changes near the end of the acceleration.
            pivot = leg.rest_ankle + leg.foot.T @ (leg.anchor-leg.ankle)
            target = leg.anchor.copy()
            if s < 0:
                if c.action == 'Lift':
                    # She leads with this foot. Lift from the *new* mark
                    # rather than kicking back to the original idle line.
                    passing = solve(stage.soles, 'Stride', 1, 0.).legs[s]
                    forward = passing.ankle[1]-leg.rest_ankle[1]
                    target[1] += leg.rest_ankle[1]+g.weight*forward-leg.ankle[1]
                target[1] -= 147*c.lead
            g.step.legs[s] = Leg(g.step, s, sole, pivot, target, leg.lift, 0.,
                                 atan2(leg.foot[2, 1], leg.foot[2, 2]))
    g.ribs = _yaw(radians(c.ribs)) @ g.ribs
    # Turn the entire far arm out a little about its shoulder as the
    # sternum twists. The bell of the sleeve must clear the high flounce.
    if c.ribs:
        carry = _roll(radians(.26*c.ribs))
        g.arms[1] = tuple(carry @ r for r in g.arms[1])
    return g


def _release(g, tick):
    # Finish the K recoil before withdrawing. Keep Review's curled fingers,
    # but re-solve from the shoulders to land both middle pads on the narrow
    # strip between the tray and the desk edge. F comes back first.
    for s, end in ((1, [145, -144.78, 803.32]), (-1, [-145, -148.03, 803.09])):
        u = window(6+2*s, 32+2*s, 52-2*s, 78-2*s, tick)
        if u:
            wrist, frame = g.frames[s]
            p = (1-u)*wrist + u*np.array(end)
            # Clear the near lip of the keyboard before tipping down.
            p[1:] += u*(1-u)*np.array([50., 80.])
            axis = (1-u)*frame[:, 0]+u*np.array([-.56*s, -1, -.40])
            thumb = (1-u)*frame[:, 1]+u*np.array([-s, 0, -.13])
            g.place(s, p, axis, thumb)


class Study:
    def __init__(self, model, inputs, clip):
        self.clip = clip
        if clip == 'walk':
            self.desk = None
            self.stage = desktop.prepare(model)
            self.stage.lining.hide_render = True
            self.stage.cut.show_render = False
        else:
            self.desk = Take({**inputs, 'vesper-yueyue': model})
            self.stage = self.desk.stage
            self.item = 'Computer' if clip == 'type' else 'Book'
            self.desk.table.show(self.item, chair=True)

    def set(self, c):
        stage = self.stage
        if self.desk:
            g = self.desk.pose(c.action, c.tick)
        else:
            g = _step(stage, c)
        turn = c.yaw or c.nod or c.roll
        if turn:
            g.head = (_yaw(radians(c.yaw)) @ g.head @ _pitch(radians(c.nod))
                      @ _roll(radians(c.roll)))
        if self.desk:
            if c.action == 'Review':
                _release(g, c.tick)
            if turn or c.action == 'Review':
                sitting.apply(stage, g)
        else:
            stage._look(g)
            for ob, (mesh, p) in stage.parts.items():
                q = stage._warp(g, ob, p)
                if c.ribs and ob.get('motion_group') == 'LO':
                    # The train trails the shoulders: at hem level leave the
                    # tips in pelvis space rather than sweeping through Iris.
                    back = _yaw(radians(-c.ribs))
                    q += ease(1330, 690, p[:, 2:3])*((q-g.step.shift) @ (back-np.eye(3)).T)
                _put(mesh, q)
        pose(stage.scene, **vars(c.face))
        x, y = c.gaze
        stage.face[UP] = float(max(0., -y)*(1-c.face.blink))
        stage.face[DOWN] = float(max(0., y)*(1-c.face.blink))
        stage.face.update_tag()
        expression(stage.scene, c.face.blink, x)
        return g

    def shoot(self, folder, i, proof):
        scene = self.stage.scene
        if self.desk:
            shots = [(-33, 13, (.025, -.455, .770), 2.10),
                     (-16, 10, (0., -.140, 1.170), 1.105)]
            if proof:
                shots.append((-20, 51, (-.06, -.25, .78), .68))
                shots.append((-77, 14, (0., -.27, .78), .54))
        else:
            shots = [(-75, 0, (0., 0., 1.004), 2.22),
                     (-35, 0, (0., -.052, 1.618), .886)]
            if proof:
                shots.append((110, 6, (0., -.065, .23), .96))
        for j, (yaw, pitch, centre, span) in enumerate(shots):
            cam = scene.camera
            cam.rotation_euler = (pi/2-radians(pitch), 0, radians(yaw))
            cam.data.ortho_scale = span
            cam.location = np.array(centre) + np.array(cam.rotation_euler.to_matrix()) @ [0., 0., 5.]
            bpy.context.view_layer.update()
            suffix = ('', '-detail', '-contact', '-side')[j]
            path = folder / f'{i:03d}{suffix}.png'
            w, h = (800, 800) if j else (960, 960) if self.desk else (792, 1056)
            if proof:
                w, h = (504, 320) if j >= 2 else (w//2, h//2)
            _still(scene, path, w, h, 4 if proof else 6, proof, not j)
