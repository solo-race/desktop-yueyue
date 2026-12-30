// gjs -m Desktop/tests/render.js local/output/ubuntu-motion [新预览目录]
import Cairo from 'cairo';
import Gdk from 'gi://Gdk?version=4.0';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {Renderer, WIDTH, HEIGHT, paintTail, paintBehind, paintBody, paintPet, intervals, replay, rgbaBytes} from './studio.js';
import {visit} from './visits.js';

const [root, previews] = ARGV;
const renderer = new Renderer(`${root}/sprites`);
if (previews)
    Gio.File.new_for_path(previews).make_directory(null);

function require(ok, message) {
    if (!ok)
        throw new Error(message);
}

// 直接查打包后的像素；端点可落在抗锯齿边缘，但不能偏到另一套机位。
function alphaNear(pixels, crop, [u, v]) {
    let alpha = 0;
    for (let y = Math.round(v) - crop[1] - 4; y <= Math.round(v) - crop[1] + 4; y++) {
        for (let x = Math.round(u) - crop[0] - 4; x <= Math.round(u) - crop[0] + 4; x++) {
            if (x >= 0 && x < crop[2] && y >= 0 && y < crop[3])
                alpha = Math.max(alpha, pixels[(y * crop[2] + x) * 4 + 3]);
        }
    }
    return alpha;
}

const {legs, seat, back, crown, crop, pixels} = renderer.atlas.chair;
const chairPixels = pixels.get_data();
for (const point of [...legs, ...seat, ...back, crown])
    require(alphaNear(chairPixels, crop, point) > 224, `椅子锚点脱离模型：${point}`);

const {Align, Summon, Sit} = renderer.atlas.clips;
for (const id of Summon.slice(1, -1)) {
    const {tip, crop} = renderer.atlas.poses[id];
    require(alphaNear(rgbaBytes(renderer.atlas.image(id, '')), crop, tip) > 224,
        `指尖锚点脱离身体：${id}`);
}
const tip = n => renderer.atlas.poses[Summon[n]].tip;
require(tip(1)[1] - tip(14)[1] > 145 && tip(19)[0] - tip(14)[0] > 16 &&
    Math.hypot(tip(31)[0] - tip(1)[0], tip(31)[1] - tip(1)[1]) < 3,
'手没有抬起、伸指或回到身侧');
for (let i = 2; i <= 31; i++)
    require(Math.hypot(tip(i)[0] - tip(i - 1)[0], tip(i)[1] - tip(i - 1)[1]) < 32,
        `抬手或回落中指尖突跳：${i}`);

// 先在独立特效层检查凝结、触发和绕到身后。黑尾巴不参与计数。
function spellPixels({pose: {rest}, feet}, image, rgba, width, scale) {
    let n = 0, x = 0, y = 0;
    for (let i = 0; i < rgba.length; i += 4) {
        if (rgba[i + 3] > 50 && rgba[i] > 80) {
            const dx = image.left + (i / 4 % width + .5) / scale - feet.x;
            require(dx >= -96 && dx <= 108, '贴边时魔法超出预留空间');
            n++;
            x += i / 4 % width;
            y += Math.floor(i / 4 / width);
        }
    }
    const {cue, tick} = rest;
    if (!image.spell || tick === 14) {
        require(n === 0, `余光或粒子未清场：${tick}`);
        return;
    }
    require(n > 0, `特效断帧：${tick}`);
    x /= n * scale;
    y /= n * scale;
    n /= scale ** 2;
    if (cue === 'Hover' || tick === 38) {
        const {contact: [u, v], x: left, y: top} = image.spell;
        const distance = Math.hypot(x - left - u * image.sx, y - top - v * image.sy);
        require(tick === 38
            ? distance < 5 && n > 900 && image.index === Summon[19]
            : distance > 6 && distance < 12 && n > 550 && n < 800, '悬浮位置或指尖触发错误');
    } else if (tick === 63)
        require(x < 180 && y > 250, 'Token 没有飞向后方椅脚');
    else if (cue === 'Glow')
        require(tick === 98 ? n > 500 : tick !== 105 || n < 25, '余光未衰减');
    else
        require(n > 15, `特效断帧：${tick}`);
}

// 再比较完整合成与移除魔法的同一画面，避免特效存在却被身体完全挡住。
function visibleSpell({tick, cue}, withSpell, without, scale) {
    let n = 0;
    for (let i = 0; i < withSpell.length; i += 4) {
        if (withSpell[i + 3] > 50 && (withSpell[i + 3] - without[i + 3] > 40 ||
            Math.abs(withSpell[i] - without[i]) > 40 ||
            Math.abs(withSpell[i + 1] - without[i + 1]) > 40 ||
            Math.abs(withSpell[i + 2] - without[i + 2]) > 40))
            n++;
    }
    const min = {Hover: 500, Tap: 800, Fly: 200, Legs: 250, Seat: 250, Back: 250};
    require(tick === 14 ? !n : n > (min[cue] ?? 0) * scale ** 2,
        `合成后魔法被遮挡：${cue} / ${tick} / ${n}`);
}

// 独立对照 Simulation.HitTest，以负原点工作区中的真实脚下锚点为准。
function hit(u, v) {
    const x = u / 240;
    const y = v / 240;
    return (x / .23) ** 2 + ((y + .76) / .24) ** 2 <= 1 ||
        (x / .2) ** 2 + ((y + .42) / .26) ** 2 <= 1 ||
        (Math.abs(x) < .14 && y >= -.26 && y <= 0);
}

let count = 0;
let minAlpha = 255;
let planted;

