import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

export const BLOCK_SIZE = 8;
const INFO = 'standard::type,standard::size';
const NOFOLLOW = Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS;

function validate(info, path, size) {
    if (info.get_file_type() !== Gio.FileType.REGULAR)
        throw new Error(`需要常规文件：${path}`);
    if (size !== undefined && info.get_size() !== size)
        throw new Error(`动作块长度不符：${path}`);
}

export function regular(path, size) {
    validate(Gio.File.new_for_path(path).query_info(INFO, NOFOLLOW, null), path, size);
    return path;
}

// 编码和解码都对齐原画布，而不是把不同裁幅的左上角当成同一点。
export function aligned(base, [u, v, stride, rows], [x, y, w, h]) {
    const result = new Uint32Array(w * h);
    const left = Math.max(u, x), right = Math.min(u + stride, x + w);
    const top = Math.max(v, y), bottom = Math.min(v + rows, y + h);
    if (u === x && stride === w && top < bottom) {
        result.set(base.subarray((top - v) * w, (bottom - v) * w), (top - y) * w);
    } else if (right > left) {
        for (let j = top; j < bottom; j++) {
            const start = (j - v) * stride + left - u;
            result.set(base.subarray(start, start + right - left), (j - y) * w + left - x);
        }
    }
    return result;
}

// 每 32 像素一个位图字，随后按行存所有非零 RGBA 字。负长度表示与本块
// 中间姿态异或；中间姿态一定独立，跳转或逆放至多解两张，没有跨块依赖。
function decode(data, {crop, start, count}, anchor) {
    const [, , w, h] = crop;
    const words = anchor ? aligned(anchor.body, anchor.crop, crop) : new Uint32Array(w * h);
    const masks = Math.ceil(words.length / 32);
    const end = start + Math.abs(count);
    let value = start + masks;
    for (let i = 0; i < masks; i++) {
        let mask = data[start + i];
        while (mask) {
            const bit = mask & -mask;
            words[i * 32 + 31 - Math.clz32(bit)] ^= data[value++];
            mask ^= bit;
        }
    }
    const tail = words.length % 32;
    if (value !== end || (tail && data[start + masks - 1] >>> tail))
        throw new Error('动作块位图不符');
    return words;
}

// 按清单大小异步填满一块，避免 load_contents_async 对每个小片段反复回主循环。
// GJS 把 peek_buffer 的内容复制为 Uint8Array；立即归还原生缓冲区，无需等 GC。
async function readBlock({path, length}, cancellable) {
    const size = length * 4;
    const file = Gio.File.new_for_path(path);
    const info = await new Promise(resolve => file.query_info_async(INFO, NOFOLLOW,
        GLib.PRIORITY_DEFAULT, cancellable, (_, result) => resolve(result)));
    validate(file.query_info_finish(info), path, size);
    const opened = await new Promise(resolve => file.read_async(
        GLib.PRIORITY_DEFAULT, cancellable, (_, result) => resolve(result)));
    const stream = Gio.BufferedInputStream.new_sized(file.read_finish(opened), size + 1);
    try {
        // 短读要继续到 EOF。多留一字节，发现复核后变长的文件即停。
        while (stream.get_available() <= size) {
            const result = await new Promise(resolve => stream.fill_async(-1,
                GLib.PRIORITY_DEFAULT, cancellable, (_, res) => resolve(res)));
            if (stream.fill_finish(result) === 0)
                break;
        }
        if (stream.get_available() !== size)
            throw new Error(`读取动作块时长度改变：${path}`);
        return stream.peek_buffer();
    } finally {
        // 只跳过已经缓冲的字节，不触发新的同步读。
        stream.skip(stream.get_available(), null);
        stream.set_buffer_size(1);
        const closed = await new Promise(resolve => stream.close_async(
            GLib.PRIORITY_DEFAULT, null, (_, result) => resolve(result)));
        stream.close_finish(closed);
    }
}

