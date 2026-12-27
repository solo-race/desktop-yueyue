// 用同一条 60 Hz 行程看片。机位、标尺和放慢回放只在这里，绝不修正角色姿势。
import Cairo from 'cairo';
import Gdk from 'gi://Gdk?version=4.0';
import Gio from 'gi://Gio';
import Pango from 'gi://Pango';
import PangoCairo from 'gi://PangoCairo';
import {Renderer, paintPet, replay, deskJourney, deskInput} from './studio.js';
import {encounter} from './encounters.js';

const [root, output, mode = 'motion', sample] = ARGV;
const directory = output && Gio.File.new_for_path(output);
if (!['motion', 'rest', 'desk', 'reactions'].includes(mode) ||
    (sample !== undefined && (mode !== 'desk' || sample !== 'sample')) ||
    !directory?.get_parent()?.equal(Gio.File.new_for_path('local/output')))
    throw new Error('用法：gjs -m Desktop/tests/reel.js 扩展目录 local/output/新目录 [motion|rest|desk [sample]|reactions]');
const name = `Vesper-${mode}`;
const renderer = new Renderer(`${root}/sprites`);
const ticks = Array.from({length: 4500}, (_, i) => [[16667, 16667, 16666][i % 3]]);
const area = {x: 0, y: 0, width: 720, height: 720};
const frames = ['motion', 'rest'].includes(mode) ? replay(root, area, ticks) : [];
const seated = frames.find(f => f.activity === 'Seated');
if (frames.length && seated?.pose.rest.frame !== 90)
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
        const start = Math.floor((frame.feet.x + (left - x) / scale) / 10);
        const last = start + Math.ceil(width / (scale * 10));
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
        view(cr, frame, [0, 0, W, H], 800 + (frame.feet.x - 301) * 2.32, 754, 2.32, {ruler: true});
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

function still(surface, suffix = '') {
    const png = directory.get_child(`${name}${suffix}.png`);
    surface.writeToPNG(png.get_path());
    surface.finish();
    if (png.query_info('standard::size', Gio.FileQueryInfoFlags.NONE, null).get_size() >= 1024 * 1024)
        throw new Error('预览图超过 1 MiB');
}

function deskSheet(read, work, detail) {
    const keys = detail ? [
        [read(107820), '摊开'], [read(107864), '封面越过书脊'], [read(107912), '合上'],
        [work(107818), '敲键'], [work(107894), '停键核对'], [work(107968), '撤腕'],
    ] : [
        [read(-367), '指尖点触'], [read(-310), '织椅'], [read(-177), '顺裙'], [read(-73), '坐稳'],
        [work(-42), '桌脚'], [work(-30), '桌面'], [work(-12), '台式机'], [work(70), '敲键'],
        [read(1852), '翻页'], [read(107910), '合书'], [read(107974), '收手'], [read(108014), '桌与书消散'],
        [work(108014), '桌与电脑消散'], [work(108158), '起身'], [work(108269), '空椅消散'], [work(108568), '走动休息'],
    ];
    const columns = detail ? 3 : 4, width = detail ? 500 : 380;
    const surface = new Cairo.ImageSurface(Cairo.Format.RGB24, columns * width + 40, 80 + keys.length / columns * 338);
    const cr = new Cairo.Context(surface);
    cr.setSourceRGB(.95, .944, .96);
    cr.paint();
    text(cr, detail ? '月月   /   最后一页与最后一行' : '月月   /   坐稳后再召桌', 26, 14, 30);
    text(cr, `离屏回放    ·    ${detail ? '手部特写  5×' : '桌面实尺  1×'}    /    各行程的模拟拍号`, 1020, 23, 21, accent);
    for (const [i, [f, label]] of keys.entries()) {
        const left = 24 + i % columns * width, top = 78 + Math.floor(i / columns) * 338;
        view(cr, f, [left, top, width - 8, 278], left + (detail ? 233 : 165),
            top + (detail ? 676 : 261), detail ? 5 : 1, {night: !detail});
        text(cr, String(f.step), left + 8, top + 288, 20, accent);
        text(cr, label, left + 103, top + 284, 24);
    }
    cr.$dispose();
    still(surface, detail ? '-hands' : '');
}

