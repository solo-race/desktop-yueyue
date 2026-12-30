import GLib from 'gi://GLib';
import {Blocks, regular} from './blocks.js';

export const EYES = ['half', 'blink', 'left', 'right'];
export const CYCLE = 72 * 24; // 每个匀速拍分为 24 份，记录累计位移。
export const PLATES = ['Desk', 'Book', 'Computer'];
export const DESK_CROP = [30, 237, 474, 339]; // 扩幅前的原图坐标，共用一圈透明边。
const PATCH = 128 * 80 * 4;
const CONTACT = 208 * 80 * 4;

function checkClips(clips) {
    // 校验每个索引，包括共用的接缝和原片末尾的停留帧。
    let next = 0;
    const run = n => Array.from({length: n}, () => next++);
    const check = (actual, expected) => {
        if (!Array.isArray(actual) || actual.length !== expected.length ||
            expected.some((id, i) => id !== actual[i]))
            throw new Error('动作帧序列或连接点不符');
    };
    check(clips.Front, run(1));
    const ticks = Array.from({length: 72}, (_, i) => i * 24);
    for (let i = 1; i < 12; i++)
        ticks.push(i * i, CYCLE / 2 - i * i, CYCLE - i * i);
    ticks.sort((a, b) => a - b);
    check(clips.StrideTicks, ticks);
    for (const sign of [-1, 1]) {
        const track = clips[sign];
        check(track.TurnOut, [0, ...run(40)]);
        const side = next - 1;
        check(track.Lift, [side, ...run(11), next]);
        const stride = run(ticks.length);
        check(track.Stride, stride);
        check(track.PlantLeft, [stride[0], ...run(17), side]);
        check(track.PlantRight, [stride[ticks.indexOf(CYCLE / 2)], ...run(17), side]);
        check(track.TurnIn, [side, ...run(39), 0]);
    }
    // 原片第 7–79 帧沿用原索引；前六帧从放松的站姿逐渐伸向裙侧。
    const align = run(11);
    const sweep = run(73);
    const lead = run(6);
    check(clips.Align, [0, ...align, lead[0]]);
    check(clips.Sit, [...lead, ...sweep, ...Array(11).fill(sweep.at(-1))]);
    // 触碰停两帧，再从相同的临界姿势收手。抬手前和等椅子时共用放松站姿。
    const reach = run(19);
    check(clips.Summon, [lead[0], ...reach, reach[18], reach[17], ...run(10), lead[0]]);
    // 桌前片只存新姿态；落座、抬眼、伸腰均复用相邻片的实帧。
    const book = run(29);
    const computer = run(29);
    const page = run(60);
    const type = run(48);
    check(clips.BookReach, [sweep.at(-1), ...book, page[0]]);
    check(clips.ComputerReach, [sweep.at(-1), ...computer, type[0]]);
    check(clips.TurnPage, page);
    check(clips.Type, type);
    check(clips.Review, [type[0], ...run(41), type[0]]);
    check(clips.Stretch, [lead[0], ...run(89), lead[0]]);
    return next;
}

function inside(rect, [left, top, width, height]) {
    const [x, y, w, h] = rect;
    return rect.length === 4 && rect.every(Number.isInteger) && w > 0 && h > 0 &&
        left <= x && top <= y && x + w <= left + width && y + h <= top + height;
}

function eyeRect(crop, dx, dy) {
    const rect = [179 + dx, 120 + dy, 74, 23];
    if (!inside(rect, crop))
        throw new Error('正面眼区超出动作裁幅');
    return [rect[0] - crop[0], rect[1] - crop[1], rect[2], rect[3]];
}

export function union([x, y, w, h], [u, v, width, height]) {
    const l = Math.min(x, u), t = Math.min(y, v);
    return [l, t, Math.max(x + w, u + width) - l, Math.max(y + h, v + height) - t];
}

function point([x, y]) {
    return Number.isFinite(x) && Number.isFinite(y) && x >= 0 && x < 432 && y >= 0 && y < 576;
}

function bodyFits({crop, boxes, tail, shoulders, soles, patch}, waist, walking) {
    return inside(crop, [0, 0, 432, 576]) && patch === undefined &&
        tail.length === 2 && point(tail) && shoulders.length === 2 && point(shoulders) &&
        boxes.some(([x, y, w]) => y === 280 && x <= waist && x + w > waist) &&
        boxes.every(box => inside(box, crop)) && soles.length === (walking ? 2 : 0) &&
        soles.every(p => p.length === 3 && point(p) && Number.isFinite(p[2]) && p[2] >= 0);
}