function verify(frame, image, scale, name) {
    const width = WIDTH * scale;
    const height = HEIGHT * scale;
    const surface = new Cairo.ImageSurface(Cairo.Format.ARGB32, width, height);
    surface.setDeviceScale(scale, scale);
    const cr = new Cairo.Context(surface);
    const pixels = () => Gdk.pixbuf_get_from_surface(surface, 0, 0, width, height).get_pixels();
    const clear = () => {
        cr.setOperator(Cairo.Operator.CLEAR);
        cr.paint();
        cr.setOperator(Cairo.Operator.OVER);
    };

    // 尾尖在身后时可能被裙子挡住，先独立检查，再从命中测试里完全剔除尾巴。
    paintTail(cr, frame, image);
    const {heart, p15} = frame.pose.tail;
    const angle = Math.atan2(heart.y - p15.y, heart.x - p15.x);
    const col = Math.floor((heart.x + image.tailX + 6 * Math.cos(angle)) * scale);
    const row = Math.floor((heart.y + image.tailY + 6 * Math.sin(angle)) * scale);
    const tip = (row * width + col) * 4;
    const tail = pixels();
    require(tail[tip + 3] >= 240 && tail[tip] + tail[tip + 1] + tail[tip + 2] <= 6,
        `心形尾尖断开：${frame.step} / ${image.index}`);
    const {crop, tail: socket} = renderer.atlas.poses[image.index];
    const rootX = Math.floor((image.x + (socket[0] - crop[0]) * image.sx) * scale);
    const rootY = Math.floor((image.y + (socket[1] - crop[1]) * image.sy) * scale);
    require(tail[(rootY * width + rootX) * 4 + 3] >= 240, `尾根离身：${frame.step}`);
    const below = Math.ceil((frame.feet.y - image.top) * scale);
    for (let i = below * width * 4 + 3; i < tail.length; i += 4)
        require(tail[i] <= 16, `心尾穿过落脚线：${frame.step} / ${image.index}`);
    clear();
    if (frame.activity === 'Summoning') {
        paintBehind(cr, frame, image);
        spellPixels(frame, image, pixels(), width, scale);
        clear();
    }
    paintBody(cr, image);
    const rgba = pixels();
    const checkSeat = frame.activity === 'Seated' && frame.pose.rest.tick === 0;
    if (image.spell || checkSeat || (previews && name)) {
        clear();
        let without;
        if (image.spell) {
            paintPet(cr, frame, {...image, spell: null});
            without = pixels();
            clear();
        }
        paintPet(cr, frame, image);
        if (image.spell)
            visibleSpell(frame.pose.rest, pixels(), without, scale);
        if (checkSeat) {
            const composite = pixels();
            const [cx, cy] = renderer.atlas.chair.crop;
            const center = k => seat.reduce((sum, p) => sum + p[k], 0) / seat.length;
            const u = Math.floor((image.chair.x + (center(0) - cx) * image.sx) * scale);
            // 锚点在 360 mm 横档，椅垫承托面在 454 mm。投影俯角为 4°。
            const cushion = center(1) - 94 * Math.cos(4 * Math.PI / 180) * 576 / 2120;
            const v = Math.floor((image.chair.y + (cushion - cy) * image.sy) * scale);
            require(rgba[(v * width + u) * 4 + 3] > 224, '坐姿未覆盖椅垫中心');
            let visible = 0;
            for (let i = 3; i < rgba.length; i += 4) {
                if (composite[i] > 224 && rgba[i] < 16 && tail[i] < 16)
                    visible++;
            }
            require(visible > 300 * scale ** 2, '椅子未显现在身体后方');
        }
        if (previews && name)
            surface.writeToPNG(`${previews}/${name}@${scale}x.png`);
    }
    cr.$dispose();
    surface.finish();

    const fx = frame.feet.x - image.left;
    const fy = frame.feet.y - image.top;
    require(rgba[3] === 0 && image.boxes.some(([x, y, w, h]) =>
        x <= fx && x + w > fx && y <= fy - 115 && y + h > fy - 115),
    `透明背景或身体中心命中错误：${image.index}`);
    for (const [x, y, w, h] of image.boxes) {
        for (let r = Math.floor(y * scale); r < (y + h) * scale; r++) {
            for (const u of [Math.floor(x * scale), Math.ceil((x + w) * scale)]) {
                require(hit(u / scale - fx, r / scale - fy) && hit(u / scale - fx, (r + 1) / scale - fy),
                    `命中外溢：${image.index} @ ${u},${r}`);
            }
            for (let c = Math.floor(x * scale); c < (x + w) * scale; c++)
                minAlpha = Math.min(minAlpha, rgba[(r * width + c) * 4 + 3]);
            require(minAlpha >= 224, `透明处命中：${image.index} @ ${x},${r}，alpha=${minAlpha}`);
        }
    }

    // 从裙腰下方到鞋底必须行行相连。只计身体本身，脚下只计深色鞋。
    if (scale === 1) {
        const floor = Math.floor(fy);
        const tread = row => rgba.subarray(row * width * 4, (row + 1) * width * 4)
            .some((v, i) => i % 4 === 3 && v > 16);
        require(tread(floor - 1) && !tread(floor + 1), `落脚线错误：${image.index}`);
        for (let r = floor - 100; r <= floor - 3; r++) {
            let span = 0;
            for (let c = 145; c <= 271; c++) {
                const at = (r * width + c) * 4;
                if (rgba[at + 3] > 200 && (r < floor - 3 || rgba[at] < 110))
                    span++;
            }
            require(span >= (image.index === 0 ? 8 : 4), `裙摆、腿或鞋底断开：${image.index} @ ${r}`);
        }
        const sole = dx => rgba[((floor - 4) * width + Math.round(fx) + dx) * 4 + 3];
        if (image.index === 0)
            require(sole(-11) > 225 && sole(11) > 225, '站姿鞋底未在中线两侧');
        if (['Summon', 'Sit'].includes(frame.pose.rest.clip)) {
            // 与旧坐地姿态不同，整段动作都保持鞋底在同一位置。
            const span = [];
            for (let dx = -95; dx <= 95; dx++) {
                if (sole(dx) > 224)
                    span.push(dx);
            }
            planted ??= span;
            require(span.length >= 8 && Math.abs(span[0] - planted[0]) <= 1 &&
                Math.abs(span.at(-1) - planted.at(-1)) <= 1, `起坐中鞋底滑动：${image.index}`);
        }
    }
    count++;
}

