// 用同一条 60 Hz 行程看片。机位、标尺和放慢回放只在这里，绝不修正角色姿势。
import Cairo from 'cairo';
import Gdk from 'gi://Gdk?version=4.0';
import Gio from 'gi://Gio';
import Pango from 'gi://Pango';
import PangoCairo from 'gi://PangoCairo';
import {Renderer, paintTail} from '../gnome/render.js';
import {paintBody, replay} from './studio.js';

const [root, output] = ARGV;
const directory = output && Gio.File.new_for_path(output);
if (!directory || !directory.get_parent()?.equal(Gio.File.new_for_path('local/output')))
    throw new Error('用法：gjs -m Desktop/tests/reel.js 扩展目录 local/output/新目录');
const renderer = new Renderer(`${root}/sprites`);
const ticks = Array.from({length: 2560}, (_, i) => [[16667, 16667, 16666][i % 3]]);
const frames = replay(root, {x: 0, y: 0, width: 720, height: 720}, ticks);
// 固定剪辑点。如果行程已改，不能把别的动作标成这一组镜头。
for (const [step, clip, direction] of [[1541, 'TurnOut', -1], [1593, 'Stride', -1],
    [1875, 'TurnIn', -1], [2031, 'TurnOut', 1], [2083, 'Stride', 1], [2293, 'TurnIn', 1]]) {
    const travel = frames[step - 1].pose.travel;
    if (travel.clip !== clip || travel.direction !== direction || travel.phase !== 0)
        throw new Error(`第 ${step} 步与预览剪辑不符，请核对行程`);
}
if (frames[2539].activity !== 'Seated')
    throw new Error('坐姿对照帧与行程不符');
directory.make_directory(null);

const ink = [.16, .14, .22];
const accent = [.59, .16, .26];
const quiet = [.33, .32, .42];
function text(cr, label, x, y, size, color = ink) {
    const layout = PangoCairo.create_layout(cr);
    const font = Pango.FontDescription.from_string('Noto Sans CJK SC Medium');
    font.set_absolute_size(size * Pango.SCALE);
    layout.set_font_description(font);
    layout.set_text(label, -1);
    cr.setSourceRGB(...color);
    cr.moveTo(x, y);
    PangoCairo.show_layout(cr, layout);
}

function paper(cr, top, height) {
    const sky = new Cairo.LinearGradient(0, top, 0, top + height);
    sky.addColorStopRGB(0, .94, .924, .946);
    sky.addColorStopRGB(.5, .813, .842, .903);
    sky.addColorStopRGB(1, .714, .753, .833);
    cr.setSource(sky);
    cr.paint();
}

// 地面刻度固定在桌面上，跟拍时随相机平移，不随步态相位移动。
function view(cr, frame, rect, x, y, scale, ruler = true) {
    const [left, top, width, height] = rect;
    cr.save();
    cr.rectangle(...rect);
    cr.clip();
    paper(cr, top, height);
    cr.setSourceRGB(.95, .944, .96);
    cr.rectangle(left, y, width, top + height - y);
    cr.fill();
    cr.setSourceRGBA(...quiet, .56);
    cr.rectangle(left, y, width, 1.5);
    if (ruler) {
        for (let i = 0; i <= 72; i++) {
            const col = x + (i * 10 - frame.feet.x) * scale;
            cr.rectangle(col, y + 2, 1.5, i % 5 ? 7 : 18);
        }
    }
    cr.fill();
    const image = renderer.prepare(frame);
    cr.translate(x, y);
    cr.scale(scale, scale);
    cr.translate(image.left - frame.feet.x, image.top - frame.feet.y);
    paintTail(cr, frame, image);
    paintBody(cr, image);
    cr.restore();
}

