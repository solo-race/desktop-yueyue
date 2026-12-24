// 用同一条 60 Hz 行程看片。机位、标尺和放慢回放只在这里，绝不修正角色姿势。
import Cairo from 'cairo';
import Gdk from 'gi://Gdk?version=4.0';
import Gio from 'gi://Gio';
import Pango from 'gi://Pango';
import PangoCairo from 'gi://PangoCairo';
import {Renderer, paintPet, replay} from './studio.js';

const [root, output, mode = 'motion'] = ARGV;
const directory = output && Gio.File.new_for_path(output);
if (!['motion', 'rest'].includes(mode) || !directory?.get_parent()?.equal(Gio.File.new_for_path('local/output')))
    throw new Error('用法：gjs -m Desktop/tests/reel.js 扩展目录 local/output/新目录 [motion|rest]');
const name = `Vesper-${mode}`;
const renderer = new Renderer(`${root}/sprites`);
const ticks = Array.from({length: 3800}, (_, i) => [[16667, 16667, 16666][i % 3]]);
const area = {x: 0, y: 0, width: 720, height: 720};
const frames = replay(root, area, ticks);
const seated = frames.find(f => f.activity === 'Seated');
if (!seated || seated.pose.rest.frame !== 90)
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
function view(cr, frame, rect, x, y, scale, {ruler = false, night = false, floor = y} = {}) {
    const [left, top, width, height] = rect;
    cr.save();
    cr.rectangle(...rect);
    cr.clip();
    if (night) {
        cr.setSourceRGB(.26, .25, .325);
        cr.paint();
        cr.setSourceRGB(.21, .20, .27);
    } else {
        paper(cr, top, height);
        cr.setSourceRGB(.95, .944, .96);
    }
    cr.rectangle(left, floor, width, top + height - floor);
    cr.fill();
    cr.setSourceRGBA(...quiet, .56);
    cr.rectangle(left, floor, width, 1.5);
    if (ruler) {
        for (let i = 0; i <= 72; i++) {
            const col = x + (i * 10 - frame.feet.x) * scale;
            cr.rectangle(col, floor + 2, 1.5, i % 5 ? 7 : 18);
        }
    }
    cr.fill();
    const image = renderer.prepare(frame);
    cr.translate(x, y);
    cr.scale(scale, scale);
    cr.translate(image.left - frame.feet.x, image.top - frame.feet.y);
    paintPet(cr, frame, image);
    cr.restore();
}

function sheet(title, poses) {
    const surface = new Cairo.ImageSurface(Cairo.Format.RGB24, 2360, 1220);
    const cr = new Cairo.Context(surface);
    cr.setSourceRGB(.95, .944, .96);
    cr.paint();
    text(cr, `月月   /   ${title}`, 35, 18, 35);
    text(cr, 'VESPER       ·       60 Hz    模拟回帧', 1896, 35, 22, accent);
    for (const [i, [step, label]] of poses.entries()) {
        const frame = frames[step - 1];
        const left = 35 + i % 5 * 460;
        const top = 96 + Math.floor(i / 5) * 553;
        const offset = mode === 'rest' ? -28 : (frame.pose.tail.heart.x - frame.feet.x) * .56;
        view(cr, frame, [left, top, 450, 492], left + 225 - offset, top + 472,
            mode === 'rest' ? 1.74 : 1.78);
        text(cr, String(step), left + 5, top + 502, 19, accent);
        text(cr, label, left + 78, top + 498, 23);
    }
    cr.$dispose();
    surface.writeToPNG(directory.get_child(`${name}.png`).get_path());
    surface.finish();
}

