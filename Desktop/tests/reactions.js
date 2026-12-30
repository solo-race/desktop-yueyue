// 不写状态、不加载工程源码图。打包后沿真实管道重放，并在 1× / 2× 量实际像素。
import Cairo from 'cairo';
import Gdk from 'gi://Gdk?version=4.0';
import {Renderer, WIDTH, HEIGHT, paintBody, paintPet, deskArea, intervals, replay, rgbaBytes} from './studio.js';
import {encounter} from './encounters.js';

const [root] = ARGV;
const renderer = new Renderer(`${root}/sprites`);
const {poses, reactions, clips, desk} = renderer.atlas;
const seen = new Set();
let renders = 0, alpha = 255, locks = 0, drift = 0;

function check(ok, message) {
    if (!ok)
        throw new Error(message);
}

function raster(scale, paint) {
    const surface = new Cairo.ImageSurface(Cairo.Format.ARGB32, WIDTH * scale, HEIGHT * scale);
    surface.setDeviceScale(scale, scale);
    const cr = new Cairo.Context(surface);
    paint(cr);
    cr.$dispose();
    const pixbuf = Gdk.pixbuf_get_from_surface(surface, 0, 0, WIDTH * scale, HEIGHT * scale);
    surface.finish();
    return pixbuf.get_pixels();
}

function project(image, pose, [u, v]) {
    const x = (u - pose.crop[0]) * image.sx;
    const y = (v - pose.crop[1]) * image.sy;
    const c = Math.cos(image.angle), s = Math.sin(image.angle);
    return [image.x + c * x - s * y, image.y + c * y + s * x];
}

function attachment(f, image, p) {
    const {root} = f.pose.tail;
    const [x, y] = project(image, p, p.tail);
    check(Math.hypot(image.tailX + root.x + image.rootShift - x,
        image.tailY + root.y + image.rootDrop - y) < .001, `尾根脱离：${f.step}`);
    if (!image.desk)
        return;
    // 手还在原页、原键上时，沿用那一拍而不是警告的拍号。扶桌才换接触片。
    const {motion, tick} = f.pose.desk;
    const n = Math.floor(tick / 2);
    const base = motion === 'Scan' ? clips.TurnPage[0] : clips[motion][motion === 'Type' ? n % 48 : n];
    const patch = f.pose.reaction.kind === 'HandsOff' ? p.patch : poses[base].patch;
    const [u, v, width] = desk.crop;
    const {x: left, y: top, sx, sy} = image.desk.layer;
    check(image.chair && patch && image.desk.patch === patch &&
        Math.abs(image.left + left + (216 - u) * sx - f.feet.x) < .001 &&
        Math.abs(image.top + top + (562 - v) * sy - f.feet.y) < .001,
    `手与桌具不同步：${f.step}`);
    const src = patch.get_data(), pixels = image.desk.layer.pixels;
    for (let j = 0; j < 80; j++) {
        const offset = 4 * ((304 - v + j) * width + 96 - u);
        for (let i = 0; i < 208 * 4; i++) {
            if (pixels[offset + i] !== src[j * 208 * 4 + i])
                throw new Error(`手指或纸页遮挡错位：${f.step} / ${i}, ${j}`);
        }
    }
}

function picks(f, image) {
    check(image.boxes.length, `身体未参与拾取：${f.step}`);
    for (const scale of [1, 2]) {
        const body = raster(scale, cr => paintBody(cr, image));
        const layer = image.desk && raster(scale, cr => paintBody(cr, image.desk.layer));
        for (const [x, y, w, h] of image.boxes) {
            for (let v = Math.floor(y * scale); v < (y + h) * scale; v++) {
                for (let u = Math.floor(x * scale); u < (x + w) * scale; u++) {
                    const i = 4 * (v * WIDTH * scale + u) + 3;
                    if (!(body[i] >= 224) || layer?.[i])
                        throw new Error(`点到透明处或桌具：${f.step} / ${image.index} @ ${scale}× ${u},${v}`);
                    alpha = Math.min(alpha, body[i]);
                }
            }
        }
        renders++;
    }
}

