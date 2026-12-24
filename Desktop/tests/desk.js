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
    const {layer} = image.desk;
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
    for (const {x, y, width, height, sx, sy} of [image, layer, image.chair])
        check(x >= fx - 96 && x + width * sx <= fx + 182.4 && y >= fy - 264 && y + height * sy <= fy + 12,
            `模型超过就位空间：${image.index}`);
    const waist = fx - (frame.activity === 'Stretching' ? 0 : 11);
    check(image.boxes.some(([x, y, w, h]) => x <= waist && x + w > waist && y <= fy - 128 && y + h > fy - 128),
        `腰部无法抓取：${image.index}`);
    for (const scale of [1, 2]) {
        const pet = raster(scale, cr => paintBody(cr, image));
        const foreground = raster(scale, cr => paintBody(cr, layer));
        for (const [x, y, w, h] of image.boxes) {
            for (let r = Math.floor(y * scale); r < (y + h) * scale; r++) {
                for (let c = Math.floor(x * scale); c < (x + w) * scale; c++) {
                    const alpha = (r * WIDTH * scale + c) * 4 + 3;
                    if (pet[alpha] < 224 || foreground[alpha])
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
    const {x, y, scale: px} = image.desk;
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

function weave(at, item) {
    for (const [tick, cue, min] of [[9, 'Relay', 10], [27, 'Legs', 90], [42, 'Top', 400], [57, 'Item', 900]]) {
        const f = at(-297 + tick);
        const back = at(108405 + 66 - tick);
        const cleared = renderer.prepare(back);
        const image = renderer.prepare(f);
        for (const im of [image, cleared])
            check(im.index === Align[12] && im.chair?.opacity === 1 && !im.spell &&
                im.desk?.item === item && im.desk.crown === chair.crown &&
                im.desk.cue === cue && im.desk.amount === .5, `召唤与回收不对称：${cue}`);
        const front = (frame, im, scale) => raster(scale, cr => {
            if (im.desk.layer)
                paintBody(cr, im.desk.layer);
            paintFront(cr, frame, im);
        });
        for (const scale of [1, 2]) {
            const reverse = front(back, cleared, scale);
            check(front(f, image, scale).every((v, i) => v === reverse[i]), `逆向编织画面不同：${cue}`);
            const bottom = Math.ceil((back.feet.y - cleared.top + 12) * scale);
            check(!reverse.subarray(bottom * WIDTH * scale * 4).some(v => v),
                `桌脚或编织光晕超出工作区：${cue}`);
            changed(f, image, {...image, desk: null}, scale, null, min);
        }
    }
    const glow = renderer.prepare(at(-231));
    const fade = renderer.prepare(at(108480));
    const left = renderer.prepare(at(108486));
    check(glow.desk?.cue === 'Glow' && glow.desk.layer.pixels === model[item] &&
        glow.chair?.opacity === 1 && !fade.desk && near(fade.chair.opacity, .4) &&
        !left.desk && !left.chair && !left.spell, '先收桌、后撤椅的顺序有误');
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
        }
        const hold = shot(108315);
        changed(at(108315), hold, shot(108225), scale, [70, 0, 432, 195], 500);
        changed(at(108315), hold, {...hold, desk: null}, scale, null, 2000);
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

// 同一拍先原位松开，再拎离；倒序取退出帧，不能依赖宿主缓存或重放道具。
function interrupt(f, work, edge = 0) {
    const start = renderer.prepare(f);
    const stretch = f.activity === 'Stretching';
    const x = f.feet.x - (stretch ? 0 : 11);
    const y = f.feet.y;
    const down = [0, 'Down', x, y - 128];
    const to = edge ? [deskArea.x + (edge < 0 ? 0 : deskArea.width), deskArea.y] : [x + 40, y - 168];
    const duration = stretch ? 12 : 30;
    const [held, paused, resumed, regrab, ...exit] = deskInput(root, work, f, [
        down, [250_000], [0, 'Up', x, y - 128], down, [0, 'Move', ...to],
        ...Array(duration).fill([16667]), [0, 'Up', ...to], ...Array(edge ? 4 : 2).fill([250_000]),
    ]);
    for (const frame of [held, paused, resumed, regrab]) {
        const image = renderer.prepare(frame);
        check(image.index === start.index && image.desk.patch === start.desk.patch &&
            image.desk.layer.pixels === start.desk.layer.pixels &&
            JSON.stringify(frame.pose.desk) === JSON.stringify(f.pose.desk), `暂停或放回时丢帧：${f.step}`);
    }
    check(paused.activity === 'Held' && resumed.activity === f.activity && exit.at(-1).activity === 'Idle',
        `抓放状态不符：${f.step}`);
    const route = exit.map(frame => renderer.prepare(frame).index);
    check(route[0] === start.index && route[duration] === Align[0] &&
        new Set(route).size >= duration / 2, `收手没有从原姿过渡到站姿：${f.step}`);
    for (let i = exit.length - 1; i >= 0; i--) {
        const image = renderer.prepare(exit[i]);
        if (stretch && i > 0 && i < duration) {
            const {clip, frame} = exit[i].pose.unfold;
            check(image.index === clips[clip][frame], `落臂与支撑姿态不符：${f.step} + ${i}`);
        }
        if (edge && i < duration - 3)
            check(image.left + image.x >= deskArea.x && image.top + image.y >= deskArea.y &&
                image.left + image.x + image.width * image.sx <= deskArea.x + deskArea.width,
            `拎到角落裁到手臂、发梢或头角：${f.step} + ${i}`);
        check(!image.desk && !image.spell && !image.chair && image.index === route[i] &&
            (i < duration ? exit[i].pose.deskExit.elapsed === i : !exit[i].pose.deskExit),
        `拖离后道具或接触残留：${f.step} + ${i}`);
    }
}

function examine(work) {
    const at = deskJourney(root, work);
    const item = work ? 'Computer' : 'Book';
    const reach = clips[item + 'Reach'];
    const sample = (t, index, away) => {
        const f = at(t);
        const image = renderer.prepare(f);
        const {desk} = image;
        check(image.index === index && desk?.cue === 'Ready' && desk.item === item &&
            image.chair?.opacity === 1 && !image.spell && desk.crown === chair.crown &&
            near(image.chair.x, desk.x + chair.crop[0] * desk.scale) &&
            near(image.chair.y, desk.y + chair.crop[1] * desk.scale) &&
            near(image.left + desk.x + 216 * desk.scale, f.feet.x) &&
            near(image.top + desk.y + 562 * desk.scale, f.feet.y) &&
            near(desk.layer.x, desk.x + (desk.dx + model.crop[0]) * desk.scale) &&
            near(desk.layer.y, desk.y + (desk.dy + model.crop[1]) * desk.scale) &&
            near(desk.dx, model.slide[0] * away) && near(desk.dy, model.slide[1] * away) &&
            !!desk.patch === (away === 0) && desk.patch === poses[index].patch,
        `${item} 身体、桌椅投影或接触错拍：${t} / ${index}`);
        if (index >= clips.BookReach[1] && !seen.has(index)) {
            attachment(f, image);
            seen.add(index);
        }
        return image;
    };
    weave(at, item);
    // 两段让位：站立时 600 mm，坐稳未伸手 180 mm，抬腕后 0。收手按原路退回。
    sample(-225, Sit[0], 1);
    sample(-82, Sit[57], .65);
    sample(-1, Sit[89], .3);
    for (let i = 0; i <= 30; i++) {
        const t = Math.max(0, Math.min(1, (18 - i) / 8));
        const away = .3 * t * t * (3 - 2 * t);
        const forward = sample(i * 2, reach[i], away);
        if (i >= 18 && i < 25)
            renderer.prepare(at(0)); // 分别重算，不能靠刚用过的同一张纹理
        const reverse = sample(108000 - i * 2, reach[i], away);
        if (i >= 18 && i < 25)
            check(forward.desk.layer.pixels.every((x, n) => x === reverse.desk.layer.pixels[n]),
                `收手与伸手的接触阴影不符：${i}`);
    }
    if (work) {
        for (let i = 0; i < 288; i++)
            sample(60 + i, Type[Math.floor(i / 2) % 48], 0);
        for (let i = 0; i < 84; i++)
            sample(348 + i, Review[Math.floor(i / 2)], 0);
        sample(432, Type[0], 0);
        sample(107892, Review[18], 0);
    } else {
        sample(1799, TurnPage[0], 0);
        for (let i = 0; i < 120; i++)
            sample(1800 + i, TurnPage[Math.floor(i / 2)], 0);
        sample(1920, TurnPage[0], 0);
        sample(107874, TurnPage[27], 0);
    }
    sample(107939, work ? Review[41] : TurnPage[59], 0);
    sample(108080, Sit[57], .65);
    sample(108224, Sit[0], 1);
    for (let i = 0; i < 180; i++)
        sample(108225 + i, Stretch[Math.floor(i / 2)], 1);
    check(at(108568).pose.travel.clip === 'Stride' && !renderer.prepare(at(108568)).desk &&
        Math.abs(at(108610).feet.x - at(108568).feet.x) > 50 &&
        (work ? at(109141).plan.reason === 'Refreshed' : at(109527).plan.reason === 'ResumeDesk'),
    `${item} 活动休息或复归失败`);
    if (!work)
        sample(109587, TurnPage[0], 0);
    for (const t of work ? [72, 384] : [1854])
        interrupt(at(t), work);
    interrupt(at(work ? 72 : 1854), work, work ? 1 : -1);
    if (!work)
        for (const t of [108259, 108315])
            interrupt(at(t), work, 1);
    visible(at, work);
}

examine(false);
examine(true);
check(seen.size === 296, `桌前姿态只覆盖了 ${seen.size}/296`);
print('桌前两段半小时：296 姿，1×/2× 编织、投影、拾取、接触和拖离，撤物后走动与复归通过');
