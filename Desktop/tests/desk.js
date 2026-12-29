// 离屏走完整半小时，只在动作密集处逐拍取样；不写出预览。
import Cairo from 'cairo';
import Gdk from 'gi://Gdk?version=4.0';
import {Renderer, WIDTH, HEIGHT, paintPet, paintBody, paintFront, deskArea, deskJourney, deskInput} from './studio.js';

const [root] = ARGV;
const renderer = new Renderer(`${root}/sprites`);
const {clips, poses, desk: model, chair} = renderer.atlas;
const {Align, Sit, Type, Review, TurnPage, Stretch} = clips;
const seen = new Set();
const data = bytes => bytes instanceof Uint8Array ? bytes : bytes.get_data();
const near = (a, b) => Math.abs(a - b) < .001;

function check(ok, message) {
    if (!ok)
        throw new Error(message);
}

// 首尾引用坐稳、垂手和悬腕的实片。逐帧量投影，循环最后一帧也要能接回开头。
for (const track of [clips.BookReach, clips.ComputerReach, [...TurnPage, TurnPage[0]],
    [...Type, Type[0]], Review, Stretch]) {
    for (let i = 1; i < track.length; i++) {
        const a = poses[track[i - 1]];
        const b = poses[track[i]];
        const step = key => Math.hypot(a[key][0] - b[key][0], a[key][1] - b[key][1]);
        check(step('eye') < 6 && step('shoulders') < 3 && step('tail') < .01,
            `桌前眼位、肩部突跳或尾根漂移：${track[i - 1]} → ${track[i]}`);
    }
}

function raster(scale, paint) {
    const surface = new Cairo.ImageSurface(Cairo.Format.ARGB32, WIDTH * scale, HEIGHT * scale);
    surface.setDeviceScale(scale, scale);
    const cr = new Cairo.Context(surface);
    paint(cr);
    cr.$dispose();
    const pixbuf = Gdk.pixbuf_get_from_surface(surface, 0, 0, WIDTH * scale, HEIGHT * scale);
    surface.finish();
    return pixbuf.get_pixels();
}

for (const [name, points] of [['Desk', [...model.legs, ...model.rail, model.top]],
    ['Book', [model.book]], ['Computer', [model.computer]]]) {
    const pixels = model[name].get_data();
    const [left, top, w] = model.crop;
    for (const [u, v] of points) {
        // 落地点在抗锯齿边缘，向上找两行应碰到实心桌脚。
        const i = ((Math.round(v) - top) * w + Math.round(u) - left) * 4 + 3;
        check(Math.max(pixels[i], pixels[i - 8 * w]) >= 224, `${name} 编织锚点偏离实物：${u},${v}`);
    }
    const edge = (562 - top) * w * 4;
    check(pixels.subarray(edge - w * 4, edge).some((v, i) => i % 4 === 3 && v >= 224) &&
        !pixels.subarray(edge).some(v => v), `${name} 桌脚未贴齐鞋底`);
}

// 逐层测量，不让鞋底掩盖悬空的椅脚或桌脚。原片的透明裁幅不是落地点。
function grounded(f, image) {
    const floor = f.feet.y - image.top;
    for (const [name, layer] of [['椅', image.chair], ['桌', image.desk.layer]]) {
        for (const scale of [1, 1.25, 1.5, 1.75, 2]) {
            const pixels = raster(scale, cr => {
                cr.translate(0, Math.round(floor) - floor);
                paintBody(cr, layer);
            });
            const edge = Math.round(floor) * scale * WIDTH * scale * 4;
            const row = pixels.subarray(edge - WIDTH * scale * 4, edge);
            check(row.some((v, i) => i % 4 === 3 && v > 128) &&
                !pixels.subarray(edge).some((v, i) => i % 4 === 3 && v > 128),
            `${name}脚悬空或超出底边：${scale}×`);
        }
    }
}

