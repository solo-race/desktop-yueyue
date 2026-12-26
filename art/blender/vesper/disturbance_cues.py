"""Four isolated beats. Camera frames at 30 Hz; authored activity clocks at 60 Hz."""
from dataclasses import dataclass
from math import pi, sin

from .reaction_cues import FPS, Face, ease, window


@dataclass(frozen=True)
class Cue:
    action: str
    tick: float
    gaze: tuple
    face: Face
    # Offsets from this particular activity, in degrees. No pose interpolation.
    yaw: float = 0.
    nod: float = 0.
    roll: float = 0.
    ribs: float = 0.
    lead: float = 0.  # diagonal foot placement retained into the next stride


TAPS = {'walk': (33,), 'read': (34,), 'type': (41,), 'again': (43, 78, 89)}
COUNTS = {'walk': 144, 'read': 150, 'type': 190, 'again': 270}
KEYS = {
    'walk': (18, 37, 46, 60, 85, 94, 99, 120),
    'read': (8, 31, 42, 58, 85, 103, 139),
    'type': (17, 41, 52, 72, 96, 124, 159),
    'again': (14, 58, 76, 92, 103, 126, 155, 184, 222, 266),
}


def _ramp(f, start, stop):
    """Integral of a linear speed ramp from zero to one frame per frame."""
    x = min(max(0., f-start), stop-start)
    return x*x/(2*(stop-start)) + max(0., f-stop)


def travel(f):
    # Unwrapped stride pairs, also used to move the floor under the follow shot.
    return 1 + (_ramp(f, 96, 102) - _ramp(-f, -42, -36))/36


def _walk(f):
    if f < 42 or f >= 96:
        action, phase = 'Stride', travel(f) % 1
    elif f < 90:
        action, phase = 'PlantLeft', min(1., (f-42)/9)
    else:
        action, phase = 'Lift', (f-90)/6
    # Eyes go back first. Let the sternum catch up only as both feet load.
    glance = window(34, 38, 76, 82, f)
    turn = window(37, 53, 79, 96, f)
    nod = (2.3*window(36, 41, 41, 47, f) - 3*window(43, 55, 56, 68, f)
           + 2*window(75, 83, 83, 95, f))
    face = Face(window(39, 51, 79, 96, f), window(45, 48, 49, 54, f))
    # Lift and pan together; a large lateral slide alone reaches the
    # corner of the orbital lining, especially with the Pout lids.
    gaze = (-.43*glance+.25*turn, (-.33+.19*turn)*glance)
    return Cue(action, phase, gaze, face,
               -29*turn, nod, -3*window(49, 63, 71, 86, f), -10*window(42, 56, 76, 92, f),
               window(42, 51, 96, 105, f))


def _page(tick, glance, target):
    # Follow the printed corner across the spine and back, not a frozen iris.
    u = min(1., max(0., (tick-24)/52))
    x, y = -.25+.51*u, .55-.27*sin(pi*u)
    return x+(target[0]-x)*glance, y+(target[1]-y)*glance


def _read(f):
    # Fingers keep pinching the same corner while the other hand bears down.
    # Ease through ticks 38..44, then 44..50. No sheet reversal or time jump.
    tick = min(120., max(0., 44-2*_ramp(-f, -43, -37)+2*_ramp(f, 90, 96)))
    glance = window(35, 39, 74, 81, f)
    turn = window(40, 57, 78, 96, f)
    gaze = _page(tick, glance, (-.35+.17*turn, -.5+.35*turn))
    face = Face(.93*window(41, 54, 75, 92, f),
                .16*window(49, 59, 65, 72, f) + window(73, 78, 80, 86, f))
    return Cue('TurnPage', tick, gaze, face, -23*turn,
               -25*turn+2.6*window(56, 69, 70, 81, f), 4.2*window(46, 61, 72, 92, f))


def _type(f):
    # The last K actually bottoms and releases. Reuse the withdrawal and
    # return from Review; extend only its stationary, off-switch interval.
    t = 2*(f-48-min(52, max(0, f-67)))
    action, tick = ('Review', t) if 0 <= t < 84 else ('Type', t % 96 if t < 0 else t-84)
    screen = min(1., max(0., min(t, 80-t)/16))
    glance = window(43, 49, 91, 98, f)
    # Counter the source's rising 17° look while turning *away* from the
    # display. Catch the monitor again before finding the home keys.
    turn = window(48, 68, 95, 115, f)
    x, y = .06+(.19+.27*ease(99, 109, f))*screen, .42-.34*screen
    gaze = (x+(-.20+.035*turn-x)*glance, y+(-.12-y)*glance)
    face = Face(window(45, 58, 96, 114, f),
                window(48, 51, 52, 56, f)+.22*window(70, 81, 89, 98, f))
    return Cue(action, tick, gaze, face, -45*turn,
               -8*turn-3*window(58, 67, 68, 78, f)+2*window(85, 93, 94, 101, f),
               -3.5*window(66, 79, 87, 109, f))


def _again(f):
    # Finish a page. A warning glance gives way to the text. Two more taps
    # catch her returning: a short check, then a long silent stare and a "no".
    tick = 60+2*f if f < 30 else min(120, max(0, 2*(f-200)))
    warning = window(46, 58, 63, 80, f)
    startle = window(79, 84, 85, 95, f)
    turn = window(93, 115, 178, 197, f)
    shake = (-10*window(136, 143, 143, 153, f)+9*window(143, 153, 153, 162, f)
             -4*window(153, 162, 162, 170, f))
    # Hand off the existing ink exclusively behind fully closed lids.
    blank = window(100, 104, 172, 175, f)
    close = window(93, 99, 105, 113, f)+window(166, 171, 176, 182, f)
    blink = (.28*window(49, 56, 59, 69, f) + .36*window(79, 83, 84, 89, f)
             + close + (1-close)*window(99, 107, 169, 176, f)*(.19+.11*ease(127, 143, f)))
    pout = (.72*window(45, 55, 65, 79, f)+window(80, 91, 169, 190, f)
            -.46*window(99, 114, 169, 182, f))
    look = window(44, 47, 64, 69, f)+window(79, 84, 167, 181, f)
    if 30 <= f < 200:
        x = .26-.51*ease(35, 157, f)
        gaze = (x+(-.19+.10*turn-x)*look, .55-.69*look)
    else:
        gaze = _page(tick, 0., (0., 0.))
    nod = (-15*warning-4*startle+2.5*window(90, 96, 97, 105, f)
           -34*turn+2*window(120, 143, 157, 169, f))
    return Cue('TurnPage', tick, gaze, Face(pout, blink, blank=blank),
               -15*warning-5*startle-20*turn+shake, nod, 2*warning-3.2*window(106, 128, 146, 165, f))


def cue(clip, f):
    c = {'walk': _walk, 'read': _read, 'type': _type, 'again': _again}[clip](f)
    assert all(0 <= v <= 1 for v in vars(c.face).values()), (clip, f, c)
    assert c.face.blank in (0, 1) or c.face.blink == 1
    assert max(map(abs, c.gaze)) <= 1
    return c


def frames(clip):
    """Only identical absolute rig poses may share a pair of renders."""
    first = {}
    for f in range(COUNTS[clip]):
        yield first.setdefault(cue(clip, f), f)
