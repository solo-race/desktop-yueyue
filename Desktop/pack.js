// 只在本地离线打包时加载 Gdk。解码一次，运行中的 Shell 不读 PNG。
import Cairo from 'cairo';
import Gdk from 'gi://Gdk?version=4.0';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {Atlas, EYES, PLATES, DESK_CROP} from './gnome/atlas.js';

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

function writeLayer(out, name, eye, plate = false) {
    const [width, height] = plate ? [640, 640] : [432, 576];
    const pixels = png(name, width, height);
    let left = width, top = height, right = 0, bottom = 0;
    for (let y = 0; y < height; y++) {
        for (let x = 0; x < width; x++) {
            if (!pixels[(y * width + x) * 4 + 3])
                continue;
            left = Math.min(left, x);
            top = Math.min(top, y);
            right = Math.max(right, x + 1);
            bottom = Math.max(bottom, y + 1);
        }
    }
    if (left >= right || top >= bottom)
        throw new Error(`图层为空：${name}`);
    // 保留整张眼部裁片；透明像素外再留一圈供双线性过滤。
    if (eye) {
        if (eye.length !== 2 || !eye.every(Number.isInteger))
            throw new Error(`眼片坐标不符：${name}`);
        left = Math.min(left, eye[0]);
        top = Math.min(top, eye[1]);
        right = Math.max(right, eye[0] + 128);
        bottom = Math.max(bottom, eye[1] + 80);
    }
    if (left < 1 || top < 1 || right >= width || bottom >= height)
        throw new Error(`图层超出画布：${name}`);
    let crop = [left - 1, top - 1, right - left + 2, bottom - top + 2];
    if (plate) {
        // 三种桌具必须逐像素对齐。640² 扩幅时左、上各补了 104、32 像素。
        const [x, y, w, h] = DESK_CROP;
        const l = x + 104, t = y + 32;
        if (left <= l || top <= t || right >= l + w || bottom >= t + h)
            throw new Error(`桌具超出共同裁幅：${name}`);
        crop = [l, t, w, h];
    }
    const [x, y, w, h] = crop;
    const body = new Uint8Array(w * h * 4);
    for (let row = 0; row < h; row++) {
        const p = ((y + row) * width + x) * 4;
        body.set(pixels.subarray(p, p + w * 4), row * w * 4);
    }
    out.write_all(body, null);
    if (eye) {
        for (const face of EYES)
            out.write_all(png(`${name}-${face}`, 128, 80), null);
    }
    return crop;
}

function read(part) {
    const [, data] = GLib.file_get_contents(`${source}/${part}/motion.json`);
    return JSON.parse(new TextDecoder().decode(data));
}

const travel = read('travel');
const rest = read('rest');
const gesture = read('gesture');
const desk = read('desk');
// 接入和离开共用一段；与步态正面和落座首帧的接缝直接引用同一张图。
const offset = i => travel.poses.length + i;
const Sit = rest.clips.Sit.map(offset);
const Align = [travel.clips.Front[0], ...rest.clips.Align.map(offset), Sit[0]];
const Summon = [Sit[0], ...gesture.clips.Summon.map(i => offset(rest.poses.length + i)), Sit[0]];
const base = offset(rest.poses.length + gesture.poses.length);
const track = name => desk.clips[name].map(i => {
    if (!Number.isInteger(i))
        throw new Error(`桌前动作索引不是整数：${name}`);
    return base + i;
});
const TurnPage = track('TurnPage');
const Type = track('Type');
const BookReach = [Sit.at(-1), ...track('BookReach'), TurnPage[0]];
const ComputerReach = [Sit.at(-1), ...track('ComputerReach'), Type[0]];
const Review = [Type[0], ...track('Review'), Type[0]];
const Stretch = [Align.at(-1), ...track('Stretch'), Align.at(-1)];
const {slide, legs, rail, top, book, computer} = desk.desk;
const manifest = {
    clips: {...travel.clips, Align, Summon, Sit, BookReach, ComputerReach, TurnPage, Type, Review, Stretch},
    poses: [...travel.poses, ...rest.poses, ...gesture.poses, ...desk.poses],
    chair: rest.chair,
    desk: {slide, legs, rail, top, book, computer, crop: DESK_CROP},
};
const file = name => Gio.File.new_for_path(`${destination}/${name}`).create(Gio.FileCreateFlags.NONE, null);
const output = file('pixels.rgba');
try {
    for (const [part, {poses}] of Object.entries({travel, rest, gesture, desk})) {
        for (const [index, pose] of poses.entries())
            pose.crop = writeLayer(output, `${part}/${index}`, pose.eye);
    }
    manifest.chair.crop = writeLayer(output, 'rest/chair');
    for (const name of PLATES)
        writeLayer(output, `desk/${name}`, null, true);
    for (const [i, pose] of desk.poses.entries()) {
        if (pose.contact)
            output.write_all(png(`desk/${i}-contact`, 208, 80), null);
    }
} finally {
    output.close(null);
}

// 反应姿态自带眼神；只在撤键、扶桌时紧跟一张替换接触片。
// 按导出目录分批解码、立即写盘，既不拼接巨型数组，也不改普通步态的索引。
const reactions = {clips: Object.create(null), poses: []};
const bodies = file('reactions.rgba');
try {
    for (const part of ['fold', 'walk', 'read', 'work', 'drag']) {
        const {clips, poses} = read(part);
        const start = reactions.poses.length;
        for (const [name, frames] of Object.entries(clips)) {
            if (name in reactions.clips || !Array.isArray(frames) ||
                frames.some(i => !Number.isInteger(i) || i < 0 || i >= poses.length))
                throw new Error(`反应动作索引不符：${part}/${name}`);
            reactions.clips[name] = frames.map(i => start + i);
        }
        for (const [i, pose] of poses.entries()) {
            pose.crop = writeLayer(bodies, `${part}/${i}`);
            if (pose.contact)
                bodies.write_all(png(`${part}/${i}-contact`, 208, 80), null);
            reactions.poses.push(pose);
        }
    }
} finally {
    bodies.close(null);
}
manifest.reactions = reactions;
const index = file('motion.json');
index.write_all(new TextEncoder().encode(JSON.stringify(manifest)), null);
index.close(null);
const atlas = new Atlas(destination);
print(`${atlas.poses.length} poses, ${EYES.length} eye patches per pose, ` +
    `${atlas.reactions.poses.length} full reactions`);