function iris(image, start = 0, end = 128) {
    const {eye: [ex, ey], crop: [left, top]} = renderer.atlas.poses[image.index];
    const data = rgbaBytes(image.pixels);
    let weight = 0;
    let sum = 0;
    for (let row = 0; row < 80; row++) {
        for (let col = start; col < end; col++) {
            const i = ((ey - top + row) * image.width + ex - left + col) * 4;
            const red = Math.max(0, data[i] - data[i + 1] - 40) * data[i + 3];
            sum += red * col;
            weight += red;
        }
    }
    return {weight, center: sum / weight};
}

function eye(frame, eyeSide, blink) {
    const sample = {...frame, pose: {...frame.pose, eyeSide, blink}};
    const image = renderer.prepare(sample);
    require(renderer.prepare(sample).pixels === image.pixels, '同一画面不应重复装配');
    return iris(image);
}

function expressions(frame) {
    const [left, open, right] = [-1, 0, 1].map(x => eye(frame, x, 0));
    const closed = eye(frame, 0, 1);
    const half = eye(frame, 0, .55);
    // 4D 的 75° 侧面，往脑后看时虹膜会藏进侧发，只剩颊色，红色重心不能
    // 当成瞳孔。检查朝前那只眼的位移，并量向前、平视、向后时露出的红色面积。
    const {clip, direction} = frame.pose.travel;
    const forward = direction > 0 ? right : left;
    const away = direction > 0 ? left : right;
    const gaze = clip === 'Front' ? left.center < open.center && open.center < right.center
        : direction * (forward.center - open.center) > .1 &&
          forward.weight > 1.15 * open.weight && away.weight < .85 * open.weight;
    require(gaze &&
        closed.weight < open.weight / 2 && closed.weight < half.weight && half.weight < open.weight,
    `眼神方向或眨眼不符：${frame.step} / ${JSON.stringify(frame.pose.travel)} / ${frame.pose.rest.frame}`);
}

// 按原图坐标量手掌，不把裁幅和桌面位移算进去。
function palm(index, [left, right, top, bottom] = [170, 262, 295, 359], minimum = 200,
    pixels = renderer.atlas.image(index, '')) {
    const {crop: [x, y, width]} = renderer.atlas.poses[index];
    const data = rgbaBytes(pixels);
    let n = 0, highest = bottom;
    let sum = 0;
    for (let v = top; v < bottom; v++) {
        for (let u = left; u < right; u++) {
            const i = ((v - y) * width + u - x) * 4;
            if (data[i] > 145 && data[i] - data[i + 2] > 17 && data[i + 3] > 240) {
                highest = Math.min(highest, v);
                sum += u;
                n++;
            }
        }
    }
    require(n > minimum, `手掌不可见：${index}`);
    if (index === 0)
        require(highest >= 136, '挥手时指尖高过眼睛');
    return sum / n;
}

// 起步最后一拍和收步第一拍要接住几乎静止的过脚姿势。
for (const sign of [-1, 1]) {
    const {Lift, PlantLeft, PlantRight} = renderer.atlas.clips[sign];
    for (const [a, b] of [Lift.slice(-2), PlantLeft, PlantRight])
        require(Math.abs(palm(a) - palm(b)) < 2, `起收步手掌突跳：${a} → ${b}`);
}

// 滚过前脚掌时更换受力点，只有同一只脚上的同一材料点才应固定在桌面上。
const stridePhases = renderer.atlas.clips.StrideTicks.map(tick => tick / (72 * 24));
function stridePhase(direction, index) {
    return stridePhases[renderer.atlas.clips[direction].Stride.indexOf(index)];
}

const last = [null, null];
let locks = 0;
let drift = 0;
function support(frame, image) {
    const {clip, direction} = frame.pose.travel;
    const {crop, soles} = renderer.atlas.poses[image.index];
    const phase = clip === 'Stride' ? stridePhase(direction, image.index) : 0;
    for (const [i, [x, y, lift]] of soles.entries()) {
        const loaded = frame.contact === 'Both' || frame.contact === ['Left', 'Right'][i];
        require((lift === 0) === loaded, `支撑脚不符：${frame.step} / ${image.index}`);
        if (!loaded) {
            last[i] = null;
            continue;
        }
        const ground = image.top + image.y + (y - crop[1]) * image.sy;
        const world = image.left + image.x + (x - crop[0]) * image.sx;
        const age = (phase + (i ? .8 : .3)) % 1;
        const point = clip !== 'Stride' ? 'ball' : age < .18 ? 'heel' : age <= .36 ? 'ball' : 'toe';
        // 鞋头向上弯：平踏时这颗材料点比实际最低的鞋底高约 0.91 像素。
        require(ground - frame.feet.y < .001 && frame.feet.y - ground < (point === 'toe' ? 1 : .05),
            `鞋底支点越界：${frame.step} / ${point}`);
        if (last[i]?.point === point && last[i].direction === direction) {
            drift = Math.max(drift, Math.abs(world - last[i].world));
            require(drift < .001, `支撑点滑动：${frame.step} / ${image.index} / ${drift}`);
            locks++;
        }
        last[i] = {point, world, direction};
    }
}

const area = {x: -1280.25, y: -53.25, width: 1280, height: 720};
const drag = [[0], [40_000, 'Down', -640, 550], [200_000, 'Move', -560, 330],
    [150_000, 'Up', -560, 330], [250_000], [250_000], [250_000]];