// 检查导出→打包→前景的同一拍。透明的手部孔洞也要替换进静态桌面，不能叠画。
function attachment(frame, image) {
    const {crop: [u, v], shoulders, tail, patch} = poses[image.index];
    const body = data(image.pixels);
    for (const [a, b] of [shoulders, tail])
        check(body[4 * ((Math.round(b) - v) * image.width + Math.round(a) - u) + 3] > 224,
            `肩部或尾根脱离身体：${image.index}`);
    const {root} = frame.pose.tail;
    check(near(image.tailX + root.x + image.rootShift, image.x + (tail[0] - u) * image.sx) &&
        near(image.tailY + root.y + image.rootDrop, image.y + (tail[1] - v) * image.sy),
    `尾根错位：${image.index}`);
    const layer = image.desk?.layer;
    if (patch) {
        const [x, y, w] = model.crop;
        const mask = patch.get_data();
        const pixels = data(layer.pixels);
        const {motion, tick, item} = image.desk;
        const even = tick - tick % 2;
        const reach = motion === 'Reach' ? even : motion === 'Release' ? 60 - even : 60;
        const weight = Math.min(1, (reach - 34) / 16);
        const plate = weight < 1 ? data(model[item]) : null;
        const stride = 208 * 4;
        for (let i = 0; i < mask.length; i += 4) {
            const off = ((304 - y + Math.floor(i / stride)) * w + 96 - x) * 4 + i % stride;
            if (plate) {
                // 抬腕到落指之间只有接触阴影。每一拍与原板、实片的预乘值对照。
                const a = plate[off + 3] * (1 - weight);
                const b = mask[i + 3] * weight;
                check(pixels[off + 3] === Math.round(a + b), '渐入时桌具透明度不符');
                for (let j = 0; j < 3; j++)
                    check(Math.abs(pixels[off + j] * (a + b) - plate[off + j] * a - mask[i + j] * b)
                        <= (a + b) / 2, '手腕投影出现跳变');
            } else {
                for (let j = 0; j < 4; j++)
                    if (pixels[off + j] !== mask[i + j])
                        throw new Error(`接触裁片错位：${image.index} @ ${i}`);
            }
        }
    }
    const fx = frame.feet.x - image.left;
    const fy = frame.feet.y - image.top;
    for (const {x, y, width, height, sx, sy} of [image, layer, image.chair].filter(Boolean))
        check(x >= fx - 96 && x + width * sx <= fx + 182.4 && y >= fy - 264 && y + height * sy <= fy + 12,
            `模型超过就位空间：${image.index}`);
    const waist = fx - (frame.activity === 'Stretching' ? 0 : 11);
    check(image.boxes.some(([x, y, w, h]) => x <= waist && x + w > waist && y <= fy - 128 && y + h > fy - 128),
        `腰部无法抓取：${image.index}`);
    picks(image);
}

function picks(image) {
    const layer = image.desk?.layer;
    check(image.boxes.length, `身体无法抓取：${image.index}`);
    for (const scale of [1, 2]) {
        const pet = raster(scale, cr => paintBody(cr, image));
        const foreground = layer && raster(scale, cr => paintBody(cr, layer));
        for (const [x, y, w, h] of image.boxes) {
            for (let r = Math.floor(y * scale); r < (y + h) * scale; r++) {
                for (let c = Math.floor(x * scale); c < (x + w) * scale; c++) {
                    const alpha = (r * WIDTH * scale + c) * 4 + 3;
                    if (pet[alpha] < 224 || foreground?.[alpha])
                        throw new Error(`透明处或桌具参与拾取：${image.index} @ ${c},${r} / ${scale}×`);
                }
            }
        }
    }
}