function ordered(p) {
    return p[2][0] < p[0][0] && p[0][0] < p[3][0] && p[3][0] < p[1][0];
}

function checkChair({crop, legs, seat, back, crown}) {
    // 三分之四视角：前排左右、后排左右。四根引线必须接上同侧的横档，
    // 从最左的后脚出发，最后沿靠背两侧汇到更高的冠饰。
    if (!inside(crop, [0, 0, 432, 576]) || legs.length !== 4 || seat.length !== 4 || back.length !== 2 ||
        ![...legs, ...seat, ...back, crown].every(p => p.length === 2 && point(p)) ||
        !ordered(legs) || !ordered(seat) || !(back[0][0] < crown[0] && crown[0] < back[1][0]) ||
        legs.some(([x, y], i) => y <= seat[i][1] ||
            seat.some(([u]) => Math.abs(x - u) < Math.abs(x - seat[i][0]))) ||
        back.some(([, y], i) => y <= crown[1] || y >= seat[i + 2][1]))
        throw new Error('椅子裁幅或投影锚点不符');
}

function checkDesk({crop, slide, legs, rail, top, book, computer}) {
    const [left, upper, w, h] = DESK_CROP;
    const onPlate = p => p.length === 2 && p.every(Number.isFinite) &&
        p[0] > left && p[0] < left + w && p[1] > upper && p[1] < upper + h;
    // 仍校验原片的 600 mm 投影，运行时不用它移动桌子。
    // 前后排脚和横档须一一对齐，不得把扩幅偏置或宿主缩放带进锚点。
    if (crop.length !== 4 || DESK_CROP.some((v, i) => crop[i] !== v) ||
        slide.length !== 2 || !slide.every(Number.isFinite) ||
        Math.abs(slide[0] - 81.509) > .01 || Math.abs(slide[1] - 9.848) > .01 ||
        legs.length !== 4 || rail.length !== 4 ||
        ![...legs, ...rail, top, book, computer].every(onPlate) || !ordered(legs) || !ordered(rail) ||
        legs.some(([x, y], i) => y <= rail[i][1] || rail[i][1] <= top[1] || Math.abs(rail[i][0] - x) > 13) ||
        !(rail[0][0] < book[0] && book[0] < top[0] && top[0] < computer[0] && computer[0] < rail[3][0] &&
          computer[1] < book[1] && book[1] < top[1]))
        throw new Error('桌具裁幅或投影锚点不符');
}

// 名称、局部帧数、替换范围和承接它的普通姿态。进出步的共用端点只补一次，
// 不能把匀速的 72 拍当作全部步相，也不能让另一侧的发梢盖到这边的肩膀上。
export function* localTracks(clips) {
    const front = clips.Front[0];
    for (const name of ['TiltLeft', 'TiltRight', 'RaiseChin', 'Bow', 'SoftSmile'])
        yield [name, name === 'SoftSmile' ? 10 : 8, [112, 0, 208, 240], front];
    yield ['Wave', 48, [128, 120, 256, 240], front];
    for (const side of [-1, 1]) {
        const {Lift, Stride, PlantLeft, PlantRight} = clips[side];
        for (const id of new Set([...Lift, ...Stride, ...PlantLeft, ...PlantRight]))
            yield [`Glance:${id}`, 5, [112, 0, 208, 260], id];
    }
}