const frames = replay(root, area, drag);
require(frames.map(f => f.activity).join() === 'Idle,Held,Held,Falling,Falling,Landing,Idle',
    '拎起、放下、着地和恢复动作不符');
for (const [i, frame] of frames.entries()) {
    for (const scale of [1, 2])
        verify(frame, renderer.prepare(frame), scale, `drag-${i}-${frame.activity}`);
}

// 以 60 Hz 走完两个方向、两种收步和坐下起身；所有帧测落脚，每张不同姿态实绘 1× 和 2×。
// 第 4886 拍才出现向左行进的左脚收步；覆盖起身后的这段行程。
const ticks = Array.from({length: 5000}, (_, i) => [[16667, 16667, 16666][i % 3]]);
const route = {...area, width: 900};
const journey = replay(root, route, ticks);

// 把散步中的月月往回挪一小段，复现刚好落在两张图之间的双脚着地。
const desk = {x: 0, y: 0, width: 720, height: 720};
const start = Array.from({length: 38}, () => [250_000]);
const {feet: {x}} = replay(root, desk, start).at(-1);
for (const dx of [17, 18.9]) {
    const move = [...start, [0, 'Down', x, 600], [250_000, 'Move', x + dx, 600], [210_000, 'Up', x + dx, 600]];
    const moved = replay(root, desk, [...move, ...ticks.slice(0, 120)]).slice(move.length - 1);
    let between = false;
    last.fill(null);
    for (const [i, f] of moved.entries()) {
        if (f.pose.travel.clip !== 'Stride')
            break;
        const image = renderer.prepare(f);
        support(f, image);
        const {phase, direction} = f.pose.travel;
        const distance = p => Math.abs(p - phase);
        if (!between && f.contact === 'Both' &&
            distance(stridePhase(direction, image.index)) > Math.min(...stridePhases.map(distance)) + 1e-8) {
            between = true;
            const press = replay(root, desk, [...move, ...ticks.slice(0, i), [0, 'Down', f.feet.x, 600]]).at(-1);
            require(press.activity === 'Held' && press.contact === 'None' &&
                renderer.prepare(press).index === image.index, '在换脚边界按下时画面跳变');
        }
    }
    require(between, '没有覆盖异地续步时的双脚着地边界');
}

// 先以最大间隔推进到同一拍。即使第一张拿到的回帧已经按住，也不能丢失道具或翻回正面。
const actions = ['Aligning', 'Summoning', 'SittingDown', 'Seated', 'StandingUp', 'Departing'];
const interrupted = ['Turning', 'Walking', ...actions].map(activity =>
    journey.find(frame => frame.activity === activity && frame.progress > .35 &&
        (activity !== 'Walking' || frame.pose.travel.clip === 'Stride')));
for (const cue of ['Gather', 'Hover', 'Fly', 'Legs', 'Seat', 'Back', 'Glow', 'Scatter'])
    interrupted.push(journey.find(f => f.pose.rest.cue === cue && f.pose.rest.amount >= .5));
interrupted.push(journey.find(f => f.activity === 'SittingDown' && f.pose.rest.frame === 4));
for (const f of interrupted) {
    const {activity} = f;
    const {x, y} = f.feet;
    const prefix = [...Array(Math.floor(f.step / 15)).fill([250_000]), ...ticks.slice(0, f.step % 15)];
    const samples = replay(root, route, [
        ...prefix, [0, 'Down', x, y - 115], [66_000], [0, 'Up', x, y - 115],
        [0, 'Down', x, y - 115], [80_000, 'Move', x + 60, y - 200], [0, 'Cancel', 0, 0],
        [250_000], [250_000],
    ]).slice(-8);
    const {index, chair, spell} = renderer.prepare(f);
    require(samples.slice(0, 4).every(s => {
        const image = renderer.prepare(s);
        return !image.remains && image.index === index && image.chair?.opacity === chair?.opacity &&
            image.chair?.pixels === chair?.pixels && image.spell?.cue === spell?.cue &&
            image.spell?.amount === spell?.amount && s.pose.rest.tick === f.pose.rest.tick;
    }) &&
        samples[1].activity === 'Held' && samples[1].contact === 'None' &&
        samples[2].interactions.lastRelease === 'Tap', `轻点使身体跳变：${activity}`);
    require(samples.slice(4).every(s => {
        const image = renderer.prepare(s);
        const elapsed = s.step - samples[4].step;
        const first = spell?.cue === 'Scatter' ? Math.round(chair.amount * 30) : 0;
        if (chair && first + elapsed < 30) {
            const old = image.remains;
            require(old?.spell.cue === 'Scatter' && !old.desk &&
                Math.abs(old.chair.amount - (first + elapsed) / 30) < .00001 &&
                Math.abs(old.left + old.chair.x - (x + (crop[0] - 216) * image.sx)) < .001 &&
                Math.abs(old.top + old.chair.y - (y + (crop[1] - 562) * image.sx)) < .001,
            `拖离时椅子跟手或星屑重播：${activity}`);
            if (!elapsed)
                require(rgbaBytes(chair.pixels).every((v, i) => v === old.chair.pixels[i]),
                    `未织完或已消散的椅子重新出现：${activity}`);
        } else {
            require(!image.remains, `未召椅或消散后仍有残影：${activity}`);
        }
        return !image.chair && !image.spell && s.pose.rest.clip === 'None';
    }) && samples[5].interactions.lastRelease === 'Cancel' &&
        renderer.prepare(samples[4]).index === (actions.includes(activity) ? index : 0) &&
        renderer.prepare(samples[7]).index === 0, `抓走后姿态突跳或未清场：${activity}`);
}