// 比较完整画面。区域以扩幅前的原图坐标给出；只计合成后确实可见的差异。
function changed(f, image, other, scale, rect, min) {
    const a = raster(scale, cr => paintPet(cr, f, image));
    const b = raster(scale, cr => paintPet(cr, f, other));
    const px = image.sx;
    const x = f.feet.x - image.left - 216 * px;
    const y = f.feet.y - image.top - 562 * px;
    let count = 0;
    for (let i = 0; i < a.length; i += 4) {
        if (a[i + 3] <= 50 || Math.max(Math.abs(a[i] - b[i]), Math.abs(a[i + 1] - b[i + 1]),
            Math.abs(a[i + 2] - b[i + 2]), Math.abs(a[i + 3] - b[i + 3])) <= 30)
            continue;
        const u = (i / 4 % (WIDTH * scale) + .5) / scale;
        const v = (Math.floor(i / 4 / (WIDTH * scale)) + .5) / scale;
        const dx = image.left + u - f.feet.x;
        const dy = image.top + v - f.feet.y;
        check(dx >= -96 && dx <= 182.4 && dy >= -264 && dy <= 12, `超出桌前空间：${dx}, ${dy}`);
        if (!rect || (u >= x + rect[0] * px && u < x + rect[2] * px &&
            v >= y + rect[1] * px && v < y + rect[3] * px))
            count++;
    }
    check(count >= min * scale ** 2, `桌具或动作不可见：${f.step} / ${count} @ ${scale}×`);
}

// 由脚下的世界坐标独立反算原图零点；桌腿、接触片和两层法术不能各自让位。
function anchored(f, image) {
    const {desk, spell} = image;
    const px = 240 / 510;
    const x = f.feet.x - image.left - 216 * px;
    const y = f.feet.y - image.top - 562 * px;
    const fixed = (layer, [u, v]) => near(layer.x, x + u * px) && near(layer.y, y + v * px) &&
        near(layer.sx, px) && near(layer.sy, px);
    check(fixed(image, poses[image.index].crop) && fixed(image.chair, chair.crop) &&
        (!desk?.layer || fixed(desk.layer, model.crop)), `身体或家具滑动：${f.step}`);
    for (const cue of [desk, spell].filter(Boolean))
        check(near(cue.x, x) && near(cue.y, y) && near(cue.scale, px), `粒子偏离：${f.step}`);
}

function weave(at, item) {
    check(renderer.prepare(at(-367)).spell?.cue === 'Tap', '未点触 Token');
    for (let i = 0; i < 225; i++) {
        for (const t of [i - 297, i + 108030]) {
            const f = at(t);
            const im = renderer.prepare(f);
            const n = Math.floor(i * 24 / 60);
            check(im.index === Sit[t < 0 ? n : 89 - n] && !im.desk && !im.spell &&
                im.chair?.pixels === chair.pixels && im.chair.opacity === 1, `顺裙起坐时道具错位：${t}`);
            anchored(f, im);
        }
    }
    for (let t = -72; t < 0; t++) {
        const f = at(t);
        const im = renderer.prepare(f);
        check(im.index === Sit[89] && f.pose.sit === 1 && im.chair?.pixels === chair.pixels &&
            !im.spell && im.desk?.item === item && im.desk.crown === chair.crown,
        `未坐稳织桌：${t}`);
        anchored(f, im);
    }
    for (const [tick, cue, min] of [[9, 'Relay', 10], [27, 'Legs', 90], [42, 'Top', 400], [57, 'Item', 900]]) {
        const f = at(-72 + tick);
        const image = renderer.prepare(f);
        check(image.desk.cue === cue && image.desk.amount === .5, `织桌错拍：${cue}`);
        for (const scale of [1, 2]) {
            const front = raster(scale, cr => {
                if (image.desk.layer)
                    paintBody(cr, image.desk.layer);
                paintFront(cr, f, image);
            });
            const bottom = Math.ceil((f.feet.y - image.top + 12) * scale);
            check(!front.subarray(bottom * WIDTH * scale * 4).some(v => v),
                `桌脚或编织光晕超出工作区：${cue}`);
            changed(f, image, {...image, desk: null}, scale, null, min);
        }
    }
    const glow = renderer.prepare(at(-6));
    check(glow.desk.cue === 'Glow' && glow.desk.layer.pixels === model[item], '桌面尚未织完');
    grounded(at(-6), glow);
}

