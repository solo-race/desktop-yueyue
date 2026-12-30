// gjs -m Desktop/tests/atlas.js 旧版或--raw扩展目录 新扩展目录
// 不看 PNG 文件名或压缩摘要，直接比较两套解码器交给绘制层的每个 RGBA 字节。
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import System from 'system';

const [raw, packed] = ARGV;
const load = (root, name) => import(Gio.File.new_for_path(`${root}/${name}.js`).get_uri());
const manifest = root => JSON.parse(new TextDecoder().decode(
    GLib.file_get_contents(`${root}/sprites/motion.json`)[1]));
const {blocks, ...motion} = manifest(packed);
if (!blocks?.length || JSON.stringify(motion) !== JSON.stringify(manifest(raw)))
    throw new Error('除动作块索引外，两套图集的动作或投影不一致');

const {Atlas: Original, EYES, PLATES} = await load(raw, 'atlas');
const {Atlas} = await load(packed, 'atlas');
const original = new Original(`${raw}/sprites`);
const current = new Atlas(`${packed}/sprites`);
let count = 0;
function compare(a, b, at) {
    const bytes = a instanceof Uint8Array ? GLib.Bytes.new(a) : a;
    if (!bytes.equal(b))
        throw new Error(`像素不一致：${at}`);
    if (++count % 100 === 0)
        System.gc(); // 限制仅用于审片比较的原生缓冲区。
}

compare(original.chair.pixels, current.chair.pixels, '椅子');
for (const name of PLATES)
    compare(original.desk[name], current.desk[name], name);
for (const [a, b, faces] of [[original, current, ['', ...EYES]], [original.reactions, current.reactions, ['']]]) {
    // 倒序进入每块，在尚未显示基准帧时也必须可独立还原。
    for (let i = a.poses.length - 1; i >= 0; i--) {
        if (a.poses[i].patch)
            compare(a.poses[i].patch, b.poses[i].patch, `接触片 ${i}`);
        for (const face of faces)
            compare(a.image(i, face), b.image(i, face), `姿态 ${i} ${face}`);
    }
}

// 从原 RGBA 独立拷贝到真实底图，不走 Surface 的装配逻辑。转头要对准本步，
// 挥手时眼片与袖片部分重叠；连没有瞳孔偏移的平视也要保留原眼区。
const layers = count;
const bytes = pixels => pixels instanceof Uint8Array ? pixels : pixels.get_data();
const front = motion.clips.Front[0];
const firstLocal = motion.reactions.clips.TiltLeft[0];
for (const [name, frames] of Object.entries(motion.reactions.clips)) {
    if (frames[0] < firstLocal)
        continue;
    const wave = name === 'Wave';
    const mark = name.startsWith('Glance:') ? Number(name.split(':')[1]) : front;
    const {crop: [left, top, stride], eye: [ex, ey]} = motion.poses[mark];
    for (const id of frames) {
        const [x, y, w, h] = motion.reactions.poses[id].crop;
        const tile = bytes(original.reaction(id));
        for (const face of wave ? ['', ...EYES] : ['']) {
            const base = bytes(original.image(mark, face));
            const expected = base.slice();
            for (let row = 0; row < h; row++) {
                const start = ((y + row - top) * stride + x - left) * 4;
                expected.set(tile.subarray(row * w * 4, (row + 1) * w * 4), start);
                if (wave && y + row >= ey && y + row < ey + 80) {
                    const eye = start + (ex - x) * 4;
                    expected.set(base.subarray(eye, eye + 128 * 4), eye);
                }
            }
            compare(expected, current.frame(mark, face, id).pixels, `局部 ${name} / ${id} / ${face}`);
        }
    }
}

