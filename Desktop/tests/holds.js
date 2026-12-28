// gjs -m Desktop/tests/holds.js 逐张独立渲染的九组目录 [按保持段重建的目录]
// gjs -m Desktop/tests/holds.js --samples 原九组 保持段抽样目录 [独立抽样目录]
// 按片内时间独立选样。比较源 PNG 的直通 RGBA，不做 Cairo 预乘或缩放。
import GdkPixbuf from 'gi://GdkPixbuf';
import GLib from 'gi://GLib';

const samples = ARGV[0] === '--samples';
const [reference, rebuilt, independent] = samples ? ARGV.slice(1) : ARGV;
const eyes = ['-half', '-blink', '-left', '-right'];
const equal = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const read = path => JSON.parse(new TextDecoder().decode(GLib.file_get_contents(path)[1]));
let layers = 0, pixels = 0, changed = 0, identical = 0;
const controls = new Map();

function compare(original, other, control = null) {
    const a = GdkPixbuf.Pixbuf.new_from_file(original);
    const b = GdkPixbuf.Pixbuf.new_from_file(other);
    if (a.width !== b.width || a.height !== b.height ||
        [a, b].some(p => p.n_channels !== 4 || p.rowstride !== p.width * 4))
        throw new Error(`尺寸或通道不符：${other}`);
    const x = a.get_pixels(), y = b.get_pixels();
    let count = 0;
    for (let i = 0; i < x.length; i += 4) {
        const rgb = Math.max(Math.abs(x[i] - y[i]), Math.abs(x[i + 1] - y[i + 1]),
            Math.abs(x[i + 2] - y[i + 2]));
        if (rgb)
            count++;
        if (rgb > 1 || x[i + 3] !== y[i + 3])
            throw new Error(`保持段差异超出舍入误差：${original} → ${other} @ ${i / 4}`);
    }
    if (control) {
        // Compare *all* outputs to the historical bake, including unchanged
        // donors. A fresh render of the same pose can itself differ by 1.
        const stats = controls.get(control) ?? {layers: 0, pixels: 0, peak: 0};
        stats.layers++;
        stats.pixels += count;
        stats.peak = Math.max(stats.peak, count);
        controls.set(control, stats);
        if (count > 16)
            print(`跨次重绘：${other} · ${count} px`);
        return;
    }
    if (count > 16)
        throw new Error(`保持段超过 16 个像素：${original} → ${other} · ${count}`);
    layers++;
    pixels += x.length / 4;
    changed += count;
    if (!count)
        identical++;
}

for (const part of ['gesture', 'rest', 'desk', 'work']) {
    const src = `${reference}/${part}`, dst = `${rebuilt}/${part}`;
    const {clips, poses} = read(`${src}/motion.json`);
    let selected;
    if (samples) {
        selected = read(`${dst}/samples.json`);
        if (independent && !equal(selected, read(`${independent}/${part}/samples.json`)))
            throw new Error(`保持段与独立抽样锚点不符：${part}`);
    } else if (rebuilt) {
        const next = read(`${dst}/motion.json`);
        if (!equal(poses, next.poses) || !equal(clips, next.clips))
            throw new Error(`时间轴或锚点不符：${part}`);
    }
    const onlyEyes = part === 'gesture' || part === 'rest';
    const suffixes = onlyEyes ? eyes : part === 'desk' ? ['', ...eyes, '-contact'] : ['', '-contact'];
    if (samples && independent) {
        for (const i of Object.keys(selected)) {
            for (const suffix of onlyEyes ? ['', ...eyes] : suffixes) {
                const name = `${i}${suffix}.png`;
                compare(`${src}/${name}`, `${independent}/${part}/${name}`, 'independent vs original');
                compare(`${src}/${name}`, `${dst}/${name}`, 'held vs original');
            }
        }
    }
    function check(source, targets) {
        if (samples && !equal(selected[source], poses[source]))
            throw new Error(`来源投影不符：${part} ${source}`);
        for (const i of new Set(targets)) {
            if (i === source)
                continue;
            const same = onlyEyes ? equal(poses[source].eye, poses[i].eye) : equal(poses[source], poses[i]);
            if (!same)
                throw new Error(`原片投影不一致：${part} ${source} → ${i}`);
            if (samples && !equal(selected[i], poses[i]))
                throw new Error(`保持帧锚点不符：${part} ${i}`);
            for (const suffix of suffixes) {
                const name = `${i}${suffix}.png`, donor = `${source}${suffix}.png`;
                if (rebuilt) {
                    const bytes = file => GLib.Bytes.new(GLib.file_get_contents(`${dst}/${file}`)[1]);
                    if (!bytes(donor).equal(bytes(name)))
                        throw new Error(`未复用原图：${dst}/${name}`);
                }
                const baseline = independent ? `${independent}/${part}` : src;
                compare(`${baseline}/${name}`, rebuilt ? `${dst}/${name}` : `${src}/${donor}`);
            }
        }
    }
    if (part === 'gesture')
        check(clips.Summon[0], clips.Summon);
    else if (part === 'rest')
        check(clips.Sit[6], clips.Sit.slice(0, 6));
    else if (part === 'desk') {
        check(clips.TurnPage[42], clips.TurnPage.slice(43, 46));
        check(clips.Review[18], clips.Review.slice(19, 25));
    } else {
        const a = clips['HandsOff:0'], b = clips['HandsOff:38'];
        check(a[68], [...a.slice(72, 78), ...b.slice(76, 78)]);
        check(b[0], b.slice(92, 94));
    }
}
if (layers !== 210)
    throw new Error(`保持段覆盖不全：${layers}`);
for (const [label, stats] of controls) {
    if (stats.layers !== 270)
        throw new Error(`对照抽样覆盖不全：${stats.layers}`);
    print(`${label}: ${stats.layers} layers, ${stats.pixels} px ±1, peak ${stats.peak}`);
}
print(`${layers} layers, ${identical} exact; RGB ±1: ${changed}/${pixels} pixels, alpha identical`);
