"""Two separate, deterministic input studies. Frames at 30 Hz, world mm, Z up."""
from dataclasses import dataclass
from math import exp, radians, sin, tanh

FPS = 30
BEAT = 127
DOWN, UP = 12, 296
COUNTS = {'click': 2*BEAT, 'drag': 345}
SHOULDERS = (0., 28., 1307.2)
ROOT = (0., 28., 900.)
DRAG_VIEW = radians(14)


def ease(a, b, t):
    u = min(1., max(0., (t-a)/(b-a)))
    return u*u*(3-2*u)


def window(a, b, c, d, t):
    return ease(a, b, t)*ease(d, c, t)


@dataclass(frozen=True)
class Face:
    pout: float = 0.
    blink: float = 0.
    squeeze: float = 0.
    blank: float = 0.


@dataclass(frozen=True)
class Click:
    fold: float
    yaw: float
    nod: float
    face: Face
    lift: float = 0.


def click(f, pointer_side):
    # The third tap breaks the pose. Look away first; hit the high
    # cross on closed eyes, then let the shoulders fall into the grip.
    attack = ease(19, 39, f)
    attack += .7*attack*(1-attack)**2
    release = ease(78, 120, f)
    fold = attack*(1-release)
    lift = window(30, 38, 39, 49, f)
    turn = window(20, 30, 84, 114, f)
    nod = (2.1*window(19, 23, 23, 28, f) - 4*window(23, 33, 35, 48, f)
           - 1.6*window(35, 49, 84, 108, f) + .8*window(50, 61, 61, 74, f)
           + 1.2*window(98, 111, 111, 122, f))
    face = Face(window(19, 26, 88, 115, f), window(30, 34, 71, 78, f))
    return Click(fold, -30*pointer_side*turn, nod, face, lift)


def clicks():
    return [click(i % BEAT, -1 if i < BEAT else 1) for i in range(COUNTS['click'])]


@dataclass(frozen=True)
class Drag:
    frame: int
    x: float
    z: float
    air: float
    effort: float
    sway: float
    bob: float
    trail: float
    fan: float
    face: Face

    @property
    def roll(self):
        # Positive in the projected X/Z plane: the feet trail to screen right.
        return radians(7)*self.sway


# Actual screen displacement of the grabbed point, not of the moving bounds.
# The long sweep reverses once and comes to rest before the second tug.
PATH = ((14, 0, 0), (30, 238, 353), (43, -251, 444), (55, 186, 309),
        (66, -119, 395), (80, 264, 465), (95, -226, 356),
        (138, 292, 401), (184, -203, 336), (205, -203, 336),
        (217, 244, 451), (228, -174, 342), (243, 277, 387), (257, -246, 433),
        (290, 0, 332), (UP, 0, 332), (313, 0, 0))


def _offset(f):
    for (a, x, z), (b, u, v) in zip(PATH, PATH[1:]):
        if f <= b:
            w = ease(a, b, f)
            return x+(u-x)*w, z+(v-z)*w
    return 0., 0.


def _expression(f):
    # Close over the painted eye before each accent hand-off. No iris/glint
    # fades through a partly open lid and the native mouth returns by itself.
    pout = window(19, 29, 97, 111, f) + window(205, 215, 258, 273, f)
    squeeze = window(26, 31, 96, 102, f) + window(211, 216, 258, 264, f)
    blank = window(102, 106, 210, 211, f) + window(264, 268, 302, 306, f)
    blink = (window(20, 26, 106, 114, f) + .5*window(106, 114, 205, 210, f)
             + window(205, 210, 268, 276, f) + .5*window(268, 276, UP, 302, f)
             + window(UP, 302, 306, 315, f))
    return Face(pout, blink, squeeze, blank)


def drags():
    # Velocity drives a damped follow-through, not a second idle cycle. Vary
    # travel times from the trunk to the limbs and from the scalp to the tips.
    frames = []
    x = z = sway = bob = trail = fan = 0.
    for f in range(COUNTS['drag']):
        u, v = _offset(f)
        air = window(19, 32, UP, 313, f)
        effort = window(20, 34, 95, 111, f) + window(205, 217, 257, 273, f)
        sway += (1-exp(-1/(FPS*.108)))*(tanh((x-u)*FPS/925)-sway)
        bob += (1-exp(-1/(FPS*.125)))*(tanh((z-v)*FPS/650)-bob)
        trail += (1-exp(-1/(FPS*.112)))*(sway-trail)
        fan += (1-exp(-1/(FPS*.118)))*(trail-fan)
        x, z = u, v
        frames.append(Drag(f, x, z, air, effort, air*sway, air*bob, air*trail, air*fan,
                           _expression(f)))
    return frames


# A handful of proofs before full playback; one file per camera and pose.
KEYS = {'click': (26, 30, 39, 53, 96, BEAT+30, BEAT+39, BEAT+53, BEAT+96), 'drag': (44, 126, 226, 306)}
SPAN, DROP = 2220., 303.  # full-height orthographic shot about SHOULDERS, mm


def sequence(clip):
    return {'click': clicks, 'drag': drags}[clip]()


def frames(clip):
    """Render identical held poses once. Never reuse across the two studies."""
    first = {}
    for i, cue in enumerate(sequence(clip)):
        # The idle endpoints of the grab have no time-dependent articulation.
        key = cue if clip == 'click' or cue.air else cue.face
        yield first.setdefault(key, i)