// 量回望前、刹停、举步和重接后的同一材料点，而非仅比较动画索引。
function support(f, image, pose, previous) {
    const {direction, clip, phase} = f.pose.travel;
    if (f.activity !== 'Walking')
        return [];
    return pose.soles.map(([x, y, lift], i) => {
        const loaded = f.contact === 'Both' || f.contact === ['Left', 'Right'][i];
        check((lift === 0) === loaded, `换错支撑脚：${f.step}`);
        if (!loaded)
            return null;
        const age = (phase + (i ? .8 : .3)) % 1;
        const point = clip !== 'Stride' ? 'ball' : age < .18 ? 'heel' : age <= .36 ? 'ball' : 'toe';
        const [u, v] = project(image, pose, [x, y]);
        const world = image.left + u;
        const height = f.feet.y - image.top - v;
        check(height > -.001 && height < (point === 'toe' ? 1 : .05), `鞋底离地：${f.step}`);
        if (previous[i]?.point === point && previous[i].direction === direction) {
            drift = Math.max(drift, Math.abs(previous[i].world - world));
            check(drift < .001, `收步或重新起步滑移：${f.step} / ${drift}`);
            locks++;
        }
        return {point, direction, world};
    });
}

function visible(track, a, b, label) {
    // 1× 的完整合成上确实读得到变动，不能只把新片号发过来。
    const pixels = ({frame}) => raster(1, cr => paintPet(cr, frame, renderer.prepare(frame)));
    const x = pixels(track[a]), y = pixels(track[b]);
    let count = 0;
    const image = renderer.prepare(track[a].frame);
    const p = reactions.poses[image.index - poses.length];
    const [cx, cy] = project(image, p, p.shoulders);
    for (let i = 0; i < x.length; i += 4) {
        // 限在肩以上、头的范围，不能用尾尖或桌面的变化冒充表情。
        if (Math.abs(i / 4 % WIDTH - cx) > 56 || i / (4 * WIDTH) > cy || i / (4 * WIDTH) < cy - 100)
            continue;
        if (x[i + 3] > 180 && y[i + 3] > 180 && Math.max(Math.abs(x[i] - y[i]),
            Math.abs(x[i + 1] - y[i + 1]), Math.abs(x[i + 2] - y[i + 2])) > 40)
            count++;
    }
    check(count > 32, `小图未见反应：${label} / ${count}`);
}

// 同一机位分开量虹膜、唇线和桌沿露出的手指，不能用普通 Review
// 的抬头冒充点头，也不能只换脸、不撤手。坐标均在完整的 432×576 图中。
function atDesk({frame}) {
    const image = renderer.prepare(frame);
    const [x, y] = reactions.poses[image.index - poses.length].crop;
    const rgba = rgbaBytes(image.pixels), front = image.desk.patch.get_data();
    let red = 0, u = 0, v = 0, hand = 0, n = 0;
    for (let j = 205; j < 270; j++) {
        for (let i = 135; i < 265; i++) {
            const k = 4 * ((j - y) * image.width + i - x);
            const w = Math.max(0, rgba[k] - rgba[k + 1] - 100);
            red += w;
            u += w * i;
            v += w * j;
        }
    }
    for (let j = 304; j < 384; j++) {
        for (let i = 151; i < 215; i++) {
            const k = 4 * ((j - y) * image.width + i - x);
            if (rgba[k] > 127 && rgba[k] > rgba[k + 2] + 7 && rgba[k + 3] > 196 &&
                front[4 * ((j - 304) * 208 + i - 96) + 3] < 128) {
                hand += i;
                n++;
            }
        }
    }
    // 扫读时只看闭唇左半边，避开下巴轮廓和鬓发。
    let lip = 0;
    if (frame.pose.reaction.kind === 'Smile') {
        for (let j = 275; j < 279; j++)
            for (let i = 205; i < 214; i++)
                lip += rgba[4 * ((j - y) * image.width + i - x) + 1] < 190;
    }
    check(n > 200, `桌前手指不可见：${frame.step}`);
    return {red, x: red && u / red, y: red && v / red, hand: hand / n, lip};
}

