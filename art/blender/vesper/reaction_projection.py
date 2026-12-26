"""Screen-space study, not sprite data. X right, Y down; dimensions in px."""
from math import cos, radians, sin, tau

from .reaction_cues import (COUNTS, DOWN, DROP, ROOT, SHOULDERS, SPAN, UP,
                            _offset, ease)

HEIGHT = 1943.3  # standing mm at the original 240-unit scale
FLOOR = 1020


def _project(h, x, z):
    # Round translation once, for both the rendered shoulder and the cursor.
    # The shoulder remains at its measured projection inside the full shot.
    k = h / SPAN
    dest = (470 + round(k*x) - 3*h//8,
            round(FLOOR - k*(SHOULDERS[2]+18.8-DROP+z)) - h//2)
    shoulder = (dest[0]+3*h//8, dest[1]+h/2-k*DROP)
    return h, dest, shoulder


def place(cue):
    return _project(864, cue.x, cue.z)


def pointer(frame, cue, shoulder):
    """Tip, opacity, pressed, outward ripple phase (or None)."""
    x, y = shoulder
    enter = ease(DOWN, 0, frame)
    leave = ease(UP, UP+19, frame)
    # After Up the cursor departs from the last position, not the falling body.
    if frame > UP:
        x, y = _project(864, *_offset(UP))[2]
    tip = (x+170*enter+213*leave, y+58*enter-61*leave)
    return tip, 1-leave, DOWN <= frame < UP, None



def tail(frame, cue, shoulder, k):
    """A projected proxy of the 16 segments. Recompute even on reused poses."""
    roll = cue.roll
    x, y = shoulder
    drop = k*(SHOULDERS[2]-ROOT[2])
    x, y = x+drop*sin(roll), y+drop*cos(roll)
    yield x, y
    length = HEIGHT*.61*k/16
    phase = tau*3*frame/COUNTS['drag']
    for i in range(16):
        t = i/15
        idle = (4+8*t)*sin(phase-2.2*t)
        angle = 27+49*t+133*t*t
        # Uncurl under gravity. No running clock while suspended:
        # successive segments respond to progressively older velocities.
        angle += (1-cue.air)*idle - cue.air*(10+23*t)
        angle += 34*(1-t)**1.5*cue.trail - 25*t*t*cue.fan + 12*t*cue.bob
        x += length*sin(radians(angle))
        y += length*cos(radians(angle))
        yield x, y
