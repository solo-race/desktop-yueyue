"""Two overlapping combs lead from the off-centre part into the half-up knot."""
from math import atan2, cos, degrees, hypot, pi, sin

import numpy as np

from .weave import SIDES, ease, hermite


def lining(loom):
    # Closed, fitted undercolour. The front stops high, *behind* the bangs.
    # Roll into the skull at the perimeter, rather than expose a cut edge.
    n, rows = 144, 42
    verts, faces, uv = [], [], []
    for inner in (False, True):
        start = len(verts)
        verts.append(loom.scalp.at(0, 0, -.8 if inner else 11)[0])
        uv.append((.5, 0))
        for i in range(1, rows+1):
            t = i/rows
            for j in range(n):
                a = 360*j/n
                end = np.interp(min(a, 360-a), [0, 24, 38, 57, 78, 95, 120, 155, 180],
                                [67, 63, 65, 76, 87, 89, 94, 100, 99])
                edge = end + 1.3*cos(9*pi*a/180)
                lift = -.8 if inner else 11. - 8.75*ease((t-.84)/.16)
                verts.append(loom.scalp.at(a, t*edge, lift)[0])
                uv.append((j/n, t))
        for j in range(n):
            k = (j+1) % n
            fan = [(start, start+1+j, start+1+k)]
            for i in range(rows-1):
                a = start+1+n*i
                fan.append((a+j, a+n+j, a+n+k, a+k))
            faces.extend([f[::-1] for f in fan] if inner else fan)
    bottom = 1+(rows-1)*n
    for j in range(n):
        a, b = bottom+j, bottom+(j+1) % n
        faces.append((b, a, start+a, start+b))
    loom.mesh("01.00 | parted scalp lining", "UP", "under", verts, faces, uv, 840, 300)


def sweep(loom, name, tone, path, side=1, steps=56):
    """Azimuthal equidistant chart of the scalp. XY and half-width in degrees;
    mid-surface elevation and half-depth in mm. Follow the part, not latitude."""
    path = hermite(path, steps)
    tangent = np.gradient(path[:, :2], axis=0)
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]

    def row(x, y, h, w, d, tx, ty):
        def cross(u):
            a, b = side*(x - ty*w*u), y + tx*w*u
            p, n = loom.scalp.at(degrees(atan2(a, -b)), hypot(a, b), h-.22*d*u*u)
            return p, n*d
        return cross

    rows = [row(*p, *t) for p, t in zip(path, tangent)]
    loom.ribbon("01" + name, "UP", tone, rows)