// Blender 按第一次出现的顺序编号，停顿和共用的接缝可回指，不能跳号。
// 只有真实步幅带相位，只有手掌扶桌时替换同拍的普通接触片。
function checkReactions({clips, poses}, atlas) {
    let next = 0, count = 0;
    function track(name, length) {
        const frames = clips[name];
        if (!Array.isArray(frames) || frames.length !== length)
            throw new Error(`反应动作长度不符：${name}`);
        count++;
        const contact = name.startsWith('HandsOff:');
        const seated = contact || name.startsWith('Bookmark:') || name === 'Smile' || name === 'Nod';
        const brake = name.startsWith('LookBack:');
        const walking = brake || name.startsWith('Arrived:');
        for (const [tick, id] of frames.entries()) {
            const p = poses[id];
            const stride = brake && !name.endsWith(':Shake') && (tick < 12 || tick >= 120);
            if (!Number.isInteger(id) || id < 0 || id > next || !p || p.eye !== undefined ||
                p.contact !== contact || !bodyFits(p, seated ? 192 : 216, walking) ||
                (stride ? !Number.isFinite(p.phase) || p.phase < 0 || p.phase >= 1 : p.phase !== null))
                throw new Error(`反应动作相位或附着点不符：${name}/${tick}`);
            if (id === next)
                next++;
        }
        return frames;
    }
    function warning(name, length, hold, sharedShake) {
        const ordinary = track(name, length);
        if (name.startsWith('Bookmark:') && ordinary.at(-1) !== ordinary[0])
            throw new Error(`翻页恢复接缝不符：${name}`);
        const shake = track(`${name}:Shake`, 90);
        if (shake[0] !== ordinary[hold] || sharedShake?.some((id, i) => id !== shake[i]))
            throw new Error(`摇头接缝不符：${name}`);
        return shake;
    }
    const sides = [-1, 1];
    for (const s of sides)
        warning(`Fold:${s}`, 103, 50);
    for (const s of sides)
        warning(`LookBack:${s}`, 138, 58);
    for (const s of sides)
        warning(`Arrived:${s}`, 120, 58);
    track('Smile', 48);
    // 同一停页的左右回望、不同按键撤手后各自共用整段摇头，不能串到另一页。
    for (const page of [0, 24, 44, 64, 84, 104]) {
        let pageShake;
        for (const s of sides)
            pageShake = warning(`Bookmark:${page}:${s}`, 62, 33, pageShake);
    }
    track('Nod', 42);
    let deskShake;
    for (const key of [0, 24, 48, 72, 38])
        deskShake = warning(`HandsOff:${key}`, 94, 40, deskShake);
    const tug = track('Tug', 12);
    for (let level = 1; level <= 6; level++)
        track(`Struggle:${level}`, 98);
    const limp = track('Limp', 45);
    const release = track('Release', 12);
    if (release[0] !== limp[22] || release.at(-1) !== tug[0])
        throw new Error('松手与脱力或站姿接缝不符');
    // 末尾的局部片不是可独立播放的全身反应。只有挥手保留底图的眼片。
    for (const [name, length, crop, mark] of localTracks(atlas.clips)) {
        const ids = clips[name];
        const body = atlas.poses[mark];
        if (!Array.isArray(ids) || ids.length !== length || !inside(crop, body.crop) ||
            (name !== 'Wave' && !inside([...body.eye, 128, 80], crop)))
            throw new Error(`局部动作长度或底图不符：${name}`);
        count++;
        for (const id of ids) {
            const p = poses[id];
            if (id !== next++ || !p || p.eye !== undefined || p.contact !== undefined ||
                p.crop.length !== 4 || crop.some((n, i) => p.crop[i] !== n) ||
                !p.boxes.length || !p.boxes.every(box => inside(box, p.crop)))
                throw new Error(`局部动作裁幅或拾取带不符：${name}/${id}`);
        }
    }
    if (Object.keys(clips).length !== count || !Array.isArray(poses) || poses.length !== next)
        throw new Error('反应片段或姿态数不符');
}

class Reactions {
    constructor(directory, data, compact, atlas) {
        checkReactions(data, atlas);
        this.clips = data.clips;
        this.poses = data.poses;
        let offset = 0;
        for (const p of this.poses) {
            p.offset = offset;
            p.size = compact ? 0 : p.crop[2] * p.crop[3] * 4;
            offset += p.size + (p.contact ? CONTACT : 0);
        }
        this._bytes = GLib.MappedFile.new(regular(`${directory}/reactions.rgba`), false).get_bytes();
        if (this._bytes.get_size() !== offset)
            throw new Error('反应像素文件长度不符');
        for (const p of this.poses) {
            if (p.contact)
                p.patch = GLib.Bytes.new_from_bytes(this._bytes, p.offset + p.size, CONTACT);
        }
    }

    image(index) {
        if (index !== this._lastIndex) {
            const {offset, size} = this.poses[index];
            this._image = this.blocks ? this.blocks.read(this.poses[index]).pixels
                : GLib.Bytes.new_from_bytes(this._bytes, offset, size);
            this._lastIndex = index;
        }
        return this._image;
    }
}