const W = 1600;
const H = 900;
function shot(cr, step, section) {
    const frame = frames[step - 1];
    if (section === 1) {
        view(cr, frame, [0, 0, W, H], 800 + (frame.feet.x - 389) * 2.32, 754, 2.32, {ruler: true});
        text(cr, '双向行走    /    固定机位', 126, 44, 31);
        text(cr, '原速     1.0 ×', 1384, 51, 24, accent);
        text(cr, '月月     ·     VESPER', 62, 809, 25);
        text(cr, '模拟回帧    60 Hz       /       每小格 10 逻辑像素', 1116, 815, 21, quiet);
    } else {
        cr.setSourceRGB(.95, .944, .96);
        cr.paint();
        view(cr, frame, [0, 0, 765, H], 382, 790, 2.55, {ruler: true});
        // 朝行进方向偏移脚下锚点，给身后展开的尾巴留空；镜头不追着尾尖晃动。
        const anchor = 1185 + (section === 2 ? -76 : 76);
        view(cr, frame, [771, 0, 829, H], anchor, 790, 3.5, {ruler: true});
        text(cr, section === 2 ? '左转与起步' : '右行与收步', 126, 44, 31);
        text(cr, '慢放     0.5 ×', 554, 51, 24, accent);
        text(cr, '跟拍    /    全身', 62, 828, 23);
        text(cr, '手腕、发束、裙摆与尾尖', 812, 828, 23);
        text(cr, '每小格 10 逻辑像素', 1332, 831, 21, quiet);
    }
    text(cr, `0${section}`, 61, 44, 31, accent);
}