function desk() {
    const read = deskJourney(root, false);
    const work = deskJourney(root, true);
    if (read(-367).pose.rest.cue !== 'Tap' || work(-30).pose.desk.cue !== 'Top' ||
        read(1800).pose.desk.motion !== 'TurnPage' || work(107894).pose.desk.motion !== 'Review' ||
        read(107820).pose.desk.motion !== 'CloseBook' || work(108014).pose.desk.cue !== 'Scatter' ||
        read(108269).pose.rest.cue !== 'Scatter' || read(108568).pose.travel.clip !== 'Stride')
        throw new Error('自主桌前行程与审片镜头不符');
    for (const detail of [false, true])
        deskSheet(read, work, detail);
    const grabs = sample ? [] : [deskDrag(read, false), deskDrag(work, true)];

    // 只跳过重复使用的时段；最后三秒、两次消散和起身按原速连续回放。
    const cuts = sample ? [[1, -84, 90, 1], [3, 107820, 210, 1], [3, 108240, 60, 1]]
        : [[1, -450, 720, 1], [2, 0, 120, 2], [3, 107790, 840, 1], [4, 107820, 180, 1], [5, -66, 240, 1]];
    const action = {Aligning: '就位', Summoning: '召椅', Furnishing: '编织桌具', SittingDown: '顺裙落座',
        StandingUp: '起身', Stretching: '伸懒腰', Clearing: '桌物消散', Departing: '转回', Turning: '转身',
        Walking: '走动', Looking: '张望', Idle: '停留', Falling: '松手', Landing: '落地'};
    const motion = {Reach: '伸手', Scan: '扫读', TurnPage: '翻页', CloseBook: '合书', Type: '交替敲键', Review: '停键核对',
        Release: '收手', Extend: '举臂', Hold: '舒展', Relax: '落臂'};
    const white = [.98, .96, 1];
    const gold = [1, .845, .72];
    function caption(f, close) {
        const d = f.pose.desk;
        if (f.activity === 'Held')
            return d.item === 'None' ? '拎起' : '按住';
        if (f.pose.rest.cue === 'Scatter')
            return '空椅消散';
        if (close && d.motion === 'Type')
            return ['左食指   F', '右食指   J', '左中指   D', '右中指   K'][Math.floor(d.tick / 24) % 4];
        if (close && d.motion === 'TurnPage')
            return d.tick < 24 ? '探向页角' : d.tick < 40 ? '夹起书页' : d.tick < 66 ? '越过书脊'
                : d.tick < 96 ? '落页' : '松手复位';
        return motion[d.motion] ?? action[f.activity];
    }
    movie(cuts, (cr, t, section) => {
        const close = section === 2 || section === 4;
        const drag = section === 5;
        const sec = Math.abs(Math.floor(t / 60));
        const two = n => String(n).padStart(2, '0');
        const clock = `${t < 0 ? '−' : ''}${two(Math.floor(sec / 60))}:${two(sec % 60)}`;
        for (const [i, at] of [read, work].entries()) {
            const f = drag ? grabs[i](t) : at(section === 2 ? t + (i ? 60 : 1800) : t);
            const after = t < 108000 ? '临近半小时' : t < 108465 ? '半小时后' : '走动休息';
            const chapter = ['就位与使用', '手部慢放', after, '收手回看', '交互对照'][section - 1];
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
            text(cr, section === 2 ? '半速' : '原速', left + 625, 685, 22, gold);
        }
        cr.setSourceRGB(.95, .944, .96);
        cr.rectangle(798, 0, 4, H);
        cr.fill();
    });
}

