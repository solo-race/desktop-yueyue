"""K1 C · Contour. Sculpt ST in rest-space mm, retaining the standing pose."""
from pathlib import Path

import bpy
import numpy as np

BODY, HEAD, RIG, GUIDE = "BaseMesh", "Gunner.Head", "armature", "Neck | posed normal guide"
SIDES = {"L": 1, "R": -1}
ARMS = ("upperarm", "forearm", "hand")
LEGS = ("thigh", "shin", "foot")


def smooth(t):
    t = np.clip(t, 0, 1)
    return t*t*(3-2*t)


def array(items, attr, width, dtype):
    a = np.empty(len(items)*width, dtype=dtype)
    items.foreach_get(attr, a)
    return a.reshape(-1, width)


def local(ob):
    return array(ob.data.vertices, "co", 3, "f")


def world(ob, evaluated=False):
    if evaluated:
        ob = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = np.asarray(ob.matrix_world)
    return local(ob) @ m[:3, :3].T + m[:3, 3]


def joints(rig, side, names, posed=True):
    def head(name):
        key = name + "." + side.lower()
        return rig.pose.bones[key].head if posed else rig.data.bones[key].head_local
    return 1000 * np.array([rig.matrix_world @ head(n) for n in names], dtype=float)


def axes(start, end, sign):
    axis = (end - start) / np.linalg.norm(end - start)
    across = np.cross(axis, [0, 1, 0])
    across /= np.linalg.norm(across)
    return np.array([sign * across, np.cross(across, axis), axis])


def curve(at, stations, values):
    """Hermite falloffs with level ends and no tangent across a change of direction."""
    h, y = np.array(stations), np.array(values, float)
    m = np.gradient(y, h)
    m[[0, -1]] = 0
    slopes = np.diff(y) / np.diff(h)
    m[1:-1][slopes[1:] * slopes[:-1] <= 0] = 0
    x = np.clip(at, h[0], h[-1])
    i = np.searchsorted(h[1:-1], x)
    span = h[i+1]-h[i]
    t = (x-h[i]) / span
    return (y[i] + (y[i+1]-y[i])*smooth(t)
            + span*t*(1-t)*((1-t)*m[i] - t*m[i+1]))


def arms(p, rig):
    delta = np.zeros_like(p)
    for side, sign in SIDES.items():
        a, b, c = joints(rig, side, ARMS, posed=False)
        mask = (sign * (p[:, 0]-a[0]) > -21) & (p[:, 2] > 1190)
        parts = []
        for i, (root, tip) in enumerate(((a, b), (b, c))):
            basis = axes(root, tip, sign)
            u, v, along = ((p[mask]-root) @ basis.T).T
            t = i + along/np.linalg.norm(tip-root)
            # Cross-section midlines from the unedited T mesh; not bone-centred.
            u -= curve(t, [0, .3, .6, 1, 1.25, 1.52, 1.8], [-10, -11, -10, -5, -7, -6, -1])
            v -= curve(t, [0, .45, .85, 1, 1.23, 1.55, 1.8], [-1, -1.5, -3, -2, 2, 2.5, 1])
            # Preserve the cap, then take progressively more past the biceps.
            # Release over the forearm well before the hand blend.
            h = [-.075, .12, .3, .44, .55, .7, .82, .95, 1.08, 1.2, 1.31, 1.46, 1.64, 1.81]
            dw = curve(t, h, [0, .075, .115, .14, .174, .205, .207, .19,
                              .18, .173, .146, .098, .041, 0])
            dd = curve(t, h, [0, .068, .137, .167, .185, .19, .179, .14,
                              .085, .094, .106, .087, .037, 0])
            parts.append((-u*dw)[:, None]*basis[0] + (-v*dd)[:, None]*basis[1])
            if i == 0:
                blend = smooth((t-.84)/.32)[:, None]
        delta[mask] = (1-blend)*parts[0] + blend*parts[1]
    return delta


