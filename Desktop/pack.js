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

function writePose(out, pose, index) {
    const pixels = png(index, 432, 576);
    // 保留整张眼部裁片；透明像素外再留一圈供双线性过滤。
    let [left, top] = pose.eye;
    let right = left + 128;
    let bottom = top + 80;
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
    if (left < 1 || top < 1 || right >= 432 || bottom >= 576)
        throw new Error(`姿态超出画布：${index}`);
    const w = right - left + 2;
    const h = bottom - top + 2;
    const body = new Uint8Array(w * h * 4);
    for (let row = 0; row < h; row++) {
        const p = ((top - 1 + row) * 432 + left - 1) * 4;
        body.set(pixels.subarray(p, p + w * 4), row * w * 4);
    }
    out.write_all(body, null);
    for (const face of EYES)
        out.write_all(png(`${index}-${face}`, 128, 80), null);
    pose.crop = [left - 1, top - 1, w, h];
}

const [, data] = GLib.file_get_contents(`${source}/motion.json`);
const manifest = JSON.parse(new TextDecoder().decode(data));
const file = name => Gio.File.new_for_path(`${destination}/${name}`).create(Gio.FileCreateFlags.NONE, null);
const output = file('pixels.rgba');
try {
    for (const [index, pose] of manifest.poses.entries())
        writePose(output, pose, index);
} finally {
    output.close(null);
}
const index = file('motion.json');
index.write_all(new TextEncoder().encode(JSON.stringify(manifest)), null);
index.close(null);
const atlas = new Atlas(destination);
print(`${atlas.poses.length} poses, ${EYES.length} eye patches per pose`);
