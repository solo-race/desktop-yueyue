import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

export const EYES = ['half', 'blink', 'left', 'right'];
export const CYCLE = 72 * 24; // 每个匀速拍分为 24 份，记录累计位移。
export const PLATES = ['Desk', 'Book', 'Computer'];
export const DESK_CROP = [30, 237, 474, 339]; // 扩幅前的原图坐标，共用一圈透明边。
const PATCH = 128 * 80 * 4;
const CONTACT = 208 * 80 * 4;

function regular(path) {
    const info = Gio.File.new_for_path(path).query_info('standard::type',
        Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS, null);
    if (info.get_file_type() !== Gio.FileType.REGULAR)
        throw new Error(`需要常规文件：${path}`);
    return path;
}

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

function point([x, y]) {
    return Number.isFinite(x) && Number.isFinite(y) && x >= 0 && x < 432 && y >= 0 && y < 576;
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
    // 前后排脚和横档须一一对齐。600 mm 的退让向量在同一斜侧机位投影，
    // 不得把扩幅偏置或宿主缩放带进任一锚点。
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

export class Atlas {
    constructor(directory) {
        const [, bytes] = GLib.file_get_contents(regular(`${directory}/motion.json`));
        const {clips, poses, chair, desk} = JSON.parse(new TextDecoder().decode(bytes));
        if (!Array.isArray(poses) || poses.length !== checkClips(clips))
            throw new Error('动作姿态数不符');
        // Reach 第 36 拍桌子归位，此后手部和物品互有遮挡；伸腰前桌子已退让。
        const contacts = new Set([...clips.BookReach.slice(18), ...clips.ComputerReach.slice(18),
            ...clips.TurnPage, ...clips.Type, ...clips.Review]);
        const firstDesk = clips.BookReach[1];
        let offset = 0;
        for (const [i, pose] of poses.entries()) {
            const {crop, eye, boxes, tail, shoulders, soles, tip} = pose;
            // 坐稳后腰心偏向椅背。翻页探身时脚下中线可能已在衣身外。
            const waist = i >= firstDesk && i < clips.Stretch[1] ? 192 : 216;
            if (!inside(crop, [0, 0, 432, 576]) || !inside([...eye, 128, 80], crop) ||
                tail.length !== 2 || !point(tail) || shoulders.length !== 2 || !point(shoulders) ||
                (i >= clips.Summon[1] && i < firstDesk ? tip?.length !== 2 || !point(tip) : tip !== undefined) ||
                pose.patch !== undefined || pose.contact !== (i >= firstDesk ? contacts.has(i) : undefined) ||
                !boxes.length || !boxes.some(([x, y, w]) => y === 280 && x <= waist && x + w > waist) ||
                boxes.some(box => !inside(box, crop)) ||
                soles.length !== (i < clips.Align[1] ? 2 : 0) ||
                soles.some(p => p.length !== 3 || !point(p) || !Number.isFinite(p[2]) || p[2] < 0))
                throw new Error(`动作裁幅或附着点不符：${i}`);
            pose.offset = offset;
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
    }

    // 只读映射。平视直接切片；换眼神时仅复制这一帧，不修改共享底图。
    image(index, face) {
        if (index !== this._lastIndex || face !== this._lastFace) {
            const {offset, crop: [x, y, w, h], eye: [ex, ey]} = this.poses[index];
            const size = w * h * 4;
            let pixels = GLib.Bytes.new_from_bytes(this._bytes, offset, size);
            if (face) {
                const pos = offset + size + EYES.indexOf(face) * PATCH;
                const patch = GLib.Bytes.new_from_bytes(this._bytes, pos, PATCH).get_data();
                // get_data() 给出可写副本。直接把 Uint8Array 交给 GI 的 GBytes
                // 入参，避免每换一张图再分配一整帧等待 GC 的原生缓冲区。
                pixels = pixels.get_data();
                for (let row = 0; row < 80; row++)
                    pixels.set(patch.subarray(row * 512, (row + 1) * 512),
                        ((ey - y + row) * w + ex - x) * 4);
            }
            this._lastIndex = index;
            this._lastFace = face;
            this._image = pixels;
        }
        return this._image;
    }
}