function movie(cuts, draw) {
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
        for (const [section, start, count, repeat] of cuts) {
            for (let step = start; step < start + count; step++) {
                draw(cr, step, section);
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
    directory.get_child('movie.part').move(directory.get_child(`${name}.mp4`),
        Gio.FileCopyFlags.NONE, null, null);
    const length = cuts.reduce((s, [, , count, repeat]) => s + count * repeat, 0);
    print(`离屏动作预览：${output}/${name}.png 和 ${name}.mp4（${length / 60} 秒）`);
}

// 两次从相同种子推进到按下前。圆环只标出指针，人物和道具全部取自管道回帧。
function interrupt({step, feet, pose}) {
    const start = step - 90;
    const inputs = ticks.slice(0, start + 240).map(([dt], i) => {
        const n = i + 1 - step;
        if (n < 0 || n > 90)
            return [dt];
        const t = Math.max(0, Math.min(1, (n - 34) / 44));
        const x = feet.x + 86 * (.5 - .5 * Math.cos(t * Math.PI));
        const y = feet.y - 115 - 48 * Math.sin(t * Math.PI * .7);
        return [dt, n === 0 ? 'Down' : n === 90 ? 'Up' : 'Move', x, y];
    });
    const track = replay(root, area, inputs).slice(start);
    if (track[110].activity !== 'Held' || track[110].pose.rest.cue !== pose.rest.cue ||
        track[167].pose.rest.clip !== 'None' || track.at(-1).activity !== 'Idle')
        throw new Error('按住、拖走和放下的回帧与剪辑不符');
    return track.map((frame, i) => [frame, inputs[start + i]]);
}

function rest() {
    const align = frames.find(f => f.activity === 'Aligning');
    const spell = frames.filter(f => f.activity === 'Summoning');
    const sit = frames.filter(f => f.activity === 'SittingDown');
    const rise = frames.find(f => f.activity === 'StandingUp' && f.pose.rest.frame === 31);
    const end = frames.find(f => f.plan.reason === 'Rested');
    if (!align || spell.length !== 108 || spell[38].pose.rest.cue !== 'Tap' ||
        sit.length !== 225 || !rise || !end || end.step - align.step > 1110)
        throw new Error('休息行程与预览不符');
    const shots = [interrupt(spell[92]), interrupt(seated)];
    sheet('指尖的 Token 与顺裙落座', [[20, '凝聚'], [31, '悬浮'], [38, '点触'], [51, '飞向身后'],
        [74, '椅腿'], [81, '坐面'], [92, '靠背']].map(([i, label]) => [spell[i].step, label])
        .concat([[sit[100].step, '顺裙'], [seated.step, '坐稳'], [rise.step, '起身']]));

    const white = [.98, .96, 1];
    const gold = [1, .845, .72];
    const cue = {Raise: '抬手', Gather: '凝聚', Hover: '悬浮', Tap: '食指点触', Fly: '飞向身后',
        Legs: '椅腿', Seat: '坐面', Back: '靠背', Glow: '余光消散', Ready: '成形'};
    const action = {Aligning: '换脚', Summoning: '召唤', SittingDown: '顺裙落座',
        Seated: '休息', StandingUp: '起身', Departing: '转回', Idle: '站立', Looking: '张望'};
    movie([[1, align.step - 54, 1200, 1], [2, spell[0].step - 6, 120, 4], [3, 0, 240, 1]],
        (cr, step, section) => {
            if (section === 3) {
                for (const [i, track] of shots.entries()) {
                    const [frame, [, kind, x, y]] = track[step];
                    const initial = track[0][0].feet;
                    const left = 800 * i;
                    const column = v => left + 326 + (v - initial.x) * 2;
                    const row = v => 780 + (v - initial.y) * 2;
                    view(cr, frame, [left, 0, 800, H], column(frame.feet.x), row(frame.feet.y),
                        2, {floor: row(initial.y)});
                    if (kind && kind !== 'Up') {
                        cr.arc(column(x), row(y), 14, 0, 2 * Math.PI);
                        cr.setSourceRGBA(...accent, .6);
                        cr.fillPreserve();
                        cr.setSourceRGB(...white);
                        cr.setLineWidth(3);
                        cr.stroke();
                    }
                    text(cr, i ? '坐稳后' : '编织时', left + 62, 52, 31);
                }
                text(cr, '03     按住、拎起与放下', 62, 819, 26, accent);
                text(cr, '原速     1.0 ×', 1384, 822, 24, quiet);
                return;
            }
            const f = frames[step - 1];
            const slow = section === 2;
            const split = slow ? 800 : 1010;
            view(cr, f, [0, 0, split, H], split / 2, 788, 2.7);
            const detail = [split, 0, W - split, H];
            if (!slow) {
                view(cr, f, detail, 1305, 565, 1, {night: true});
                text(cr, '桌面大小    /    240 逻辑像素', 1140, 623, 24, white);
                text(cr, action[f.activity], 1070, 816, 28, gold);
            } else {
                // 特写随飞行向下、向身后移，左栏始终保留不动的全身参照。
                const pan = (start, duration) => {
                    const t = Math.max(0, Math.min(1, (step - spell[start].step) / duration));
                    return t * t * (3 - 2 * t);
                };
                const down = pan(43, 14);
                view(cr, f, detail, 1056 + 286 * pan(48, 16), 1270 - 423 * down, 4.82 - .72 * down,
                    {night: true});
                text(cr, f.activity === 'Summoning' ? cue[f.pose.rest.cue] : action[f.activity],
                    838, 46, 28, gold);
            }
            text(cr, `0${section}`, 56, 46, 30, accent);
            text(cr, slow ? '指尖与银线' : '自主休息', 116, 46, 30);
            text(cr, '月月    ·    VESPER', 56, 821, 25);
            if (slow)
                text(cr, '慢放     0.25 ×', 575, 823, 24, accent);
            else
                text(cr, '原速     1.0 ×', 1370, 823, 24, white);
        });
}

if (mode === 'rest') {
    rest();
} else {
    // 固定剪辑点。如果行程已改，不能把别的动作标成这一组镜头。
    for (const [step, clip, direction] of [[1541, 'TurnOut', -1], [1593, 'Stride', -1],
        [1875, 'TurnIn', -1], [2031, 'TurnOut', 1], [2083, 'Stride', 1], [2293, 'TurnIn', 1]]) {
        const travel = frames[step - 1].pose.travel;
        if (travel.clip !== clip || travel.direction !== direction || travel.phase !== 0)
            throw new Error(`第 ${step} 步与预览剪辑不符，请核对行程`);
    }
    sheet('侧身行走与转身', [[1520, '站立'], [1557, '换重心'], [1593, '起步'], [1617, '左行'], [1653, '摆臂'],
        [2050, '转向右侧'], [2107, '右行'], [2125, '过脚'], [2314, '转回'], [seated.step, '坐稳']]);
    movie([[1, 1486, 900, 1], [2, 1523, 210, 2], [3, 2117, 240, 2]], shot);
}
