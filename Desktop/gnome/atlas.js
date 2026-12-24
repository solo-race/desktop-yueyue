import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

export const EYES = ['half', 'blink', 'left', 'right'];
export const CYCLE = 72 * 24; // 每个匀速拍分为 24 份，记录累计位移。
const PATCH = 128 * 80 * 4;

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

function checkChair({crop, legs, seat, back, crown}) {
    // 三分之四视角：前排左右、后排左右。四根引线必须接上同侧的横档，
    // 从最左的后脚出发，最后沿靠背两侧汇到更高的冠饰。
    const ordered = p => p[2][0] < p[0][0] && p[0][0] < p[3][0] && p[3][0] < p[1][0];
    if (!inside(crop, [0, 0, 432, 576]) || legs.length !== 4 || seat.length !== 4 || back.length !== 2 ||
        ![...legs, ...seat, ...back, crown].every(p => p.length === 2 && point(p)) ||
        !ordered(legs) || !ordered(seat) || !(back[0][0] < crown[0] && crown[0] < back[1][0]) ||
        legs.some(([x, y], i) => y <= seat[i][1] ||
            seat.some(([u]) => Math.abs(x - u) < Math.abs(x - seat[i][0]))) ||
        back.some(([, y], i) => y <= crown[1] || y >= seat[i + 2][1]))
        throw new Error('椅子裁幅或投影锚点不符');
}

export class Atlas {
    constructor(directory) {
        const [, bytes] = GLib.file_get_contents(regular(`${directory}/motion.json`));
        const {clips, poses, chair} = JSON.parse(new TextDecoder().decode(bytes));
        if (!Array.isArray(poses) || poses.length !== checkClips(clips))
            throw new Error('动作姿态数不符');
        let offset = 0;
        for (const [i, pose] of poses.entries()) {
            const {crop, eye, boxes, tail, shoulders, soles, tip} = pose;
            if (!inside(crop, [0, 0, 432, 576]) || !inside([...eye, 128, 80], crop) ||
                tail.length !== 2 || !point(tail) || shoulders.length !== 2 || !point(shoulders) ||
                (i >= clips.Summon[1] && (tip.length !== 2 || !point(tip))) ||
                !boxes.length || !boxes.some(([x, y, w]) => y === 280 && x <= 216 && x + w > 216) ||
                boxes.some(box => !inside(box, crop)) ||
                soles.length !== (i < clips.Align[1] ? 2 : 0) ||
                soles.some(p => p.length !== 3 || !point(p) || !Number.isFinite(p[2]) || p[2] < 0))
                throw new Error(`动作裁幅或附着点不符：${i}`);
            pose.offset = offset;
            offset += crop[2] * crop[3] * 4 + EYES.length * PATCH;
        }
        checkChair(chair);
        const chairSize = chair.crop[2] * chair.crop[3] * 4;
        this._bytes = GLib.MappedFile.new(regular(`${directory}/pixels.rgba`), false).get_bytes();
        if (this._bytes.get_size() !== offset + chairSize)
            throw new Error('动作像素文件长度不符');
        this.chair = {...chair, pixels: GLib.Bytes.new_from_bytes(this._bytes, offset, chairSize)};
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