const seen = new Set();
const down = new Set();
const up = new Set();
// 近手随远手施法轻摆再收回，不能把原片第 7 帧向外伸的右臂一直挂在身侧。
const right = [140, 215, 300, 344];
const counter = Summon.map(id => palm(id, right));
require(counter[0] - counter[19] > 5 && counter.at(-1) - counter[19] > 5 &&
    counter.every((x, i) => !i || Math.abs(x - counter[i - 1]) < 2.5), '右手未自然跟随施法');
// 椅子完成后才从垂手站姿接到原片。左右手都要经过中间帧，不能只切换索引。
for (const region of [right, [300, 362, 300, 344]]) {
    const reach = Sit.slice(0, 7).map(id => palm(id, region));
    require(reach[0] - reach.at(-1) > 5 &&
        reach.every((x, i) => !i || Math.abs(x - reach[i - 1]) < 4.5), '双臂接入顺裙时突跳或停顿');
}
// 原片第 41 帧近手正带着裙边前移，第 57 帧双手应已翻到腿面。
const near = [132, 236, 340, 409];
require(palm(Sit[56], near) - palm(Sit[40], near) > 30 &&
    palm(Sit[56], [240, 290, 340, 409], 140) > 250, '顺裙动作未从髋侧带到腿面');
// 站立、换脚、顺裙、坐稳必须使用同一机位基准；逐个原帧量接缝而非只核对片长。
const restTrack = [...Align, ...Summon, ...Sit];
let restShift = 0;
for (const [i, id] of restTrack.slice(1).entries()) {
    const a = renderer.atlas.poses[restTrack[i]];
    const b = renderer.atlas.poses[id];
    for (const joint of ['eye', 'shoulders', 'tail']) {
        const [x, y] = a[joint];
        const [u, v] = b[joint];
        restShift = Math.max(restShift, Math.hypot(x - u, y - v));
        require(restShift < 11, `起坐附着点突跳：${joint} ${restTrack[i]} → ${id}`);
    }
}
const began = new Map();
const cues = new Map();
let mask;
let previousStride = null;
for (const frame of journey) {
    const {activity, progress, pose: {rest, travel: {clip, direction}}} = frame;
    const image = renderer.prepare(frame);
    if (clip === 'Front')
        last.fill(null);
    else
        support(frame, image);
    // 匀加减速时脚底锁住还不够：肩部也要逐拍前进，直到下一段收步。
    // 只对未被手动挪动的完整行程要求每拍都有精确的位移样本。
    if (clip === 'Stride' || previousStride) {
        const {crop, shoulders} = renderer.atlas.poses[image.index];
        const shoulder = image.left + image.x + (shoulders[0] - crop[0]) * image.sx;
        const correction = image.left + image.x + (216 - crop[0]) * image.sx - frame.feet.x;
        require(Math.abs(correction) < .001, `起步或刹停缺少对应姿态：${frame.step}`);
        if (previousStride)
            require(direction * (shoulder - previousStride.shoulder) > 0 && image.index !== previousStride.index,
                `肩部停顿或倒退：${frame.step}`);
        previousStride = clip === 'Stride' ? {shoulder, index: image.index} : null;
    }
    if (actions.includes(activity)) {
        if (!began.has(activity))
            began.set(activity, frame.step);
        const tick = frame.step - began.get(activity);
        const offset = Math.floor(tick * 24 / 60);
        require(tick === rest.tick && clip === 'Front' && frame.plan.intent === 'Rest',
            `休息计时不符：${frame.step}`);
        if (activity === 'Aligning' || activity === 'Departing') {
            const n = activity === 'Aligning' ? offset : 12 - offset;
            require(rest.clip === 'Align' && rest.frame === n && image.index === Align[n] &&
                !image.chair && !image.spell, `站姿转接错误：${frame.step}`);
        } else if (activity === 'Summoning') {
            const n = Math.min(32, Math.floor(tick / 2));
            if (!cues.has(rest.cue))
                cues.set(rest.cue, tick);
            require(rest.clip === 'Summon' && rest.frame === n && image.index === Summon[n] &&
                !!image.chair === (tick >= 64) && !!image.spell === (tick >= 14 && tick < 106),
            `抬手、魔法与椅子不同步：${tick}`);
            if (image.spell)
                require(image.spell.cue === rest.cue && image.spell.amount === rest.amount,
                    '绘制未使用模拟事件');
            if (tick >= 64 && tick < 98) {
                const next = image.chair.pixels;
                for (let i = 3; i < next.length; i += 4)
                    require(next[i] <= chairPixels[i] && (!mask || next[i] >= mask[i]), '椅子编织中倒退或越界');
                mask = next;
                const visible = p => alphaNear(next, crop, p) > 224;
                if (tick === 75)
                    require(legs.every(visible) && !seat.some(visible), '椅腿未成形或过早出现坐面');
                if (tick === 83)
                    require(seat.every(visible) && !back.some(visible), '坐面未成形或过早出现靠背');
            } else if (tick >= 98)
                require(image.chair.pixels === pixels && image.chair.opacity === 1, '余光时椅子未完整显现');
        } else {
            const n = activity === 'Seated' ? 90 : activity === 'SittingDown' ? 1 + offset : 90 - offset;
            const scattering = activity === 'StandingUp' && tick >= 195;
            require(rest.clip === 'Sit' && rest.frame === n && image.index === Sit[n - 1] &&
                (scattering ? image.spell?.cue === 'Scatter' && Math.abs(image.chair.amount - (tick - 195) / 30) < .00001
                    : !image.spell && image.chair?.pixels === pixels), `起坐相位不符：${frame.step}`);
            if (activity !== 'Seated')
                (activity === 'SittingDown' ? down : up).add(n);
        }
        if (image.chair) {
            const {crop: [cx, cy]} = renderer.atlas.chair;
            const {crop: [x, y]} = renderer.atlas.poses[image.index];
            require(image.sy === image.sx && image.sy === image.chair.sy &&
                Math.abs(image.chair.x - image.x - (cx - x) * image.sx) < .001 &&
                Math.abs(image.chair.y - image.y - (cy - y) * image.sy) < .001,
                `椅子与身体投影不一致：${frame.step}`);
        }
    } else {
        require(!image.chair && !image.spell && rest.clip === 'None', `休息之外残留道具：${frame.step}`);
    }
    const seated = activity === 'Seated' && rest.tick === 0;
    const summon = activity === 'Summoning';
    // 顺裙的起点与施法首尾共用人物图，也要检查椅子完整、余光已消的那一拍。
    const joining = activity === 'SittingDown' && rest.tick === 0;
    if (seen.has(image.index) && !seated && !summon && !joining && !(rest.cue === 'Scatter' && rest.tick === 210))
        continue;
    seen.add(image.index);
    const phase = clip === 'Stride' ? stridePhase(direction, image.index) : progress;
    const name = summon ? [0, 10, 22, 32, 38, 48, 61, 72, 81, 92, 98, 106].includes(rest.tick)
        && `Summon-${rest.tick}-${rest.cue}` : image.index === 0 || seated ||
        (rest.clip === 'Sit' && [1, 4, 7, 23, 28, 41, 57, 61, 79].includes(rest.frame))
        ? `${activity}-${rest.frame}` :
        clip !== 'Front' && [0, .25, .5, .75].includes(phase) && `${clip}-${direction}-${phase}`;
    for (const scale of [1, 2])
        verify(frame, image, scale, name);
    if (clip === 'Front' || clip === 'Stride' || clip === 'Lift')
        expressions(frame);
}
require([...cues.keys()].join() === 'Raise,Gather,Hover,Tap,Fly,Legs,Seat,Back,Glow,Ready' &&
    [...cues.values()].join() === '0,14,28,38,44,64,76,84,98,106', '事件次序或触发拍错误');