// 两次消散均从上一拍原片开始。上、下半幅同时蚀开且不再长回，不能是反向扫过。
function scatter(at, start, table) {
    const layer = im => table ? im.desk.layer : im.chair;
    const before = data(layer(renderer.prepare(at(start - 1))).pixels);
    let last = before;
    for (let t = 0; t < 30; t++) {
        const f = at(start + t);
        const im = renderer.prepare(f);
        const fx = table ? im.desk : im.spell;
        check(fx?.cue === 'Scatter' && near((table ? im.desk : im.chair).amount, t / 30) &&
            (table ? im.index === Sit[89] && f.pose.sit === 1 && !im.spell && im.chair.pixels === chair.pixels
                : !im.desk && f.pose.sit === 0 && im.index === Stretch[t >> 1]),
        `未先撤桌再起身、后撤椅：${f.step}`);
        anchored(f, im);
        for (const [u, v] of fx.motes)
            check((u - 216 - 12) * fx.scale >= -96 && (u - 216 + 12) * fx.scale <= 182.4 &&
                (v - 562 - 12) * fx.scale >= -264 && (v - 562 + 12) * fx.scale <= 12,
            `星屑光晕超出就位空间：${f.step}`);
        const pixels = data(layer(im).pixels);
        if (!t)
            check(pixels.every((v, i) => v === before[i]) && !fx.motes.length, '消散前实物突变');
        for (let i = 3; i < pixels.length; i += 4)
            if (pixels[i] > last[i] || (t === 29 && pixels[i]))
                throw new Error(`消散残留：${f.step} / ${i}`);
        if (t === 14) {
            for (const half of [0, 1]) {
                let solid = 0, gone = 0;
                const mid = Math.floor(layer(im).height / 2) * layer(im).width * 4;
                for (let i = half * mid + 3; i < (half ? pixels.length : mid); i += 4) {
                    if (before[i] > 224) {
                        if (pixels[i] > 224) solid++;
                        if (pixels[i] < 32) gone++;
                    }
                }
                check(solid > 100 && gone > 100, '未在整件家具上同时化开');
            }
            const plain = {...im, [table ? 'desk' : 'spell']: {...fx, motes: []}};
            for (const scale of [1, 2])
                changed(f, im, plain, scale, null, 40);
            renderer.prepare(at(start + 30));
            const again = renderer.prepare(f);
            check(data(layer(again).pixels).every((v, i) => v === pixels[i]) &&
                JSON.stringify((table ? again.desk : again.spell).motes) === JSON.stringify(fx.motes),
            '跳拍后粒子或消散轮廓变化');
        }
        last = pixels;
    }
    const end = renderer.prepare(at(start + 30));
    check(!end.desk && !end.spell && !!end.chair === table, '半秒后未清空该层');
}

// 检查键帽上方露出、且没有被前景挡住的指腹。间隙和按键行程见实模检查。
function tip(image, x) {
    const pixels = data(image.pixels);
    const [u, v] = poses[image.index].crop;
    const mask = image.desk.patch.get_data();
    let count = 0;
    for (let y = 347; y <= 351; y++) {
        for (let a = x - 3; a <= x + 3; a++) {
            const k = ((y - v) * image.width + a - u) * 4;
            if (pixels[k] > 110 && pixels[k] > pixels[k + 2] + 5 &&
                mask[((y - 304) * 208 + a - 96) * 4 + 3] < 128)
                count++;
        }
    }
    return count;
}

