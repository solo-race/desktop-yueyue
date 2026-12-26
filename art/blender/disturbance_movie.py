"""Side by side, at performance speed. All overlays live only on the review card."""
import argparse
from math import cos, radians, sin, tau
from pathlib import Path
import subprocess
import sys

from build import LOCAL
from reaction_movie import (GARNET, INK, PAPER, SIZE, TYPE, _cursor, _paste, _playback,
                            _sample, _tail, _text, cairo)
from vesper.disturbance_cues import COUNTS, TAPS, cue, frames, travel
from vesper.reaction_cues import FPS, ease, window
from vesper.reaction_projection import HEIGHT


TITLES = {'walk': '走到一半', 'read': '指间书页', 'type': '键盘上的停顿', 'again': '一再打扰'}
BEATS = {
    'walk': [(0, '行走'), (33, '收步'), (51, '回望'), (90, '继续走')],
    'read': [(0, '起页'), (34, '捏住页角'), (77, '低头'), (96, '翻过书脊')],
    'type': [(0, '打字'), (41, '收手'), (67, '回望'), (98, '看屏幕'), (142, '接着打')],
    'again': [(0, '阅读'), (43, '抬眼'), (78, '再点'), (105, '凝视'), (136, '摇头'), (180, '继续读')],
}


def studio(clip):
    card = cairo.ImageSurface(cairo.FORMAT_RGB24, *SIZE)
    cr = cairo.Context(card)
    cr.set_source_rgb(*PAPER)
    cr.paint()
    light = cairo.RadialGradient(494, 807, 0, 494, 807, 910)
    light.add_color_stop_rgb(0, .935, .902, .897)
    light.add_color_stop_rgb(.52, .804, .786, .837)
    light.add_color_stop_rgb(1, .648, .627, .711)
    cr.set_source(light)
    cr.rectangle(0, 0, 960, 1080)
    cr.fill()
    back = cairo.LinearGradient(1040, 140, 1840, 940)
    back.add_color_stop_rgb(0, .692, .666, .743)
    back.add_color_stop_rgb(1, .89, .826, .837)
    cr.set_source(back)
    cr.rectangle(1040, 140, 800, 800)
    cr.fill()
    cr.set_source_rgb(*GARNET)
    cr.arc(1061, 77, 21, 0, tau)
    cr.fill()
    cr.set_source_rgb(*PAPER)
    cr.arc(1070, 70, 19, 0, tau)
    cr.fill()
    _text(cr, 1140, 93, '月月', 46, INK, True)
    title = TITLES[clip]
    _text(cr, 1840-16.5*len(title), 89, title, 33, GARNET)
    if clip != 'walk':
        _shade(cr, 489, 891, 482, 133, .2)
        for x, y in ((169, 913), (323, 967), (703, 837), (856, 888), (397, 801), (549, 853)):
            _shade(cr, x, y, 70, 15, .25)
        _shade(cr, 484, 890, 132, 24, .23)
        if clip == 'type':
            _shade(cr, 687, 876, 157, 45, .26)
    return card


def _shade(cr, x, y, w, h, strength):
    cr.save()
    cr.translate(x, y)
    cr.scale(w, h)
    gradient = cairo.RadialGradient(0, 0, 0, 0, 0, 1)
    gradient.add_color_stop_rgba(0, *INK, strength)
    gradient.add_color_stop_rgba(1, *INK, 0)
    cr.set_source(gradient)
    cr.paint()
    cr.restore()


def _floor(cr, i):
    # The full camera follows the root, not the toes. Move the floor by
    # exactly the projected integral of the speed, including the two ramps.
    stride = 950*sin(radians(75))*1056/2220
    floor = 12+528+(1004+18.8)*1056/2220
    cr.set_source_rgba(*INK, .14)
    cr.rectangle(0, floor, 960, 2)
    cr.fill()
    for j in range(-6, 12):
        x = 576+stride*(j/2-travel(i))
        cr.move_to(x-26, floor+18)
        cr.line_to(x+26, floor+18)
        cr.move_to(x+stride/4-5, floor+18)
        cr.line_to(x+stride/4+5, floor+18)
    cr.set_line_width(3)
    cr.stroke()
    _shade(cr, 576, floor, 247, 20, .34)


def _trail(cr, clip, i):
    # A projected, 16-link preview behind the actor. Keep the root behind
    # the belt and let the last links carry the step a few frames past stop.
    walk = clip == 'walk'
    x, y = (548, 595) if walk else (351, 601)
    height = HEIGHT*(1056/2220 if walk else 960/2100)
    nodes = [(x, y)]
    for j in range(16):
        t = j/15
        f = i-10*t
        reach = 1-window(39, 57, 87, 108, f) if walk else 0
        wave = sin(tau*f/(85 if walk else 130)-2.4*t)
        if walk:
            angle = .69-.53*t + (.14+.29*t)*wave
            angle += reach*(.18-.48*t+.28*t*sin(tau*travel(f)))
        else:
            # Beside the chair, keep the tip clear of the drawer front.
            flick = sum(window(a+1, a+9, a+10, a+23, f) for a in TAPS[clip])
            angle = -.37+.31*t + (.04+.14*t)*wave - .15*t*flick
        side = .81+.04*t if walk else .53
        x -= height*.61/16*side*cos(angle)
        y += height*.61/16*sin(angle)
        nodes.append((x, y))
    assert x > 12*height/240 and y < 950
    _tail(cr, nodes, height/240)


