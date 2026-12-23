"""Centres in chair space, in millimetres. The desk can appear after the seat."""
from mathutils import Vector

from . import everyday, furniture
from .form import Kit

PROPS = {
    'Chair': furniture.chair, 'Desk': furniture.desk, 'Tower': everyday.tower,
    'Monitor': everyday.monitor, 'Keyboard': everyday.keyboard, 'Mouse': everyday.mouse,
    'Book': everyday.book, 'Volume': everyday.volume,
}
REST = {'Chair': (0, 0, 0)}
DESK = {**REST, 'Desk': (0, -625, 0)}
LAYOUT = {
    'rest': REST,
    'read': {**DESK, 'Book': (0, -392, 735), 'Volume': (380, -565, 735)},
    'work': {**DESK, 'Keyboard': (-28, -360, 735), 'Mouse': (-290, -332, 735),
             'Monitor': (0, -785, 735), 'Tower': (587, -715, 735)},
}


def create(name):
    kit = Kit('Vesper | '+name)
    PROPS[name](kit)
    return kit


def place(activity):
    kits = {}
    for name, xyz in LAYOUT[activity].items():
        kit = kits[name] = create(name)
        kit.root.location = Vector(xyz)*.001
    return kits
