"""Desktop samples of the folded grip and suspended 4D rig."""
from dataclasses import replace
from math import cos, pi, sin

from reed.motion_check import Fit
from . import desktop
from .fold import FoldRig
from .reaction_cues import DRAG_VIEW, SHOULDERS, Drag, Face, click, ease
from .reaction_play import _measure, _set
from .refusal import refusal
from .suspended import AirFit


def _folds():
    clips = {}
    for side in (-1, 1):
        name = f'Fold:{side}'
        poses = [click(f, side) for f in range(19, 122)]
        hold = poses[50]
        assert hold.fold == hold.face.blink == 1. and hold.yaw == -30*side
        clips[name] = poses
        # During the silent refusal keep both arms loaded. Only the face
        # and the head return to centre, shake, then turn away again.
        clips[name+':Shake'] = list(refusal(hold, 0., -1., side))
    return clips


def _drag(i, effort, air=1., trail=0., bob=0.):
    # Keep the original joint clocks. 77..174 spans four hand strokes
    # and five kicks, meeting on the same side of each recovery stroke.
    f = 77+i
    closed = ease(0., .30, effort)
    blink = closed if air < 1. else .5+.5*closed
    blank = 0. if air < 1. else 1.-ease(.31, .58, effort)
    face = Face(ease(0., .7, effort), blink, ease(.6, 1., effort), blank)
    assert not face.squeeze or (face.blink == 1. and not face.blank)
    assert face.blank in (0., 1.) or face.blink == 1.
    # AirFit checks both shoes at a nominal 120 mm clearance. No world
    # translation or roll is rendered: the host uses the actual grip.
    return Drag(f, 0., 120., air, effort, trail, bob, trail, .96*trail, face)


def _drags():
    # Only the first tug rises from the unmodified Front. Subsequent ones
    # retain the suspended shoulder and the phase of the same grab.
    tracks = {'Tug': [_drag(i, ease(0, 12, i), ease(0, 12, i)) for i in range(12)]}
    for level in range(1, 7):
        # At half effort or less a double sample is within the same travel
        # as a single full stroke. Keep all strips indexed at 30 Hz.
        stride = 2 if level <= 3 else 1
        tracks[f'Struggle:{level}'] = [
            _drag(i-i%stride, level/6) for i in range(98)]
    # No advancing clock at zero effort. The filtered horizontal trailing
    # displacement and vertical bob move skirt, locks, fingers and shoes.
    # Limit local deformation to the range seen in the passive study:
    # ±.50 of travel at the hem, ±.20 of bob. Roll remains continuous.
    tracks['Limp'] = [_drag(0, 0., trail=x/8, bob=y/10)
                      for y in range(-2, 3) for x in range(-4, 5)]
    # The host eases the last stroke into the centred limp pose during
    # free fall. Restore the irises behind closed lids as the hands settle.
    release = tracks['Release'] = []
    for i in range(12):
        blink = (.5+.5*ease(0, 2, i))*(1-ease(5, 11, i))
        face = Face(blink=blink, blank=1. if i <= 2 else 0.)
        release.append(replace(_drag(0, 0., 1-ease(0, 11, i)), face=face))
    assert release[0] == tracks['Limp'][22] and release[-1] == tracks['Tug'][0]
    assert release[2].face.blink == release[3].face.blink == 1.
    return tracks


def prepare(part, model, inputs):
    assert not inputs and part in ('fold', 'drag')
    stage = desktop.prepare(model)
    stage.pose()
    cam = stage.scene.camera
    cam.location.z += (desktop.GROUND-537)*cam.data.ortho_scale/576
    if part == 'fold':
        stage.fold = FoldRig(stage)
        fit, tracks = Fit(stage), _folds()
    else:
        fit, tracks = AirFit(stage), _drags()

    def evaluate(cue):
        g = _set(stage, cue)
        if part == 'drag':
            # Orbit around the projected shoulder, never the silhouette.
            yaw = DRAG_VIEW*cue.air
            g.step.yaw = -yaw
            cam.rotation_euler = (pi/2, 0., yaw)
            cam.location.x = 5*sin(yaw)
            cam.location.y = SHOULDERS[1]*.001-5*cos(yaw)
        _measure(stage, g, fit)
        return g, None, None

    return stage, tracks, evaluate
