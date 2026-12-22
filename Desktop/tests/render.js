// gjs -m Desktop/tests/render.js local/output/ubuntu-motion [新预览目录]
import Cairo from 'cairo';
import Gdk from 'gi://Gdk?version=4.0';
import Gio from 'gi://Gio';
import {Renderer, WIDTH, HEIGHT, paintTail} from '../gnome/render.js';
import {paintBody, replay} from './studio.js';

const [root, previews] = ARGV;
const renderer = new Renderer(`${root}/sprites`);
if (previews)
    Gio.File.new_for_path(previews).make_directory(null);

function require(ok, message) {
    if (!ok)
        throw new Error(message);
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
function verify(frame, image, scale, name) {
    const width = WIDTH * scale;
    const height = HEIGHT * scale;
    const surface = new Cairo.ImageSurface(Cairo.Format.ARGB32, width, height);
    surface.setDeviceScale(scale, scale);
    const cr = new Cairo.Context(surface);
    const pixels = () => Gdk.pixbuf_get_from_surface(surface, 0, 0, width, height).get_pixels();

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
    cr.setOperator(Cairo.Operator.CLEAR);
    cr.paint();
    cr.setOperator(Cairo.Operator.OVER);
    paintBody(cr, image);
    const rgba = pixels();
    if (previews && name) {
        cr.setOperator(Cairo.Operator.DEST_OVER);
        paintTail(cr, frame, image);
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
            require(span >= (image.index <= 32 ? 8 : 4), `裙摆、腿或鞋底断开：${image.index} @ ${r}`);
        }
        const sole = dx => rgba[((floor - 4) * width + Math.round(fx) + dx) * 4 + 3];
        if (image.index === 0)
            require(sole(-11) > 225 && sole(11) > 225, '站姿鞋底未在中线两侧');
        if (image.index === 32)
            require(sole(-11) < 10 && sole(34) > 225, '坐姿未收脚');
    }
    count++;
}

function eye(frame, x, blink) {
    const sample = {...frame, pose: {...frame.pose, eyes: {x}, blink}};
    const image = renderer.prepare(sample);
    const {eye: [ex, ey], crop: [left, top]} = renderer.atlas.poses[image.index];
    const data = image.face ? image.pixels : image.pixels.get_data();
    let weight = 0;
    let sum = 0;
    for (let row = 0; row < 80; row++) {
        for (let col = 0; col < 128; col++) {
            const i = ((ey - top + row) * image.width + ex - left + col) * 4;
            const red = Math.max(0, data[i] - data[i + 1] - 40) * data[i + 3];
            sum += red * col;
            weight += red;
        }
    }
    require(renderer.prepare(sample).pixels === image.pixels, '同一画面不应重复装配');
    return {weight, center: sum / weight};
}

function expressions(frame) {
    const [left, open, right] = [-1, 0, 1].map(x => eye(frame, x, 0));
    const closed = eye(frame, 0, 1);
    const half = eye(frame, 0, .55);
    require(left.center < open.center && open.center < right.center &&
        closed.weight < open.weight / 2 && closed.weight < half.weight && half.weight < open.weight,
    `眼神方向或眨眼不符：${JSON.stringify(frame.pose.travel)}`);
}

// 侧身交接时，近侧手掌位于深色裙面上。按原图坐标测肤色区域的水平中心，
// 避免把裁幅、桌面位移或远侧的手也算进去。
function palm(index) {
    const {crop: [x, y, width]} = renderer.atlas.poses[index];
    const data = renderer.atlas.image(index, '').get_data();
    let n = 0;
    let sum = 0;
    for (let v = 270; v < 334; v++) {
        for (let u = 170; u < 262; u++) {
            const i = ((v - y) * width + u - x) * 4;
            if (data[i] > 145 && data[i] - data[i + 2] > 17 && data[i + 3] > 240) {
                sum += u;
                n++;
            }
        }
    }
    require(n > 200, `侧身手掌不可见：${index}`);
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
const ticks = Array.from({length: 3800}, (_, i) => [[16667, 16667, 16666][i % 3]]);
const journey = replay(root, {...area, width: 900}, ticks);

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

// 不依赖上一帧的缓存：即使第一张拿到的回帧已经按住，侧脸也不能翻回正面、
// 坐姿也不能突然站起。按住期间仍可眨眼和呼吸。
for (const activity of ['Turning', 'Walking', 'Seated']) {
    const f = journey.find(frame => frame.activity === activity && frame.progress > .35 &&
        (activity !== 'Walking' || frame.pose.travel.clip === 'Stride'));
    const {x, y} = f.feet;
    const samples = replay(root, {...area, width: 900}, [
        ...ticks.slice(0, f.step), [0, 'Down', x, y - 115], [66_000], [0, 'Up', x, y - 115],
    ]).slice(-3);
    const {index} = renderer.prepare(f);
    require(samples.every(s => renderer.prepare(s).index === index) &&
        samples[1].activity === 'Held' && samples[1].contact === 'None' &&
        samples[2].interactions.lastRelease === 'Tap', `轻点使身体跳变：${activity}`);
}

const seen = new Set();
const down = new Set();
const up = new Set();
let previousStride = null;
for (const frame of journey) {
    const {activity, progress, pose: {travel: {clip, direction}}} = frame;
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
    if (activity === 'SittingDown' || activity === 'StandingUp') {
        const expected = Math.round(32 * (activity === 'SittingDown' ? progress : 1 - progress));
        require(image.index === expected, '屈膝或起身进度不符');
        (activity === 'SittingDown' ? down : up).add(image.index);
    }
    if (seen.has(image.index))
        continue;
    seen.add(image.index);
    const phase = clip === 'Stride' ? stridePhase(direction, image.index) : progress;
    const name = [0, 8, 16, 24, 32].includes(image.index) ? `${activity}-${image.index}` :
        clip !== 'Front' && [0, .25, .5, .75].includes(phase) && `${clip}-${direction}-${phase}`;
    for (const scale of [1, 2])
        verify(frame, image, scale, name);
    if (clip === 'Front' || clip === 'Stride' || clip === 'Lift')
        expressions(frame);
}
require(down.size === 27 && up.size === 32, '没有走完坐下与起身');
require(locks > 1000, '没有检查完整行程的支撑点');
require(seen.size === renderer.atlas.poses.length, `真实行程只有 ${seen.size} 个姿态`);
print(`${count} renders, ${seen.size} poses, minimum pick alpha ${minAlpha}/255, ${locks} locks, max drift ${drift.toFixed(6)} px`);
