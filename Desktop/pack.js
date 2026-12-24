// 只在本地离线打包时加载 Gdk。解码一次，运行中的 Shell 不读 PNG。
import Cairo from 'cairo';
import Gdk from 'gi://Gdk?version=4.0';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {Atlas, EYES} from './gnome/atlas.js';

const [source, destination] = ARGV;

function png(name, width, height) {
    const surface = Cairo.ImageSurface.createFromPNG(`${source}/${name}.png`);
    if (surface.getWidth() !== width || surface.getHeight() !== height ||
        surface.getFormat() !== Cairo.Format.ARGB32)
        throw new Error(`尺寸或透明通道不符：${name}.png`);
    const pixels = Gdk.pixbuf_get_from_surface(surface, 0, 0, width, height).get_pixels();
    surface.finish();
    return pixels;
}

function writeLayer(out, name, eye) {
    const pixels = png(name, 432, 576);
    // 保留整张眼部裁片；透明像素外再留一圈供双线性过滤。
    let [left, top] = eye ?? [432, 576];
    let right = eye ? left + 128 : 0;
    let bottom = eye ? top + 80 : 0;
    for (let y = 0; y < 576; y++) {
        for (let x = 0; x < 432; x++) {
            if (!pixels[(y * 432 + x) * 4 + 3])
                continue;
            left = Math.min(left, x);
            top = Math.min(top, y);
            right = Math.max(right, x + 1);
            bottom = Math.max(bottom, y + 1);
        }
    }
    if (left >= right || top >= bottom || left < 1 || top < 1 || right >= 432 || bottom >= 576)
        throw new Error(`图层为空或超出画布：${name}`);
    const w = right - left + 2;
    const h = bottom - top + 2;
    const body = new Uint8Array(w * h * 4);
    for (let row = 0; row < h; row++) {
        const p = ((top - 1 + row) * 432 + left - 1) * 4;
        body.set(pixels.subarray(p, p + w * 4), row * w * 4);
    }
    out.write_all(body, null);
    if (eye) {
        for (const face of EYES)
            out.write_all(png(`${name}-${face}`, 128, 80), null);
    }
    return [left - 1, top - 1, w, h];
}

function read(part) {
    const [, data] = GLib.file_get_contents(`${source}/${part}/motion.json`);
    return JSON.parse(new TextDecoder().decode(data));
}

const travel = read('travel');
const rest = read('rest');
const gesture = read('gesture');
// 接入和离开共用一段；与步态正面和落座首帧的接缝直接引用同一张图。
const offset = i => travel.poses.length + i;
const Sit = rest.clips.Sit.map(offset);
const Align = [travel.clips.Front[0], ...rest.clips.Align.map(offset), Sit[0]];
const Summon = [Sit[0], ...gesture.clips.Summon.map(i => offset(rest.poses.length + i)), Sit[0]];
const manifest = {
    clips: {...travel.clips, Align, Summon, Sit},
    poses: [...travel.poses, ...rest.poses, ...gesture.poses],
    chair: rest.chair,
};
const file = name => Gio.File.new_for_path(`${destination}/${name}`).create(Gio.FileCreateFlags.NONE, null);
const output = file('pixels.rgba');
try {
    for (const [part, {poses}] of Object.entries({travel, rest, gesture})) {
        for (const [index, pose] of poses.entries())
            pose.crop = writeLayer(output, `${part}/${index}`, pose.eye);
    }
    manifest.chair.crop = writeLayer(output, 'rest/chair');
} finally {
    output.close(null);
}
const index = file('motion.json');
index.write_all(new TextEncoder().encode(JSON.stringify(manifest)), null);
index.close(null);
const atlas = new Atlas(destination);
print(`${atlas.poses.length} poses, ${EYES.length} eye patches per pose`);