require([...began.keys()].join() === actions.join() && down.size === 90 && up.size === 90 &&
    began.get('Summoning') - began.get('Aligning') === 30 &&
    began.get('SittingDown') - began.get('Summoning') === 108 &&
    began.get('Seated') - began.get('SittingDown') === 225 &&
    began.get('Departing') - began.get('StandingUp') === 225 &&
    journey[began.get('Departing') + 29].plan.reason === 'Rested', '没有走完完整的坐下与起身');
require(locks > 1000, '没有检查完整行程的支撑点');
// 开场行程仍须完整覆盖全部 578 个原姿态，桌前动作在 desk.js 中单独回放。
const ordinary = renderer.atlas.clips.BookReach[1];
require(seen.size === ordinary && renderer.atlas.poses.slice(0, ordinary).every((_, i) => seen.has(i)),
    `真实行程只有 ${seen.size} 个姿态`);

// 从同一进程入口以不同频率取样，逆序重绘，验证缓存、上次绘制和漏掉的事件都不影响本帧。
function composite(frame) {
    const surface = new Cairo.ImageSurface(Cairo.Format.ARGB32, WIDTH, HEIGHT);
    const cr = new Cairo.Context(surface);
    paintPet(cr, frame, renderer.prepare(frame));
    cr.$dispose();
    const pixbuf = Gdk.pixbuf_get_from_surface(surface, 0, 0, WIDTH, HEIGHT);
    surface.finish();
    return GLib.compute_checksum_for_bytes(GLib.ChecksumType.SHA256, pixbuf.read_pixel_bytes());
}
const summon = began.get('Summoning');
const hashes = journey.slice(summon - 1, summon - 1 + 108).map(composite);
const skip = Array(Math.floor((summon - 1) / 15)).fill([250_000]);
for (const pattern of [[33333, 33333, 33334], [250000, 38741, 103059]]) {
    const tail = Array.from({length: 66}, (_, i) => [pattern[i % pattern.length]]);
    const frames = replay(root, route, [...skip, ...tail]).filter(f => f.activity === 'Summoning');
    require(frames.length >= 12, '未覆盖合帧召唤');
    for (const frame of frames.reverse())
        require(composite(frame) === hashes[frame.step - summon], `合帧或倒序重读改变召唤画面：${frame.step}`);
}
print(`${count} renders, ${seen.size} poses, minimum pick alpha ${minAlpha}/255, ${locks} locks, max drift ${drift.toFixed(6)} px`);
print(`Summon: ${[...cues.keys()].join(' → ')}, ${interrupted.length} hold / release / cancel cases`);
print(`Sit: ${down.size} down / ${up.size} up, largest eye/shoulder/tail step ${restShift.toFixed(3)} source px`);

// 跨过原有眨眼节拍，连同转头时的半闭、全闭以及回正一起验，不给回帧补表情。
const portraits = new Set();
const localClips = renderer.atlas.reactions.clips;
const lower = rgbaBytes(renderer.atlas.image(0, '')).slice(240 * renderer.atlas.poses[0].crop[2] * 4);

// 分开量实际画面里的两只眼。正视与头片首尾应相差不到半个源像素，不能靠闭眼通过。
const front = {index: 0, pixels: renderer.atlas.image(0, ''), width: renderer.atlas.poses[0].crop[2]};
const neutral = [0, 64].map(x => iris(front, x, x + 64));
function frontEyes(image, step, blink = 0) {
    require(image.index === 0, `正视时换了身体：${step}`);
    for (const [i, ref] of neutral.entries()) {
        const {weight, center} = iris(image, i * 64, (i + 1) * 64);
        const ratio = weight / ref.weight;
        require(blink >= .8 ? ratio < .4 : blink >= .3 ? ratio > .4 && ratio < .8 :
            ratio > .9 && Math.abs(center - ref.center) < .5, `正视偏移或眨眼错误：${step} / ${i}`);
    }
}

