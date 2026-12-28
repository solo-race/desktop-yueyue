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
print(`${count} RGBA layers identical; ${blocks.length} blocks; indices and asynchronous reads checked`);
