"""Fit the eyelid return and the orbit together, in mm."""
import bpy
import numpy as np

from .check import LIDS, PUSH as NAME, field, tree, triangles
from .profile import CONTROLS, PRESETS, add_key, follow, ramp, set_preset, slider, world_points

MAX, CHOSEN = 6, 5


def by_slot(head):
    mesh = head.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    tri = triangles(head)
    slot = field(mesh.loop_triangles, "material_index", "i", 1).ravel()
    return tri[slot == 3], tri[slot == 0]


def install(head, lid):
    """A broad orbital field. X/Z, the ears and upper cranium do not move."""
    assert np.allclose([head[k] for k in CONTROLS], PRESETS["C"])
    assert NAME not in head
    p = world_points(head)
    x, y, z = p.T
    u = abs(x)
    # Match the rim and its inserts. Fade towards the nose tip, under the
    # cheek, through the temples and into the forehead above the brow.
    weight = (ramp(1510, 1546, z) * ramp(1668, 1593, z)
              * ramp(143, 107, u) * ramp(10, 74, -y))
    delta = np.zeros_like(p)
    delta[1273:2999, 1] = -MAX * weight[1273:2999]
    fixed = {i for f in head.data.polygons if f.material_index in (1, 2) for i in f.vertices}
    delta[list(fixed)] = 0
    delta[np.r_[1053:1273, 3471:3761, 3811:4051, list(LIDS)], 1] = -MAX
    # A rigid push of the lash wing would cross the two side curtains.
    delta[3887:3995, 1] *= ramp(129, 110, u[3887:3995])
    face, _ = by_slot(head)

    def beneath(points):
        skin = tree(points, face)
        return np.array([skin.ray_cast((a, -230, c), (0, 1, 0))[0].y
                         for a, _, c in points[3761:3811]])

    delta[3761:3811, 1] = beneath(p + delta) - beneath(p)
    limits = ("Quiet L", "Quiet R", "Still")
    slider(head, NAME, delta, "仅配 C。眼眶与眼片向前 0–6 mm；5/6 是试装建议，0 回到 C。", *limits)
    offset = np.tile([0., -MAX, 0.], (len(lid.data.vertices), 1))
    follow(head, add_key(lid, NAME, offset), NAME, *limits)


def apply_preset(head, code):
    """Set all 13 controls together, including when returning from C+ to 04/A/B/C."""
    if NAME not in head or (code not in PRESETS and code != "C+"):
        raise ValueError("Expected a C+ head and one of 04/A/B/C/C+")
    head[NAME] = CHOSEN / MAX if code == "C+" else 0.
    set_preset(head, "C" if code == "C+" else code)