def coronet(loom):
    # Wide shallow gores. The front turns towards the ear; the back combs
    # diagonally. Stagger the valleys on either side of the same narrow part.
    curves = [
        [(0, -26, 9, 0, 0), (15, -32, 12, 9, 4), (32, -43, 11, 12, 4),
         (46, -52, 9, 9, 3), (61, -57, 6, 0, 0)],
        [(0, -16, 10, 0, 0), (18, -21, 13, 11, 4), (37, -29, 12, 14, 4),
         (57, -32, 8, 11, 3), (77, -36, 7, 0, 0)],
        [(0, -7, 9, 0, 0), (19, -7, 13, 10, 4), (43, -7, 12, 14, 4),
         (66, -1, 12, 15, 4), (81, 7, 13, 11, 4), (85, 26, 11, 0, 0)],
        [(0, 2, 9, 0, 0), (20, 5, 13, 9, 4), (48, 18, 13, 13, 4),
         (66, 38, 13, 15, 4), (73, 62, 7, 0, 0)],
        [(0, 12, 9, 0, 0), (21, 21, 13, 9, 4), (39, 34, 13, 13, 4),
         (51, 55, 13, 14, 4), (54, 77, 10, 0, 0)],
        [(0, 20, 10, 0, 0), (14, 30, 13, 9, 4), (28, 47, 14, 11, 4),
         (34, 67, 13, 13, 4), (32, 92, 9, 0, 0)],
        [(0, 29, 9, 0, 0), (7, 41, 13, 8, 4), (13, 57, 13, 10, 4),
         (15, 75, 14, 13, 4), (6, 99, 9, 0, 0)],
    ]
    for side, tag in SIDES:
        for j, knots in enumerate(curves):
            # Overlap under the opposite comb *before* emerging on our own
            # side. A visible valley, but no bare patch at the vertex.
            _, y0, *_ = knots[0]
            path = [(-6, y0-1.6, 8, 0, 0), (0, y0, 12.5, 6, 2.3),
                    (6, y0+(knots[1][1]-y0)*.32, 14, 7.8, 3.9), *knots[1:]]
            if j == 6:
                path.pop(2)
            path = [(x+side*(2.4-.44*j)*max(0, 1-x/48), y+side*sin(.91*j+.08*x),
                     h-(2.8, 1.8, .6, 0, 0, 0, 0)[j], w, d)
                    for x, y, h, w, d in path]
            sweep(loom, f".{j+1:02d} | silk comb {tag}", "body" if j in (0, 2, 4, 6) else "pearl",
                  path, side)
        for j, path in enumerate((
            [(-2, -13, 9, 0, 0), (7, -15, 14, 2.2, 1.6), (26, -14, 15.5, 6, 3),
             (51, -3, 16.8, 9, 4),
             (72, 19, 18, 10, 4), (71, 48, 18.5, 10, 4), (51, 73, 19, 9, 4),
             (30, 85, 18, 8, 4), (3, 97, 15, 0, 0)],
            [(-3, -3, 9, 0, 0), (9, -3, 14.4, 3, 1.8), (25, -1, 15.5, 7, 3),
             (47, 8, 16.2, 9, 4),
             (60, 29, 17.1, 11, 4), (58, 53, 17.4, 11, 4), (41, 74, 17.2, 9, 4),
             (22, 87, 17, 7, 4), (0, 96, 16, 0, 0)],
        )):
            varied = [(x, y+side*1.8*sin(.06*y), h, w, d)
                      for x, y, h, w, d in path]
            sweep(loom, f" | combed wing {j+1}.{tag}", ("body", "pearl")[j], varied, side, 86)
        # A slip catches the light just below the swept-back wing.
        sweep(loom, f" | slip over the ear.{tag}", "pearl", [
            (0, -17, 10, 0, 0), (12, -19, 15.5, 2.1, 1.3), (24, -22, 17.5, 4.2, 2.4),
            (42, -20, 19.5, 5.4, 2.6), (58, -10, 19.5, 5, 3.1),
            (72, 3, 21, 5.3, 3.2), (81, 20, 21.4, 5, 3),
            (81, 35, 21.6, 4, 2.6), (73, 54, 22.5, 3, 2),
            (58, 72, 23, 1.6, 1.3), (38, 81, 20.9, 0, 0)], side, 80)
    sweep(loom, " | soft nape fan", "body", [
        (1, 19, 9, 0, 0), (-2, 35, 14, 7, 4), (-3, 58, 15, 10, 4),
        (0, 78, 15, 9, 4), (2, 92, 16, 6, 4), (0, 100, 12, 0, 0)])
    # Two small returned lips, both in contact. No separated arch over the silhouette.
    sweep(loom, " | lifted part / bias crest", "pearl", [
        (4, 0, 11, 0, 0), (0, -3, 16, 1.7, 2.4), (-6, -9, 20, 3.3, 3.1),
        (-13, -17, 21, 3.1, 2.7), (-20, -30, 20, 2.4, 2), (-25, -43, 18, 0, 0)])
    sweep(loom, " | shorter parting lip", "body", [
        (-3, 4, 10, 0, 0), (3, -1, 15, 2.4, 2.3), (10, -6, 19, 3.5, 2.5),
        (18, -14, 21.5, 3.6, 2.8), (24, -26, 21.6, 2.8, 2.4),
        (26, -35, 21, 1.6, 1.5), (25, -44, 19, 0, 0)])