function press({input, before}) {
    if (input?.[0] !== 'Down')
        return;
    const {left, top, boxes} = renderer.prepare(before);
    const dx = input[1] - left, dy = input[2] - top;
    check(boxes.some(([x, y, w, h]) => x <= dx && dx < x + w && y <= dy && dy < y + h),
        `按下位置不在宿主拾取带：${before.step}`);
}

// 在同一段真实输入上分岔，拎走刚才还在抱胸或回望的月月。看的是手下
// 同一姿态随鼠标移走，再收臂、转正；不能先换成站姿或按拖动后的位置换脚。
function pickup(track, at, key) {
    const before = track[at].frame;
    const {x, y} = before.feet;
    const down = ['Down', x, y - 115];
    press({input: down, before});
    const walk = before.pose.reaction.kind === 'LookBack';
    const length = walk ? 22 : 16;
    const ticks = intervals(0, track[0].frame.step - 1, 15);
    for (const {input, frame} of track.slice(0, at + 1)) {
        ticks.push(...intervals(frame.step - 1, frame.step, 1));
        if (input)
            ticks.push([0, ...input]);
    }
    const frames = replay(root, deskArea, [...ticks, [0, ...down], [0, 'Move', x + 22, y - 155],
        ...intervals(before.step, before.step + length, 1)], false).slice(-length - 1);
    const first = renderer.prepare(before);
    const carried = renderer.prepare(frames[0]);
    check(first.pixels === carried.pixels && frames[0].feet.x === x + 22 && frames[0].feet.y === y - 40 &&
        Math.abs(first.x - carried.x) < .001 && Math.abs(first.y - carried.y) < .001,
    `拎走时手脚突变：${key} / ${at}`);
    const route = frames.map((frame, t) => {
        const image = renderer.prepare(frame);
        const i = image.index - poses.length;
        const p = i < 0 ? poses[image.index] : reactions.poses[i];
        const exit = frame.pose.gripExit;
        check(frame.activity === 'Held' && frame.pose.reaction.kind === 'None' &&
            (t === length ? !exit && image.index === clips.Front[0] : exit?.elapsed === t),
        `拎起收势与持握错拍：${key} / ${t}`);
        if (t === 2 && before.pose.reaction.shake)
            check(i === reactions.clips[key + ':Shake'][84], '空洞眼没有在闭眼时撤去');
        if (walk && t >= (key.startsWith('Arrived') ? 7 : 9))
            check(clips[before.pose.travel.direction].TurnIn.includes(image.index), '拎起后转正方向错误');
        attachment(frame, image, p);
        picks(frame, image);
        return image.index;
    });
    check(new Set(route).size > length / 2, `拎起后姿态僵住：${key}`);
}

// 比较装配后的眼区，而不是表情枚举。空瞳、半睁和普通红瞳在这里能明确分开。
function iris(image) {
    const [x, y] = (poses[image.index] ?? reactions.poses[image.index - poses.length]).crop;
    const pixels = rgbaBytes(image.pixels);
    let red = 0, white = 0;
    for (let j = 115; j < 154; j++) {
        for (let i = 160; i < 266; i++) {
            const k = 4 * ((j - y) * image.width + i - x);
            red += Math.max(0, pixels[k] - pixels[k + 1] - 100);
            if (Math.min(pixels[k], pixels[k + 1], pixels[k + 2]) > 236)
                white++;
        }
    }
    return {red, white};
}