def lower(p, rig):
    x, y, z = p.T
    middle = np.mean([joints(rig, side, LEGS, posed=False)[0, 0] for side in SIDES])
    lateral = abs(x-middle)
    # Measured lateral and medial outlines, with a virtual medial rail through
    # the pelvis. Scale *between* them instead of moving the whole leg inwards.
    h = [160, 210, 250, 300, 350, 400, 440, 480, 530, 600, 650, 700, 750,
         790, 820, 850, 890, 920, 960, 1005, 1040, 1070]
    outside = curve(z, h, [108, 117, 127, 136, 140, 136, 133, 134, 137, 150, 163, 171,
                            177, 184, 187, 186, 184, 182, 174, 157, 135, 123])
    inside = curve(z, h, [53, 52, 45, 33, 27, 35, 37, 33, 27, 26, 27, 23,
                           15, 10, 7, 12, 18, 21, 22, 18, 12, 10])
    take = [0, 1.1, 3.8, 5.6, 5.4, 3.6, 3.1, 3.5, 4.2, 6.6, 9.6, 13, 15.4,
            17.4, 16.5, 12.6, 7.9, 6.6, 5.7, 4.5, 1.4, 0]
    release = [0, 1.2, 3.1, 4.6, 4.8, 3.7, 3.1, 3.4, 3.9, 4.3, 3.8,
               2.8, 1.5, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    u = (lateral-inside)/(outside-inside)
    # A rounded start avoids a new ridge at the medial rail in the joined trunk.
    u = np.where(u < .15, np.maximum(u, 0)**2/.30, u-.075)/.925
    dx = curve(z, h, release)*(1-u) - curve(z, h, take)*u
    delta = np.zeros_like(p)
    delta[:, 0] = np.sign(x-middle)*dx
    # Remove front and back volume separately, preserving the saddle and
    # the low-back hollow. Rear release starts well above the thigh root.
    front = curve(z, h, [0, 1.2, 2.7, 3.8, 3.4, 3, 2.8, 3.2, 3.8, 6.5,
                         9, 12.2, 14, 14.3, 13, 12.5, 13.4, 14, 11.2, 4.3, 1.2, 0])
    rear = curve(z, h, [0, 1.9, 5.5, 8, 7.5, 4.6, 3, 3, 3.8, 6,
                        9, 12.8, 14.5, 15, 15.7, 14.2, 12.7, 15.1, 12, 4.8, 1.3, 0])
    mid_y = curve(z, h, [20, 23, 26, 27, 22, 9, -8, -22, -26, -33, -30,
                        -24, -19, -20, -13, -5, -9, -12, -15, -25, -27, -28])
    radius = curve(z, h, [33, 37, 46, 55, 62, 60, 57, 56, 59, 75, 87, 99,
                          111, 117, 126, 130, 139, 141, 138, 118, 108, 105])
    v = (y-mid_y) / radius
    saddle = (smooth((z-720)/58)*smooth((866-z)/44)*(1-smooth((lateral-20)/54))
              * (1-smooth((abs(y+10)-42)/65)))
    delta[:, 1] = (-v*np.where(v < 0, front, rear)) * (1-saddle)
    return delta


def ease_back(p):
    """Round the scapular ridge, not the pivot. Release into nape, side ribs and cap."""
    x, y, z = p.T
    u = abs(x-1.5)
    h = [1120, 1150, 1180, 1200, 1220, 1240, 1255, 1270, 1285,
         1300, 1315, 1330, 1345, 1355, 1365, 1372]
    peak = curve(z, h, [86, 95, 103, 109, 114, 117.1, 118.5, 118.6, 117.3,
                        114.7, 110.9, 105.7, 99, 93.7, 86.2, 81])
    shelf = curve(z, [1160, 1200, 1260, 1290, 1320, 1340, 1372],
                  [33, 42, 54, 62, 52, 26, 8])
    fall = curve(z, [1160, 1200, 1240, 1280, 1300, 1340, 1372],
                 [.0048, .0045, .0036, .0028, .00224, .00162, .0017])
    hollow = curve(z, [1160, 1200, 1240, 1280, 1300, 1340, 1372],
                   [5, 5, 4, 3, 2, 0, 0])
    surface = peak - fall*np.maximum(u-shelf, 0)**2 - hollow*(1-smooth(u/shelf))
    weight = .94*smooth((z-1122)/95)*smooth((1372-z)/25)*smooth((y-42)/55)*smooth((198-u)/64)
    return np.minimum(surface-y, 0)*weight


def contour(p):
    """Refine B without moving the armature. Input is B in neutral world mm."""
    x, y, z = p.T
    u = abs(x-1.5)
    d = np.zeros_like(p)
    # Lateral envelope. Do not excavate the waist or move the medial thigh.
    h = [580, 655, 700, 750, 790, 825, 855, 882, 910, 935, 970,
         1005, 1035, 1055, 1080, 1105, 1125, 1145, 1160, 1175,
         1195, 1220, 1240, 1260, 1280, 1305, 1330]
    take = [0, 1.3, 3.5, 5.2, 6.8, 7.8, 8.5, 8.5, 8.4, 8.5, 8.2,
            6.8, 3.7, .8, -1.4, -.8, 1.3, 6.1, 8.6, 10.3,
            11.9, 10.1, 8.5, 6.1, 3, 1, 0]
    extent = curve(z, h, [140, 151, 158, 161, 166, 171, 174, 176, 176, 174,
                           166, 152, 136, 127, 119, 121, 127, 136, 143, 148,
                           154, 154, 155, 159, 168, 173, 183])
    flank = u/extent
    d[:, 0] = -np.sign(x-1.5)*curve(z, h, take)*flank * (
        1-smooth((u-150)/58)*smooth((z-1090)/65))*smooth((u-15)/91)
    # Soften the abdomen; preserve the small landmark without a separate dimple.
    a = curve(z, [790, 857, 927, 965, 1005, 1050, 1080, 1125, 1150, 1180, 1250, 1300],
              [0, 1.8, 5.3, 6, 3.8, 2.8, 4.3, 4.8, 5.4, 3.2, 0, 0])
    d[:, 1] += a*smooth((-y-14)/110)*smooth((205-u)/54)
    d[:, 1] -= curve(z, [790, 850, 933, 1005, 1080, 1160, 1220, 1280, 1330],
                     [0, 2.5, 3.5, 1.7, 0, 4.2, 5, 3, 0])*smooth((y-12)/90)*smooth((205-u)/54)
    center = curve(z, [934, 953, 973, 997, 1020], [-141, -142, -140.6, -138, -136])
    d[:, 1] += .84*(center+.0018*u*u-y)*smooth((34-u)/25)*smooth((-y-90)/32)*(
        smooth((z-937)/27)*smooth((1012-z)/23))
    # Open the profile turn over the lower chest, then blend to a continuous
    # section instead of uniformly scaling the original relief.
    side = smooth((u-5)/70)
    fold = smooth((z-1133)/40)*smooth((1250-z)/70)*smooth((-y-45)/65)*smooth((165-u)/29)
    lift = .44*(-y-141+.003*np.maximum(u-70, 0)**2)*fold*side
    d[:, 2] += lift
    v = z+lift
    mid = curve(v, [1110, 1145, 1170, 1200, 1225, 1250, 1270, 1290, 1315],
                [138, 140, 140, 139, 137, 129, 115, 95, 75])
    oval = .00178*u*u + .004*np.maximum(u-95, 0)**2
    crest = np.exp(-.5*((u-84)/35)**2) + np.exp(-.5*((u+84)/35)**2)
    # Blend an arc into the rib oval with a smooth maximum. This rounds
    # both the crest and its lower return instead of leaving two corners.
    arc = 151.5 - 0.0081*(v-1218-0.1*(u-72))**2
    rise = 11*np.logaddexp(0, (arc-mid+10)/11)
    surface = -mid + oval - rise*crest
    soften = smooth((v-1106)/56)*smooth((1324-v)/67)*smooth((-y-48)/51)*smooth((167-u)/31)
    d[:, 1] += 0.96*(surface-y)*soften*(1-.18*smooth((u-82)/49))
    # Meet the centre of the upper thorax before the neck seam.
    d[:, 1] -= 7*smooth((-y-25)/38)*smooth((77-u)/54)*(
        np.exp(-.5*((v-1296)/15)**2)*smooth((1350-v)/19))
    # Ease the outward turn at the lateral edge into the side ribs.
    d[:, 0] -= np.sign(x-1.5)*3.8*smooth((u-103)/49)*smooth((184-u)/30)*(
        smooth((-y-60)/47)*smooth((z-1163)/42)*smooth((1291-z)/57))
    # Small lift beside the neck, lower the outside cap, release down the arm.
    xs = [50, 72, 90, 103, 121, 143, 161, 181, 195, 210, 223, 240, 270, 310]
    shoulder = smooth((z-1215)/115)*smooth((1372-z)/20)
    d[:, 0] -= np.sign(x-1.5)*shoulder*curve(u, xs,
        [0, 0, .5, 1.5, 3, 4.7, 5.7, 6, 5.2, 3.8, 3.1, 2.5, 1.3, 0])
    d[:, 2] += shoulder*curve(u, xs,
        [0, 1.6, 3, 1.8, -1.8, -6.1, -9.2, -11, -11.5, -10.2, -8, -5.8, -2.5, 0])
    d[:, 1] += ease_back(p+d)
    return d


def coordinates(body, rig):
    p = world(body)*1000
    coords = local(body)
    d = lower(p, rig) + arms(p, rig)
    d += contour(p+d)
    d *= .001
    moved = (d != 0).any(axis=1)
    coords[moved] += d[moved] @ np.linalg.inv(np.asarray(body.matrix_world)[:3, :3]).T
    return coords


def set_skin(body, coords):
    body.data.vertices.foreach_set("co", coords.ravel())
    body.data.update()
    bpy.context.view_layer.update()


def require_files():
    """A local append can leave provenance without any linked datablocks."""
    for library in bpy.data.libraries:
        if not library.users_id or library.packed_file:
            continue
        if not Path(bpy.path.abspath(library.filepath, library=library.parent)).is_file():
            raise FileNotFoundError(f"Missing private library: {library.name}")
    for image in bpy.data.images:
        if image.source == "FILE" and not image.packed_file:
            if not Path(bpy.path.abspath(image.filepath, library=image.library)).is_file():
                raise FileNotFoundError(f"Missing private texture: {image.name}")


def reopen(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    assert Path(bpy.data.filepath) == path
    require_files()
    scene = bpy.context.scene
    rig = scene.objects[RIG]
    assert scene.frame_current == 1 and not (rig.animation_data and rig.animation_data.action)
    assert len(rig.data.bones) == 65
    return scene


def build(inputs, out):
    from .verify import reference, verify

    control = reference(reopen(inputs["st"]))
    # Start from the untouched pose, not the scene used for the FK probes.
    scene = reopen(inputs["st"])
    body, rig = scene.objects[BODY], scene.objects[RIG]
    coords = coordinates(body, rig)
    set_skin(body, coords)
    scene["study"] = "K1 ST / Proportion 01 / C - local study only"
    path = out / "C-contour.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True, relative_remap=True)
    verify(reopen(path), control, coords)