export class Atlas {
    constructor(directory) {
        const [, bytes] = GLib.file_get_contents(regular(`${directory}/motion.json`));
        const {clips, poses, chair, desk, reactions, blocks} = JSON.parse(new TextDecoder().decode(bytes));
        if (blocks !== undefined && !Array.isArray(blocks))
            throw new Error('动作块目录不符');
        if (!Array.isArray(poses) || poses.length !== checkClips(clips))
            throw new Error('动作姿态数不符');
        // Reach 第 36 拍起手部和物品互有遮挡；伸腰时已没有桌面。
        const contacts = new Set([...clips.BookReach.slice(18), ...clips.ComputerReach.slice(18),
            ...clips.TurnPage, ...clips.Type, ...clips.Review]);
        const firstDesk = clips.BookReach[1];
        let offset = 0;
        for (const [i, pose] of poses.entries()) {
            const {crop, eye, tip} = pose;
            // 坐稳后腰心偏向椅背。翻页探身时脚下中线可能已在衣身外。
            const waist = i >= firstDesk && i < clips.Stretch[1] ? 192 : 216;
            if (!bodyFits(pose, waist, i < clips.Align[1]) || !inside([...eye, 128, 80], crop) ||
                (i >= clips.Summon[1] && i < firstDesk ? tip?.length !== 2 || !point(tip) : tip !== undefined) ||
                pose.contact !== (i >= firstDesk ? contacts.has(i) : undefined))
                throw new Error(`动作裁幅或附着点不符：${i}`);
            pose.offset = offset;
            if (!blocks)
                offset += crop[2] * crop[3] * 4 + EYES.length * PATCH;
        }
        checkChair(chair);
        checkDesk(desk);
        const chairSize = chair.crop[2] * chair.crop[3] * 4;
        const plateSize = desk.crop[2] * desk.crop[3] * 4;
        this._bytes = GLib.MappedFile.new(regular(`${directory}/pixels.rgba`), false).get_bytes();
        if (this._bytes.get_size() !== offset + chairSize + PLATES.length * plateSize + contacts.size * CONTACT)
            throw new Error('动作像素文件长度不符');
        const take = length => {
            const pixels = GLib.Bytes.new_from_bytes(this._bytes, offset, length);
            offset += length;
            return pixels;
        };
        this.chair = {...chair, pixels: take(chairSize)};
        for (const name of PLATES)
            desk[name] = take(plateSize);
        for (const pose of poses) {
            if (pose.contact)
                pose.patch = take(CONTACT);
        }
        this.desk = desk;
        this.clips = clips;
        this.poses = poses;
        this.reactions = new Reactions(directory, reactions, !!blocks, this);
        this._strips = new Map();
        if (blocks) {
            // 两个图集各自分块。侧头时别让头片挤掉刚解过的步态块和下一步预读。
            let n = 0;
            const split = blocks.findIndex(entries => (n += entries.length) >= poses.length) + 1;
            if (n !== poses.length)
                throw new Error('身体与反应的分块边界不符');
            this.blocks = new Blocks(directory, blocks.slice(0, split), poses, EYES.length);
            this.reactions.blocks = new Blocks(directory, blocks.slice(split), reactions.poses, EYES.length, split);
        }
    }

    // 一拍仍只交付一张图。冷跳转同时读本步的身体和头片，缺任一块都不换图。
    async ready({pose, reacting, portrait, strip}) {
        // 反应图集只驻留一块。先留出眼神的小裁片，再读当拍的身体，
        // 这样从任意一拍开始都不会在装配时同步读盘。
        if (strip && !this._strips.has(strip.source)) {
            if (!await this.reactions.blocks.load(this.reactions.poses[strip.source]))
                return false;
            this._eyeStrip(strip);
        }
        if (reacting)
            return this.reactions.blocks.load(pose);
        const base = this.blocks.load(pose);
        if (portrait === null)
            return base;
        const [body, patch] = await Promise.all([base, this.reactions.blocks.load(this.reactions.poses[portrait])]);
        return body && patch;
    }

    _eyeStrip({source, shift}) {
        if (!this._strips.has(source)) {
            const {crop} = this.reactions.poses[source];
            const tile = new Surface(this.reactions.image(source), crop[2], eyeRect(crop, shift, 0));
            this._strips.set(source, tile.region);
        }
        return this._strips.get(source);
    }