// 用同一个模拟时刻的 Up 前后两帧比对，不能用「上一拍」代替最后的手脚相位。
// 先检查下落，再倒序取回手势；半空接住也不冻结眼睑或重播起势。
function release(track, at) {
    const {before, frame, input} = track[at];
    const hand = renderer.prepare(before), free = renderer.prepare(frame);
    const q = before.pose.reaction;
    check(input[0] === 'Up' && before.activity === 'Held' && frame.activity === 'Falling' &&
        frame.step === before.step && track[at + 1].frame.feet.y > frame.feet.y &&
        hand.pixels === free.pixels && hand.x === free.x && hand.y === free.y && hand.angle === free.angle,
    `松手首拍跳变或未立即下落：${frame.step}`);
    const end = track[at + 17].frame;
    check(!end.pose.gripExit && renderer.prepare(end).index === clips.Front[0], '松手后没有回到正面');
    for (let t = 16; t >= 0; t--) {
        const f = track[at + t].frame, exit = f.pose.gripExit;
        const image = renderer.prepare(f), id = image.index - poses.length;
        const p = reactions.poses[id];
        check(exit?.elapsed === t && JSON.stringify(exit.origin) === JSON.stringify(q) &&
            f.pose.reaction.kind === 'None' && f.contact === 'None' && p && !image.face,
        `松手相位或物理支撑错拍：${f.step}`);
        if (t >= 6) {
            check(id === reactions.clips.Release[t - 6] && !image.angle, `收手、眨眼错拍：${f.step}`);
            check(f.pose.dragLook === 'Hollow' && iris(image).red < 30, `收手或半空接住时空瞳闪回：${f.step}`);
        } else {
            const level = Math.round((6 - t) * q.effort);
            check((level ? id === reactions.clips[`Struggle:${level}`][(q.tick >> 1) % 98]
                : reactions.clips.Limp.includes(id)) && Math.abs(image.angle - hand.angle * (1 - t / 6)) < .00001,
            `卸力时重播挣扎或肩角跳变：${f.step}`);
        }
        attachment(f, image, p);
        picks(f, image);
        seen.add(id);
    }
}

// 从同一高度、同一个脱力姿放手。再轻提一次，鼠标留在放手处；
// 区别只能来自之前那一拽已经过去多久。另一路从头到尾只有轻提。
function afterDrag(hold) {
    const x = deskArea.x + deskArea.width / 2, y = deskArea.y + deskArea.height - 166;
    const down = [0, 'Down', x, y];
    const ticks = [down];
    const start = hold ? hold + 45 : 0;
    if (hold)
        ticks.push([0, 'Move', x, y - 200], ...intervals(0, hold, 15), [0, 'Up', x, y - 200],
            ...intervals(hold, start, 1), down);
    const cursor = {x, y: y - 90};
    ticks.push(...intervals(start, start + 18, 1).map(([us], i) => [us, 'Move', x, y - 5 * (i + 1)]),
        [0, 'Up', x, cursor.y], ...intervals(start + 18, start + 126, 1)
            .map(([us]) => [us, null, null, null, {protectedAreas: [], cursor}]));
    const frames = replay(root, deskArea, ticks, false);
    const at = hold ? frames.findIndex(f => f.activity === 'Falling') : 0;
    if (hold)
        check(frames[at - 1].pose.reaction.kind === 'Limp' && frames[at].pose.gripExit.elapsed === 0,
            '没有从脱力放手');
    return frames.slice(at);
}

for (const [hold, look] of [[60, 'Hollow'], [300, 'Sullen'], [780, 'None'], [0, 'None']]) {
    const frames = afterDrag(hold);
    const turn = look === 'Hollow' ? frames.findIndex(f => f.pose.dragLook === 'Sullen') : frames.length;
    const changes = [];
    for (const f of frames.slice(0, turn)) {
        if (changes.at(-1) !== f.activity)
            changes.push(f.activity);
        const image = await renderer.prepareAsync(f);
        check(f.pose.dragLook === look && f.interactions.roughs === (hold ? 1 : 0) &&
            f.pose.reaction.kind === 'None', `轻拿轻放后情绪或动作串拍：${hold} / ${f.step}`);
        // 收臂最后两拍已接近睁眼，不能在回到正面身体前闪一下普通虹膜。
        if (f.pose.gripExit?.elapsed < 15 || (f.pose.blink >= .3 && look !== 'Hollow'))
            continue;
        const {red, white} = iris(image);
        check(look === 'Hollow' ? red < 30 && (white < 30) === (f.pose.blink >= .8)
            : look === 'Sullen' ? red > 1000 && red < 2000 : red > 2500,
        `放手、再抓或注视时眼神不符：${hold} / ${f.step} / ${red}`);
    }
    if (look === 'Hollow') {
        check(turn > 0 && frames[turn - 1].pose.blink >= .8, '空瞳褪去前没有合眼');
        const {red: half} = iris(await renderer.prepareAsync(frames[turn]));
        check(half > 1000 && half < 2000, '空瞳没有过渡到不满');
    }
    check(changes.join() === (hold ? 'Falling,Landing,Idle,' : '') + 'Held,Falling,Landing,Idle' &&
        frames.some(f => f.pose.social.kind === 'Watch'), `抓放或注视未完成：${hold}`);
    print(`drag look: ${hold} ticks held, ${look} through ${changes.join(' → ')}`);
}