function visible(at, work) {
    const shot = t => renderer.prepare(at(t));
    const full = shot(0);
    const plain = {...full, desk: {...full.desk, layer: {...full.desk.layer, pixels: model.Desk}}};
    for (const scale of [1, 2]) {
        changed(at(0), full, plain, scale, [175, 348, 320, 372], 40);
        if (work) {
            changed(at(0), full, plain, scale, [335, 240, 448, 343], 500);
            changed(at(384), shot(384), shot(68), scale, [140, 135, 285, 282], 120);
        } else {
            // 同一扶书姿的左右眼片，合成后还要看得出换行。
            const [x, y] = poses[TurnPage[0]].eye;
            changed(at(248), shot(248), shot(352), scale, [x, y, x + 128, y + 80], 10);
            // 依次固定身体、前景，分别确认脊上方的卷页和持页手都在动。
            const flip = shot(1854);
            const scan = shot(1800);
            changed(at(1854), flip, {...flip, desk: scan.desk}, scale, [190, 304, 294, 346], 60);
            changed(at(1854), flip, {...scan, desk: flip.desk}, scale, [125, 290, 220, 346], 60);
            // 同一捏角姿，最后一次卷起的是封面。收完手，左半桌须露出，右半仍有书。
            const cover = shot(107874);
            const closed = shot(107999);
            changed(at(107874), cover, {...cover, desk: flip.desk}, scale, [190, 304, 294, 346], 40);
            changed(at(107999), closed, {...closed, desk: full.desk}, scale, [178, 346, 235, 362], 40);
            changed(at(107999), closed, {...closed, desk: plain.desk}, scale, [220, 344, 290, 362], 40);
        }
        const hold = shot(108345);
        changed(at(108345), hold, shot(108285), scale, [70, 0, 432, 195], 500);
    }
    if (work) {
        // F/J/D/K 的投影中心。按到底时，键帽上方须看到指尖；下一击已换手。
        for (const [i, x] of [236, 223, 241, 219].entries()) {
            const t = 72 + i * 24;
            const down = shot(t);
            const up = shot(t + 24);
            const pressed = tip(down, x);
            const released = tip(up, x);
            check(pressed >= 4 && pressed > released, `敲键没有换手：${i} / ${pressed}, ${released}`);
            for (const scale of [1, 2])
                changed(at(t), down, up, scale, [x - 9, 330, x + 9, 352], 8);
        }
        check(shot(68).face === '' && shot(384).face === 'right' &&
            at(68).pose.eyes.y > at(384).pose.eyes.y + .25, '没有从键盘抬眼看屏幕');
    } else {
        check(shot(248).face === 'right' && shot(352).face === 'left' &&
            shot(1824).face === 'left' && shot(1884).face === 'right', '未扫读或未跟随翻页');
    }
}

// 相机留在抓起前的位置。人物即使已经出了画布，原桌、原椅和两层星屑仍能独立看见。
function remains(f, im, start, elapsed, far) {
    const at = layer => elapsed + (layer?.motes ? Math.round(layer.amount * 30) : 0);
    const old = im.remains;
    if (!start.chair || at(start.chair) >= 30) {
        check(!old, `退场结束后又补出家具：${f.step}`);
        return;
    }
    const table = start.desk?.layer && at(start.desk) < 30;
    check(old?.left === start.left && old.top === start.top && old.spell.cue === 'Scatter' &&
        near(old.chair.amount, at(start.chair) / 30) && !!old.desk === !!table && !old.desk?.patch,
    `桌椅跟手、接触残留或消散重播：${f.step}`);
    if (table)
        check(old.desk.cue === 'Scatter' && near(old.desk.amount, at(start.desk) / 30) &&
            old.desk.cover === start.desk.cover && old.desk.item === start.desk.item,
        `退场中物品变样：${f.step}`);
    for (const [layer, base] of [[old.chair, start.chair], [old.desk?.layer, start.desk?.layer]]) {
        if (!layer)
            continue;
        check(near(layer.x, base.x) && near(layer.y, base.y), `桌椅没有原地消散：${f.step}`);
        if (!elapsed && !(layer === old.desk?.layer && start.desk.patch))
            check(data(base.pixels).every((v, i) => v === layer.pixels[i]), `拖离时家具突然变化：${f.step}`);
    }
    if (!far || elapsed !== 14)
        return;
    check(Math.abs(im.left - old.left) > WIDTH || Math.abs(im.top - old.top) > HEIGHT, '未把身体拖出原画布');
    const draw = (scale, layers) => raster(scale, cr => {
        cr.translate(im.left - old.left, im.top - old.top);
        paintPet(cr, f, {...im, remains: layers});
    });
    for (const scale of [1, 2]) {
        const all = draw(scale, old);
        for (const name of ['spell', 'desk']) {
            if (!old[name])
                continue;
            const plain = draw(scale, {...old, [name]: {...old[name], motes: []}});
            let changed = 0;
            for (let i = 0; i < all.length; i += 4)
                if (all[i + 3] > 50 && (Math.abs(all[i] - plain[i]) > 30 || all[i + 3] - plain[i + 3] > 30))
                    changed++;
            check(changed > 30 * scale ** 2, `离开原画布后看不见星屑：${name} / ${f.step}`);
        }
    }
}

