"""Screen-space study, not sprite data. X right, Y down; dimensions in px."""
from math import cos, radians, sin, tau

from .reaction_cues import (BEAT, COUNTS, DOWN, DROP, ROOT, SHOULDERS, SPAN, UP,
                            Drag, _offset, ease, window)

HEIGHT = 1943.3  # standing mm at the original 240-unit scale
FLOOR = 1020
TAPS = (7, 13, 19)


def _project(h, x, z):
    # Round translation once, for both the rendered shoulder and the cursor.
    # The shoulder remains at its measured projection inside the full shot.
    k = h / SPAN
    dest = (470 + round(k*x) - 3*h//8,
            round(FLOOR - k*(SHOULDERS[2]+18.8-DROP+z)) - h//2)
    shoulder = (dest[0]+3*h//8, dest[1]+h/2-k*DROP)
    return h, dest, shoulder


def place(cue):
    return _project(864, cue.x, cue.z) if isinstance(cue, Drag) else _project(1056, 0., 0.)


def pointer(frame, cue, shoulder):
    """Tip, opacity, pressed, outward ripple phase (or None)."""
    x, y = shoulder
    if isinstance(cue, Drag):
        enter = ease(DOWN, 0, frame)
        leave = ease(UP, UP+19, frame)
        # After Up the cursor departs from the last position, not the falling body.
        if frame > UP:
            x, y = _project(864, *_offset(UP))[2]
        tip = (x+170*enter+213*leave, y+58*enter-61*leave)
        return tip, 1-leave, DOWN <= frame < UP, None
    side, f = (-1 if frame < BEAT else 1), frame % BEAT
    away = ease(7, 0, f)+ease(22, 35, f)
    tip = (x+side*(98+186*away), y-6-47*away)
    ring = next(((f-t)/8 for t in reversed(TAPS) if t <= f < t+8), None)
    return tip, window(0, 5, 76, 96, f), ring is not None and ring < .25, ring


def tail(frame, cue, shoulder, k):
    """A projected proxy of the 16 segments. Recompute even on reused poses."""
    drag = isinstance(cue, Drag)
    roll = cue.roll if drag else 0.
    x, y = shoulder
    drop = k*(SHOULDERS[2]-ROOT[2])
    x, y = x+drop*sin(roll), y+drop*cos(roll)
    yield x, y
    length = HEIGHT*.61*k/16
    phase = tau*3*frame/COUNTS['drag' if drag else 'click']
    for i in range(16):
        t = i/15
        idle = (4+8*t)*sin(phase-2.2*t)
        angle = 27+49*t+133*t*t
        if drag:
            # Uncurl under gravity. No running clock while suspended:
            # successive segments respond to progressively older velocities.
            angle += (1-cue.air)*idle - cue.air*(10+23*t)
            angle += 34*(1-t)**1.5*cue.trail - 25*t*t*cue.fan + 12*t*cue.bob
        else:
            angle += idle - 7*cue.fold
        x += length*sin(radians(angle))
        y += length*cos(radians(angle))
        yield x, y
