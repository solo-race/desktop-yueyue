// gjs -m Desktop/tests/layers.js 九组目录 试验父目录 [slots|control]
// 双外观常驻小样。只读固定的 4D 试拍，不随扩展发布，也不是换装入口。
import Cairo from 'cairo';
import Gdk from 'gi://Gdk?version=4.0';
import GdkPixbuf from 'gi://GdkPixbuf';
import GLib from 'gi://GLib';
import System from 'system';

const [source, samples, mode] = ARGV;
const read = path => JSON.parse(new TextDecoder().decode(GLib.file_get_contents(path)[1]));
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const original = read(`${source}/read/motion.json`);
const pages = read(`${source}/desk/motion.json`).clips.TurnPage;
const timeline = read(`${samples}/${mode ?? 'slots'}/timeline.json`);
const {frames, poses} = timeline;
const [left, top, width, height] = [22, 100, 316, 464]; // 两套表演的共同裁幅，保留透明边
if (timeline.rig !== original.rig || frames.length !== 88 || Object.keys(poses).length !== 56)
    throw new Error('分层小样来源或数量不符');
const addresses = new Set();
for (const page of [44, 84]) {
    for (const side of [-1, 1]) {
        const key = `Bookmark:${page}:${side}`;
        for (const tick of [0, 1, 2, 3, 4, 5, 14, 15, 16, 34, 35, 43, 44, 45, 61])
            addresses.add(`${key}/${tick}`);
        for (const tick of [9, 50, 51, 52, 60, 61, 62])
            addresses.add(`${key}:Shake/${tick}`);
    }
}
for (const [key, tick, id] of frames) {
    const p = poses[id], d = poses[p.donor];
    if (!addresses.delete(`${key}/${tick}`) || original.clips[key][tick] !== id || p.page !== Number(key.split(':')[1]) ||
        !same(p.shoulders, original.poses[id].shoulders) || p.page !== d.page ||
        !same(p.head, d.head) || !same(p.wrists, d.wrists) || !same(p.slot, d.slot))
        throw new Error(`动作、朝向或接触不符：${key} / ${tick}`);
}

function png(path, w, h) {
    const p = GdkPixbuf.Pixbuf.new_from_file(`${path}.png`);
    if (p.width !== w || p.height !== h || p.n_channels !== 4 || p.rowstride !== w * 4)
        throw new Error(`RGBA 尺寸不符：${path}`);
    if (w === 432) {
        const data = p.get_pixels();
        for (let i = 0; i < w * h; i++) {
            const x = i % w, y = Math.floor(i / w);
            if (data[i * 4 + 3] && (x <= left || x >= left + width - 1 || y <= top || y >= top + height - 1))
                throw new Error(`裁幅未保留透明边：${path}`);
        }
    }
    return p;
}