def _tap(cr, clip, i):
    taps = TAPS[clip]
    first, last = taps[0], taps[-1]
    x, y = (471, 389) if clip == 'walk' else (280, 440)
    away = ease(first, first-14, i)+ease(last+9, last+24, i)
    if len(taps) > 1:
        away += .34*window(first+9, first+20, taps[1]-11, taps[1], i)
    alpha = window(first-14, first-7, last+15, last+24, i)
    ring = next(((i-f)/9 for f in taps if 0 <= i-f < 9), None)
    _cursor(cr, (x-172*away, y-62*away), alpha, ring is not None and ring < .25, ring)


def _timeline(cr, clip, i):
    total, beats = COUNTS[clip], BEATS[clip]
    for (a, label), (b, _) in zip(beats, beats[1:]+[(total, '')]):
        x, w = 1040+800*a/total, 800*(b-a)/total
        _text(cr, x+w/2, 1024, label, 28, GARNET if a <= i < b else (.43, .38, .42))
        cr.set_source_rgba(*INK, .17)
        cr.rectangle(x+4, 973, w-8, 4)
        cr.fill()
        if i >= a:
            cr.set_source_rgb(*GARNET)
            cr.rectangle(x+4, 973, (w-8)*min(1, (i+1-a)/(b-a)), 4)
            cr.fill()
    for f in TAPS[clip]:
        cr.set_source_rgb(*(GARNET if i >= f else (.73, .68, .7)))
        cr.arc(1040+800*f/total, 975, 8 if 0 <= i-f < 6 else 5, 0, tau)
        cr.fill()


def compose(back, clip, i, folder, index):
    card = cairo.ImageSurface(cairo.FORMAT_RGB24, *SIZE)
    cr = cairo.Context(card)
    cr.set_source_surface(back)
    cr.paint()
    cr.save()
    cr.rectangle(0, 0, 960, 1080)
    cr.clip()
    if clip == 'walk':
        _floor(cr, i)
        pos, size = (180, 12), (792, 1056)
    else:
        pos, size = (0, 60), (960, 960)
    _trail(cr, clip, i)
    _paste(cr, folder / f'{index:03d}.png', pos, size)
    _tap(cr, clip, i)
    cr.restore()
    _paste(cr, folder / f'{index:03d}-detail.png', (1040, 140), (800, 800))
    _timeline(cr, clip, i)
    card.flush()
    return card


def movie(clip, folder, out):
    if not __debug__ or sys.byteorder != 'little':
        raise RuntimeError('合成需使用启用断言的小端主机 Python')
    for font in TYPE:
        family = subprocess.check_output(['fc-match', font, '-f', '%{family}'], text=True)
        if font not in family.split(','):
            raise ValueError('需要字体：'+font)
    ids = list(frames(clip))
    expected = {f'{j:03d}{end}.png' for j in ids for end in ('', '-detail')}
    if {f.name for f in folder.glob('*.png')} != expected:
        raise ValueError(f'需要 {clip} 的完整双镜头 frames 目录')
    # Use the reaction review's high-precision colour conversion and decoder.
    cmd = ['gst-launch-1.0', '-q', 'fdsrc', 'fd=0', '!', 'rawvideoparse', 'format=bgrx',
           f'width={SIZE[0]}', f'height={SIZE[1]}', f'framerate={FPS}/1', '!', 'videoconvert', '!',
           'video/x-raw,format=RGBA64_LE', '!', 'videoconvert', '!',
           'video/x-raw,format=I420,colorimetry=bt709', '!', 'x264enc', 'threads=4', 'pass=qual',
           'quantizer=16', f'key-int-max={FPS}', '!', 'video/x-h264,stream-format=avc,alignment=au',
           '!', 'mp4mux', 'faststart=true', 'faststart-file=stream.tmp', '!', 'filesink', 'location=take.part']
    back = studio(clip)
    out.mkdir(parents=True)
    originals = []
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, cwd=out) as encoder:
        with encoder.stdin as pipe:
            for i, j in enumerate(ids):
                assert cue(clip, i) == cue(clip, j)
                card = compose(back, clip, i, folder, j)
                originals.append(_sample(card.get_data()))
                pipe.write(card.get_data())
        if encoder.wait():
            raise subprocess.CalledProcessError(encoder.returncode, cmd)
    _playback(out, originals)
    number = list(COUNTS).index(clip)+1
    path = out / f'Yueyue-{number:02d}-{clip}.mp4'
    (out / 'take.part').rename(path)
    print(f'{path} · {len(ids)} frames · {len(ids)/FPS:.3f} s · {path.stat().st_size} B')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='合成一条无声的受扰审片，核对双机位。')
    parser.add_argument('clip', choices=COUNTS)
    parser.add_argument('--frames', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    folder, out = args.frames.resolve(), args.out.resolve()
    if not out.is_relative_to(LOCAL / 'output') or out.is_relative_to(folder):
        parser.error('请使用 local/output 下独立于帧目录的新输出目录')
    try:
        movie(args.clip, folder, out)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(f'合成失败：{exc}')