// 30 Hz 的匀速行程常跨过整块。这里按相邻步相逐张读，让头片每次换块，
// 同块的下一个步相仍须能直接解码，不能跟着头片一起重复读盘。
let shared = 0;
for (const side of [-1, 1]) {
    const {blocks, reactions} = current;
    let previous;
    for (const id of motion.clips[side].Stride) {
        const pose = current.poses[id];
        const portrait = reactions.clips[`Glance:${id}`][4];
        const body = blocks._records.get(pose).block;
        const head = reactions.blocks._records.get(reactions.poses[portrait]).block;
        if (!await current.ready({pose, portrait}) || blocks._block !== body || reactions.blocks._block !== head)
            throw new Error(`异步读取没有同时拿到步态与头片：${id}`);
        current.frame(id, '', portrait);
        if (previous?.body === body && previous.head !== head) {
            if (previous.buffer !== blocks._data)
                throw new Error(`转头时重复加载相邻步态：${id}`);
            shared++;
        }
        previous = {body, head, buffer: blocks._data};
    }
}
if (!shared)
    throw new Error('未覆盖侧头时相邻步态同块复用');
current.blocks.cancel();
current.reactions.blocks.cancel();

const {Blocks} = await load(packed, 'blocks');
const first = blocks[0];
function reject(edit, expected) {
    const entries = first.map(item => [...item]);
    edit(entries);
    try {
        new Blocks(`${packed}/sprites`, [entries], motion.poses.slice(0, first.length), EYES.length);
    } catch (e) {
        if (e.message.includes(expected))
            return;
        throw e;
    }
    throw new Error(`未拒绝错误图集：${expected}`);
}
reject(entries => entries[0][0] = 0, '索引');
reject(entries => entries[0][1] = -1, '眼区');
reject(entries => entries[first.length >> 1][0] *= -1, '基准');
reject(entries => entries[0][0]++, '长度');

// 对一次性的小块模拟短读、暂停，以及异步查询之后才发生的增减。绝不写入被测包。
const dir = Gio.File.new_for_path(`local/output/test-block-${GLib.uuid_string_random()}`);
const file = dir.get_child('0.block');
const put = words => GLib.file_set_contents(file.get_path(), new Uint8Array(new Uint32Array(words).buffer));
const pose = {crop: [0, 0, 1, 1]};
const query = Gio.File.prototype.query_info_finish;
const fill = Gio.BufferedInputStream.prototype.fill_async;
dir.make_directory(null);
try {
    for (const test of ['short', 'cancel', 'shrink', 'grow', 'mask']) {
        put([1, 27]);
        const reader = new Blocks(dir.get_path(), [[[2]]], [pose], EYES.length);
        Gio.File.prototype.query_info_finish = function (result) {
            const info = query.call(this, result);
            if (test === 'shrink')
                put([1]);
            if (test === 'grow')
                put([1, 27, 0]);
            if (test === 'mask')
                put([2, 27]); // 位数相同，但越过最后一个像素。
            return info;
        };
        Gio.BufferedInputStream.prototype.fill_async = function (_, priority, cancellable, callback) {
            if (test === 'cancel')
                reader.cancel();
            return fill.call(this, 4, priority, cancellable, callback);
        };
        try {
            const ok = await reader.load(pose);
            if (test === 'cancel' && !ok)
                continue;
            const pixels = reader.read(pose).pixels;
            if (test === 'short' && ok && pixels[0] === 27)
                continue;
        } catch (e) {
            if (((test === 'shrink' || test === 'grow') && e.message.includes('长度改变')) ||
                (test === 'mask' && e.message.includes('位图')))
                continue;
            throw e;
        }
        throw new Error(`动作块异步读取错误：${test}`);
    }
} finally {
    Gio.File.prototype.query_info_finish = query;
    Gio.BufferedInputStream.prototype.fill_async = fill;
    if (file.query_exists(null))
        file.delete(null);
    dir.delete(null);
}
print(`${layers} RGBA layers identical; ${count - layers} local composites match; ${blocks.length} blocks; ` +
    `${shared} shared travel blocks; indices and asynchronous reads checked`);