// 不满正好在收臂末尾减轻。不能刚把眼睛睁大一拍就直接变成红瞳。
const overlap = afterDrag(200);
const easing = overlap.findIndex(f => f.pose.dragLook === 'Sullen');
const shut = overlap[easing - 1];
check(shut.pose.gripExit?.elapsed >= 13 && shut.pose.blink >= .8 &&
    iris(await renderer.prepareAsync(shut)).white < 30 &&
    iris(await renderer.prepareAsync(overlap[easing])).red > 1000, '收臂覆盖了空瞳消退时的合眼');

const paths = {
    smile: ['Smile', 96], nod: ['Nod', 84],
    fold: ['Fold:1', 206], again: ['Fold:-1', 206, true],
    walk: ['LookBack:1', 138], reverse: ['LookBack:-1', 138, true], arrive: ['Arrived:1', 120, true],
    page: ['Bookmark:44:-1', 124], scan: ['Bookmark:0:-1', 124, true],
    key: ['HandsOff:48', 188], review: ['HandsOff:38', 188, true],
    drag: ['Tug'],
};

for (const [name, [key, length, shake]] of Object.entries(paths)) {
    const track = encounter(root, name);
    const samples = [];
    const posesSeen = new Set();
    let previous = [];
    const drag = name === 'drag', walk = key.startsWith('LookBack') || name === 'arrive';
    const ids = track.map((sample, i) => {
        press(sample);
        const f = sample.frame;
        const image = renderer.prepare(f);
        const {reaction: q, expression} = f.pose;
        const id = image.index - poses.length;
        const p = id < 0 ? poses[image.index] : reactions.poses[id];
        if (walk)
            previous = support(f, image, p, previous);
        check(expression !== 'Surprised' && (id >= 0) === (q.kind !== 'None' || drag && !!f.pose.gripExit),
            `残留反应：${name} / ${i}`);
        if (id < 0 || f.pose.gripExit)
            return image.index;
        samples.push(i);
        posesSeen.add(id);
        check(!image.face && renderer.prepare(f).pixels === image.pixels, `覆盖了表情或重复装配：${name}`);
        if (drag) {
            const frame = Math.floor(q.tick / 2);
            const level = Math.round(6 * q.effort);
            const expected = frame < 12 ? reactions.clips.Tug[frame] :
                level ? reactions.clips[`Struggle:${level}`][frame % 98] : null;
            check(f.activity === 'Held' && !q.shake && Math.abs(image.angle) <= 7 * Math.PI / 180 &&
                (expected === null ? reactions.clips.Limp.includes(id) : id === expected), `手脚或握持朝向错拍：${i}`);
        } else {
            const expected = q.shake ? reactions.clips[`${key}:Shake`][(q.shake - 1) >> 1]
                : reactions.clips[key][walk ? q.tick : q.tick >> 1];
            check(id === expected, `眼睛、手势或左右接错：${name} / ${i}`);
        }
        attachment(f, image, p);
        if (!seen.has(id) || drag) {
            picks(f, image);
            seen.add(id);
        }
        return image.index;
    });
    const a = samples[0], b = samples.at(-1);
    const first = track[a].frame, next = track[b + 1].frame;
    check(a > 0 && b < track.length - 1 && samples.length === b - a + 1, `动作中断：${name}`);
    visible(track, a, a + 40, name);
    for (const at of {fold: [180], again: [308], walk: [127, 184, 260], reverse: [219], arrive: [240]}[name] ?? [])
        pickup(track, at, key);
    if (name === 'smile') {
        const [start, smile, end] = [a, a + 42, b].map(i => atDesk(track[i]));
        check(smile.red > 500 && smile.y < start.y - 3 && Math.abs(start.y - end.y) < 1 &&
            smile.lip >= 4 && !start.lip && !end.lip && Math.abs(smile.hand - start.hand) < 1,
        '微笑时眼睛闭合、嘴角未变化或手离开了书页');
    } else if (name === 'nod') {
        const [chin, dip, done] = [a + 32, a + 50, b].map(i => atDesk(track[i]));
        check(chin.red > 500 && dip.y > chin.y + 3 && done.y > dip.y + 9,
            '工作结束时没有抬下巴、点头再低头');
    } else if (name === 'page') {
        const [page, look, back] = [a, a + 66, b].map(i => atDesk(track[i]));
        check(look.red > 500 && look.y < page.y - 12 && look.x < page.x - 6 &&
            Math.abs(look.hand - page.hand) < 1 && back.y === page.y && back.hand === page.hand,
        '夹页时没有抬眼看向左侧、手指滑移或未回到同一页');
    } else if (name === 'key') {
        const [start, back, screen, end] = [a, a + 80, a + 144, b].map(i => atDesk(track[i]));
        check(start.hand > back.hand + 12 && Math.abs(end.hand - start.hand) < 2 &&
            back.red > 500 && screen.x > back.x + 12 && end.y > screen.y + 10,
        '没有先撤手、回望，或没有看回屏幕再接键');
    } else if (name === 'review' || name === 'scan') {
        const look = q => atDesk(track.find(s => s.frame.pose.reaction.shake === q));
        const [start, blank, end] = [1, 105, 180].map(look);
        check(start.red > 500 && blank.red < 50 && end.red > 500 &&
            Math.abs(blank.hand - start.hand) < 2, '摇头时虹膜未交接或手指滑移');
    }
    if (drag) {
        const phases = samples.map(i => track[i].frame.pose.reaction.kind);
        const changes = phases.filter((v, i) => !i || v !== phases[i - 1]);
        const limp = samples.filter(i => track[i].frame.pose.reaction.kind === 'Limp');
        check(changes.join() === 'Struggle,Limp,Struggle,Limp' && new Set(limp.map(i => ids[i])).size > 8 &&
            next.activity === 'Falling' && next.interactions.roughs === 1 &&
            track.at(-1).frame.grounded, '脱力不随拖动变化、重新猛拽失效或松手未下落');
        release(track, b + 1);
    } else {
        const clocks = samples.map(i => track[i].frame.pose.reaction);
        const ticks = clocks.filter(q => !q.shake).map(q => q.tick);
        const shakes = clocks.filter(q => q.shake).map(q => q.shake);
        check(ticks[0] === 0 && ticks.at(-1) === length - 1 &&
            ticks.every((v, i) => !i || v === ticks[i - 1] || v === ticks[i - 1] + 1) &&
            shakes.length === (shake ? 180 : 0) && shakes.every((v, i) => v === i + 1),
        `警告重播、摇头或接回错拍：${name}`);
        if (name === 'smile' || name === 'nod') {
            check(samples.every((i, j) => track[i].frame.pose.rest.tick === first.pose.rest.tick + j &&
                track[i].frame.pose.expression === (name === 'smile' ? 'Happy' : 'Proud')) &&
                (name === 'smile' ? next.pose.desk.motion === 'Scan' &&
                    track.some(s => s.frame.pose.desk.motion === 'TurnPage') :
                    next.pose.desk.motion === 'Release' && track.some(s => s.frame.activity === 'StandingUp')),
            `正向表情打断了活动：${name}`);
        } else if (first.pose.desk.item !== 'None') {
            const start = first.pose.rest.tick;
            check(samples.every(i => track[i].frame.pose.rest.tick === start) &&
                next.pose.rest.tick === start + 1 && next.pose.desk.tick === first.pose.desk.tick + 1,
            `没有从原页或键位接回：${name}`);
        } else if (walk) {
            check(samples.every(i => track[i].frame.plan.targetX === first.plan.targetX) &&
                next.pose.travel.clip === (name === 'arrive' ? 'TurnIn' : 'Stride'), `路线中断：${name}`);
        }
    }
    for (let i = b; i >= a; i -= 7)
        check(renderer.prepare(track[i].frame).index === ids[i], `倒序采样依赖宿主时钟：${name}`);
    print(`${name}: ${samples.length} ticks, ${posesSeen.size} poses, ${first.step}–${track[b].frame.step}`);
}

