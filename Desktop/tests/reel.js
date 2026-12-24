// 用同一条 60 Hz 行程看片。机位、标尺和放慢回放只在这里，绝不修正角色姿势。
import Cairo from 'cairo';
import Gdk from 'gi://Gdk?version=4.0';
import Gio from 'gi://Gio';
import Pango from 'gi://Pango';
import PangoCairo from 'gi://PangoCairo';
import {Renderer, paintPet, replay, deskJourney, deskInput} from './studio.js';

const [root, output, mode = 'motion'] = ARGV;
const directory = output && Gio.File.new_for_path(output);
if (!['motion', 'rest', 'desk'].includes(mode) || !directory?.get_parent()?.equal(Gio.File.new_for_path('local/output')))
    throw new Error('用法：gjs -m Desktop/tests/reel.js 扩展目录 local/output/新目录 [motion|rest|desk]');
const name = `Vesper-${mode}`;
const renderer = new Renderer(`${root}/sprites`);
const ticks = Array.from({length: 3800}, (_, i) => [[16667, 16667, 16666][i % 3]]);
const area = {x: 0, y: 0, width: 720, height: 720};
const frames = mode === 'desk' ? [] : replay(root, area, ticks);
const seated = frames.find(f => f.activity === 'Seated');
if (mode !== 'desk' && seated?.pose.rest.frame !== 90)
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
        // 桌前回放用负原点工作区，跟拍时刻度仍固定在桌面上。
        const start = mode === 'desk' ? Math.floor((frame.feet.x + (left - x) / scale) / 10) : 0;
        const last = mode === 'desk' ? start + Math.ceil(width / (scale * 10)) : 72;
        for (let i = start; i <= last; i++) {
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

// 两次按下分别落在夹页过脊和左手食指触键时。负拍从原行程引入，
// 正拍使用带输入的独立回放，不能用原行程配上指针示意来代替拖放。
function deskDrag(at, work) {
    const start = work ? 70 : 1852;
    const {step, feet, pose} = at(start);
    const us = t => Math.ceil((step + t) * 1_000_000 / 60);
    const inputs = Array.from({length: 174}, (_, i) => {
        const dt = i ? us(i) - us(i - 1) : 0;
        if (i > 104)
            return [dt];
        const t = Math.min(1, Math.max(0, (i - 42) / 52));
        return [dt, i === 0 ? 'Down' : i === 104 ? 'Up' : 'Move',
            feet.x - 11 + 40 * (1 - Math.cos(t * Math.PI)), feet.y - 128 - 19 * Math.sin(t * Math.PI * .7)];
    });
    const held = deskInput(root, work, at(start), inputs);
    if (pose.desk.motion !== (work ? 'Type' : 'TurnPage') || held[40].activity !== 'Held' ||
        held[40].pose.desk.tick !== pose.desk.tick || held[60].pose.deskExit?.motion !== pose.desk.motion ||
        held[60].pose.desk.item !== 'None' || held.at(-1).activity !== 'Idle')
        throw new Error('翻页、按键时的按住与拎起不符');
    return t => t < 0 ? at(start + t) : held[t];
}

function deskSheet(read, work) {
    const surface = new Cairo.ImageSurface(Cairo.Format.RGB24, 2360, 2340);
    const cr = new Cairo.Context(surface);
    cr.setSourceRGB(.95, .944, .96);
    cr.paint();
    text(cr, '月月   /   书页与键盘', 35, 18, 35);
    text(cr, 'VESPER      ·      暗底 1×     /     亮底 2×     ·     各行程的模拟拍号', 1575, 34, 23, accent);
    const keys = [
        [read(-367), '指尖点触'], [work(-255), '编织桌面'], [read(-104), '顺裙'],
        [work(107968), '撤手'], [read(108128), '起身'], [work(108640), '走动'],
        [read(1824), '右手夹页'], [read(1852), '翻过书脊'], [read(1900), '落页松手'],
        [work(70), '左手敲键'], [work(94), '右手接替'], [work(384), '抬眼看屏幕'],
        [work(108315), '伸腰'], [read(108430), '收起桌子'], [read(109620), '再次阅读'],
    ];
    for (const [i, [f, label]] of keys.entries()) {
        const small = i < 6;
        const left = 34 + (small ? i * 382 : (i % 3) * 764);
        const top = small ? 93 : 450 + Math.floor((i - 6) / 3) * 627;
        const h = small ? 298 : 569;
        view(cr, f, [left, top, small ? 373 : 755, h], left + (small ? 157 : 315),
            top + h - (small ? 22 : 30), small ? 1 : 2, {night: small});
        text(cr, String(f.step), left + 3, top + h + 9, 19, accent);
        text(cr, label, left + 103, top + h + 5, 23);
    }
    cr.$dispose();
    surface.writeToPNG(directory.get_child(`${name}.png`).get_path());
    surface.finish();
}

function desk() {
    const read = deskJourney(root, false);
    const work = deskJourney(root, true);
    if (read(-367).pose.rest.cue !== 'Tap' || work(-255).pose.desk.cue !== 'Top' ||
        read(1800).pose.desk.motion !== 'TurnPage' || work(384).pose.desk.motion !== 'Review' ||
        read(108568).pose.travel.clip !== 'Stride' || read(109620).plan.reason !== 'ResumeDesk' ||
        work(109141).plan.reason !== 'Refreshed' || work(109359).plan.reason !== 'Wander')
        throw new Error('自主桌前行程与审片镜头不符');
    const grabs = [deskDrag(read, false), deskDrag(work, true)];
    deskSheet(read, work);

    // 两段自主选择从坐稳起对表。只有手部慢放和单独的抓放分支各自对准接触点。
    const cuts = [[1, -480, 960, 1], [2, 1740, 240, 1], [3, -12, 150, 2],
        [4, 107820, 1920, 1], [5, -66, 240, 1]];
    const action = {Aligning: '就位', Summoning: '召椅', Furnishing: '编织桌具', SittingDown: '顺裙落座',
        StandingUp: '起身', Stretching: '伸懒腰', Clearing: '撤物', Departing: '转回', Turning: '转身',
        Walking: '走动', Looking: '张望', Idle: '停留', Falling: '松手', Landing: '落地'};
    const motion = {Reach: '伸手', Scan: '扫读', TurnPage: '翻页', Type: '交替敲键', Review: '看屏幕',
        Release: '收手', Extend: '举臂', Hold: '舒展', Relax: '落臂'};
    const white = [.98, .96, 1];
    const gold = [1, .845, .72];
    function caption(f, close) {
        const d = f.pose.desk;
        if (f.activity === 'Held')
            return d.item === 'None' ? '拎起' : '按住';
        if (close && d.motion === 'Type')
            return ['左食指   F', '右食指   J', '左中指   D', '右中指   K'][Math.floor(d.tick / 24) % 4];
        if (close && d.motion === 'TurnPage')
            return d.tick < 24 ? '探向页角' : d.tick < 40 ? '夹起书页' : d.tick < 66 ? '越过书脊'
                : d.tick < 96 ? '落页' : '松手复位';
        return motion[d.motion] ?? action[f.activity];
    }
    movie(cuts, (cr, t, section) => {
        const close = section === 3;
        const drag = section === 5;
        const sec = Math.abs(Math.floor(t / 60));
        const two = n => String(n).padStart(2, '0');
        const clock = `${t < 0 ? '−' : ''}${two(Math.floor(sec / 60))}:${two(sec % 60)}`;
        for (const [i, at] of [read, work].entries()) {
            const f = drag ? grabs[i](t) : at(close ? t + (i ? 60 : 1800) : t);
            const after = t < 108000 ? '跳至 29:57' : t < 108486 ? '半小时后'
                : f.plan.reason === 'MovementBreak' ? '活动休息' : i ? '重新选择' : '继续阅读';
            const chapter = ['就位与使用', '跳至 00:29', '手部慢放', after, '交互对照'][section - 1];
            const dx = drag ? f.feet.x - grabs[i](0).feet.x : 0;
            const dy = drag ? f.feet.y - grabs[i](0).feet.y : 0;
            const left = i * 800;
            // 上栏双倍全身或裁切特写，下栏始终保留 240 逻辑像素的实尺对照。
            if (close) {
                view(cr, f, [left, 0, 800, 600], left + 364, 1120, 8);
            } else {
                view(cr, f, [left, 0, 800, 600], left + 348 + dx * 2, 574 + dy * 2, 2,
                    {floor: 574, ruler: f.activity === 'Walking'});
                text(cr, i ? '办公行程    /    2×' : '阅读行程    /    2×', left + 34, 25, 26);
                text(cr, drag ? '抓放' : clock, left + 647, 27, 25, accent);
            }
            view(cr, f, [left, 600, 800, 300], left + 374 + dx, 884 + dy, 1,
                {night: true, floor: 884});
            text(cr, `0${section}    ${chapter}`, left + 30, 638, 23, gold);
            text(cr, caption(f, close), left + 30, 678, 28, white);
            text(cr, '桌面    /    1×', left + 625, 640, 22, white);
            text(cr, close ? '半速' : '原速', left + 625, 685, 22, gold);
        }
        cr.setSourceRGB(.95, .944, .96);
        cr.rectangle(798, 0, 4, H);
        cr.fill();
    });
}

if (mode === 'desk') {
    desk();
} else if (mode === 'rest') {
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