// 指环只画在左侧审片视图，取自真正送进桌面进程的按下和移动坐标。
// 同一拍右侧保留桌面实尺，不画手势；走动时跟拍，刻度仍钉在世界坐标。
function reactions() {
    const chapters = [
        ['smile', '读到喜欢的地方', '读完这一行，再翻一页。'],
        ['nod', '这次做得不错', '停下打字，确认最后的成果。'],
        ['fold', '先别戳我', '从右边连点，她转向另一边。'],
        ['walk', '路还没走完', '收稳脚步，回头，再接着走。'],
        ['page', '记住这一页', '手指夹着书角，等一等再翻。'],
        ['key', '等我敲完这个键', '扶桌回望，先看回屏幕再落手。'],
        ['again', '真的够了', '换边连点，抱胸后还不罢休。'],
        ['drag', '拎起与放手', '从轻提到猛拽，放慢，再拽一次。'],
        ['catch', '半空中接住', '回望时拎起，松开、接住、再放手。'],
        ['pause', '半小时到了', '从阅读的第 29 分 58 秒开始。'],
    ].map(([key, title, sub]) => ({key, title, sub, track: encounter(root, key)}));
    const white = [.98, .96, 1];
    const gold = [1, .845, .72];
    const action = {Idle: '站定', Looking: '张望', Turning: '转身', Walking: '走动',
        Aligning: '就位', Summoning: '召椅', Furnishing: '摆好桌具', SittingDown: '落座',
        StandingUp: '起身', Stretching: '伸懒腰', Clearing: '桌物消散', Departing: '准备走动',
        Held: '拎起', Falling: '下落', Landing: '落地'};
    const desk = {Reach: '伸手', Scan: '阅读', TurnPage: '翻页', CloseBook: '合书', Type: '打字',
        Review: '核对', Release: '收手'};
    const feeling = {Smile: '微微一笑', Nod: '满意地点头', Fold: '抱胸别过头', Bookmark: '停页抬头',
        HandsOff: '撤手扶桌', Struggle: '挣扎', Limp: '脱力'};
    function caption({activity, pose}) {
        const q = pose.reaction;
        if (pose.unfold.clip !== 'None')
            return '离座';
        if (q.shake)
            return '无语地摇头';
        if (q.kind === 'LookBack')
            return q.tick < 30 ? '减速收步' : q.tick < 108 ? '停稳回望' : '重新起步';
        return feeling[q.kind] ?? desk[pose.desk.motion] ?? action[activity];
    }

    // 九个原尺寸小图，独立于编码，不把一整幅高分辨率分镜塞进传输通道。
    const stills = [[0, 144, '微笑'], [1, 164, '点头'], [2, 188, '抱胸'],
        [3, 183, '收步'], [4, 163, '停页'], [5, 186, '扶桌'],
        [6, 302, '摇头'], [7, 188, '挣扎'], [7, 315, '脱力']];
    const sheet = new Cairo.ImageSurface(Cairo.Format.RGB24, 1280, 1100);
    const ctx = new Cairo.Context(sheet);
    ctx.setSourceRGB(.95, .944, .96);
    ctx.paint();
    text(ctx, '月月    /    忙里偷闲', 26, 14, 30);
    text(ctx, '离屏回放     ·     桌面实尺    1×', 953, 23, 21, accent);
    for (const [i, [chapter, t, label]] of stills.entries()) {
        const f = chapters[chapter].track[t].frame;
        const left = 24 + i % 3 * 414, top = 78 + Math.floor(i / 3) * 338;
        view(ctx, f, [left, top, 404, 278], left + 188, top + 264, 1, {night: true});
        text(ctx, String(chapter + 1).padStart(2, '0'), left + 8, top + 288, 20, accent);
        text(ctx, label, left + 54, top + 284, 24);
    }
    ctx.$dispose();
    still(sheet);

    let cursor, label;
    movie(chapters.map((scene, i) => [i, 0, scene.track.length, 1]), (cr, t, i) => {
        const {key, title, sub, track} = chapters[i];
        const {frame: f, input} = track[t];
        const carry = key === 'drag' || key === 'catch';
        const scale = key === 'catch' ? 1.37 : key === 'drag' ? 1.7 : 2.6;
        const dx = f.feet.x - track[0].frame.feet.x;
        const dy = f.feet.y - track[0].frame.feet.y;
        const x = 512 + (carry ? dx * scale : 0);
        const y = 776 + dy * scale;
        const ruler = key === 'walk' || key === 'pause';
        view(cr, f, [0, 0, 1060, H], x, y, scale, {floor: 776, ruler});
        if (t === 0)
            cursor = null;
        if (input)
            cursor = ['Down', 'Move'].includes(input[0]) ? input : null;
        if (cursor) {
            cr.arc(x + (cursor[1] - f.feet.x) * scale, y + (cursor[2] - f.feet.y) * scale,
                12, 0, Math.PI * 2);
            cr.setLineWidth(5);
            cr.setSourceRGBA(...white, .9);
            cr.strokePreserve();
            cr.setSourceRGB(...accent);
            cr.setLineWidth(2.5);
            cr.stroke();
        }
        text(cr, String(i + 1).padStart(2, '0'), 52, 33, 32, accent);
        text(cr, title, 119, 31, 34);
        text(cr, '月月    ·    VESPER', 52, 821, 23);
        text(cr, ruler ? '跟拍     /     每格 10 像素' : sub, 337, 821, 23, quiet);
        text(cr, '原速', 956, 821, 23, accent);

        // 纵向严格保持实际离地高度。快速横甩时右栏取跟拍，左栏为固定机位。
        view(cr, f, [1060, 0, 540, H], 1316, 696 + dy, 1, {night: true, floor: 696});
        text(cr, '桌面实尺    /    240 像素', 1110, 48, 24, gold);
        // 原地轻点由指环表示，离地才将动作说明改为“拎起”。
        if (t === 0 || f.activity !== 'Held' || !f.grounded)
            label = caption(f);
        text(cr, label, 1110, 103, 34, white);
        if (ruler)
            text(cr, sub, 1110, 164, 23, white);
        text(cr, '离屏回放    ·    60 Hz', 1110, 818, 22, white);
        cr.setSourceRGB(...gold);
        cr.rectangle(1110, 772, 440 * (t + 1) / track.length, 3);
        cr.fill();
    });
}

if (mode === 'reactions') {
    reactions();
} else if (mode === 'desk') {
    desk();
} else if (mode === 'rest') {
    rest();
} else {
    // 固定剪辑点。如果行程已改，不能把别的动作标成这一组镜头。
    for (const [step, clip, direction] of [[2511, 'TurnOut', -1], [2563, 'Stride', -1],
        [2809, 'TurnIn', -1], [2926, 'TurnOut', 1], [2978, 'Stride', 1], [3116, 'TurnIn', 1]]) {
        const travel = frames[step - 1].pose.travel;
        if (travel.clip !== clip || travel.direction !== direction || travel.phase !== 0)
            throw new Error(`第 ${step} 步与预览剪辑不符，请核对行程`);
    }
    sheet('侧身行走与转身', [[2490, '站立'], [2527, '换重心'], [2563, '起步'], [2587, '左行'], [2623, '摆臂'],
        [2945, '转向右侧'], [3002, '右行'], [3020, '过脚'], [3137, '转回'], [seated.step, '坐稳']]);
    movie([[1, 2456, 780, 1], [2, 2493, 210, 2], [3, 2960, 240, 2]], shot);
}
