"""Compose two synchronized views of ONE offline study; no sprite export."""
import argparse
from math import atan2, hypot, pi, tau
from pathlib import Path
import subprocess
import sys

import cairo
import numpy as np

from build import LOCAL
from vesper.reaction_cues import BEAT, COUNTS, DOWN, FPS, SPAN, UP, Drag, frames, sequence
from vesper.reaction_projection import FLOOR, HEIGHT, place, pointer, tail

SIZE = 1920, 1080
PAPER = (.982, .969, .957)
INK = (.216, .158, .212)
GARNET = (.58, .185, .278)
TYPE = 'Noto Serif CJK SC', 'Noto Sans CJK SC'


def _text(cr, x, y, label, size, color, title=False):
    cr.select_font_face(TYPE[0 if title else 1], cairo.FONT_SLANT_NORMAL,
                        cairo.FONT_WEIGHT_BOLD if title else cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(size)
    cr.set_source_rgb(*color)
    cr.move_to(x-cr.text_extents(label).x_advance/2, y)
    cr.show_text(label)


def _studio(clip):
    card = cairo.ImageSurface(cairo.FORMAT_RGB24, *SIZE)
    cr = cairo.Context(card)
    cr.set_source_rgb(*PAPER)
    cr.paint()
    light = cairo.RadialGradient(470, 822, 0, 470, 822, 910)
    light.add_color_stop_rgb(0, .928, .895, .892)
    light.add_color_stop_rgb(.55, .804, .786, .837)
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
    _text(cr, 1774, 89, '连续点击' if clip == 'click' else '抓起拖拽', 33, GARNET)
    return card


def _timeline(cr, clip, i):
    groups = ([(0, '左侧连点'), (BEAT, '右侧连点')] if clip == 'click' else
              [(0, '拎起急拖'), (95, '放缓'), (205, '再急拖'), (257, '放缓'), (UP, '松手')])
    total = COUNTS[clip]
    for (a, name), (b, _) in zip(groups, groups[1:]+[(total, '')]):
        x = 1040+800*a/total
        width = 800*(b-a)/total
        active = a <= i < b
        _text(cr, x+width/2, 1024, name, 28, GARNET if active else (.43, .38, .42))
        cr.set_source_rgba(*INK, .17)
        cr.rectangle(x+4, 973, width-8, 4)
        cr.fill()
        if i >= a:
            cr.set_source_rgb(*GARNET)
            cr.rectangle(x+4, 973, (width-8)*min(1, (i-a+1)/(b-a)), 4)
            cr.fill()


def _shadow(cr, x, lift):
    cr.save()
    cr.translate(x, FLOOR-2)
    cr.scale(213+55*lift, 21+9*lift)
    shade = cairo.RadialGradient(0, 0, 0, 0, 0, 1)
    shade.add_color_stop_rgba(0, *INK, .28-.17*lift)
    shade.add_color_stop_rgba(1, *INK, 0)
    cr.set_source(shade)
    cr.paint()
    cr.restore()


def _tail(cr, nodes, unit):
    # Same projected stroke and heart proportions as Desktop/gnome/tail.js.
    cr.save()
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    for j in range(16):
        a, b, c, d = (nodes[m] for m in (max(0, j-1), j, j+1, min(16, j+2)))
        u, v = (b[n]+(c[n]-a[n])/6 for n in (0, 1))
        p, q = (c[n]-(d[n]-b[n])/6 for n in (0, 1))
        shade = .12*(1-j/15)
        cr.set_source_rgb(shade, shade, shade)
        cr.set_line_width(unit*(4.26-1.86*j/15))
        cr.move_to(*b)
        cr.curve_to(u, v, p, q, *c)
        cr.stroke()
    (u, v), (x, y) = nodes[-2:]
    cr.translate(x, y)
    cr.rotate(atan2(y-v, x-u)-pi/2)
    cr.scale(unit, unit)
    cr.move_to(0, 0)
    cr.curve_to(-3.6, -6.5, -8, -5.4, -8, 0)
    cr.curve_to(-8, 4.3, -3.2, 7.8, 0, 11.25)
    cr.curve_to(3.2, 7.8, 8, 4.3, 8, 0)
    cr.curve_to(8, -5.4, 3.6, -6.5, 0, 0)
    cr.fill()
    cr.restore()


def _cursor(cr, tip, alpha, pressed, ring):
    cr.save()
    cr.translate(*tip)
    if ring is not None:
        cr.arc(0, 0, 13+44*ring, 0, tau)
        cr.set_source_rgba(1, 1, 1, .95-ring)
        cr.set_line_width(7)
        cr.stroke_preserve()
        cr.set_source_rgba(*GARNET, 1-ring)
        cr.set_line_width(4)
        cr.stroke()
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.move_to(0, 0)
    for pt in [(4, 35), (12, 27), (20, 41), (27, 37), (19, 23), (31, 21)]:
        cr.line_to(*pt)
    cr.close_path()
    cr.set_line_width(3.8)
    cr.set_source_rgba(1, 1, 1, alpha)
    cr.stroke_preserve()
    cr.set_source_rgba(*(GARNET if pressed else INK), alpha)
    cr.fill()
    cr.restore()


def _paste(cr, path, xy, size):
    src = cairo.ImageSurface.create_from_png(str(path))
    if (src.get_width(), src.get_height()) != size or src.get_format() != cairo.FORMAT_ARGB32:
        raise ValueError(f'镜头尺寸或透明通道不符：{path}')
    cr.save()
    cr.translate(*xy)
    cr.set_source_surface(src)
    cr.paint()
    cr.restore()


def compose(studio, clip, i, cue, folder, index):
    card = cairo.ImageSurface(cairo.FORMAT_RGB24, *SIZE)
    cr = cairo.Context(card)
    cr.set_source_surface(studio)
    cr.paint()
    h, dest, anchor = place(cue)
    k = h/SPAN
    _shadow(cr, anchor[0], cue.z/465 if isinstance(cue, Drag) else 0)
    nodes = list(tail(i, cue, anchor, k))
    unit = HEIGHT*k/240
    assert all(abs(hypot(x-u, y-v)-unit*240*.61/16) < 1e-8
               for (x, y), (u, v) in zip(nodes, nodes[1:]))
    assert 12*unit < nodes[-1][0] < 960-12*unit and 12*unit < nodes[-1][1] < FLOOR-12*unit
    _tail(cr, nodes, unit)
    cr.save()
    if isinstance(cue, Drag):
        cr.translate(*dest)
        cr.scale(h/1056, h/1056)
        dest = (0, 0)
    _paste(cr, folder / f'{index:03d}.png', dest, (792, 1056))
    cr.restore()
    tip, alpha, pressed, ring = pointer(i, cue, anchor)
    if isinstance(cue, Drag) and DOWN <= i < UP:
        assert pressed and tip == anchor
    _cursor(cr, tip, alpha, pressed, ring)
    _paste(cr, folder / f'{index:03d}-detail.png', (1040, 140), (800, 800))
    _timeline(cr, clip, i)
    card.flush()
    return card


def _sample(data):
    w, h = SIZE
    return np.frombuffer(data, 'u1').reshape(h, w, 4)[::12, ::12, :3].copy()


def _playback(out, originals):
    # Decode in presentation order, checking both panels against the frames
    # actually handed to the encoder. A valid container alone isn't enough.
    cmd = ['gst-launch-1.0', '-q', 'filesrc', 'location=take.part', '!', 'qtdemux', '!',
           'avdec_h264', 'max-threads=3', '!', 'videoconvert', '!',
           'video/x-raw,format=AYUV64,colorimetry=bt709', '!', 'videoconvert', '!',
           f'video/x-raw,format=BGRx,width={SIZE[0]},height={SIZE[1]},framerate={FPS}/1',
           '!', 'fdsink', 'fd=1', 'sync=false']
    n = SIZE[0]*SIZE[1]*4
    errors = []
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, cwd=out) as decoder:
        for i, reference in enumerate(originals):
            data = decoder.stdout.read(n)
            if len(data) != n:
                raise ValueError(f'视频第 {i} 帧不完整')
            delta = np.abs(_sample(data).astype('i2')-reference)
            errors.append([np.mean(panel) for panel in np.split(delta, 2, axis=1)])
        if decoder.stdout.read(1) or decoder.wait():
            raise ValueError('视频帧数不符或解码失败')
    peaks = np.max(errors, axis=0)
    print('Decoded · full / detail peak mean channel error', peaks)
    if np.any(peaks > 4):
        raise ValueError(f'合成前后画面不符：{peaks}')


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
    studio = _studio(clip)
    # Cairo RGB24 occupies four bytes: B,G,R,X in little-endian memory.
    # Use a 16-bit intermediate in both directions. Direct 8-bit matrix
    # conversion visibly darkens this palette on the host's GStreamer.
    cmd = ['gst-launch-1.0', '-q', 'fdsrc', 'fd=0', '!', 'rawvideoparse', 'format=bgrx',
           f'width={SIZE[0]}', f'height={SIZE[1]}', f'framerate={FPS}/1', '!', 'videoconvert', '!',
           'video/x-raw,format=RGBA64_LE', '!', 'videoconvert', '!',
           'video/x-raw,format=I420,colorimetry=bt709', '!', 'x264enc', 'threads=4', 'pass=qual',
           'quantizer=16', f'key-int-max={FPS}', '!', 'video/x-h264,stream-format=avc,alignment=au',
           '!', 'mp4mux', 'faststart=true',
           'faststart-file=stream.tmp', '!', 'filesink', 'location=take.part']
    out.mkdir(parents=True)
    originals = []
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, cwd=out) as encoder:
        with encoder.stdin as pipe:
            for i, (cue, j) in enumerate(zip(sequence(clip), ids, strict=True)):
                frame = compose(studio, clip, i, cue, folder, j)
                originals.append(_sample(frame.get_data()))
                pipe.write(frame.get_data())
        if encoder.wait():
            raise subprocess.CalledProcessError(encoder.returncode, cmd)
    _playback(out, originals)
    path = out / f'Yueyue-{clip}.mp4'
    (out / 'take.part').rename(path)
    print(f'{path} · {len(ids)} frames · {len(ids)/FPS:.1f} s · {path.stat().st_size} B')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='独立合成一条正常速度、无声的月月审片。')
    parser.add_argument('clip', choices=COUNTS)
    parser.add_argument('--frames', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    folder, out = args.frames.resolve(), args.out.resolve()
    if not out.is_relative_to(LOCAL / 'output') or out.is_relative_to(folder):
        parser.error('请指定 local/output 下独立于帧目录的新输出目录')
    try:
        movie(args.clip, folder, out)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(f'合成失败：{exc}')