// 夹页回望、扶桌摇头中按住再猛拎。第一拍不跳回书和键盘，收手后才接挣扎。
for (const [name, at, key] of [['catch', 157, 'Bookmark:44:-1'], ['catchKey', 247, 'HandsOff:48']]) {
    const caught = encounter(root, name);
    const shots = caught.map(sample => {
        press(sample);
        return renderer.prepare(sample.frame);
    }).slice(at);
    const ids = shots.map(s => s.index - poses.length);
    const typing = name === 'catchKey';
    check(ids[0] >= 0 && shots.slice(0, 5).every(s =>
        s.index === shots[0].index && s.desk.patch === shots[0].desk.patch) &&
        shots.slice(5).every(s => !s.desk && !s.chair && !s.spell) &&
        ids[5] === ids[0] && (!typing || ids[6] === reactions.clips[key + ':Shake'][84]) &&
        ids.slice(typing ? 7 : 6, 10).every(id => reactions.clips[key].includes(id)) &&
        new Set(ids.slice(5, 10)).size >= 4 && ids.slice(10, 35).every(id => id < 0) &&
        ids[35] === reactions.clips.Tug[0] && ids[73] >= 0 &&
        shots.slice(91).every(s => s.index === clips.Front[0]) &&
        caught[at + 74].frame.activity === 'Falling' && caught[at + 80].frame.activity === 'Held' &&
        caught[at + 97].frame.activity === 'Falling' && caught.at(-1).frame.grounded,
    `回望中拎起、半空接住或再次松手错拍：${name}`);
    release(caught, at + 74);
    for (let i = 34; i >= 5; i--)
        check(renderer.prepare(caught[at + i].frame).index === shots[i].index, '退手错拍');
}