    dragFrame({id, reacting, pose, strip}) {
        const patch = this._eyeStrip(strip);
        const base = reacting ? this.reaction(id) : this.frame(id, '').base;
        if (this._drag?.base !== base || this._drag.patch !== patch)
            this._drag = new Surface(base, pose.crop[2], eyeRect(pose.crop, strip.dx, strip.dy), patch);
        return this._drag;
    }

    frame(index, face, portrait = null) {
        const pose = this.poses[index];
        const {offset, crop: [x, y, w, h], eye: [ex, ey]} = pose;
        const size = w * h * 4;
        if (index !== this._lastIndex) {
            this._body = this.blocks ? this.blocks.read(pose) : {
                pixels: GLib.Bytes.new_from_bytes(this._bytes, offset, size),
                rect: [ex - x, ey - y, 128, 80],
            };
            this._lastIndex = index;
            this._lastFace = null;
        }
        if (face !== this._lastFace || portrait !== this._lastPortrait) {
            const {pixels, eyes, rect} = this._body;
            let patch;
            if (face) {
                const n = EYES.indexOf(face);
                const len = rect[2] * rect[3] * 4;
                patch = eyes ? eyes.subarray(n * len, (n + 1) * len)
                    : GLib.Bytes.new_from_bytes(this._bytes, offset + size + n * PATCH, PATCH).get_data();
            }
            if (portrait === null) {
                this._frame = new Surface(pixels, w, rect, patch);
            } else {
                const [u, v, width, height] = this.reactions.poses[portrait].crop;
                const slot = [u - x, v - y, width, height];
                const tile = this.reactions.image(portrait);
                const local = this.blocks ? tile : tile.get_data();
                if (this.reactions.clips.Wave.includes(portrait)) {
                    // 掌心与眼区同高但不挡眼。保留原正面整块眼区，再换眼神；
                    // 压缩版眼片只存差异，并不包含与手臂裁幅重叠的全部像素。
                    const eye = [ex - x, ey - y, 128, 80];
                    const area = union(slot, eye);
                    const data = new Surface(pixels, w, area).region;
                    stamp(data, area, slot, local);
                    stamp(data, area, eye, new Surface(pixels, w, eye).region);
                    if (patch)
                        stamp(data, area, rect, patch);
                    this._frame = new Surface(pixels, w, area, data);
                } else {
                    this._frame = new Surface(pixels, w, slot, local);
                }
            }
            this._lastFace = face;
            this._lastPortrait = portrait;
        }
        return this._frame;
    }

    image(index, face) {
        return this.frame(index, face).pixels;
    }

    reaction(index) {
        // 进入自带表情的反应时放掉上次装配的身体。
        this._body = this._frame = this._lastIndex = undefined;
        return this.reactions.image(index);
    }
}

function stamp(target, [left, top, stride], [x, y, w, h], patch) {
    for (let row = 0; row < h; row++)
        target.set(patch.subarray(row * w * 4, (row + 1) * w * 4),
            ((y - top + row) * stride + x - left) * 4);
}

// 底图始终只读。换姿态整张上传或离屏取样才装配全图。
export class Surface {
    constructor(base, stride, rect, patch) {
        this.base = base;
        this.stride = stride;
        this.rect = rect;
        this.patch = patch;
    }

    // 跳帧时可能从挥手直达歪头。新旧局部不一定嵌套，要连旧发梢和袖口一起还原。
    update(previous) {
        if (this.base !== previous?.base)
            return null;
        return inside(previous.rect, this.rect) ? this
            : new Surface(this.pixels, this.stride, union(previous.rect, this.rect));
    }

    // 换回平视时也必须写回整个并集，不能只清除上一张的不透明像素。
    get region() {
        if (this.patch)
            return this.patch;
        const [x, y, w, h] = this.rect;
        const src = this.base instanceof Uint8Array ? this.base : this.base.get_data();
        const patch = new Uint8Array(w * h * 4);
        for (let row = 0; row < h; row++) {
            const i = ((y + row) * this.stride + x) * 4;
            patch.set(src.subarray(i, i + w * 4), row * w * 4);
        }
        return patch;
    }

    get pixels() {
        if (!this.patch)
            return this.base;
        if (!this._pixels) {
            const pixels = this.base instanceof Uint8Array ? this.base.slice() : this.base.get_data();
            stamp(pixels, [0, 0, this.stride], this.rect, this.patch);
            this._pixels = pixels;
        }
        return this._pixels;
    }
}