// 逐拍合成作对照，再以 30 Hz 请求同一行程。按放保留原拍及零时长请求，
// 逆序重绘时不能借用上一帧的眼神，也不能依赖读到了每一张头片。
function mergedReplies(seq) {
    const expected = seq.map(({frame}) => composite(frame));
    let step = seq[0].frame.step - 1;
    const lead = intervals(0, step, 15);
    const ticks = [...lead], shown = [];
    for (const [i, {frame, scene, down, cursor}] of seq.entries()) {
        const tap = !!down !== !!seq[i - 1]?.down;
        if (i % 2 && !tap)
            continue;
        const [[us]] = intervals(step, frame.step, 2);
        ticks.push([us, null, 0, 0, scene]);
        if (tap)
            ticks.push([0, down ? 'Down' : 'Up', cursor.x, cursor.y]);
        shown.push([ticks.length - lead.length - 1, i]);
        step = frame.step;
    }
    const frames = replay(root, seq[0].area, ticks, false, lead.length);
    for (const [j, i] of shown.reverse())
        require(frames[j].step === seq[i].frame.step && composite(frames[j]) === expected[i],
            `合帧或倒序重读改变回应画面：${seq[i].frame.step}`);
}

// 同机位中性唇线约 3 像素宽，张口笑约 7 像素高。检查实际装配到脸上的
// 唇线，防止把眨眼当成浅笑，或在合眼一瞬又换回张口的表情。
function checkSmile(image) {
    const [x, y, w] = renderer.atlas.poses[image.index].crop;
    const data = rgbaBytes(image.pixels);
    let left = 230, right = 202, rows = 0;
    for (let v = 145; v < 160; v++) {
        let lip = false;
        for (let u = 202; u < 230; u++) {
            const i = ((v - y) * w + u - x) * 4;
            if (data[i + 1] < 180 && data[i] - data[i + 1] > 35) {
                lip = true;
                left = Math.min(left, u);
                right = Math.max(right, u);
            }
        }
        if (lip) rows++;
    }
    require(right - left >= 5 && rows <= 3, '浅笑应保持舒展的薄唇线，不张口');
}

for (const name of ['approach', 'left', 'above', 'taps']) {
    const seq = visit(root, name);
    if (name === 'approach') {
        const noticed = seq.findIndex(s => s.frame.pose.attentive);
        const tilt = seq.findIndex(s => s.frame.pose.gesture.cue === 'TiltRight');
        require(noticed > 66 && noticed < 124 && tilt > 124 &&
            renderer.prepare(seq[noticed + 4].frame).face === 'right', '掠过、靠近和停稳后的眼神顺序错误');
    } else if (name === 'taps') {
        mergedReplies(seq);
        const smile = seq.filter(s => s.frame.pose.social.kind === 'SoftSmile');
        const keys = smile.map(s => localClips.SoftSmile.indexOf(renderer.prepare(s.frame).portrait));
        require(smile.length === 102 && keys.filter(i => i === 7).length >= 55 &&
            keys[32] === 7 && keys[47] === 9 && keys[72] === 7 && keys.at(-1) === -1,
        '浅笑应有停留，眨眼后嘴角也不能立刻收回');
        // 原片第 04 段从零基 644 帧开始。第二次按放在 836/840，点头从 845 起。
        for (const [start, end] of [[50, 53], [145, 149], [186, 202], [229, 247]]) {
            for (const {frame} of seq.slice(start, end + 1))
                frontEyes(renderer.prepare(frame), frame.step);
        }
        for (const t of [93, 216])
            frontEyes(renderer.prepare(seq[t].frame), seq[t].frame.step, 1);
        require(renderer.prepare(seq[160].frame).face === 'left' &&
            renderer.prepare(seq[260].frame).face === 'right', '轻回应后没有继续向两侧张望');
    }
    for (const {frame} of seq) {
        const image = renderer.prepare(frame);
        if (image.portrait === null || portraits.has(image.portrait))
            continue;
        const track = localClips[frame.pose.gesture.cue];
        require(image.index === 0 && !image.face && track.includes(image.portrait) &&
            !image.chair && !image.desk && !image.spell, '头片叠眼、串姿态或带出了道具');
        if (localClips.SoftSmile.indexOf(image.portrait) >= 7)
            checkSmile(image);
        const pixels = rgbaBytes(image.pixels);
        require(GLib.Bytes.new(lower).equal(pixels.subarray(pixels.length - lower.length)), '点头时下身也在变化');
        for (const scale of [1, 2])
            verify(frame, image, scale, `head-${image.portrait}`);
        portraits.add(image.portrait);
    }
}
require(portraits.size === 42, `只覆盖了 ${portraits.size} 个正面头部姿态`);