// 同一拍先原位松开，再拎离；倒序取退出帧，不能依赖宿主缓存或重放道具。
function interrupt(f, work, edge = 0) {
    const start = renderer.prepare(f);
    const stretch = f.activity === 'Stretching';
    const x = f.feet.x - (stretch ? 0 : 11);
    const y = f.feet.y;
    const down = [0, 'Down', x, y - 128];
    const to = edge ? [deskArea.x + (edge < 0 ? 0 : deskArea.width), deskArea.y] : [x + 40, y - 168];
    const duration = stretch ? 12 : 30;
    // 织桌和消桌时没有退手片。先长按再贴边，不能让猛拽的额外留位掩盖坐姿裁切。
    const wait = edge && f.pose.desk.motion === 'None' ? 10 : 0;
    const [held, paused, resumed, regrab, ...track] = deskInput(root, work, f, [
        down, [250_000], [0, 'Up', x, y - 128], down, ...Array(wait).fill([250_000]), [0, 'Move', ...to],
        ...Array(duration).fill([16667]), [0, edge ? 'Up' : 'Cancel', ...to], ...Array(edge ? 4 : 2).fill([250_000]),
    ]);
    const exit = track.slice(wait);
    for (const frame of [held, paused, resumed, regrab, ...track.slice(0, wait)]) {
        const image = renderer.prepare(frame);
        check(!image.remains && image.index === start.index && image.desk?.patch === start.desk?.patch &&
            image.desk?.layer?.pixels === start.desk?.layer?.pixels && image.chair?.pixels === start.chair?.pixels &&
            image.desk?.motes === start.desk?.motes && image.spell?.motes === start.spell?.motes &&
            JSON.stringify(frame.pose.rest) === JSON.stringify(f.pose.rest) &&
            JSON.stringify(frame.pose.desk) === JSON.stringify(f.pose.desk), `暂停或放回时丢帧：${f.step}`);
    }
    check(paused.activity === 'Held' && resumed.activity === f.activity && exit.at(-1).activity === 'Idle',
        `抓放状态不符：${f.step}`);
    const route = exit.map(frame => renderer.prepare(frame).index);
    // 一把拖到角落已算猛拽；先退出座姿或伸展，再接同一抓取的挣扎，松手即清。
    const lifted = edge && !wait ? poses.length + renderer.atlas.reactions.clips.Tug[0] : Align[0];
    check(route[0] === start.index && route.slice(0, duration).every(i => i < poses.length) &&
        new Set(route.slice(0, duration)).size >= duration / 2 &&
        route[duration] === lifted && route[duration + 1] === Align[0],
    `收手、拎起或松手错拍：${f.step}`);
    const shoulders = [];
    for (let i = exit.length - 1; i >= 0; i--) {
        const image = renderer.prepare(exit[i]);
        remains(exit[i], image, start, exit[i].step - exit[0].step, edge && !stretch);
        if (!edge && ['Reading', 'Working'].includes(f.activity) && i <= duration) {
            // 按实际合成变换量肩心，30 Hz 相邻画面不应在收手、伸腿的交界突然窜动。
            const {crop, shoulders: [a, b]} = poses[image.index];
            const dx = (a - crop[0]) * image.sx, dy = (b - crop[1]) * image.sy;
            const c = Math.cos(image.angle), s = Math.sin(image.angle);
            const u = image.x + c * dx - s * dy, v = image.y + s * dx + c * dy;
            shoulders[i] = [u, v];
            if (i + 2 <= duration)
                check(Math.hypot(u - shoulders[i + 2][0], v - shoulders[i + 2][1]) < 8,
                    `拎起时肩心突跳：${f.step} + ${i}`);
            if (i === 0 || i === duration)
                check(image.angle === 0, '离座首尾有残余摆角');
            if (i === 7)
                check(image.angle > .01 && image.face === 'blink', '拎起时未眨眼或手脚没有滞后');
            if (i % 2 === 0)
                picks(image);
        }
        if (stretch && i > 0 && i < duration) {
            const {clip, frame} = exit[i].pose.unfold;
            check(image.index === clips[clip][frame], `落臂与支撑姿态不符：${f.step} + ${i}`);
        }
        // 逐拍查到离座动作末尾。若紧接着猛拽，再查挣扎的第一帧。
        if (edge && (i < duration || (!wait && i === duration)))
            check(image.left + image.x >= deskArea.x && image.top + image.y >= deskArea.y &&
                image.left + image.x + image.width * image.sx <= deskArea.x + deskArea.width,
            `拎到角落裁到手臂、发梢或头角：${f.step} + ${i}`);
        check(!image.desk && !image.spell && !image.chair && image.index === route[i] &&
            (i < duration && f.pose.desk.motion !== 'None' ? exit[i].pose.deskExit.elapsed === i : !exit[i].pose.deskExit),
        `拖离后道具或接触残留：${f.step} + ${i}`);
    }
}