function build(kind) {
    if (!['slots', 'control'].includes(kind))
        throw new Error('需要 slots 或 control');
    const root = `${samples}/${kind}`;
    const bodies = {}, angles = {}, book = {}, residual = {};
    let bytes = 0;
    function part(p, x, y, w, h, u = x, v = y) {
        if (p.width === 432 && (x < left || y < top || x + w > left + width || y + h > top + height))
            throw new Error('分区超出裁幅');
        const region = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, true, 8, w, h);
        p.copy_area(u, v, w, h, region, 0, 0);
        const data = region.get_pixels();
        bytes += data.length;
        const rows = w === width ? [data] : Array.from({length: h}, (_, j) =>
            data.subarray(j * w * 4, (j + 1) * w * 4));
        return {rows, offset: ((y - top) * width + x - left) * 4};
    }
    for (const page of [44, 84]) {
        book[page] = [`${source}/desk/${pages[page / 2]}-contact`, `${root}/book-${page}`]
            .map(path => png(path, 208, 80).get_pixels());
        bytes += 2 * 208 * 80 * 4;
    }
    for (const [id, p] of Object.entries(poses)) {
        const a = png(`${source}/read/${id}`, 432, 576);
        if (kind === 'control') {
            bodies[id] = [a, png(`${root}/${id}`, 432, 576)]
                .map(im => [part(im, left, top, width, height)]);
            continue;
        }
        const [x, y, w, h] = p.slot;
        // 肩槽随胸骨；同朝向、同页且指腕和发束通过几何复核才共用其余各区。
        if (!angles[p.donor]) {
            const base = Number(id) === p.donor ? a : png(`${source}/read/${p.donor}`, 432, 576);
            const common = [
                part(base, left, top, width, y - top),
                part(base, left, y, x - left, h), part(base, x + w, y, left + width - x - w, h),
                part(base, left, y + h, width, top + height - y - h),
            ];
            const arm = part(png(`${root}/${p.donor}`, 266, 200), x, y, w, h, x - 68, y - 232);
            angles[p.donor] = [[...common, part(base, x, y, w, h)], [...common, arm]];
        }
        bodies[id] = angles[p.donor];
        if (Number(id) === p.donor)
            continue;
        // 眼嘴按当前头骨投影，先保留原片的色差，再试第二种外观，不借用其全身对照。
        const [l, t, r] = p.eyes;
        const fx = l - 16, fy = t - 18, fw = r - l + 32;
        if (p.mouth[0] < fx || p.mouth[2] > fx + fw || p.mouth[3] > y)
            throw new Error(`表情越过肩槽：${id}`);
        const face = part(a, fx, fy, fw, y - fy);
        bodies[id] = bodies[id].map(parts => [...parts, face]);
        const predicted = new Uint8Array(width * height * 4);
        draw(predicted, id, 0);
        const exact = a.get_pixels(), edits = [];
        for (let i = 0; i < predicted.length; i++) {
            const j = i + (top * 432 + left + Math.floor(i / (width * 4)) * (432 - width)) * 4;
            if (predicted[i] !== exact[j]) {
                if (i % 4 === 3 || Math.abs(predicted[i] - exact[j]) * exact[j | 3] > 4 * 255)
                    throw new Error(`表情区外变化超出舍入及降噪误差：${id}`);
                edits.push(i * 256 + exact[j]);
            }
        }
        residual[id] = new Uint32Array(edits);
        bytes += residual[id].byteLength;
    }
    function draw(out, id, look) {
        for (const {rows, offset} of bodies[id][look]) {
            for (let i = 0; i < rows.length; i++)
                out.set(rows[i], offset + i * width * 4);
        }
        if (!look && residual[id]) {
            for (const edit of residual[id])
                out[edit >>> 8] = edit & 255;
        }
        return book[poses[id].page][look];
    }
    return {draw, bytes, slots: Object.keys(angles).length};
}

function benchmark(kind) {
    function memory() {
        const info = new TextDecoder().decode(GLib.file_get_contents('/proc/self/smaps_rollup')[1]);
        return ['Rss', 'Pss', 'Anonymous'].map(key => info.match(new RegExp(`^${key}: +([0-9]+)`, 'm'))[1]);
    }
    const startKiB = memory();
    const {draw, bytes, slots} = build(kind);
    const out = new Uint8Array(width * height * 4);
    System.gc();
    const loadedKiB = memory();
    const times = [];
    for (let i = 0; i <= 50; i++) {
        for (const [, , id] of frames) {
            for (const look of [0, 1]) {
                const start = GLib.get_monotonic_time();
                draw(out, id, look);
                if (i)
                    times.push(GLib.get_monotonic_time() - start);
            }
        }
    }
    const endKiB = memory();
    times.sort((a, b) => a - b);
    const us = [.5, .95, .99].map(q => times[Math.ceil(times.length * q) - 1]);
    print(`${kind} slots=${slots} B=${bytes} n=${times.length} us=${us}` +
        ` RSS/PSS/anon KiB=${startKiB} -> ${loadedKiB} -> ${endKiB}`);
}

const pixbuf = (data, w, h) => GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(data),
    GdkPixbuf.Colorspace.RGB, true, 8, w, h, w * 4);
const equal = (a, b) => GLib.Bytes.new(a).equal(GLib.Bytes.new(b));

const plates = new WeakMap();
function raster(body, patch, stand) {
    const scale = stand / 510;
    const w = Math.ceil(432 * scale), h = Math.ceil(576 * scale);
    const dst = new Cairo.ImageSurface(Cairo.Format.ARGB32, w, h);
    const cr = new Cairo.Context(dst);
    cr.scale(scale, scale);
    Gdk.cairo_set_source_pixbuf(cr, pixbuf(body, width, height), left, top);
    cr.paint();
    if (!plates.has(patch)) {
        const plate = png(`${source}/desk/Book`, 640, 640);
        pixbuf(patch, 208, 80).copy_area(0, 0, 208, 80, plate, 96 + 104, 304 + 32);
        plates.set(patch, plate);
    }
    Gdk.cairo_set_source_pixbuf(cr, plates.get(patch), -104, -32);
    cr.paint();
    cr.$dispose();
    const data = Gdk.pixbuf_get_from_surface(dst, 0, 0, w, h).get_pixels();
    dst.finish();
    return data;
}

