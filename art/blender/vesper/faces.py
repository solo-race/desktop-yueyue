"""笺 · six facial studies on the live Vesper head, not a posed copy."""
from dataclasses import dataclass

from crescent.profile import world_points
from reed import opened
from reed.surface import CAP, HEAD, QUILLS, put
from reed.validation import bvh, expression, skin
from .face_eyes import lids, look, rim
from .face_forms import FLUSH, PRESS, TINT, brows, ink, mouth, opening
from .studio import save

MODEL = 'Vesper-Expressions.blend'
UP, DOWN = '笺 · 上望', '笺 · 下望'


@dataclass(frozen=True)
class Study:
    title: str
    blink: float
    gaze: float      # horizontal, before the native blink attenuation
    rise: float      # actual vertical travel in mm, zero when closed
    eye: dict
    brow: tuple      # inner, peak, tail in mm
    lip: dict

    def channels(self):
        return tuple(f'笺 · {part} · {self.title}' for part in '睑眉口')


# The two challenging looks share a brow; the lid edge and lips distinguish them.
SET_BROW = (-15, -10, 0)
STUDIES = {
    'Calm': Study('平静', .08, .04, -.5,
                  dict(upper=1., lower=.5, tilt=-.7), (-5, -1, -5),
                  dict(width=1.09, bend=4.6)),
    'Happy': Study('开心', 1., 0., 0.,
                   dict(arch=18., tilt=-3.8, upper=1., lower=-5., recess=5., seal=6.5), (-1, 6, -5),
                   dict(smile=.86, breath=.09, bend=6.4, bias=.85)),
    'Smug': Study('得意', 0., 0., 0.,
                  dict(upper=-2.2, lower=1.4, inner=-5.7, outer=.6), SET_BROW,
                  dict(width=.99, bend=5.35)),
    'Surprise': Study('吃惊', 0., 0., 2.,
                      dict(upper=4.3, lower=-2.1, inner=-1., outer=1.4), (4, 6, 2.5),
                      dict(breath=.93, width=.63, square=True, bend=2.9)),
    'Pout': Study('不满', 0., 0., 0.,
                  dict(upper=.2, inner=-9., outer=3.2), SET_BROW,
                  dict(width=.89, bend=-.35, pinch=3.45)),
    'Sleepy': Study('困倦', .315, 0., -2.8,
                    dict(upper=.1, lower=2.8, inner=-6.8, outer=.6, recess=1.2), (-15, -13.5, -15),
                    dict(bend=-.5)),
}


def sculpt(scene):
    head = scene.objects[HEAD]
    p = world_points(head)
    tufts = world_points(scene.objects[QUILLS])
    border = rim(p, world_points(scene.objects[CAP]))
    face = bvh(p, skin(head))
    smile, vowel = opening(head, p, 'Joy'), opening(head, p, 'O')

    def control(name, note):
        head[name] = 0.
        head.id_properties_ui(name).update(min=0., max=1., default=0., precision=3, description=note)

    control(TINT, '沿眉片和真实唇缝加深；0 保持原妆色。')
    control(PRESS, '闭唇时淡化唇线中段，保留两端。')
    control(FLUSH, '不满时从两颊透红至鼻梁。')
    for name, dz in ((UP, 6.), (DOWN, -8.)):
        control(name, f'眼色与高光一起移动 {dz:g} mm。下望配合垂睑，全闭时两项归零。')
        put(head, look(p, dz), head, name, 1.)
    for study in STUDIES.values():
        eye, brow, lip = study.channels()
        for name in (eye, brow, lip):
            control(name, f'{study.title}，本区单选；配合 Fcl_EYE_Close = {study.blink:g}。')
        expression(scene, study.blink)
        for obj, d in lids(scene, p, tufts, border, **study.eye).items():
            put(scene.objects[obj], d, head, eye, 1.)
        put(head, brows(p, face, *study.brow), head, brow, 1.)
        put(head, mouth(p, smile, vowel, **study.lip), head, lip, 1.)
    ink(head, p, STUDIES['Pout'].channels()[2])
    expression(scene)


def pose_face(scene, label):
    """Set the authoring values for a single still. None restores Vesper."""
    head = scene.objects[HEAD]
    for name, study in STUDIES.items():
        for channel in study.channels():
            head[channel] = float(name == label)
    study = STUDIES[label] if label is not None else None
    rise = study.rise if study else 0.
    head[UP], head[DOWN] = max(0., rise/6), max(0., -rise/8)
    head[TINT] = float(study is not None)
    head[PRESS] = float(label in ('Smug', 'Pout', 'Sleepy'))
    head[FLUSH] = float(label == 'Pout')
    head.update_tag()
    expression(scene, study.blink, study.gaze) if study else expression(scene)


def build(inputs, out):
    scene = opened(inputs['vesper-yueyue'])
    sculpt(scene)
    pose_face(scene, 'Calm')
    save(out / MODEL, scene.objects[HEAD])