// 合书途中仍允许原有夹页回望。手与封面一起停在过脊前，抓离不还原摊开的纸。
function bookmark(at) {
    const f = at(107852);
    const point = [f.feet.x - 11, f.feet.y - 128];
    const down = [0, 'Down', ...point];
    const [look, held, drag, drop] = deskInput(root, false, f, [
        ...Array(3).fill([down, [0, 'Up', ...point]]).flat(),
        [216667], ...Array(4).fill([250000]), down, [0, 'Move', point[0], point[1] - 100], [0, 'Cancel', 0, 0],
    ]).slice(-4);
    const cover = renderer.prepare(at(107864)).desk;
    const key = renderer.atlas.reactions.clips['Bookmark:44:-1'];
    for (const frame of [look, held]) {
        const im = renderer.prepare(frame);
        check(im.index === poses.length + key[30] && im.desk.cover === 44 &&
            im.desk.patch === cover.patch && im.desk.layer.pixels === cover.layer.pixels,
        '夹页时手与封面分离');
    }
    for (const frame of [drag, drop]) {
        const im = renderer.prepare(frame);
        check(!im.desk && !im.chair && !im.spell && im.index === poses.length + key[30],
            '合书时抓离错姿或重现道具');
    }
}

function examine(work) {
    const at = deskJourney(root, work);
    const item = work ? 'Computer' : 'Book';
    const reach = clips[item + 'Reach'];
    const sample = (t, index) => {
        const f = at(t);
        const image = renderer.prepare(f);
        const {desk} = image;
        if (f.activity === 'Stretching') {
            check(!desk && !!image.chair === (t < 108285) && !!image.spell === !!image.chair,
                `伸腰时重现道具：${t}`);
        } else {
            check(desk?.cue === 'Ready' && desk.item === item && desk.patch === poses[index].patch &&
                image.chair?.opacity === 1 && !image.spell && desk.crown === chair.crown,
            `${item} 桌椅或接触错拍：${t}`);
            anchored(f, image);
        }
        check(image.index === index, `${item} 身体错拍：${t} / ${index}`);
        if (desk?.cover && (desk.motion === 'CloseBook' || desk.tick < 12)) {
            // 合书和松指的接触片为全权重。封面不能填回左手指尖的透明孔洞。
            const mask = data(desk.patch);
            const [x, y, w] = model.crop;
            for (let v = 345; v <= 351; v++) {
                for (let u = 220; u <= 288; u++) {
                    const a = ((v - 304) * 208 + u - 96) * 4 + 3;
                    const b = ((v - y) * w + u - x) * 4 + 3;
                    check(desk.layer.pixels[b] <= mask[a], `合书时遮住手指：${t} / ${u},${v}`);
                }
            }
        }
        if (index >= clips.BookReach[1] && !seen.has(index)) {
            attachment(f, image);
            seen.add(index);
        }
        return image;
    };
    weave(at, item);
    for (let i = 0; i <= 30; i++) {
        const forward = sample(i * 2, reach[i]);
        if (i === 0)
            continue; // 第 108000 拍已坐稳收手，另验首次消散与前一拍完全一致。
        if (i >= 18 && i < 25)
            renderer.prepare(at(0)); // 重算一次，不能靠刚用过的同一张纹理
        const reverse = sample(108000 - i * 2, reach[i]);
        if (i >= 18 && i < 25) {
            // 合书只改当前书本，保留旁边的另一本书、指影及桌沿。
            const [x, y, w] = model.crop;
            const pixels = reverse.desk.layer.pixels;
            check(forward.desk.layer.pixels.every((v, n) => {
                if (v === pixels[n])
                    return true;
                const u = x + (n >> 2) % w, r = y + Math.floor((n >> 2) / w);
                return !work && u >= 176 && u < 294 && r >= 304 && r < 362;
            }), `收手时接触或桌具投影变化：${i}`);
        }
        if (!work)
            check(reverse.desk.cover === 120, '收手时又打开了书');
    }
    if (work) {
        for (let i = 0; i < 288; i++)
            sample(60 + i, Type[Math.floor(i / 2) % 48]);
        for (let i = 0; i < 84; i++)
            sample(348 + i, Review[Math.floor(i / 2)]);
        sample(432, Type[0]);
        sample(107892, Review[18]);
    } else {
        sample(1799, TurnPage[0]);
        for (let i = 0; i < 120; i++) {
            sample(1800 + i, TurnPage[i >> 1]);
            const close = sample(107820 + i, TurnPage[i >> 1]);
            check(close.desk.motion === 'CloseBook' && close.desk.cover === (i & ~1),
                `合书手势与封面错位：${i}`);
        }
        sample(1920, TurnPage[0]);
        bookmark(at);
    }
    sample(107939, work ? Review[41] : TurnPage[59]);
    scatter(at, 108000, true);
    scatter(at, 108255, false);
    for (let i = 0; i < 180; i++)
        sample(108255 + i, Stretch[i >> 1]);
    const resumed = work ? 109501 : 109634;
    check(at(108520).pose.travel.clip === 'Stride' && !renderer.prepare(at(108520)).desk &&
        Math.abs(at(108562).feet.x - at(108520).feet.x) > 50 &&
        at(resumed).plan.reason === 'ResumeDesk' && at(resumed).pose.rest.tick === 0 &&
        at(resumed).activity === (work ? 'Working' : 'Reading') &&
        !renderer.prepare(at(resumed - 73)).desk && renderer.prepare(at(resumed - 72)).desk.cue === 'Relay',
    `${item} 活动休息或复归失败`);
    sample(resumed + 60, work ? Type[0] : TurnPage[0]);
    if (work)
        check(at(resumed + 108000).activity === 'Clearing' &&
            at(218515).plan.reason === 'Refreshed' && at(218858).plan.reason === 'Wander' &&
            !renderer.prepare(at(218858)).desk, '第二段工作结束后没有恢复自由活动');
    for (const t of [-63, -31, 36, ...(work ? [72, 384] : [1854]), 107874, 107966, 108014, 108269])
        interrupt(at(t), work);
    interrupt(at(work ? 72 : 1854), work, work ? 1 : -1);
    interrupt(at(-31), work, work ? 1 : -1);
    interrupt(at(108014), work, work ? -1 : 1);
    if (!work)
        for (const t of [108289, 108345])
            interrupt(at(t), work, 1);
    visible(at, work);
}

examine(false);
examine(true);
check(seen.size === 296, `桌前姿态只覆盖了 ${seen.size}/296`);
print('桌前三段半小时：296 姿，1×/2× 坐稳织桌、固定投影、合书收手、两次消散、拾取和拖离，撤物后走动、复归和自由活动通过');