function compare() {
    if (!same(timeline, read(`${samples}/control/timeline.json`)))
        throw new Error('两次实拍时间轴不同');
    const full = build('control'), layers = build('slots');
    if (layers.slots !== 36)
        throw new Error('肩槽复用数量不符');
    const a = new Uint8Array(width * height * 4), b = a.slice();
    let peak = 0, raw = 0;
    for (const stand of [240, 480]) {
        const regions = [0, 0, 0, 0]; // 头发和眼、肩颈和嘴、手与书、裙摆
        const stride = Math.ceil(432 * stand / 510);
        let max = 0, count = 0, transition = 0, steps = 0, last;
        const headErrors = [], pageErrors = [];
        for (const [key, tick, id] of frames) {
            a.fill(1);
            b.fill(2);
            const originalPatch = full.draw(a, id, 0);
            if (!equal(originalPatch, layers.draw(b, id, 0)) || !equal(a, b))
                throw new Error(`原造型未逐字节还原：${id}`);
            const old = full.draw(a, id, 1), next = layers.draw(b, id, 1);
            if (!equal(old, next) || equal(originalPatch, next))
                throw new Error(`独立接触片不符：${id}`);
            for (let i = 3; i < a.length; i += 4) {
                if (a[i] !== b[i])
                    throw new Error(`轮廓改变：${id} @ ${i >> 2}`);
                for (let j = i - 3; j < i; j++) {
                    const delta = Math.round(a[j] * a[i] / 255) - Math.round(b[j] * b[i] / 255);
                    raw = Math.max(raw, Math.abs(delta));
                }
            }
            const u = raster(a, old, stand), v = raster(b, next, stand);
            const delta = new Int16Array(u.length);
            const adjacent = last?.key === key && last.tick + 1 === tick;
            if (adjacent)
                steps++;
            for (let i = 0; i < u.length; i += 4) {
                if (u[i + 3] !== v[i + 3])
                    throw new Error(`合成轮廓改变：${id}`);
                let error = 0;
                for (let j = i; j < i + 3; j++) {
                    delta[j] = Math.round(u[j] * u[i + 3] / 255) - Math.round(v[j] * v[i + 3] / 255);
                    error = Math.max(error, Math.abs(delta[j]));
                    if (adjacent)
                        transition = Math.max(transition, Math.abs(delta[j] - last.delta[j]));
                }
                const y = Math.floor(i / (4 * stride)) * 510 / stand;
                const region = y < 248 ? 0 : y < 304 ? 1 : y < 384 ? 2 : 3;
                regions[region] = Math.max(regions[region], error);
                max = Math.max(max, error);
                count += error > 8;
            }
            last = {key, tick, delta};

            // 反例：同侧、同一拍，误借另一页相的头或接触片。只换一处。
            const page = poses[id].page;
            const other = key.replace(`:${page}:`, page === 44 ? ':84:' : ':44:');
            const wrong = full.draw(b, original.clips[other][tick], 1);
            const cut = (260 - top) * width * 4;
            b.set(a.subarray(cut), cut);
            headErrors.push(mismatches(u, raster(b, old, stand)));
            pageErrors.push(mismatches(u, raster(a, wrong, stand)));
        }
        print(`stand=${stand} n=${frames.length} A exact; B alpha exact, raw=${raw} max RGBa=${max}` +
            ` >8=${count} regions=${regions} steps=${steps} max step=${transition}`);
        for (const [label, errors] of [['head', headErrors], ['plate', pageErrors]]) {
            print(`wrong ${label} >16 px/frame: ${Math.min(...errors)}–${Math.max(...errors)}`);
            if (errors.includes(0))
                throw new Error('未检出跨页错位');
        }
        if (steps !== 56)
            throw new Error('相邻帧覆盖不足');
        peak = Math.max(peak, max, transition);
    }
    if (peak > 8)
        throw new Error('分层小样超过 8 级预乘误差');
}

function mismatches(a, b) {
    let count = 0;
    for (let i = 0; i < a.length; i += 4) {
        for (let j = i; j < i + 3; j++) {
            if (Math.abs(Math.round(a[j] * a[i + 3] / 255) - Math.round(b[j] * b[i + 3] / 255)) > 16) {
                count++;
                break;
            }
        }
    }
    return count;
}

if (mode)
    benchmark(mode);
else
    compare();