// 在同一步相的实际底图上量轮廓：光移瞳孔不能通过。颈肩以下逐字节不变。
const turns = new Set();
for (const name of ['walk', 'reverse', 'lift', 'plant']) {
    const seq = visit(root, name);
    mergedReplies(seq);
    const replies = seq.filter(s => s.frame.pose.social.kind === 'Glance');
    require(replies.length === (name === 'plant' ? 30 : 77) &&
        renderer.prepare(replies[4].frame).face === 'blink', `行走回应起落错误：${name}`);
    const arc = [];
    let facingUser = 0;
    last.fill(null);
    for (const {frame} of replies) {
        const image = renderer.prepare(frame);
        const {gesture, travel} = frame.pose;
        support(frame, image);
        const key = Math.round(gesture.amount * 5);
        if (arc.at(-1) !== key)
            arc.push(key);
        if (!key) {
            require(image.portrait === null && (frame.pose.blink >= .3 ||
                image.face === (travel.direction > 0 ? 'right' : 'left')), '侧头前后没有看回行进方向');
            continue;
        }
        require(gesture.cue === 'Glance' && !image.face &&
            image.portrait === localClips[`Glance:${image.index}`][key - 1] &&
            renderer.atlas.clips[travel.direction][travel.clip].includes(image.index),
        `回头时串步或叠眼：${frame.step}`);
        const pixels = rgbaBytes(image.pixels);
        const base = rgbaBytes(renderer.atlas.image(image.index, ''));
        const end = image.width * 260 * 4;
        require(GLib.Bytes.new(base.subarray(end)).equal(pixels.subarray(end)), '转头改变了原步相下身');
        if (key === 5) {
            facingUser++;
            let changed = 0;
            for (let i = 3; i < end; i += 4)
                changed += Math.abs(base[i] - pixels[i]) >= 128;
            require(changed > 1800, `转头不可辨：${name} / ${frame.step}`);
        }
        turns.add(travel.clip + travel.direction);
        if (!portraits.has(image.portrait)) {
            for (const scale of [1, 2])
                verify(frame, image, scale, `glance-${image.portrait}`);
            portraits.add(image.portrait);
        }
    }
    require(arc.join('') === (name === 'plant' ? '0123210' : '01234543210'), `侧头跳片或折返：${name}`);
    // 36 拍正视，前后各 3 拍也已就近取到同一步相的最正面头片。
    require(facingUser === (name === 'plant' ? 0 : 42), `正视停留时长错误：${name}`);
    require(!seq.at(-1).frame.pose.attentive && renderer.prepare(seq.at(-1).frame).portrait === null,
        `走动结束后头片残留：${name}`);
}
require(turns.has('Stride1') && turns.has('Stride-1') && [...turns].some(s => s.startsWith('Lift')) &&
    [...turns].some(s => s.startsWith('Plant')), '未覆盖两个方向的匀速、起步或收步');

for (const name of ['page', 'typing']) {
    const seq = visit(root, name);
    const replies = seq.filter(({frame}) => frame.pose.social.kind === 'Acknowledge');
    require(replies.length === 28 && replies.every(({frame}) => {
        const image = renderer.prepare(frame);
        return image.portrait === null && frame.activity === seq[0].frame.activity && !!image.desk.patch;
    }) && renderer.prepare(replies[12].frame).face === 'blink' && !seq.at(-1).frame.pose.attentive,
    `忙时没有短暂回应并继续原动作：${name}`);
}
const hello = visit(root, 'greeting');
mergedReplies(hello);
const greeting = hello.filter(s => s.frame.pose.social.kind === 'Greet');
const wave = new Set(), centers = [];
require(greeting.length === 180, '主动招呼时长错误');
for (const {frame} of greeting) {
    const image = renderer.prepare(frame);
    frontEyes(image, frame.step, frame.pose.blink);
    const {clip, frame: n} = frame.pose.rest;
    require(frame.feet.x === greeting[0].frame.feet.x && frame.contact === 'Both' &&
        !image.chair && !image.desk && !image.spell && image.index === 0 &&
        image.portrait === (clip === 'None' ? null : localClips.Wave[n - 1]),
    '挥手时转身、换脚、跟随、串片或误施法');
    if (clip !== 'Wave' || wave.has(n))
        continue;
    wave.add(n);
    if (n >= 32)
        centers[n] = palm(0, [284, 384, 120, 201], 300, image.pixels);
    for (const scale of [1, 2])
        verify(frame, image, scale, `wave-${n}`);
}
require(wave.size === 48 && centers[48] - centers[32] > 24 &&
    greeting.some(s => s.frame.pose.rest.clip === 'Wave' && renderer.prepare(s.frame).face === 'blink'),
'掌心未展开、摆幅太小或挥手时不能眨眼');
const stop = visit(root, 'withdraw').filter(s => s.frame.pose.unfold.clip === 'Wave');
require(stop.length === 28 && stop[0].frame.pose.unfold.frame === 48 &&
    stop.every(({frame}) => renderer.prepare(frame).portrait === localClips.Wave[frame.pose.unfold.frame - 1]),
'中断招呼没有从当前手位收回');
for (const {frame} of stop)
    frontEyes(renderer.prepare(frame), frame.step, frame.pose.blink);

for (const name of ['focus', 'busy', 'reserve', 'menu', 'blocked']) {
    const seq = visit(root, name);
    const first = seq[0].frame, last = seq.at(-1).frame;
    const hide = seq.findIndex(s => !s.visible);
    if (name === 'blocked' || name === 'menu') {
        const short = name === 'menu';
        const end = seq.findIndex((s, i) => i > hide && s.visible);
        require(hide === (short ? 54 : 60) && end === (short ? 149 : 333) &&
            seq.slice(end).every(s => s.visible) && (short
                ? last.activity === 'Reading' && last.pose.rest.tick - first.pose.rest.tick === seq.length - 1 - (end - hide)
                : !renderer.prepare(last).chair), '短菜单拆桌、遮挡闪烁或恢复错误');
    } else {
        const exits = seq.filter(s => s.frame.pose.propExit?.elapsed === 1);
        require(hide < 0 && last.feet.x < first.feet.x && exits.length === (name === 'busy' ? 1 : 0) &&
            seq.every(s => !s.frame.pose.attentive) && (name === 'reserve'
                ? renderer.prepare(last).desk?.item === 'Book' && last.footprint.right <= seq.at(-1).scene.protectedAreas[0].x
                : seq.filter(s => s.frame.pose.travel.clip === 'TurnOut' && !s.frame.progress).length === 1),
        `操作期间未平稳退让：${name}`);
    }
}
print(`日常：${portraits.size} 个头部和 ${wave.size} 个挥手姿态，最小拾取 alpha ${minAlpha}，` +
    `浅笑、双向侧头、挥手与收手、忙碌、闪切、预留桌位与显隐通过`);
