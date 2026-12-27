"""Insert the active silent refusal at a loaded pose, leaving the rest of it alone."""
from dataclasses import replace

from .disturbance_cues import cue
from .reaction_cues import Click, Face, window


def refusal(hold, yaw, nod, sign=1):
    """Use the approved stare and shake behind the same two closed-lid handoffs.

    yaw/nod are the centre of the shake in this activity's own local frame.
    A gesture such as the folded grip already has fully closed eyes at entry.
    """
    for frame in range(92, 182):
        c = cue('again', frame)
        f = c.face
        weight = window(92, 99, 176, 182, frame)
        turn = window(92, 115, 165, 182, frame)

        def mix(a, b, t):
            return a+(b-a)*t

        # Remove the source's reading-specific turn, not its yaw oscillation.
        shake = c.yaw+20 if 136 <= frame <= 170 else 0.
        face = Face(mix(hold.face.pout, f.pout, weight),
                    mix(hold.face.blink, f.blink, weight), blank=f.blank)
        assert face.blank in (0., 1.) or face.blink == 1.
        aim = mix(hold.yaw, yaw, turn) + sign*shake
        tilt = mix(hold.nod, nod, turn) + 2*window(120, 143, 157, 169, frame)
        extra = {}
        if not isinstance(hold, Click):
            extra = dict(roll=hold.roll+sign*c.roll,
                         gaze=tuple(mix(a, b, turn) for a, b in zip(hold.gaze, c.gaze)))
        yield replace(hold, face=face, yaw=aim, nod=tilt, **extra)
