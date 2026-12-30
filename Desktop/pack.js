// 只在本地离线打包时加载 Gdk。解码一次，运行中的 Shell 不读 PNG。
import Cairo from 'cairo';
import Gdk from 'gi://Gdk?version=4.0';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {Atlas, EYES, PLATES, DESK_CROP, localTracks, union} from './gnome/atlas.js';
import {aligned, BLOCK_SIZE} from './gnome/blocks.js';

const [source, destination, portrait, mode] = ARGV;
if (mode !== undefined && mode !== '--raw')
    throw new Error('未知图集格式');

function png(name, width, height, folder = source) {
    const surface = Cairo.ImageSurface.createFromPNG(`${folder}/${name}.png`);
    if (surface.getWidth() !== width || surface.getHeight() !== height ||
        surface.getFormat() !== Cairo.Format.ARGB32)
        throw new Error(`尺寸或透明通道不符：${name}.png`);
    const pixels = Gdk.pixbuf_get_from_surface(surface, 0, 0, width, height).get_pixels();
    surface.finish();
    return pixels;
}

function layer(name, eye, plate = false) {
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
    // 只给实际使用手臂或头片的姿态扩透明边，不挪动肩心、尾根和鞋底。
    if (padding.has(name))
        crop = union(crop, padding.get(name));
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
    return {crop, body};
}

function sparse(words) {
    let end = Math.ceil(words.length / 32);
    const data = new Uint32Array(end + words.length);
    for (let i = 0; i < words.length; i++) {
        if (words[i]) {
            data[i >>> 5] |= 1 << (i & 31);
            data[end++] = words[i];
        }
    }
    return new Uint8Array(data.buffer, 0, end * 4);
}

// 四种眼神取与底图逐通道不同的并集。换回平视或另一种眼神时，
// 这一整块都会被覆盖，不会留下前一张的边缘。
function eyes(out, {body, pose: {eye, crop: [x, y, w]}, patches}) {
    const base = new Uint32Array(body.buffer);
    let l = 128, t = 80, r = 0, b = 0;
    for (let j = 0; j < 80; j++) {
        const row = (eye[1] - y + j) * w + eye[0] - x;
        for (let i = 0; i < 128; i++) {
            if (patches.some(p => p[j * 128 + i] !== base[row + i])) {
                l = Math.min(l, i);
                t = Math.min(t, j);
                r = Math.max(r, i + 1);
                b = Math.max(b, j + 1);
            }
        }
    }
    if (r <= l || b <= t)
        throw new Error('四张眼片与平视完全相同');
    const rect = [l, t, r - l, b - t];
    for (const patch of patches)
        out.write_all(new Uint8Array(aligned(patch, [0, 0, 128, 80], rect).buffer), null);
    return rect;
}

function writeBlock(frames) {
    const block = [];
    const out = file(`${manifest.blocks.length}.block`);
    const anchor = frames[Math.floor(frames.length / 2)];
    try {
        for (const frame of frames) {
            const body = new Uint32Array(frame.body.buffer);
            let data = sparse(body);
            let sign = 1;
            if (frame !== anchor) {
                const delta = aligned(new Uint32Array(anchor.body.buffer), anchor.pose.crop, frame.pose.crop);
                for (let i = 0; i < delta.length; i++)
                    delta[i] ^= body[i];
                const diff = sparse(delta);
                // 快速动作通常独立更小；少量节省不值得冷跳转时多解一张。
                if (diff.length < data.length * .94) {
                    data = diff;
                    sign = -1;
                }
            }
            out.write_all(data, null);
            const rect = frame.patches ? eyes(out, frame) : [];
            block.push([sign * data.length / 4, ...rect]);
        }
    } finally {
        out.close(null);
    }
    manifest.blocks.push(block);
}

function writePoses(out, part, poses) {
    // 30 Hz 走路一拍常跨两张底图。侧头又要从每步五档只取其一，故两路都
    // 用短块，避免每拍冷读几乎用不到的相邻角度。首屏正面仍独立成块。
    const limit = part === 'travel' || part === 'portrait' ? 2
        : poses[0].eye || part === 'drag' ? 4 : BLOCK_SIZE;
    const frames = [];
    for (const [i, pose] of poses.entries()) {
        const name = `${part}/${i}`;
        let body;
        if (part === 'portrait') {
            // 只取固定替换区，丢弃离线降噪余量；透明像素也替换，不能叠加。
            const [, , w, h] = pose.border;
            const pixels = png(i, w, h, portrait);
            body = new Uint8Array(aligned(new Uint32Array(pixels.buffer), pose.border, pose.crop).buffer);
            delete pose.border;
        } else {
            ({crop: pose.crop, body} = layer(name, pose.eye));
        }
        const patches = pose.eye && EYES.map(face => new Uint32Array(png(`${name}-${face}`, 128, 80).buffer));
        if (manifest.blocks) {
            frames.push({pose, body, patches});
            if ((part === 'travel' && i === 0) || frames.length === limit || i + 1 === poses.length)
                writeBlock(frames.splice(0));
        } else {
            out.write_all(body, null);
            for (const patch of patches ?? [])
                out.write_all(new Uint8Array(patch.buffer), null);
        }
        if (!pose.eye && pose.contact)
            out.write_all(png(`${name}-contact`, 208, 80), null);
    }
}

function read(part) {
    const folder = part === 'portrait' ? portrait : `${source}/${part}`;
    const [, data] = GLib.file_get_contents(`${folder}/motion.json`);
    return JSON.parse(new TextDecoder().decode(data));
}

const travel = read('travel');
const padding = new Map();
for (const [, , crop, mark] of localTracks(travel.clips)) {
    const name = `travel/${mark}`;
    padding.set(name, padding.has(name) ? union(padding.get(name), crop) : crop);
}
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
if (mode !== '--raw')
    manifest.blocks = [];
const file = name => Gio.File.new_for_path(`${destination}/${name}`).create(Gio.FileCreateFlags.NONE, null);
const output = file('pixels.rgba');
try {
    for (const [part, {poses}] of Object.entries({travel, rest, gesture, desk}))
        writePoses(output, part, poses);
    const chair = layer('rest/chair');
    manifest.chair.crop = chair.crop;
    output.write_all(chair.body, null);
    for (const name of PLATES)
        output.write_all(layer(`desk/${name}`, null, true).body, null);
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
    for (const part of ['fold', 'walk', 'read', 'work', 'drag', 'portrait']) {
        const {clips, poses} = read(part);
        const start = reactions.poses.length;
        for (const [name, frames] of Object.entries(clips)) {
            if (name in reactions.clips || !Array.isArray(frames) ||
                frames.some(i => !Number.isInteger(i) || i < 0 || i >= poses.length))
                throw new Error(`反应动作索引不符：${part}/${name}`);
            reactions.clips[name] = frames.map(i => start + i);
        }
        writePoses(bodies, part, poses);
        reactions.poses.push(...poses);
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
    `${atlas.reactions.clips.TiltLeft[0]} full reactions, ` +
    `${atlas.reactions.poses.length - atlas.reactions.clips.TiltLeft[0]} local portraits`);