def fringe(loom):
    # Polar position, signed azimuth and half-spread (degrees); lift and
    # half-depth (mm). Every edge follows the same brow instead of intersecting
    # it as a flat chord. Keep the two garnet eyes open below an asymmetric split.
    def lock(name, tone, knots, facets=32):
        def row(p, a, w, h, d):
            def cross(u):
                point, normal = loom.scalp.at(a + w*u, p, h-.24*d*u*u)
                return point, normal*d
            return cross
        rows = [row(*p) for p in hermite(knots, 58)]
        loom.ribbon("02 | " + name, "BN", tone, rows, facets=facets)

    lock("01 right undercut", "body", [
        (14, -12, 0, 10, 0), (34, -23, 18, 13, 4), (54, -33, 16, 14, 5),
        (70, -40, 12, 13, 5), (83, -43, 7, 13, 4), (94, -44, 3, 14, 2),
        (104, -50, 0, 15, 0)])
    lock("02 left undercut", "body", [
        (17, 19, 0, 10, 0), (37, 29, 17, 12, 4), (55, 37, 15, 14, 5),
        (71, 43, 12, 14, 5), (86, 46, 6.5, 14, 4), (101, 49, 0, 15, 0)])
    lock("03 falling left petal", "pearl", [
        (6, 18, 0, 10, 0), (25, 15, 21, 13, 5), (43, 19, 18, 15, 5),
        (61, 24, 15, 15, 5), (76, 28, 10, 16, 4.6), (86, 31, 5, 16, 2.7),
        (95, 38, 0, 14, 0)])
    lock("04 cut-in forelock", "body", [
        (16, 4, 0, 9, 0), (37, 3, 14, 12, 4), (56, 2, 12, 12, 5),
        (73, 3, 9, 13, 4.5), (85, 7, 3.8, 14, 2.4), (92, 11, 0, 13, 0)])
    lock("05 long crescent sweep", "pearl", [
        (5, 7, 0, 9, 0), (24, -9, 20, 14, 4), (43, -16, 18, 15, 5),
        (59, -20, 15, 16, 5), (73, -24, 11, 15, 4.4), (83, -28, 6, 15, 3.4),
        (88, -30, 2.9, 15, 2), (93, -34, 0, 14, 0)])
    lock("06 cleft-point inset", "body", [
        (29, -11, 0, 10, 0), (47, -9, 10, 12, 4), (63, -9, 8, 13, 4),
        (80, -10, 5.6, 15, 3.5), (91, -7, 3.2, 15, 2.4), (98, 1, 0, 12, 0)])
    lock("07 parting / falling quill", "pearl", [
        (13, 6, 0, 12, 0), (32, -1, 8, 17, 3), (51, -4, 10, 18, 4.3),
        (66, -4, 10, 18, 4.4), (81, -2, 8, 18, 4), (92, 3, 4.5, 17, 2.4),
        (100, 12, 0, 12, 0)])
    lock("08 narrow return", "glint", [
        (24, -27, 0, 16, 0), (36, -26, 1.4, 18.8, 1), (55, -27, 3, 21.8, 2),
        (72, -30, 3, 20.6, 2),
        (85, -34, 1.5, 19, 1.3), (97, -37, 0, 13, 0)], 20)
    lock("09 inner comma", "body", [
        (24, -12, 0, 13, 0), (40, -14, 1.1, 19.3, 1), (62, -15, 2.1, 21.9, 1.6),
        (72, -17, 2.8, 20.4, 1.9), (80, -17, 1.7, 18, 1.6), (94, -13, 0, 13, 0)], 20)
    lock("10 swept accent", "glint", [
        (11, 7, 0, 11, 0), (27, 8, 1.5, 18.2, 1.2), (45, 13, 3, 21, 2),
        (63, 17, 4.2, 21.5, 2.4),
        (80, 21, 2.1, 18, 2), (93, 28, 0, 15, 0)], 24)
    lock("11 spun edge", "pearl", [
        (31, 2, 0, 15, 0), (49, 5, 1, 20.3, .9), (70, 7, 1.6, 20, 1.3), (83, 10, 1.2, 18, .9),
        (90, 18, 0, 12, 0)], 16)
    lock("12 lash fine", "body", [
        (10, 4, 0, 12, 0), (35, -3.8, 1.2, 20.8, 1), (58, -7, 1.8, 23, 1.4),
        (74, -9, 2.3, 22, 1.5), (91, -7, 1.9, 18, 1.5),
        (101, -3, 0, 11, 0)], 16)
    lock("13 glancing wisp", "pearl", [
        (20, 15, 0, 14, 0), (36, 26, 1, 19.8, 1), (54, 30, 2, 21.3, 1.9),
        (73, 35, 2.8, 20, 2), (86, 37, 1.8, 18, 1.5),
        (97, 40, 0, 14, 0)], 20)


def dress(loom):
    lining(loom)
    coronet(loom)
    fringe(loom)