// 起势中、全力时取消后同刻重新抓走。位置立刻跟手，新的起势等旧姿收完才开始。
for (const ticks of [14, 26]) {
    const x = deskArea.x + deskArea.width / 2, y = deskArea.y + deskArea.height - 115;
    const down = ['Down', x, y - 200];
    const duration = ticks < 24 ? ticks / 2 : 17;
    const frames = replay(root, deskArea, [
        [0, 'Down', x, y], [0, 'Move', x, y - 200], ...intervals(0, ticks, 15),
        [0, 'Cancel', 0, 0], [0, ...down], [0, 'Move', x + 180, y - 200],
        ...intervals(ticks, ticks + duration, 1),
    ]);
    const [held, drop, caught, ...moving] = frames.slice(-duration - 4);
    press({input: down, before: drop});
    const image = renderer.prepare(held);
    check(held.pose.reaction.tick === ticks && drop.activity === 'Falling' && caught.activity === 'Held' &&
        renderer.prepare(drop).pixels === image.pixels && renderer.prepare(caught).pixels === image.pixels,
    '取消或原处再抓时身体跳变');
    for (const [i, f] of moving.entries()) {
        const shot = renderer.prepare(f);
        const q = f.pose.reaction;
        const id = shot.index - poses.length;
        const expected = i === duration ? reactions.clips.Tug[0] : ticks < 24 ? reactions.clips.Tug[duration - i]
            : i < 6 ? reactions.clips[`Struggle:${6 - i}`][ticks / 2] : reactions.clips.Release[i - 6];
        check(f.activity === 'Held' && f.feet.x === caught.feet.x + 180 && f.interactions.roughs === 2 &&
            q.kind === 'Struggle' && q.tick === 0 &&
            (i === duration ? f.pose.gripExit === null : f.pose.gripExit?.elapsed === i) &&
            id === expected, `第二次拎起覆盖松手或起势重播：${ticks} / ${i}`);
        check(f.pose.dragLook === 'Hollow' && iris(shot).red < 30, `再次猛拎时闪回红瞳：${ticks} / ${i}`);
        attachment(f, shot, reactions.poses[id]);
        picks(f, shot);
        seen.add(id);
    }
}
print(`${seen.size} reaction poses, ${renders} renders, min pick alpha ${alpha}, ${locks} locks, max drift ${drift.toFixed(6)} px`);