function sheet() {
    const poses = [[1520, '站立'], [1557, '换重心'], [1593, '起步'], [1617, '左行'], [1653, '摆臂'],
        [2050, '转向右侧'], [2107, '右行'], [2125, '过脚'], [2314, '转回'], [2540, '坐下']];
    const surface = new Cairo.ImageSurface(Cairo.Format.RGB24, 2360, 1220);
    const cr = new Cairo.Context(surface);
    cr.setSourceRGB(.95, .944, .96);
    cr.paint();
    text(cr, '月月   /   侧身行走与转身', 35, 18, 35);
    text(cr, 'REED   ×   LUNE       ·       60 Hz    模拟回帧', 1896, 35, 22, accent);
    for (const [i, [step, label]] of poses.entries()) {
        const frame = frames[step - 1];
        const left = 35 + i % 5 * 460;
        const top = 96 + Math.floor(i / 5) * 553;
        const offset = (frame.pose.tail.heart.x - frame.feet.x) * .56;
        view(cr, frame, [left, top, 450, 492], left + 225 - offset, top + 472, 1.84, false);
        text(cr, String(step), left + 5, top + 502, 19, accent);
        text(cr, label, left + 78, top + 498, 23);
    }
    cr.$dispose();
    surface.writeToPNG(directory.get_child('Reed-motion.png').get_path());
    surface.finish();
}

const W = 1600;
const H = 900;
function shot(cr, step, section) {
    const frame = frames[step - 1];
    if (section === 1) {
        view(cr, frame, [0, 0, W, H], 800 + (frame.feet.x - 389) * 2.32, 754, 2.32);
        text(cr, '双向行走    /    固定机位', 126, 44, 31);
        text(cr, '原速     1.0 ×', 1384, 51, 24, accent);
        text(cr, '月月     ·     REED   ×   LUNE', 62, 809, 25);
        text(cr, '模拟回帧    60 Hz       /       每小格 10 逻辑像素', 1116, 815, 21, quiet);
    } else {
        cr.setSourceRGB(.95, .944, .96);
        cr.paint();
        view(cr, frame, [0, 0, 765, H], 382, 790, 2.55);
        // 朝行进方向偏移脚下锚点，给身后展开的尾巴留空；镜头不追着尾尖晃动。
        const anchor = 1185 + (section === 2 ? -76 : 76);
        view(cr, frame, [771, 0, 829, H], anchor, 790, 3.5);
        text(cr, section === 2 ? '左转与起步' : '右行与收步', 126, 44, 31);
        text(cr, '慢放     0.5 ×', 554, 51, 24, accent);
        text(cr, '跟拍    /    全身', 62, 828, 23);
        text(cr, '手腕、发束、裙摆与尾尖', 812, 828, 23);
        text(cr, '每小格 10 逻辑像素', 1332, 831, 21, quiet);
    }
    text(cr, `0${section}`, 61, 44, 31, accent);
}

function movie() {
    const launcher = new Gio.SubprocessLauncher({flags: Gio.SubprocessFlags.STDIN_PIPE});
    launcher.set_cwd(directory.get_path());
    const child = launcher.spawnv(['gst-launch-1.0', '-q', 'fdsrc', 'fd=0', '!',
        'rawvideoparse', 'format=rgb', `width=${W}`, `height=${H}`, 'framerate=60/1', '!',
        // 先以 10 位完整色度换色，再缩到常用的 8 位 4:2:0，减小银发和渐变的偏色。
        'videoconvert', '!', 'video/x-raw,format=Y444_10LE,colorimetry=bt709', '!',
        'videoconvert', '!', 'video/x-raw,format=I420,colorimetry=bt709', '!',
        'x264enc', 'pass=qual', 'quantizer=16', 'speed-preset=fast', 'threads=3', 'key-int-max=120',
        '!', 'mp4mux', 'faststart=true', '!', 'filesink', 'location=movie.part']);
    const stream = child.get_stdin_pipe();
    const surface = new Cairo.ImageSurface(Cairo.Format.RGB24, W, H);
    const cr = new Cairo.Context(surface);
    try {
        for (const [section, start, count, repeat] of [[1, 1486, 900, 1], [2, 1523, 210, 2], [3, 2117, 240, 2]]) {
            for (let step = start; step < start + count; step++) {
                shot(cr, step, section);
                const rgb = Gdk.pixbuf_get_from_surface(surface, 0, 0, W, H).get_pixels();
                for (let i = 0; i < repeat; i++)
                    stream.write_all(rgb, null);
            }
        }
    } finally {
        cr.$dispose();
        surface.finish();
        stream.close(null);
        child.wait_check(null);
    }
    directory.get_child('movie.part').move(directory.get_child('Reed-motion.mp4'),
        Gio.FileCopyFlags.NONE, null, null);
}

sheet();
movie();
print(`离屏动作预览：${output}/Reed-motion.png 和 Reed-motion.mp4（30 秒）`);