export class Blocks {
    constructor(directory, blocks, poses, faces, first = 0) {
        this._records = new Map();
        this._faces = faces;
        this._blocks = [];
        let next = 0;
        for (const [id, entries] of blocks.entries()) {
            if (!Array.isArray(entries) || !entries.length || entries.length > BLOCK_SIZE)
                throw new Error('动作块帧数不符');
            const block = {path: `${directory}/${first + id}.block`, length: 0, id, frames: entries.length};
            this._blocks.push(block);
            for (const [i, [count, ...rect]] of entries.entries()) {
                const pose = poses[next++];
                const {crop, eye} = pose;
                const n = crop[2] * crop[3], min = Math.ceil(n / 32);
                if (!Number.isInteger(count) || Math.abs(count) < min || Math.abs(count) > min + n)
                    throw new Error('动作块索引不符');
                const record = {block, index: next - 1, slot: i, start: block.length, count, crop};
                block.length += Math.abs(count);
                if (eye) {
                    const [x, y, w, h] = rect;
                    if (rect.length !== 4 || !rect.every(Number.isInteger) || x < 0 || y < 0 ||
                        w <= 0 || h <= 0 || x + w > 128 || y + h > 80)
                        throw new Error('眼区裁幅不符');
                    record.rect = [eye[0] - crop[0] + x, eye[1] - crop[1] + y, w, h];
                    block.length += faces * w * h;
                } else if (rect.length) {
                    throw new Error('反应不应附带普通眼片');
                }
                if (i === Math.floor(entries.length / 2)) {
                    if (count < 0)
                        throw new Error('动作块基准不能引用其他姿态');
                    block.anchor = record;
                }
                this._records.set(pose, record);
            }
            regular(block.path, block.length * 4);
        }
        if (next !== poses.length)
            throw new Error('动作块与姿态数量不符');
    }

    _use(block, bytes) {
        if (bytes.length !== block.length * 4)
            throw new Error('读取动作块时长度改变');
        this._data = new Uint32Array(bytes.buffer, bytes.byteOffset, block.length);
        this._block = block;
        this._anchor = null;
    }

    cancel() {
        this._pending?.cancellable.cancel();
        this._pending = null;
        this._last = undefined;
    }

    _request(block) {
        const cancellable = new Gio.Cancellable();
        // 只在实际选中此块时报告失败，取消或被跳过的预读不影响当前姿态。
        const ready = readBlock(block, cancellable).then(bytes => ({bytes}), error => ({error}));
        this._pending = {block, cancellable, ready};
    }

    // 宿主至多有一帧在途。连续播放时沿当前方向多读一个相邻块；
    // 不预测活动或选图，跳转按真实索引等目标块，暂停后不让旧请求换掉底图。
    async load(pose) {
        const {block, index, slot} = this._records.get(pose);
        const step = index - this._last;
        if (block !== this._block) {
            if (this._pending?.block !== block) {
                this.cancel();
                this._request(block);
            }
            const pending = this._pending;
            const {bytes, error} = await pending.ready;
            if (pending !== this._pending)
                return false;
            this._pending = null;
            if (error)
                throw error;
            this._use(block, bytes);
        }
        this._last = index;
        if (!this._pending && step && Math.abs(step) <= 5) {
            const next = this._blocks[block.id + Math.sign(step)];
            if (next && (step > 0 ? slot >= Math.floor(block.frames / 3) : slot < block.frames * 2 / 3))
                this._request(next);
        }
        return true;
    }

    read(pose) {
        const record = this._records.get(pose);
        const {block, count, start, rect} = record;
        // 离线校验、审片可同步逐帧查阅。Shell 在 prepare 前已异步读好本块。
        if (this._block !== block)
            this._use(block, GLib.file_get_contents(regular(block.path, block.length * 4))[1]);
        if (count < 0 || record === block.anchor)
            this._anchor ??= {body: decode(this._data, block.anchor), crop: block.anchor.crop};
        const body = record === block.anchor ? this._anchor.body
            : decode(this._data, record, count < 0 ? this._anchor : null);
        const frame = {pixels: new Uint8Array(body.buffer), rect};
        if (rect) {
            const offset = this._data.byteOffset + (start + Math.abs(count)) * 4;
            const size = rect[2] * rect[3] * 4;
            frame.eyes = new Uint8Array(this._data.buffer, offset, this._faces * size);
        }
        return frame;
    }
}
