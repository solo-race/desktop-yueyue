// gjs -m Desktop/tests/portraits.js 原九组目录 局部试拍或正式局部目录 独立全身对照
import Cairo from 'cairo';
import Gdk from 'gi://Gdk?version=4.0';
import GdkPixbuf from 'gi://GdkPixbuf';
import GLib from 'gi://GLib';

const [source, slots, controls] = ARGV;
const read = path => JSON.parse(new TextDecoder().decode(GLib.file_get_contents(path)[1]));
const samples = read(`${controls}/samples.json`);
const packed = GLib.file_test(`${slots}/motion.json`, GLib.FileTest.EXISTS);
const local = read(`${slots}/${packed ? 'motion' : 'samples'}.json`);
const front = read(`${source}/travel/motion.json`).clips.Front[0];

function png(path, w, h) {
    const p = GdkPixbuf.Pixbuf.new_from_file(`${path}.png`);
    if (p.width !== w || p.height !== h || p.n_channels !== 4 || p.rowstride !== w * 4)
        throw new Error(`RGBA 尺寸不符：${path}`);
    return p;
}

function raster(p, stand) {
    if (stand === 510)
        return p.get_pixels();
    const scale = stand / 510;
    const w = Math.ceil(432 * scale), h = Math.ceil(576 * scale);
    const surface = new Cairo.ImageSurface(Cairo.Format.ARGB32, w, h);
    const cr = new Cairo.Context(surface);
    cr.scale(scale, scale);
    Gdk.cairo_set_source_pixbuf(cr, p, 0, 0);
    cr.paint();
    cr.$dispose();
    const data = Gdk.pixbuf_get_from_surface(surface, 0, 0, w, h).get_pixels();
    surface.finish();
    return data;
}

const base = png(`${source}/travel/${front}`, 432, 576);
const names = ['TiltLeft', 'TiltRight', 'RaiseChin', 'Bow', 'EyeSmile'];
// 每一个过渡姿态也要覆盖旧角尖和发束，而不只是五个最大角度。
const neutral = base.get_pixels();
const poses = packed ? local.poses : Object.values(local);
for (const [i, p] of poses.entries()) {
    const [l, t, w, h] = p.border, [x, y, width, height] = p.crop;
    const pixels = png(`${slots}/${p.index ?? i}`, w, h).get_pixels();
    for (let v = 0; v < h; v++) {
        for (let u = 0; u < w; u++) {
            if (u + l >= x + 3 && u + l < x + width - 3 && v + t >= y + 3 && v + t < y + height - 3)
                continue;
            if (pixels[4 * (v * w + u) + 3] !== neutral[4 * ((v + t) * 432 + u + l) + 3])
                throw new Error(`局部片余量外轮廓改变：${i} @ ${u + l},${v + t}`);
        }
    }
}
print(`${poses.length} slots: alpha outside inset exact vs Front`);
let failed = false;
for (const name of names) {
    const {index, ...pose} = samples[name];
    const other = packed ? {index, ...local.poses[index]} : local[name];
    if (JSON.stringify({index, ...pose}) !== JSON.stringify(other))
        throw new Error(`局部投影或拾取带不符：${name}`);
    const [l, t, w, h] = pose.border, [x, y, width, height] = pose.crop;
    const result = base.copy();
    png(`${slots}/${index}`, w, h).copy_area(x - l, y - t, width, height, result, x, y);
    const control = png(`${controls}/${index}`, 432, 576);
    for (const stand of [510, 240, 480]) {
        const a = raster(control, stand), b = raster(result, stand), c = raster(base, stand);
        const stride = Math.ceil(432 * stand / 510);
        let peak = 0, count = 0, at = 0, upper = 0;
        for (let i = 3; i < a.length; i += 4) {
            if (a[i] !== b[i])
                throw new Error(`轮廓不符：${name} @ ${stand} px, pixel=${i >> 2}`);
            // 全身独立重算的间接光可能连鞋面也改变。裁幅加降噪余量内和整幅对照比；
            // 下方则必须逐通道等于用户原先看到的 Front，不能因点头让鞋跟着闪烁。
            const row = Math.floor((i >> 2) / stride) * 510 / stand;
            if (row >= t + h && (b[i] !== c[i] || b[i - 1] !== c[i - 1] ||
                b[i - 2] !== c[i - 2] || b[i - 3] !== c[i - 3]))
                throw new Error(`复用下半身改变：${name} @ ${stand} px`);
            let delta = 0;
            for (let j = i - 3; j < i; j++)
                delta = Math.max(delta, Math.abs(Math.round(a[j] * a[i] / 255) - Math.round(b[j] * b[i] / 255)));
            if (delta > peak) {
                peak = delta;
                at = i >> 2;
            }
            if (row < t + h)
                upper = Math.max(upper, delta);
            count += delta > 8;
        }
        print(`${name} stand=${stand} alpha exact, lower exact vs Front, upper max=${upper}, full RGBa=${peak} >8=${count}`);
        if (count)
            print(`peak at (${at % stride}, ${Math.floor(at / stride)})`);
        if (stand !== 510 && upper > 8 || stand === 240 && count || peak > 16)
            failed = true;
    }
}
if (failed)
    throw new Error('局部合成超过 8 级或整身超过 16 级预乘误差');
